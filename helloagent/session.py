"""会话存储：会话名校验、消息校验、版本化会话文件加载与原子保存。"""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SESSION_FILE_VERSION = 1
SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
DEFAULT_SESSION_DIR = (Path.home() / ".helloagent" / "sessions").resolve()


class SessionError(ValueError):
    """会话名非法、会话文件损坏、工作区不匹配、消息不合法或保存失败。"""


def validate_session_id(session_id: str) -> str:
    """校验会话名格式，避免名称被用作任意文件路径。"""
    if not isinstance(session_id, str):
        raise SessionError("会话名必须是字符串")
    if session_id in {".", ".."} or not SESSION_ID_PATTERN.fullmatch(session_id):
        raise SessionError(
            "会话名只允许 1-64 位字母、数字、点、下划线和短横线"
        )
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


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _validate_timestamp(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SessionError(f"会话文件的 {field} 必须是非空字符串")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SessionError(f"会话文件的 {field} 不是合法时间") from exc
    return value


class SessionStore:
    """按会话名读写会话目录下的版本化 JSON 文件。"""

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

    def _path_for(self, session_id: str) -> Path:
        return self._session_dir / f"{session_id}.json"

    @staticmethod
    def _resolve_workspace(workspace_root: Path | str) -> Path:
        try:
            return Path(workspace_root).expanduser().resolve()
        except (OSError, TypeError) as exc:
            raise SessionError(f"工作区路径无效: {workspace_root}") from exc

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
            or version != SESSION_FILE_VERSION
        ):
            raise SessionError(
                f"不支持的会话文件版本: {version!r}"
            )
        if record.get("session_id") != session_id:
            raise SessionError("会话文件中的会话名与请求不一致")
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
        return {
            "version": SESSION_FILE_VERSION,
            "session_id": session_id,
            "workspace_root": str(workspace_root),
            "created_at": created_at,
            "updated_at": updated_at,
            "messages": messages,
        }

    def load(self, session_id: str, workspace_root: Path) -> list[dict]:
        """加载指定会话；文件不存在时返回空列表。"""
        validate_session_id(session_id)
        workspace = self._resolve_workspace(workspace_root)
        path = self._path_for(session_id)
        if not path.exists():
            return []
        record = self._read_record(path, session_id, workspace)
        return copy.deepcopy(record["messages"])

    def save(
        self,
        session_id: str,
        workspace_root: Path,
        messages: Sequence[dict],
    ) -> None:
        """校验并原子保存会话文件；失败时保持旧文件不变。"""
        validate_session_id(session_id)
        workspace = self._resolve_workspace(workspace_root)
        copied_messages = validate_messages(messages)

        try:
            if self._session_dir.exists() and not self._session_dir.is_dir():
                raise SessionError(f"会话目录不是目录: {self._session_dir}")
            self._session_dir.mkdir(parents=True, exist_ok=True)
        except SessionError:
            raise
        except OSError as exc:
            raise SessionError(f"创建会话目录失败: {self._session_dir}") from exc

        path = self._path_for(session_id)
        now = _utc_now()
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
        }
        serialized = json.dumps(record, ensure_ascii=False, indent=2)

        temp_path: Path | None = None
        try:
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{session_id}.",
                suffix=".tmp",
                dir=str(self._session_dir),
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
