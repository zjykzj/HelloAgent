"""工具层共用辅助函数：输出截断与路径解析。"""
from __future__ import annotations

from pathlib import Path

MAX_OUTPUT_CHARS = 12000
TRUNCATE_MARKER = "\n...[已截断]"


def truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> tuple[str, bool]:
    """截断过长文本；返回（文本，是否截断）。"""
    if len(text) <= limit:
        return text, False
    keep = max(0, limit - len(TRUNCATE_MARKER))
    return text[:keep] + TRUNCATE_MARKER, True


def resolve_path(path: str) -> Path:
    """展开 ~ 并相对当前工作目录解析路径。"""
    return Path(path).expanduser()
