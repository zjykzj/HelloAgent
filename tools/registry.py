"""工具网关:注册、schema 汇总、元数据查询、调度执行。

编排层与应用层之间唯一的耦合点:
- register:工具文件在 import 时自注册
- get_schemas:汇总所有工具契约,转成 FC 协议格式给 LLM
- get_spec:按名查询工具元数据(供权限判断)
- call:按名调度执行;未知工具 / 非法参数一律返回失败结果,不抛异常
"""
from typing import Any, Callable

from tools.spec import ToolResult, ToolSpec

# name -> (spec, fn)
_registry: dict[str, tuple[ToolSpec, Callable[..., ToolResult]]] = {}


def register(spec: ToolSpec, fn: Callable[..., ToolResult]) -> None:
    """注册一个工具。工具文件在 import 时调用,完成自注册。"""
    if spec.name in _registry:
        raise ValueError(f"工具名重复: {spec.name}")
    _registry[spec.name] = (spec, fn)


def get_schemas() -> list[dict]:
    """返回所有工具契约,OpenAI/DeepSeek FC 协议格式,供 LLM 使用。"""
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
    """按工具名查询元数据;未注册返回 None。"""
    entry = _registry.get(name)
    return entry[0] if entry is not None else None


def call(name: str, arguments: dict[str, Any]) -> ToolResult:
    """按名调度执行工具。失败一律以 ToolResult(ok=False) 返回,不抛异常。"""
    entry = _registry.get(name)
    if entry is None:
        return ToolResult.failure(f"未知工具: {name}")
    _, fn = entry
    try:
        return fn(**arguments)
    except TypeError as exc:
        # 模型给出的参数缺失/多余/类型不对时,fn(**arguments) 抛 TypeError
        return ToolResult.failure(f"参数错误: {exc}")
    except Exception as exc:  # 工具内部未预期错误,兜底
        return ToolResult.failure(f"工具执行失败: {exc}")
