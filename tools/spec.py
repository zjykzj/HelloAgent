"""工具契约定义:应用层对编排层暴露的接口类型。"""
from dataclasses import dataclass
from typing import Any


@dataclass
class ToolSpec:
    """一个工具的元数据契约:名字、描述、参数 JSON Schema。

    LLM 依据 description 决定何时调用、依据 parameters 生成调用参数。
    """

    name: str
    description: str
    parameters: dict  # JSON Schema(object)


@dataclass
class ToolResult:
    """工具执行结果。

    ok=True 时 data 为结果数据(v1 为数字,将来可为指标 JSON / 产物路径);
    ok=False 时 error 为错误消息,回传给 LLM 由其向用户解释。
    """

    ok: bool
    data: Any = None
    error: str = ""
    # v2 预留:artifact_paths: list[str] | None = None

    @classmethod
    def success(cls, data: Any) -> "ToolResult":
        return cls(ok=True, data=data)

    @classmethod
    def failure(cls, error: str) -> "ToolResult":
        return cls(ok=False, error=error)
