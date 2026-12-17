"""除法工具:实现函数 + 工具契约,import 时自注册。"""
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

TOOL = ToolSpec(
    name="divide",
    description="计算两个数的商。当用户要求两个数相除时使用。",
    parameters={
        "type": "object",
        "properties": {
            "a": {"type": "number", "description": "被除数"},
            "b": {"type": "number", "description": "除数,不能为零"},
        },
        "required": ["a", "b"],
    },
)


def divide(a: float, b: float) -> ToolResult:
    """计算两个数的商。"""
    if b == 0:
        return ToolResult.failure("除数不能为零")
    return ToolResult.success(a / b)


register(TOOL, divide)
