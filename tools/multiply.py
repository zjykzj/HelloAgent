"""乘法工具:实现函数 + 工具契约,import 时自注册。"""
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

TOOL = ToolSpec(
    name="multiply",
    description="计算两个数的积。当用户要求两个数相乘时使用。",
    parameters={
        "type": "object",
        "properties": {
            "a": {"type": "number", "description": "第一个因数"},
            "b": {"type": "number", "description": "第二个因数"},
        },
        "required": ["a", "b"],
    },
)


def multiply(a: float, b: float) -> ToolResult:
    """计算两个数的积。"""
    return ToolResult.success(a * b)


register(TOOL, multiply)
