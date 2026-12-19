"""Edit 工具:按精确字符串替换修改文件。"""
from tools._util import resolve_path
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

TOOL = ToolSpec(
    name="Edit",
    description="在文件中把 old_string 精确替换为 new_string。old_string 必须与文件内容完全一致;默认要求唯一匹配,除非 replace_all=true。修改前应先用 Read 查看文件。",
    parameters={
        "type": "object",
        "properties": {
            "file_path": {"type": "string", "description": "要修改的文件路径"},
            "old_string": {"type": "string", "description": "要替换的原文,必须精确匹配"},
            "new_string": {"type": "string", "description": "替换后的新文本"},
            "replace_all": {
                "type": "boolean",
                "description": "是否替换全部匹配,默认 false",
            },
        },
        "required": ["file_path", "old_string", "new_string"],
    },
    read_only=False,
)


def edit(
    file_path: str,
    old_string: str,
    new_string: str,
    replace_all: bool = False,
) -> ToolResult:
    """精确替换文件中的文本。"""
    if not old_string:
        return ToolResult.failure("old_string 不能为空")
    if old_string == new_string:
        return ToolResult.failure("old_string 与 new_string 相同,无需修改")

    path = resolve_path(file_path)
    if not path.exists():
        return ToolResult.failure(f"文件不存在: {file_path}")
    if not path.is_file():
        return ToolResult.failure(f"不是文件: {file_path}")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return ToolResult.failure(f"读取文件失败: {exc}")

    count = text.count(old_string)
    if count == 0:
        return ToolResult.failure(f"未找到要替换的文本: {old_string[:80]}")
    if count > 1 and not replace_all:
        return ToolResult.failure(
            f"找到 {count} 处匹配,请提供更精确的 old_string 或设置 replace_all=true"
        )

    replacements = count if replace_all else 1
    updated = text.replace(old_string, new_string, -1 if replace_all else 1)
    try:
        path.write_text(updated, encoding="utf-8")
    except OSError as exc:
        return ToolResult.failure(f"写入文件失败: {exc}")
    return ToolResult.success({"file_path": str(path), "replacements": replacements})


register(TOOL, edit)
