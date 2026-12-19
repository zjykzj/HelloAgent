"""编排层与交互层共享的数据类型与事件契约。"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from tools.spec import ToolResult, ToolSpec


class PermissionDecision(str, Enum):
    """工具执行前的权限决策。"""

    ALLOW_ONCE = "allow_once"
    ALLOW_ALWAYS = "allow_always"
    DENY = "deny"


PermissionHandler = Callable[[ToolSpec, dict], PermissionDecision]


@dataclass
class ToolCallRecord:
    """一次工具调用的过程记录(可观测性)。"""

    name: str
    arguments: dict
    result: ToolResult
    elapsed: float  # 秒


@dataclass
class AgentResponse:
    """Agent 一轮对话的最终回复。"""

    text: str
    steps: list[ToolCallRecord] = field(default_factory=list)


@dataclass(frozen=True)
class TextDelta:
    """模型流式输出的文本增量。"""

    text: str


@dataclass(frozen=True)
class ToolStart:
    """工具确认允许后、开始执行前发出的事件。"""

    name: str
    arguments: dict


@dataclass(frozen=True)
class ToolEnd:
    """工具执行结束(含被拒绝的情况)后发出的事件。"""

    record: ToolCallRecord


AgentEvent = TextDelta | ToolStart | ToolEnd
EventCallback = Callable[[AgentEvent], None]
