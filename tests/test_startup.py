"""启动装配单测：工具注册、客户端创建与确认器注入。"""
from types import SimpleNamespace

import pytest

import helloagent.startup as startup
from helloagent.agent import Agent
from helloagent.approval import ApprovalDecision, ApprovalRequest
from helloagent.config import Settings
from helloagent.llm import ModelReply
from helloagent.session import SessionError, SessionStore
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
        "list_files",
        "read_file",
        "search_text",
        "write_file",
        "edit_file",
    } <= names
    assert requires_approval("write_file") is True
    assert requires_approval("list_files") is False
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


def test_build_agent_duplicate_registration_raises(tmp_path):
    settings = Settings(api_key="k", workspace_root=tmp_path)
    startup.build_agent(settings, llm=FakeLLM())
    with pytest.raises(ValueError, match="工具名重复"):
        startup.build_agent(settings, llm=FakeLLM())


def test_load_session_none_does_not_touch_disk(tmp_path):
    settings = Settings(
        api_key="k",
        workspace_root=tmp_path,
        session_dir=tmp_path / "sessions",
    )
    store, history = startup.load_session(settings, None)
    assert store is None
    assert history == []
    assert not (tmp_path / "sessions").exists()


def test_load_session_missing_then_saved_roundtrip(tmp_path):
    settings = Settings(
        api_key="k",
        workspace_root=tmp_path,
        session_dir=tmp_path / "sessions",
    )
    store, history = startup.load_session(settings, "work")
    assert isinstance(store, SessionStore)
    assert history == []

    messages = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "ok"},
    ]
    store.save("work", settings.workspace_root, messages)
    store2, loaded = startup.load_session(settings, "work")
    assert isinstance(store2, SessionStore)
    assert loaded == messages


def test_load_session_invalid_session_raises(tmp_path):
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    (session_dir / "work.json").write_text("{broken", encoding="utf-8")
    settings = Settings(
        api_key="k",
        workspace_root=tmp_path,
        session_dir=session_dir,
    )
    with pytest.raises(SessionError):
        startup.load_session(settings, "work")


def test_load_session_workspace_mismatch_raises(tmp_path):
    workspace = tmp_path / "workspace"
    other = tmp_path / "other"
    workspace.mkdir()
    other.mkdir()
    settings = Settings(
        api_key="k",
        workspace_root=workspace,
        session_dir=tmp_path / "sessions",
    )
    store, _ = startup.load_session(settings, "work")
    store.save("work", other, [{"role": "user", "content": "hi"}])
    with pytest.raises(SessionError, match="工作区"):
        startup.load_session(settings, "work")


def test_build_agent_wires_budget_and_llm_summarizer(tmp_path):
    settings = Settings(
        api_key="k",
        workspace_root=tmp_path,
        context_chars=200,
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
