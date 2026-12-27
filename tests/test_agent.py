"""Agent 循环单测：用脚本化假 LLM 驱动循环，不调用真实 API。"""
import json
from itertools import count

import pytest

from helloagent.agent import Agent, AgentError, build_system_prompt
from helloagent.approval import ApprovalDecision, ApprovalRequest
from helloagent.context import SUMMARY_HEADER, ContextManager
from helloagent.llm import LLMError, ModelReply, ToolCall
from tools.registry import register
from tools.spec import ToolResult, ToolSpec
from tools.workspace_tools import register_workspace_tools

_call_ids = count(1)


def final_reply(text: str) -> ModelReply:
    return ModelReply(raw={"role": "assistant", "content": text}, text=text)


def tool_reply(calls: list[tuple[str, dict]]) -> ModelReply:
    tool_calls = [
        ToolCall(id=f"call_{next(_call_ids)}", name=name, arguments=arguments)
        for name, arguments in calls
    ]
    raw = {
        "role": "assistant",
        "tool_calls": [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
            }
            for tc in tool_calls
        ],
    }
    return ModelReply(raw=raw, tool_calls=tool_calls)


class ScriptedLLM:
    """按脚本依次返回回复；记录每次调用收到的 messages 和 tools。"""

    def __init__(self, replies: list[ModelReply]):
        self.replies = list(replies)
        self.calls: list[tuple[list[dict], list[dict]]] = []

    def complete(self, messages, tools):
        self.calls.append((list(messages), tools))
        return self.replies.pop(0)


class FailingLLM:
    def __init__(self, exc: Exception):
        self.exc = exc

    def complete(self, messages, tools):
        raise self.exc


class NeverCalledApprover:
    def approve(self, request: ApprovalRequest) -> ApprovalDecision:
        raise AssertionError("read-only tool should not request approval")


class ScriptedApprover:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.requests: list[ApprovalRequest] = []

    def approve(self, request: ApprovalRequest) -> ApprovalDecision:
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


@pytest.fixture
def workspace(tmp_path):
    register_workspace_tools(tmp_path)
    return tmp_path


class TestBasics:
    def test_single_text_response(self):
        llm = ScriptedLLM([final_reply("你好")])
        agent = Agent(llm)

        response = agent.chat("hi")

        assert response.text == "你好"
        assert response.steps == []
        assert [m["role"] for m in agent.history()] == [
            "system",
            "user",
            "assistant",
        ]
        tools = llm.calls[0][1]
        assert {t["function"]["name"] for t in tools} == {"count_words"}

    def test_empty_final_text_returns_empty_string(self):
        llm = ScriptedLLM([ModelReply(raw={"role": "assistant"})])
        agent = Agent(llm)
        assert agent.chat("hi").text == ""

    def test_system_prompt_contains_workspace_and_tools(self, tmp_path):
        prompt = build_system_prompt(workspace_root=tmp_path)
        assert str(tmp_path) in prompt
        assert "count_words" in prompt
        assert "read_file" in prompt
        assert "write_file" in prompt
        assert "Read" not in prompt and "Glob" not in prompt and "Grep" not in prompt

        agent = Agent(ScriptedLLM([]), workspace_root=tmp_path)
        assert str(tmp_path) in agent.history()[0]["content"]

    def test_custom_system_prompt_overrides_default(self):
        agent = Agent(ScriptedLLM([]), system_prompt="自定义提示")
        assert agent.history() == [{"role": "system", "content": "自定义提示"}]

    def test_invalid_max_rounds(self):
        with pytest.raises(ValueError):
            Agent(ScriptedLLM([]), max_rounds=0)

    def test_non_utf8_message_rejected(self):
        llm = ScriptedLLM([])
        agent = Agent(llm)
        with pytest.raises(ValueError, match="无法编码"):
            agent.chat("bad \ud800")
        assert len(agent.history()) == 1

    def test_non_string_message_rejected(self):
        agent = Agent(ScriptedLLM([]))
        with pytest.raises(ValueError, match="字符串"):
            agent.chat(123)  # type: ignore[arg-type]
        assert len(agent.history()) == 1


class TestToolLoop:
    def test_count_words_tool_call_and_tool_message(self):
        llm = ScriptedLLM(
            [
                tool_reply([("count_words", {"text": "the quick brown fox"})]),
                final_reply("共有 4 个单词"),
            ]
        )
        agent = Agent(llm)

        response = agent.chat("统计句子")

        assert response.text == "共有 4 个单词"
        assert len(response.steps) == 1
        step = response.steps[0]
        assert step.call_id.startswith("call_")
        assert step.name == "count_words"
        assert step.arguments == {"text": "the quick brown fox"}
        assert step.result.ok
        assert step.result.data == {"count": 4}
        assert step.approval == "not_required"

        roles = [m["role"] for m in agent.history()]
        assert roles == ["system", "user", "assistant", "tool", "assistant"]
        tool_message = agent.history()[3]
        assert tool_message["tool_call_id"] == step.call_id
        assert tool_message["content"] == '{"count": 4}'

    def test_multi_step_tool_calls(self):
        llm = ScriptedLLM(
            [
                tool_reply([("count_words", {"text": "one two"})]),
                tool_reply([("count_words", {"text": "one two three"})]),
                tool_reply([("count_words", {"text": "one"})]),
                final_reply("完成"),
            ]
        )
        agent = Agent(llm)

        response = agent.chat("连续统计")

        assert [step.name for step in response.steps] == ["count_words"] * 3
        assert all(step.result.ok for step in response.steps)
        assert [step.result.data["count"] for step in response.steps] == [2, 3, 1]
        assert [m["role"] for m in agent.history()] == [
            "system",
            "user",
            "assistant",
            "tool",
            "assistant",
            "tool",
            "assistant",
            "tool",
            "assistant",
        ]

    def test_multiple_tool_calls_in_one_reply(self):
        llm = ScriptedLLM(
            [
                tool_reply(
                    [
                        ("count_words", {"text": "one two"}),
                        ("count_words", {"text": "three"}),
                    ]
                ),
                final_reply("完成"),
            ]
        )
        agent = Agent(llm)

        response = agent.chat("一次统计两段")

        assert [step.arguments["text"] for step in response.steps] == [
            "one two",
            "three",
        ]
        assert len({step.call_id for step in response.steps}) == 2
        roles = [m["role"] for m in agent.history()]
        assert roles == ["system", "user", "assistant", "tool", "tool", "assistant"]
        tool_ids = [m["tool_call_id"] for m in agent.history() if m["role"] == "tool"]
        assert len(set(tool_ids)) == 2

    def test_unknown_tool_returns_failure_to_model(self):
        llm = ScriptedLLM(
            [tool_reply([("NoSuchTool", {})]), final_reply("工具不存在")]
        )
        agent = Agent(llm)

        response = agent.chat("调用未知工具")

        assert not response.steps[0].result.ok
        assert "未知工具" in response.steps[0].result.error
        tool_message = [m for m in agent.history() if m["role"] == "tool"][0]
        assert tool_message["content"].startswith("错误: 未知工具")

    def test_bad_arguments_return_failure_to_model(self):
        llm = ScriptedLLM([tool_reply([("count_words", {})]), final_reply("参数不对")])
        agent = Agent(llm)

        response = agent.chat("统计")

        assert not response.steps[0].result.ok
        assert "参数错误" in response.steps[0].result.error
        assert response.text == "参数不对"

    def test_truncated_result_keeps_marker_in_tool_message(self):
        long_text = "x" * 20000
        register(
            ToolSpec(
                name="__test_long__",
                description="long",
                parameters={"type": "object", "properties": {}},
            ),
            lambda: ToolResult.success(long_text),
        )
        llm = ScriptedLLM(
            [
                tool_reply([("__test_long__", {})]),
                final_reply("收到长结果"),
            ]
        )
        agent = Agent(llm)

        response = agent.chat("返回长结果")

        assert response.steps[0].result.truncated is True
        tool_message = [m for m in agent.history() if m["role"] == "tool"][0]
        assert "已截断" in tool_message["content"]
        assert [m["role"] for m in agent.history()] == [
            "system",
            "user",
            "assistant",
            "tool",
            "assistant",
        ]

    def test_history_persists_across_chats(self):
        llm = ScriptedLLM([final_reply("第一轮"), final_reply("第二轮")])
        agent = Agent(llm)

        agent.chat("一")
        agent.chat("二")

        assert [m["role"] for m in agent.history()] == [
            "system",
            "user",
            "assistant",
            "user",
            "assistant",
        ]
        assert len(llm.calls[1][0]) == 4


class TestApproval:
    def test_read_only_tool_auto_executes_without_approval(self, workspace):
        (workspace / "doc.txt").write_text("hello", encoding="utf-8")
        llm = ScriptedLLM(
            [
                tool_reply([("read_file", {"path": "doc.txt"})]),
                final_reply("读到了"),
            ]
        )
        agent = Agent(
            llm,
            workspace_root=workspace,
            approver=NeverCalledApprover(),
        )

        response = agent.chat("读取文件")

        assert response.steps[0].result.ok
        assert response.steps[0].result.data["content"] == "hello"
        assert response.steps[0].approval == "not_required"

    def test_write_tool_approved_executes_and_records_request(self, workspace):
        approver = ScriptedApprover([ApprovalDecision.allow()])
        llm = ScriptedLLM(
            [
                tool_reply(
                    [
                        (
                            "write_file",
                            {"path": "notes/todo.md", "content": "待办"},
                        )
                    ]
                ),
                final_reply("已写入"),
            ]
        )
        agent = Agent(llm, workspace_root=workspace, approver=approver)

        response = agent.chat("写文件")

        assert (workspace / "notes" / "todo.md").read_text(
            encoding="utf-8"
        ) == "待办"
        step = response.steps[0]
        assert step.result.ok
        assert step.approval == "approved"
        assert len(approver.requests) == 1
        request = approver.requests[0]
        assert request.tool_name == "write_file"
        assert request.target_path == str(
            (workspace / "notes" / "todo.md").resolve()
        )
        assert request.arguments["path"] == "notes/todo.md"

    def test_write_tool_denied_returns_failed_result_and_continues(self, workspace):
        approver = ScriptedApprover([ApprovalDecision.deny("用户拒绝执行")])
        llm = ScriptedLLM(
            [
                tool_reply(
                    [
                        (
                            "write_file",
                            {"path": "notes/todo.md", "content": "待办"},
                        )
                    ]
                ),
                final_reply("未写入"),
            ]
        )
        agent = Agent(llm, workspace_root=workspace, approver=approver)

        response = agent.chat("写文件")

        assert not (workspace / "notes" / "todo.md").exists()
        assert response.text == "未写入"
        step = response.steps[0]
        assert not step.result.ok
        assert step.result.error == "用户拒绝执行"
        assert step.approval == "denied"
        roles = [m["role"] for m in agent.history()]
        assert roles == ["system", "user", "assistant", "tool", "assistant"]
        tool_message = agent.history()[3]
        assert tool_message["tool_call_id"] == step.call_id
        assert tool_message["content"] == "错误: 用户拒绝执行"

    def test_write_tool_denied_with_feedback_returns_failed_result(self, workspace):
        approver = ScriptedApprover(
            [ApprovalDecision.deny("用户拒绝执行", feedback="请改用其他文件")]
        )
        llm = ScriptedLLM(
            [
                tool_reply(
                    [
                        (
                            "write_file",
                            {"path": "notes/todo.md", "content": "待办"},
                        )
                    ]
                ),
                final_reply("好的"),
            ]
        )
        agent = Agent(llm, workspace_root=workspace, approver=approver)

        response = agent.chat("写文件")

        assert not (workspace / "notes" / "todo.md").exists()
        step = response.steps[0]
        assert not step.result.ok
        assert step.result.error == "用户拒绝执行: 请改用其他文件"
        assert step.approval == "denied"
        assert agent.history()[3]["content"] == (
            "错误: 用户拒绝执行: 请改用其他文件"
        )

    def test_missing_approver_defaults_to_deny(self, workspace):
        llm = ScriptedLLM(
            [
                tool_reply(
                    [("write_file", {"path": "a.txt", "content": "x"})]
                ),
                final_reply("未写入"),
            ]
        )
        agent = Agent(llm, workspace_root=workspace)

        response = agent.chat("写文件")

        assert not (workspace / "a.txt").exists()
        assert response.steps[0].approval == "denied"
        assert response.steps[0].result.error == "用户拒绝执行"

    def test_approver_exception_defaults_to_deny(self, workspace):
        approver = ScriptedApprover([RuntimeError("boom")])
        llm = ScriptedLLM(
            [
                tool_reply(
                    [("write_file", {"path": "a.txt", "content": "x"})]
                ),
                final_reply("未写入"),
            ]
        )
        agent = Agent(llm, workspace_root=workspace, approver=approver)

        response = agent.chat("写文件")

        assert not (workspace / "a.txt").exists()
        assert response.steps[0].approval == "denied"
        assert response.steps[0].result.error == "用户拒绝执行"

    def test_path_escape_still_rejected_after_approval(self, workspace):
        approver = ScriptedApprover([ApprovalDecision.allow()])
        outside = workspace.parent / "escaped.txt"
        if outside.exists():
            outside.unlink()
        llm = ScriptedLLM(
            [
                tool_reply(
                    [("write_file", {"path": "../escaped.txt", "content": "x"})]
                ),
                final_reply("被路径边界拒绝"),
            ]
        )
        agent = Agent(llm, workspace_root=workspace, approver=approver)

        response = agent.chat("写入工作区之外")

        step = response.steps[0]
        assert step.approval == "approved"
        assert not step.result.ok
        assert step.result.error.startswith("路径超出工作区")
        assert not outside.exists()

    def test_multiple_calls_are_confirmed_individually(self, workspace):
        approver = ScriptedApprover(
            [ApprovalDecision.allow(), ApprovalDecision.deny("n")]
        )
        llm = ScriptedLLM(
            [
                tool_reply(
                    [
                        ("write_file", {"path": "a.txt", "content": "a"}),
                        ("write_file", {"path": "b.txt", "content": "b"}),
                    ]
                ),
                final_reply("一个写入一个拒绝"),
            ]
        )
        agent = Agent(llm, workspace_root=workspace, approver=approver)

        response = agent.chat("写两个文件")

        assert (workspace / "a.txt").read_text(encoding="utf-8") == "a"
        assert not (workspace / "b.txt").exists()
        assert [step.approval for step in response.steps] == [
            "approved",
            "denied",
        ]
        assert [step.result.ok for step in response.steps] == [True, False]
        assert len(approver.requests) == 2
        roles = [m["role"] for m in agent.history()]
        assert roles == ["system", "user", "assistant", "tool", "tool", "assistant"]

    def test_edit_tool_approved_updates_file(self, workspace):
        (workspace / "todo.md").write_text("待办", encoding="utf-8")
        approver = ScriptedApprover([ApprovalDecision.allow()])
        llm = ScriptedLLM(
            [
                tool_reply(
                    [
                        ("read_file", {"path": "todo.md"}),
                        (
                            "edit_file",
                            {
                                "path": "todo.md",
                                "old_text": "待办",
                                "new_text": "已完成",
                            },
                        ),
                    ]
                ),
                final_reply("已替换"),
            ]
        )
        agent = Agent(llm, workspace_root=workspace, approver=approver)

        response = agent.chat("替换")

        assert (workspace / "todo.md").read_text(encoding="utf-8") == "已完成"
        assert [step.approval for step in response.steps] == [
            "not_required",
            "approved",
        ]
        assert response.steps[1].result.ok


class TestRollbackAndGuard:
    def test_llm_failure_rolls_back_turn(self):
        class FailOnceLLM:
            def __init__(self, replies):
                self.replies = list(replies)
                self.failed = False

            def complete(self, messages, tools):
                if not self.failed:
                    self.failed = True
                    raise LLMError("模型服务调用失败。")
                return self.replies.pop(0)

        agent = Agent(FailOnceLLM([final_reply("恢复")]))
        with pytest.raises(LLMError):
            agent.chat("失败")
        assert [m["role"] for m in agent.history()] == ["system"]

        assert agent.chat("重试").text == "恢复"
        assert [m["role"] for m in agent.history()] == [
            "system",
            "user",
            "assistant",
        ]

    def test_llm_failure_after_tool_call_rolls_back_whole_turn(self):
        class ToolThenFailLLM:
            def __init__(self):
                self.calls = 0

            def complete(self, messages, tools):
                self.calls += 1
                if self.calls == 1:
                    return tool_reply([("count_words", {"text": "one"})])
                raise LLMError("模型服务调用失败。")

        agent = Agent(ToolThenFailLLM())
        with pytest.raises(LLMError):
            agent.chat("统计")
        assert [m["role"] for m in agent.history()] == ["system"]

    def test_keyboard_interrupt_rolls_back_turn(self):
        class InterruptLLM:
            def complete(self, messages, tools):
                raise KeyboardInterrupt

        initial = [
            {"role": "user", "content": "old"},
            {"role": "assistant", "content": "old answer"},
        ]
        agent = Agent(
            InterruptLLM(), system_prompt="sys", initial_history=initial
        )
        with pytest.raises(KeyboardInterrupt):
            agent.chat("取消我")
        assert agent.conversation_messages() == initial

    def test_keyboard_interrupt_after_tool_call_rolls_back_whole_turn(self):
        class ToolThenInterruptLLM:
            def __init__(self):
                self.calls = 0

            def complete(self, messages, tools):
                self.calls += 1
                if self.calls == 1:
                    return tool_reply([("count_words", {"text": "one"})])
                raise KeyboardInterrupt

        agent = Agent(ToolThenInterruptLLM())
        with pytest.raises(KeyboardInterrupt):
            agent.chat("统计")
        assert [m["role"] for m in agent.history()] == ["system"]

    def test_max_rounds_guard(self):
        llm = ScriptedLLM(
            [
                tool_reply([("count_words", {"text": "one"})]),
                tool_reply([("count_words", {"text": "two"})]),
            ]
        )
        agent = Agent(llm, max_rounds=2)

        with pytest.raises(AgentError, match="最大轮数\\(2\\)"):
            agent.chat("一直统计")

        history = agent.history()
        assert [m["role"] for m in history] == [
            "system",
            "user",
            "assistant",
            "tool",
            "assistant",
            "tool",
        ]
        tool_ids = {m["tool_call_id"] for m in history if m["role"] == "tool"}
        call_ids = {
            tc["id"]
            for m in history
            if m["role"] == "assistant"
            for tc in m.get("tool_calls", [])
        }
        assert tool_ids == call_ids


class FakeSummarizer:
    def __init__(self, result="summary"):
        self.result = result
        self.calls = []

    def summarize(self, messages):
        self.calls.append(messages)
        return self.result


class RecordingContextManager:
    def __init__(self, output):
        self.output = output
        self.calls = []

    def build(self, *, system_prompt, messages, tools=None):
        self.calls.append((system_prompt, list(messages), tools))
        return self.output


class BrokenContextManager:
    def build(self, *, system_prompt, messages, tools=None):
        raise RuntimeError("context failure")


class TestSessionIntegration:
    def test_initial_history_loaded_and_conversation_snapshot_excludes_system(self):
        initial = [
            {"role": "user", "content": "上一轮"},
            {"role": "assistant", "content": "上一轮回答"},
        ]
        llm = ScriptedLLM([final_reply("本轮")])
        agent = Agent(llm, initial_history=initial)

        response = agent.chat("新问题")

        assert response.text == "本轮"
        assert [m["role"] for m in agent.history()] == [
            "system",
            "user",
            "assistant",
            "user",
            "assistant",
        ]
        assert llm.calls[0][0][0]["role"] == "system"
        assert llm.calls[0][0][1:] == [
            *initial,
            {"role": "user", "content": "新问题"},
        ]
        messages = agent.conversation_messages()
        assert messages == [
            *initial,
            {"role": "user", "content": "新问题"},
            {"role": "assistant", "content": "本轮"},
        ]
        messages[0]["content"] = "changed"
        assert agent.history()[1]["content"] == "上一轮"

    @pytest.mark.parametrize(
        "initial",
        [
            [{"role": "system", "content": "x"}],
            [{"role": "user", "content": "q"}, tool_reply([("count_words", {})]).raw],
        ],
    )
    def test_invalid_initial_history_raises_value_error(self, initial):
        with pytest.raises(ValueError):
            Agent(ScriptedLLM([]), initial_history=initial)

    def test_context_manager_view_is_used_without_mutating_full_history(self):
        view = [
            {"role": "system", "content": "summary view"},
            {"role": "user", "content": "新问题"},
        ]
        context = RecordingContextManager(view)
        llm = ScriptedLLM([final_reply("回答")])
        agent = Agent(llm, context_manager=context)

        agent.chat("新问题")

        assert len(context.calls) == 1
        system_prompt, messages, tools = context.calls[0]
        assert system_prompt == agent.history()[0]["content"]
        assert messages == [{"role": "user", "content": "新问题"}]
        assert {t["function"]["name"] for t in tools} == {"count_words"}
        assert llm.calls[0][0] == view
        assert agent.conversation_messages() == [
            {"role": "user", "content": "新问题"},
            {"role": "assistant", "content": "回答"},
        ]

    def test_context_manager_exception_rolls_back_current_turn(self):
        initial = [
            {"role": "user", "content": "旧问题"},
            {"role": "assistant", "content": "旧回答"},
        ]
        agent = Agent(
            ScriptedLLM([]),
            initial_history=initial,
            context_manager=BrokenContextManager(),
        )

        with pytest.raises(RuntimeError, match="context failure"):
            agent.chat("新问题")

        assert agent.conversation_messages() == initial

    def test_llm_failure_rollback_keeps_initial_history(self):
        initial = [
            {"role": "user", "content": "旧问题"},
            {"role": "assistant", "content": "旧回答"},
        ]
        agent = Agent(
            FailingLLM(LLMError("模型服务调用失败。")),
            initial_history=initial,
        )

        with pytest.raises(LLMError):
            agent.chat("新问题")

        assert agent.conversation_messages() == initial

    def test_summarizer_compacts_model_view_but_preserves_full_history(self):
        summarizer = FakeSummarizer("S")
        context = ContextManager(max_tokens=300, summarizer=summarizer)
        initial = [
            {"role": "user", "content": "旧问题"},
            {"role": "assistant", "content": "x" * 200},
        ]
        llm = ScriptedLLM([final_reply("回答")])
        agent = Agent(
            llm,
            initial_history=initial,
            context_manager=context,
        )

        response = agent.chat("新问题")

        assert response.text == "回答"
        assert summarizer.calls
        assert SUMMARY_HEADER in llm.calls[0][0][0]["content"]
        assert agent.conversation_messages() == [
            *initial,
            {"role": "user", "content": "新问题"},
            {"role": "assistant", "content": "回答"},
        ]


class TestContextUsageFacade:
    def test_context_usage_none_before_chat(self):
        agent = Agent(ScriptedLLM([]))
        assert agent.context_usage() is None

    def test_context_usage_reports_estimate_and_actual_prompt_tokens(self):
        from helloagent.llm import ModelUsage

        reply = ModelReply(
            raw={"role": "assistant", "content": "ok"},
            text="ok",
            usage=ModelUsage(prompt_tokens=123, completion_tokens=4, total_tokens=127),
        )
        agent = Agent(ScriptedLLM([reply]))

        agent.chat("hello")
        usage = agent.context_usage()

        assert usage is not None
        assert usage.max_tokens == 32000
        assert usage.used_tokens > 0
        assert usage.used_tokens < 32000
        assert usage.compacted is False
        assert usage.fallback is False
        assert usage.actual_prompt_tokens == 123

    def test_context_usage_reports_compacted_and_fallback(self):
        class FakeSummarizer:
            def __init__(self, result=None, error=None):
                self.result = result
                self.error = error

            def summarize(self, messages):
                if self.error is not None:
                    raise self.error
                return self.result

        initial = [
            {"role": "user", "content": "old"},
            {"role": "assistant", "content": "x" * 300},
        ]
        summary_agent = Agent(
            ScriptedLLM([final_reply("ok")]),
            system_prompt="sys",
            initial_history=initial,
            context_manager=ContextManager(
                max_tokens=180, summarizer=FakeSummarizer(result="S")
            ),
        )
        summary_agent.chat("latest")
        usage = summary_agent.context_usage()
        assert usage is not None
        assert usage.compacted is True
        assert usage.fallback is False

        fallback_agent = Agent(
            ScriptedLLM([final_reply("ok")]),
            system_prompt="sys",
            initial_history=initial,
            context_manager=ContextManager(
                max_tokens=180,
                summarizer=FakeSummarizer(error=RuntimeError("down")),
            ),
        )
        fallback_agent.chat("latest")
        usage = fallback_agent.context_usage()
        assert usage is not None
        assert usage.compacted is True
        assert usage.fallback is True


class TestManualCompaction:
    def test_compact_persists_context_but_keeps_full_history(self):
        from helloagent.session import CompactionState

        class FakeSummarizer:
            def summarize(self, messages):
                return "summary"

        context = ContextManager(
            max_tokens=180,
            summarizer=FakeSummarizer(),
        )
        initial = [
            {"role": "user", "content": "old"},
            {"role": "assistant", "content": "x" * 300},
        ]
        agent = Agent(
            ScriptedLLM([final_reply("ok")]),
            system_prompt="sys",
            initial_history=initial,
            context_manager=context,
        )
        agent.chat("latest")
        before = agent.conversation_messages()
        assert isinstance(agent.conversation_compaction(), CompactionState)

        usage = agent.compact()

        compaction = agent.conversation_compaction()
        assert compaction is not None
        assert compaction.covered_message_count == len(before)
        assert compaction.summary == "summary"
        assert agent.conversation_messages() == before
        assert usage is not None
        assert usage.max_tokens == 180

    def test_compact_requires_context_manager_support(self):
        class NoCompactContext:
            def build(self, *, system_prompt, messages, tools=None):
                return [{"role": "system", "content": system_prompt}, *messages]

        agent = Agent(ScriptedLLM([]), context_manager=NoCompactContext())
        with pytest.raises(ValueError, match="不支持手动压缩"):
            agent.compact()

    def test_compact_forwards_instructions(self):
        class FakeSummarizer:
            def __init__(self):
                self.requests = []

            def summarize(self, messages):
                self.requests.append(messages)
                return "focused summary"

        summarizer = FakeSummarizer()
        context = ContextManager(max_tokens=1000, summarizer=summarizer)
        initial = [
            {"role": "user", "content": "old"},
            {"role": "assistant", "content": "old answer"},
        ]
        agent = Agent(
            ScriptedLLM([final_reply("ok")]),
            system_prompt="sys",
            initial_history=initial,
            context_manager=context,
        )
        agent.chat("latest")

        usage = agent.compact(instructions="重点保留 API 错误")

        assert usage is not None
        assert summarizer.requests
        assert "压缩要求:\n重点保留 API 错误" in summarizer.requests[-1][1]["content"]
        compaction = agent.conversation_compaction()
        assert compaction is not None
        assert compaction.summary == "focused summary"
