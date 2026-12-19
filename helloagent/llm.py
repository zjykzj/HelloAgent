"""LLM 客户端封装:编排层通过本接口访问 DeepSeek,不直接依赖 openai SDK。

换模型 / 换 SDK 只改此文件。
"""
import json
from dataclasses import dataclass, field
from typing import Any, Callable

import openai

from helloagent import config


@dataclass
class ToolCall:
    """一次工具调用请求(LLM 决定调哪个工具、给什么参数)。"""

    id: str
    name: str
    arguments: dict


@dataclass
class LLMReply:
    """一次 LLM 回复。

    raw:OpenAI 消息格式的原始 assistant 消息,可直接追加回会话历史;
    text:无工具调用时的最终文本;tool_calls:模型请求的工具调用列表。
    """

    raw: dict
    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)


class LLMError(Exception):
    """统一的 LLM 错误:message 面向用户,detail 供 verbose 调试。"""

    def __init__(self, message: str, *, kind: str = "unknown", detail: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.detail = detail


class LLMClient:
    """DeepSeek 客户端(OpenAI 兼容协议,流式)。"""

    def __init__(self) -> None:
        if not config.DEEPSEEK_API_KEY:
            raise LLMError(
                "未配置 DEEPSEEK_API_KEY。请在项目根目录创建 .env 文件"
                "(参考 .env.example),或在环境中导出该变量。",
                kind="config",
            )
        # max_retries=2:瞬时网络错误由 SDK 自动重试
        self._client = openai.OpenAI(
            api_key=config.DEEPSEEK_API_KEY,
            base_url=config.DEEPSEEK_BASE_URL,
            max_retries=2,
        )

    def complete(
        self,
        messages: list[dict],
        tools: list[dict],
        on_text_delta: Callable[[str], None] | None = None,
    ) -> LLMReply:
        """一轮对话补全:流式消费回复,返回完整文本或工具调用列表。"""
        self._ensure_encodable(messages, tools)

        kwargs: dict[str, Any] = {
            "model": config.DEEPSEEK_MODEL,
            "messages": messages,
            "temperature": config.DEEPSEEK_TEMPERATURE,
            "max_tokens": config.DEEPSEEK_MAX_TOKENS,
            "stream": True,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if config.DEEPSEEK_DISABLE_THINKING:
            # 关闭思考模式,保证工具调用以结构化形式输出
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}

        try:
            stream = self._client.chat.completions.create(**kwargs)
            content_parts: list[str] = []
            tool_parts: dict[int, dict[str, str]] = {}

            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta

                piece = getattr(delta, "content", None)
                if piece:
                    content_parts.append(piece)
                    if on_text_delta is not None:
                        on_text_delta(piece)

                for tc in getattr(delta, "tool_calls", None) or []:
                    index = tc.index if tc.index is not None else len(tool_parts)
                    entry = tool_parts.setdefault(
                        index, {"id": "", "name": "", "arguments": ""}
                    )
                    if getattr(tc, "id", None):
                        entry["id"] = tc.id
                    fn = getattr(tc, "function", None)
                    if fn is not None:
                        if getattr(fn, "name", None):
                            entry["name"] += fn.name
                        if getattr(fn, "arguments", None):
                            entry["arguments"] += fn.arguments
        except LLMError:
            raise
        except UnicodeEncodeError as exc:
            raise LLMError(
                "输入或上下文包含无法编码的字符,请检查终端编码或重新输入。",
                kind="encoding",
                detail=str(exc),
            ) from exc
        except openai.AuthenticationError as exc:
            raise LLMError(
                "鉴权失败,请检查 DEEPSEEK_API_KEY 是否正确。",
                kind="auth",
                detail=str(exc),
            ) from exc
        except openai.RateLimitError as exc:
            raise LLMError(
                "请求过于频繁或额度不足,请稍后再试。",
                kind="rate_limit",
                detail=str(exc),
            ) from exc
        except openai.APITimeoutError as exc:
            raise LLMError(
                "模型服务请求超时,请稍后再试。",
                kind="timeout",
                detail=str(exc),
            ) from exc
        except openai.APIConnectionError as exc:
            raise LLMError(
                "无法连接模型服务,请检查网络与 DEEPSEEK_BASE_URL。",
                kind="connection",
                detail=str(exc),
            ) from exc
        except openai.BadRequestError as exc:
            raise LLMError(
                "模型请求无效,请检查消息历史或配置参数。",
                kind="bad_request",
                detail=str(exc),
            ) from exc
        except openai.APIStatusError as exc:
            raise LLMError(
                f"模型服务返回错误(HTTP {exc.status_code})。",
                kind="unknown",
                detail=str(exc),
            ) from exc
        except Exception as exc:
            raise LLMError(
                "模型服务调用失败。",
                kind="unknown",
                detail=str(exc),
            ) from exc

        text = "".join(content_parts)

        tool_calls: list[ToolCall] = []
        raw_tool_calls: list[dict] = []
        for index in sorted(tool_parts):
            entry = tool_parts[index]
            call_id = entry["id"] or f"call_{index}"
            arguments: dict = {}
            if entry["arguments"]:
                try:
                    parsed = json.loads(entry["arguments"])
                    if isinstance(parsed, dict):
                        arguments = parsed
                except json.JSONDecodeError:
                    # 模型输出非法 JSON 时降级为空参数,由工具返回"参数错误"兜底
                    arguments = {}
            tool_calls.append(ToolCall(id=call_id, name=entry["name"], arguments=arguments))
            raw_tool_calls.append(
                {
                    "id": call_id,
                    "type": "function",
                    "function": {
                        "name": entry["name"],
                        "arguments": entry["arguments"] or "{}",
                    },
                }
            )

        raw: dict[str, Any] = {"role": "assistant"}
        if text:
            raw["content"] = text
        if raw_tool_calls:
            raw["tool_calls"] = raw_tool_calls

        return LLMReply(raw=raw, text=text or None, tool_calls=tool_calls)

    @staticmethod
    def _ensure_encodable(messages: list[dict], tools: list[dict]) -> None:
        try:
            json.dumps(messages, ensure_ascii=False).encode("utf-8")
            json.dumps(tools, ensure_ascii=False).encode("utf-8")
        except UnicodeEncodeError as exc:
            raise LLMError(
                "输入或上下文包含无法编码的字符,请检查终端编码或重新输入。",
                kind="encoding",
                detail=str(exc),
            ) from exc
