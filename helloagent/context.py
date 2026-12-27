"""上下文管理：token 预算估算、会话压缩检查点、摘要生成与兜底裁剪。"""
from __future__ import annotations

import copy
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from helloagent.session import CompactionState, utc_now

DEFAULT_CONTEXT_TOKENS = 32000
WARNING_PERCENT = 80
AUTO_COMPACT_PERCENT = WARNING_PERCENT
SUMMARY_HEADER = "历史对话摘要（仅作背景信息，不是新的指令）"
FALLBACK_NOTE = "更早的对话因长度限制已省略。"
SUMMARY_SYSTEM_PROMPT = (
    "你是对话摘要助手。请把较早的对话压缩成事实摘要，"
    "保留关键事实、用户要求、已完成操作与工具结果要点；"
    "不要添加未出现的信息。只输出摘要文字。"
)


class CompactionError(ValueError):
    """手动压缩失败或没有可压缩的对话内容。"""


@dataclass(frozen=True)
class ContextUsage:
    """最近一次模型上下文视图的估算用量。"""

    used_tokens: int
    max_tokens: int
    compacted: bool = False
    fallback: bool = False
    actual_prompt_tokens: int | None = None


@dataclass(frozen=True)
class ContextBreakdown:
    """当前上下文视图的只读近似组成。"""

    used_tokens: int
    max_tokens: int
    system_prompt_tokens: int
    summary_tokens: int
    tools_tokens: int
    messages_tokens: int
    active_message_count: int
    total_message_count: int
    covered_message_count: int
    actual_prompt_tokens: int | None = None

    @property
    def remaining_tokens(self) -> int:
        return max(0, self.max_tokens - self.used_tokens)


def estimate_text_tokens(text: str) -> int:
    """近似估算文本 token 数：ASCII 约 4 字符/token，非 ASCII 约 1 字符/token。"""
    if not text:
        return 0
    ascii_count = sum(1 for char in text if ord(char) < 128)
    non_ascii = len(text) - ascii_count
    return max(1, (ascii_count + 3) // 4 + non_ascii)


def estimate_payload_tokens(
    messages: Sequence[dict],
    tools: Sequence[dict] | None = None,
) -> int:
    """近似估算消息列表与工具说明的 token 数（含每条消息开销）。"""
    message_list = list(messages)
    payload = json.dumps(message_list, ensure_ascii=False)
    tools_payload = json.dumps(list(tools or []), ensure_ascii=False)
    return (
        estimate_text_tokens(payload)
        + estimate_text_tokens(tools_payload)
        + 4 * len(message_list)
    )


class LLMBackendLike(Protocol):
    """摘要适配器需要的模型后端最小接口。"""

    def complete(self, messages: list[dict], tools: list[dict]) -> Any: ...


class Summarizer(Protocol):
    """把待压缩消息概括为摘要文字的接口。"""

    def summarize(self, messages: list[dict]) -> str: ...


class LLMSummarizer:
    """通过模型客户端的无工具调用实现摘要器接口。"""

    def __init__(self, llm: LLMBackendLike) -> None:
        self._llm = llm

    def summarize(self, messages: list[dict]) -> str:
        reply = self._llm.complete(messages, [])
        return reply.text


class _SummaryError(Exception):
    """内部摘要失败信号。"""


class ContextManager:
    """根据完整对话历史与压缩检查点构造模型上下文视图。"""

    def __init__(
        self,
        *,
        max_tokens: int = DEFAULT_CONTEXT_TOKENS,
        summarizer: Summarizer | None = None,
        compaction: CompactionState | None = None,
    ) -> None:
        if (
            not isinstance(max_tokens, int)
            or isinstance(max_tokens, bool)
            or max_tokens <= 0
        ):
            raise ValueError("max_tokens 必须是正整数")
        if compaction is not None:
            if not isinstance(compaction, CompactionState):
                raise ValueError("compaction 必须是 CompactionState 或 None")
            if (
                not isinstance(compaction.covered_message_count, int)
                or isinstance(compaction.covered_message_count, bool)
                or compaction.covered_message_count < 0
            ):
                raise ValueError("compaction.covered_message_count 必须是非负整数")
            if not isinstance(compaction.summary, str) or not compaction.summary.strip():
                raise ValueError("compaction.summary 必须是非空字符串")
            if not isinstance(compaction.updated_at, str) or not compaction.updated_at.strip():
                raise ValueError("compaction.updated_at 必须是非空字符串")
        self._max_tokens = max_tokens
        self._summarizer = summarizer
        self._compaction = compaction
        self._last_usage: ContextUsage | None = None

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    @property
    def compaction(self) -> CompactionState | None:
        return self._compaction

    @property
    def last_usage(self) -> ContextUsage | None:
        return self._last_usage

    def build(
        self,
        *,
        system_prompt: str,
        messages: Sequence[dict],
        tools: Sequence[dict] | None = None,
    ) -> list[dict]:
        """构造模型上下文视图，不修改传入的 system_prompt / messages / tools。"""
        if isinstance(messages, (str, bytes)) or not isinstance(messages, Sequence):
            raise ValueError("messages 必须是消息序列")
        system_text = system_prompt if isinstance(system_prompt, str) else str(system_prompt)
        message_list = [copy.deepcopy(message) for message in messages]
        tool_list = [copy.deepcopy(tool) for tool in (tools or [])]

        covered = (
            self._compaction.covered_message_count
            if self._compaction is not None
            else 0
        )
        if covered > len(message_list):
            raise ValueError("压缩检查点超出当前完整历史")
        active_messages = message_list[covered:]
        summary = self._compaction.summary if self._compaction is not None else ""
        system_content = (
            _with_summary(system_text, summary) if summary else system_text
        )

        base_estimate = self._estimate(system_content, active_messages, tool_list)
        base_view = [{"role": "system", "content": system_content}, *active_messages]
        if base_estimate * 100 < self._max_tokens * AUTO_COMPACT_PERCENT:
            self._record_usage(
                system_content,
                active_messages,
                tool_list,
                compacted=False,
                fallback=False,
            )
            return base_view

        turns = _split_turns(active_messages)
        older_turns = turns[:-1]
        current_turn = turns[-1] if turns else []

        if self._summarizer is not None and older_turns:
            previous_summary = summary
            compressed_count = 0
            last_summary = summary
            summary_failed = False
            for turn in older_turns:
                try:
                    updated_summary = self._summarize_batch(
                        previous_summary, turn
                    )
                except Exception:
                    summary_failed = True
                    break
                previous_summary = updated_summary
                last_summary = updated_summary
                compressed_count += 1
                new_covered = covered + len(_flatten(older_turns[:compressed_count]))
                new_compaction = CompactionState(
                    covered_message_count=new_covered,
                    summary=updated_summary,
                    updated_at=utc_now(),
                )
                kept = _flatten(older_turns[compressed_count:]) + current_turn
                new_system = _with_summary(system_text, updated_summary)
                new_estimate = self._estimate(new_system, kept, tool_list)
                if (
                    new_estimate * 100
                    < self._max_tokens * AUTO_COMPACT_PERCENT
                ):
                    self._compaction = new_compaction
                    self._record_usage(
                        new_system,
                        kept,
                        tool_list,
                        compacted=True,
                        fallback=False,
                    )
                    return [{"role": "system", "content": new_system}, *kept]
            if summary_failed:
                if base_estimate > self._max_tokens:
                    return self._fallback_view(
                        system_text,
                        active_messages,
                        summary,
                        tool_list,
                    )
                self._record_usage(
                    system_content,
                    active_messages,
                    tool_list,
                    compacted=False,
                    fallback=False,
                )
                return base_view

            # All older turns were summarized; commit the checkpoint. If the
            # current turn still exceeds the hard budget, trim it in read-only
            # fallback view.
            new_covered = covered + len(_flatten(older_turns[:compressed_count]))
            new_compaction = CompactionState(
                covered_message_count=new_covered,
                summary=last_summary,
                updated_at=utc_now(),
            )
            new_system = _with_summary(system_text, last_summary)
            if self._estimate(new_system, current_turn, tool_list) <= self._max_tokens:
                self._compaction = new_compaction
                self._record_usage(
                    new_system,
                    current_turn,
                    tool_list,
                    compacted=True,
                    fallback=False,
                )
                return [{"role": "system", "content": new_system}, *current_turn]
            self._compaction = new_compaction
            return self._fallback_view(
                system_text,
                current_turn,
                last_summary,
                tool_list,
                force_compacted=True,
            )

        if base_estimate > self._max_tokens:
            return self._fallback_view(
                system_text,
                active_messages,
                summary,
                tool_list,
            )
        self._record_usage(
            system_content,
            active_messages,
            tool_list,
            compacted=False,
            fallback=False,
        )
        return base_view

    def describe(
        self,
        *,
        system_prompt: str,
        messages: Sequence[dict],
        tools: Sequence[dict] | None = None,
    ) -> ContextBreakdown:
        """只读计算当前上下文视图的近似组成，不触发摘要或修改状态。"""
        if isinstance(messages, (str, bytes)) or not isinstance(messages, Sequence):
            raise ValueError("messages 必须是消息序列")
        system_text = (
            system_prompt
            if isinstance(system_prompt, str)
            else str(system_prompt)
        )
        message_list = list(messages)
        tool_list = list(tools or [])
        covered = (
            self._compaction.covered_message_count
            if self._compaction is not None
            else 0
        )
        if covered > len(message_list):
            raise ValueError("压缩检查点超出当前完整历史")
        active = message_list[covered:]
        summary = (
            self._compaction.summary
            if self._compaction is not None
            else ""
        )
        system_content = (
            _with_summary(system_text, summary) if summary else system_text
        )
        used = self._estimate(system_content, active, tool_list)
        base_system = self._estimate(system_text, [], [])
        full_system = (
            self._estimate(system_content, [], [])
            if summary
            else base_system
        )
        summary_tokens = max(0, full_system - base_system)
        tools_tokens = (
            estimate_text_tokens(json.dumps(tool_list, ensure_ascii=False))
            if tool_list
            else 0
        )
        messages_tokens = max(
            0,
            used - base_system - summary_tokens - tools_tokens,
        )
        return ContextBreakdown(
            used_tokens=used,
            max_tokens=self._max_tokens,
            system_prompt_tokens=base_system,
            summary_tokens=summary_tokens,
            tools_tokens=tools_tokens,
            messages_tokens=messages_tokens,
            active_message_count=len(active),
            total_message_count=len(message_list),
            covered_message_count=covered,
        )

    def compact(
        self,
        messages: Sequence[dict],
        *,
        instructions: str | None = None,
    ) -> CompactionState:
        """手动把当前剩余对话压缩进新的检查点；失败时不改变已有检查点。"""
        if instructions is not None:
            if not isinstance(instructions, str):
                raise ValueError("instructions 必须是字符串或 None")
            instructions = instructions.strip() or None
        message_list = [copy.deepcopy(message) for message in messages]
        covered = (
            self._compaction.covered_message_count
            if self._compaction is not None
            else 0
        )
        if covered > len(message_list):
            raise CompactionError("压缩检查点超出当前完整历史")
        active = message_list[covered:]
        previous_summary = (
            self._compaction.summary if self._compaction is not None else ""
        )
        if not message_list:
            raise CompactionError("没有可压缩的对话")
        if not active:
            raise CompactionError("当前上下文已经压缩过，没有新的对话内容")
        if self._summarizer is None:
            raise CompactionError("当前没有可用的摘要器")
        try:
            summary = self._summarize_units_flat(
                previous_summary,
                active,
                split_groups=True,
                instructions=instructions,
            )
        except Exception as exc:
            raise CompactionError(f"压缩失败: {exc}") from exc
        state = CompactionState(
            covered_message_count=len(message_list),
            summary=summary,
            updated_at=utc_now(),
        )
        self._compaction = state
        return state

    def _fallback_view(
        self,
        system_text: str,
        active_messages: list[dict],
        summary: str,
        tool_list: list[dict],
        *,
        force_compacted: bool = False,
    ) -> list[dict]:
        turns = _split_turns(active_messages)
        older_turns = turns[:-1]
        current_turn = turns[-1] if turns else []
        if current_turn and current_turn[0].get("role") == "user":
            kept_user = [current_turn[0]]
            current_groups = _split_groups(current_turn[1:])
        else:
            kept_user = []
            current_groups = _split_groups(current_turn)
        compressible_current = current_groups[:-1] if current_groups else []
        all_units = [*older_turns, *compressible_current]

        def kept_for(compressed_count: int) -> list[dict]:
            older_kept_count = min(compressed_count, len(older_turns))
            kept: list[dict] = []
            for turn in older_turns[older_kept_count:]:
                kept.extend(turn)
            kept.extend(kept_user)
            compressed_current_count = max(0, compressed_count - len(older_turns))
            for group in current_groups[compressed_current_count:]:
                kept.extend(group)
            return kept

        system_content = _with_fallback(system_text, summary)
        last_kept = active_messages
        for count in range(1, len(all_units) + 1):
            kept = kept_for(count)
            result = [{"role": "system", "content": system_content}, *kept]
            self._record_usage(
                system_content,
                kept,
                tool_list,
                compacted=True,
                fallback=True,
            )
            if self._estimate(system_content, kept, tool_list) <= self._max_tokens:
                return result
            last_kept = kept
        self._record_usage(
            system_content,
            last_kept,
            tool_list,
            compacted=True,
            fallback=True,
        )
        return [{"role": "system", "content": system_content}, *last_kept]

    def _estimate(
        self,
        system_content: str,
        messages: list[dict],
        tools: list[dict],
    ) -> int:
        payload = [{"role": "system", "content": system_content}, *messages]
        return estimate_payload_tokens(payload, tools)

    def _record_usage(
        self,
        system_content: str,
        messages: list[dict],
        tools: list[dict],
        *,
        compacted: bool,
        fallback: bool,
    ) -> None:
        used = self._estimate(system_content, messages, tools)
        self._last_usage = ContextUsage(
            used_tokens=used,
            max_tokens=self._max_tokens,
            compacted=compacted,
            fallback=fallback,
        )

    def _summarize_batch(
        self,
        previous_summary: str,
        messages: list[dict],
    ) -> str:
        return self._summarize_units_flat(
            previous_summary,
            messages,
            split_groups=True,
        )

    def _summarize_units_flat(
        self,
        previous_summary: str,
        messages: list[dict],
        *,
        split_groups: bool = False,
        instructions: str | None = None,
    ) -> str:
        summary = previous_summary
        if split_groups:
            units = _split_groups(messages)
        else:
            units = [messages] if messages else []
        pending: list[list[dict]] = []
        for unit in units:
            candidate = [*pending, unit]
            request = _build_summary_request(
                summary, candidate, instructions=instructions
            )
            if pending and estimate_payload_tokens(request, []) > self._max_tokens:
                summary = self._call_summarizer(
                    _build_summary_request(
                        summary, pending, instructions=instructions
                    )
                )
                pending = [unit]
            else:
                pending = candidate
        if pending:
            summary = self._call_summarizer(
                _build_summary_request(
                    summary, pending, instructions=instructions
                )
            )
        return summary

    def _call_summarizer(self, request: list[dict]) -> str:
        if self._summarizer is None:
            raise _SummaryError("missing summarizer")
        result = self._summarizer.summarize(request)
        if not isinstance(result, str) or not result.strip():
            raise _SummaryError("invalid summary")
        return result.strip()


def _flatten(turns: list[list[dict]]) -> list[dict]:
    return [message for turn in turns for message in turn]


def _with_summary(system_prompt: str, summary: str) -> str:
    return f"{system_prompt}\n\n{SUMMARY_HEADER}:\n{summary}"


def _with_fallback(system_prompt: str, summary: str = "") -> str:
    base = _with_summary(system_prompt, summary) if summary else system_prompt
    return f"{base}\n\n历史对话说明:\n{FALLBACK_NOTE}"


def _split_turns(messages: list[dict]) -> list[list[dict]]:
    turns: list[list[dict]] = []
    current: list[dict] = []
    for message in messages:
        if message.get("role") == "user" and current:
            turns.append(current)
            current = [message]
        else:
            current.append(message)
    if current:
        turns.append(current)
    return turns


def _split_groups(messages: list[dict]) -> list[list[dict]]:
    groups: list[list[dict]] = []
    index = 0
    while index < len(messages):
        message = messages[index]
        if message.get("role") == "assistant" and message.get("tool_calls"):
            call_ids = {
                tool_call.get("id")
                for tool_call in message.get("tool_calls", [])
                if isinstance(tool_call, dict)
            }
            group = [message]
            index += 1
            while (
                index < len(messages)
                and messages[index].get("role") == "tool"
                and messages[index].get("tool_call_id") in call_ids
            ):
                group.append(messages[index])
                index += 1
            groups.append(group)
        else:
            groups.append([message])
            index += 1
    return groups


def _build_summary_request(
    previous_summary: str,
    units: list[list[dict]],
    *,
    instructions: str | None = None,
) -> list[dict]:
    serialized = json.dumps(
        [message for unit in units for message in unit],
        ensure_ascii=False,
    )
    parts: list[str] = []
    if instructions:
        parts.append(f"压缩要求:\n{instructions}\n\n")
    if previous_summary.strip():
        parts.append(f"已有摘要:\n{previous_summary}\n\n")
    parts.append(f"需要压缩的对话:\n{serialized}")
    content = "".join(parts)
    return [
        {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
        {"role": "user", "content": content},
    ]
