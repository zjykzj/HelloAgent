"""工具网关：注册、Schema 汇总、元数据查询与按名调度。

编排层与应用层之间唯一的耦合点：
- register：工具文件在 import 时自注册
- get_schemas：汇总工具契约并转成 Function Calling 协议格式
- get_spec：按名查询工具元数据
- call：按名调度执行；任何失败都返回失败 ToolResult，不抛异常
"""
from __future__ import annotations

from typing import Any, Callable

from tools.spec import ToolResult, ToolSpec

# name -> (spec, fn)
_registry: dict[str, tuple[ToolSpec, Callable[..., ToolResult]]] = {}


def register(spec: ToolSpec, fn: Callable[..., ToolResult]) -> None:
    """注册一个工具；工具文件在 import 时调用。"""
    if spec.name in _registry:
        raise ValueError(f"工具名重复: {spec.name}")
    _registry[spec.name] = (spec, fn)


def get_schemas() -> list[dict]:
    """返回所有工具契约，OpenAI / DeepSeek Function Calling 协议格式。"""
    return [
        {
            "type": "function",
            "function": {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters,
            },
        }
        for spec, _ in _registry.values()
    ]


def get_spec(name: str) -> ToolSpec | None:
    """按工具名查询元数据；未注册返回 None。"""
    entry = _registry.get(name)
    return entry[0] if entry is not None else None


def call(name: str, arguments: dict[str, Any]) -> ToolResult:
    """按名调度执行工具；失败一律返回 ok=False 的 ToolResult。"""
    entry = _registry.get(name)
    if entry is None:
        return ToolResult.failure(f"未知工具: {name}")
    if not isinstance(arguments, dict):
        return ToolResult.failure("参数错误: 参数必须是 JSON 对象")

    _, fn = entry
    try:
        result = fn(**arguments)
    except TypeError as exc:
        return ToolResult.failure(f"参数错误: {exc}")
    except Exception as exc:
        return ToolResult.failure(f"工具执行失败: {exc}")

    if not isinstance(result, ToolResult):
        return ToolResult.failure(
            f"工具执行失败: 返回值不是 ToolResult（{type(result).__name__}）"
        )
    return result
