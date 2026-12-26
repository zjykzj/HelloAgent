"""任务编排层：Agent 循环、消息历史、护栏与失败回滚。"""
from __future__ import annotations

import json
import platform
from pathlib import Path
from typing import Protocol

from helloagent.llm import ModelReply
from helloagent.types import AgentResponse, ToolCallRecord
from tools.registry import call, schemas
from tools.spec import TRUNCATE_MARKER, ToolResult


class LLMBackend(Protocol):
    """Agent 需要的最小模型接口。"""

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelReply: ...


class AgentError(Exception):
    """编排层异常（如达到最大轮数）。"""


BASE_SYSTEM_PROMPT = """你是 HelloAgent，一个运行在命令行里的助手。

当前工作目录: {cwd}
操作系统: {platform}

行为规则:
1. 统计文本中的单词数量时使用 count_words 工具。
2. 工具返回错误时，向用户解释原因并尝试换一种做法。
3. 回答简洁，使用中文。"""


def build_system_prompt(cwd: Path | None = None) -> str:
    """构造默认系统提示词。"""
    working_dir = Path.cwd() if cwd is None else Path(cwd)
    return BASE_SYSTEM_PROMPT.format(
        cwd=working_dir, platform=platform.system()
    )


class Agent:
    """维护消息历史并驱动模型与工具循环。"""

    def __init__(
        self,
        llm: LLMBackend,
        *,
        max_rounds: int = 10,
        cwd: Path | None = None,
        system_prompt: str | None = None,
    ) -> None:
        if max_rounds <= 0:
            raise ValueError("max_rounds 必须是正整数")
        self._llm = llm
        self._max_rounds = max_rounds
        self._system_prompt = (
            system_prompt if system_prompt is not None else build_system_prompt(cwd)
        )
        self._history: list[dict] = [
            {"role": "system", "content": self._system_prompt}
        ]

    def chat(self, message: str) -> AgentResponse:
        """处理一条用户消息，返回最终文本与工具调用记录。"""
        if not isinstance(message, str):
            raise ValueError("消息必须是字符串")
        try:
            message.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("消息包含无法编码的字符，请检查输入编码。") from exc

        start = len(self._history)
        self._history.append({"role": "user", "content": message})
        steps: list[ToolCallRecord] = []

        try:
            for _ in range(self._max_rounds):
                reply = self._llm.complete(self._history, schemas())
                self._history.append(reply.raw)

                if not reply.tool_calls:
                    return AgentResponse(text=reply.text or "", steps=steps)

                for tool_call in reply.tool_calls:
                    result = call(tool_call.name, tool_call.arguments)
                    steps.append(
                        ToolCallRecord(
                            call_id=tool_call.id,
                            name=tool_call.name,
                            arguments=tool_call.arguments,
                            result=result,
                        )
                    )
                    self._history.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": _serialize(result),
                        }
                    )
        except Exception:
            del self._history[start:]
            raise

        raise AgentError(f"达到最大轮数({self._max_rounds})，已中止")

    def history(self) -> list[dict]:
        """返回当前消息历史副本（测试与调试用）。"""
        return list(self._history)


def _serialize(result: ToolResult) -> str:
    """工具结果转成回传给 LLM 的文本。"""
    if result.ok:
        if result.truncated and isinstance(result.data, str):
            text = result.data
        else:
            try:
                text = json.dumps(result.data, ensure_ascii=False)
            except (TypeError, ValueError):
                text = str(result.data)
    else:
        text = f"错误: {result.error}"
    if result.truncated and TRUNCATE_MARKER not in text:
        text += TRUNCATE_MARKER
    return text
