"""Agent 运行时发出的只读过程事件。"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from tools.spec import ToolResult


@dataclass(frozen=True)
class ModelRequestStarted:
    """一次模型请求开始。"""

    round_index: int
    message_count: int


@dataclass(frozen=True)
class TextDelta:
    """模型流式返回的一段文字。"""

    text: str


@dataclass(frozen=True)
class ModelRequestFinished:
    """一次模型请求正常结束。"""

    round_index: int
    duration_seconds: float
    has_tool_calls: bool


@dataclass(frozen=True)
class ToolCallStarted:
    """一次工具调用开始（在确认与执行之前发出）。"""

    call_id: str
    name: str
    arguments: dict
    requires_approval: bool


@dataclass(frozen=True)
class ToolCallFinished:
    """一次工具调用结束（包含被拒绝与失败的情况）。"""

    call_id: str
    name: str
    arguments: dict
    result: ToolResult
    approval: str
    duration_seconds: float


AgentEvent = (
    ModelRequestStarted
    | TextDelta
    | ModelRequestFinished
    | ToolCallStarted
    | ToolCallFinished
)

EventCallback = Callable[[AgentEvent], None]
