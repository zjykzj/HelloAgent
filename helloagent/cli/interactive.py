"""交互式 shell mode 输入状态、终端行编辑与 transcript 折叠重绘。"""
from __future__ import annotations

import os
import select
import shutil
import sys
import termios
import tty
import unicodedata
from dataclasses import dataclass
from typing import Callable, TextIO

from helloagent.cli.renderer import format_shell_block
from helloagent.cli.terminal_style import (
    BASH_COLOR,
    BASH_PROMPT,
    COLOR_BASH_PROMPT,
    COLOR_RICH_PROMPT,
    DIM,
    RESET,
    RICH_PROMPT,
)
from tools.spec import ToolResult


def _char_width(char: str) -> int:
    if unicodedata.combining(char):
        return 0
    if unicodedata.east_asian_width(char) in {"W", "F"}:
        return 2
    return 1


def _display_width(text: str) -> int:
    return sum(_char_width(char) for char in text)


def _terminal_columns() -> int:
    return max(20, shutil.get_terminal_size((80, 24)).columns)


class LineEditorState:
    """纯状态机：管理 prompt/bash 模式与当前输入缓冲区。"""

    def __init__(self) -> None:
        self.mode = "prompt"
        self.buffer = ""
        self.cursor = 0

    def reset(self) -> None:
        self.mode = "prompt"
        self.buffer = ""
        self.cursor = 0

    def handle_key(self, key: str) -> str | None:
        if key == "ctrl+o":
            return "toggle"
        if key == "ctrl+d":
            if self.buffer == "":
                return "eof"
            return None
        if key == "escape":
            if self.buffer == "" and self.mode == "bash":
                self.mode = "prompt"
                return "redraw"
            return None
        if key == "enter":
            if self.mode == "bash" and not self.buffer.strip():
                return None
            return "submit"
        if key == "backspace":
            if self.buffer == "" and self.mode == "bash":
                self.mode = "prompt"
                self.cursor = 0
                return "redraw"
            if self.cursor > 0:
                self.buffer = (
                    self.buffer[: self.cursor - 1]
                    + self.buffer[self.cursor :]
                )
                self.cursor -= 1
                return "redraw"
            return None
        if key == "delete":
            if self.buffer == "" and self.mode == "bash":
                self.mode = "prompt"
                self.cursor = 0
                return "redraw"
            if self.cursor < len(self.buffer):
                self.buffer = (
                    self.buffer[: self.cursor]
                    + self.buffer[self.cursor + 1 :]
                )
                return "redraw"
            return None
        if key == "ctrl+u":
            if self.buffer == "" and self.mode == "bash":
                self.mode = "prompt"
                self.cursor = 0
                return "redraw"
            self.buffer = ""
            self.cursor = 0
            return "redraw"
        if key == "ctrl+w":
            if self.cursor == 0:
                return None
            start = self.cursor
            while start > 0 and self.buffer[start - 1].isspace():
                start -= 1
            while start > 0 and not self.buffer[start - 1].isspace():
                start -= 1
            self.buffer = self.buffer[:start] + self.buffer[self.cursor :]
            self.cursor = start
            return "redraw"
        if key == "left":
            if self.cursor > 0:
                self.cursor -= 1
                return "redraw"
            return None
        if key == "right":
            if self.cursor < len(self.buffer):
                self.cursor += 1
                return "redraw"
            return None
        if key == "home":
            if self.cursor != 0:
                self.cursor = 0
                return "redraw"
            return None
        if key == "end":
            if self.cursor != len(self.buffer):
                self.cursor = len(self.buffer)
                return "redraw"
            return None
        if (
            key == "!"
            and self.mode == "prompt"
            and self.buffer == ""
            and self.cursor == 0
        ):
            self.mode = "bash"
            return "redraw"
        if len(key) == 1 and key.isprintable():
            self.buffer = (
                self.buffer[: self.cursor] + key + self.buffer[self.cursor :]
            )
            self.cursor += 1
            return "redraw"
        return None


def build_prompt_frame(
    state: LineEditorState,
    *,
    width: int,
    color: bool,
) -> tuple[list[str], int]:
    """构造提示框行；返回 (行列表, 光标在提示行的 1-based 列)。"""
    rule_text = "─" * width
    if state.mode == "bash":
        rule = f"{BASH_COLOR}{rule_text}{RESET}" if color else rule_text
        prompt = COLOR_BASH_PROMPT if color else BASH_PROMPT
        hint_text = "  ! shell mode"
        hint = (
            f"{BASH_COLOR}{hint_text}{RESET}" if color else hint_text
        )
        lines = [rule, prompt + state.buffer, rule, hint]
        plain_prompt = BASH_PROMPT
    else:
        rule = f"{DIM}{rule_text}{RESET}" if color else rule_text
        prompt = COLOR_RICH_PROMPT if color else RICH_PROMPT
        lines = [rule, prompt + state.buffer, rule]
        plain_prompt = RICH_PROMPT
    cursor_col = (
        _display_width(plain_prompt)
        + _display_width(state.buffer[: state.cursor])
        + 1
    )
    return lines, cursor_col


class RawLineEditor:
    """交互 TTY 的轻量行编辑器：支持 shell mode 提示符与 Ctrl+O。"""

    def __init__(self, transcript: "InteractiveTranscript", *, color: bool = False) -> None:
        self._transcript = transcript
        self._color = color
        self._state = LineEditorState()
        self._drawn = False
        self._fd: int | None = None
        self._saved_attrs = None
        self._cbreak_active = False

    def start(self) -> None:
        if self._saved_attrs is not None:
            return
        fd = sys.stdin.fileno()
        self._fd = fd
        try:
            self._saved_attrs = termios.tcgetattr(fd)
        except termios.error:
            self._saved_attrs = None

    def _enter_cbreak(self) -> None:
        if (
            self._saved_attrs is None
            or self._fd is None
            or self._cbreak_active
        ):
            return
        try:
            try:
                tty.setcbreak(self._fd, termios.TCSADRAIN)
            except TypeError:
                tty.setcbreak(self._fd)
        except termios.error:
            return
        self._cbreak_active = True

    def _leave_cbreak(self) -> None:
        if (
            not self._cbreak_active
            or self._saved_attrs is None
            or self._fd is None
        ):
            return
        try:
            termios.tcsetattr(
                self._fd, termios.TCSADRAIN, self._saved_attrs
            )
        except termios.error:
            pass
        self._cbreak_active = False

    def close(self) -> None:
        self._leave_cbreak()
        self._saved_attrs = None
        self._fd = None

    @property
    def state(self) -> LineEditorState:
        return self._state

    def _write_ui(self, text: str) -> None:
        self._transcript.write_ui(text)

    def clear_frame(self) -> None:
        if not self._drawn:
            return
        self._write_ui("\r\x1b[1A\x1b[J")
        self._drawn = False

    def draw_frame(self) -> None:
        lines, cursor_col = build_prompt_frame(
            self._state,
            width=_terminal_columns(),
            color=self._color,
        )
        self._write_ui("\n".join(lines))
        rows_up = len(lines) - 2
        if rows_up > 0:
            self._write_ui(f"\x1b[{rows_up}A")
        self._write_ui("\r")
        if cursor_col > 1:
            self._write_ui(f"\x1b[{cursor_col}G")
        self._drawn = True

    def read_line(
        self,
        *,
        on_toggle: Callable[[], None] | None = None,
    ) -> tuple[str, str]:
        if self._saved_attrs is None:
            self.start()
        self._enter_cbreak()
        try:
            self._transcript.flush_pending()
            self.draw_frame()
            fd = self._fd if self._fd is not None else sys.stdin.fileno()
            while True:
                try:
                    first = os.read(fd, 1)
                except KeyboardInterrupt:
                    self.clear_frame()
                    raise
                if not first:
                    self.clear_frame()
                    raise EOFError
                key = self._read_key(fd, first)
                if not key:
                    continue
                action = self._state.handle_key(key)
                if action == "toggle":
                    self._drawn = False
                    if on_toggle is not None:
                        on_toggle()
                    self.draw_frame()
                elif action == "eof":
                    self.clear_frame()
                    raise EOFError
                elif action == "submit":
                    kind = self._state.mode
                    text = self._state.buffer
                    self.clear_frame()
                    self._state.reset()
                    return kind, text
                elif action == "redraw":
                    self.clear_frame()
                    self.draw_frame()
        finally:
            self._leave_cbreak()

    def _read_key(self, fd: int, first: bytes) -> str:
        byte = first[0]
        if byte in {13, 10}:
            return "enter"
        if byte in {127, 8}:
            return "backspace"
        if byte == 15:
            return "ctrl+o"
        if byte == 21:
            return "ctrl+u"
        if byte == 23:
            return "ctrl+w"
        if byte == 4:
            return "ctrl+d"
        if byte == 27:
            return self._read_escape(fd)
        if byte < 32:
            return ""
        if byte < 128:
            return chr(byte)
        return self._read_utf8(fd, first)

    def _read_escape(self, fd: int) -> str:
        if not select.select([fd], [], [], 0.03)[0]:
            return "escape"
        second = os.read(fd, 1)
        if not second:
            return "escape"
        if second == b"[":
            seq = b""
            while len(seq) < 8:
                if not select.select([fd], [], [], 0.03)[0]:
                    break
                seq += os.read(fd, 1)
                if seq and 0x40 <= seq[-1] <= 0x7E:
                    break
            mapping = {
                b"A": "up",
                b"B": "down",
                b"C": "right",
                b"D": "left",
                b"H": "home",
                b"F": "end",
                b"1~": "home",
                b"4~": "end",
                b"3~": "delete",
            }
            return mapping.get(seq, "")
        if second == b"O":
            if select.select([fd], [], [], 0.03)[0]:
                third = os.read(fd, 1)
                return {
                    b"H": "home",
                    b"F": "end",
                }.get(third, "")
            return ""
        return "escape"

    def _read_utf8(self, fd: int, first: bytes) -> str:
        byte = first[0]
        if byte & 0xE0 == 0xC0:
            need = 1
        elif byte & 0xF0 == 0xE0:
            need = 2
        elif byte & 0xF8 == 0xF0:
            need = 3
        else:
            need = 0
        raw = first
        while len(raw) < need + 1:
            chunk = os.read(fd, 1)
            if not chunk:
                break
            raw += chunk
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return "�"


@dataclass
class _TextBlock:
    text: str


@dataclass
class _ShellBlock:
    command: str
    result: ToolResult
    latest: bool = True


class _TranscriptStream:
    def __init__(self, transcript: "InteractiveTranscript") -> None:
        self._transcript = transcript

    def write(self, text: str) -> int:
        self._transcript._stream_write(text)
        return len(text)

    def flush(self) -> None:
        self._transcript._out.flush()

    def isatty(self) -> bool:
        return bool(self._transcript._out.isatty())

    def write_ephemeral(self, text: str) -> None:
        self._transcript.write_ephemeral(text)

    def clear_ephemeral(self) -> None:
        self._transcript.clear_ephemeral()

    def __getattr__(self, name: str):
        return getattr(self._transcript._out, name)


class InteractiveTranscript:
    """保存交互式 transcript blocks，支持 shell block 折叠与重绘。"""

    def __init__(self, out: TextIO, *, color: bool = False) -> None:
        self._out = out
        self._color = color
        self._blocks: list[_TextBlock | _ShellBlock] = []
        self._pending: list[str] = []
        self._expanded_all = False
        self._ephemeral_active = False
        self._stream = _TranscriptStream(self)

    @property
    def stream(self) -> _TranscriptStream:
        return self._stream

    @property
    def expanded(self) -> bool:
        return self._expanded_all

    def _write_raw(self, text: str) -> None:
        if not text:
            return
        self._out.write(text)
        self._out.flush()

    def write_ui(self, text: str) -> None:
        """写入提示框/输入重绘等 UI 内容，不进入 transcript blocks。"""
        self._write_raw(text)

    def write_ephemeral(self, text: str) -> None:
        """显示不进入 transcript blocks 的临时状态行。"""
        if not text:
            return
        self.clear_ephemeral()
        self._write_raw(text)
        self._ephemeral_active = True

    def clear_ephemeral(self) -> None:
        if not self._ephemeral_active:
            return
        self._write_raw("\r\x1b[2K")
        self._ephemeral_active = False

    def _stream_write(self, text: str) -> None:
        if not text:
            return
        self.clear_ephemeral()
        self._write_raw(text)
        self._pending.append(text)

    def flush_pending(self) -> None:
        if self._pending:
            text = "".join(self._pending)
            self._pending = []
            if not text.endswith("\n\n"):
                extra = "\n" if text.endswith("\n") else "\n\n"
                self._write_raw(extra)
                text += extra
            self._blocks.append(_TextBlock(text))

    def add_initial(self, text: str) -> None:
        if not text:
            return
        if not text.endswith("\n\n"):
            text += "\n" if text.endswith("\n") else "\n\n"
        self._blocks.append(_TextBlock(text))
        self._write_raw(text)

    def add_text(self, text: str) -> None:
        if not text:
            return
        self.clear_ephemeral()
        if not text.endswith("\n\n"):
            text += "\n" if text.endswith("\n") else "\n\n"
        self._blocks.append(_TextBlock(text))
        self._write_raw(text)

    def start_shell(self, command: str) -> None:
        self.clear_ephemeral()
        self.flush_pending()
        had_previous = any(
            isinstance(block, _ShellBlock) and block.latest
            for block in self._blocks
        )
        for block in self._blocks:
            if isinstance(block, _ShellBlock):
                block.latest = False
        if had_previous:
            self._redraw_blocks()
        self._write_raw(f"! {command}\n")

    def finish_shell(self, command: str, result: ToolResult) -> None:
        self.clear_ephemeral()
        block = _ShellBlock(command=command, result=result, latest=True)
        self._blocks.append(block)
        lines = format_shell_block(
            result,
            expanded=True,
            columns=_terminal_columns(),
            color=self._color,
        )
        self._write_raw("\n".join(lines) + "\n\n")

    def toggle_expanded(self) -> None:
        self._expanded_all = not self._expanded_all
        self._redraw_blocks()

    def _redraw_blocks(self) -> None:
        self.clear_ephemeral()
        self.flush_pending()
        self._write_raw("\x1b[H\x1b[2J")
        columns = _terminal_columns()
        for block in self._blocks:
            if isinstance(block, _TextBlock):
                self._write_raw(block.text)
            else:
                self._write_raw(f"! {block.command}\n")
                lines = format_shell_block(
                    block.result,
                    expanded=(self._expanded_all or block.latest),
                    columns=columns,
                    color=self._color,
                )
                self._write_raw("\n".join(lines) + "\n\n")
