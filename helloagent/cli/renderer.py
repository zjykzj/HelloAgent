"""CLI 过程事件与终端输出渲染器。"""
from __future__ import annotations

import difflib
import json
from typing import TextIO

from helloagent.cli.markdown import StreamingMarkdownRenderer
from helloagent.cli.terminal_style import (
    DIM,
    GREEN,
    RED,
    RESET,
    TOOL_HEADER_COLOR,
)
from helloagent.events import (
    AgentEvent,
    ModelRequestFinished,
    ModelRequestStarted,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
)

MODEL_START_TEXT = "… 正在请求模型"
MODEL_DONE_TEMPLATE = "✻ 模型响应 ({duration:.2f}s)"
TOOL_RESULT_PREFIX = "  ⎿ "
DETAIL_PREFIX = "    "
ARGS_VALUE_MAX_CHARS = 60
ARGS_SUMMARY_MAX_CHARS = 160
RESULT_MAX_LINES = 5
DIFF_MAX_LINES = 12
GENERIC_SUMMARY_MAX_CHARS = 160


class TerminalRenderer:
    """消费 Agent 过程事件并输出终端文本；非交互模式仅输出最终纯文本。"""

    def __init__(
        self,
        out: TextIO,
        *,
        interactive: bool = False,
        color: bool = False,
    ) -> None:
        self._out = out
        self._interactive = interactive
        self._color = interactive and color
        self._markdown = StreamingMarkdownRenderer(color=self._color)
        self._round_saw_text = False
        self._turn_wrote = False
        self._tail = ""

    @property
    def interactive(self) -> bool:
        return self._interactive

    def start_turn(self) -> None:
        self._markdown = StreamingMarkdownRenderer(color=self._color)
        self._round_saw_text = False
        self._turn_wrote = False
        self._tail = ""

    def on_event(self, event: AgentEvent) -> None:
        if not self._interactive:
            return
        if isinstance(event, ModelRequestStarted):
            self._markdown = StreamingMarkdownRenderer(color=self._color)
            self._round_saw_text = False
            self._write(self._style(MODEL_START_TEXT, DIM) + "\n")
        elif isinstance(event, TextDelta):
            if not event.text:
                return
            self._round_saw_text = True
            rendered = self._markdown.feed(event.text)
            if rendered:
                self._write(rendered)
                self._turn_wrote = True
        elif isinstance(event, ModelRequestFinished):
            rendered = self._markdown.flush()
            if rendered:
                self._write(rendered)
                self._turn_wrote = True
            self._ensure_newline()
            self._write(
                self._style(
                    MODEL_DONE_TEMPLATE.format(
                        duration=event.duration_seconds
                    ),
                    DIM,
                )
                + "\n"
            )
        elif isinstance(event, ToolCallStarted):
            self._ensure_newline()
            args = _format_args(event.arguments)
            line = f"● {event.name}({args})"
            self._write(self._style(line, TOOL_HEADER_COLOR) + "\n")
        elif isinstance(event, ToolCallFinished):
            self._ensure_newline()
            lines = _format_tool_result(event, color=self._color)
            self._write("\n".join(lines) + "\n")

    def finish_turn(self, response_text: str) -> None:
        if not self._interactive:
            if response_text:
                self._write(response_text + "\n\n")
            return

        if response_text and not self._round_saw_text:
            rendered = (
                self._markdown.feed(response_text)
                + self._markdown.flush()
            )
            if rendered:
                self._write(rendered)
                self._turn_wrote = True

        if response_text:
            self._ensure_blank_line()
        else:
            self._ensure_newline()

    def abort_turn(self) -> None:
        if not self._interactive:
            return
        rendered = self._markdown.flush()
        if rendered:
            self._write(rendered)
            self._turn_wrote = True
        self._ensure_newline()

    def _write(self, text: str) -> None:
        if not text:
            return
        self._out.write(text)
        self._out.flush()
        self._tail = (self._tail + text)[-2:]
        self._turn_wrote = True

    def _ensure_newline(self) -> None:
        if self._tail and not self._tail.endswith("\n"):
            self._write("\n")

    def _ensure_blank_line(self) -> None:
        if not self._tail:
            return
        if self._tail.endswith("\n\n"):
            return
        if self._tail.endswith("\n"):
            self._write("\n")
        else:
            self._write("\n\n")

    def _style(self, text: str, code: str) -> str:
        if not self._color:
            return text
        return f"{code}{text}{RESET}"


def _format_args(arguments: object) -> str:
    if not isinstance(arguments, dict) or not arguments:
        return ""
    parts: list[str] = []
    for key, value in arguments.items():
        if isinstance(value, str):
            text = json.dumps(value, ensure_ascii=False)
        else:
            try:
                text = json.dumps(value, ensure_ascii=False)
            except (TypeError, ValueError):
                text = str(value)
        if len(text) > ARGS_VALUE_MAX_CHARS:
            text = text[: ARGS_VALUE_MAX_CHARS - 1] + "…"
        parts.append(f"{key}={text}")
    summary = ", ".join(parts)
    if len(summary) > ARGS_SUMMARY_MAX_CHARS:
        summary = summary[: ARGS_SUMMARY_MAX_CHARS - 1] + "…"
    return summary


def _format_tool_result(
    event: ToolCallFinished,
    *,
    color: bool = False,
) -> list[str]:
    result = event.result
    duration = f"{event.duration_seconds:.2f}s"
    if not result.ok:
        error = result.error or "工具执行失败"
        return [
            _style(
                f"{TOOL_RESULT_PREFIX}✗ {error} ({duration})",
                RED,
                color,
            )
        ]

    diff_info = _diff_info(event)
    if diff_info is not None:
        path = str(diff_info.get("path") or "")
        before = diff_info.get("before")
        if before is not None and not isinstance(before, str):
            before = str(before)
        after = diff_info.get("after")
        if after is None:
            after = ""
        elif not isinstance(after, str):
            after = str(after)
        added, removed, diff_lines = _build_diff(before, after)
        if event.name == "write_file":
            action = "已创建" if before is None else "已更新"
        else:
            action = "已修改"
        if result.truncated:
            summary = (
                f"{action} {path} (+{added} -{removed})"
                f"（结果已截断） ({duration})"
            )
        else:
            summary = (
                f"{action} {path} (+{added} -{removed}, {duration})"
            )
        lines = [f"{TOOL_RESULT_PREFIX}{summary}"]
        for line in diff_lines[:DIFF_MAX_LINES]:
            if line.startswith("+"):
                lines.append(
                    _style(f"{DETAIL_PREFIX}{line}", GREEN, color)
                )
            elif line.startswith("-"):
                lines.append(_style(f"{DETAIL_PREFIX}{line}", RED, color))
            else:
                lines.append(f"{DETAIL_PREFIX}{line}")
        if len(diff_lines) > DIFF_MAX_LINES:
            remaining = len(diff_lines) - DIFF_MAX_LINES
            lines.append(f"{DETAIL_PREFIX}… +{remaining} lines")
        return lines

    summary, details = _summarize_success(event.name, result.data)
    if result.truncated:
        summary += "（结果已截断）"
    lines = [f"{TOOL_RESULT_PREFIX}{summary} ({duration})"]
    for detail in details[:RESULT_MAX_LINES]:
        lines.append(f"{DETAIL_PREFIX}{detail}")
    if len(details) > RESULT_MAX_LINES:
        remaining = len(details) - RESULT_MAX_LINES
        lines.append(f"{DETAIL_PREFIX}… +{remaining} lines")
    return lines


def _diff_info(event: ToolCallFinished) -> dict | None:
    if event.name not in {"write_file", "edit_file"}:
        return None
    metadata = event.result.metadata
    if isinstance(metadata, dict):
        diff = metadata.get("diff")
        if isinstance(diff, dict):
            return diff
    args = event.arguments if isinstance(event.arguments, dict) else {}
    if event.name == "edit_file":
        old_text = args.get("old_text")
        new_text = args.get("new_text")
        if isinstance(old_text, str) and isinstance(new_text, str):
            return {
                "path": args.get("path", ""),
                "before": old_text,
                "after": new_text,
            }
        return None
    content = args.get("content")
    if isinstance(content, str):
        return {
            "path": args.get("path", ""),
            "before": None,
            "after": content,
        }
    return None


def _build_diff(
    before: str | None,
    after: str,
) -> tuple[int, int, list[str]]:
    before_lines = [] if before is None else before.splitlines()
    after_lines = after.splitlines()
    matcher = difflib.SequenceMatcher(None, before_lines, after_lines)
    added = 0
    removed = 0
    lines: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag in {"replace", "delete"}:
            for line in before_lines[i1:i2]:
                lines.append(f"- {line}")
                removed += 1
        if tag in {"replace", "insert"}:
            for line in after_lines[j1:j2]:
                lines.append(f"+ {line}")
                added += 1
    return added, removed, lines


def _summarize_success(name: str, data: object) -> tuple[str, list[str]]:
    if name == "read_file" and isinstance(data, dict):
        path = data.get("path", "")
        total = data.get("total_lines")
        start = data.get("start_line")
        end = data.get("end_line")
        if total == 0 and start == 1 and end == 0:
            return f"已读取 {path}（空文件）", []
        summary = (
            f"已读取 {path}（第 {start}-{end} 行，共 {total} 行）"
        )
        if data.get("has_more"):
            summary += "，还有更多"
        return summary, []
    if name == "search_text" and isinstance(data, dict):
        matches = data.get("matches")
        if isinstance(matches, list):
            summary = f"找到 {len(matches)} 处匹配"
            if data.get("has_more"):
                summary += "，还有更多"
            details = [
                f"{item.get('path', '')}:{item.get('line', '')}: "
                f"{item.get('text', '')}"
                for item in matches
                if isinstance(item, dict)
            ]
            return summary, details
    if name == "list_files" and isinstance(data, dict):
        entries = data.get("entries")
        if isinstance(entries, list):
            details = [
                str(item.get("path") or item.get("name") or "")
                for item in entries
                if isinstance(item, dict)
            ]
            return f"共 {len(entries)} 项", details
    return _compact_data(data), []


def _compact_data(data: object) -> str:
    if isinstance(data, str):
        text = data
    else:
        try:
            text = json.dumps(data, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(data)
    text = text.replace("\r", "\\r").replace("\n", "\\n")
    if len(text) > GENERIC_SUMMARY_MAX_CHARS:
        text = text[: GENERIC_SUMMARY_MAX_CHARS - 1] + "…"
    return text


def _style(text: str, code: str, color: bool) -> str:
    if not color:
        return text
    return f"{code}{text}{RESET}"
