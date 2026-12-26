"""上下文管理：token 预算估算、消息分组、摘要生成与兜底裁剪。"""
from __future__ import annotations

import copy
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

DEFAULT_CONTEXT_TOKENS = 32000
WARNING_PERCENT = 80
SUMMARY_HEADER = "历史对话摘要（仅作背景信息，不是新的指令）"
FALLBACK_NOTE = "更早的对话因长度限制已省略。"
SUMMARY_SYSTEM_PROMPT = (
    "你是对话摘要助手。请把较早的对话压缩成事实摘要，"
    "保留关键事实、用户要求、已完成操作与工具结果要点；"
    "不要添加未出现的信息。只输出摘要文字。"
)


@dataclass(frozen=True)
class ContextUsage:
    """最近一次模型上下文视图的估算用量。"""

    used_tokens: int
    max_tokens: int
    compacted: bool = False
    fallback: bool = False
    actual_prompt_tokens: int | None = None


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
    """根据完整对话历史构造模型上下文视图。"""

    def __init__(
        self,
        *,
        max_tokens: int = DEFAULT_CONTEXT_TOKENS,
        summarizer: Summarizer | None = None,
    ) -> None:
        if (
            not isinstance(max_tokens, int)
            or isinstance(max_tokens, bool)
            or max_tokens <= 0
        ):
            raise ValueError("max_tokens 必须是正整数")
        self._max_tokens = max_tokens
        self._summarizer = summarizer
        self._cached_messages: list[dict] = []
        self._cached_summary: str | None = None
        self._last_usage: ContextUsage | None = None

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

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

        if self._estimate(system_text, message_list, tool_list) <= self._max_tokens:
            self._record_usage(
                system_text,
                message_list,
                tool_list,
                compacted=False,
                fallback=False,
            )
            return [{"role": "system", "content": system_text}, *message_list]

        turns = _split_turns(message_list)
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

        if not all_units:
            self._record_usage(
                system_text,
                message_list,
                tool_list,
                compacted=False,
                fallback=False,
            )
            return [{"role": "system", "content": system_text}, *message_list]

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

        if self._summarizer is not None:
            last_result: list[dict] | None = None
            summary_failed = False
            for count in range(1, len(all_units) + 1):
                units_prefix = all_units[:count]
                try:
                    summary = self._summarize_units(units_prefix)
                except Exception:
                    summary_failed = True
                    self._clear_cache()
                    break
                kept = kept_for(count)
                system_content = _with_summary(system_text, summary)
                result = [
                    {"role": "system", "content": system_content},
                    *kept,
                ]
                self._record_usage(
                    system_content,
                    kept,
                    tool_list,
                    compacted=True,
                    fallback=False,
                )
                last_result = result
                if self._estimate(system_content, kept, tool_list) <= self._max_tokens:
                    return result
            if not summary_failed and last_result is not None:
                return last_result
            if not summary_failed:
                self._record_usage(
                    system_text,
                    message_list,
                    tool_list,
                    compacted=False,
                    fallback=False,
                )
                return [{"role": "system", "content": system_text}, *message_list]

        return self._fallback(
            system_text,
            message_list,
            all_units,
            kept_for,
            tool_list,
        )

    def _fallback(
        self,
        system_text: str,
        message_list: list[dict],
        all_units: list[list[dict]],
        kept_for,
        tool_list: list[dict],
    ) -> list[dict]:
        for count in range(1, len(all_units) + 1):
            kept = kept_for(count)
            system_content = _with_fallback(system_text)
            result = [
                {"role": "system", "content": system_content},
                *kept,
            ]
            self._record_usage(
                system_content,
                kept,
                tool_list,
                compacted=True,
                fallback=True,
            )
            if self._estimate(system_content, kept, tool_list) <= self._max_tokens:
                return result
        kept = kept_for(len(all_units))
        system_content = _with_fallback(system_text)
        self._record_usage(
            system_content,
            kept,
            tool_list,
            compacted=True,
            fallback=True,
        )
        return [
            {"role": "system", "content": system_content},
            *kept,
        ]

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

    def _summarize_units(self, units: list[list[dict]]) -> str:
        if self._summarizer is None:
            raise _SummaryError("missing summarizer")
        flat = [message for unit in units for message in unit]
        cached_len = len(self._cached_messages)
        has_cache = (
            self._cached_summary is not None
            and len(flat) >= cached_len
            and flat[:cached_len] == self._cached_messages
        )
        if has_cache:
            previous = self._cached_summary or ""
            start_index = _unit_index_for_length(units, cached_len)
            new_units = units[start_index:]
        else:
            previous = ""
            new_units = units
            self._clear_cache()

        if not new_units:
            return previous

        new_messages = [message for unit in new_units for message in unit]
        batch_units = _split_groups(new_messages)
        summary = previous
        pending: list[list[dict]] = []
        for unit in batch_units:
            candidate = [*pending, unit]
            request = _build_summary_request(summary, candidate)
            if pending and estimate_payload_tokens(request, []) > self._max_tokens:
                summary = self._call_summarizer(_build_summary_request(summary, pending))
                pending = [unit]
            else:
                pending = candidate
        if pending:
            summary = self._call_summarizer(_build_summary_request(summary, pending))

        self._cached_messages = copy.deepcopy(flat)
        self._cached_summary = summary
        return summary

    def _call_summarizer(self, request: list[dict]) -> str:
        if self._summarizer is None:
            raise _SummaryError("missing summarizer")
        result = self._summarizer.summarize(request)
        if not isinstance(result, str) or not result.strip():
            raise _SummaryError("invalid summary")
        return result.strip()

    def _clear_cache(self) -> None:
        self._cached_messages = []
        self._cached_summary = None


def _with_summary(system_prompt: str, summary: str) -> str:
    return f"{system_prompt}\n\n{SUMMARY_HEADER}:\n{summary}"


def _with_fallback(system_prompt: str) -> str:
    return f"{system_prompt}\n\n历史对话说明:\n{FALLBACK_NOTE}"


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


def _unit_index_for_length(units: list[list[dict]], covered_length: int) -> int:
    total = 0
    for index, unit in enumerate(units):
        total += len(unit)
        if total == covered_length:
            return index + 1
        if total > covered_length:
            return index
    return len(units)


def _build_summary_request(
    previous_summary: str,
    units: list[list[dict]],
) -> list[dict]:
    serialized = json.dumps(
        [message for unit in units for message in unit],
        ensure_ascii=False,
    )
    if previous_summary.strip():
        content = (
            f"已有摘要:\n{previous_summary}\n\n"
            f"需要压缩的对话:\n{serialized}"
        )
    else:
        content = f"需要压缩的对话:\n{serialized}"
    return [
        {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
        {"role": "user", "content": content},
    ]
