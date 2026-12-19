"""v1.0 最小交互式 CLI。"""
from __future__ import annotations

import sys
from typing import Callable, TextIO

try:
    import readline as _readline
except ImportError:  # pragma: no cover - platform-dependent
    _readline = None

from helloagent.agent import Agent, AgentError
from helloagent.config import ConfigError, load_settings
from helloagent.llm import LLMClient, LLMError

_PROMPT = "你> "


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

    def read_line() -> str:
        if terminal_input:
            return input(_PROMPT)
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
                out.write(response.text + "\n")
                out.flush()
    except KeyboardInterrupt:
        out.write("\n")
        out.flush()
        return 0


def main() -> int:
    """加载配置、构建 Agent 并启动交互循环。"""
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 1

    llm = LLMClient(settings)
    agent = Agent(llm, max_tool_rounds=settings.max_tool_rounds)
    return run_chat(agent)
