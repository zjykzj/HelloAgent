"""减法工具:实现函数 + 工具契约,import 时自注册。"""
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

TOOL = ToolSpec(
    name="subtract",
    description="计算两个数的差。当用户要求两个数相减时使用。",
    parameters={
        "type": "object",
        "properties": {
            "a": {"type": "number", "description": "被减数"},
            "b": {"type": "number", "description": "减数"},
        },
        "required": ["a", "b"],
    },
)


def subtract(a: float, b: float) -> ToolResult:
    """计算两个数的差。"""
    return ToolResult.success(a - b)


register(TOOL, subtract)
