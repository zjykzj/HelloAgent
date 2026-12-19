"""CLI 层单测:本地命令、渲染、参数与打印模式(假 LLM,不调真实 API)。"""
import io
import json
from pathlib import Path

import pytest

from helloagent import config
from helloagent.cli import main as main_module
from helloagent.cli.commands import CommandContext, execute_command
from helloagent.cli.render import Renderer
from helloagent.llm import LLMError, LLMReply, ToolCall
from helloagent.types import TextDelta, ToolCallRecord, ToolEnd, ToolStart
from tools.spec import ToolResult


class FakeAgent:
    def __init__(self):
        self.history_list = [{"role": "system", "content": "sys"}]
        self.reset_called = 0
        self.compact_called = 0

    def history(self):
        return list(self.history_list)

    def reset(self):
        self.reset_called += 1
        self.history_list = [{"role": "system", "content": "sys"}]

    def compact(self):
        self.compact_called += 1
        self.history_list = [
            {"role": "system", "content": "sys"},
            {"role": "assistant", "content": "[对话摘要]\nx"},
        ]
        return "x"


class FakeSession:
    id = "session-1"


def make_context(agent=None):
    return CommandContext(
        agent=agent or FakeAgent(),
        session=FakeSession(),
        model="test-model",
        cwd=Path("/tmp/project"),
    )


class TestCommands:
    def test_help_and_exit(self):
        output, should_exit = execute_command("/help", make_context())
        assert "可用命令" in output and not should_exit

        output, should_exit = execute_command("/exit", make_context())
        assert output == "再见!" and should_exit
        assert execute_command("/quit", make_context())[1] is True

    def test_unknown_command_is_local(self):
        output, should_exit = execute_command("/nope", make_context())
        assert "未知命令: /nope" in output
        assert not should_exit

    def test_clear_resets_agent(self):
        agent = FakeAgent()
        output, _ = execute_command("/clear", make_context(agent))
        assert "已清空" in output
        assert agent.reset_called == 1

    def test_status(self):
        agent = FakeAgent()
        agent.history_list.extend(
            [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "yo"}]
        )
        output, _ = execute_command("/status", make_context(agent))
        assert "test-model" in output
        assert "session-1" in output
        assert "历史消息: 2 条" in output
        assert "估算 token" in output

    def test_compact(self):
        agent = FakeAgent()
        agent.history_list.append({"role": "user", "content": "hi"})
        output, _ = execute_command("/compact", make_context(agent))
        assert agent.compact_called == 1
        assert "上下文已压缩" in output

        empty_output, _ = execute_command("/compact", make_context(FakeAgent()))
        assert "没有可压缩" in empty_output


class TestRenderer:
    def test_renders_stream_tools_and_finish(self):
        out = io.StringIO()
        renderer = Renderer(out=out)
        renderer.start_turn()
        renderer.on_event(ToolStart("Read", {"file_path": "a.txt"}))
        record = ToolCallRecord(
            "Read", {"file_path": "a.txt"}, ToolResult.success({"content": "1\thi"}), 0.01
        )
        renderer.on_event(ToolEnd(record))
        renderer.on_event(TextDelta("done"))
        renderer.finish_turn()

        text = out.getvalue()
        assert "⏺ Read" in text
        assert 'file_path="a.txt"' in text
        assert "⎿ ✓" in text
        assert "done\n" in text

    def test_error_result_marked(self):
        out = io.StringIO()
        renderer = Renderer(out=out)
        renderer.start_turn()
        record = ToolCallRecord(
            "Write", {"file_path": "a"}, ToolResult.failure("用户拒绝了工具调用"), 0.0
        )
        renderer.on_event(ToolEnd(record))
        assert "⎿ ✗ 用户拒绝了工具调用" in out.getvalue()


class ScriptedLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def complete(self, messages, tools, on_text_delta=None):
        self.calls += 1
        reply = self.replies.pop(0)
        if on_text_delta is not None and reply.text:
            on_text_delta(reply.text)
        return reply


def final_reply(text):
    return LLMReply(raw={"role": "assistant", "content": text}, text=text)


def tool_reply(name, arguments):
    tc = ToolCall(id="call_1", name=name, arguments=arguments)
    raw = {
        "role": "assistant",
        "tool_calls": [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)},
            }
        ],
    }
    return LLMReply(raw=raw, tool_calls=[tc])


class TestMain:
    def _patch_llm(self, monkeypatch, llm):
        monkeypatch.setattr(main_module, "LLMClient", lambda: llm)

    def test_print_mode_prints_reply(self, monkeypatch, capsys):
        llm = ScriptedLLM([final_reply("你好世界")])
        self._patch_llm(monkeypatch, llm)

        assert main_module.main(["-p", "hi"]) == 0
        captured = capsys.readouterr()
        assert "你好世界" in captured.out

    def test_print_mode_denies_side_effect_without_yes(
        self, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.chdir(tmp_path)
        llm = ScriptedLLM(
            [
                tool_reply("Write", {"file_path": "x.txt", "content": "data"}),
                final_reply("未写入"),
            ]
        )
        self._patch_llm(monkeypatch, llm)

        assert main_module.main(["-p", "写文件"]) == 0
        assert not (tmp_path / "x.txt").exists()

    def test_print_mode_yes_allows_side_effect(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        llm = ScriptedLLM(
            [
                tool_reply("Write", {"file_path": "x.txt", "content": "data"}),
                final_reply("已写入"),
            ]
        )
        self._patch_llm(monkeypatch, llm)

        assert main_module.main(["-p", "写文件", "--yes"]) == 0
        assert (tmp_path / "x.txt").read_text() == "data"

    def test_missing_api_key_is_config_error(self, monkeypatch, capsys):
        monkeypatch.setattr(config, "DEEPSEEK_API_KEY", "")
        assert main_module.main(["-p", "hi"]) == 1
        captured = capsys.readouterr()
        assert "DEEPSEEK_API_KEY" in captured.err

    def test_print_mode_llm_error_shows_detail_in_verbose(
        self, monkeypatch, capsys
    ):
        class FailingLLM:
            def complete(self, *args, **kwargs):
                raise LLMError("模型服务不可用", kind="connection", detail="raw detail")

        self._patch_llm(monkeypatch, FailingLLM())
        assert main_module.main(["-p", "hi", "--verbose"]) == 1
        captured = capsys.readouterr()
        assert "错误: 模型服务不可用" in captured.err
        assert "详情: raw detail" in captured.err
        assert "raw detail" not in captured.out

    def test_print_mode_rejects_invalid_encoding(self, monkeypatch, capsys):
        self._patch_llm(monkeypatch, ScriptedLLM([]))
        assert main_module.main(["-p", "bad \ud800"]) == 1
        assert "无法编码" in capsys.readouterr().err

    def test_interactive_local_commands_do_not_call_llm(
        self, monkeypatch, capsys
    ):
        class NoCallLLM:
            def complete(self, *args, **kwargs):
                raise AssertionError("LLM should not be called for local commands")

        self._patch_llm(monkeypatch, NoCallLLM())
        inputs = iter(["/help", "/status", "/exit"])
        monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

        assert main_module.main([]) == 0
        output = capsys.readouterr().out
        assert "可用命令" in output
        assert "工作目录" in output
        assert "再见!" in output

    def test_resume_missing_session_errors(self, monkeypatch, capsys):
        self._patch_llm(monkeypatch, ScriptedLLM([]))
        assert main_module.main(["-p", "hi", "--resume", "missing"]) == 1
        assert "会话不存在" in capsys.readouterr().err

    def test_continue_restores_latest_session(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        llm1 = ScriptedLLM([final_reply("第一轮")])
        self._patch_llm(monkeypatch, llm1)
        assert main_module.main(["-p", "q1"]) == 0

        llm2 = ScriptedLLM([final_reply("第二轮")])
        self._patch_llm(monkeypatch, llm2)
        assert main_module.main(["-p", "q2", "--continue"]) == 0
        captured = capsys.readouterr()
        assert "第二轮" in captured.out
