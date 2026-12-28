"""终端 Markdown 渲染：支持流式输入与常用结构。"""
from __future__ import annotations

import re
import unicodedata

from helloagent.cli.terminal_style import BOLD, CYAN, DIM, RESET

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_UNORDERED_RE = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_ORDERED_RE = re.compile(r"^(\s*\d+\.)\s+(.*)$")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_INLINE_CODE_RE = re.compile(r"(`[^`]+`)")
_SEPARATOR_CELL_RE = re.compile(r"^:?-{3,}:?$")
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def _display_width(text: str) -> int:
    width = 0
    for char in text:
        if unicodedata.combining(char):
            continue
        if unicodedata.east_asian_width(char) in {"W", "F"}:
            width += 2
        else:
            width += 1
    return width


class StreamingMarkdownRenderer:
    """把 Markdown 文本转换成适合终端阅读的增量输出。"""

    def __init__(self, *, color: bool = False) -> None:
        self._color = color
        self._line_buffer = ""
        self._in_code = False
        self._table_lines: list[str] = []

    def feed(self, text: str) -> str:
        """接收一段文本，返回已可输出的渲染结果。"""
        if not text:
            return ""
        self._line_buffer += text
        outputs: list[str] = []
        while "\n" in self._line_buffer:
            line, self._line_buffer = self._line_buffer.split("\n", 1)
            outputs.append(self._consume_line(line))
        return "".join(outputs)

    def flush(self) -> str:
        """输出尚未结束的当前行、表格与代码块状态。"""
        outputs: list[str] = []
        if self._line_buffer:
            outputs.append(self._consume_line(self._line_buffer))
            self._line_buffer = ""
        outputs.append(self._flush_table_lines())
        self._in_code = False
        return "".join(outputs)

    def _consume_line(self, line: str) -> str:
        line = line.rstrip("\r")
        if self._in_code:
            if line.strip().startswith("```"):
                self._in_code = False
                return ""
            return self._style(line, f"{DIM}{CYAN}") + "\n"

        if line.strip().startswith("```"):
            prefix = self._flush_table_lines()
            self._in_code = True
            return prefix

        if "|" in line:
            self._table_lines.append(line)
            return ""

        prefix = self._flush_table_lines()
        return prefix + self._render_normal_line(line)

    def _render_normal_line(self, line: str) -> str:
        heading = _HEADING_RE.match(line)
        if heading:
            return self._style(heading.group(2).strip(), f"{BOLD}{CYAN}") + "\n"

        unordered = _UNORDERED_RE.match(line)
        if unordered:
            indent, content = unordered.groups()
            return f"{indent}• {self._render_inline(content)}\n"

        ordered = _ORDERED_RE.match(line)
        if ordered:
            marker, content = ordered.groups()
            return f"{marker} {self._render_inline(content)}\n"

        return self._render_inline(line) + "\n"

    def _render_inline(self, text: str) -> str:
        parts = _INLINE_CODE_RE.split(text)
        rendered: list[str] = []
        for part in parts:
            if (
                len(part) >= 2
                and part.startswith("`")
                and part.endswith("`")
            ):
                rendered.append(self._style(part[1:-1], CYAN))
            else:
                rendered.append(
                    _BOLD_RE.sub(
                        lambda match: self._style(match.group(1), BOLD),
                        part,
                    )
                )
        return "".join(rendered)

    def _flush_table_lines(self) -> str:
        if not self._table_lines:
            return ""
        lines = self._table_lines
        self._table_lines = []
        if self._is_table(lines):
            return self._render_table(lines)
        return "".join(self._render_normal_line(line) for line in lines)

    @staticmethod
    def _split_row(line: str) -> list[str]:
        stripped = line.strip()
        if stripped.startswith("|"):
            stripped = stripped[1:]
        if stripped.endswith("|"):
            stripped = stripped[:-1]
        return [cell.strip() for cell in stripped.split("|")]

    def _is_table(self, lines: list[str]) -> bool:
        if len(lines) < 2:
            return False
        if "|" not in lines[0] or "|" not in lines[1]:
            return False
        cells = self._split_row(lines[1])
        if not cells:
            return False
        return all(_SEPARATOR_CELL_RE.match(cell) for cell in cells)

    def _render_table(self, lines: list[str]) -> str:
        header = self._split_row(lines[0])
        data_rows = [self._split_row(line) for line in lines[2:]]
        all_rows = [header, *data_rows]
        columns = max((len(row) for row in all_rows), default=0)
        if columns == 0:
            return ""
        for row in all_rows:
            row.extend([""] * (columns - len(row)))

        def visible_width(raw: str) -> int:
            rendered = self._render_inline(raw)
            return _display_width(_ANSI_RE.sub("", rendered))

        widths = [
            max(visible_width(row[index]) for row in all_rows)
            for index in range(columns)
        ]

        def format_row(row: list[str], *, header_row: bool = False) -> str:
            cells: list[str] = []
            for index in range(columns):
                raw = row[index]
                styled = self._render_inline(raw)
                if header_row:
                    styled = self._style(styled, BOLD)
                width = _display_width(_ANSI_RE.sub("", styled))
                styled += " " * max(0, widths[index] - width)
                cells.append(styled)
            return "│ " + " │ ".join(cells) + " │\n"

        top = "┌" + "┬".join("─" * (width + 2) for width in widths) + "┐\n"
        middle = "├" + "┼".join("─" * (width + 2) for width in widths) + "┤\n"
        bottom = "└" + "┴".join("─" * (width + 2) for width in widths) + "┘\n"
        outputs = [top, format_row(header, header_row=True), middle]
        for row in data_rows:
            outputs.append(format_row(row))
        outputs.append(bottom)
        return "".join(outputs)

    def _style(self, text: str, code: str) -> str:
        if not self._color:
            return text
        return f"{code}{text}{RESET}"
