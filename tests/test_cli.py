"""CLI 单测：验证输入循环、退出、错误处理与配置错误。"""
import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

import helloagent.cli.main as cli_main
from helloagent.agent import AgentError
from helloagent.config import ConfigError, Settings
from helloagent.llm import LLMError, LLMReply
from helloagent.types import AgentResponse


def input_from(values):
    iterator = iter(values)

    def read():
        try:
            return next(iterator)
        except StopIteration as exc:
            raise EOFError from exc

    return read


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
            AgentError("达到最大工具调用轮数(10)，已中止"),
            ValueError("消息包含无法编码的字符，请检查输入编码。"),
            AgentResponse("恢复成功"),
        ]
    )
    code, out, err = run(agent, ["a", "b", "c", "d", "exit"])

    assert code == 0
    assert "恢复成功\n" in out
    assert err.splitlines() == [
        "错误: 模型服务调用失败。",
        "错误: 达到最大工具调用轮数(10)，已中止",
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


def test_main_prints_startup_header(monkeypatch, capsys):
    settings = Settings(api_key="k")
    monkeypatch.setattr(cli_main, "load_settings", lambda: settings)
    monkeypatch.setattr(cli_main, "LLMClient", lambda passed: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": "exit")

    assert cli_main.main() == 0
    captured = capsys.readouterr()
    assert captured.out.startswith(
        f"HelloAgent · {settings.model} · {Path.cwd()}\n\n"
    )


def test_main_config_error(monkeypatch, capsys):
    def fail_settings():
        raise ConfigError("缺少 DEEPSEEK_API_KEY，请在 .env 或环境变量中配置。")

    monkeypatch.setattr(cli_main, "load_settings", fail_settings)

    assert cli_main.main() == 1
    captured = capsys.readouterr()
    assert "配置错误: 缺少 DEEPSEEK_API_KEY" in captured.err


class ScriptedLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def complete(self, messages, tools):
        self.calls.append((list(messages), tools))
        return self.replies.pop(0)


def test_main_builds_agent_and_runs_chat(monkeypatch, capsys):
    settings = Settings(api_key="k", max_tool_rounds=3)
    llm = ScriptedLLM(
        [
            LLMReply(
                raw={"role": "assistant", "content": "世界"},
                text="世界",
            )
        ]
    )
    seen = {}

    def fake_llm_client(passed_settings):
        seen["settings"] = passed_settings
        return llm

    monkeypatch.setattr(cli_main, "load_settings", lambda: settings)
    monkeypatch.setattr(cli_main, "LLMClient", fake_llm_client)
    inputs = iter(["hi", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main() == 0
    captured = capsys.readouterr()
    assert "世界" in captured.out
    assert seen["settings"] is settings
    assert len(llm.calls) == 1
    assert llm.calls[0][0][-1] == {"role": "user", "content": "hi"}


def test_main_agent_max_rounds_from_settings(monkeypatch, capsys):
    from helloagent.llm import ToolCall

    settings = Settings(api_key="k", max_tool_rounds=1)
    llm = ScriptedLLM(
        [
            LLMReply(
                raw={
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {
                                "name": "Glob",
                                "arguments": json.dumps({"pattern": "*.py"}),
                            },
                        }
                    ],
                },
                tool_calls=[
                    ToolCall(id="c1", name="Glob", arguments={"pattern": "*.py"})
                ],
            )
        ]
    )

    monkeypatch.setattr(cli_main, "load_settings", lambda: settings)
    monkeypatch.setattr(cli_main, "LLMClient", lambda passed: llm)
    inputs = iter(["hi", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli_main.main() == 0
    assert len(llm.calls) == 1
    assert "达到最大工具调用轮数(1)" in capsys.readouterr().err
