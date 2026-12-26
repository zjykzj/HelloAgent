"""会话存储单测：会话名、消息校验、工作区绑定、原子保存与加载错误。"""
import json
from pathlib import Path

import pytest

import helloagent.session as session_module
from helloagent.session import (
    SESSION_FILE_VERSION,
    SessionError,
    SessionStore,
    validate_messages,
    validate_session_id,
)


def _user(content="hello"):
    return {"role": "user", "content": content}


def _assistant_call(call_id="call_1", name="read_file", arguments="{}"):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
        ],
    }


def _tool_result(call_id="call_1", content='{"content": "x"}'):
    return {"role": "tool", "tool_call_id": call_id, "content": content}


def _valid_messages():
    return [
        _user(),
        _assistant_call(),
        _tool_result(),
        {"role": "assistant", "content": "done"},
    ]


@pytest.fixture
def workspace(tmp_path):
    path = tmp_path / "workspace"
    path.mkdir()
    return path.resolve()


@pytest.fixture
def store(tmp_path):
    return SessionStore(tmp_path / "sessions")


@pytest.mark.parametrize("session_id", ["work", "a.b_c-d", "A1", "x" * 64])
def test_validate_session_id_accepts_safe_names(session_id):
    assert validate_session_id(session_id) == session_id


@pytest.mark.parametrize(
    "session_id",
    ["", ".", "..", "a/b", "a\\b", "a b", "a\nb", "x" * 65, "中文", "a:b", None, 1],
)
def test_validate_session_id_rejects_unsafe_names(session_id):
    with pytest.raises(SessionError):
        validate_session_id(session_id)


def test_validate_messages_accepts_roundtrip_and_copies():
    messages = _valid_messages()
    validated = validate_messages(messages)
    assert validated == messages
    validated[0]["content"] = "changed"
    assert messages[0]["content"] == "hello"


@pytest.mark.parametrize(
    "messages",
    [
        "not a list",
        [{"role": "system", "content": "x"}],
        [{"role": "user", "content": 1}],
        [{"role": "assistant", "content": 1}],
        [{"role": "assistant", "tool_calls": "bad"}],
        [
            {
                "role": "assistant",
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "x", "arguments": "{}"}},
                    {"id": "c1", "type": "function", "function": {"name": "x", "arguments": "{}"}},
                ],
            }
        ],
        [{"role": "assistant", "tool_calls": [{"id": "c1", "type": "other", "function": {"name": "x", "arguments": "{}"}}]}],
        [{"role": "assistant", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "", "arguments": "{}"}}]}],
        [{"role": "tool", "tool_call_id": "c1", "content": "x"}],
        [_user(), _assistant_call(), {"role": "tool", "tool_call_id": "other", "content": "x"}],
        [_user(), _assistant_call(), _user("interrupt")],
        [_user(), _assistant_call()],
        [_user(), _assistant_call(), _tool_result(), _tool_result()],
        [_user(), _assistant_call(), {"role": "tool", "tool_call_id": "call_1", "content": 1}],
    ],
)
def test_validate_messages_rejects_invalid_structure(messages):
    with pytest.raises(SessionError):
        validate_messages(messages)


def test_load_missing_session_returns_empty_without_creating_files(tmp_path, workspace):
    session_dir = tmp_path / "sessions"
    store = SessionStore(session_dir)
    assert store.load("work", workspace) == []
    assert not session_dir.exists()


def test_save_and_load_roundtrip(store, workspace):
    messages = _valid_messages()
    store.save("work", workspace, messages)

    path = store.session_dir / "work.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["version"] == SESSION_FILE_VERSION
    assert raw["session_id"] == "work"
    assert raw["workspace_root"] == str(workspace)
    assert raw["created_at"].endswith("Z")
    assert raw["updated_at"].endswith("Z")
    assert raw["messages"] == messages
    assert "system" not in json.dumps(raw["messages"]).lower()

    messages[0]["content"] = "mutated after save"
    loaded = store.load("work", workspace)
    assert loaded[0]["content"] == "hello"
    loaded[0]["content"] = "mutated after load"
    assert store.load("work", workspace)[0]["content"] == "hello"


def test_save_preserves_created_at(store, workspace, monkeypatch):
    times = iter(["2026-12-26T10:00:00Z", "2026-12-26T10:05:00Z"])
    monkeypatch.setattr(session_module, "_utc_now", lambda: next(times))

    store.save("work", workspace, [_user("first")])
    first = json.loads((store.session_dir / "work.json").read_text(encoding="utf-8"))
    store.save("work", workspace, [_user("second")])
    second = json.loads((store.session_dir / "work.json").read_text(encoding="utf-8"))

    assert first["created_at"] == "2026-12-26T10:00:00Z"
    assert second["created_at"] == "2026-12-26T10:00:00Z"
    assert second["updated_at"] == "2026-12-26T10:05:00Z"
    assert store.load("work", workspace) == [_user("second")]


def _write_record(store, session_id, record):
    store.session_dir.mkdir(parents=True, exist_ok=True)
    path = store.session_dir / f"{session_id}.json"
    path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return path


def _base_record(workspace):
    return {
        "version": SESSION_FILE_VERSION,
        "session_id": "work",
        "workspace_root": str(workspace),
        "created_at": "2026-12-26T10:00:00Z",
        "updated_at": "2026-12-26T10:00:00Z",
        "messages": [_user()],
    }


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: "{not json",
        lambda r: {**r, "version": 2},
        lambda r: {**r, "version": True},
        lambda r: {k: v for k, v in r.items() if k != "messages"},
        lambda r: {**r, "session_id": "other"},
        lambda r: {**r, "workspace_root": "/tmp/other-workspace"},
        lambda r: {**r, "created_at": ""},
        lambda r: {**r, "updated_at": "not-a-date"},
        lambda r: {**r, "messages": [{"role": "system", "content": "x"}]},
        lambda r: {**r, "messages": [_user(), _assistant_call()]},
    ],
)
def test_load_invalid_session_raises_and_keeps_file(store, workspace, mutate):
    record = mutate(_base_record(workspace))
    path = _write_record(
        store,
        "work",
        record if isinstance(record, dict) else {},
    )
    if isinstance(record, str):
        path.write_text(record, encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(SessionError):
        store.load("work", workspace)
    assert path.read_bytes() == before


def test_save_refuses_to_overwrite_corrupt_file(store, workspace):
    store.session_dir.mkdir(parents=True)
    path = store.session_dir / "work.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(SessionError):
        store.save("work", workspace, [_user()])
    assert path.read_text(encoding="utf-8") == "{broken"


def test_save_refuses_to_overwrite_other_workspace(tmp_path, store, workspace):
    other = tmp_path / "other"
    other.mkdir()
    store.save("work", workspace, [_user("keep")])
    path = store.session_dir / "work.json"
    before = path.read_bytes()
    with pytest.raises(SessionError):
        store.save("work", other, [_user("replace")])
    assert path.read_bytes() == before
    assert store.load("work", workspace)[0]["content"] == "keep"


def test_save_failure_preserves_old_file_and_cleans_temp(store, workspace, monkeypatch):
    store.save("work", workspace, [_user("old")])
    path = store.session_dir / "work.json"
    before = path.read_bytes()

    def fail_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(session_module.os, "replace", fail_replace)
    with pytest.raises(SessionError, match="保存会话文件失败"):
        store.save("work", workspace, [_user("new")])

    assert path.read_bytes() == before
    assert sorted(p.name for p in store.session_dir.iterdir()) == ["work.json"]


def test_save_invalid_input_does_not_create_files(tmp_path, workspace):
    session_dir = tmp_path / "sessions"
    store = SessionStore(session_dir)
    with pytest.raises(SessionError):
        store.save("bad/name", workspace, [_user()])
    with pytest.raises(SessionError):
        store.save("work", workspace, [{"role": "system", "content": "x"}])
    assert not session_dir.exists()


def test_storage_path_file_raises_session_error(tmp_path, workspace):
    path = tmp_path / "not-a-dir"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(SessionError):
        SessionStore(path)
