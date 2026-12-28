"""Bash 命令执行单元：非交互 shell、会话级 cwd、超时、输出与退出码处理。"""
from __future__ import annotations

import math
import os
import re
import signal
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

DEFAULT_COMMAND_TIMEOUT_MS = 120000
MAX_COMMAND_TIMEOUT_MS = 600000
DEFAULT_MAX_OUTPUT_CHARS = 30000
MAX_OUTPUT_CHARS_ENV_CAP = 150000
CWD_RESET_TEMPLATE = "Shell cwd was reset to {workspace_root}"

_GRACE_SECONDS = 0.5
_READER_JOIN_SECONDS = 2.0
_LEADING_BLANK_LINES = re.compile(r"^(?:[ \t]*\r?\n)+")
_SPECIAL_EXIT_ONE = {
    "grep": "No matches found",
    "rg": "No matches found",
    "egrep": "No matches found",
    "fgrep": "No matches found",
    "findstr": "No matches found",
    "find": "Some directories were inaccessible",
    "diff": "Files differ",
    "fc": "Files differ",
    "test": "Condition is false",
    "[": "Condition is false",
}
_GIT_EXIT_ONE = {
    "diff": "Files differ",
    "grep": "No matches found",
}


class CommandStartError(RuntimeError):
    """命令无法启动（工作区异常、shell 不可用等）。"""


@dataclass(frozen=True)
class CommandResult:
    """一次命令执行的原始结果。"""

    command: str
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool
    truncated: bool
    timeout_ms: int | float
    timeout_clamped: bool
    return_code_interpretation: str | None
    cwd: str


class CommandRunner:
    """在固定工作区内执行非交互命令，并在命令之间保留会话级 cwd。"""

    def __init__(
        self,
        workspace_root: Path,
        *,
        env: Mapping[str, str] | None = None,
        shell: str | None = None,
        default_timeout_ms: int | float | None = None,
        max_timeout_ms: int | float | None = None,
        max_output_chars: int | None = None,
    ) -> None:
        resolved_env = dict(os.environ if env is None else env)
        if default_timeout_ms is None:
            env_default = _env_positive_int(
                resolved_env, "BASH_DEFAULT_TIMEOUT_MS"
            )
            resolved_default = (
                env_default
                if env_default is not None
                else DEFAULT_COMMAND_TIMEOUT_MS
            )
        else:
            resolved_default = default_timeout_ms
        if max_timeout_ms is None:
            env_max = _env_positive_int(
                resolved_env, "BASH_MAX_TIMEOUT_MS"
            )
            if env_max is not None:
                resolved_max = max(env_max, resolved_default)
            else:
                resolved_max = max(
                    MAX_COMMAND_TIMEOUT_MS, resolved_default
                )
        else:
            resolved_max = max_timeout_ms
        if max_output_chars is None:
            env_output = _env_positive_int(
                resolved_env, "BASH_MAX_OUTPUT_LENGTH"
            )
            if env_output is not None:
                resolved_output = min(
                    env_output, MAX_OUTPUT_CHARS_ENV_CAP
                )
            else:
                resolved_output = DEFAULT_MAX_OUTPUT_CHARS
        else:
            resolved_output = max_output_chars

        if (
            isinstance(resolved_default, bool)
            or not isinstance(resolved_default, (int, float))
            or not math.isfinite(resolved_default)
            or resolved_default <= 0
        ):
            raise ValueError("default_timeout_ms 必须是正数")
        if (
            isinstance(resolved_max, bool)
            or not isinstance(resolved_max, (int, float))
            or not math.isfinite(resolved_max)
            or resolved_max <= 0
        ):
            raise ValueError("max_timeout_ms 必须是正数")
        if (
            isinstance(resolved_output, bool)
            or not isinstance(resolved_output, int)
            or resolved_output <= 0
        ):
            raise ValueError("max_output_chars 必须是正整数")

        self._workspace_root = Path(workspace_root).expanduser().resolve()
        self._cwd = self._workspace_root
        self._env = resolved_env
        self._shell = _resolve_shell(shell, self._env)
        self._default_timeout_ms = resolved_default
        self._max_timeout_ms = resolved_max
        self._max_output_chars = resolved_output

    @property
    def cwd(self) -> Path:
        return self._cwd

    @property
    def workspace_root(self) -> Path:
        return self._workspace_root

    @property
    def max_output_chars(self) -> int:
        return self._max_output_chars

    def run(
        self,
        command: str,
        *,
        timeout_ms: int | float | None = None,
    ) -> CommandResult:
        if not isinstance(command, str):
            raise ValueError("command 必须是字符串")

        if timeout_ms is None:
            requested_timeout = self._default_timeout_ms
        else:
            if (
                isinstance(timeout_ms, bool)
                or not isinstance(timeout_ms, (int, float))
                or not math.isfinite(timeout_ms)
                or timeout_ms <= 0
            ):
                raise ValueError("timeout_ms 必须是正数")
            requested_timeout = timeout_ms

        timeout_clamped = requested_timeout > self._max_timeout_ms
        effective_timeout_ms = (
            self._max_timeout_ms if timeout_clamped else requested_timeout
        )
        timeout_seconds = effective_timeout_ms / 1000.0

        root = self._workspace_root
        if not root.is_dir():
            raise CommandStartError(f"工作区不存在或不是目录: {root}")
        if not self._cwd.is_dir() or not _is_within(self._cwd, root):
            self._cwd = root

        fd, cwd_file_name = tempfile.mkstemp(
            prefix="helloagent-cwd-", suffix=".txt"
        )
        os.close(fd)
        cwd_file = Path(cwd_file_name)
        try:
            cwd_file.unlink()
        except OSError:
            pass

        script = _build_shell_script(command, cwd_file)
        child_env = dict(self._env)
        child_env["PWD"] = str(self._cwd)
        child_env.pop("OLDPWD", None)

        proc: subprocess.Popen[bytes] | None = None
        stdout_chunks: list[bytes] = []
        stderr_chunks: list[bytes] = []
        readers: list[threading.Thread] = []
        try:
            try:
                proc = subprocess.Popen(
                    [self._shell, "-c", script],
                    cwd=str(self._cwd),
                    env=child_env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    start_new_session=True,
                )
            except (OSError, ValueError) as exc:
                raise CommandStartError(str(exc)) from exc

            readers = [
                _start_reader(proc.stdout, stdout_chunks),
                _start_reader(proc.stderr, stderr_chunks),
            ]

            timed_out = False
            try:
                proc.wait(timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                _terminate_process_group(proc)
            except BaseException:
                _terminate_process_group(proc)
                raise
        except BaseException:
            if proc is not None:
                _terminate_process_group(proc)
            _join_readers(readers)
            _safe_unlink(cwd_file)
            raise

        _join_readers(readers)
        exit_code = None if timed_out else proc.returncode
        raw_cwd = _read_cwd_file(cwd_file)
        _safe_unlink(cwd_file)

        reset_cwd = False
        if not timed_out and exit_code == 0:
            candidate = _validated_cwd(raw_cwd, root)
            if candidate is None:
                self._cwd = root
                reset_cwd = True
            else:
                self._cwd = candidate

        stdout = _clean_stdout(
            b"".join(stdout_chunks).decode("utf-8", errors="replace")
        )
        stderr = b"".join(stderr_chunks).decode(
            "utf-8", errors="replace"
        ).strip()
        if reset_cwd:
            reset_line = CWD_RESET_TEMPLATE.format(workspace_root=root)
            stderr = f"{stderr}\n{reset_line}" if stderr else reset_line

        _, truncated = render_command_output(
            stdout, stderr, max_output_chars=self._max_output_chars
        )

        interpretation = None
        if not timed_out and exit_code is not None:
            interpretation = interpret_exit_code(command, exit_code)

        if (
            isinstance(effective_timeout_ms, float)
            and effective_timeout_ms.is_integer()
        ):
            reported_timeout: int | float = int(effective_timeout_ms)
        else:
            reported_timeout = effective_timeout_ms

        return CommandResult(
            command=command,
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            timed_out=timed_out,
            truncated=truncated,
            timeout_ms=reported_timeout,
            timeout_clamped=timeout_clamped,
            return_code_interpretation=interpretation,
            cwd=str(self._cwd),
        )


def render_command_output(
    stdout: str,
    stderr: str,
    *,
    max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
) -> tuple[str, bool]:
    """合并 stdout/stderr 并按上限截断，返回 (模型可见文本, 是否截断)。"""
    if stdout and stderr:
        merged = f"{stdout}\n{stderr}"
    else:
        merged = stdout or stderr
    if len(merged) <= max_output_chars:
        return merged, False
    return _truncate_output(merged, max_output_chars), True


def interpret_exit_code(command: str, exit_code: int) -> str | None:
    """对退出码 1 的特殊命令返回非错误解释，其余返回 None。"""
    if exit_code != 1:
        return None
    segments = _split_simple_commands(command)
    if not segments:
        return None
    segment = segments[-1]
    tokens = _split_tokens(segment)
    if not tokens:
        return None
    base = _command_basename(tokens[0])
    if base == "git":
        index = 1
        while index < len(tokens):
            token = tokens[index]
            if token.startswith("-"):
                if token in {"-C", "-c"}:
                    index += 2
                    continue
                index += 1
                continue
            return _GIT_EXIT_ONE.get(token)
        return None
    return _SPECIAL_EXIT_ONE.get(base)


def _env_positive_int(env: Mapping[str, str], name: str) -> int | None:
    value = env.get(name)
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        parsed = int(text)
    except ValueError:
        return None
    if parsed <= 0:
        return None
    return parsed


def _resolve_shell(shell: str | None, env: Mapping[str, str]) -> str:
    if isinstance(shell, str) and shell:
        return shell
    candidate = env.get("SHELL")
    if isinstance(candidate, str) and candidate:
        if Path(candidate).name in {"bash", "zsh", "sh"}:
            return candidate
    return "/bin/bash"


def _shell_quote_single(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def _build_shell_script(command: str, cwd_file: Path) -> str:
    quoted_file = _shell_quote_single(str(cwd_file))
    trap = (
        "__helloagent_status=$?; "
        "if [ \"$__helloagent_status\" -eq 0 ]; then "
        "pwd -P > \"$__helloagent_cwd_file\" 2>/dev/null; "
        "fi; "
        "exit \"$__helloagent_status\""
    )
    return (
        f"__helloagent_cwd_file={quoted_file}\n"
        f"trap {_shell_quote_single(trap)} EXIT\n"
        f"{command}"
    )


def _start_reader(
    stream, chunks: list[bytes]
) -> threading.Thread:
    def read() -> None:
        try:
            fd = stream.fileno()
            while True:
                try:
                    chunk = os.read(fd, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                chunks.append(chunk)
        finally:
            try:
                stream.close()
            except OSError:
                pass

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    return thread


def _join_readers(readers: list[threading.Thread]) -> None:
    deadline = time.monotonic() + _READER_JOIN_SECONDS
    for reader in readers:
        remaining = max(0.0, deadline - time.monotonic())
        reader.join(remaining)


def _process_group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _terminate_process_group(proc: subprocess.Popen[bytes]) -> None:
    pgid = proc.pid
    if not pgid or pgid <= 1:
        return
    try:
        os.killpg(pgid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        pass

    deadline = time.monotonic() + _GRACE_SECONDS
    while time.monotonic() < deadline:
        proc.poll()
        if not _process_group_alive(pgid):
            break
        time.sleep(0.02)

    if _process_group_alive(pgid):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass
    try:
        proc.wait(timeout=1.0)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            pass
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            pass


def _is_within(path: Path, root: Path) -> bool:
    try:
        resolved_path = path.resolve(strict=False)
        resolved_root = root.resolve(strict=False)
    except (OSError, RuntimeError):
        return False
    return resolved_path == resolved_root or resolved_root in resolved_path.parents


def _validated_cwd(raw: str, root: Path) -> Path | None:
    if not raw:
        return None
    try:
        candidate = Path(raw).resolve(strict=False)
    except (OSError, RuntimeError):
        return None
    if not candidate.is_dir():
        return None
    if not _is_within(candidate, root):
        return None
    return candidate


def _read_cwd_file(cwd_file: Path) -> str:
    try:
        return cwd_file.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _safe_unlink(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _clean_stdout(text: str) -> str:
    return _LEADING_BLANK_LINES.sub("", text).rstrip()


def _truncate_output(text: str, max_chars: int) -> str:
    marker_base = "\n\n... [1 lines truncated] ..."
    if max_chars <= len(marker_base):
        return text[:max_chars]
    cut = max_chars - len(marker_base)
    while True:
        dropped = text[cut:]
        lines = len(dropped.splitlines()) if dropped else 0
        marker = f"\n\n... [{lines} lines truncated] ..."
        new_cut = max_chars - len(marker)
        if new_cut <= 0:
            return text[:max_chars]
        if new_cut == cut:
            return text[:cut] + marker
        cut = new_cut


def _split_simple_commands(command: str) -> list[str] | None:
    """按顶层 shell 控制操作符拆分命令，保留引号内容。"""
    segments: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    index = 0
    length = len(command)
    while index < length:
        char = command[index]
        if quote is not None:
            buf.append(char)
            if quote == '"' and char == "\\":
                if index + 1 >= length:
                    return None
                index += 1
                buf.append(command[index])
            elif char == quote:
                quote = None
            index += 1
            continue
        if char == "\\":
            if index + 1 >= length:
                return None
            buf.append(char)
            index += 1
            buf.append(command[index])
            index += 1
            continue
        if char in {"'", '"'}:
            quote = char
            buf.append(char)
            index += 1
            continue
        if char == "#" and (
            index == 0 or command[index - 1] in {" ", "\t", "\n", "\r"}
        ):
            while index < length and command[index] not in {"\n", "\r"}:
                index += 1
            continue
        if char in {";", "|", "\n", "\r", "&"}:
            if char == "&":
                previous = command[index - 1] if index > 0 else ""
                following = command[index + 1] if index + 1 < length else ""
                if previous in {">", "<"} or following == ">":
                    buf.append(char)
                    index += 1
                    continue
            segments.append("".join(buf))
            buf = []
            if char == "&" and index + 1 < length and command[index + 1] == "&":
                index += 1
            elif (
                char == "|"
                and index + 1 < length
                and command[index + 1] in {"|", "&"}
            ):
                index += 1
            index += 1
            continue
        buf.append(char)
        index += 1
    if quote is not None:
        return None
    segments.append("".join(buf))
    return [segment.strip() for segment in segments if segment.strip()]


def _split_tokens(segment: str) -> list[str]:
    tokens: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    index = 0
    length = len(segment)
    while index < length:
        char = segment[index]
        if quote is not None:
            if quote == '"' and char == "\\" and index + 1 < length:
                index += 1
                buf.append(segment[index])
            elif char == quote:
                quote = None
            else:
                buf.append(char)
            index += 1
            continue
        if char in {"'", '"'}:
            quote = char
            index += 1
            continue
        if char.isspace():
            if buf:
                tokens.append("".join(buf))
                buf = []
            index += 1
            continue
        buf.append(char)
        index += 1
    if buf:
        tokens.append("".join(buf))
    return tokens


def _command_basename(token: str) -> str:
    if not token:
        return ""
    return token.rsplit("/", 1)[-1]
