"""Read 工具：读取文件内容并附行号。"""
from __future__ import annotations

from tools._util import resolve_path, truncate
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

MAX_LIMIT = 2000

TOOL = ToolSpec(
    name="Read",
    description="读取文件内容，返回带行号的文本。可用 offset/limit 读取部分内容。",
    parameters={
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "要读取的文件路径（相对当前工作目录或绝对路径）",
            },
            "offset": {
                "type": "integer",
                "description": "起始行号（从 1 开始），默认 1",
            },
            "limit": {
                "type": "integer",
                "description": "最多读取的行数，默认 2000，最大 2000",
            },
        },
        "required": ["file_path"],
    },
)


def read(file_path: str, offset: int = 1, limit: int = MAX_LIMIT) -> ToolResult:
    """读取文件并返回带行号的内容。"""
    try:
        start = max(1, int(offset))
        limit_value = max(1, min(int(limit), MAX_LIMIT))
    except (TypeError, ValueError):
        return ToolResult.failure("参数错误: offset/limit 必须是整数")

    path = resolve_path(file_path)
    if not path.exists():
        return ToolResult.failure(f"文件不存在: {file_path}")
    if not path.is_file():
        return ToolResult.failure(f"不是文件: {file_path}")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return ToolResult.failure(f"读取文件失败: {exc}")

    lines = text.splitlines()
    total_lines = len(lines)
    selected = lines[start - 1 : start - 1 + limit_value]
    end_line = start + len(selected) - 1 if selected else start - 1
    content = "\n".join(
        f"{line_no}\t{line}" for line_no, line in enumerate(selected, start=start)
    )
    content, truncated = truncate(content)
    return ToolResult.success(
        {
            "file_path": str(path),
            "total_lines": total_lines,
            "start_line": start,
            "end_line": end_line,
            "content": content,
            "truncated": truncated,
        }
    )


register(TOOL, read)
