"""启动装配单测：工具注册、客户端创建与确认器注入。"""
from types import SimpleNamespace

import pytest

import helloagent.startup as startup
from helloagent.agent import Agent
from helloagent.approval import ApprovalDecision, ApprovalRequest
from helloagent.config import Settings
from helloagent.llm import ModelReply
from helloagent.context import SUMMARY_HEADER
from tools.registry import requires_approval, schemas


class FakeLLM:
    def __init__(self):
        self.calls = []

    def complete(self, messages, tools):
        self.calls.append((list(messages), tools))
        return ModelReply(raw={"role": "assistant", "content": "ok"}, text="ok")


class RecordingApprover:
    def __init__(self):
        self.requests = []

    def approve(self, request: ApprovalRequest) -> ApprovalDecision:
        self.requests.append(request)
        return ApprovalDecision.deny("n")


def test_build_agent_registers_workspace_tools_and_injects_llm(tmp_path):
    settings = Settings(api_key="k", workspace_root=tmp_path, max_rounds=4)
    llm = FakeLLM()
    approver = RecordingApprover()

    agent = startup.build_agent(settings, llm=llm, approver=approver)

    assert isinstance(agent, Agent)
    names = {schema["function"]["name"] for schema in schemas()}
    assert {
        "count_words",
        "Glob",
        "Grep",
        "Read",
        "Write",
        "Edit",
        "Bash",
    } <= names
    assert requires_approval("Write") is True
    assert requires_approval("Edit") is True
    assert requires_approval("Glob") is False
    assert requires_approval("Bash") is True
    assert str(tmp_path) in agent.history()[0]["content"]
    assert agent.chat("hi").text == "ok"
    assert len(llm.calls) == 1


def test_build_agent_creates_llm_client_when_not_injected(monkeypatch, tmp_path):
    settings = Settings(api_key="k", workspace_root=tmp_path)
    seen = {}
    fake_client = FakeLLM()

    def fake_llm_client(passed_settings):
        seen["settings"] = passed_settings
        return fake_client

    monkeypatch.setattr(startup, "LLMClient", fake_llm_client)

    agent = startup.build_agent(settings)

    assert seen["settings"] is settings
    assert agent.chat("hi").text == "ok"


def test_build_agent_registers_bash_with_sanitized_environment(
    monkeypatch, tmp_path
):
    from tools.registry import call

    monkeypatch.setenv("DEEPSEEK_API_KEY", "top-secret")
    monkeypatch.setenv("OTHER_SECRET", "top-secret")
    monkeypatch.setenv("KEEP_VISIBLE", "visible")
    settings = Settings(api_key="top-secret", workspace_root=tmp_path)
    startup.build_agent(settings, llm=FakeLLM())

    result = call(
        "Bash",
        {
            "command": (
                "printf '%s|%s|%s' "
                '"${DEEPSEEK_API_KEY:-none}" '
                '"${OTHER_SECRET:-none}" '
                '"${KEEP_VISIBLE:-none}"'
            )
        },
    )

    assert result.ok
    assert result.data == "none|none|visible"


def test_build_agent_duplicate_registration_raises(tmp_path):
    settings = Settings(api_key="k", workspace_root=tmp_path)
    startup.build_agent(settings, llm=FakeLLM())
    with pytest.raises(ValueError, match="工具名重复"):
        startup.build_agent(settings, llm=FakeLLM())


def test_build_agent_wires_budget_and_llm_summarizer(tmp_path):
    settings = Settings(
        api_key="k",
        workspace_root=tmp_path,
        context_tokens=250,
    )
    llm = FakeLLM()
    initial = [
        {"role": "user", "content": "old"},
        {"role": "assistant", "content": "x" * 200},
    ]

    agent = startup.build_agent(settings, llm=llm, initial_history=initial)
    response = agent.chat("latest")

    assert response.text == "ok"
    assert len(llm.calls) >= 2
    assert llm.calls[0][1] == []  # 摘要请求不携带工具说明
    assert llm.calls[-1][1]  # 主模型请求携带工具说明
    assert SUMMARY_HEADER in llm.calls[-1][0][0]["content"]
    assert agent.conversation_messages()[: len(initial)] == initial


def test_build_agent_passes_initial_history_and_context_manager(tmp_path):
    settings = Settings(api_key="k", workspace_root=tmp_path)
    llm = FakeLLM()
    initial = [
        {"role": "user", "content": "old"},
        {"role": "assistant", "content": "old answer"},
    ]

    agent = startup.build_agent(settings, llm=llm, initial_history=initial)
    agent.chat("new")

    assert [m["role"] for m in agent.history()] == [
        "system",
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert agent.conversation_messages()[: len(initial)] == initial


def test_build_agent_accepts_initial_compaction(tmp_path):
    from helloagent.session import CompactionState

    state = CompactionState(
        covered_message_count=0,
        summary="old summary",
        updated_at="2026-12-27T10:00:00Z",
    )
    settings = Settings(api_key="k", workspace_root=tmp_path)
    agent = startup.build_agent(
        settings,
        llm=FakeLLM(),
        initial_history=[],
        initial_compaction=state,
    )
    assert agent.conversation_compaction() == state


def test_build_agent_rejects_initial_compaction_with_context_manager(tmp_path):
    from helloagent.context import ContextManager
    from helloagent.session import CompactionState

    settings = Settings(api_key="k", workspace_root=tmp_path)
    state = CompactionState(
        covered_message_count=0,
        summary="old summary",
        updated_at="2026-12-27T10:00:00Z",
    )
    with pytest.raises(ValueError, match="不能同时提供"):
        startup.build_agent(
            settings,
            llm=FakeLLM(),
            initial_compaction=state,
            context_manager=ContextManager(max_tokens=1000),
        )
