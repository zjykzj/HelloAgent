"""CLI 单测：输入循环、退出、错误处理、工作区参数与终端确认器。"""
import importlib.util
import io
import json
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

import helloagent.cli.main as cli_main
from helloagent.agent import Agent, AgentError
from helloagent.approval import ApprovalRequest
from helloagent.cli.terminal_approver import TerminalApprover
from helloagent.cli.transcript import render_session_transcript
from helloagent.config import ConfigError, Settings
from helloagent.events import ModelRequestFinished, ModelRequestStarted, TextDelta
import helloagent.session as session_module
from helloagent.llm import LLMError, ModelReply, ToolCall
from helloagent.session import (
    CompactionState,
    SessionData,
    SessionError,
    SessionStore,
)
from helloagent.types import AgentResponse
from tools.command_tools import register_command_tools
from tools.workspace_tools import register_workspace_tools


def input_from(values):
    iterator = iter(values)

    def read():
        try:
            return next(iterator)
        except StopIteration as exc:
            raise EOFError from exc

    return read


def tool_reply(calls):
    tool_calls = [
        ToolCall(id=f"c{index}", name=name, arguments=arguments)
        for index, (name, arguments) in enumerate(calls, start=1)
    ]
    raw = {
        "role": "assistant",
        "tool_calls": [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.name,
                    "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                },
            }
            for tc in tool_calls
        ],
    }
    return ModelReply(raw=raw, tool_calls=tool_calls)


class FakeAgent:
    def __init__(self, items):
        self.items = list(items)
        self.messages = []

    def chat(self, message, *, on_event=None):
        self.messages.append(message)
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def conversation_messages(self):
        return [{"role": "user", "content": message} for message in self.messages]


def run(agent, inputs):
    out = io.StringIO()
    err = io.StringIO()
    code = cli_main.run_chat(
        agent,
        input_fn=input_from(inputs),
        output=out,
        error=err,
    )
    return code, out.getvalue(), err.getvalue()


class EventAgent:
    def __init__(self, *, interrupt=False):
        self.interrupt = interrupt
        self.calls = 0

    def chat(self, message, *, on_event=None):
        self.calls += 1
        if on_event is not None:
            on_event(ModelRequestStarted(1, 1))
            if not self.interrupt:
                on_event(TextDelta("# 标题\n\n正文\n"))
                on_event(ModelRequestFinished(1, 0.12, False))
        if self.interrupt:
            raise KeyboardInterrupt
        return AgentResponse("# 标题\n\n正文\n")


def _interactive_run(monkeypatch, agent, inputs, *, no_color=False):
    tty_out = FakeTTY()
    monkeypatch.setattr(sys, "stdout", tty_out)
    if no_color:
        monkeypatch.setenv("NO_COLOR", "1")
    else:
        monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    values = iter(inputs)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(values))
    code = cli_main.run_chat(agent)
    return code, tty_out.getvalue()


def test_interactive_terminal_renders_stream_events_and_markdown(monkeypatch):
    code, raw = _interactive_run(
        monkeypatch,
        EventAgent(),
        ["hi", "exit"],
    )

    assert code == 0
    assert "\x1b[" in raw
    text = re.sub(r"\x1b\[[0-9;]*m", "", raw)
    assert "  Thought for 1s (ctrl+o to expand)" in text
    assert "标题" in text
    assert "正文" in text
    assert "**" not in text
    assert "● 标题" in text
    assert "─" in raw
    assert re.search(
        r"✻ Sautéed for \d+[a-z]*(?: \d+[a-z]+)* · done \d{1,2}:\d{2} (?:AM|PM)",
        text,
    )
    assert "模型响应" not in text
    assert text.count("标题") == 1


def test_interactive_terminal_honors_no_color(monkeypatch):
    code, raw = _interactive_run(
        monkeypatch,
        EventAgent(),
        ["hi", "exit"],
        no_color=True,
    )

    assert code == 0
    assert not re.search(r"\x1b\[[0-9;]*m", raw)
    assert "  Thought for 1s (ctrl+o to expand)" in raw
    assert "标题" in raw
    assert re.search(
        r"✻ Sautéed for \d+[a-z]*(?: \d+[a-z]+)* · done \d{1,2}:\d{2} (?:AM|PM)",
        raw,
    )
    assert "模型响应" not in raw


def test_injected_streams_stay_plain_even_if_events_are_emitted():
    out = io.StringIO()
    err = io.StringIO()
    agent = EventAgent()
    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["hi", "exit"]),
        output=out,
        error=err,
    )

    assert code == 0
    assert out.getvalue().count("# 标题\n\n正文\n") == 1
    assert "正在请求模型" not in out.getvalue()
    assert "\x1b[" not in out.getvalue()
    assert err.getvalue() == ""


def test_interactive_cancel_after_waiting_event_closes_output(monkeypatch):
    code, raw = _interactive_run(
        monkeypatch,
        EventAgent(interrupt=True),
        ["hi", "exit"],
    )

    assert code == 0
    assert "已取消当前请求。" in raw
    assert "Thought for" not in raw
    assert "模型响应" not in raw


def test_interactive_startup_header_matches_claude_layout(monkeypatch):
    tty_out = FakeTTY()
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("NO_COLOR", raising=False)
    settings = Settings(
        api_key="k",
        model="deepseek-flash",
        workspace_root=Path.home(),
    )

    cli_main._print_startup_header(settings, "session-1", output=tty_out)

    raw = tty_out.getvalue()
    assert "\x1b[" in raw
    text = re.sub(r"\x1b\[[0-9;]*m", "", raw)
    assert "╭──────╮" in text
    assert "│  HA  │" in text
    assert "╰──────╯" in text
    assert f"HelloAgent v{cli_main.__version__}" in text
    assert "deepseek-flash · 会话: session-1" in text
    assert "~" in text


def test_resumed_transcript_interactive_renders_markdown_and_tools(monkeypatch):
    tty_out = FakeTTY()
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("NO_COLOR", raising=False)
    messages = [
        {"role": "user", "content": "读取 a.txt"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "Read",
                        "arguments": json.dumps({"file_path": "/w/a.txt"}),
                    },
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "c1",
            "content": json.dumps(
                {
                    "file_path": "/w/a.txt",
                    "path": "a.txt",
                    "content": "1\thi",
                    "start_line": 1,
                    "end_line": 1,
                    "num_lines": 1,
                    "total_lines": 1,
                    "has_more": False,
                }
            ),
        },
        {"role": "assistant", "content": "结果：**hi**"},
    ]

    cli_main._print_resumed_transcript(
        SessionData(messages=messages),
        output=tty_out,
    )

    raw = tty_out.getvalue()
    text = re.sub(r"\x1b\[[0-9;]*m", "", raw)
    assert "\x1b[" in raw
    assert "❯ 读取 a.txt\n" in text
    assert '● Read(file_path="/w/a.txt")\n' in text
    assert "  ⎿ 已读取 a.txt（第 1-1 行，共 1 行）\n" in text
    assert "● 结果：hi" in text
    assert "**" not in text


def test_blank_lines_ignored_and_exit():
    agent = FakeAgent([AgentResponse("你好")])
    code, out, err = run(agent, ["", "   ", "hi", "exit"])

    assert code == 0
    assert agent.messages == ["hi"]
    assert "你好\n" in out
    assert out.count("› ") == 4
    assert err == ""


def test_quit_is_case_insensitive():
    agent = FakeAgent([])
    code, _, _ = run(agent, ["  QUIT  "])
    assert code == 0
    assert agent.messages == []


def test_surrogateescape_utf8_input_is_recovered():
    original = "本工程下面有几个 文件"
    mangled = original.encode("utf-8").decode("ascii", errors="surrogateescape")
    agent = FakeAgent([AgentResponse("好的")])
    code, out, err = run(agent, [mangled, "exit"])

    assert code == 0
    assert agent.messages == [original]
    assert "好的\n" in out
    assert err == ""


def test_unrecoverable_input_bytes_are_replaced_not_rejected():
    agent = FakeAgent([AgentResponse("收到")])
    code, out, err = run(agent, ["文件\udc80", "exit"])

    assert code == 0
    assert agent.messages == ["文件�"]
    assert "收到\n" in out
    assert err == ""


def test_eof_exits_cleanly():
    agent = FakeAgent([AgentResponse("第一轮")])
    code, out, err = run(agent, ["hi"])
    assert code == 0
    assert "第一轮\n" in out
    assert err == ""


def test_errors_are_printed_and_loop_continues():
    agent = FakeAgent(
        [
            LLMError("模型服务调用失败。"),
            AgentError("达到最大轮数(10)，已中止"),
            ValueError("消息包含无法编码的字符，请检查输入编码。"),
            AgentResponse("恢复成功"),
        ]
    )
    code, out, err = run(agent, ["a", "b", "c", "d", "exit"])

    assert code == 0
    assert "恢复成功\n" in out
    assert err.splitlines() == [
        "错误: 模型服务调用失败。",
        "错误: 达到最大轮数(10)，已中止",
        "错误: 消息包含无法编码的字符，请检查输入编码。",
    ]


def test_empty_reply_prints_nothing():
    agent = FakeAgent([AgentResponse("")])
    code, out, err = run(agent, ["hi", "exit"])
    assert code == 0
    assert "你好" not in out
    assert out.replace("› ", "").strip() == ""
    assert err == ""


def test_reply_is_followed_by_blank_line():
    agent = FakeAgent([AgentResponse("你好")])
    code, out, err = run(agent, ["hi", "exit"])

    assert code == 0
    assert "你好\n\n›" in out
    assert err == ""


class FakeTTY(io.StringIO):
    def isatty(self):
        return True


def test_tty_prompt_uses_color_and_clears_blank_input(monkeypatch):
    tty_out = FakeTTY()
    monkeypatch.setattr(sys, "stdout", tty_out)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("NO_COLOR", raising=False)
    prompts = []
    values = iter(["", "exit"])

    def fake_input(prompt=""):
        prompts.append(prompt)
        return next(values)

    monkeypatch.setattr("builtins.input", fake_input)

    assert cli_main.run_chat(FakeAgent([])) == 0
    assert len(prompts) == 2
    assert all(prompt.startswith("\x1b[") and "❯ " in prompt for prompt in prompts)
    output = tty_out.getvalue()
    assert "\x1b[1A\r\x1b[2K" in output
    assert output.count("─" * 20) >= 2


def test_no_color_keeps_plain_prompt(monkeypatch):
    tty_out = FakeTTY()
    monkeypatch.setattr(sys, "stdout", tty_out)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("NO_COLOR", "1")
    prompts = []

    def fake_input(prompt=""):
        prompts.append(prompt)
        raise EOFError

    monkeypatch.setattr("builtins.input", fake_input)

    assert cli_main.run_chat(FakeAgent([])) == 0
    assert prompts == ["❯ "]
    output = tty_out.getvalue()
    assert not re.search(r"\x1b\[[0-9;]*m", output)
    assert "─" in output


def test_default_terminal_input_passes_prompt_to_input(monkeypatch, capsys):
    prompts = []

    def fake_input(prompt=""):
        prompts.append(prompt)
        raise EOFError

    monkeypatch.setattr("builtins.input", fake_input)

    code = cli_main.run_chat(FakeAgent([]))

    assert code == 0
    assert prompts == ["› "]
    assert capsys.readouterr().out.endswith("\n")


def test_readline_is_loaded_when_available():
    if importlib.util.find_spec("readline") is None:
        pytest.skip("GNU readline is not available")
    assert cli_main._readline is not None


def test_arrow_keys_move_cursor_in_pty():
    pty = pytest.importorskip("pty")
    if importlib.util.find_spec("readline") is None:
        pytest.skip("GNU readline is not available")

    import os
    import select
    import subprocess
    import sys
    import time

    child = r'''
from helloagent.cli.main import run_chat

class Response:
    def __init__(self, text):
        self.text = text

class FakeAgent:
    def chat(self, message, *, on_event=None):
        print(f"MESSAGE={message!r}", flush=True)
        return Response("ok")

raise SystemExit(run_chat(FakeAgent()))
'''
    master, slave = pty.openpty()
    env = os.environ.copy()
    env["TERM"] = "xterm"
    proc = subprocess.Popen(
        [sys.executable, "-c", child],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        env=env,
        close_fds=True,
    )
    os.close(slave)
    output = b""

    def read_until(marker: bytes, timeout: float = 5.0) -> bool:
        nonlocal output
        deadline = time.time() + timeout
        while marker not in output and time.time() < deadline:
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                output += chunk
            elif proc.poll() is not None:
                break
        return marker in output

    try:
        assert read_until("❯ ".encode("utf-8"), timeout=15.0)
        os.write(master, b"abc\x1b[D\x1b[DX\n")
        assert read_until(b"MESSAGE='aXbc'", timeout=15.0)
        os.write(master, b"exit\n")
        deadline = time.time() + 15.0
        while proc.poll() is None and time.time() < deadline:
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                output += chunk
        assert proc.poll() is not None
        text = output.decode("utf-8", "replace")
        assert "MESSAGE='aXbc'" in text
        assert "\x1b[D" not in text
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=15)
        os.close(master)


def test_keyboard_interrupt_on_input_exits():
    def interrupt():
        raise KeyboardInterrupt

    out = io.StringIO()
    err = io.StringIO()
    code = cli_main.run_chat(
        FakeAgent([]), input_fn=interrupt, output=out, error=err
    )
    assert code == 0
    assert out.getvalue().endswith("\n")


class InterruptOnceAgent:
    def __init__(self):
        self.calls = 0

    def chat(self, message, *, on_event=None):
        self.calls += 1
        if self.calls == 1:
            raise KeyboardInterrupt
        return AgentResponse("继续成功")

    def conversation_messages(self):
        return []


def test_ctrl_c_during_agent_request_cancels_and_returns_to_prompt():
    agent = InterruptOnceAgent()
    out = io.StringIO()
    err = io.StringIO()
    snapshots = []

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["第一次", "第二次", "exit"]),
        output=out,
        error=err,
        save_session=lambda messages, compaction: snapshots.append(messages),
    )

    assert code == 0
    assert agent.calls == 2
    assert "已取消当前请求。" in out.getvalue()
    assert "继续成功" in out.getvalue()
    assert err.getvalue() == ""
    assert len(snapshots) == 2


class ScriptedLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def complete(self, messages, tools):
        self.calls.append((list(messages), tools))
        return self.replies.pop(0)


SESSION_A = "00000000-0000-4000-8000-000000000001"
SESSION_B = "00000000-0000-4000-8000-000000000002"
SESSION_C = "00000000-0000-4000-8000-000000000003"


def _settings(tmp_path, **kwargs):
    return Settings(
        api_key="k",
        workspace_root=tmp_path,
        session_dir=tmp_path / "sessions",
        **kwargs,
    )


def _header_session_id(output):
    match = re.search(r"· 会话: ([0-9a-f-]{36})\n", output)
    assert match, output
    return match.group(1)


def _seed_session(store, workspace, session_id, messages, timestamp):
    store.save(session_id, workspace, messages)
    path = store.project_dir(workspace) / f"{session_id}.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["created_at"] = timestamp
    record["updated_at"] = timestamp
    path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return path


def test_render_session_transcript_empty_and_plain_messages():
    assert render_session_transcript([]) == ""
    messages = [
        {"role": "user", "content": "saved question"},
        {"role": "assistant", "content": "saved answer"},
    ]
    before = json.loads(json.dumps(messages))

    rendered = render_session_transcript(messages)

    assert rendered == "› saved question\nsaved answer\n\n"
    assert messages == before


def test_render_session_transcript_skips_tools_and_intermediate_assistant_messages():
    messages = [
        {"role": "user", "content": "读取文件"},
        {
            "role": "assistant",
            "content": "我先读取文件",
            "tool_calls": [
                {
                    "id": "call-1",
                    "type": "function",
                    "function": {
                        "name": "Read",
                        "arguments": '{"file_path": "notes/todo.md"}',
                    },
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call-1",
            "content": '{"content": "hello"}',
        },
        {"role": "assistant", "content": "读取完成"},
        {"role": "assistant", "content": "   "},
        {"role": "assistant", "content": None},
        {"role": "user", "content": "统计"},
        {"role": "assistant", "content": "one two"},
    ]

    rendered = render_session_transcript(messages)

    assert rendered == (
        "› 读取文件\n"
        "读取完成\n\n"
        "› 统计\n"
        "one two\n\n"
    )
    assert "[工具调用]" not in rendered
    assert "[工具结果]" not in rendered
    assert "我先读取文件" not in rendered
    assert "hello" not in rendered


def test_render_session_transcript_custom_prompt_and_user_only():
    messages = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
        {"role": "user", "content": "next"},
    ]

    assert render_session_transcript(messages, prompt="> ") == (
        "> hi\nhello\n\n> next\n"
    )


def test_render_session_transcript_tool_only_history_is_empty():
    messages = [
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call-1",
                    "type": "function",
                    "function": {"name": "Read", "arguments": "{}"},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call-1", "content": "{}"},
    ]

    assert render_session_transcript(messages) == ""


def test_main_prints_startup_header_with_auto_session(monkeypatch, capsys, tmp_path):
    settings = _settings(tmp_path)
    seen = {}

    def fake_load_settings(*, workspace=None):
        return settings

    def fake_build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        seen["settings"] = passed_settings
        seen["approver"] = approver
        seen["initial_history"] = initial_history
        return FakeAgent([])

    monkeypatch.setattr(cli_main, "load_settings", fake_load_settings)
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    monkeypatch.setattr("builtins.input", lambda prompt="": "exit")

    assert cli_main.main([]) == 0
    captured = capsys.readouterr()
    session_id = _header_session_id(captured.out)
    uuid.UUID(session_id)
    header = (
        f"HelloAgent · {settings.model} · {tmp_path} · 会话: {session_id}\n\n"
    )
    assert captured.out.startswith(header)
    assert captured.out[len(header):].strip() == ""
    assert seen["settings"] is settings
    assert seen["initial_history"] == []
    assert isinstance(seen["approver"], TerminalApprover)
    assert not (tmp_path / "sessions").exists()


def test_main_passes_workspace_option_to_settings(monkeypatch, capsys, tmp_path):
    seen = {}
    settings = _settings(tmp_path)

    def fake_load_settings(*, workspace=None):
        seen["workspace"] = workspace
        return settings

    monkeypatch.setattr(cli_main, "load_settings", fake_load_settings)
    monkeypatch.setattr(
        cli_main,
        "build_agent",
        lambda passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None: FakeAgent([]),
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": "exit")

    assert cli_main.main(["--workspace", str(tmp_path)]) == 0
    assert seen["workspace"] == str(tmp_path)
    _header_session_id(capsys.readouterr().out)


def test_main_config_error(monkeypatch, capsys):
    def fail_settings(*, workspace=None):
        raise ConfigError("缺少 DEEPSEEK_API_KEY，请在 .env 或环境变量中配置。")

    monkeypatch.setattr(cli_main, "load_settings", fail_settings)

    assert cli_main.main([]) == 1
    captured = capsys.readouterr()
    assert "配置错误: 缺少 DEEPSEEK_API_KEY" in captured.err


def test_main_builds_agent_and_saves_session(monkeypatch, capsys, tmp_path):
    settings = _settings(tmp_path, max_rounds=3)
    scripted_llm = ScriptedLLM(
        [
            ModelReply(
                raw={"role": "assistant", "content": "世界"},
                text="世界",
            )
        ]
    )
    seen = {}

    def fake_build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        seen["settings"] = passed_settings
        seen["approver"] = approver
        seen["initial_history"] = initial_history
        return Agent(
            scripted_llm if llm is None else llm,
            max_rounds=passed_settings.max_rounds,
            workspace_root=passed_settings.workspace_root,
            approver=approver,
            initial_history=initial_history,
        )

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    inputs = iter(["hi", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main([]) == 0
    captured = capsys.readouterr()
    assert "世界" in captured.out
    assert seen["settings"] is settings
    assert seen["initial_history"] == []
    assert isinstance(seen["approver"], TerminalApprover)
    assert len(scripted_llm.calls) == 1
    assert scripted_llm.calls[0][0][-1] == {"role": "user", "content": "hi"}
    session_id = _header_session_id(captured.out)
    store = SessionStore(settings.session_dir)
    assert store.load_existing(session_id, tmp_path).messages == [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "世界"},
    ]


def test_main_agent_max_rounds_from_settings(monkeypatch, capsys, tmp_path):
    settings = _settings(tmp_path, max_rounds=1)
    scripted_llm = ScriptedLLM(
        [tool_reply([("count_words", {"text": "a b"})])]
    )

    def fake_build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        return Agent(
            scripted_llm if llm is None else llm,
            max_rounds=passed_settings.max_rounds,
            workspace_root=passed_settings.workspace_root,
            approver=approver,
            initial_history=initial_history,
        )

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    inputs = iter(["hi", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main([]) == 0
    captured = capsys.readouterr()
    assert "达到最大轮数(1)" in captured.err
    session_id = _header_session_id(captured.out)
    messages = SessionStore(settings.session_dir).load_existing(session_id, tmp_path).messages
    assert [m["role"] for m in messages] == ["user", "assistant", "tool"]


@pytest.mark.parametrize(
    "argv",
    [
        ["--continue", "--resume"],
        ["--fork-session"],
        ["--resume", SESSION_A, "--fork-session", "--session-id", SESSION_B],
        ["--resume", SESSION_A, "--session-id", SESSION_B],
        ["--no-session-persistence", "--continue"],
        ["--no-session-persistence", "--resume", SESSION_A],
        ["--no-session-persistence", "--session-id", SESSION_A],
    ],
)
def test_main_rejects_invalid_session_flag_combinations(argv):
    with pytest.raises(SystemExit) as exc:
        cli_main.main(argv)
    assert exc.value.code == 2


def test_main_session_id_creates_specific_session(
    monkeypatch, capsys, tmp_path
):
    settings = _settings(tmp_path)
    scripted_llm = ScriptedLLM(
        [ModelReply(raw={"role": "assistant", "content": "ok"}, text="ok")]
    )

    def fake_build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        return Agent(
            scripted_llm,
            workspace_root=passed_settings.workspace_root,
            approver=approver,
            initial_history=initial_history,
        )

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    inputs = iter(["hi", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main(["--session-id", SESSION_A]) == 0
    captured = capsys.readouterr()
    assert _header_session_id(captured.out) == SESSION_A
    assert SessionStore(settings.session_dir).exists(SESSION_A, tmp_path)


def test_main_session_id_existing_or_invalid_rejected(
    monkeypatch, capsys, tmp_path
):
    settings = _settings(tmp_path)
    store = SessionStore(settings.session_dir)
    store.save(SESSION_A, tmp_path, [{"role": "user", "content": "old"}])
    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(
        cli_main,
        "build_agent",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError()),
    )

    assert cli_main.main(["--session-id", SESSION_A]) == 1
    captured = capsys.readouterr()
    assert "会话错误:" in captured.err
    assert "会话已存在" in captured.err
    assert captured.out == ""

    assert cli_main.main(["--session-id", "not-a-uuid"]) == 1
    captured = capsys.readouterr()
    assert "会话错误:" in captured.err
    assert "UUID" in captured.err
    assert captured.out == ""


def test_main_without_session_persistence_does_not_touch_disk(
    monkeypatch, capsys, tmp_path
):
    settings = _settings(tmp_path)
    seen = {}

    def fake_build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        seen["initial_history"] = initial_history
        return FakeAgent([AgentResponse("临时回答")])

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    inputs = iter(["hi", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main(["--no-session-persistence"]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith(
        f"HelloAgent · {settings.model} · {tmp_path}\n\n"
    )
    assert "会话:" not in captured.out
    assert "临时回答" in captured.out
    assert "›" not in captured.out
    assert seen["initial_history"] == []
    assert not (tmp_path / "sessions").exists()


def _request(target_path="/tmp/workspace/notes/todo.md"):
    return ApprovalRequest(
        tool_name="Write",
        summary="创建或覆盖文件",
        target_path=target_path,
        arguments={"file_path": "notes/todo.md"},
    )


class TestTerminalApprover:
    @pytest.mark.parametrize("answer", ["y", "Y", "yes", " YES "])
    def test_explicit_yes_allows_and_shows_request(self, answer):
        out = io.StringIO()
        approver = TerminalApprover(input_fn=lambda: answer, output=out)

        decision = approver.approve(_request())

        assert decision.allowed is True
        text = out.getvalue()
        assert "将执行: Write" in text
        assert "操作: 创建或覆盖文件" in text
        assert "目标: /tmp/workspace/notes/todo.md" in text
        assert "允许执行？[y/N]" in text

    @pytest.mark.parametrize("answer", ["", "n", "no", "maybe"])
    def test_other_answers_default_to_deny(self, answer):
        out = io.StringIO()
        approver = TerminalApprover(input_fn=lambda: answer, output=out)
        decision = approver.approve(_request())
        assert decision.allowed is False

    @pytest.mark.parametrize("exc", [EOFError(), KeyboardInterrupt()])
    def test_eof_or_interrupt_denies(self, exc):
        def fail():
            raise exc

        out = io.StringIO()
        approver = TerminalApprover(input_fn=fail, output=out)
        decision = approver.approve(_request())
        assert decision.allowed is False
        assert out.getvalue().endswith("\n")

    def test_empty_target_path_omits_target_line(self):
        out = io.StringIO()
        approver = TerminalApprover(input_fn=lambda: "n", output=out)
        approver.approve(_request(target_path=""))
        assert "目标:" not in out.getvalue()

    def test_does_not_cache_decisions(self):
        answers = iter(["y", "n"])
        out = io.StringIO()
        approver = TerminalApprover(
            input_fn=lambda: next(answers), output=out
        )
        assert approver.approve(_request()).allowed is True
        assert approver.approve(_request()).allowed is False

    def test_preview_lines_are_rendered(self):
        out = io.StringIO()
        approver = TerminalApprover(input_fn=lambda: "y", output=out)
        request = ApprovalRequest(
            tool_name="Edit",
            summary="替换文件中的文本",
            target_path="/tmp/workspace/a.txt",
            arguments={},
            preview="替换前: a\n替换后: b",
        )

        approver.approve(request)

        text = out.getvalue()
        assert "预览:" in text
        assert "  替换前: a" in text
        assert "  替换后: b" in text
        assert "拒绝可输入 n <原因>" in text

    @pytest.mark.parametrize(
        ("answer", "expected"),
        [
            ("n 请改用其他文件", "请改用其他文件"),
            ("no: use another file", "use another file"),
            ("N：换个位置", "换个位置"),
            ("n", ""),
            ("no", ""),
            ("nope", ""),
            ("", ""),
        ],
    )
    def test_denial_feedback_is_parsed(self, answer, expected):
        out = io.StringIO()
        approver = TerminalApprover(input_fn=lambda: answer, output=out)
        decision = approver.approve(_request())
        assert decision.allowed is False
        assert decision.reason == "用户拒绝执行"
        assert decision.feedback == expected

    def test_denial_feedback_is_truncated(self):
        out = io.StringIO()
        approver = TerminalApprover(
            input_fn=lambda: "n " + "x" * 250, output=out
        )
        decision = approver.approve(_request())
        assert decision.feedback == "x" * 200

    def test_tty_confirmation_prompt_uses_color(self, monkeypatch):
        tty_out = FakeTTY()
        monkeypatch.setenv("TERM", "xterm")
        monkeypatch.delenv("NO_COLOR", raising=False)
        approver = TerminalApprover(input_fn=lambda: "y", output=tty_out)
        approver.approve(_request())
        assert "\033[1;33m允许执行？[y/N]" in tty_out.getvalue()

    def test_bash_confirmation_shows_full_command_and_description(self):
        command = "echo first\n\necho " + "x" * 500
        out = io.StringIO()
        approver = TerminalApprover(input_fn=lambda: "n", output=out)
        request = ApprovalRequest(
            tool_name="Bash",
            summary="运行多行命令",
            target_path="/ignored/path",
            preview="should not show",
            command=command,
        )

        decision = approver.approve(request)

        assert decision.allowed is False
        text = out.getvalue()
        assert "将执行: Bash" in text
        assert "操作: 运行多行命令" in text
        assert "命令:\n  echo first\n  \n  echo " in text
        assert "x" * 500 in text
        assert "目标:" not in text
        assert "预览:" not in text
        assert "不再询问" not in text
        assert "以后都允许" not in text
        assert "允许执行？[y/N]（拒绝可输入 n <原因>）" in text

    def test_bash_confirmation_empty_command_placeholder(self):
        out = io.StringIO()
        approver = TerminalApprover(input_fn=lambda: "y", output=out)
        request = ApprovalRequest(
            tool_name="Bash",
            summary="执行命令",
            command="",
        )

        assert approver.approve(request).allowed is True
        text = out.getvalue()
        assert "命令:\n  （空）\n" in text


def test_run_chat_confirmation_allow_end_to_end(tmp_path):
    register_workspace_tools(tmp_path)
    llm = ScriptedLLM(
        [
            tool_reply(
                [
                    (
                        "Write",
                        {
                            "file_path": str(tmp_path / "a.txt"),
                            "content": "你好",
                        },
                    )
                ]
            ),
            ModelReply(
                raw={"role": "assistant", "content": "已写入"},
                text="已写入",
            ),
        ]
    )
    inputs = iter(["写文件", "y", "exit"])
    out = io.StringIO()
    err = io.StringIO()

    def input_fn():
        try:
            return next(inputs)
        except StopIteration as exc:
            raise EOFError from exc

    approver = TerminalApprover(input_fn=input_fn, output=out)
    agent = Agent(llm, workspace_root=tmp_path, approver=approver)
    code = cli_main.run_chat(
        agent, input_fn=input_fn, output=out, error=err
    )

    assert code == 0
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "你好"
    assert "将执行: Write" in out.getvalue()
    assert "已写入" in out.getvalue()
    assert err.getvalue() == ""


def test_run_chat_confirmation_deny_leaves_file_unchanged(tmp_path):
    register_workspace_tools(tmp_path)
    llm = ScriptedLLM(
        [
            tool_reply(
                [
                    (
                        "Write",
                        {
                            "file_path": str(tmp_path / "a.txt"),
                            "content": "你好",
                        },
                    )
                ]
            ),
            ModelReply(
                raw={"role": "assistant", "content": "已取消"},
                text="已取消",
            ),
        ]
    )
    inputs = iter(["写文件", "", "exit"])
    out = io.StringIO()
    err = io.StringIO()

    def input_fn():
        try:
            return next(inputs)
        except StopIteration as exc:
            raise EOFError from exc

    approver = TerminalApprover(input_fn=input_fn, output=out)
    agent = Agent(llm, workspace_root=tmp_path, approver=approver)
    code = cli_main.run_chat(
        agent, input_fn=input_fn, output=out, error=err
    )

    assert code == 0
    assert not (tmp_path / "a.txt").exists()
    assert "已取消" in out.getvalue()
    assert err.getvalue() == ""


def test_run_chat_bash_confirmation_allow_and_full_command(tmp_path):
    register_command_tools(tmp_path, env=dict(os.environ))
    llm = ScriptedLLM(
        [
            tool_reply(
                [
                    (
                        "Bash",
                        {
                            "command": "echo first\necho second",
                            "description": "输出两行",
                        },
                    )
                ]
            ),
            ModelReply(
                raw={"role": "assistant", "content": "执行完成"},
                text="执行完成",
            ),
        ]
    )
    inputs = iter(["跑命令", "y", "exit"])
    out = io.StringIO()
    err = io.StringIO()

    def input_fn():
        try:
            return next(inputs)
        except StopIteration as exc:
            raise EOFError from exc

    approver = TerminalApprover(input_fn=input_fn, output=out)
    agent = Agent(llm, workspace_root=tmp_path, approver=approver)
    code = cli_main.run_chat(
        agent, input_fn=input_fn, output=out, error=err
    )

    assert code == 0
    text = out.getvalue()
    assert "将执行: Bash" in text
    assert "操作: 输出两行" in text
    assert "命令:\n  echo first\n  echo second\n" in text
    assert "执行完成" in text
    assert err.getvalue() == ""
    tool_message = [
        m for m in agent.history() if m["role"] == "tool"
    ][0]
    assert tool_message["content"] == "first\nsecond"


def test_run_chat_bash_denied_leaves_no_side_effect(tmp_path):
    register_command_tools(tmp_path, env=dict(os.environ))
    llm = ScriptedLLM(
        [
            tool_reply(
                [("Bash", {"command": "touch marker.txt"})]
            ),
            ModelReply(
                raw={"role": "assistant", "content": "未执行"},
                text="未执行",
            ),
        ]
    )
    inputs = iter(["跑命令", "n 不要执行", "exit"])
    out = io.StringIO()
    err = io.StringIO()

    def input_fn():
        try:
            return next(inputs)
        except StopIteration as exc:
            raise EOFError from exc

    approver = TerminalApprover(input_fn=input_fn, output=out)
    agent = Agent(llm, workspace_root=tmp_path, approver=approver)
    code = cli_main.run_chat(
        agent, input_fn=input_fn, output=out, error=err
    )

    assert code == 0
    assert not (tmp_path / "marker.txt").exists()
    assert "操作: 执行命令" in out.getvalue()
    assert "命令:\n  touch marker.txt\n" in out.getvalue()
    assert "未执行" in out.getvalue()
    assert err.getvalue() == ""
    tool_message = [
        m for m in agent.history() if m["role"] == "tool"
    ][0]
    assert tool_message["content"] == "错误: 用户拒绝执行: 不要执行"


def test_run_chat_saves_after_each_agent_call():
    agent = FakeAgent(
        [AgentResponse("ok"), LLMError("boom"), AgentResponse("after")]
    )
    snapshots = []
    out = io.StringIO()
    err = io.StringIO()

    def save(messages, compaction):
        snapshots.append((messages, compaction))

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["a", "b", "c", "exit"]),
        output=out,
        error=err,
        save_session=save,
    )

    assert code == 0
    assert len(snapshots) == 3
    assert snapshots[0][0] == [{"role": "user", "content": "a"}]
    assert snapshots[0][1] is None
    assert snapshots[-1][0][-1] == {"role": "user", "content": "c"}
    assert "ok" in out.getvalue()
    assert "after" in out.getvalue()
    assert "错误: boom" in err.getvalue()


def test_run_chat_save_failure_prints_error_and_continues():
    agent = FakeAgent([AgentResponse("one"), AgentResponse("two")])
    calls = []
    out = io.StringIO()
    err = io.StringIO()

    def save(messages, compaction):
        calls.append((messages, compaction))
        if len(calls) == 1:
            raise SessionError("disk full")

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["a", "b", "exit"]),
        output=out,
        error=err,
        save_session=save,
    )

    assert code == 0
    assert len(calls) == 2
    assert "one" in out.getvalue()
    assert "two" in out.getvalue()
    assert err.getvalue() == "会话保存错误: disk full\n"


def test_run_chat_save_failure_does_not_hide_agent_error():
    agent = FakeAgent([AgentError("达到最大轮数(1)，已中止")])
    out = io.StringIO()
    err = io.StringIO()

    def save(messages, compaction):
        raise SessionError("disk full")

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["hi", "exit"]),
        output=out,
        error=err,
        save_session=save,
    )

    assert code == 0
    assert err.getvalue().splitlines() == [
        "错误: 达到最大轮数(1)，已中止",
        "会话保存错误: disk full",
    ]


def test_main_continue_resumes_latest_session(
    monkeypatch, capsys, tmp_path
):
    settings = _settings(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    store = SessionStore(settings.session_dir)
    _seed_session(
        store,
        tmp_path,
        SESSION_A,
        [{"role": "user", "content": "old"}],
        "2026-12-27T10:00:00Z",
    )
    _seed_session(
        store,
        tmp_path,
        SESSION_B,
        [
            {"role": "user", "content": "recent"},
            {"role": "assistant", "content": "answer"},
        ],
        "2026-12-27T10:05:00Z",
    )
    _seed_session(
        store,
        other,
        SESSION_C,
        [{"role": "user", "content": "other workspace"}],
        "2026-12-27T11:00:00Z",
    )
    seen = {}

    def fake_build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        seen["initial"] = initial_history
        return FakeAgent([])

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    monkeypatch.setattr("builtins.input", lambda prompt="": "exit")

    assert cli_main.main(["--continue"]) == 0
    captured = capsys.readouterr()
    assert _header_session_id(captured.out) == SESSION_B
    assert seen["initial"] == [
        {"role": "user", "content": "recent"},
        {"role": "assistant", "content": "answer"},
    ]
    assert "› recent\nanswer\n\n" in captured.out


def test_main_continue_without_sessions_errors(monkeypatch, capsys, tmp_path):
    settings = _settings(tmp_path)
    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(
        cli_main,
        "build_agent",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError()),
    )

    assert cli_main.main(["--continue"]) == 1
    captured = capsys.readouterr()
    assert "会话错误:" in captured.err
    assert "没有可恢复的会话" in captured.err
    assert captured.out == ""


def test_main_resume_by_id(monkeypatch, capsys, tmp_path):
    settings = _settings(tmp_path)
    store = SessionStore(settings.session_dir)
    messages = [
        {"role": "user", "content": "saved question"},
        {"role": "assistant", "content": "saved answer"},
    ]
    _seed_session(
        store, tmp_path, SESSION_A, messages, "2026-12-27T10:00:00Z"
    )
    seen = {}

    def fake_build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        seen["initial"] = initial_history
        return FakeAgent([])

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    monkeypatch.setattr("builtins.input", lambda prompt="": "exit")

    assert cli_main.main(["--resume", SESSION_A]) == 0
    captured = capsys.readouterr()
    assert _header_session_id(captured.out) == SESSION_A
    assert seen["initial"] == messages
    assert "› saved question\nsaved answer\n\n" in captured.out


@pytest.mark.parametrize(
    "session_id, expected",
    [
        (SESSION_B, "会话不存在"),
        ("not-a-uuid", "没有匹配的会话"),
    ],
)
def test_main_resume_missing_or_invalid_id_errors(
    monkeypatch, capsys, tmp_path, session_id, expected
):
    settings = _settings(tmp_path)
    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(
        cli_main,
        "build_agent",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError()),
    )

    assert cli_main.main(["--resume", session_id]) == 1
    captured = capsys.readouterr()
    assert "会话错误:" in captured.err
    assert expected in captured.err
    assert captured.out == ""


def test_main_version_prints_and_exits_without_loading_config(
    monkeypatch, capsys
):
    def fail(*args, **kwargs):
        raise AssertionError("version must not load config")

    monkeypatch.setattr(cli_main, "load_settings", fail)
    monkeypatch.setattr(cli_main, "build_agent", fail)

    assert cli_main.main(["--version"]) == 0
    captured = capsys.readouterr()
    assert captured.out == f"HelloAgent v{cli_main.__version__}\n"
    assert captured.err == ""
    assert cli_main.main(["-v", "--continue"]) == 0
    captured = capsys.readouterr()
    assert captured.out == f"HelloAgent v{cli_main.__version__}\n"


def test_main_resume_search_filters_sessions(
    monkeypatch, capsys, tmp_path
):
    settings = _settings(tmp_path)
    store = SessionStore(settings.session_dir)
    _seed_session(
        store,
        tmp_path,
        SESSION_A,
        [{"role": "user", "content": "alpha topic"}],
        "2026-12-27T10:00:00Z",
    )
    _seed_session(
        store,
        tmp_path,
        SESSION_B,
        [{"role": "user", "content": "beta topic"}],
        "2026-12-27T10:05:00Z",
    )
    seen = {}

    def fake_build_agent(
        passed_settings,
        *,
        llm=None,
        approver=None,
        initial_history=None,
        initial_compaction=None,
    ):
        seen["initial"] = initial_history
        return FakeAgent([])

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    inputs = iter(["", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main(["--resume", "BETA"]) == 0
    captured = capsys.readouterr()
    assert "可恢复会话（搜索: BETA）" in captured.out
    assert SESSION_B in captured.out
    assert SESSION_A not in captured.out
    assert _header_session_id(captured.out) == SESSION_B
    assert seen["initial"] == [{"role": "user", "content": "beta topic"}]


def test_run_chat_status_default_includes_version_and_exit_aliases():
    agent = FakeAgent([])
    out = io.StringIO()
    err = io.StringIO()
    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["/status", ":q"]),
        output=out,
        error=err,
    )
    assert code == 0
    assert f"版本: v{cli_main.__version__}" in out.getvalue()
    assert err.getvalue() == ""
    for alias in [":q!", ":wq", ":wq!", "EXIT", "quit"]:
        agent = FakeAgent([])
        out = io.StringIO()
        code = cli_main.run_chat(
            agent,
            input_fn=input_from([alias]),
            output=out,
            error=io.StringIO(),
        )
        assert code == 0
        assert agent.messages == []


def test_main_resume_picker_selects_and_defaults_to_latest(
    monkeypatch, capsys, tmp_path
):
    settings = _settings(tmp_path)
    store = SessionStore(settings.session_dir)
    _seed_session(
        store, tmp_path, SESSION_A,
        [{"role": "user", "content": "older"}],
        "2026-12-27T10:00:00Z",
    )
    _seed_session(
        store, tmp_path, SESSION_B,
        [{"role": "user", "content": "newer"}],
        "2026-12-27T10:05:00Z",
    )
    seen = {}

    def fake_build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        seen["initial"] = initial_history
        return FakeAgent([])

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)

    inputs = iter(["2", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    assert cli_main.main(["--resume"]) == 0
    captured = capsys.readouterr()
    assert "可恢复会话:" in captured.out
    assert SESSION_A in captured.out and SESSION_B in captured.out
    assert _header_session_id(captured.out) == SESSION_A
    assert seen["initial"] == [{"role": "user", "content": "older"}]
    assert "› older" in captured.out

    inputs = iter(["", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    assert cli_main.main(["--resume"]) == 0
    captured = capsys.readouterr()
    assert _header_session_id(captured.out) == SESSION_B
    assert seen["initial"] == [{"role": "user", "content": "newer"}]
    assert "› newer" in captured.out


def test_main_resume_picker_cancel_and_invalid(monkeypatch, capsys, tmp_path):
    settings = _settings(tmp_path)
    store = SessionStore(settings.session_dir)
    _seed_session(
        store, tmp_path, SESSION_A,
        [{"role": "user", "content": "one"}],
        "2026-12-27T10:00:00Z",
    )
    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(
        cli_main,
        "build_agent",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError()),
    )

    def eof_input(prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof_input)
    assert cli_main.main(["--resume"]) == 1
    captured = capsys.readouterr()
    assert "已取消会话选择" in captured.err

    monkeypatch.setattr("builtins.input", lambda prompt="": "oops")
    assert cli_main.main(["--resume"]) == 1
    captured = capsys.readouterr()
    assert "无效的会话选择" in captured.err

    monkeypatch.setattr("builtins.input", lambda prompt="": "99")
    assert cli_main.main(["--resume"]) == 1
    captured = capsys.readouterr()
    assert "无效的会话选择" in captured.err


def test_pick_session_supports_injected_io(tmp_path):
    settings = _settings(tmp_path)
    store = SessionStore(settings.session_dir)
    store.save(SESSION_A, tmp_path, [{"role": "user", "content": "hello"}])
    out = io.StringIO()

    session_id, data = cli_main._pick_session(
        store, tmp_path, input_fn=lambda: "", output=out
    )

    assert session_id == SESSION_A
    assert data.messages == [{"role": "user", "content": "hello"}]
    assert "可恢复会话:" in out.getvalue()
    assert "选择会话 [1-N]（回车选择 1）: " in out.getvalue()


def test_pick_session_paginates_and_navigates(tmp_path):
    settings = _settings(tmp_path)
    store = SessionStore(settings.session_dir)
    ids = [
        f"00000000-0000-4000-8000-0000000000{index:02d}"
        for index in range(1, 7)
    ]
    for index, session_id in enumerate(ids, start=1):
        _seed_session(
            store,
            tmp_path,
            session_id,
            [{"role": "user", "content": f"msg{index}"}],
            f"2026-12-27T10:{index:02d}:00Z",
        )
    out = io.StringIO()

    session_id, data = cli_main._pick_session(
        store,
        tmp_path,
        input_fn=input_from(["n", "p", "2"]),
        output=out,
    )

    assert session_id == ids[4]
    assert data.messages == [{"role": "user", "content": "msg5"}]
    text = out.getvalue()
    assert "可恢复会话: 共 6 个，第 1/2 页" in text
    assert "可恢复会话: 共 6 个，第 2/2 页" in text
    assert ids[0] in text
    assert "创建: 2026-12-27T10:01:00Z" in text
    assert "更新: 2026-12-27T10:06:00Z" in text
    assert "预览: msg1" in text
    assert "p 上一页，n 下一页" in text


def test_pick_session_unique_prefix_and_ambiguous_prefix(tmp_path):
    settings = _settings(tmp_path)
    store = SessionStore(settings.session_dir)
    first = "11111111-1111-4111-8111-111111111111"
    second = "22222222-2222-4222-8222-222222222222"
    _seed_session(
        store,
        tmp_path,
        first,
        [{"role": "user", "content": "one"}],
        "2026-12-27T10:00:00Z",
    )
    _seed_session(
        store,
        tmp_path,
        second,
        [{"role": "user", "content": "two"}],
        "2026-12-27T10:05:00Z",
    )

    session_id, data = cli_main._pick_session(
        store,
        tmp_path,
        input_fn=input_from(["2222"]),
        output=io.StringIO(),
    )
    assert session_id == second
    assert data.messages == [{"role": "user", "content": "two"}]

    _seed_session(
        store,
        tmp_path,
        SESSION_A,
        [{"role": "user", "content": "a"}],
        "2026-12-27T10:01:00Z",
    )
    _seed_session(
        store,
        tmp_path,
        SESSION_B,
        [{"role": "user", "content": "b"}],
        "2026-12-27T10:02:00Z",
    )
    with pytest.raises(SessionError, match="前缀不唯一"):
        cli_main._pick_session(
            store,
            tmp_path,
            input_fn=input_from(["0000"]),
            output=io.StringIO(),
        )


def test_main_fork_session_creates_new_id_and_preserves_original(
    monkeypatch, capsys, tmp_path
):
    settings = _settings(tmp_path)
    store = SessionStore(settings.session_dir)
    original = [
        {"role": "user", "content": "old question"},
        {"role": "assistant", "content": "old answer"},
    ]
    original_path = _seed_session(
        store, tmp_path, SESSION_A, original, "2026-12-27T10:00:00Z"
    )
    before = original_path.read_bytes()
    scripted_llm = ScriptedLLM(
        [ModelReply(raw={"role": "assistant", "content": "forked"}, text="forked")]
    )
    seen = {}

    def fake_build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        seen["initial"] = initial_history
        return Agent(
            scripted_llm,
            workspace_root=passed_settings.workspace_root,
            approver=approver,
            initial_history=initial_history,
        )

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    inputs = iter(["new question", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main(["--resume", SESSION_A, "--fork-session"]) == 0
    captured = capsys.readouterr()
    new_id = _header_session_id(captured.out)
    assert new_id != SESSION_A
    assert seen["initial"] == original
    assert "› old question\nold answer\n\n" in captured.out
    assert original_path.read_bytes() == before
    assert store.load_existing(SESSION_A, tmp_path).messages == original
    assert store.load_existing(new_id, tmp_path).messages == [
        *original,
        {"role": "user", "content": "new question"},
        {"role": "assistant", "content": "forked"},
    ]


def test_main_default_auto_save_and_continue_end_to_end(
    monkeypatch, capsys, tmp_path
):
    settings = _settings(tmp_path)
    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )

    llm1 = ScriptedLLM(
        [
            ModelReply(
                raw={"role": "assistant", "content": "第一轮回答"},
                text="第一轮回答",
            )
        ]
    )

    def build1(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        return Agent(
            llm1,
            workspace_root=passed_settings.workspace_root,
            approver=approver,
            initial_history=initial_history,
        )

    monkeypatch.setattr(cli_main, "build_agent", build1)
    inputs = iter(["第一轮问题", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main([]) == 0
    out1 = capsys.readouterr().out
    session_id = _header_session_id(out1)
    store = SessionStore(settings.session_dir)
    saved = store.load_existing(session_id, tmp_path).messages
    assert saved == [
        {"role": "user", "content": "第一轮问题"},
        {"role": "assistant", "content": "第一轮回答"},
    ]

    llm2 = ScriptedLLM(
        [
            ModelReply(
                raw={"role": "assistant", "content": "第二轮回答"},
                text="第二轮回答",
            )
        ]
    )
    seen2 = {}

    def build2(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        seen2["initial"] = initial_history
        return Agent(
            llm2,
            workspace_root=passed_settings.workspace_root,
            approver=approver,
            initial_history=initial_history,
        )

    monkeypatch.setattr(cli_main, "build_agent", build2)
    inputs = iter(["追问", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main(["--continue"]) == 0
    out2 = capsys.readouterr().out
    assert _header_session_id(out2) == session_id
    assert "第二轮回答" in out2
    assert "› 第一轮问题\n第一轮回答\n\n" in out2
    assert seen2["initial"] == saved
    assert llm2.calls[0][0][1:] == [
        *saved,
        {"role": "user", "content": "追问"},
    ]
    saved2 = store.load_existing(session_id, tmp_path).messages
    assert saved2 == [
        *saved,
        {"role": "user", "content": "追问"},
        {"role": "assistant", "content": "第二轮回答"},
    ]


def test_main_session_save_failure_reports_and_keeps_running(
    monkeypatch, capsys, tmp_path
):
    settings = _settings(tmp_path)
    scripted_llm = ScriptedLLM(
        [ModelReply(raw={"role": "assistant", "content": "回答"}, text="回答")]
    )

    def build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None
    ):
        return Agent(
            scripted_llm,
            workspace_root=passed_settings.workspace_root,
            approver=approver,
            initial_history=initial_history,
        )

    def fail_save(self, session_id, workspace_root, messages, compaction=None):
        raise SessionError("disk full")

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", build_agent)
    monkeypatch.setattr(SessionStore, "save", fail_save)
    inputs = iter(["hi", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main([]) == 0
    captured = capsys.readouterr()
    assert "回答" in captured.out
    assert "会话保存错误: disk full" in captured.err


class UsageAgent(FakeAgent):
    def __init__(self, items, usage):
        super().__init__(items)
        self._usage = usage

    def context_usage(self):
        return self._usage


class SequenceUsageAgent(FakeAgent):
    def __init__(self, items, usages):
        super().__init__(items)
        self._usages = list(usages)

    def context_usage(self):
        if not self._usages:
            return None
        return self._usages.pop(0)


class BreakdownAgent(FakeAgent):
    def __init__(self, items, breakdown):
        super().__init__(items)
        self._breakdown = breakdown
        self.breakdown_calls = 0

    def context_breakdown(self):
        self.breakdown_calls += 1
        return self._breakdown


class NoneBreakdownAgent(FakeAgent):
    def context_breakdown(self):
        return None


def test_run_chat_does_not_display_raw_context_usage():
    from types import SimpleNamespace

    usage = SimpleNamespace(
        used_tokens=100,
        max_tokens=1000,
        compacted=False,
        fallback=False,
        actual_prompt_tokens=None,
    )
    agent = UsageAgent([AgentResponse("ok")], usage)
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["hi", "exit"]),
        output=out,
        error=err,
    )

    assert code == 0
    text = out.getvalue()
    assert "上下文:" not in text
    assert "上下文使用情况" not in text
    assert "⚠" not in text
    assert err.getvalue() == ""


def test_run_chat_context_command_formats_breakdown():
    from helloagent.context import ContextBreakdown

    breakdown = ContextBreakdown(
        used_tokens=4120,
        max_tokens=32000,
        system_prompt_tokens=120,
        summary_tokens=340,
        tools_tokens=660,
        messages_tokens=3000,
        active_message_count=4,
        total_message_count=6,
        covered_message_count=2,
        actual_prompt_tokens=4096,
    )
    agent = BreakdownAgent([], breakdown)
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["/context", "exit"]),
        output=out,
        error=err,
    )

    assert code == 0
    expected = (
        "上下文使用情况（近似估算）\n"
        "已用: ≈ 4,120 / 32,000 tokens (13%)\n"
        "  系统指令: ≈ 120 tokens\n"
        "  工具说明: ≈ 660 tokens\n"
        "  压缩摘要: ≈ 340 tokens（覆盖 2 条消息）\n"
        "  会话消息: ≈ 3,000 tokens（保留 4 条，共 6 条）\n"
        "剩余: ≈ 27,880 tokens (87%)\n"
        "最近实际输入: 4,096 tokens\n"
    )
    assert expected in out.getvalue()
    assert agent.breakdown_calls == 1
    assert agent.messages == []
    assert err.getvalue() == ""


def test_run_chat_context_command_omits_optional_lines():
    from helloagent.context import ContextBreakdown

    breakdown = ContextBreakdown(
        used_tokens=100,
        max_tokens=1000,
        system_prompt_tokens=20,
        summary_tokens=0,
        tools_tokens=30,
        messages_tokens=50,
        active_message_count=0,
        total_message_count=0,
        covered_message_count=0,
        actual_prompt_tokens=None,
    )
    agent = BreakdownAgent([], breakdown)
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["/context", "exit"]),
        output=out,
        error=err,
    )

    assert code == 0
    text = out.getvalue()
    assert "上下文使用情况（近似估算）\n" in text
    assert "已用: ≈ 100 / 1,000 tokens (10%)\n" in text
    assert "压缩摘要" not in text
    assert "最近实际输入" not in text
    assert "剩余: ≈ 900 tokens (90%)\n" in text
    assert err.getvalue() == ""


def test_run_chat_context_command_unsupported_reports_error():
    agent = FakeAgent([])
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["/context", "/exit"]),
        output=out,
        error=err,
    )

    assert code == 0
    assert "错误: 当前 Agent 不支持上下文查看" in err.getvalue()
    assert agent.messages == []


def test_run_chat_context_command_none_breakdown_reports_error():
    agent = NoneBreakdownAgent([])
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["/context", "/exit"]),
        output=out,
        error=err,
    )

    assert code == 0
    assert "错误: 当前 Agent 不支持上下文查看" in err.getvalue()
    assert agent.messages == []


def test_run_chat_warns_near_context_threshold():
    from types import SimpleNamespace

    usage = SimpleNamespace(
        used_tokens=850,
        max_tokens=1000,
        compacted=False,
        fallback=False,
        actual_prompt_tokens=None,
    )
    agent = UsageAgent([AgentResponse("ok")], usage)
    out = io.StringIO()
    err = io.StringIO()

    cli_main.run_chat(
        agent,
        input_fn=input_from(["hi", "exit"]),
        output=out,
        error=err,
    )

    text = out.getvalue()
    assert "上下文: ≈" not in text
    assert (
        "⚠ 上下文已使用 85%；可输入 /compact 手动压缩，接近上限时会自动整理上下文。"
        in text
    )


def test_run_chat_threshold_warning_is_deduplicated_until_below_threshold():
    from types import SimpleNamespace

    def usage(used):
        return SimpleNamespace(
            used_tokens=used,
            max_tokens=1000,
            compacted=False,
            fallback=False,
            actual_prompt_tokens=None,
        )

    agent = SequenceUsageAgent(
        [AgentResponse(str(i)) for i in range(4)],
        [usage(850), usage(900), usage(500), usage(800)],
    )
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["a", "b", "c", "d", "exit"]),
        output=out,
        error=err,
    )

    assert code == 0
    text = out.getvalue()
    warning = (
        "⚠ 上下文已使用 85%；可输入 /compact 手动压缩，接近上限时会自动整理上下文。"
    )
    warning_second = (
        "⚠ 上下文已使用 90%；可输入 /compact 手动压缩，接近上限时会自动整理上下文。"
    )
    warning_last = (
        "⚠ 上下文已使用 80%；可输入 /compact 手动压缩，接近上限时会自动整理上下文。"
    )
    assert text.count(warning) == 1
    assert warning_second not in text
    assert text.count(warning_last) == 1


def test_run_chat_warning_uses_color_on_tty(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("NO_COLOR", raising=False)
    usage = SimpleNamespace(
        used_tokens=850,
        max_tokens=1000,
        compacted=False,
        fallback=False,
        actual_prompt_tokens=None,
    )
    agent = UsageAgent([AgentResponse("ok")], usage)
    out = FakeTTY()

    cli_main.run_chat(
        agent,
        input_fn=input_from(["hi", "exit"]),
        output=out,
        error=io.StringIO(),
    )

    assert "\033[1;33m⚠ 上下文已使用 85%" in out.getvalue()


@pytest.mark.parametrize(
    "compacted, fallback, expected",
    [
        (True, False, "上下文已自动整理。"),
        (True, True, "摘要失败，已按组裁剪。"),
    ],
)
def test_run_chat_marks_compacted_and_fallback_usage(
    compacted, fallback, expected
):
    from types import SimpleNamespace

    usage = SimpleNamespace(
        used_tokens=100,
        max_tokens=1000,
        compacted=compacted,
        fallback=fallback,
        actual_prompt_tokens=None,
    )
    agent = UsageAgent([AgentResponse("ok")], usage)
    out = io.StringIO()
    err = io.StringIO()

    cli_main.run_chat(
        agent,
        input_fn=input_from(["hi", "exit"]),
        output=out,
        error=err,
    )

    text = out.getvalue()
    assert expected in text
    assert "上下文: ≈" not in text
    if fallback:
        assert "上下文已自动整理。" not in text


class CompactAgent(FakeAgent):
    def __init__(self, items, usage=None, error=None):
        super().__init__(items)
        self._usage = usage
        self.error = error
        self.compaction = None
        self.compact_calls = 0
        self.compact_instructions = []

    def context_usage(self):
        return self._usage

    def conversation_compaction(self):
        return self.compaction

    def compact(self, instructions=None):
        from helloagent.session import CompactionState

        self.compact_calls += 1
        self.compact_instructions.append(instructions)
        if self.error is not None:
            raise self.error
        self.compaction = CompactionState(
            covered_message_count=2,
            summary="S",
            updated_at="2026-12-27T10:00:00Z",
        )
        return self._usage


def test_run_chat_slash_help_status_and_exit():
    from types import SimpleNamespace

    usage = SimpleNamespace(
        used_tokens=100,
        max_tokens=1000,
        compacted=False,
        fallback=False,
        actual_prompt_tokens=None,
    )
    agent = CompactAgent([], usage=usage)
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["/help", "/status", "/exit"]),
        output=out,
        error=err,
        status_provider=lambda: "模型: m\n工作区: /w\n会话: sid",
    )

    assert code == 0
    text = out.getvalue()
    assert "可用命令:" in text
    assert "/compact" in text
    assert "/context" in text
    assert "模型: m" in text
    assert "工作区: /w" in text
    assert "上下文:" not in text
    assert agent.messages == []
    assert err.getvalue() == ""


def test_run_chat_unknown_slash_command_not_sent_to_model():
    agent = FakeAgent([])
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["/unknown arg", "/quit"]),
        output=out,
        error=err,
    )

    assert code == 0
    assert agent.messages == []
    assert "未知命令" in err.getvalue()


def test_run_chat_slash_compact_saves_checkpoint():
    from types import SimpleNamespace

    usage = SimpleNamespace(
        used_tokens=100,
        max_tokens=1000,
        compacted=False,
        fallback=False,
        actual_prompt_tokens=None,
    )
    agent = CompactAgent([AgentResponse("ok")], usage=usage)
    snapshots = []
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["hi", "/compact", "/exit"]),
        output=out,
        error=err,
        save_session=lambda messages, compaction: snapshots.append(
            (messages, compaction)
        ),
    )

    assert code == 0
    assert agent.compact_calls == 1
    assert agent.compact_instructions == [None]
    assert "已压缩上下文。" in out.getvalue()
    assert "上下文: ≈" not in out.getvalue()
    assert "上下文已自动整理" not in out.getvalue()
    assert len(snapshots) == 2
    assert snapshots[0][1] is None
    assert snapshots[1][1] is not None
    assert snapshots[1][1].summary == "S"
    assert err.getvalue() == ""


def test_run_chat_slash_compact_passes_instructions():
    from types import SimpleNamespace

    usage = SimpleNamespace(
        used_tokens=100,
        max_tokens=1000,
        compacted=False,
        fallback=False,
        actual_prompt_tokens=None,
    )
    agent = CompactAgent([AgentResponse("ok")], usage=usage)
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["/compact 保留 API 错误", "/exit"]),
        output=out,
        error=err,
    )

    assert code == 0
    assert agent.compact_calls == 1
    assert agent.compact_instructions == ["保留 API 错误"]
    assert "已压缩上下文" in out.getvalue()
    assert err.getvalue() == ""


def test_run_chat_slash_compact_failure_reports_error():
    from helloagent.context import CompactionError

    agent = CompactAgent(
        [AgentResponse("ok")],
        error=CompactionError("没有可压缩的对话"),
    )
    out = io.StringIO()
    err = io.StringIO()
    snapshots = []

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["hi", "/compact", "/exit"]),
        output=out,
        error=err,
        save_session=lambda messages, compaction: snapshots.append(messages),
    )

    assert code == 0
    assert agent.compact_calls == 1
    assert "错误: 没有可压缩的对话" in err.getvalue()
    assert len(snapshots) == 1


def test_run_chat_slash_compact_resets_threshold_warning():
    from types import SimpleNamespace

    usage = SimpleNamespace(
        used_tokens=850,
        max_tokens=1000,
        compacted=False,
        fallback=False,
        actual_prompt_tokens=None,
    )

    class CompactResetAgent(CompactAgent):
        def chat(self, message, *, on_event=None):
            return super().chat(message, on_event=on_event)

    agent = CompactResetAgent(
        [AgentResponse("ok"), AgentResponse("ok2")], usage=usage
    )
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["hi", "/compact", "again", "exit"]),
        output=out,
        error=err,
    )

    assert code == 0
    warning = (
        "⚠ 上下文已使用 85%；可输入 /compact 手动压缩，接近上限时会自动整理上下文。"
    )
    text = out.getvalue()
    assert text.count(warning) == 2
    assert "已压缩上下文。" in text
    assert err.getvalue() == ""


def test_ctrl_c_during_compact_cancels_and_returns_to_prompt():
    agent = CompactAgent([], error=KeyboardInterrupt())
    out = io.StringIO()
    err = io.StringIO()
    snapshots = []

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["/compact", "/exit"]),
        output=out,
        error=err,
        save_session=lambda messages, compaction: snapshots.append(messages),
    )

    assert code == 0
    assert agent.compact_calls == 1
    assert "已取消当前请求。" in out.getvalue()
    assert err.getvalue() == ""
    assert snapshots == []


def test_main_slash_compact_persists_checkpoint_and_status(
    monkeypatch, capsys, tmp_path
):
    from helloagent.context import ContextManager
    from types import SimpleNamespace

    class FakeSummarizer:
        def summarize(self, messages):
            return "manual summary"

    settings = _settings(tmp_path)
    scripted_llm = ScriptedLLM(
        [ModelReply(raw={"role": "assistant", "content": "ok"}, text="ok")]
    )

    def build_agent(
        passed_settings,
        *,
        llm=None,
        approver=None,
        initial_history=None,
        initial_compaction=None,
    ):
        return Agent(
            scripted_llm,
            workspace_root=passed_settings.workspace_root,
            approver=approver,
            initial_history=initial_history,
            context_manager=ContextManager(
                max_tokens=1000,
                summarizer=FakeSummarizer(),
                compaction=initial_compaction,
            ),
        )

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", build_agent)
    inputs = iter(["hi", "/compact", "/status", "/exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main([]) == 0
    captured = capsys.readouterr()
    session_id = _header_session_id(captured.out)
    data = SessionStore(settings.session_dir).load_existing(session_id, tmp_path)
    assert data.compaction is not None
    assert data.compaction.covered_message_count == 2
    assert data.compaction.summary == "manual summary"
    assert "已压缩上下文" in captured.out
    assert "压缩检查点: 覆盖 2 条消息" in captured.out
    assert "上下文: ≈" not in captured.out


def test_main_status_omits_context_usage_and_actual_tokens(
    monkeypatch, capsys, tmp_path
):
    from types import SimpleNamespace

    settings = _settings(tmp_path)
    usage = SimpleNamespace(
        used_tokens=100,
        max_tokens=1000,
        compacted=False,
        fallback=False,
        actual_prompt_tokens=123456,
    )
    agent = UsageAgent([], usage)
    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", lambda *a, **k: agent)
    inputs = iter(["/status", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main([]) == 0
    captured = capsys.readouterr()
    assert f"版本: v{cli_main.__version__}" in captured.out
    assert "模型: deepseek-flash" in captured.out
    assert "实际输入" not in captured.out
    assert "上下文:" not in captured.out
    assert "会话:" in captured.out


def test_main_resume_restores_compaction_state(monkeypatch, capsys, tmp_path):
    from helloagent.context import ContextBreakdown

    settings = _settings(tmp_path)
    store = SessionStore(settings.session_dir)
    messages = [
        {"role": "user", "content": "old"},
        {"role": "assistant", "content": "old answer"},
        {"role": "user", "content": "new"},
        {"role": "assistant", "content": "new answer"},
    ]
    state = CompactionState(
        covered_message_count=2,
        summary="old summary",
        updated_at="2026-12-27T10:00:00Z",
    )
    store.save(SESSION_A, tmp_path, messages, state)
    seen = {}
    breakdown = ContextBreakdown(
        used_tokens=500,
        max_tokens=1000,
        system_prompt_tokens=100,
        summary_tokens=80,
        tools_tokens=120,
        messages_tokens=200,
        active_message_count=2,
        total_message_count=4,
        covered_message_count=2,
        actual_prompt_tokens=None,
    )

    def fake_build_agent(
        passed_settings,
        *,
        llm=None,
        approver=None,
        initial_history=None,
        initial_compaction=None,
    ):
        seen["history"] = initial_history
        seen["compaction"] = initial_compaction
        return BreakdownAgent([], breakdown)

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    inputs = iter(["/context", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main(["--resume", SESSION_A]) == 0
    captured = capsys.readouterr()
    assert seen["history"] == messages
    assert seen["compaction"] == state
    assert "› old\nold answer\n\n› new\nnew answer\n\n" in captured.out
    assert "已压缩历史摘要" not in captured.out
    assert "old summary" not in captured.out
    assert "上下文使用情况（近似估算）" in captured.out
    assert "压缩摘要: ≈ 80 tokens（覆盖 2 条消息）" in captured.out
    assert "会话消息: ≈ 200 tokens（保留 2 条，共 4 条）" in captured.out
    assert "上下文: ≈" not in captured.out
    assert "最近实际输入" not in captured.out


def test_run_chat_user_shell_mode_executes_without_confirmation_and_auto_responds(
    tmp_path,
):
    register_command_tools(tmp_path, env=dict(os.environ))
    llm = ScriptedLLM(
        [
            ModelReply(
                raw={"role": "assistant", "content": "收到输出"},
                text="收到输出",
            )
        ]
    )
    agent = Agent(llm, workspace_root=tmp_path)
    out = io.StringIO()
    err = io.StringIO()
    saved = []

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["! echo hi", "exit"]),
        output=out,
        error=err,
        save_session=lambda messages, compaction: saved.append(
            (messages, compaction)
        ),
    )

    assert code == 0
    text = out.getvalue()
    assert "! echo hi\n" in text
    assert "  ⎿ hi\n" in text
    assert "收到输出" in text
    assert "将执行" not in text
    assert err.getvalue() == ""
    assert len(llm.calls) == 1
    context_message = llm.calls[0][0][-1]
    assert context_message["role"] == "user"
    assert "<bash-input>echo hi</bash-input>" in context_message["content"]
    assert "<bash-stdout>hi</bash-stdout>" in context_message["content"]
    assert [m["role"] for m in agent.history()] == [
        "system",
        "user",
        "assistant",
    ]
    assert len(saved) == 1
    assert saved[0][0][0]["content"].startswith(
        "<bash-input>echo hi</bash-input>"
    )


def test_run_chat_user_shell_failure_is_shown_and_still_queries_model(tmp_path):
    register_command_tools(tmp_path, env=dict(os.environ))
    llm = ScriptedLLM(
        [
            ModelReply(
                raw={"role": "assistant", "content": "命令失败了"},
                text="命令失败了",
            )
        ]
    )
    agent = Agent(llm, workspace_root=tmp_path)
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(
            ["! sh -c 'echo bad >&2; exit 2'", "exit"]
        ),
        output=out,
        error=err,
    )

    assert code == 0
    text = out.getvalue()
    assert "! sh -c 'echo bad >&2; exit 2'\n" in text
    assert "  ⎿ ✗ Exit code 2\n" in text
    assert "    bad\n" in text
    assert "命令失败了" in text
    assert len(llm.calls) == 1
    context_message = llm.calls[0][0][-1]
    assert "<bash-stderr>Exit code 2\nbad</bash-stderr>" in context_message["content"]


def test_run_chat_user_shell_empty_command_and_unsupported_agent(tmp_path):
    out = io.StringIO()
    err = io.StringIO()
    agent = Agent(ScriptedLLM([]), workspace_root=tmp_path)
    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["!", "exit"]),
        output=out,
        error=err,
    )
    assert code == 0
    assert "错误: 命令不能为空" in err.getvalue()
    assert [m["role"] for m in agent.history()] == ["system"]

    fake = FakeAgent([])
    out = io.StringIO()
    err = io.StringIO()
    code = cli_main.run_chat(
        fake,
        input_fn=input_from(["! ls", "exit"]),
        output=out,
        error=err,
    )
    assert code == 0
    assert "错误: 当前 Agent 不支持直接命令" in err.getvalue()
    assert fake.messages == []


def test_run_chat_user_shell_shares_cwd_with_model_bash(tmp_path):
    (tmp_path / "sub").mkdir()
    register_command_tools(tmp_path, env=dict(os.environ))
    llm = ScriptedLLM(
        [
            ModelReply(
                raw={"role": "assistant", "content": "已切换目录"},
                text="已切换目录",
            ),
            tool_reply([("Bash", {"command": "pwd"})]),
            ModelReply(
                raw={"role": "assistant", "content": "目录是 sub"},
                text="目录是 sub",
            ),
        ]
    )
    inputs = iter(["! cd sub", "显示当前目录", "y", "exit"])
    out = io.StringIO()
    err = io.StringIO()

    def input_fn():
        try:
            return next(inputs)
        except StopIteration as exc:
            raise EOFError from exc

    approver = TerminalApprover(input_fn=input_fn, output=out)
    agent = Agent(llm, workspace_root=tmp_path, approver=approver)
    code = cli_main.run_chat(
        agent, input_fn=input_fn, output=out, error=err
    )

    assert code == 0
    text = out.getvalue()
    assert "! cd sub\n" in text
    assert "已切换目录" in text
    assert "将执行: Bash" in text
    assert "目录是 sub" in text
    assert err.getvalue() == ""
    tool_message = [m for m in agent.history() if m["role"] == "tool"][0]
    assert tool_message["content"] == str((tmp_path / "sub").resolve())


def test_render_session_transcript_formats_shell_context_messages():
    messages = [
        {
            "role": "user",
            "content": (
                "<bash-input>pwd</bash-input>\n"
                "<bash-stdout>/tmp/ws</bash-stdout>"
                "<bash-stderr></bash-stderr>"
            ),
        },
        {"role": "assistant", "content": "当前目录是 /tmp/ws"},
        {
            "role": "user",
            "content": (
                "<bash-input>true</bash-input>\n"
                "<bash-stdout>(Bash completed with no output)</bash-stdout>"
                "<bash-stderr></bash-stderr>"
            ),
        },
        {"role": "assistant", "content": "没有输出"},
    ]
    rendered = render_session_transcript(messages)
    assert rendered == (
        "! pwd\n"
        "/tmp/ws\n"
        "当前目录是 /tmp/ws\n\n"
        "! true\n"
        "没有输出\n\n"
    )
