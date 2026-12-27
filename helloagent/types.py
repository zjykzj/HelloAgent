"""编排层与交互层共享的数据类型与用户 shell 上下文格式。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from tools.spec import ToolResult

_SHELL_CONTEXT_RE = re.compile(
    r"^<bash-input>(.*?)</bash-input>\n"
    r"<bash-stdout>(.*?)</bash-stdout>"
    r"<bash-stderr>(.*?)</bash-stderr>$",
    re.DOTALL,
)


def format_shell_context(command: str, result: ToolResult) -> str:
    """把用户直接执行的命令与结果格式化为模型可见的 user 消息内容。"""
    if result.ok:
        stdout = (
            result.data if isinstance(result.data, str) else str(result.data)
        )
        stderr = ""
    else:
        stdout = ""
        stderr = result.error
    return (
        f"<bash-input>{command}</bash-input>\n"
        f"<bash-stdout>{stdout}</bash-stdout>"
        f"<bash-stderr>{stderr}</bash-stderr>"
    )


def parse_shell_context(content: object) -> tuple[str, str, str] | None:
    """解析用户 shell 上下文消息；不是该格式时返回 None。"""
    if not isinstance(content, str):
        return None
    match = _SHELL_CONTEXT_RE.match(content)
    if match is None:
        return None
    return match.group(1), match.group(2), match.group(3)


@dataclass
class ToolCallRecord:
    """一次工具调用的过程记录。"""

    call_id: str
    name: str
    arguments: dict
    result: ToolResult
    approval: str = "not_required"


@dataclass
class AgentResponse:
    """Agent 一轮对话的最终回复。"""

    text: str
    steps: list[ToolCallRecord] = field(default_factory=list)
