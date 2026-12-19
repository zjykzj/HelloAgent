"""LLM 客户端单测:用假 SDK 响应验证流式解析与错误包装,不调用真实 API。"""
import json
from types import SimpleNamespace

import pytest

from helloagent import config, llm
from helloagent.llm import LLMClient, LLMError


def _chunk(content=None, tool_calls=None):
    delta = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)])


class FakeOpenAI:
    def __init__(self, chunks, exc=None):
        self.chunks = chunks
        self.exc = exc
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc is not None:
            raise self.exc
        return iter(self.chunks)


def _make_client(monkeypatch, chunks, exc=None):
    monkeypatch.setattr(config, "DEEPSEEK_API_KEY", "test-key")
    holder = {}

    def factory(**kwargs):
        client = FakeOpenAI(chunks, exc)
        holder["client"] = client
        return client

    monkeypatch.setattr(llm.openai, "OpenAI", factory)
    return LLMClient(), holder


def test_config_error_without_api_key(monkeypatch):
    monkeypatch.setattr(config, "DEEPSEEK_API_KEY", "")
    with pytest.raises(LLMError) as excinfo:
        LLMClient()
    assert excinfo.value.kind == "config"


def test_stream_text_and_kwargs(monkeypatch):
    client, holder = _make_client(monkeypatch, [_chunk("你"), _chunk("好")])
    deltas = []
    tools = [{"type": "function", "function": {"name": "Read"}}]
    reply = client.complete(
        [{"role": "user", "content": "hi"}],
        tools,
        on_text_delta=deltas.append,
    )

    assert deltas == ["你", "好"]
    assert reply.text == "你好"
    assert reply.tool_calls == []
    assert reply.raw == {"role": "assistant", "content": "你好"}

    kwargs = holder["client"].calls[0]
    assert kwargs["stream"] is True
    assert kwargs["tools"] == tools
    assert kwargs["tool_choice"] == "auto"
    assert kwargs["extra_body"] == {"thinking": {"type": "disabled"}}


def test_stream_tool_call_accumulation(monkeypatch):
    chunks = [
        _chunk(
            tool_calls=[
                SimpleNamespace(
                    index=0,
                    id="call_1",
                    function=SimpleNamespace(name="Read", arguments='{"file_path":'),
                )
            ]
        ),
        _chunk(
            tool_calls=[
                SimpleNamespace(
                    index=0,
                    id=None,
                    function=SimpleNamespace(name=None, arguments=' "a.txt"}'),
                )
            ]
        ),
    ]
    client, _ = _make_client(monkeypatch, chunks)
    reply = client.complete([{"role": "user", "content": "read"}], [])

    assert reply.text is None
    assert len(reply.tool_calls) == 1
    call = reply.tool_calls[0]
    assert call.id == "call_1"
    assert call.name == "Read"
    assert call.arguments == {"file_path": "a.txt"}
    assert reply.raw["tool_calls"][0]["function"]["name"] == "Read"


def test_invalid_json_arguments_degrade_to_empty_dict(monkeypatch):
    chunks = [
        _chunk(
            tool_calls=[
                SimpleNamespace(
                    index=0,
                    id="call_1",
                    function=SimpleNamespace(name="Read", arguments="{bad"),
                )
            ]
        )
    ]
    client, _ = _make_client(monkeypatch, chunks)
    reply = client.complete([{"role": "user", "content": "read"}], [])
    assert reply.tool_calls[0].arguments == {}


def test_no_tools_omits_tool_kwargs(monkeypatch):
    client, holder = _make_client(monkeypatch, [_chunk("ok")])
    client.complete([{"role": "user", "content": "hi"}], [])
    kwargs = holder["client"].calls[0]
    assert "tools" not in kwargs
    assert "tool_choice" not in kwargs


def test_error_wrapping(monkeypatch):
    client, _ = _make_client(monkeypatch, [], exc=RuntimeError("boom"))
    with pytest.raises(LLMError) as excinfo:
        client.complete([{"role": "user", "content": "hi"}], [])
    assert excinfo.value.kind == "unknown"
    assert excinfo.value.detail == "boom"


def test_non_utf8_message_rejected_before_request(monkeypatch):
    client, holder = _make_client(monkeypatch, [_chunk("ok")])
    with pytest.raises(LLMError) as excinfo:
        client.complete([{"role": "user", "content": "\ud800"}], [])
    assert excinfo.value.kind == "encoding"
    assert holder["client"].calls == []
