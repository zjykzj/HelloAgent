"""Grep 工具:在文件中按正则搜索内容。"""
import re
from pathlib import Path

from tools._util import resolve_path
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

MAX_MATCHES = 100
MAX_LINE_CHARS = 200

TOOL = ToolSpec(
    name="Grep",
    description="在目录下的文件中按正则表达式搜索内容,返回匹配的文件、行号与行文本。用于查找代码或文本位置。",
    parameters={
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "正则表达式"},
            "path": {"type": "string", "description": "搜索根目录,默认当前工作目录"},
            "glob": {
                "type": "string",
                "description": "文件名过滤 glob,默认 **/*",
            },
        },
        "required": ["pattern"],
    },
    read_only=True,
)


def grep(pattern: str, path: str = ".", glob: str = "**/*") -> ToolResult:
    """在文件中搜索正则匹配。"""
    try:
        regex = re.compile(pattern)
    except re.error as exc:
        return ToolResult.failure(f"无效的正则表达式: {exc}")

    try:
        root = resolve_path(path).resolve()
        if not root.exists():
            return ToolResult.failure(f"路径不存在: {path}")
        if not root.is_dir():
            return ToolResult.failure(f"不是目录: {path}")
        files = sorted(p for p in root.glob(glob) if p.is_file())
    except (ValueError, NotImplementedError) as exc:
        return ToolResult.failure(f"无效的 glob 模式: {exc}")
    except OSError as exc:
        return ToolResult.failure(f"搜索文件失败: {exc}")

    matches: list[dict] = []
    truncated = False
    for file_path in files:
        try:
            text = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        relative = (
            file_path.relative_to(root).as_posix()
            if file_path.is_relative_to(root)
            else file_path.as_posix()
        )
        for line_no, line in enumerate(text.splitlines(), start=1):
            if regex.search(line):
                matches.append(
                    {
                        "file": relative,
                        "line": line_no,
                        "text": line.strip()[:MAX_LINE_CHARS],
                    }
                )
                if len(matches) >= MAX_MATCHES:
                    truncated = True
                    break
        if truncated:
            break

    return ToolResult.success({"matches": matches, "truncated": truncated})


register(TOOL, grep)
