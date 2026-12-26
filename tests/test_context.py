"""上下文管理单测：预算、分组、摘要、兜底裁剪与摘要缓存。"""
import json
from types import SimpleNamespace

import pytest

from helloagent.context import (
    FALLBACK_NOTE,
    SUMMARY_HEADER,
    ContextManager,
    LLMSummarizer,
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
        ContextManager(char_budget=budget)


def test_under_budget_returns_full_messages_with_copies():
    manager = ContextManager(char_budget=1000)
    messages = [_user("hello"), _assistant("world")]
    result = manager.build(system_prompt="sys", messages=messages)

    assert result == [{"role": "system", "content": "sys"}, *messages]
    assert result is not messages
    result[1]["content"] = "changed"
    assert messages[0]["content"] == "hello"


def test_over_budget_summarizes_old_turn_and_keeps_latest():
    summarizer = FakeSummarizer(result="short summary")
    manager = ContextManager(char_budget=200, summarizer=summarizer)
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


def test_tools_are_included_in_budget_estimate():
    summarizer = FakeSummarizer(result="s")
    manager = ContextManager(char_budget=220, summarizer=summarizer)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]
    tools = [{"type": "function", "function": {"name": "t", "description": "x" * 200}}]

    result = manager.build(system_prompt="sys", messages=messages, tools=tools)

    assert summarizer.calls
    assert result[1:] == [_user("latest")]


def test_summary_none_uses_deterministic_fallback():
    manager = ContextManager(char_budget=200)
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
    manager = ContextManager(char_budget=200, summarizer=summarizer)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]

    result = manager.build(system_prompt="sys", messages=messages)

    assert FALLBACK_NOTE in result[0]["content"]
    assert SUMMARY_HEADER not in result[0]["content"]
    assert result[1:] == [_user("latest")]
    assert len(summarizer.calls) == 1


def test_latest_user_message_is_always_kept():
    manager = ContextManager(char_budget=80)
    messages = [_user("q" * 300)]

    result = manager.build(system_prompt="sys", messages=messages)

    assert result[0]["role"] == "system"
    assert result[1] == messages[0]


def test_current_turn_tool_groups_never_split():
    summarizer = FakeSummarizer(result="s")
    manager = ContextManager(char_budget=380, summarizer=summarizer)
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
    manager = ContextManager(char_budget=380, summarizer=summarizer)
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
    manager = ContextManager(char_budget=450, summarizer=summarizer)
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
    manager = ContextManager(char_budget=200, summarizer=summarizer)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]

    first = manager.build(system_prompt="sys", messages=messages)
    calls_after_first = len(summarizer.calls)
    second = manager.build(system_prompt="sys", messages=messages)

    assert first == second
    assert calls_after_first >= 1
    assert len(summarizer.calls) == calls_after_first


def test_summary_cache_cleared_after_failure():
    failing = FakeSummarizer(error=RuntimeError("down"))
    manager = ContextManager(char_budget=200, summarizer=failing)
    messages = [*_old_turn("old answer " + "x" * 120), _user("latest")]
    first = manager.build(system_prompt="sys", messages=messages)
    second = manager.build(system_prompt="sys", messages=messages)

    assert FALLBACK_NOTE in first[0]["content"]
    assert first == second
    assert len(failing.calls) == 2


def test_prior_summary_request_uses_text_messages_only():
    summarizer = FakeSummarizer(result="S")
    manager = ContextManager(char_budget=450, summarizer=summarizer)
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
