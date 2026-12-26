"""CountWords 工具：统计给定文本中的单词数量。"""
from __future__ import annotations

from tools.registry import register
from tools.spec import ToolResult, ToolSpec

TOOL = ToolSpec(
    name="count_words",
    description="统计给定文本中的单词数量。当用户询问一段文本包含多少个单词时使用。",
    parameters={
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "待统计的文本",
            },
        },
        "required": ["text"],
    },
)


def count_words(text: str) -> ToolResult:
    """按空白分词统计单词数量。"""
    if not isinstance(text, str):
        return ToolResult.failure("参数错误: text 必须是字符串")
    return ToolResult.success({"count": len(text.split())})


register(TOOL, count_words)
