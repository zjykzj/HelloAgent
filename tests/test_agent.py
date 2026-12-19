"""编排层单测:用脚本化假 LLM 驱动 Agent 循环,不调用真实 API。"""
import json
from itertools import count

import pytest

from helloagent import config
from helloagent.agent import (
    Agent,
    AgentError,
    ChatAborted,
    build_system_prompt,
)
from helloagent.llm import LLMError, LLMReply, ToolCall
from helloagent.session import Session
from helloagent.types import (
    PermissionDecision,
    TextDelta,
    ToolEnd,
    ToolStart,
)

_call_ids = count(1)


def final_reply(text: str) -> LLMReply:
    return LLMReply(raw={"role": "assistant", "content": text}, text=text)


def tool_reply(calls: list[tuple[str, dict]]) -> LLMReply:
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
    return LLMReply(raw=raw, tool_calls=tool_calls)


class ScriptedLLM:
    """按脚本依次返回回复;记录每次调用收到的 messages 和 tools 供断言。"""

    def __init__(self, replies: list[LLMReply]):
        self.replies = list(replies)
        self.calls: list[tuple[list[dict], list[dict]]] = []

    def complete(self, messages, tools, on_text_delta=None):
        self.calls.append((list(messages), tools))
        reply = self.replies.pop(0)
        if on_text_delta is not None and reply.text:
            on_text_delta(reply.text)
        return reply


class FailingLLM:
    def __init__(self, exc: Exception):
        self.exc = exc

    def complete(self, messages, tools, on_text_delta=None):
        raise self.exc


def make_agent(llm, **kwargs):
    kwargs.setdefault("memory_file", "")
    return Agent(llm=llm, **kwargs)


class TestBasics:
    def test_single_text_response_streams(self):
        llm = ScriptedLLM([final_reply("你好")])
        agent = make_agent(llm)
        events = []

        response = agent.chat("hi", on_event=events.append)

        assert response.text == "你好"
        assert response.steps == []
        assert events == [TextDelta("你好")]
        assert [m["role"] for m in agent.history()] == ["system", "user", "assistant"]
        tools = llm.calls[0][1]
        assert {t["function"]["name"] for t in tools} == {
            "Bash",
            "Edit",
            "Glob",
            "Grep",
            "Read",
            "Write",
        }

    def test_invalid_utf8_message_rejected(self):
        llm = ScriptedLLM([])
        agent = make_agent(llm)
        with pytest.raises(ValueError, match="无法编码"):
            agent.chat("bad \ud800")
        assert len(agent.history()) == 1

    def test_system_prompt_includes_memory_file(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "CLAUDE.md").write_text("项目约定:使用中文回答", encoding="utf-8")

        prompt = build_system_prompt(memory_file="CLAUDE.md")
        assert str(tmp_path) in prompt
        assert "项目约定:使用中文回答" in prompt

        agent = Agent(llm=ScriptedLLM([]), memory_file="CLAUDE.md")
        assert "项目约定:使用中文回答" in agent.history()[0]["content"]

        disabled = build_system_prompt(memory_file="")
        assert "项目约定" not in disabled


class TestToolLoop:
    def test_read_only_tool_skips_permission(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "note.txt").write_text("line1\nline2\n", encoding="utf-8")
        permission_calls = []

        def handler(spec, arguments):
            permission_calls.append(spec.name)
            return PermissionDecision.DENY

        llm = ScriptedLLM(
            [
                tool_reply([("Read", {"file_path": "note.txt"})]),
                final_reply("读取完成"),
            ]
        )
        events = []
        agent = make_agent(llm, permission_handler=handler)

        response = agent.chat("读文件", on_event=events.append)

        assert permission_calls == []
        assert response.steps[0].result.ok
        assert "1\tline1" in response.steps[0].result.data["content"]
        assert [type(e).__name__ for e in events] == [
            "ToolStart",
            "ToolEnd",
            "TextDelta",
        ]
        tool_messages = [m for m in agent.history() if m["role"] == "tool"]
        assert len(tool_messages) == 1
        assert "line1" in tool_messages[0]["content"]

    def test_side_effect_tool_denied(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        permission_calls = []

        def handler(spec, arguments):
            permission_calls.append((spec.name, arguments))
            return PermissionDecision.DENY

        llm = ScriptedLLM(
            [
                tool_reply([("Write", {"file_path": "x.txt", "content": "data"})]),
                final_reply("未创建文件"),
            ]
        )
        events = []
        agent = make_agent(llm, permission_handler=handler)

        response = agent.chat("写文件", on_event=events.append)

        assert len(permission_calls) == 1
        assert not (tmp_path / "x.txt").exists()
        assert not response.steps[0].result.ok
        assert "拒绝" in response.steps[0].result.error
        assert not any(isinstance(e, ToolStart) for e in events)
        assert any(isinstance(e, ToolEnd) for e in events)
        tool_message = [m for m in agent.history() if m["role"] == "tool"][0]
        assert "用户拒绝了工具调用" in tool_message["content"]

    def test_allow_once_prompts_every_time(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        prompts = []

        def handler(spec, arguments):
            prompts.append(arguments["file_path"])
            return PermissionDecision.ALLOW_ONCE

        llm = ScriptedLLM(
            [
                tool_reply(
                    [
                        ("Write", {"file_path": "a.txt", "content": "a"}),
                        ("Write", {"file_path": "b.txt", "content": "b"}),
                    ]
                ),
                final_reply("完成"),
            ]
        )
        agent = make_agent(llm, permission_handler=handler)
        response = agent.chat("写两个文件")

        assert prompts == ["a.txt", "b.txt"]
        assert response.steps[0].result.ok and response.steps[1].result.ok
        assert (tmp_path / "a.txt").read_text() == "a"
        assert (tmp_path / "b.txt").read_text() == "b"

    def test_allow_always_prompts_once(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        prompts = []

        def handler(spec, arguments):
            prompts.append(spec.name)
            return PermissionDecision.ALLOW_ALWAYS

        llm = ScriptedLLM(
            [
                tool_reply(
                    [
                        ("Write", {"file_path": "a.txt", "content": "a"}),
                        ("Write", {"file_path": "b.txt", "content": "b"}),
                    ]
                ),
                final_reply("完成"),
            ]
        )
        agent = make_agent(llm, permission_handler=handler)
        agent.chat("写两个文件")

        assert prompts == ["Write"]
        assert (tmp_path / "b.txt").exists()

    def test_no_handler_denies_side_effect_tools(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        llm = ScriptedLLM(
            [
                tool_reply([("Write", {"file_path": "x.txt", "content": "data"})]),
                final_reply("被拒绝"),
            ]
        )
        agent = make_agent(llm)
        response = agent.chat("写文件")
        assert not (tmp_path / "x.txt").exists()
        assert not response.steps[0].result.ok

    def test_unknown_tool_returns_failure(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        llm = ScriptedLLM(
            [tool_reply([("NoSuchTool", {})]), final_reply("工具不存在")]
        )
        agent = make_agent(llm)
        response = agent.chat("调用未知工具")
        assert not response.steps[0].result.ok
        assert "未知工具" in response.steps[0].result.error

    def test_multi_step_events_and_steps(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        llm = ScriptedLLM(
            [
                tool_reply([("Write", {"file_path": "a.txt", "content": "hey"})]),
                tool_reply([("Read", {"file_path": "a.txt"})]),
                final_reply("完成"),
            ]
        )
        events = []
        agent = make_agent(
            llm,
            permission_handler=lambda spec, arguments: PermissionDecision.ALLOW_ONCE,
        )
        response = agent.chat("写后读", on_event=events.append)

        assert [s.name for s in response.steps] == ["Write", "Read"]
        assert [type(e).__name__ for e in events] == [
            "ToolStart",
            "ToolEnd",
            "ToolStart",
            "ToolEnd",
            "TextDelta",
        ]
        assert isinstance(events[0], ToolStart)


class TestErrors:
    def test_llm_error_rolls_back(self):
        agent = make_agent(FailingLLM(LLMError("boom", kind="connection")))
        with pytest.raises(LLMError):
            agent.chat("hi")
        assert len(agent.history()) == 1

    def test_generic_llm_exception_wrapped_and_rolled_back(self):
        agent = make_agent(FailingLLM(RuntimeError("boom")))
        with pytest.raises(LLMError) as excinfo:
            agent.chat("hi")
        assert excinfo.value.kind == "unknown"
        assert excinfo.value.detail == "boom"
        assert len(agent.history()) == 1

    def test_keyboard_interrupt_aborts_and_rolls_back(self):
        agent = make_agent(FailingLLM(KeyboardInterrupt()))
        with pytest.raises(ChatAborted):
            agent.chat("hi")
        assert len(agent.history()) == 1

    def test_max_rounds_guard_keeps_valid_pairs(self, monkeypatch):
        monkeypatch.setattr(config, "MAX_TOOL_ROUNDS", 2)
        llm = ScriptedLLM(
            [
                tool_reply([("Read", {"file_path": "x"})]),
                tool_reply([("Read", {"file_path": "x"})]),
                tool_reply([("Read", {"file_path": "x"})]),
            ]
        )
        agent = make_agent(llm)
        with pytest.raises(AgentError, match="最大工具调用轮数"):
            agent.chat("循环")

        history = agent.history()
        assistant_ids = {
            tc["id"]
            for m in history
            if m["role"] == "assistant"
            for tc in m.get("tool_calls", [])
        }
        tool_ids = [
            m["tool_call_id"] for m in history if m["role"] == "tool"
        ]
        assert set(tool_ids) == assistant_ids
        assert len(tool_ids) == len(assistant_ids)


class TestSessionAndCompact:
    def test_session_save_restore_and_reset(self, tmp_path):
        session = Session.create(tmp_path)
        llm1 = ScriptedLLM([final_reply("第一轮回答")])
        agent1 = make_agent(llm1, session=session)
        agent1.chat("第一轮问题")
        assert len(session.load()) == 2

        restored = Session.from_id(session.id, tmp_path)
        llm2 = ScriptedLLM([final_reply("第二轮回答")])
        agent2 = make_agent(llm2, session=restored)
        roles = [m["role"] for m in agent2.history()]
        assert roles == ["system", "user", "assistant"]

        agent2.chat("第二轮问题")
        assert len(restored.load()) == 4
        assert llm2.calls[0][0][1]["content"] == "第一轮问题"

        agent2.reset()
        assert len(agent2.history()) == 1
        assert restored.load() == []

    def test_session_persists_tool_messages(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "a.txt").write_text("hi\n", encoding="utf-8")
        session = Session.create(tmp_path / "sessions")
        llm = ScriptedLLM(
            [
                tool_reply([("Read", {"file_path": "a.txt"})]),
                final_reply("ok"),
            ]
        )
        agent = make_agent(llm, session=session)
        agent.chat("读")

        stored = session.load()
        assert stored[1]["role"] == "assistant"
        assert stored[1]["tool_calls"][0]["function"]["name"] == "Read"
        assert stored[2]["role"] == "tool"
        assert stored[2]["tool_call_id"] == stored[1]["tool_calls"][0]["id"]

    def test_compact_replaces_history_with_summary(self, tmp_path):
        session = Session.create(tmp_path)
        llm = ScriptedLLM([final_reply("正常回答"), final_reply("这是摘要")])
        agent = make_agent(llm, session=session)
        agent.chat("问题")
        assert len(agent.history()) == 3

        summary = agent.compact()

        assert summary == "这是摘要"
        assert len(agent.history()) == 2
        assert agent.history()[1]["role"] == "assistant"
        assert "[对话摘要]" in agent.history()[1]["content"]
        assert llm.calls[1][1] == []
        assert len(session.load()) == 1

    def test_compact_without_history_skips_llm(self):
        llm = ScriptedLLM([])
        agent = make_agent(llm)
        assert agent.compact() == ""
        assert llm.calls == []

    def test_compact_failure_preserves_history(self):
        class SequenceLLM(ScriptedLLM):
            def complete(self, messages, tools, on_text_delta=None):
                if not tools:
                    raise LLMError("boom", kind="connection")
                return super().complete(messages, tools, on_text_delta)

        llm = SequenceLLM([final_reply("回答")])
        agent = make_agent(llm)
        agent.chat("问题")
        before = agent.history()
        with pytest.raises(LLMError):
            agent.compact()
        assert agent.history() == before
