"""上下文管理单测：预算、分组、摘要、兜底裁剪与摘要缓存。"""
import json
from types import SimpleNamespace

import pytest

from helloagent.context import (
    FALLBACK_NOTE,
    SUMMARY_HEADER,
    ContextManager,
    LLMSummarizer,
    estimate_payload_tokens,
    estimate_text_tokens,
)
from helloagent.session import validate_messages


def _user(content):
    return {"role": "user", "content": content}


def _assistant(content):
    return {"role": "assistant", "content": content}


def _assistant_call(call_id="call_1", name="read_file", arguments="{}"):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
        ],
    }


def _tool_result(call_id="call_1", content="{}"):
    return {"role": "tool", "tool_call_id": call_id, "content": content}


def _old_turn(text="old answer"):
    return [_user("old question"), _assistant(text)]


class FakeSummarizer:
    def __init__(self, result="summary", error=None):
        self.result = result
        self.error = error
        self.calls = []

    def summarize(self, messages):
        self.calls.append(messages)
        if self.error is not None:
            raise self.error
        return self.result


class FakeLLM:
    def __init__(self, text="summary"):
        self.text = text
        self.calls = []

    def complete(self, messages, tools):
        self.calls.append((messages, tools))
        return SimpleNamespace(text=self.text)


@pytest.mark.parametrize("budget", [0, -1, True, False, "100", 1.5])
def test_invalid_budget_raises(budget):
    with pytest.raises(ValueError):
        ContextManager(max_tokens=budget)


def test_under_budget_returns_full_messages_with_copies():
    manager = ContextManager(max_tokens=1000)
    messages = [_user("hello"), _assistant("world")]
    result = manager.build(system_prompt="sys", messages=messages)

    assert result == [{"role": "system", "content": "sys"}, *messages]
    assert result is not messages
    result[1]["content"] = "changed"
    assert messages[0]["content"] == "hello"


def test_over_budget_summarizes_old_turn_and_keeps_latest():
    summarizer = FakeSummarizer(result="short summary")
    manager = ContextManager(max_tokens=80, summarizer=summarizer)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]

    result = manager.build(system_prompt="sys", messages=messages)

    assert summarizer.calls
    assert all(
        [message["role"] for message in request] == ["system", "user"]
        for request in summarizer.calls
    )
    request_text = "\n".join(request[1]["content"] for request in summarizer.calls)
    assert "old question" in request_text
    assert "old answer" in request_text
    assert result[0]["role"] == "system"
    assert SUMMARY_HEADER in result[0]["content"]
    assert "short summary" in result[0]["content"]
    assert result[1:] == [_user("latest")]
    assert messages == [*_old_turn("old answer " + "x" * 120), _user("latest")]


def _view_estimate(system_prompt, messages):
    return estimate_payload_tokens(
        [{"role": "system", "content": system_prompt}, *messages], []
    )


def test_auto_compaction_triggers_at_eighty_percent_threshold():
    summarizer = FakeSummarizer(result="S")
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]
    base = _view_estimate("sys", messages)
    max_tokens = (base * 100) // 85
    manager = ContextManager(max_tokens=max_tokens, summarizer=summarizer)

    result = manager.build(system_prompt="sys", messages=messages)

    assert summarizer.calls
    assert manager.compaction is not None
    assert manager.last_usage is not None
    assert manager.last_usage.compacted is True
    assert manager.last_usage.fallback is False
    assert manager.last_usage.used_tokens * 100 < max_tokens * 80
    assert result[1:] == [_user("latest")]


def test_auto_compaction_not_triggered_below_eighty_percent():
    summarizer = FakeSummarizer(result="S")
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]
    base = _view_estimate("sys", messages)
    max_tokens = (base * 100) // 70
    manager = ContextManager(max_tokens=max_tokens, summarizer=summarizer)

    result = manager.build(system_prompt="sys", messages=messages)

    assert summarizer.calls == []
    assert manager.compaction is None
    assert manager.last_usage is not None
    assert manager.last_usage.compacted is False
    assert manager.last_usage.fallback is False
    assert result[1:] == messages


def test_summary_failure_between_warning_and_budget_keeps_view():
    summarizer = FakeSummarizer(error=RuntimeError("down"))
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]
    base = _view_estimate("sys", messages)
    max_tokens = (base * 100) // 85
    manager = ContextManager(max_tokens=max_tokens, summarizer=summarizer)

    result = manager.build(system_prompt="sys", messages=messages)

    assert len(summarizer.calls) == 1
    assert manager.compaction is None
    assert manager.last_usage is not None
    assert manager.last_usage.compacted is False
    assert manager.last_usage.fallback is False
    assert result == [{"role": "system", "content": "sys"}, *messages]


def test_tools_are_included_in_budget_estimate():
    summarizer = FakeSummarizer(result="s")
    manager = ContextManager(max_tokens=130, summarizer=summarizer)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]
    tools = [{"type": "function", "function": {"name": "t", "description": "x" * 200}}]

    result = manager.build(system_prompt="sys", messages=messages, tools=tools)

    assert summarizer.calls
    assert result[1:] == [_user("latest")]


def test_summary_none_uses_deterministic_fallback():
    manager = ContextManager(max_tokens=80)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]

    first = manager.build(system_prompt="sys", messages=messages)
    second = manager.build(system_prompt="sys", messages=messages)

    assert first == second
    assert FALLBACK_NOTE in first[0]["content"]
    assert SUMMARY_HEADER not in first[0]["content"]
    assert first[1:] == [_user("latest")]


@pytest.mark.parametrize(
    "summarizer",
    [
        FakeSummarizer(error=RuntimeError("model down")),
        FakeSummarizer(result=""),
        FakeSummarizer(result="   "),
        FakeSummarizer(result=None),
    ],
)
def test_summary_failure_falls_back_without_raising(summarizer):
    manager = ContextManager(max_tokens=80, summarizer=summarizer)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]

    result = manager.build(system_prompt="sys", messages=messages)

    assert FALLBACK_NOTE in result[0]["content"]
    assert SUMMARY_HEADER not in result[0]["content"]
    assert result[1:] == [_user("latest")]
    assert len(summarizer.calls) == 1


def test_latest_user_message_is_always_kept():
    manager = ContextManager(max_tokens=20)
    messages = [_user("q" * 300)]

    result = manager.build(system_prompt="sys", messages=messages)

    assert result[0]["role"] == "system"
    assert result[1] == messages[0]


def test_current_turn_tool_groups_never_split():
    summarizer = FakeSummarizer(result="s")
    manager = ContextManager(max_tokens=140, summarizer=summarizer)
    messages = [
        _user("task"),
        _assistant_call("call_1"),
        _tool_result("call_1", "x" * 40),
        _assistant_call("call_2"),
        _tool_result("call_2", "y" * 40),
    ]

    result = manager.build(system_prompt="sys", messages=messages)

    assert result[1] == _user("task")
    non_system = result[1:]
    validate_messages(non_system)
    assert {"role": "tool", "tool_call_id": "call_2", "content": "y" * 40} in non_system
    assert all(
        not (
            message.get("role") == "tool"
            and message.get("tool_call_id") == "call_1"
        )
        for message in non_system
    )
    assert any(
        message.get("role") == "assistant"
        and message.get("tool_calls", [{}])[0].get("id") == "call_2"
        for message in non_system
    )


def test_old_tool_call_pair_removed_or_kept_together():
    summarizer = FakeSummarizer(result="s")
    manager = ContextManager(max_tokens=100, summarizer=summarizer)
    messages = [
        _user("old"),
        _assistant_call("call_1"),
        _tool_result("call_1", "x" * 100),
        _assistant("old done"),
        _user("latest"),
    ]

    result = manager.build(system_prompt="sys", messages=messages)

    non_system = result[1:]
    validate_messages(non_system)
    assert non_system == [_user("latest")]


def test_summary_batches_long_input_with_previous_summary():
    summarizer = FakeSummarizer(result="S")
    manager = ContextManager(max_tokens=160, summarizer=summarizer)
    messages = [
        _user("old task"),
        _assistant_call("call_1"),
        _tool_result("call_1", "x" * 140),
        _assistant_call("call_2"),
        _tool_result("call_2", "y" * 140),
        _assistant_call("call_3"),
        _tool_result("call_3", "z" * 140),
        _assistant("old done"),
        _user("latest"),
    ]

    result = manager.build(system_prompt="sys", messages=messages)

    assert len(summarizer.calls) >= 2
    assert "已有摘要" in summarizer.calls[1][1]["content"]
    assert result[1:] == [_user("latest")]


def test_summary_cache_reused_for_same_history():
    summarizer = FakeSummarizer(result="S")
    manager = ContextManager(max_tokens=80, summarizer=summarizer)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]

    first = manager.build(system_prompt="sys", messages=messages)
    calls_after_first = len(summarizer.calls)
    second = manager.build(system_prompt="sys", messages=messages)

    assert first == second
    assert calls_after_first >= 1
    assert len(summarizer.calls) == calls_after_first


def test_summary_cache_cleared_after_failure():
    failing = FakeSummarizer(error=RuntimeError("down"))
    manager = ContextManager(max_tokens=80, summarizer=failing)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]
    first = manager.build(system_prompt="sys", messages=messages)
    second = manager.build(system_prompt="sys", messages=messages)

    assert FALLBACK_NOTE in first[0]["content"]
    assert first == second
    assert len(failing.calls) == 2


def test_prior_summary_request_uses_text_messages_only():
    summarizer = FakeSummarizer(result="S")
    manager = ContextManager(max_tokens=160, summarizer=summarizer)
    messages = [
        _user("old"),
        _assistant_call("call_1"),
        _tool_result("call_1", "x" * 300),
        _assistant("done"),
        _user("latest"),
    ]
    manager.build(system_prompt="sys", messages=messages)
    for call in summarizer.calls:
        assert [m["role"] for m in call] == ["system", "user"]
        assert all(isinstance(m["content"], str) for m in call)


def test_llm_summarizer_uses_empty_tools():
    llm = FakeLLM(text="model summary")
    summarizer = LLMSummarizer(llm)
    request = [{"role": "user", "content": "summarize"}]

    assert summarizer.summarize(request) == "model summary"
    assert llm.calls == [(request, [])]



def test_estimate_text_and_payload_tokens():
    assert estimate_text_tokens("") == 0
    assert estimate_text_tokens("hello world") == 3
    assert estimate_text_tokens("你好") == 2
    assert estimate_text_tokens("hello你好") == 4
    messages = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]
    tools = [{"type": "function", "function": {"name": "t"}}]
    assert estimate_payload_tokens(messages, tools) > estimate_payload_tokens(messages)


def test_build_records_usage_and_compaction_flags():
    manager = ContextManager(max_tokens=1000)
    manager.build(system_prompt="sys", messages=[_user("hi")])
    normal = manager.last_usage
    assert normal is not None
    assert normal.max_tokens == 1000
    assert normal.used_tokens < 1000
    assert normal.compacted is False
    assert normal.fallback is False

    summarizer = FakeSummarizer(result="S")
    compacting = ContextManager(max_tokens=80, summarizer=summarizer)
    compacting.build(
        system_prompt="sys",
        messages=[*_old_turn("old answer " + "x" * 120), _user("latest")],
    )
    compacted = compacting.last_usage
    assert compacted is not None
    assert compacted.compacted is True
    assert compacted.fallback is False

    failing = ContextManager(
        max_tokens=80,
        summarizer=FakeSummarizer(error=RuntimeError("down")),
    )
    failing.build(
        system_prompt="sys",
        messages=[*_old_turn("old answer " + "x" * 120), _user("latest")],
    )
    fallback = failing.last_usage
    assert fallback is not None
    assert fallback.compacted is True
    assert fallback.fallback is True


def test_compaction_state_persists_and_is_reused():
    from helloagent.session import CompactionState

    summarizer = FakeSummarizer(result="S")
    manager = ContextManager(max_tokens=80, summarizer=summarizer)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]
    manager.build(system_prompt="sys", messages=messages)
    state = manager.compaction
    assert state is not None
    assert state.covered_message_count == 2
    assert state.summary == "S"
    assert state.updated_at

    reuse_summarizer = FakeSummarizer(result="unused")
    reused = ContextManager(
        max_tokens=80,
        summarizer=reuse_summarizer,
        compaction=state,
    )
    result = reused.build(system_prompt="sys", messages=messages)
    assert reuse_summarizer.calls == []
    assert result[1:] == [_user("latest")]
    assert "S" in result[0]["content"]
    assert reused.compaction == state
    assert reused.last_usage.compacted is False
    assert reused.last_usage.fallback is False


def test_manual_compact_requires_valid_state_and_all_messages():
    from helloagent.session import CompactionState

    summarizer = FakeSummarizer(result="manual summary")
    manager = ContextManager(max_tokens=1000, summarizer=summarizer)
    messages = [*_old_turn("old answer"), _user("latest")]
    state = manager.compact(messages)

    assert state.covered_message_count == len(messages)
    assert state.summary == "manual summary"
    assert manager.compaction == state
    assert len(summarizer.calls) == 1
    with pytest.raises(Exception):
        manager.compact(messages)

    with pytest.raises(Exception):
        ContextManager(max_tokens=100, summarizer=None).compact(messages)
    with pytest.raises(Exception):
        ContextManager(max_tokens=100, summarizer=summarizer).compact([])
    failing = ContextManager(
        max_tokens=100,
        summarizer=FakeSummarizer(error=RuntimeError("down")),
    )
    with pytest.raises(Exception):
        failing.compact(messages)
    assert failing.compaction is None


def test_manual_compact_instructions_are_included():
    summarizer = FakeSummarizer(result="focused summary")
    manager = ContextManager(max_tokens=1000, summarizer=summarizer)
    messages = [*_old_turn("old answer"), _user("latest")]

    state = manager.compact(messages, instructions="  保留 API 错误  ")

    assert state.summary == "focused summary"
    content = summarizer.calls[0][1]["content"]
    assert content.startswith("压缩要求:\n保留 API 错误\n\n")
    assert "需要压缩的对话" in content


def test_manual_compact_blank_instructions_are_omitted():
    summarizer = FakeSummarizer(result="summary")
    manager = ContextManager(max_tokens=1000, summarizer=summarizer)

    manager.compact(
        [*_old_turn("old answer"), _user("latest")], instructions="   "
    )

    assert "压缩要求" not in summarizer.calls[0][1]["content"]


def test_manual_compact_rejects_non_string_instructions():
    manager = ContextManager(
        max_tokens=1000, summarizer=FakeSummarizer(result="s")
    )
    messages = [*_old_turn("old answer"), _user("latest")]
    with pytest.raises(ValueError, match="instructions"):
        manager.compact(messages, instructions=123)  # type: ignore[arg-type]


def test_invalid_compaction_state_constructor_rejected():
    from helloagent.session import CompactionState

    for kwargs in [
        {"covered_message_count": -1, "summary": "s", "updated_at": "2026-12-27T10:00:00Z"},
        {"covered_message_count": True, "summary": "s", "updated_at": "2026-12-27T10:00:00Z"},
        {"covered_message_count": 0, "summary": "", "updated_at": "2026-12-27T10:00:00Z"},
        {"covered_message_count": 0, "summary": "s", "updated_at": ""},
    ]:
        with pytest.raises(ValueError):
            ContextManager(max_tokens=100, compaction=CompactionState(**kwargs))


def test_summary_failure_does_not_commit_compaction_state():
    summarizer = FakeSummarizer(error=RuntimeError("down"))
    manager = ContextManager(max_tokens=80, summarizer=summarizer)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]
    first = manager.build(system_prompt="sys", messages=messages)
    assert manager.compaction is None
    assert manager.last_usage.fallback is True
    second = manager.build(system_prompt="sys", messages=messages)
    assert manager.compaction is None
    assert first == second
    assert len(summarizer.calls) == 2


def test_describe_breakdown_is_read_only_and_sums_to_used():
    summarizer = FakeSummarizer(result="unused")
    manager = ContextManager(max_tokens=1000, summarizer=summarizer)
    messages = [*_old_turn("old answer"), _user("latest")]
    tools = [{"type": "function", "function": {"name": "read_file"}}]

    breakdown = manager.describe(
        system_prompt="sys", messages=messages, tools=tools
    )

    assert summarizer.calls == []
    assert manager.last_usage is None
    assert manager.compaction is None
    assert breakdown.max_tokens == 1000
    assert breakdown.active_message_count == len(messages)
    assert breakdown.total_message_count == len(messages)
    assert breakdown.covered_message_count == 0
    assert breakdown.summary_tokens == 0
    assert breakdown.system_prompt_tokens > 0
    assert breakdown.tools_tokens > 0
    assert breakdown.messages_tokens > 0
    assert (
        breakdown.system_prompt_tokens
        + breakdown.summary_tokens
        + breakdown.tools_tokens
        + breakdown.messages_tokens
        == breakdown.used_tokens
    )
    assert breakdown.remaining_tokens == 1000 - breakdown.used_tokens
    assert breakdown.actual_prompt_tokens is None

    manager.build(system_prompt="sys", messages=messages, tools=tools)
    assert manager.last_usage is not None
    assert manager.last_usage.used_tokens == breakdown.used_tokens


def test_describe_uses_compaction_checkpoint_without_mutation():
    from helloagent.session import CompactionState

    messages = [*_old_turn("old answer"), _user("latest"), _assistant("ok")]
    state = CompactionState(
        covered_message_count=2,
        summary="保留的事实",
        updated_at="2026-12-27T10:00:00Z",
    )
    summarizer = FakeSummarizer(result="unused")
    manager = ContextManager(
        max_tokens=1000, summarizer=summarizer, compaction=state
    )

    breakdown = manager.describe(system_prompt="sys", messages=messages)

    assert summarizer.calls == []
    assert manager.compaction == state
    assert manager.last_usage is None
    assert breakdown.covered_message_count == 2
    assert breakdown.active_message_count == 2
    assert breakdown.total_message_count == 4
    assert breakdown.summary_tokens > 0
    assert (
        breakdown.system_prompt_tokens
        + breakdown.summary_tokens
        + breakdown.tools_tokens
        + breakdown.messages_tokens
        == breakdown.used_tokens
    )


def test_describe_remaining_tokens_never_negative():
    from helloagent.context import ContextBreakdown

    breakdown = ContextBreakdown(
        used_tokens=1200,
        max_tokens=1000,
        system_prompt_tokens=100,
        summary_tokens=0,
        tools_tokens=100,
        messages_tokens=1000,
        active_message_count=1,
        total_message_count=1,
        covered_message_count=0,
    )
    assert breakdown.remaining_tokens == 0


def test_describe_rejects_invalid_inputs():
    from helloagent.session import CompactionState

    manager = ContextManager(max_tokens=1000)
    with pytest.raises(ValueError, match="messages"):
        manager.describe(system_prompt="sys", messages="bad")  # type: ignore[arg-type]
    state = CompactionState(
        covered_message_count=2,
        summary="S",
        updated_at="2026-12-27T10:00:00Z",
    )
    invalid = ContextManager(max_tokens=1000, compaction=state)
    with pytest.raises(ValueError, match="压缩检查点"):
        invalid.describe(system_prompt="sys", messages=[_user("only one")])
