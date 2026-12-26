"""编排层与交互层共享的数据类型。"""
from __future__ import annotations

from dataclasses import dataclass, field

from tools.spec import ToolResult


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
