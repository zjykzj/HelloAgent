"""会话存储单测：UUID 校验、项目目录、消息校验、原子保存、列表与恢复。"""
import json
import uuid

import pytest

import helloagent.session as session_module
from helloagent.session import (
    SESSION_FILE_VERSION,
    SessionError,
    SessionStore,
    validate_messages,
    validate_session_id,
)

SESSION_A = "00000000-0000-4000-8000-000000000001"
SESSION_B = "00000000-0000-4000-8000-000000000002"
SESSION_C = "00000000-0000-4000-8000-000000000003"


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


def _session_path(store, session_id, workspace):
    return store.project_dir(workspace) / f"{session_id}.json"


@pytest.mark.parametrize(
    "session_id",
    [SESSION_A, SESSION_B, str(uuid.uuid4())],
)
def test_validate_session_id_accepts_canonical_uuid(session_id):
    assert validate_session_id(session_id) == session_id


@pytest.mark.parametrize(
    "session_id",
    [
        "",
        "work",
        ".",
        "..",
        "a/b",
        "AAAAAAAA-0000-4000-8000-000000000001",
        SESSION_A.replace("-", ""),
        "{" + SESSION_A + "}",
        "urn:uuid:" + SESSION_A,
        SESSION_A + "\n",
        "11111111-1111-1111-1111-11111111111",
        "zzzzzzzz-zzzz-zzzz-zzzz-zzzzzzzzzzzz",
        None,
        1,
    ],
)
def test_validate_session_id_rejects_noncanonical_ids(session_id):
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
        b"bytes",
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


def test_project_dir_is_deterministic_and_workspace_scoped(tmp_path, store, workspace):
    other = tmp_path / "other"
    other.mkdir()
    first = store.project_dir(workspace)
    assert first == store.project_dir(workspace)
    assert first != store.project_dir(other)
    assert first.parent == store.session_dir
    assert len(first.name) == 16
    assert not first.exists()


def test_load_missing_session_returns_empty_without_creating_files(tmp_path, workspace):
    session_dir = tmp_path / "sessions"
    store = SessionStore(session_dir)
    assert store.load(SESSION_A, workspace).messages == []
    assert not session_dir.exists()
    with pytest.raises(SessionError, match="会话不存在"):
        store.load_existing(SESSION_A, workspace)


def test_exists_checks_only_target_file(store, workspace):
    assert store.exists(SESSION_A, workspace) is False
    store.save(SESSION_A, workspace, [_user()])
    assert store.exists(SESSION_A, workspace) is True
    assert store.exists(SESSION_B, workspace) is False
    with pytest.raises(SessionError):
        store.exists("bad", workspace)


def test_save_and_load_roundtrip(store, workspace):
    messages = _valid_messages()
    store.save(SESSION_A, workspace, messages)

    path = _session_path(store, SESSION_A, workspace)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["version"] == SESSION_FILE_VERSION
    assert raw["session_id"] == SESSION_A
    assert raw["workspace_root"] == str(workspace)
    assert raw["created_at"].endswith("Z")
    assert raw["updated_at"].endswith("Z")
    assert raw["messages"] == messages
    assert "system" not in json.dumps(raw["messages"]).lower()

    messages[0]["content"] = "mutated after save"
    loaded = store.load(SESSION_A, workspace).messages
    assert loaded[0]["content"] == "hello"
    loaded[0]["content"] = "mutated after load"
    assert store.load_existing(SESSION_A, workspace).messages[0]["content"] == "hello"


def test_workspace_isolation(store, tmp_path, workspace):
    other = tmp_path / "other"
    other.mkdir()
    store.save(SESSION_A, workspace, [_user("ws1")])
    store.save(SESSION_A, other, [_user("ws2")])
    assert store.load(SESSION_A, workspace).messages == [_user("ws1")]
    assert store.load(SESSION_A, other).messages == [_user("ws2")]
    assert [s.session_id for s in store.list_sessions(workspace)] == [SESSION_A]
    assert _session_path(store, SESSION_A, workspace) != _session_path(
        store, SESSION_A, other
    )


def test_save_preserves_created_at(store, workspace, monkeypatch):
    times = iter(["2026-12-27T10:00:00Z", "2026-12-27T10:05:00Z"])
    monkeypatch.setattr(session_module, "utc_now", lambda: next(times))

    store.save(SESSION_A, workspace, [_user("first")])
    first = json.loads(
        _session_path(store, SESSION_A, workspace).read_text(encoding="utf-8")
    )
    store.save(SESSION_A, workspace, [_user("second")])
    second = json.loads(
        _session_path(store, SESSION_A, workspace).read_text(encoding="utf-8")
    )

    assert first["created_at"] == "2026-12-27T10:00:00Z"
    assert second["created_at"] == "2026-12-27T10:00:00Z"
    assert second["updated_at"] == "2026-12-27T10:05:00Z"
    assert store.load(SESSION_A, workspace).messages == [_user("second")]


def _write_record(store, session_id, workspace, record):
    project_dir = store.project_dir(workspace)
    project_dir.mkdir(parents=True, exist_ok=True)
    path = project_dir / f"{session_id}.json"
    path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return path


def _base_record(workspace, session_id=SESSION_A):
    return {
        "version": SESSION_FILE_VERSION,
        "session_id": session_id,
        "workspace_root": str(workspace),
        "created_at": "2026-12-27T10:00:00Z",
        "updated_at": "2026-12-27T10:00:00Z",
        "messages": [_user()],
    }


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: "{not json",
        lambda r: {**r, "version": 3},
        lambda r: {**r, "version": True},
        lambda r: {k: v for k, v in r.items() if k != "messages"},
        lambda r: {**r, "session_id": SESSION_B},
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
        SESSION_A,
        workspace,
        record if isinstance(record, dict) else {},
    )
    if isinstance(record, str):
        path.write_text(record, encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(SessionError):
        store.load(SESSION_A, workspace)
    with pytest.raises(SessionError):
        store.load_existing(SESSION_A, workspace)
    assert path.read_bytes() == before


def test_save_refuses_to_overwrite_corrupt_file(store, workspace):
    project_dir = store.project_dir(workspace)
    project_dir.mkdir(parents=True)
    path = project_dir / f"{SESSION_A}.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(SessionError):
        store.save(SESSION_A, workspace, [_user()])
    assert path.read_text(encoding="utf-8") == "{broken"


def test_save_refuses_to_overwrite_other_workspace_record(tmp_path, store, workspace):
    other = tmp_path / "other"
    other.mkdir()
    path = _write_record(
        store, SESSION_A, workspace, _base_record(other)
    )
    before = path.read_bytes()
    with pytest.raises(SessionError, match="工作区"):
        store.save(SESSION_A, workspace, [_user("replace")])
    assert path.read_bytes() == before


def test_save_failure_preserves_old_file_and_cleans_temp(store, workspace, monkeypatch):
    store.save(SESSION_A, workspace, [_user("old")])
    project_dir = store.project_dir(workspace)
    path = project_dir / f"{SESSION_A}.json"
    before = path.read_bytes()

    def fail_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(session_module.os, "replace", fail_replace)
    with pytest.raises(SessionError, match="保存会话文件失败"):
        store.save(SESSION_A, workspace, [_user("new")])

    assert path.read_bytes() == before
    assert sorted(p.name for p in project_dir.iterdir()) == [f"{SESSION_A}.json"]


def test_save_invalid_input_does_not_create_files(tmp_path, workspace):
    session_dir = tmp_path / "sessions"
    store = SessionStore(session_dir)
    with pytest.raises(SessionError):
        store.save("bad/name", workspace, [_user()])
    with pytest.raises(SessionError):
        store.save(SESSION_A, workspace, [{"role": "system", "content": "x"}])
    assert not session_dir.exists()


def test_storage_path_file_raises_session_error(tmp_path, workspace):
    path = tmp_path / "not-a-dir"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(SessionError):
        SessionStore(path)


def test_list_sessions_sorted_and_preview(store, workspace):
    times = iter(
        [
            "2026-12-27T10:00:00Z",
            "2026-12-27T10:05:00Z",
            "2026-12-27T09:00:00Z",
            "2026-12-27T10:05:00Z",
        ]
    )
    original = session_module.utc_now
    session_module.utc_now = lambda: next(times)
    try:
        store.save(SESSION_A, workspace, [_user("first")])
        store.save(
            SESSION_B,
            workspace,
            [
                _user("older question"),
                {"role": "assistant", "content": "answer"},
                _user("  hello   world\n" + "x" * 80),
            ],
        )
        store.save(SESSION_C, workspace, [])
    finally:
        session_module.utc_now = original

    sessions = store.list_sessions(workspace)
    assert [s.session_id for s in sessions] == [SESSION_B, SESSION_A, SESSION_C]
    summary = sessions[0]
    assert summary.message_count == 3
    assert summary.preview == ("hello world " + "x" * 80)[:60]
    assert summary.created_at == "2026-12-27T10:05:00Z"
    assert summary.updated_at == "2026-12-27T10:05:00Z"
    assert sessions[2].preview == ""
    assert store.latest_session(workspace).session_id == SESSION_B


def test_list_sessions_skips_invalid_files_and_other_workspaces(
    store, tmp_path, workspace
):
    other = tmp_path / "other"
    other.mkdir()
    store.save(SESSION_A, workspace, [_user("valid")])
    project_dir = store.project_dir(workspace)

    (project_dir / "not-a-uuid.json").write_text("{}", encoding="utf-8")
    (project_dir / f".{SESSION_B}.tmp").write_text("{}", encoding="utf-8")
    (project_dir / f"{SESSION_B}.json").write_text("{broken", encoding="utf-8")
    (project_dir / f"{SESSION_C}.json").write_text(
        json.dumps(_base_record(other, SESSION_C)), encoding="utf-8"
    )
    (project_dir / "notes.txt").write_text("x", encoding="utf-8")
    (project_dir / "subdir").mkdir()

    sessions = store.list_sessions(workspace)
    assert [s.session_id for s in sessions] == [SESSION_A]
    assert store.latest_session(workspace).session_id == SESSION_A


def test_list_sessions_empty_when_no_project_directory(store, workspace):
    assert store.list_sessions(workspace) == []
    assert store.latest_session(workspace) is None


def test_save_and_load_with_compaction_checkpoint(store, workspace):
    from helloagent.session import CompactionState

    messages = _valid_messages()
    state = CompactionState(
        covered_message_count=3,
        summary="earlier summary",
        updated_at="2026-12-27T10:03:00Z",
    )
    store.save(SESSION_A, workspace, messages, state)

    raw = json.loads(
        _session_path(store, SESSION_A, workspace).read_text(encoding="utf-8")
    )
    assert raw["version"] == SESSION_FILE_VERSION
    assert raw["compaction"] == {
        "covered_message_count": 3,
        "summary": "earlier summary",
        "updated_at": "2026-12-27T10:03:00Z",
    }
    loaded = store.load_existing(SESSION_A, workspace)
    assert loaded.messages == messages
    assert loaded.compaction == state


def test_compaction_checkpoint_validation_errors(store, workspace):
    from helloagent.session import CompactionState

    messages = _valid_messages()
    bad_states = [
        CompactionState(-1, "s", "2026-12-27T10:00:00Z"),
        CompactionState(len(messages) + 1, "s", "2026-12-27T10:00:00Z"),
        CompactionState(True, "s", "2026-12-27T10:00:00Z"),
        CompactionState(0, "", "2026-12-27T10:00:00Z"),
        CompactionState(0, "s", "not-a-date"),
        CompactionState(2, "splits tool call", "2026-12-27T10:00:00Z"),
    ]
    for state in bad_states:
        with pytest.raises(SessionError):
            store.save(SESSION_A, workspace, messages, state)

    for raw_compaction in [
        "not-an-object",
        {"covered_message_count": 99, "summary": "s", "updated_at": "2026-12-27T10:00:00Z"},
        {"covered_message_count": 1, "summary": "", "updated_at": "2026-12-27T10:00:00Z"},
        {"covered_message_count": 1, "summary": "s", "updated_at": "bad"},
        {"covered_message_count": 2, "summary": "s", "updated_at": "2026-12-27T10:00:00Z"},
    ]:
        record = {
            **_base_record(workspace),
            "compaction": raw_compaction,
        }
        path = _write_record(store, SESSION_A, workspace, record)
        before = path.read_bytes()
        with pytest.raises(SessionError):
            store.load(SESSION_A, workspace)
        assert path.read_bytes() == before


def test_version_one_session_file_loads_without_compaction(store, workspace):
    record = _base_record(workspace)
    record["version"] = 1
    _write_record(store, SESSION_A, workspace, record)

    loaded = store.load(SESSION_A, workspace)
    assert loaded.messages == [_user()]
    assert loaded.compaction is None

    store.save(SESSION_A, workspace, loaded.messages, None)
    raw = json.loads(
        _session_path(store, SESSION_A, workspace).read_text(encoding="utf-8")
    )
    assert raw["version"] == SESSION_FILE_VERSION
    assert raw["compaction"] is None
