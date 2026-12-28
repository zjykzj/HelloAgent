"""CLI 过程事件与终端输出渲染器。"""
from __future__ import annotations

import difflib
import json
import shutil
import time
import unicodedata
from collections.abc import Sequence
from datetime import datetime
from typing import TextIO

from helloagent.cli.markdown import StreamingMarkdownRenderer
from helloagent.cli.terminal_style import (
    DIM,
    GREEN,
    ITALIC,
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
from helloagent.types import parse_shell_context
from tools.spec import TRUNCATE_MARKER, ToolResult

THOUGHT_LINE_TEMPLATE = "  Thought for {duration} (ctrl+o to expand)"
TURN_STATUS_TEMPLATE = "✻ {verb} for {duration} · done {time}"
WAIT_STATUS_TEMPLATE = "✻ {verb}…"
TURN_VERB_PAIRS = (
    ("Sautéing", "Sautéed"),
    ("Baking", "Baked"),
    ("Brewing", "Brewed"),
    ("Churning", "Churned"),
    ("Cogitating", "Cogitated"),
    ("Cooking", "Cooked"),
    ("Crunching", "Crunched"),
    ("Working", "Worked"),
)
TOOL_RESULT_PREFIX = "  ⎿ "
DETAIL_PREFIX = "    "
ARGS_VALUE_MAX_CHARS = 60
ARGS_SUMMARY_MAX_CHARS = 160
RESULT_MAX_LINES = 5
DIFF_MAX_LINES = 12
GENERIC_SUMMARY_MAX_CHARS = 160
BASH_EMPTY_OUTPUT = "(Bash completed with no output)"
BASH_NO_OUTPUT_SUMMARY = "（无输出）"
SHELL_ABOVE_FOLD_LINES = 3
SHELL_WRAP_MARGIN = 10
SHELL_EXPAND_HINT = "(ctrl+o to expand)"
SHELL_FOOTER_TEMPLATE = "… +{count} lines {hint}"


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
        self._assistant_prefix_pending = False
        self._turn_number = 0
        self._turn_started_at: float | None = None
        self._request_started_at: float | None = None
        self._saw_model_activity = False
        self._thought_emitted = False
        self._turn_verb_pair = TURN_VERB_PAIRS[0]

    @property
    def interactive(self) -> bool:
        return self._interactive

    def start_turn(self) -> None:
        self._markdown = StreamingMarkdownRenderer(color=self._color)
        self._round_saw_text = False
        self._turn_wrote = False
        self._tail = ""
        self._assistant_prefix_pending = True
        self._turn_started_at = time.monotonic()
        self._request_started_at = None
        self._saw_model_activity = False
        self._thought_emitted = False
        self._turn_verb_pair = TURN_VERB_PAIRS[
            self._turn_number % len(TURN_VERB_PAIRS)
        ]
        self._turn_number += 1

    def on_event(self, event: AgentEvent) -> None:
        if not self._interactive:
            return
        if isinstance(event, ModelRequestStarted):
            self._markdown = StreamingMarkdownRenderer(color=self._color)
            self._round_saw_text = False
            self._assistant_prefix_pending = True
            self._request_started_at = time.monotonic()
            self._saw_model_activity = True
            self._thought_emitted = False
            self._show_wait_status()
        elif isinstance(event, TextDelta):
            if not event.text:
                return
            self._round_saw_text = True
            rendered = self._markdown.feed(event.text)
            if rendered:
                self._write_assistant(rendered)
        elif isinstance(event, ModelRequestFinished):
            rendered = self._markdown.flush()
            if rendered:
                self._write_assistant(rendered)
            if self._request_started_at is not None and not self._thought_emitted:
                self._emit_thought_summary()
            self._clear_wait_status()
            self._ensure_newline()
        elif isinstance(event, ToolCallStarted):
            self._ensure_blank_line()
            args = _format_tool_start_args(event.name, event.arguments)
            line = f"● {event.name}({args})"
            self._write(self._style(line, TOOL_HEADER_COLOR) + "\n")
        elif isinstance(event, ToolCallFinished):
            self._ensure_newline()
            lines = _format_tool_result(event, color=self._color)
            self._write("\n".join(lines) + "\n")

    def start_shell_command(self, command: str) -> None:
        """展示用户直接 shell mode 命令头。"""
        if self._interactive:
            self._ensure_blank_line()
        else:
            self._ensure_newline()
        self._write(self._style(f"! {command}", TOOL_HEADER_COLOR) + "\n")

    def finish_shell_command(self, result: ToolResult) -> None:
        """展示用户直接 shell mode 的结果块（无耗时）。"""
        self._ensure_newline()
        lines = format_shell_block(
            result,
            expanded=True,
            columns=_terminal_columns(),
            color=self._color,
        )
        self._write("\n".join(lines) + "\n")
        if self._interactive:
            self._ensure_blank_line()

    def finish_turn(self, response_text: str) -> None:
        if not self._interactive:
            if response_text:
                self._write(response_text + "\n\n")
            return

        self._clear_wait_status()
        if response_text and not self._round_saw_text:
            rendered = (
                self._markdown.feed(response_text)
                + self._markdown.flush()
            )
            if rendered:
                self._write_assistant(rendered)

        if self._saw_model_activity:
            if self._tail:
                self._ensure_blank_line()
            duration_ms = (
                0
                if self._turn_started_at is None
                else max(
                    0,
                    int((time.monotonic() - self._turn_started_at) * 1000),
                )
            )
            status = TURN_STATUS_TEMPLATE.format(
                verb=self._turn_verb_pair[1],
                duration=_format_duration_ms(duration_ms),
                time=_format_clock_time(datetime.now()),
            )
            self._write(self._style(status, DIM) + "\n")
            self._ensure_blank_line()
        elif response_text:
            self._ensure_blank_line()
        else:
            self._ensure_newline()

    def render_history(
        self,
        messages: Sequence[dict],
        *,
        prompt: str,
    ) -> None:
        """按正常对话的展示格式只读回放历史消息。"""
        if not self._interactive:
            return
        self._request_started_at = None
        self._thought_emitted = True
        self._assistant_prefix_pending = False
        index = 0
        while index < len(messages):
            message = messages[index]
            role = message.get("role")
            if role == "user":
                content = message.get("content")
                if isinstance(content, str):
                    shell = parse_shell_context(content)
                    if shell is not None:
                        command, stdout, stderr = shell
                        self._ensure_blank_line()
                        self._write(
                            self._style(
                                f"! {command}", TOOL_HEADER_COLOR
                            )
                            + "\n"
                        )
                        result = (
                            ToolResult.failure(stderr)
                            if stderr
                            else ToolResult.success(stdout)
                        )
                        lines = format_shell_block(
                            result,
                            expanded=True,
                            columns=_terminal_columns(),
                            color=self._color,
                        )
                        self._write("\n".join(lines) + "\n")
                    else:
                        self._ensure_blank_line()
                        self._write(f"{prompt}{content}\n")
                index += 1
                continue
            if role != "assistant":
                index += 1
                continue

            tool_calls = message.get("tool_calls")
            results: dict[str, object] = {}
            next_index = index + 1
            while (
                next_index < len(messages)
                and messages[next_index].get("role") == "tool"
            ):
                call_id = messages[next_index].get("tool_call_id")
                if isinstance(call_id, str):
                    results[call_id] = messages[next_index].get("content")
                next_index += 1

            content = message.get("content")
            has_calls = isinstance(tool_calls, list) and bool(tool_calls)
            if isinstance(content, str) and content.strip():
                markdown = StreamingMarkdownRenderer(color=self._color)
                rendered = markdown.feed(content) + markdown.flush()
                self._ensure_blank_line()
                self._assistant_prefix_pending = True
                self._write_assistant(rendered)
                self._ensure_newline()

            if has_calls:
                for call_index, raw_call in enumerate(tool_calls):
                    if not isinstance(raw_call, dict):
                        continue
                    call_id = raw_call.get("id")
                    if not isinstance(call_id, str) or not call_id:
                        call_id = f"call_{call_index}"
                    function = raw_call.get("function")
                    name = ""
                    arguments: dict = {}
                    if isinstance(function, dict):
                        raw_name = function.get("name")
                        if isinstance(raw_name, str):
                            name = raw_name
                        raw_arguments = function.get("arguments")
                        if isinstance(raw_arguments, str) and raw_arguments:
                            try:
                                parsed = json.loads(raw_arguments)
                            except (json.JSONDecodeError, TypeError):
                                parsed = None
                            if isinstance(parsed, dict):
                                arguments = parsed
                    self._ensure_blank_line()
                    args = _format_tool_start_args(name, arguments)
                    header = f"● {name}({args})"
                    self._write(self._style(header, TOOL_HEADER_COLOR) + "\n")
                    if call_id in results:
                        result = _parse_tool_result_content(
                            results[call_id], tool_name=name
                        )
                        lines = _format_tool_result_data(
                            name,
                            arguments,
                            result,
                            color=self._color,
                            duration_seconds=None,
                            historical=True,
                        )
                        self._write("\n".join(lines) + "\n")
            index = next_index
        if self._tail:
            self._ensure_blank_line()

    def _write_assistant(self, rendered: str) -> None:
        if not rendered:
            return
        if self._assistant_prefix_pending and rendered.strip():
            self._emit_thought_summary()
            prefix = self._style("● ", TOOL_HEADER_COLOR)
            self._write(prefix + rendered)
            self._assistant_prefix_pending = False
        else:
            self._write(rendered)
        self._turn_wrote = True

    def _emit_thought_summary(self) -> None:
        if self._thought_emitted or self._request_started_at is None:
            return
        self._clear_wait_status()
        elapsed_ms = max(
            1000,
            int((time.monotonic() - self._request_started_at) * 1000),
        )
        self._ensure_blank_line()
        self._write(
            self._style(
                THOUGHT_LINE_TEMPLATE.format(
                    duration=_format_duration_ms(elapsed_ms)
                ),
                DIM + ITALIC,
            )
            + "\n\n"
        )
        self._thought_emitted = True

    def _show_wait_status(self) -> None:
        writer = getattr(self._out, "write_ephemeral", None)
        if not callable(writer):
            return
        text = self._style(
            WAIT_STATUS_TEMPLATE.format(verb=self._turn_verb_pair[0]),
            DIM,
        )
        try:
            writer(text)
        except Exception:
            pass

    def _clear_wait_status(self) -> None:
        clearer = getattr(self._out, "clear_ephemeral", None)
        if not callable(clearer):
            return
        try:
            clearer()
        except Exception:
            pass

    def abort_turn(self) -> None:
        if not self._interactive:
            return
        self._clear_wait_status()
        rendered = self._markdown.flush()
        if rendered:
            self._write_assistant(rendered)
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


def _format_duration_ms(duration_ms: int) -> str:
    """按 Claude Code 的时长格式渲染毫秒数。"""
    if duration_ms < 60000:
        if duration_ms <= 0:
            return "0s"
        return f"{duration_ms // 1000}s"
    days = duration_ms // 86400000
    hours = (duration_ms % 86400000) // 3600000
    minutes = (duration_ms % 3600000) // 60000
    seconds = int(((duration_ms % 60000) + 500) // 1000)
    if seconds == 60:
        seconds = 0
        minutes += 1
    if minutes == 60:
        minutes = 0
        hours += 1
    if hours == 24:
        hours = 0
        days += 1
    if days > 0:
        return f"{days}d {hours}h {minutes}m"
    if hours > 0:
        return f"{hours}h {minutes}m {seconds}s"
    if minutes > 0:
        return f"{minutes}m {seconds}s"
    return f"{seconds}s"


def _format_clock_time(moment: datetime) -> str:
    hour = moment.hour % 12 or 12
    suffix = "AM" if moment.hour < 12 else "PM"
    return f"{hour}:{moment.minute:02d} {suffix}"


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


def _format_tool_start_args(name: str, arguments: object) -> str:
    if name == "Bash":
        return _format_bash_args(arguments)
    return _format_args(arguments)


def _terminal_columns() -> int:
    return max(20, shutil.get_terminal_size((80, 24)).columns)


def _char_display_width(char: str) -> int:
    if unicodedata.combining(char):
        return 0
    if unicodedata.east_asian_width(char) in {"W", "F"}:
        return 2
    return 1


def _display_width(text: str) -> int:
    return sum(_char_display_width(char) for char in text)


def _wrap_shell_line(line: str, width: int) -> list[str]:
    if line == "":
        return [""]
    chunks: list[str] = []
    current = ""
    current_width = 0
    for char in line:
        char_width = _char_display_width(char)
        if current and current_width + char_width > width:
            chunks.append(current)
            current = char
            current_width = char_width
        else:
            current += char
            current_width += char_width
    chunks.append(current)
    return chunks


def _shell_content_lines(result: ToolResult) -> list[str]:
    if result.ok:
        data = (
            result.data if isinstance(result.data, str) else str(result.data)
        )
        if data == "" or data == BASH_EMPTY_OUTPUT:
            metadata = _bash_metadata(result)
            interpretation = metadata.get("return_code_interpretation")
            if isinstance(interpretation, str) and interpretation:
                lines = [interpretation]
            else:
                lines = [BASH_NO_OUTPUT_SUMMARY]
        else:
            lines = data.splitlines() or [data]
    else:
        error = result.error or "工具执行失败"
        lines = error.splitlines() or [error]
    if _bash_truncated(result):
        lines[0] += "（结果已截断）"
    return lines


def format_shell_block(
    result: ToolResult,
    *,
    expanded: bool,
    columns: int = 80,
    color: bool = False,
) -> list[str]:
    """按 Claude Code 的 above-the-fold 规则渲染用户 shell mode 输出块。"""
    raw_lines = _shell_content_lines(result)
    wrap_width = max(columns - SHELL_WRAP_MARGIN, 10)
    wrapped: list[str] = []
    for line in raw_lines:
        wrapped.extend(_wrap_shell_line(line, wrap_width))
    total = len(wrapped)
    if expanded or total <= SHELL_ABOVE_FOLD_LINES + 1:
        visible = wrapped
        remaining = 0
    else:
        visible = wrapped[:SHELL_ABOVE_FOLD_LINES]
        remaining = total - SHELL_ABOVE_FOLD_LINES
    lines: list[str] = []
    first = visible[0] if visible else ""
    if result.ok:
        lines.append(f"{TOOL_RESULT_PREFIX}{first}")
    else:
        lines.append(
            _style(f"{TOOL_RESULT_PREFIX}✗ {first}", RED, color)
        )
    for line in visible[1:]:
        lines.append(f"{DETAIL_PREFIX}{line}")
    if remaining > 0:
        footer = DETAIL_PREFIX + SHELL_FOOTER_TEMPLATE.format(
            count=remaining, hint=SHELL_EXPAND_HINT
        )
        lines.append(_style(footer, DIM, color))
    return lines


def _format_bash_args(arguments: object) -> str:
    if not isinstance(arguments, dict):
        return ""
    text = ""
    description = arguments.get("description")
    if isinstance(description, str):
        text = " ".join(description.split())
    if not text:
        command = arguments.get("command")
        if isinstance(command, str):
            text = " ".join(command.split())
    if len(text) > ARGS_SUMMARY_MAX_CHARS:
        text = text[: ARGS_SUMMARY_MAX_CHARS - 1] + "…"
    return text


def _format_tool_result(
    event: ToolCallFinished,
    *,
    color: bool = False,
) -> list[str]:
    return _format_tool_result_data(
        event.name,
        event.arguments,
        event.result,
        color=color,
        duration_seconds=event.duration_seconds,
        historical=False,
    )


def _format_tool_result_data(
    name: str,
    arguments: object,
    result: ToolResult,
    *,
    color: bool = False,
    duration_seconds: float | None = None,
    historical: bool = False,
) -> list[str]:
    duration = (
        None
        if duration_seconds is None
        else f"{duration_seconds:.2f}s"
    )
    duration_suffix = f" ({duration})" if duration is not None else ""
    if not result.ok:
        if name == "Bash":
            summary, details = _summarize_bash_failure(result)
            if _bash_truncated(result):
                summary += "（结果已截断）"
            lines = [
                _style(
                    f"{TOOL_RESULT_PREFIX}✗ {summary}{duration_suffix}",
                    RED,
                    color,
                )
            ]
            lines.extend(_format_detail_lines(details))
            return lines
        error = result.error or "工具执行失败"
        return [
            _style(
                f"{TOOL_RESULT_PREFIX}✗ {error}{duration_suffix}",
                RED,
                color,
            )
        ]

    diff_info = _diff_info(name, arguments, result)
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
        if name == "Write":
            if historical and result.metadata is None:
                action = "已写入"
            else:
                action = "已创建" if before is None else "已更新"
        else:
            action = "已修改"
        count_text = f"(+{added} -{removed}"
        if duration is not None:
            count_text += f", {duration}"
        count_text += ")"
        summary = f"{action} {path} {count_text}"
        if result.truncated:
            summary += "（结果已截断）"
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

    if name == "Bash" and isinstance(result.data, str):
        summary, details = _summarize_bash_success(result)
        if _bash_truncated(result):
            summary += "（结果已截断）"
        lines = [f"{TOOL_RESULT_PREFIX}{summary}{duration_suffix}"]
        lines.extend(_format_detail_lines(details))
        return lines

    summary, details = _summarize_success(name, result.data)
    if result.truncated:
        summary = _append_truncated(summary)
    lines = [f"{TOOL_RESULT_PREFIX}{summary}{duration_suffix}"]
    for detail in details[:RESULT_MAX_LINES]:
        lines.append(f"{DETAIL_PREFIX}{detail}")
    if len(details) > RESULT_MAX_LINES:
        remaining = len(details) - RESULT_MAX_LINES
        lines.append(f"{DETAIL_PREFIX}… +{remaining} lines")
    return lines


def _bash_metadata(result: ToolResult) -> dict:
    metadata = result.metadata
    if isinstance(metadata, dict):
        bash = metadata.get("bash")
        if isinstance(bash, dict):
            return bash
    return {}


def _bash_truncated(result: ToolResult) -> bool:
    return bool(_bash_metadata(result).get("truncated")) or bool(
        result.truncated
    )


def _truncate_summary_line(text: str) -> str:
    if len(text) > GENERIC_SUMMARY_MAX_CHARS:
        return text[: GENERIC_SUMMARY_MAX_CHARS - 1] + "…"
    return text


def _summarize_bash_success(result: ToolResult) -> tuple[str, list[str]]:
    data = result.data if isinstance(result.data, str) else ""
    metadata = _bash_metadata(result)
    if data == "" or data == BASH_EMPTY_OUTPUT:
        interpretation = metadata.get("return_code_interpretation")
        if isinstance(interpretation, str) and interpretation:
            return interpretation, []
        return BASH_NO_OUTPUT_SUMMARY, []
    lines = data.splitlines()
    if not lines:
        return BASH_NO_OUTPUT_SUMMARY, []
    return _truncate_summary_line(lines[0]), lines[1:]


def _summarize_bash_failure(result: ToolResult) -> tuple[str, list[str]]:
    error = result.error or "工具执行失败"
    lines = error.splitlines()
    if not lines:
        return "工具执行失败", []
    return _truncate_summary_line(lines[0]), lines[1:]


def _format_detail_lines(details: list[str]) -> list[str]:
    lines = [f"{DETAIL_PREFIX}{detail}" for detail in details[:RESULT_MAX_LINES]]
    if len(details) > RESULT_MAX_LINES:
        remaining = len(details) - RESULT_MAX_LINES
        lines.append(f"{DETAIL_PREFIX}… +{remaining} lines")
    return lines


def _diff_info(
    name: str,
    arguments: object,
    result: ToolResult,
) -> dict | None:
    if name not in {"Write", "Edit"}:
        return None
    metadata = result.metadata
    if isinstance(metadata, dict):
        diff = metadata.get("diff")
        if isinstance(diff, dict):
            return diff
    args = arguments if isinstance(arguments, dict) else {}
    path = args.get("file_path")
    if not isinstance(path, str) or not path:
        path = args.get("path", "")
    if name == "Edit":
        old_string = args.get("old_string")
        new_string = args.get("new_string")
        if isinstance(old_string, str) and isinstance(new_string, str):
            return {
                "path": path,
                "before": old_string,
                "after": new_string,
            }
        return None
    content = args.get("content")
    if isinstance(content, str):
        return {
            "path": path,
            "before": None,
            "after": content,
        }
    return None


def _parse_tool_result_content(
    content: object, *, tool_name: str = ""
) -> ToolResult:
    if not isinstance(content, str):
        return ToolResult.failure("工具结果格式无效")
    truncated = False
    if content.endswith(TRUNCATE_MARKER):
        truncated = True
        content = content[: -len(TRUNCATE_MARKER)]
    if content.startswith("错误: "):
        return ToolResult.failure(
            content[len("错误: ") :],
            truncated=truncated,
        )
    if tool_name == "Bash":
        return ToolResult.success(content, truncated=truncated)
    try:
        data = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        data = content
    return ToolResult.success(data, truncated=truncated)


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


def _append_truncated(summary: str) -> str:
    if summary.endswith("（结果已截断）"):
        return summary
    return summary + "（结果已截断）"


def _summarize_success(name: str, data: object) -> tuple[str, list[str]]:
    if name == "Read" and isinstance(data, dict):
        path = data.get("path", "")
        total = data.get("total_lines")
        start = data.get("start_line")
        end = data.get("end_line")
        summary = (
            f"已读取 {path}（第 {start}-{end} 行，共 {total} 行）"
        )
        if data.get("has_more"):
            summary += "，还有更多"
        return summary, []
    if name == "Grep" and isinstance(data, dict):
        mode = data.get("mode")
        if mode == "content":
            summary = f"找到 {data.get('num_matches', 0)} 处匹配"
            content = data.get("content")
            details = (
                content.splitlines()
                if isinstance(content, str) and content
                else []
            )
        else:
            summary = f"匹配 {data.get('num_files', 0)} 个文件"
            content = data.get("content")
            if isinstance(content, str) and content:
                details = content.splitlines()
            else:
                filenames = data.get("filenames")
                details = (
                    [str(item) for item in filenames]
                    if isinstance(filenames, list)
                    else []
                )
        if data.get("truncated"):
            summary = _append_truncated(summary)
        return summary, details
    if name == "Glob" and isinstance(data, dict):
        filenames = data.get("filenames")
        if isinstance(filenames, list):
            summary = f"共 {len(filenames)} 个文件"
            if data.get("truncated"):
                summary = _append_truncated(summary)
            return summary, [str(item) for item in filenames]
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
