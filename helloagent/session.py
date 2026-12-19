"""会话持久化:每个会话一个 JSONL 文件,每行一条消息。"""
import json
import os
import uuid
from datetime import datetime
from pathlib import Path


class SessionError(Exception):
    """会话读取/恢复失败。"""


class Session:
    """一个持久化会话。只保存非 system 消息。"""

    def __init__(self, session_id: str, path: Path) -> None:
        self.id = session_id
        self.path = path

    @classmethod
    def create(cls, session_dir: str | Path) -> "Session":
        directory = Path(session_dir).expanduser()
        directory.mkdir(parents=True, exist_ok=True)
        session_id = f"{datetime.now():%Y%m%d-%H%M%S-%f}-{uuid.uuid4().hex[:6]}"
        path = directory / f"{session_id}.jsonl"
        path.write_text("", encoding="utf-8")
        return cls(session_id, path)

    @classmethod
    def from_id(cls, session_id: str, session_dir: str | Path) -> "Session":
        if not session_id or Path(session_id).name != session_id or session_id in {".", ".."}:
            raise SessionError(f"无效的会话 ID: {session_id}")
        path = Path(session_dir).expanduser() / f"{session_id}.jsonl"
        if not path.is_file():
            raise SessionError(f"会话不存在: {session_id}")
        return cls(session_id, path)

    @classmethod
    def latest(cls, session_dir: str | Path) -> "Session":
        directory = Path(session_dir).expanduser()
        files = sorted(directory.glob("*.jsonl"), key=lambda p: p.name) if directory.is_dir() else []
        if not files:
            raise SessionError("没有可继续的会话")
        path = files[-1]
        return cls(path.stem, path)

    def load(self) -> list[dict]:
        """读取非 system 消息;文件损坏时抛 SessionError。"""
        if not self.path.exists():
            return []
        messages: list[dict] = []
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise SessionError(f"读取会话失败: {exc}") from exc
        for line_no, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SessionError(f"会话文件损坏(第 {line_no} 行): {exc}") from exc
            if not isinstance(message, dict) or not message.get("role"):
                raise SessionError(f"会话文件损坏(第 {line_no} 行): 缺少 role 字段")
            if message["role"] != "system":
                messages.append(message)
        return messages

    def save(self, messages: list[dict]) -> None:
        """保存非 system 消息(原子替换写入)。"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = "".join(
            json.dumps(message, ensure_ascii=False) + "\n"
            for message in messages
            if message.get("role") != "system"
        )
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        try:
            tmp.write_text(payload, encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as exc:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            raise SessionError(f"保存会话失败: {exc}") from exc

    def clear(self) -> None:
        self.save([])
