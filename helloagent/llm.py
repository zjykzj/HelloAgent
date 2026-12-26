"""模型客户端封装：编排层通过本接口访问 DeepSeek，不直接依赖 openai SDK。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import openai

from helloagent.config import Settings


@dataclass
class ToolCall:
    """一次工具调用请求：工具名与解析后的参数对象。"""

    id: str
    name: str
    arguments: dict


@dataclass
class ModelUsage:
    """模型服务返回的 token 用量（字段缺失时为 None）。"""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


@dataclass
class ModelReply:
    """一次模型回复。

    raw：可直接追加到消息历史的 assistant 消息；
    text：模型返回的文本（无文本时为空字符串）；
    tool_calls：模型请求的工具调用列表；
    usage：模型服务返回的 token 用量（如有）。
    """

    raw: dict
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: ModelUsage | None = None


class LLMError(Exception):
    """模型调用或响应解析失败的统一异常。"""

    def __init__(self, message: str, *, detail: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail


class LLMClient:
    """DeepSeek 非流式客户端（OpenAI 兼容协议）。"""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = openai.OpenAI(
            api_key=settings.api_key,
            base_url=settings.base_url,
            max_retries=2,
        )

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelReply:
        """执行一次非流式补全，解析文本或工具调用。"""
        self._ensure_encodable(messages, tools)

        kwargs: dict[str, Any] = {
            "model": self._settings.model,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        try:
            response = self._client.chat.completions.create(**kwargs)
            message = response.choices[0].message
            text = getattr(message, "content", None) or ""

            tool_calls: list[ToolCall] = []
            raw_tool_calls: list[dict] = []
            for index, raw_call in enumerate(getattr(message, "tool_calls", None) or []):
                call_id = getattr(raw_call, "id", None) or f"call_{index}"
                function = getattr(raw_call, "function", None)
                name = getattr(function, "name", None) or ""
                raw_arguments = getattr(function, "arguments", None) or ""

                arguments: dict = {}
                if raw_arguments:
                    try:
                        parsed = json.loads(raw_arguments)
                    except (json.JSONDecodeError, TypeError):
                        parsed = None
                    if isinstance(parsed, dict):
                        arguments = parsed

                tool_calls.append(
                    ToolCall(id=call_id, name=name, arguments=arguments)
                )
                raw_tool_calls.append(
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": name,
                            "arguments": json.dumps(arguments, ensure_ascii=False),
                        },
                    }
                )
        except UnicodeEncodeError as exc:
            raise LLMError(
                "输入或上下文包含无法编码的字符，请检查输入编码。",
                detail=str(exc),
            ) from exc
        except Exception as exc:
            raise LLMError("模型服务调用失败。", detail=str(exc)) from exc

        raw: dict[str, Any] = {"role": "assistant"}
        if text:
            raw["content"] = text
        if raw_tool_calls:
            raw["tool_calls"] = raw_tool_calls

        raw_usage = getattr(response, "usage", None)
        usage = None
        if raw_usage is not None:
            def _token_value(name: str) -> int | None:
                value = getattr(raw_usage, name, None)
                if isinstance(value, int) and not isinstance(value, bool):
                    return value
                return None

            usage = ModelUsage(
                prompt_tokens=_token_value("prompt_tokens"),
                completion_tokens=_token_value("completion_tokens"),
                total_tokens=_token_value("total_tokens"),
            )

        return ModelReply(
            raw=raw,
            text=text,
            tool_calls=tool_calls,
            usage=usage,
        )

    @staticmethod
    def _ensure_encodable(messages: list[dict], tools: list[dict]) -> None:
        try:
            json.dumps(messages, ensure_ascii=False).encode("utf-8")
            json.dumps(tools, ensure_ascii=False).encode("utf-8")
        except UnicodeEncodeError as exc:
            raise LLMError(
                "输入或上下文包含无法编码的字符，请检查输入编码。",
                detail=str(exc),
            ) from exc
        except (TypeError, ValueError) as exc:
            raise LLMError("请求数据无法序列化。", detail=str(exc)) from exc
