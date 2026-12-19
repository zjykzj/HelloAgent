"""Write 工具:创建或覆盖文件。"""
from tools._util import resolve_path
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

TOOL = ToolSpec(
    name="Write",
    description="创建新文件或覆盖已有文件的完整内容。自动创建缺失的父目录;修改已有文件时优先考虑 Edit。",
    parameters={
        "type": "object",
        "properties": {
            "file_path": {"type": "string", "description": "目标文件路径"},
            "content": {"type": "string", "description": "要写入的完整文本内容"},
        },
        "required": ["file_path", "content"],
    },
    read_only=False,
)


def write(file_path: str, content: str) -> ToolResult:
    """写入文件(覆盖)。"""
    path = resolve_path(file_path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except OSError as exc:
        return ToolResult.failure(f"写入文件失败: {exc}")
    return ToolResult.success(
        {"file_path": str(path), "bytes_written": len(content.encode("utf-8"))}
    )


register(TOOL, write)
