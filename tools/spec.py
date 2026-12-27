"""工具契约定义：应用层对编排层暴露的接口类型。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

MAX_RESULT_CHARS = 30000
TRUNCATE_MARKER = "\n...[已截断]"


@dataclass(frozen=True)
class ToolSpec:
    """工具的元数据契约：名字、描述、参数 JSON Schema 与确认要求。"""

    name: str
    description: str
    parameters: dict
    requires_approval: bool = False


@dataclass
class ToolResult:
    """工具执行结果。

    ok=True 时 data 为结果数据；
    ok=False 时 error 为错误消息，回传给 LLM 由其向用户解释；
    truncated=True 表示结果已被网关截断；
    metadata 为可选展示元数据，不序列化给模型。
    """

    ok: bool
    data: Any = None
    error: str = ""
    truncated: bool = False
    metadata: dict | None = None

    @classmethod
    def success(
        cls,
        data: Any,
        *,
        truncated: bool = False,
        metadata: dict | None = None,
    ) -> "ToolResult":
        return cls(ok=True, data=data, truncated=truncated, metadata=metadata)

    @classmethod
    def failure(
        cls,
        error: str,
        *,
        truncated: bool = False,
        metadata: dict | None = None,
    ) -> "ToolResult":
        return cls(
            ok=False, error=error, truncated=truncated, metadata=metadata
        )
