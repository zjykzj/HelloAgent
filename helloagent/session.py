"""会话存储：UUID 会话校验、工作区项目目录、列表与原子保存。"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SESSION_FILE_VERSION = 2
SUPPORTED_SESSION_FILE_VERSIONS = {1, 2}
DEFAULT_SESSION_DIR = (Path.home() / ".helloagent" / "sessions").resolve()


class SessionError(ValueError):
    """会话 ID 非法、会话不存在、文件损坏、工作区不匹配、消息不合法或保存失败。"""


@dataclass(frozen=True)
class SessionSummary:
    """会话列表展示用的摘要信息。"""

    session_id: str
    created_at: str
    updated_at: str
    message_count: int
    preview: str


@dataclass(frozen=True)
class CompactionState:
    """会话中已持久化的压缩检查点。"""

    covered_message_count: int
    summary: str
    updated_at: str


@dataclass
class SessionData:
    """会话加载结果：完整消息与可选压缩检查点。"""

    messages: list[dict]
    compaction: CompactionState | None = None


def validate_session_id(session_id: str) -> str:
    """校验会话 ID 为规范小写 UUID。"""
    if not isinstance(session_id, str):
        raise SessionError("会话 ID 必须是字符串")
    try:
        parsed = uuid.UUID(session_id)
    except (ValueError, AttributeError, TypeError) as exc:
        raise SessionError("会话 ID 必须是合法 UUID") from exc
    if str(parsed) != session_id:
        raise SessionError("会话 ID 必须是规范小写 UUID")
    return session_id


def validate_messages(messages: Sequence[dict]) -> list[dict]:
    """校验非系统消息结构及工具调用/结果配对，返回深拷贝。"""
    if isinstance(messages, (str, bytes)) or not isinstance(messages, Sequence):
        raise SessionError("消息列表必须是序列")
    try:
        copied = copy.deepcopy(list(messages))
    except Exception as exc:  # pragma: no cover - defensive for odd inputs
        raise SessionError("消息列表无法复制") from exc

    pending: set[str] = set()
    for message in copied:
        if not isinstance(message, dict):
            raise SessionError("每条消息必须是对象")
        role = message.get("role")
        if role == "system":
            raise SessionError("会话文件不允许包含 system 消息")
        if role == "user":
            if pending:
                raise SessionError("工具调用缺少对应的工具结果")
            if not isinstance(message.get("content"), str):
                raise SessionError("user 消息的 content 必须是字符串")
        elif role == "assistant":
            if pending:
                raise SessionError("工具调用缺少对应的工具结果")
            content = message.get("content")
            if content is not None and not isinstance(content, str):
                raise SessionError("assistant 消息的 content 必须是字符串或 null")
            if "tool_calls" in message:
                tool_calls = message["tool_calls"]
                if not isinstance(tool_calls, list):
                    raise SessionError("assistant 消息的 tool_calls 必须是列表")
                ids: list[str] = []
                for tool_call in tool_calls:
                    if not isinstance(tool_call, dict):
                        raise SessionError("工具调用必须是对象")
                    call_id = tool_call.get("id")
                    if not isinstance(call_id, str) or not call_id:
                        raise SessionError("工具调用缺少非空 id")
                    if tool_call.get("type") != "function":
                        raise SessionError("工具调用 type 必须是 function")
                    function = tool_call.get("function")
                    if not isinstance(function, dict):
                        raise SessionError("工具调用缺少 function 对象")
                    name = function.get("name")
                    if not isinstance(name, str) or not name:
                        raise SessionError("工具调用缺少非空函数名")
                    if not isinstance(function.get("arguments"), str):
                        raise SessionError("工具调用 arguments 必须是字符串")
                    ids.append(call_id)
                if len(ids) != len(set(ids)):
                    raise SessionError("同一 assistant 消息中的工具调用 ID 不能重复")
                pending = set(ids)
        elif role == "tool":
            if not pending:
                raise SessionError("工具结果没有对应的工具调用")
            call_id = message.get("tool_call_id")
            if not isinstance(call_id, str) or not call_id:
                raise SessionError("tool 消息缺少非空 tool_call_id")
            if call_id not in pending:
                raise SessionError("工具结果与任何待配对工具调用都不匹配")
            if not isinstance(message.get("content"), str):
                raise SessionError("tool 消息的 content 必须是字符串")
            pending.remove(call_id)
        else:
            raise SessionError("消息 role 只能是 user、assistant 或 tool")
    if pending:
        raise SessionError("工具调用缺少对应的工具结果")
    return copied


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _validate_timestamp(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SessionError(f"会话文件的 {field} 必须是非空字符串")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SessionError(f"会话文件的 {field} 不是合法时间") from exc
    return value


def _validate_compaction(
    raw: Any,
    messages: list[dict],
) -> CompactionState | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise SessionError("会话文件的 compaction 必须是对象或 null")
    covered = raw.get("covered_message_count")
    if (
        not isinstance(covered, int)
        or isinstance(covered, bool)
        or covered < 0
        or covered > len(messages)
    ):
        raise SessionError("压缩检查点的 covered_message_count 超出消息范围")
    summary = raw.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise SessionError("压缩检查点的 summary 必须是非空字符串")
    updated_at = _validate_timestamp(raw.get("updated_at"), "compaction.updated_at")
    try:
        validate_messages(messages[:covered])
        validate_messages(messages[covered:])
    except SessionError as exc:
        raise SessionError("压缩检查点不能拆分工具调用与结果") from exc
    return CompactionState(
        covered_message_count=covered,
        summary=summary,
        updated_at=updated_at,
    )


def _compaction_to_dict(compaction: CompactionState) -> dict:
    return {
        "covered_message_count": compaction.covered_message_count,
        "summary": compaction.summary,
        "updated_at": compaction.updated_at,
    }


def _preview_from_messages(messages: list[dict]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            content = message.get("content")
            if isinstance(content, str):
                collapsed = " ".join(content.split())
                return collapsed[:60]
    return ""


class SessionStore:
    """按工作区项目目录读写版本化 JSON 会话文件。"""

    def __init__(self, session_dir: Path | str) -> None:
        try:
            path = Path(session_dir).expanduser().resolve()
            if path.exists() and not path.is_dir():
                raise SessionError(f"会话目录不是目录: {path}")
        except OSError as exc:
            raise SessionError(f"会话目录路径无效: {session_dir}") from exc
        self._session_dir = path

    @property
    def session_dir(self) -> Path:
        return self._session_dir

    @staticmethod
    def _resolve_workspace(workspace_root: Path | str) -> Path:
        try:
            return Path(workspace_root).expanduser().resolve()
        except (OSError, TypeError) as exc:
            raise SessionError(f"工作区路径无效: {workspace_root}") from exc

    def project_dir(self, workspace_root: Path) -> Path:
        workspace = self._resolve_workspace(workspace_root)
        key = hashlib.sha256(str(workspace).encode("utf-8")).hexdigest()[:16]
        return self._session_dir / key

    def _path_for(self, session_id: str, workspace_root: Path) -> Path:
        return self.project_dir(workspace_root) / f"{session_id}.json"

    def _read_record(
        self,
        path: Path,
        session_id: str,
        workspace_root: Path,
    ) -> dict:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise SessionError(f"读取会话文件失败: {path}") from exc
        try:
            record = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SessionError(f"会话文件不是合法 JSON: {path}") from exc
        if not isinstance(record, dict):
            raise SessionError("会话文件顶层必须是对象")
        version = record.get("version")
        if (
            not isinstance(version, int)
            or isinstance(version, bool)
            or version not in SUPPORTED_SESSION_FILE_VERSIONS
        ):
            raise SessionError(f"不支持的会话文件版本: {version!r}")
        if record.get("session_id") != session_id:
            raise SessionError("会话文件中的会话 ID 与请求不一致")
        recorded_workspace = record.get("workspace_root")
        if not isinstance(recorded_workspace, str) or not recorded_workspace.strip():
            raise SessionError("会话文件缺少有效的 workspace_root")
        try:
            recorded_path = Path(recorded_workspace).resolve()
        except OSError as exc:
            raise SessionError("会话文件中的工作区路径无效") from exc
        if recorded_path != workspace_root:
            raise SessionError("会话绑定的工作区与当前工作区不一致")
        created_at = _validate_timestamp(record.get("created_at"), "created_at")
        updated_at = _validate_timestamp(record.get("updated_at"), "updated_at")
        messages = validate_messages(record.get("messages"))
        compaction = None
        if version == 2:
            compaction = _validate_compaction(record.get("compaction"), messages)
        return {
            "version": SESSION_FILE_VERSION,
            "session_id": session_id,
            "workspace_root": str(workspace_root),
            "created_at": created_at,
            "updated_at": updated_at,
            "messages": messages,
            "compaction": compaction,
        }

    def exists(self, session_id: str, workspace_root: Path) -> bool:
        """检查当前工作区是否存在指定会话文件。"""
        validate_session_id(session_id)
        workspace = self._resolve_workspace(workspace_root)
        return self._path_for(session_id, workspace).exists()

    def load(self, session_id: str, workspace_root: Path) -> SessionData:
        """加载指定会话；文件不存在时返回空历史。"""
        validate_session_id(session_id)
        workspace = self._resolve_workspace(workspace_root)
        path = self._path_for(session_id, workspace)
        if not path.exists():
            return SessionData(messages=[])
        record = self._read_record(path, session_id, workspace)
        return SessionData(
            messages=copy.deepcopy(record["messages"]),
            compaction=record["compaction"],
        )

    def load_existing(self, session_id: str, workspace_root: Path) -> SessionData:
        """加载必须存在的会话；文件不存在时抛出 SessionError。"""
        validate_session_id(session_id)
        workspace = self._resolve_workspace(workspace_root)
        path = self._path_for(session_id, workspace)
        if not path.exists():
            raise SessionError(f"会话不存在: {session_id}")
        record = self._read_record(path, session_id, workspace)
        return SessionData(
            messages=copy.deepcopy(record["messages"]),
            compaction=record["compaction"],
        )

    def save(
        self,
        session_id: str,
        workspace_root: Path,
        messages: Sequence[dict],
        compaction: CompactionState | None = None,
    ) -> None:
        """校验并原子保存会话文件；失败时保持旧文件不变。"""
        validate_session_id(session_id)
        workspace = self._resolve_workspace(workspace_root)
        copied_messages = validate_messages(messages)
        if compaction is not None:
            if not isinstance(compaction, CompactionState):
                raise SessionError("compaction 必须是 CompactionState 或 None")
            _validate_compaction(_compaction_to_dict(compaction), copied_messages)
        project_dir = self.project_dir(workspace)

        try:
            if project_dir.exists() and not project_dir.is_dir():
                raise SessionError(f"会话目录不是目录: {project_dir}")
            project_dir.mkdir(parents=True, exist_ok=True)
        except SessionError:
            raise
        except OSError as exc:
            raise SessionError(f"创建会话目录失败: {project_dir}") from exc

        path = project_dir / f"{session_id}.json"
        now = utc_now()
        if path.exists():
            existing = self._read_record(path, session_id, workspace)
            created_at = existing["created_at"]
        else:
            created_at = now
        record = {
            "version": SESSION_FILE_VERSION,
            "session_id": session_id,
            "workspace_root": str(workspace),
            "created_at": created_at,
            "updated_at": now,
            "messages": copied_messages,
            "compaction": (
                _compaction_to_dict(compaction)
                if compaction is not None
                else None
            ),
        }
        serialized = json.dumps(record, ensure_ascii=False, indent=2)

        temp_path: Path | None = None
        try:
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{session_id}.",
                suffix=".tmp",
                dir=str(project_dir),
            )
            temp_path = Path(temp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(serialized)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, path)
            temp_path = None
        except OSError as exc:
            raise SessionError(f"保存会话文件失败: {exc}") from exc
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def list_sessions(self, workspace_root: Path) -> list[SessionSummary]:
        """列出当前工作区的合法会话，按更新时间降序。"""
        workspace = self._resolve_workspace(workspace_root)
        project_dir = self.project_dir(workspace)
        if not project_dir.is_dir():
            return []

        summaries: list[SessionSummary] = []
        try:
            entries = list(project_dir.iterdir())
        except OSError:
            return []
        for entry in entries:
            if not entry.is_file() or entry.suffix != ".json":
                continue
            session_id = entry.stem
            try:
                validate_session_id(session_id)
                record = self._read_record(entry, session_id, workspace)
            except SessionError:
                continue
            messages = record["messages"]
            summaries.append(
                SessionSummary(
                    session_id=session_id,
                    created_at=record["created_at"],
                    updated_at=record["updated_at"],
                    message_count=len(messages),
                    preview=_preview_from_messages(messages),
                )
            )
        summaries.sort(key=lambda item: item.session_id)
        summaries.sort(key=lambda item: item.updated_at, reverse=True)
        return summaries

    def latest_session(self, workspace_root: Path) -> SessionSummary | None:
        """返回当前工作区最近更新的合法会话。"""
        sessions = self.list_sessions(workspace_root)
        return sessions[0] if sessions else None
