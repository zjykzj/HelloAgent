"""任务编排层:Agent 循环 + 会话历史。

流程:用户消息入历史 → 循环(LLM 决策 → 网关调度工具 → 结果回传),
直到模型给出最终文本答复。
"""
import json
import time
from dataclasses import dataclass, field
from typing import Any

from scratch.core import config
from scratch.core.llm import LLMClient
from tools.registry import call, get_schemas
from tools.spec import ToolResult

SYSTEM_PROMPT = """你是一个计算助手,只会使用提供的工具(加、减、乘、除)进行计算。

规则:
1. 用户要求计算时,必须调用对应工具,不要自己心算。
2. 一次请求可能需要多次调用工具,例如"(3+5)×2"要先调用 add、再调用 multiply。
3. 工具返回错误时(如除数为零),向用户友好解释原因。
4. 用户的问题与计算无关时,礼貌说明你只会计算,不要调用工具。
5. 回答简洁,使用中文。"""


@dataclass
class ToolCallRecord:
    """一次工具调用的过程记录(可观测性)。"""

    name: str
    arguments: dict
    result: ToolResult
    elapsed: float  # 秒


@dataclass
class AgentResponse:
    """Agent 回复协议:文本(必有)+ 结果块(可选)+ 过程记录(可选)。

    文本由 LLM 负责,结果块来自最后一轮工具调用的 ToolResult.data。
    """

    text: str
    result: Any = None
    steps: list[ToolCallRecord] = field(default_factory=list)


class AgentError(Exception):
    """编排层异常(如达到最大工具调用轮数)。"""


class Agent:
    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or LLMClient()
        self._history: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    def chat(self, message: str) -> AgentResponse:
        """处理一条用户消息,返回最终答复(可能包含多步工具调用)。"""
        start = len(self._history)
        self._history.append({"role": "user", "content": message})
        steps: list[ToolCallRecord] = []

        for _ in range(config.MAX_TOOL_ROUNDS):
            try:
                reply = self._llm.complete(self._history, get_schemas())
            except Exception as exc:
                # 非瞬时错误(鉴权/限流/参数错)在 SDK 重试后仍失败:
                # 回滚本轮,避免留下悬挂的 tool_call 脏状态,返回错误文本而非抛异常
                del self._history[start:]
                return AgentResponse(text=f"抱歉,模型服务调用失败:{exc}", steps=steps)
            self._history.append(reply.raw)

            if reply.tool_calls:
                for tc in reply.tool_calls:
                    started = time.perf_counter()
                    result = call(tc.name, tc.arguments)
                    elapsed = time.perf_counter() - started
                    steps.append(ToolCallRecord(tc.name, tc.arguments, result, elapsed))
                    self._history.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": _serialize(result),
                        }
                    )
                continue  # 结果已回传,继续循环让模型再决策

            # 无工具调用:最终答复
            result = steps[-1].result.data if steps and steps[-1].result.ok else None
            return AgentResponse(text=reply.text or "", result=result, steps=steps)

        raise AgentError(f"达到最大工具调用轮数({config.MAX_TOOL_ROUNDS}),已中止")

    def reset(self) -> None:
        """清空会话历史(保留系统提示词)。"""
        self._history = [{"role": "system", "content": SYSTEM_PROMPT}]

    def history(self) -> list[dict]:
        """当前会话历史(调试用)。"""
        return list(self._history)


def _serialize(result: ToolResult) -> str:
    """工具结果转成回传给 LLM 的文本:成功给数据,失败给错误消息。"""
    if result.ok:
        try:
            return json.dumps(result.data, ensure_ascii=False)
        except (TypeError, ValueError):
            return str(result.data)
    return f"错误: {result.error}"
