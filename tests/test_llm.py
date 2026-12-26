"""LLM 客户端单测：用假 SDK 响应验证非流式请求、工具调用解析与错误包装。"""
import json
from types import SimpleNamespace

import pytest

from helloagent import llm
from helloagent.config import Settings
from helloagent.llm import LLMClient, LLMError


def _response(content=None, tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def _raw_call(call_id, name, arguments):
    return SimpleNamespace(
        id=call_id,
        type="function",
        function=SimpleNamespace(name=name, arguments=arguments),
    )


class FakeOpenAI:
    def __init__(self, response=None, exc=None):
        self.response = response
        self.exc = exc
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc is not None:
            raise self.exc
        return self.response


def _make_client(monkeypatch, response=None, exc=None, settings=None):
    holder = {}

    def factory(**kwargs):
        holder["init"] = kwargs
        client = FakeOpenAI(response=response, exc=exc)
        holder["client"] = client
        return client

    monkeypatch.setattr(llm.openai, "OpenAI", factory)
    client = LLMClient(settings or Settings(api_key="test-key"))
    return client, holder


def test_client_init_uses_settings(monkeypatch):
    _, holder = _make_client(
        monkeypatch,
        _response("ok"),
        settings=Settings(
            api_key="secret", base_url="https://example.test/v1", model="m"
        ),
    )
    assert holder["init"] == {
        "api_key": "secret",
        "base_url": "https://example.test/v1",
        "max_retries": 2,
    }


def test_text_reply_and_request_kwargs(monkeypatch):
    client, holder = _make_client(monkeypatch, _response("你好"))
    messages = [{"role": "user", "content": "hi"}]

    reply = client.complete(messages, [])

    assert reply.text == "你好"
    assert reply.tool_calls == []
    assert reply.raw == {"role": "assistant", "content": "你好"}

    kwargs = holder["client"].calls[0]
    assert kwargs == {
        "model": "deepseek-flash",
        "messages": messages,
    }
    assert "stream" not in kwargs
    assert "tools" not in kwargs
    assert "tool_choice" not in kwargs
    assert "temperature" not in kwargs
    assert "max_tokens" not in kwargs
    assert "extra_body" not in kwargs


def test_tools_kwargs(monkeypatch):
    client, holder = _make_client(monkeypatch, _response("ok"))
    tools = [{"type": "function", "function": {"name": "count_words"}}]

    client.complete([{"role": "user", "content": "hi"}], tools)

    kwargs = holder["client"].calls[0]
    assert kwargs["tools"] == tools
    assert kwargs["tool_choice"] == "auto"


def test_tool_call_parsing_and_raw_message(monkeypatch):
    response = _response(
        tool_calls=[_raw_call("call_1", "count_words", '{"text": "hello world"}')]
    )
    client, _ = _make_client(monkeypatch, response)

    reply = client.complete([{"role": "user", "content": "count"}], [])

    assert reply.text == ""
    assert len(reply.tool_calls) == 1
    call = reply.tool_calls[0]
    assert call.id == "call_1"
    assert call.name == "count_words"
    assert call.arguments == {"text": "hello world"}
    assert reply.raw == {
        "role": "assistant",
        "tool_calls": [
            {
                "id": "call_1",
                "type": "function",
                "function": {
                    "name": "count_words",
                    "arguments": json.dumps(
                        {"text": "hello world"}, ensure_ascii=False
                    ),
                },
            }
        ],
    }


def test_text_and_multiple_tool_calls(monkeypatch):
    response = _response(
        content="先统计一下",
        tool_calls=[
            _raw_call("c1", "count_words", '{"text": "one two"}'),
            _raw_call(None, "count_words", '{"text": "three"}'),
        ],
    )
    client, _ = _make_client(monkeypatch, response)

    reply = client.complete([{"role": "user", "content": "count"}], [])

    assert reply.text == "先统计一下"
    assert [c.id for c in reply.tool_calls] == ["c1", "call_1"]
    assert [c.name for c in reply.tool_calls] == ["count_words", "count_words"]
    assert reply.raw["content"] == "先统计一下"
    assert len(reply.raw["tool_calls"]) == 2


def test_invalid_json_arguments_degrade_to_empty_dict(monkeypatch):
    client, _ = _make_client(
        monkeypatch,
        _response(tool_calls=[_raw_call("c1", "count_words", "{bad")]),
    )
    reply = client.complete([{"role": "user", "content": "count"}], [])
    assert reply.tool_calls[0].arguments == {}
    assert reply.raw["tool_calls"][0]["function"]["arguments"] == "{}"


def test_non_object_json_arguments_degrade_to_empty_dict(monkeypatch):
    client, _ = _make_client(
        monkeypatch,
        _response(tool_calls=[_raw_call("c1", "count_words", "[1, 2]")]),
    )
    reply = client.complete([{"role": "user", "content": "count"}], [])
    assert reply.tool_calls[0].arguments == {}


def test_error_wrapping(monkeypatch):
    client, _ = _make_client(monkeypatch, exc=RuntimeError("boom"))
    with pytest.raises(LLMError) as excinfo:
        client.complete([{"role": "user", "content": "hi"}], [])
    assert excinfo.value.message == "模型服务调用失败。"
    assert excinfo.value.detail == "boom"


def test_non_utf8_message_rejected_before_request(monkeypatch):
    client, holder = _make_client(monkeypatch, _response("ok"))
    with pytest.raises(LLMError) as excinfo:
        client.complete([{"role": "user", "content": "\ud800"}], [])
    assert "无法编码" in excinfo.value.message
    assert holder["client"].calls == []


def test_malformed_response_wrapped(monkeypatch):
    client, _ = _make_client(monkeypatch, SimpleNamespace(choices=[]))
    with pytest.raises(LLMError, match="模型服务调用失败"):
        client.complete([{"role": "user", "content": "hi"}], [])


def test_usage_is_parsed_when_present(monkeypatch):
    message = SimpleNamespace(content="ok", tool_calls=None)
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=SimpleNamespace(
            prompt_tokens=12,
            completion_tokens=3,
            total_tokens=15,
        ),
    )
    client, _ = _make_client(monkeypatch, response)

    reply = client.complete([{"role": "user", "content": "hi"}], [])

    assert reply.usage is not None
    assert reply.usage.prompt_tokens == 12
    assert reply.usage.completion_tokens == 3
    assert reply.usage.total_tokens == 15


def test_usage_is_none_when_absent_or_invalid(monkeypatch):
    client, _ = _make_client(monkeypatch, _response("ok"))
    assert client.complete([{"role": "user", "content": "hi"}], []).usage is None

    message = SimpleNamespace(content="ok", tool_calls=None)
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=SimpleNamespace(
            prompt_tokens=True,
            completion_tokens="3",
            total_tokens=None,
        ),
    )
    client, _ = _make_client(monkeypatch, response)
    reply = client.complete([{"role": "user", "content": "hi"}], [])
    assert reply.usage is not None
    assert reply.usage.prompt_tokens is None
    assert reply.usage.completion_tokens is None
    assert reply.usage.total_tokens is None
