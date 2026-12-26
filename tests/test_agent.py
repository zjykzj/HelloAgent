"""Agent 循环单测：用脚本化假 LLM 驱动循环，不调用真实 API。"""
import json
from itertools import count

import pytest

from helloagent.agent import Agent, AgentError, build_system_prompt
from helloagent.llm import LLMError, ModelReply, ToolCall
from tools import registry as registry_module
from tools.spec import ToolResult, ToolSpec

_call_ids = count(1)


def final_reply(text: str) -> ModelReply:
    return ModelReply(raw={"role": "assistant", "content": text}, text=text)


def tool_reply(calls: list[tuple[str, dict]]) -> ModelReply:
    tool_calls = [
        ToolCall(id=f"call_{next(_call_ids)}", name=name, arguments=arguments)
        for name, arguments in calls
    ]
    raw = {
        "role": "assistant",
        "tool_calls": [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
            }
            for tc in tool_calls
        ],
    }
    return ModelReply(raw=raw, tool_calls=tool_calls)


class ScriptedLLM:
    """按脚本依次返回回复；记录每次调用收到的 messages 和 tools。"""

    def __init__(self, replies: list[ModelReply]):
        self.replies = list(replies)
        self.calls: list[tuple[list[dict], list[dict]]] = []

    def complete(self, messages, tools):
        self.calls.append((list(messages), tools))
        return self.replies.pop(0)


class FailingLLM:
    def __init__(self, exc: Exception):
        self.exc = exc

    def complete(self, messages, tools):
        raise self.exc


class TestBasics:
    def test_single_text_response(self):
        llm = ScriptedLLM([final_reply("你好")])
        agent = Agent(llm)

        response = agent.chat("hi")

        assert response.text == "你好"
        assert response.steps == []
        assert [m["role"] for m in agent.history()] == [
            "system",
            "user",
            "assistant",
        ]
        tools = llm.calls[0][1]
        assert {t["function"]["name"] for t in tools} == {"count_words"}

    def test_empty_final_text_returns_empty_string(self):
        llm = ScriptedLLM([ModelReply(raw={"role": "assistant"})])
        agent = Agent(llm)
        assert agent.chat("hi").text == ""

    def test_system_prompt_contains_workspace_and_tools(self, tmp_path):
        prompt = build_system_prompt(cwd=tmp_path)
        assert str(tmp_path) in prompt
        assert "count_words" in prompt
        assert "Read" not in prompt and "Glob" not in prompt and "Grep" not in prompt

        agent = Agent(ScriptedLLM([]), cwd=tmp_path)
        assert str(tmp_path) in agent.history()[0]["content"]

    def test_custom_system_prompt_overrides_default(self):
        agent = Agent(ScriptedLLM([]), system_prompt="自定义提示")
        assert agent.history() == [{"role": "system", "content": "自定义提示"}]

    def test_invalid_max_rounds(self):
        with pytest.raises(ValueError):
            Agent(ScriptedLLM([]), max_rounds=0)

    def test_non_utf8_message_rejected(self):
        llm = ScriptedLLM([])
        agent = Agent(llm)
        with pytest.raises(ValueError, match="无法编码"):
            agent.chat("bad \ud800")
        assert len(agent.history()) == 1

    def test_non_string_message_rejected(self):
        agent = Agent(ScriptedLLM([]))
        with pytest.raises(ValueError, match="字符串"):
            agent.chat(123)  # type: ignore[arg-type]
        assert len(agent.history()) == 1


class TestToolLoop:
    def test_count_words_tool_call_and_tool_message(self):
        llm = ScriptedLLM(
            [
                tool_reply([("count_words", {"text": "the quick brown fox"})]),
                final_reply("共有 4 个单词"),
            ]
        )
        agent = Agent(llm)

        response = agent.chat("统计句子")

        assert response.text == "共有 4 个单词"
        assert len(response.steps) == 1
        step = response.steps[0]
        assert step.call_id.startswith("call_")
        assert step.name == "count_words"
        assert step.arguments == {"text": "the quick brown fox"}
        assert step.result.ok
        assert step.result.data == {"count": 4}

        roles = [m["role"] for m in agent.history()]
        assert roles == ["system", "user", "assistant", "tool", "assistant"]
        tool_message = agent.history()[3]
        assert tool_message["tool_call_id"] == step.call_id
        assert tool_message["content"] == '{"count": 4}'

    def test_multi_step_tool_calls(self):
        llm = ScriptedLLM(
            [
                tool_reply([("count_words", {"text": "one two"})]),
                tool_reply([("count_words", {"text": "one two three"})]),
                tool_reply([("count_words", {"text": "one"})]),
                final_reply("完成"),
            ]
        )
        agent = Agent(llm)

        response = agent.chat("连续统计")

        assert [step.name for step in response.steps] == ["count_words"] * 3
        assert all(step.result.ok for step in response.steps)
        assert [step.result.data["count"] for step in response.steps] == [2, 3, 1]
        assert [m["role"] for m in agent.history()] == [
            "system",
            "user",
            "assistant",
            "tool",
            "assistant",
            "tool",
            "assistant",
            "tool",
            "assistant",
        ]

    def test_multiple_tool_calls_in_one_reply(self):
        llm = ScriptedLLM(
            [
                tool_reply(
                    [
                        ("count_words", {"text": "one two"}),
                        ("count_words", {"text": "three"}),
                    ]
                ),
                final_reply("完成"),
            ]
        )
        agent = Agent(llm)

        response = agent.chat("一次统计两段")

        assert [step.arguments["text"] for step in response.steps] == [
            "one two",
            "three",
        ]
        assert len({step.call_id for step in response.steps}) == 2
        roles = [m["role"] for m in agent.history()]
        assert roles == ["system", "user", "assistant", "tool", "tool", "assistant"]
        tool_ids = [m["tool_call_id"] for m in agent.history() if m["role"] == "tool"]
        assert len(set(tool_ids)) == 2

    def test_unknown_tool_returns_failure_to_model(self):
        llm = ScriptedLLM(
            [tool_reply([("NoSuchTool", {})]), final_reply("工具不存在")]
        )
        agent = Agent(llm)

        response = agent.chat("调用未知工具")

        assert not response.steps[0].result.ok
        assert "未知工具" in response.steps[0].result.error
        tool_message = [m for m in agent.history() if m["role"] == "tool"][0]
        assert tool_message["content"].startswith("错误: 未知工具")

    def test_bad_arguments_return_failure_to_model(self):
        llm = ScriptedLLM([tool_reply([("count_words", {})]), final_reply("参数不对")])
        agent = Agent(llm)

        response = agent.chat("统计")

        assert not response.steps[0].result.ok
        assert "参数错误" in response.steps[0].result.error
        assert response.text == "参数不对"

    def test_truncated_result_keeps_marker_in_tool_message(self):
        before = set(registry_module._registry)
        try:
            long_text = "x" * 20000
            registry_module.register(
                ToolSpec(
                    name="__test_long__",
                    description="long",
                    parameters={"type": "object", "properties": {}},
                ),
                lambda: ToolResult.success(long_text),
            )
            llm = ScriptedLLM(
                [
                    tool_reply([("__test_long__", {})]),
                    final_reply("收到长结果"),
                ]
            )
            agent = Agent(llm)

            response = agent.chat("返回长结果")

            assert response.steps[0].result.truncated is True
            tool_message = [m for m in agent.history() if m["role"] == "tool"][0]
            assert "已截断" in tool_message["content"]
            assert [m["role"] for m in agent.history()] == [
                "system",
                "user",
                "assistant",
                "tool",
                "assistant",
            ]
        finally:
            for name in set(registry_module._registry) - before:
                registry_module._registry.pop(name, None)

    def test_history_persists_across_chats(self):
        llm = ScriptedLLM([final_reply("第一轮"), final_reply("第二轮")])
        agent = Agent(llm)

        agent.chat("一")
        agent.chat("二")

        assert [m["role"] for m in agent.history()] == [
            "system",
            "user",
            "assistant",
            "user",
            "assistant",
        ]
        assert len(llm.calls[1][0]) == 4


class TestRollbackAndGuard:
    def test_llm_failure_rolls_back_turn(self):
        class FailOnceLLM:
            def __init__(self, replies):
                self.replies = list(replies)
                self.failed = False

            def complete(self, messages, tools):
                if not self.failed:
                    self.failed = True
                    raise LLMError("模型服务调用失败。")
                return self.replies.pop(0)

        agent = Agent(FailOnceLLM([final_reply("恢复")]))
        with pytest.raises(LLMError):
            agent.chat("失败")
        assert [m["role"] for m in agent.history()] == ["system"]

        assert agent.chat("重试").text == "恢复"
        assert [m["role"] for m in agent.history()] == [
            "system",
            "user",
            "assistant",
        ]

    def test_llm_failure_after_tool_call_rolls_back_whole_turn(self):
        class ToolThenFailLLM:
            def __init__(self):
                self.calls = 0

            def complete(self, messages, tools):
                self.calls += 1
                if self.calls == 1:
                    return tool_reply([("count_words", {"text": "one"})])
                raise LLMError("模型服务调用失败。")

        agent = Agent(ToolThenFailLLM())
        with pytest.raises(LLMError):
            agent.chat("统计")
        assert [m["role"] for m in agent.history()] == ["system"]

    def test_max_rounds_guard(self):
        llm = ScriptedLLM(
            [
                tool_reply([("count_words", {"text": "one"})]),
                tool_reply([("count_words", {"text": "two"})]),
            ]
        )
        agent = Agent(llm, max_rounds=2)

        with pytest.raises(AgentError, match="最大轮数\\(2\\)"):
            agent.chat("一直统计")

        history = agent.history()
        assert [m["role"] for m in history] == [
            "system",
            "user",
            "assistant",
            "tool",
            "assistant",
            "tool",
        ]
        tool_ids = {m["tool_call_id"] for m in history if m["role"] == "tool"}
        call_ids = {
            tc["id"]
            for m in history
            if m["role"] == "assistant"
            for tc in m.get("tool_calls", [])
        }
        assert tool_ids == call_ids
