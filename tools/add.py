"""加法工具:实现函数 + 工具契约,import 时自注册。"""
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

TOOL = ToolSpec(
    name="add",
    description="计算两个数的和。当用户要求两个数相加时使用。",
    parameters={
        "type": "object",
        "properties": {
            "a": {"type": "number", "description": "第一个加数"},
            "b": {"type": "number", "description": "第二个加数"},
        },
        "required": ["a", "b"],
    },
)


def add(a: float, b: float) -> ToolResult:
    """计算两个数的和。"""
    return ToolResult.success(a + b)


register(TOOL, add)
