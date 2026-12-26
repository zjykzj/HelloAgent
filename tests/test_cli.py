"""CLI 单测：输入循环、退出、错误处理、工作区参数与终端确认器。"""
import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

import helloagent.cli.main as cli_main
from helloagent.agent import Agent, AgentError
from helloagent.approval import ApprovalRequest
from helloagent.cli.terminal_approver import TerminalApprover
from helloagent.config import ConfigError, Settings
from helloagent.llm import LLMError, ModelReply, ToolCall
from helloagent.session import SessionError, SessionStore
from helloagent.types import AgentResponse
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

    def chat(self, message):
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
    assert prompts[0].startswith("\033[")
    assert "› " in prompts[0]
    assert "\x1b[1A\r\x1b[2K" in tty_out.getvalue()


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
    assert prompts == ["› "]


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
    def chat(self, message):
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
        assert read_until("› ".encode("utf-8"))
        os.write(master, b"abc\x1b[D\x1b[DX\n")
        assert read_until(b"MESSAGE='aXbc'")
        os.write(master, b"exit\n")
        proc.wait(timeout=5)
        text = output.decode("utf-8", "replace")
        assert "MESSAGE='aXbc'" in text
        assert "\x1b[D" not in text
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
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


class ScriptedLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def complete(self, messages, tools):
        self.calls.append((list(messages), tools))
        return self.replies.pop(0)


def test_main_prints_startup_header_with_workspace(monkeypatch, capsys, tmp_path):
    settings = Settings(api_key="k", workspace_root=tmp_path)
    seen = {}

    def fake_load_settings(*, workspace=None):
        return settings

    def fake_build_agent(passed_settings, *, llm=None, approver=None, initial_history=None):
        seen["settings"] = passed_settings
        seen["approver"] = approver
        seen["initial_history"] = initial_history
        return FakeAgent([])

    monkeypatch.setattr(cli_main, "load_settings", fake_load_settings)
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    monkeypatch.setattr("builtins.input", lambda prompt="": "exit")

    assert cli_main.main([]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith(
        f"HelloAgent · {settings.model} · {tmp_path}\n\n"
    )
    assert seen["settings"] is settings
    assert isinstance(seen["approver"], TerminalApprover)


def test_main_passes_workspace_option_to_settings(monkeypatch, tmp_path):
    seen = {}
    settings = Settings(api_key="k", workspace_root=tmp_path)

    def fake_load_settings(*, workspace=None):
        seen["workspace"] = workspace
        return settings

    monkeypatch.setattr(cli_main, "load_settings", fake_load_settings)
    monkeypatch.setattr(
        cli_main,
        "build_agent",
        lambda passed_settings, *, llm=None, approver=None, initial_history=None: FakeAgent([]),
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": "exit")

    assert cli_main.main(["--workspace", str(tmp_path)]) == 0
    assert seen["workspace"] == str(tmp_path)


def test_main_config_error(monkeypatch, capsys):
    def fail_settings(*, workspace=None):
        raise ConfigError("缺少 DEEPSEEK_API_KEY，请在 .env 或环境变量中配置。")

    monkeypatch.setattr(cli_main, "load_settings", fail_settings)

    assert cli_main.main([]) == 1
    captured = capsys.readouterr()
    assert "配置错误: 缺少 DEEPSEEK_API_KEY" in captured.err


def test_main_builds_agent_and_runs_chat(monkeypatch, capsys, tmp_path):
    settings = Settings(api_key="k", max_rounds=3, workspace_root=tmp_path)
    scripted_llm = ScriptedLLM(
        [
            ModelReply(
                raw={"role": "assistant", "content": "世界"},
                text="世界",
            )
        ]
    )
    seen = {}

    def fake_build_agent(passed_settings, *, llm=None, approver=None, initial_history=None):
        seen["settings"] = passed_settings
        seen["approver"] = approver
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
    assert isinstance(seen["approver"], TerminalApprover)
    assert len(scripted_llm.calls) == 1
    assert scripted_llm.calls[0][0][-1] == {"role": "user", "content": "hi"}


def test_main_agent_max_rounds_from_settings(monkeypatch, capsys):
    settings = Settings(api_key="k", max_rounds=1)
    scripted_llm = ScriptedLLM(
        [tool_reply([("count_words", {"text": "a b"})])]
    )

    def fake_build_agent(passed_settings, *, llm=None, approver=None, initial_history=None):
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
    assert len(scripted_llm.calls) == 1
    assert "达到最大轮数(1)" in capsys.readouterr().err


def _request(target_path="/tmp/workspace/notes/todo.md"):
    return ApprovalRequest(
        tool_name="write_file",
        summary="创建或覆盖文件",
        target_path=target_path,
        arguments={"path": "notes/todo.md"},
    )


class TestTerminalApprover:
    @pytest.mark.parametrize("answer", ["y", "Y", "yes", " YES "])
    def test_explicit_yes_allows_and_shows_request(self, answer):
        out = io.StringIO()
        approver = TerminalApprover(input_fn=lambda: answer, output=out)

        decision = approver.approve(_request())

        assert decision.allowed is True
        text = out.getvalue()
        assert "将执行: write_file" in text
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


def test_run_chat_confirmation_allow_end_to_end(tmp_path):
    register_workspace_tools(tmp_path)
    llm = ScriptedLLM(
        [
            tool_reply(
                [("write_file", {"path": "a.txt", "content": "你好"})]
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
    assert "将执行: write_file" in out.getvalue()
    assert "已写入" in out.getvalue()
    assert err.getvalue() == ""


def test_run_chat_confirmation_deny_leaves_file_unchanged(tmp_path):
    register_workspace_tools(tmp_path)
    llm = ScriptedLLM(
        [
            tool_reply(
                [("write_file", {"path": "a.txt", "content": "你好"})]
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


def test_run_chat_saves_after_each_agent_call():
    agent = FakeAgent(
        [AgentResponse("ok"), LLMError("boom"), AgentResponse("after")]
    )
    snapshots = []
    out = io.StringIO()
    err = io.StringIO()

    code = cli_main.run_chat(
        agent,
        input_fn=input_from(["a", "b", "c", "exit"]),
        output=out,
        error=err,
        save_session=snapshots.append,
    )

    assert code == 0
    assert len(snapshots) == 3
    assert snapshots[0] == [{"role": "user", "content": "a"}]
    assert snapshots[-1][-1] == {"role": "user", "content": "c"}
    assert "ok" in out.getvalue()
    assert "after" in out.getvalue()
    assert "错误: boom" in err.getvalue()


def test_run_chat_save_failure_prints_error_and_continues():
    agent = FakeAgent([AgentResponse("one"), AgentResponse("two")])
    calls = []
    out = io.StringIO()
    err = io.StringIO()

    def save(messages):
        calls.append(messages)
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

    def save(messages):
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


def test_main_without_session_does_not_create_session_dir(
    monkeypatch, capsys, tmp_path
):
    settings = Settings(
        api_key="k",
        workspace_root=tmp_path,
        session_dir=tmp_path / "sessions",
    )

    def fake_build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None
    ):
        assert initial_history == []
        return FakeAgent([])

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", fake_build_agent)
    monkeypatch.setattr("builtins.input", lambda prompt="": "exit")

    assert cli_main.main([]) == 0
    assert not (tmp_path / "sessions").exists()


def test_main_session_load_error_exits_before_chat(
    monkeypatch, capsys, tmp_path
):
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    path = session_dir / "work.json"
    path.write_text("{broken", encoding="utf-8")
    settings = Settings(
        api_key="k",
        workspace_root=tmp_path,
        session_dir=session_dir,
    )
    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )

    def fail_build(*args, **kwargs):
        raise AssertionError("build_agent should not be called")

    monkeypatch.setattr(cli_main, "build_agent", fail_build)

    assert cli_main.main(["--session", "work"]) == 1
    captured = capsys.readouterr()
    assert "会话错误:" in captured.err
    assert captured.out == ""
    assert path.read_text(encoding="utf-8") == "{broken"


def test_main_invalid_session_name_exits(monkeypatch, capsys, tmp_path):
    settings = Settings(
        api_key="k",
        workspace_root=tmp_path,
        session_dir=tmp_path / "sessions",
    )
    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(
        cli_main,
        "build_agent",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError()),
    )

    assert cli_main.main(["--session", "bad/name"]) == 1
    captured = capsys.readouterr()
    assert "会话错误:" in captured.err
    assert captured.out == ""


def test_main_session_resume_end_to_end(monkeypatch, capsys, tmp_path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    session_dir = tmp_path / "sessions"
    settings = Settings(
        api_key="k",
        workspace_root=workspace,
        session_dir=session_dir,
    )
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
    seen1 = {}

    def build1(
        passed_settings, *, llm=None, approver=None, initial_history=None
    ):
        seen1["initial"] = initial_history
        return Agent(
            llm1,
            workspace_root=passed_settings.workspace_root,
            approver=approver,
            initial_history=initial_history,
        )

    monkeypatch.setattr(cli_main, "build_agent", build1)
    inputs = iter(["第一轮问题", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main(["--session", "work"]) == 0
    out1 = capsys.readouterr().out
    assert (
        f"HelloAgent · deepseek-flash · {workspace} · 会话: work\n\n" in out1
    )
    assert seen1["initial"] == []
    saved = SessionStore(session_dir).load("work", workspace)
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
        passed_settings, *, llm=None, approver=None, initial_history=None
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

    assert cli_main.main(["--session", "work"]) == 0
    out2 = capsys.readouterr().out
    assert "会话: work" in out2
    assert "第二轮回答" in out2
    assert seen2["initial"] == saved
    assert llm2.calls[0][0][1:] == [
        *saved,
        {"role": "user", "content": "追问"},
    ]
    saved2 = SessionStore(session_dir).load("work", workspace)
    assert saved2 == [
        *saved,
        {"role": "user", "content": "追问"},
        {"role": "assistant", "content": "第二轮回答"},
    ]


def test_main_session_save_failure_reports_and_keeps_running(
    monkeypatch, capsys, tmp_path
):
    settings = Settings(
        api_key="k",
        workspace_root=tmp_path,
        session_dir=tmp_path / "sessions",
    )
    scripted_llm = ScriptedLLM(
        [
            ModelReply(
                raw={"role": "assistant", "content": "回答"},
                text="回答",
            )
        ]
    )

    def build_agent(
        passed_settings, *, llm=None, approver=None, initial_history=None
    ):
        return Agent(
            scripted_llm,
            workspace_root=passed_settings.workspace_root,
            approver=approver,
            initial_history=initial_history,
        )

    def fail_save(self, session_id, workspace_root, messages):
        raise SessionError("disk full")

    monkeypatch.setattr(
        cli_main, "load_settings", lambda *, workspace=None: settings
    )
    monkeypatch.setattr(cli_main, "build_agent", build_agent)
    monkeypatch.setattr(SessionStore, "save", fail_save)
    inputs = iter(["hi", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main(["--session", "work"]) == 0
    captured = capsys.readouterr()
    assert "回答" in captured.out
    assert "会话保存错误: disk full" in captured.err
