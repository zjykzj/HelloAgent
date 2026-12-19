"""会话持久化单测。"""
import json

import pytest

from helloagent.session import Session, SessionError


def test_create_save_load_roundtrip(tmp_path):
    session = Session.create(tmp_path / "sessions")
    messages = [
        {"role": "user", "content": "你好"},
        {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "Read", "arguments": '{"file_path": "a"}'},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call_1", "content": '{"ok": true}'},
        {"role": "assistant", "content": "完成"},
    ]
    session.save(messages)

    loaded = session.load()
    assert loaded == messages
    assert session.path.read_text(encoding="utf-8").count("\n") == 4


def test_system_message_not_persisted(tmp_path):
    session = Session.create(tmp_path)
    session.save(
        [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "hi"},
        ]
    )
    assert session.load() == [{"role": "user", "content": "hi"}]


def test_latest_and_from_id(tmp_path):
    directory = tmp_path / "sessions"
    first = Session.create(directory)
    second = Session.create(directory)
    assert Session.latest(directory).id == second.id
    assert Session.from_id(first.id, directory).id == first.id


def test_session_errors(tmp_path):
    directory = tmp_path / "sessions"
    directory.mkdir()
    with pytest.raises(SessionError, match="不存在"):
        Session.from_id("missing", directory)
    with pytest.raises(SessionError, match="无效"):
        Session.from_id("../evil", directory)
    with pytest.raises(SessionError, match="没有可继续"):
        Session.latest(directory)

    corrupt = directory / "bad.jsonl"
    corrupt.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(SessionError, match="损坏"):
        Session.from_id("bad", directory).load()

    bad_role = directory / "bad_role.jsonl"
    bad_role.write_text(json.dumps({"content": "x"}) + "\n", encoding="utf-8")
    with pytest.raises(SessionError, match="缺少 role"):
        Session.from_id("bad_role", directory).load()


def test_clear(tmp_path):
    session = Session.create(tmp_path)
    session.save([{"role": "user", "content": "hi"}])
    session.clear()
    assert session.load() == []
