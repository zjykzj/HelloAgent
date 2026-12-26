"""启动装配单测：工具注册、客户端创建与确认器注入。"""
from types import SimpleNamespace

import pytest

import helloagent.startup as startup
from helloagent.agent import Agent
from helloagent.approval import ApprovalDecision, ApprovalRequest
from helloagent.config import Settings
from helloagent.llm import ModelReply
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
