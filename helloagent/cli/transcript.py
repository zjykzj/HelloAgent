"""恢复会话时按正常对话格式回放已保存的非系统消息。"""
from __future__ import annotations

from collections.abc import Sequence

DEFAULT_PROMPT = "› "


def render_session_transcript(
    messages: Sequence[dict],
    *,
    prompt: str = DEFAULT_PROMPT,
) -> str:
    """把会话消息渲染为与正常运行一致的终端回放文本。"""
    chunks: list[str] = []
    for message in messages:
        role = message.get("role")
        if role == "user":
            content = message.get("content")
            if isinstance(content, str):
                chunks.append(f"{prompt}{content}\n")
        elif role == "assistant":
            if message.get("tool_calls"):
                continue
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                chunks.append(f"{content}\n\n")
    return "".join(chunks)
