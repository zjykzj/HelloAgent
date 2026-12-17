"""编排层单测:用脚本化假 LLM 驱动 Agent 循环,不调用真实 API。

覆盖:单步/多步工具调用、多轮历史、工具错误回传、LLM 失败回滚、
最大轮数护栏、清空历史。
"""
import json

import pytest

from scratch.core.agent import Agent, AgentError
from scratch.core.llm import LLMReply, ToolCall


def final_reply(text: str) -> LLMReply:
    return LLMReply(raw={"role": "assistant", "content": text}, text=text)


def tool_reply(calls: list[tuple[str, dict]]) -> LLMReply:
    """构造一次"模型请求工具调用"的回复。calls: [(name, arguments), ...]"""
    tool_calls = [
        ToolCall(id=f"call_{i}", name=name, arguments=arguments)
        for i, (name, arguments) in enumerate(calls)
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
    return LLMReply(raw=raw, tool_calls=tool_calls)


class ScriptedLLM:
    """按脚本依次返回回复;记录每次调用收到的 messages 和 tools 供断言。"""

    def __init__(self, replies: list[LLMReply]):
        self.replies = list(replies)
        self.calls: list[tuple[list[dict], list[dict]]] = []

    def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        self.calls.append((messages, tools))
        return self.replies.pop(0)


class TestAgentLoop:
    def test_single_tool_call(self):
        llm = ScriptedLLM([tool_reply([("add", {"a": 3, "b": 5})]), final_reply("3+5=8")])
        agent = Agent(llm=llm)
        response = agent.chat("3加5等于多少")

        assert response.text == "3+5=8"
        assert response.result == 8
        assert [s.name for s in response.steps] == ["add"]

        # 传给 LLM 的工具 schema 应来自网关
        tools = llm.calls[0][1]
        assert {t["function"]["name"] for t in tools} == {"add", "subtract", "multiply", "divide"}

    def test_multi_step_in_one_request(self):
        llm = ScriptedLLM(
            [
                tool_reply([("add", {"a": 3, "b": 5})]),
                tool_reply([("multiply", {"a": 8, "b": 2})]),
                final_reply("结果是 16"),
            ]
        )
        response = Agent(llm=llm).chat("算一下 (3+5)×2")

        assert response.text == "结果是 16"
        assert response.result == 16
        assert [s.name for s in response.steps] == ["add", "multiply"]

        # 第二轮的 LLM 请求应能看到第一步工具结果回传
        second_call_messages = llm.calls[1][0]
        tool_msgs = [m for m in second_call_messages if m["role"] == "tool"]
        assert any("8" in m["content"] for m in tool_msgs)

    def test_multi_turn_history(self):
        llm = ScriptedLLM(
            [
                tool_reply([("add", {"a": 3, "b": 5})]),
                final_reply("8"),
                tool_reply([("subtract", {"a": 8, "b": 2})]),
                final_reply("6"),
            ]
        )
        agent = Agent(llm=llm)

        first = agent.chat("3+5")
        assert first.result == 8

        second = agent.chat("再减2")
        assert second.result == 6

        # 第二轮请求的上下文里应包含第一轮的用户消息与工具结果
        second_call_messages = llm.calls[2][0]
        contents = " ".join(str(m.get("content", "")) for m in second_call_messages)
        assert "3+5" in contents and "再减2" in contents

    def test_tool_error_relayed_to_llm(self):
        llm = ScriptedLLM(
            [
                tool_reply([("divide", {"a": 5, "b": 0})]),
                final_reply("抱歉,除数不能为零。"),
            ]
        )
        response = Agent(llm=llm).chat("5除以0")

        assert response.text == "抱歉,除数不能为零。"
        assert response.result is None  # 最后一轮工具失败,结果块为空
        assert not response.steps[0].result.ok

        # 错误消息应作为工具结果回传给 LLM
        tool_msgs = [m for m in llm.calls[1][0] if m["role"] == "tool"]
        assert any("除数不能为零" in m["content"] for m in tool_msgs)

    def test_llm_failure_rolls_back_and_returns_text(self):
        class FailingLLM:
            def complete(self, messages, tools):
                raise RuntimeError("boom")

        agent = Agent(llm=FailingLLM())
        response = agent.chat("你好")

        assert "模型服务调用失败" in response.text
        # 本轮已回滚,历史只剩系统提示词,不留悬挂的 tool_call
        assert len(agent.history()) == 1

    def test_max_rounds_guard(self):
        llm = ScriptedLLM([tool_reply([("add", {"a": 1, "b": 1})])] * 10)
        with pytest.raises(AgentError, match="最大工具调用轮数"):
            Agent(llm=llm).chat("无限循环")

    def test_reset(self):
        llm = ScriptedLLM([tool_reply([("add", {"a": 1, "b": 1})]), final_reply("2")])
        agent = Agent(llm=llm)
        agent.chat("1+1")
        assert len(agent.history()) > 1

        agent.reset()
        assert len(agent.history()) == 1
        assert agent.history()[0]["role"] == "system"
