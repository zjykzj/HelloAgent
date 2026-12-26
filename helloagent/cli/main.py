"""v2.0 工作区 Agent 交互式 CLI。"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Callable, Sequence, TextIO

try:
    import readline as _readline
except ImportError:  # pragma: no cover - platform-dependent
    _readline = None

from helloagent.agent import Agent, AgentError
from helloagent.cli.terminal_approver import TerminalApprover
from helloagent.config import ConfigError, Settings, load_settings
from helloagent.llm import LLMError
from helloagent.startup import build_agent

_PROMPT = "› "
_COLOR_PROMPT = f"\033[1;36m{_PROMPT}\033[0m"
_CLEAR_LINE = "\x1b[1A\r\x1b[2K"


def _is_tty(stream: TextIO) -> bool:
    isatty = getattr(stream, "isatty", None)
    if not callable(isatty) or not isatty():
        return False
    return os.environ.get("TERM", "") != "dumb"


def _supports_color(stream: TextIO) -> bool:
    return _is_tty(stream) and "NO_COLOR" not in os.environ


def _prompt_for(out: TextIO, terminal_input: bool) -> str:
    if terminal_input and _readline is not None and _supports_color(out):
        return _COLOR_PROMPT
    return _PROMPT


def _print_startup_header(settings: Settings) -> None:
    out = sys.stdout
    if _supports_color(out):
        out.write(
            f"\033[1mHelloAgent\033[0m · {settings.model} · "
            f"{settings.workspace_root}\n\n"
        )
    else:
        out.write(
            f"HelloAgent · {settings.model} · "
            f"{settings.workspace_root}\n\n"
        )
    out.flush()


def _normalize_input(line: str) -> str:
    """将终端可能以 surrogateescape 解码的行还原为可 UTF-8 编码的文本。"""
    try:
        line.encode("utf-8")
        return line
    except UnicodeEncodeError:
        pass
    try:
        raw = line.encode("utf-8", errors="surrogateescape")
    except UnicodeEncodeError:
        return line.encode("utf-8", errors="replace").decode("utf-8")
    return raw.decode("utf-8", errors="replace")


def run_chat(
    agent: Agent,
    *,
    input_fn: Callable[[], str] | None = None,
    output: TextIO | None = None,
    error: TextIO | None = None,
) -> int:
    """运行交互输入循环；返回进程退出码。"""
    reader = input if input_fn is None else input_fn
    out = sys.stdout if output is None else output
    err = sys.stderr if error is None else error
    terminal_input = input_fn is None and output is None
    tty_terminal = terminal_input and _is_tty(out)
    prompt = _prompt_for(out, terminal_input)

    def read_line() -> str:
        if terminal_input:
            return input(prompt)
        out.write(_PROMPT)
        out.flush()
        return reader()

    try:
        while True:
            try:
                line = read_line()
            except (EOFError, KeyboardInterrupt):
                out.write("\n")
                out.flush()
                return 0

            message = _normalize_input(line).strip()
            if not message:
                if tty_terminal:
                    out.write(_CLEAR_LINE)
                    out.flush()
                continue
            if message.lower() in {"exit", "quit"}:
                out.write("\n")
                out.flush()
                return 0

            try:
                response = agent.chat(message)
            except (LLMError, AgentError, ValueError) as exc:
                err.write(f"错误: {exc}\n")
                err.flush()
                continue

            if response.text:
                out.write(response.text + "\n\n")
                out.flush()
    except KeyboardInterrupt:
        out.write("\n")
        out.flush()
        return 0


def main(argv: Sequence[str] | None = None) -> int:
    """解析参数、加载配置、构建 Agent 并启动交互循环。"""
    parser = argparse.ArgumentParser(
        prog="helloagent", description="HelloAgent 工作区 Agent"
    )
    parser.add_argument(
        "--workspace",
        metavar="DIR",
        default=None,
        help="工作区根目录（默认当前目录）",
    )
    args = parser.parse_args(argv)

    try:
        settings = load_settings(workspace=args.workspace)
    except ConfigError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 1

    approver = TerminalApprover()
    agent = build_agent(settings, approver=approver)
    _print_startup_header(settings)
    return run_chat(agent)
