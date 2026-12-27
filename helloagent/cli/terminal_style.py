"""终端 TTY 检测与 ANSI 样式辅助。"""
from __future__ import annotations

import os
from typing import TextIO

PROMPT = "› "
RICH_PROMPT = "❯ "
BASH_PROMPT = "! "
COLOR_PROMPT = f"\033[1;36m{PROMPT}\033[0m"
COLOR_RICH_PROMPT = f"\033[1;36m{RICH_PROMPT}\033[0m"
COLOR_BASH_PROMPT = f"\033[1;35m{BASH_PROMPT}\033[0m"
BASH_COLOR = "\033[35m"
CLEAR_LINE = "\x1b[1A\r\x1b[2K"
BOLD = "\033[1m"
DIM = "\033[2m"
ITALIC = "\033[3m"
CYAN = "\033[36m"
GREEN = "\033[32m"
RED = "\033[31m"
BRAND_COLOR = "\033[38;5;208m"
TOOL_HEADER_COLOR = "\033[1;36m"
CONFIRM_COLOR = "\033[1;33m"
WARNING_COLOR = "\033[1;33m"
RESET = "\033[0m"


def is_tty(stream: TextIO) -> bool:
    isatty = getattr(stream, "isatty", None)
    if not callable(isatty) or not isatty():
        return False
    return os.environ.get("TERM", "") != "dumb"


def supports_color(stream: TextIO) -> bool:
    return is_tty(stream) and "NO_COLOR" not in os.environ


def style(text: str, code: str, stream: TextIO) -> str:
    if not supports_color(stream):
        return text
    return f"{code}{text}{RESET}"
