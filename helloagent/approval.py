"""权限与审批：确认请求、确认结果、确认器接口与默认拒绝规则。"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

_TOOL_SUMMARIES = {
    "Write": "创建或覆盖文件",
    "Edit": "替换文件中的文本",
}
PREVIEW_MAX_CHARS = 160


def _summary_for(tool_name: str, arguments: dict[str, Any]) -> str:
    if tool_name == "Bash":
        description = arguments.get("description")
        if isinstance(description, str):
            stripped = description.strip()
            if stripped:
                return stripped
        return "执行命令"
    return _TOOL_SUMMARIES.get(tool_name, f"调用工具 {tool_name}")


def _preview_text(value: str) -> str:
    if value == "":
        return "（空）"
    if len(value) <= PREVIEW_MAX_CHARS:
        return value
    return value[:PREVIEW_MAX_CHARS] + "…"


def _build_preview(tool_name: str, arguments: dict[str, Any]) -> str:
    if tool_name == "Write":
        content = arguments.get("content")
        if isinstance(content, str):
            return f"内容: {_preview_text(content)}"
        return ""
    if tool_name == "Edit":
        old_string = arguments.get("old_string")
        new_string = arguments.get("new_string")
        if isinstance(old_string, str) and isinstance(new_string, str):
            return (
                f"替换前: {_preview_text(old_string)}\n"
                f"替换后: {_preview_text(new_string)}"
            )
        return ""
    return ""


@dataclass(frozen=True)
class ApprovalRequest:
    """一次待确认的工具调用摘要。"""

    tool_name: str
    summary: str
    target_path: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    preview: str = ""
    command: str = ""


@dataclass(frozen=True)
class ApprovalDecision:
    """使用者对一次确认请求的决定。"""

    allowed: bool
    reason: str = ""
    feedback: str = ""

    @classmethod
    def allow(cls) -> "ApprovalDecision":
        return cls(allowed=True)

    @classmethod
    def deny(cls, reason: str = "", feedback: str = "") -> "ApprovalDecision":
        return cls(allowed=False, reason=reason, feedback=feedback)


class Approver(Protocol):
    """确认器实现需要提供的接口。"""

    def approve(self, request: ApprovalRequest) -> ApprovalDecision: ...


def build_approval_request(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    workspace_root: Path | None = None,
) -> ApprovalRequest:
    """把工具调用整理成供使用者查看的确认请求。"""
    arguments_copy = dict(arguments)
    summary = _summary_for(tool_name, arguments_copy)
    if tool_name == "Bash":
        raw_command = arguments_copy.get("command")
        command = raw_command if isinstance(raw_command, str) else ""
        return ApprovalRequest(
            tool_name=tool_name,
            summary=summary,
            target_path="",
            arguments=arguments_copy,
            preview="",
            command=command,
        )

    raw_path = arguments_copy.get("file_path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raw_path = arguments_copy.get("path")
    target_path = ""
    if isinstance(raw_path, str) and raw_path.strip():
        candidate = Path(raw_path)
        if candidate.is_absolute():
            target_path = raw_path
        elif workspace_root is not None:
            candidate = Path(workspace_root) / candidate
            try:
                target_path = str(candidate.resolve(strict=False))
            except (OSError, RuntimeError, ValueError):
                target_path = str(candidate)
        else:
            target_path = raw_path
    return ApprovalRequest(
        tool_name=tool_name,
        summary=summary,
        target_path=target_path,
        arguments=arguments_copy,
        preview=_build_preview(tool_name, arguments_copy),
    )


def request_approval(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    approver: Approver | None,
    workspace_root: Path | None = None,
) -> ApprovalDecision:
    """向确认器请求一次决定；任何无法确认的情况都按拒绝处理。"""
    if approver is None:
        return ApprovalDecision.deny("未提供确认器")

    request = build_approval_request(
        tool_name, arguments, workspace_root=workspace_root
    )
    try:
        decision = approver.approve(request)
    except (EOFError, KeyboardInterrupt):
        return ApprovalDecision.deny("用户中止确认")
    except Exception:
        return ApprovalDecision.deny("确认失败")

    if not isinstance(decision, ApprovalDecision):
        return ApprovalDecision.deny("确认结果无效")
    if not isinstance(decision.allowed, bool) or not decision.allowed:
        feedback = decision.feedback if isinstance(decision.feedback, str) else ""
        return ApprovalDecision.deny(decision.reason, feedback=feedback)
    return decision
