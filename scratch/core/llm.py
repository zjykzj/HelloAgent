"""LLM 客户端封装:编排层通过本接口访问 DeepSeek,不直接依赖 openai SDK。

换模型 / 换 SDK 只改此文件。
"""
import json
from dataclasses import dataclass, field
from typing import Any

import openai

from scratch.core import config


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


class LLMClient:
    """DeepSeek 客户端(OpenAI 兼容协议)。"""

    def __init__(self) -> None:
        if not config.DEEPSEEK_API_KEY:
            raise ValueError(
                "未配置 DEEPSEEK_API_KEY。请在项目根目录创建 .env 文件"
                "(参考 .env.example),或在环境中导出该变量。"
            )
        # max_retries=2:瞬时网络错误由 SDK 自动重试,满足"失败重试一次"的要求
        self._client = openai.OpenAI(
            api_key=config.DEEPSEEK_API_KEY,
            base_url=config.DEEPSEEK_BASE_URL,
            max_retries=2,
        )

    def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        """一轮对话补全:返回模型文本,或模型请求的工具调用列表。"""
        kwargs: dict[str, Any] = {
            "model": config.DEEPSEEK_MODEL,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": config.DEEPSEEK_TEMPERATURE,
            "max_tokens": config.DEEPSEEK_MAX_TOKENS,
        }
        if config.DEEPSEEK_DISABLE_THINKING:
            # 关闭思考模式,保证工具调用以结构化形式输出(官方 Tool Calls 指南推荐)
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}

        response = self._client.chat.completions.create(**kwargs)
        message = response.choices[0].message
        raw = message.model_dump(exclude_none=True)  # 序列化后可直接追加回历史

        if message.tool_calls:
            tool_calls = []
            for tc in message.tool_calls:
                try:
                    arguments = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    # 模型输出非法 JSON 时降级为空参数,由工具返回"参数错误"兜底
                    arguments = {}
                tool_calls.append(
                    ToolCall(id=tc.id, name=tc.function.name, arguments=arguments)
                )
            return LLMReply(raw=raw, tool_calls=tool_calls)
        return LLMReply(raw=raw, text=message.content or "")
