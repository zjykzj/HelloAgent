"""恢复会话时把已保存的非系统消息渲染为终端历史视图。"""
from __future__ import annotations

from collections.abc import Sequence

from helloagent.session import CompactionState

TOOL_PREVIEW_CHARS = 160
TRUNCATION_MARKER = "...[已截断]"


def render_session_transcript(
    messages: Sequence[dict],
    compaction: CompactionState | None = None,
) -> str:
    """把会话消息与可选压缩检查点渲染为纯文本历史区块；无内容时返回空字符串。"""
    message_list = list(messages)
    if not message_list and compaction is None:
        return ""

    tool_names: dict[str, str] = {}
    for message in message_list:
        if message.get("role") != "assistant":
            continue
        for tool_call in message.get("tool_calls") or []:
            if not isinstance(tool_call, dict):
                continue
            call_id = tool_call.get("id")
            function = tool_call.get("function")
            if isinstance(call_id, str) and isinstance(function, dict):
                name = function.get("name")
                if isinstance(name, str) and name:
                    tool_names[call_id] = name

    lines = ["── 恢复的会话历史 ──"]
    active_messages = message_list
    if compaction is not None:
        covered = compaction.covered_message_count
        if covered > 0 and covered == len(message_list):
            covered_text = f"覆盖全部 {covered} 条消息"
        elif covered > 0:
            covered_text = f"覆盖前 {covered} 条消息"
        else:
            covered_text = "覆盖 0 条消息"
        lines.append(f"[已压缩历史摘要，{covered_text}]")
        lines.append(compaction.summary.strip())
        active_messages = message_list[covered:]

    for message in active_messages:
        role = message.get("role")
        if role == "user":
            content = message.get("content")
            if isinstance(content, str):
                lines.append(f"用户: {content}")
        elif role == "assistant":
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                lines.append(f"助手: {content}")
            for tool_call in message.get("tool_calls") or []:
                if not isinstance(tool_call, dict):
                    continue
                function = tool_call.get("function")
                if not isinstance(function, dict):
                    continue
                name = function.get("name")
                if not isinstance(name, str) or not name:
                    continue
                arguments = _preview(function.get("arguments"))
                if arguments:
                    lines.append(f"[工具调用] {name} {arguments}")
                else:
                    lines.append(f"[工具调用] {name}")
        elif role == "tool":
            call_id = message.get("tool_call_id")
            tool_name = tool_names.get(call_id) if isinstance(call_id, str) else None
            content = _preview(message.get("content"))
            if tool_name:
                lines.append(f"[工具结果] {tool_name}: {content}")
            else:
                lines.append(f"[工具结果] {content}")
    lines.append("── 历史结束 ──")
    return "\n".join(lines)


def _preview(value: object) -> str:
    if not isinstance(value, str):
        value = "" if value is None else str(value)
    collapsed = " ".join(value.split())
    if len(collapsed) > TOOL_PREVIEW_CHARS:
        return collapsed[:TOOL_PREVIEW_CHARS] + TRUNCATION_MARKER
    return collapsed
