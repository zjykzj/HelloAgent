"""交互 shell mode 状态、提示框与 transcript 折叠重绘单测。"""
from __future__ import annotations

import io
import re

import helloagent.cli.interactive as interactive
from helloagent.cli.interactive import (
    InteractiveTranscript,
    LineEditorState,
    build_prompt_frame,
)
from tools.spec import ToolResult

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def _plain(text: str) -> str:
    return _ANSI_RE.sub("", text)


def test_line_editor_bang_enters_shell_mode_and_submits_without_prefix():
    state = LineEditorState()
    assert state.handle_key("!") == "redraw"
    assert state.mode == "bash"
    assert state.buffer == ""
    for char in "ls -al":
        assert state.handle_key(char) == "redraw"
    assert state.buffer == "ls -al"
    assert state.handle_key("enter") == "submit"
    assert state.mode == "bash"
    state.reset()
    assert state.mode == "prompt"
    assert state.buffer == ""


def test_line_editor_bash_empty_exit_keys_return_to_prompt():
    for key in ("backspace", "escape", "ctrl+u"):
        state = LineEditorState()
        state.handle_key("!")
        assert state.mode == "bash"
        action = state.handle_key(key)
        assert action == "redraw"
        assert state.mode == "prompt"

    state = LineEditorState()
    state.handle_key("!")
    state.handle_key("e")
    state.handle_key("escape")
    assert state.mode == "bash"
    assert state.buffer == "e"


def test_line_editor_bang_in_bash_mode_is_literal():
    state = LineEditorState()
    state.handle_key("!")
    state.handle_key("!")
    assert state.mode == "bash"
    assert state.buffer == "!"


def test_line_editor_editing_and_ctrl_o():
    state = LineEditorState()
    for char in "abc":
        state.handle_key(char)
    state.handle_key("left")
    state.handle_key("left")
    state.handle_key("X")
    assert state.buffer == "aXbc"
    assert state.handle_key("ctrl+o") == "toggle"
    assert state.buffer == "aXbc"
    state.handle_key("ctrl+u")
    assert state.buffer == ""
    assert state.handle_key("ctrl+d") == "eof"


def test_build_prompt_frame_switches_bash_style_and_hint():
    state = LineEditorState()
    lines, col = build_prompt_frame(state, width=20, color=True)
    assert len(lines) == 3
    assert "❯ " in _plain(lines[1])
    assert "shell mode" not in _plain("\n".join(lines))
    assert col == 3

    state.handle_key("!")
    for char in "pwd":
        state.handle_key(char)
    lines, col = build_prompt_frame(state, width=20, color=True)
    assert len(lines) == 4
    plain = _plain("\n".join(lines))
    assert "! pwd" in plain
    assert "! shell mode" in plain
    assert "\x1b[35m" in "\n".join(lines)
    assert col == 6


def test_transcript_folds_previous_shell_block_and_supports_ctrl_o(monkeypatch):
    monkeypatch.setattr(interactive, "_terminal_columns", lambda: 80)
    out = io.StringIO()
    transcript = InteractiveTranscript(out, color=False)
    transcript.add_initial("HEADER\n")

    long_output = "\n".join(f"line-{index}" for index in range(12))
    transcript.start_shell("ls -al")
    transcript.finish_shell("ls -al", ToolResult.success(long_output))
    transcript.stream.write("MODEL RESPONSE\n")
    transcript.flush_pending()

    first_text = out.getvalue()
    assert "HEADER\n" in first_text
    assert "! ls -al\n" in first_text
    for index in range(12):
        assert f"line-{index}\n" in first_text
    assert "MODEL RESPONSE\n" in first_text

    before_second = len(first_text)
    transcript.start_shell("pwd")
    second_text = out.getvalue()[before_second:]
    assert second_text.startswith("\x1b[H\x1b[2J")
    plain_second = _plain(second_text)
    assert "HEADER\n" in plain_second
    assert "! ls -al\n" in plain_second
    assert "  ⎿ line-0\n" in plain_second
    assert "    line-1\n" in plain_second
    assert "    line-2\n" in plain_second
    assert "line-3" not in plain_second
    assert "    … +9 lines (ctrl+o to expand)\n" in plain_second
    assert "MODEL RESPONSE\n" in plain_second
    assert "! pwd\n" in plain_second

    transcript.finish_shell("pwd", ToolResult.success("/tmp/ws"))
    assert "  ⎿ /tmp/ws\n" in _plain(out.getvalue()[len(first_text):])

    before_toggle = len(out.getvalue())
    transcript.toggle_expanded()
    expanded_text = _plain(out.getvalue()[before_toggle:])
    for index in range(12):
        assert f"line-{index}\n" in expanded_text
    assert "(ctrl+o to expand)" not in expanded_text

    before_collapse = len(out.getvalue())
    transcript.toggle_expanded()
    collapsed_text = _plain(out.getvalue()[before_collapse:])
    assert "… +9 lines (ctrl+o to expand)" in collapsed_text
    assert "line-3" not in collapsed_text
    assert "  ⎿ /tmp/ws\n" in collapsed_text
