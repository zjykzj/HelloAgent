"""工具网关：注册、Schema 汇总、按名调度与结果截断。

编排层与应用层之间唯一的耦合点：
- register：工具文件在 import 时自注册
- schemas：汇总工具契约并转成 Function Calling 协议格式
- call：按名调度执行；任何失败都返回失败 ToolResult，不抛异常
"""
from __future__ import annotations

import json
from typing import Any, Callable

from tools.spec import MAX_RESULT_CHARS, TRUNCATE_MARKER, ToolResult, ToolSpec

# name -> (spec, fn)
_registry: dict[str, tuple[ToolSpec, Callable[..., ToolResult]]] = {}


def register(spec: ToolSpec, fn: Callable[..., ToolResult]) -> None:
    """注册一个工具；工具文件在 import 时调用。"""
    if spec.name in _registry:
        raise ValueError(f"工具名重复: {spec.name}")
    _registry[spec.name] = (spec, fn)


def schemas() -> list[dict]:
    """返回所有工具契约，Function Calling 协议格式。"""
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


def requires_approval(name: str) -> bool:
    """返回工具说明中的程序侧确认要求；未知工具返回 False。"""
    entry = _registry.get(name)
    return bool(entry is not None and entry[0].requires_approval)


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
    return _apply_limit(result)


def _apply_limit(result: ToolResult) -> ToolResult:
    """对合法工具结果统一执行长度上限检查与截断。"""
    text = _result_text(result)
    if len(text) <= MAX_RESULT_CHARS:
        return result

    keep = max(0, MAX_RESULT_CHARS - len(TRUNCATE_MARKER))
    clipped = text[:keep]
    if result.ok:
        return ToolResult(
            ok=True,
            data=clipped,
            truncated=True,
            metadata=result.metadata,
        )
    return ToolResult(
        ok=False,
        error=clipped,
        truncated=True,
        metadata=result.metadata,
    )


def _result_text(result: ToolResult) -> str:
    if result.ok:
        if isinstance(result.data, str):
            return result.data
        try:
            return json.dumps(result.data, ensure_ascii=False)
        except (TypeError, ValueError):
            return str(result.data)
    return result.error
