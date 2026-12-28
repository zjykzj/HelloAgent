"""命令执行单元单测：cwd、非交互、超时、输出、退出码与环境。"""
from __future__ import annotations

import os
import shlex
import signal
import subprocess
import time
from pathlib import Path

import pytest

from tools.command_runner import (
    DEFAULT_COMMAND_TIMEOUT_MS,
    DEFAULT_MAX_OUTPUT_CHARS,
    MAX_COMMAND_TIMEOUT_MS,
    MAX_OUTPUT_CHARS_ENV_CAP,
    CommandRunner,
    CommandStartError,
    interpret_exit_code,
    render_command_output,
)


def make_runner(workspace: Path, **kwargs) -> CommandRunner:
    env = kwargs.pop("env", None)
    if env is None:
        env = dict(os.environ)
    return CommandRunner(workspace, env=env, **kwargs)


def _process_gone(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    stat = Path(f"/proc/{pid}/stat")
    try:
        text = stat.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return True
    # /proc/<pid>/stat: pid (comm) state ...
    parts = text.rsplit(")", 1)[-1].split()
    return bool(parts) and parts[0] == "Z"


def test_defaults_match_contract():
    assert DEFAULT_COMMAND_TIMEOUT_MS == 120000
    assert MAX_COMMAND_TIMEOUT_MS == 600000
    assert DEFAULT_MAX_OUTPUT_CHARS == 30000


def test_runs_in_workspace_and_persists_cwd(tmp_path):
    root = tmp_path / "ws"
    (root / "sub").mkdir(parents=True)
    runner = make_runner(root)

    assert runner.cwd == root.resolve()
    first = runner.run("pwd")
    assert first.exit_code == 0
    assert first.stdout == str(root.resolve())
    assert first.cwd == str(root.resolve())

    second = runner.run("cd sub && pwd")
    assert second.exit_code == 0
    assert second.stdout == str((root / "sub").resolve())
    assert second.cwd == str((root / "sub").resolve())
    assert runner.cwd == (root / "sub").resolve()

    third = runner.run("pwd")
    assert third.stdout == str((root / "sub").resolve())


def test_failed_command_does_not_update_cwd(tmp_path):
    root = tmp_path / "ws"
    (root / "sub").mkdir(parents=True)
    runner = make_runner(root)
    runner.run("cd sub")

    result = runner.run("cd ..; exit 3")

    assert result.exit_code == 3
    assert result.cwd == str((root / "sub").resolve())
    assert runner.cwd == (root / "sub").resolve()


def test_leaving_workspace_resets_cwd_and_reports_to_stderr(tmp_path):
    root = tmp_path / "ws"
    (root / "sub").mkdir(parents=True)
    runner = make_runner(root)
    runner.run("cd sub")

    result = runner.run("cd ../.. && pwd")

    assert result.exit_code == 0
    assert result.cwd == str(root.resolve())
    assert runner.cwd == root.resolve()
    assert result.stdout == str(root.parent.resolve())
    assert result.stderr == f"Shell cwd was reset to {root.resolve()}"

    merged, _ = render_command_output(result.stdout, result.stderr)
    assert merged == (
        f"{root.parent.resolve()}\n"
        f"Shell cwd was reset to {root.resolve()}"
    )


def test_stale_cwd_is_reset_silently_before_run(tmp_path):
    root = tmp_path / "ws"
    sub = root / "sub"
    sub.mkdir(parents=True)
    runner = make_runner(root)
    runner.run("cd sub")
    sub.rmdir()

    result = runner.run("pwd")

    assert result.exit_code == 0
    assert result.stdout == str(root.resolve())
    assert result.stderr == ""
    assert runner.cwd == root.resolve()


def test_shell_state_does_not_persist_between_commands(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    env = dict(os.environ)
    env["BASE_VALUE"] = "base"
    runner = make_runner(root, env=env)

    first = runner.run("export SHELL_ONLY=secret; alias hello=echo")
    assert first.exit_code == 0

    second = runner.run('echo "${SHELL_ONLY:-unset}:$BASE_VALUE"')
    assert second.exit_code == 0
    assert second.stdout == "unset:base"


def test_stdin_is_closed_for_commands(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    runner = make_runner(root)

    result = runner.run("cat")

    assert result.exit_code == 0
    assert result.stdout == ""
    assert result.timed_out is False


def test_stdout_stderr_capture_cleaning_and_merge(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    runner = make_runner(root)

    result = runner.run(
        "printf '  \\n\\n  hello  \\n\\n'; printf '  err  \\n' >&2"
    )

    assert result.exit_code == 0
    assert result.stdout == "  hello"
    assert result.stderr == "err"
    assert result.timed_out is False
    merged, truncated = render_command_output(result.stdout, result.stderr)
    assert merged == "  hello\nerr"
    assert truncated is False

    only_stderr = runner.run("printf '  only err  \\n' >&2")
    assert only_stderr.stdout == ""
    assert only_stderr.stderr == "only err"

    only_stdout = runner.run("echo only-out")
    assert only_stdout.stdout == "only-out"
    assert only_stdout.stderr == ""


def test_non_utf8_output_is_replaced_without_error(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    runner = make_runner(root)

    result = runner.run("printf '\\377\\376'")

    assert result.exit_code == 0
    assert "�" in result.stdout


def test_exit_code_and_interpretation_for_special_commands(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    runner = make_runner(root)

    special_cases = [
        ("grep needle file", "No matches found"),
        ("rg needle", "No matches found"),
        ("egrep needle", "No matches found"),
        ("fgrep needle", "No matches found"),
        ("findstr needle", "No matches found"),
        ("/usr/bin/grep needle", "No matches found"),
        ("find . -name needle", "Some directories were inaccessible"),
        ("diff a b", "Files differ"),
        ("fc a b", "Files differ"),
        ("test -f missing", "Condition is false"),
        ("[ -f missing ]", "Condition is false"),
        ("git diff", "Files differ"),
        ("git -C repo diff --stat", "Files differ"),
        ("git grep needle", "No matches found"),
        ("echo hi && grep needle", "No matches found"),
        ("echo hi | grep needle", "No matches found"),
    ]
    for command, expected in special_cases:
        assert interpret_exit_code(command, 1) == expected

    assert interpret_exit_code("grep needle", 2) is None
    assert interpret_exit_code("echo hi", 1) is None
    assert interpret_exit_code("git status", 1) is None
    assert interpret_exit_code("grep 'unterminated", 1) is None
    assert interpret_exit_code("git", 1) is None

    actual = runner.run("test -f missing")
    assert actual.exit_code == 1
    assert actual.return_code_interpretation == "Condition is false"

    failed = runner.run("sh -c 'exit 7'")
    assert failed.exit_code == 7
    assert failed.return_code_interpretation is None


def test_timeout_clamping_partial_output_and_process_group_cleanup(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    runner = make_runner(
        root, default_timeout_ms=150, max_timeout_ms=200
    )
    pid_file = root / "child.pid"
    command = (
        "printf 'before\\n'; "
        f"sleep 30 & echo $! > {shlex.quote(str(pid_file))}; wait"
    )

    started = time.monotonic()
    result = runner.run(command, timeout_ms=5000)
    elapsed = time.monotonic() - started

    assert result.timed_out is True
    assert result.exit_code is None
    assert result.timeout_ms == 200
    assert result.timeout_clamped is True
    assert result.return_code_interpretation is None
    assert result.stdout == "before"
    assert elapsed < 2.0

    child_pid = int(pid_file.read_text(encoding="utf-8").strip())
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and not _process_gone(child_pid):
        time.sleep(0.02)
    assert _process_gone(child_pid)


def test_default_timeout_applies_when_not_given(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    runner = make_runner(root, default_timeout_ms=80, max_timeout_ms=5000)

    result = runner.run("sleep 5")

    assert result.timed_out is True
    assert result.exit_code is None
    assert result.timeout_ms == 80
    assert result.timeout_clamped is False


def test_keyboard_interrupt_terminates_process_group_and_reraises(
    tmp_path, monkeypatch
):
    root = tmp_path / "ws"
    root.mkdir()
    runner = make_runner(root)
    original_wait = subprocess.Popen.wait
    state = {"raised": False}

    def interrupt_once(self, timeout=None):
        if not state["raised"]:
            state["raised"] = True
            raise KeyboardInterrupt
        return original_wait(self, timeout=timeout)

    monkeypatch.setattr(subprocess.Popen, "wait", interrupt_once)

    started = time.monotonic()
    with pytest.raises(KeyboardInterrupt):
        runner.run("sleep 30")
    assert time.monotonic() - started < 2.0


def test_output_truncation_marker_and_length_cap(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    runner = make_runner(root, max_output_chars=120)

    text = "\n".join(f"line-{index}" for index in range(80))
    result = runner.run(f"printf '%s\\n' {shlex.quote(text)}")

    assert result.truncated is True
    rendered, truncated = render_command_output(
        result.stdout, result.stderr, max_output_chars=120
    )
    assert truncated is True
    assert len(rendered) <= 120
    assert rendered.startswith("line-0\nline-1")
    assert "\n\n... [" in rendered
    assert " lines truncated] ..." in rendered
    assert rendered.endswith(" lines truncated] ...")

    short = runner.run("echo short")
    assert short.truncated is False
    assert render_command_output(
        short.stdout, short.stderr, max_output_chars=120
    ) == ("short", False)


def test_environment_mapping_is_used_for_child_process(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    env = {"PATH": os.environ.get("PATH", ""), "ONLY_VALUE": "provided"}
    runner = make_runner(root, env=env)

    result = runner.run('echo "${ONLY_VALUE:-missing}:${DEEPSEEK_API_KEY:-none}"')

    assert result.exit_code == 0
    assert result.stdout == "provided:none"


def test_command_start_failures_raise_start_error(tmp_path):
    missing = tmp_path / "missing"
    runner = make_runner(missing)
    with pytest.raises(CommandStartError):
        runner.run("echo hi")

    root = tmp_path / "ws"
    root.mkdir()
    bad_shell = CommandRunner(root, env=dict(os.environ), shell="/no/such/shell")
    with pytest.raises(CommandStartError):
        bad_shell.run("echo hi")


def test_rejects_invalid_timeout_values(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    runner = make_runner(root)
    for value in (0, -1, True, False, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            runner.run("echo hi", timeout_ms=value)


def test_environment_overrides_for_timeouts_and_output_limit(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    env = {
        "PATH": os.environ.get("PATH", ""),
        "BASH_DEFAULT_TIMEOUT_MS": "500",
        "BASH_MAX_TIMEOUT_MS": "800",
        "BASH_MAX_OUTPUT_LENGTH": "120",
    }
    runner = CommandRunner(root, env=env)

    assert runner.max_output_chars == 120
    clamped = runner.run("echo hi", timeout_ms=5000)
    assert clamped.exit_code == 0
    assert clamped.timeout_ms == 800
    assert clamped.timeout_clamped is True

    default_used = runner.run("echo hi")
    assert default_used.timeout_ms == 500
    assert default_used.timeout_clamped is False


def test_invalid_environment_overrides_fall_back_and_output_cap_applies(
    tmp_path,
):
    root = tmp_path / "ws"
    root.mkdir()
    env = {
        "PATH": os.environ.get("PATH", ""),
        "BASH_DEFAULT_TIMEOUT_MS": "invalid",
        "BASH_MAX_TIMEOUT_MS": "0",
        "BASH_MAX_OUTPUT_LENGTH": "999999",
    }
    runner = CommandRunner(root, env=env)

    assert runner.max_output_chars == MAX_OUTPUT_CHARS_ENV_CAP
    result = runner.run("true", timeout_ms=10**9)
    assert result.timeout_ms == MAX_COMMAND_TIMEOUT_MS
    assert result.timeout_clamped is True


def test_explicit_command_policy_overrides_environment(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    env = {
        "PATH": os.environ.get("PATH", ""),
        "BASH_DEFAULT_TIMEOUT_MS": "500",
        "BASH_MAX_TIMEOUT_MS": "800",
        "BASH_MAX_OUTPUT_LENGTH": "120",
    }
    runner = CommandRunner(
        root,
        env=env,
        default_timeout_ms=60,
        max_timeout_ms=100,
        max_output_chars=80,
    )

    assert runner.max_output_chars == 80
    result = runner.run("echo hi", timeout_ms=500)
    assert result.timeout_ms == 100
    assert result.timeout_clamped is True


def test_env_max_timeout_not_below_default(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    env = {
        "PATH": os.environ.get("PATH", ""),
        "BASH_DEFAULT_TIMEOUT_MS": "900",
        "BASH_MAX_TIMEOUT_MS": "300",
    }
    runner = CommandRunner(root, env=env)
    result = runner.run("echo hi")
    assert result.timeout_ms == 900
    assert result.timeout_clamped is False
