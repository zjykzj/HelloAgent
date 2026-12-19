"""Glob 工具：按模式查找文件。"""
from __future__ import annotations

from tools._util import resolve_path
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

MAX_MATCHES = 200

TOOL = ToolSpec(
    name="Glob",
    description="按 glob 模式查找文件（支持 ** 递归），返回相对路径列表。用于快速定位文件。",
    parameters={
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "glob 模式，例如 **/*.py"},
            "path": {"type": "string", "description": "搜索根目录，默认当前工作目录"},
        },
        "required": ["pattern"],
    },
)


def glob(pattern: str, path: str = ".") -> ToolResult:
    """查找匹配的文件。"""
    try:
        root = resolve_path(path).resolve()
        if not root.exists():
            return ToolResult.failure(f"路径不存在: {path}")
        if not root.is_dir():
            return ToolResult.failure(f"不是目录: {path}")
        candidates = sorted(p for p in root.glob(pattern) if p.is_file())
    except (TypeError, ValueError, NotImplementedError) as exc:
        return ToolResult.failure(f"无效的模式: {exc}")
    except OSError as exc:
        return ToolResult.failure(f"查找文件失败: {exc}")

    matches = [
        p.relative_to(root).as_posix() if p.is_relative_to(root) else p.as_posix()
        for p in candidates
    ]
    truncated = len(matches) > MAX_MATCHES
    return ToolResult.success({"matches": matches[:MAX_MATCHES], "truncated": truncated})


register(TOOL, glob)
