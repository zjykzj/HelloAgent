"""流式输出与工具过程渲染。"""
import json
import sys
from typing import TextIO

from helloagent.types import AgentEvent, TextDelta, ToolEnd, ToolStart

SUMMARY_LIMIT = 160
ARGS_LIMIT = 60


class Renderer:
    def __init__(
        self,
        *,
        verbose: bool = False,
        show_tools: bool = True,
        out: TextIO | None = None,
    ) -> None:
        self.verbose = verbose
        self.show_tools = show_tools
        self.out = out or sys.stdout
        self.saw_text = False
        self._pending_newline = False

    def start_turn(self) -> None:
        self.saw_text = False
        self._pending_newline = False

    def _write(self, text: str) -> None:
        self.out.write(text)
        self.out.flush()

    def _break_line(self) -> None:
        if self._pending_newline:
            self._write("\n")
            self._pending_newline = False

    def on_event(self, event: AgentEvent) -> None:
        if isinstance(event, TextDelta):
            if event.text:
                self.saw_text = True
                self._write(event.text)
                self._pending_newline = not event.text.endswith("\n")
        elif isinstance(event, ToolStart):
            if not self.show_tools:
                return
            self._break_line()
            args = (
                json.dumps(event.arguments, ensure_ascii=False)
                if self.verbose
                else self._summarize_args(event.arguments)
            )
            self._write(f"⏺ {event.name}({args})\n")
        elif isinstance(event, ToolEnd):
            if not self.show_tools:
                return
            self._break_line()
            record = event.record
            if record.result.ok:
                data = json.dumps(record.result.data, ensure_ascii=False)
                summary = data if self.verbose else self._short(data)
                mark = "✓"
            else:
                summary = record.result.error
                mark = "✗"
            self._write(f"  ⎿ {mark} {summary} ({record.elapsed:.3f}s)\n")

    def finish_turn(self) -> None:
        self._break_line()

    def ensure_response_text(self, text: str) -> None:
        """模型未通过事件流输出文本时(例如测试替身)兜底打印。"""
        if text and not self.saw_text:
            self.saw_text = True
            self._write(text)
            self._pending_newline = not text.endswith("\n")
            self.finish_turn()

    @staticmethod
    def _short(text: str) -> str:
        if len(text) <= SUMMARY_LIMIT:
            return text
        return text[: SUMMARY_LIMIT - 3] + "..."

    @staticmethod
    def _summarize_args(arguments: dict) -> str:
        parts = []
        for key, value in arguments.items():
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            text = text.replace("\n", "\\n")
            if len(text) > ARGS_LIMIT:
                text = text[: ARGS_LIMIT - 3] + "..."
            parts.append(f"{key}={json.dumps(text, ensure_ascii=False)}")
        return ", ".join(parts)
