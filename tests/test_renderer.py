"""CLI 过程渲染单测：事件输出、工具摘要、差异、截断与降级。"""
import io
import json
import re

from helloagent.cli.renderer import TerminalRenderer
from helloagent.events import (
    ModelRequestFinished,
    ModelRequestStarted,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
)
from tools.spec import ToolResult


def make_renderer(*, interactive=True, color=False):
    out = io.StringIO()
    renderer = TerminalRenderer(
        out,
        interactive=interactive,
        color=color,
    )
    return renderer, out


def test_noninteractive_only_prints_raw_final_text():
    renderer, out = make_renderer(interactive=False)
    renderer.start_turn()
    renderer.on_event(ModelRequestStarted(1, 1))
    renderer.on_event(TextDelta("# raw\n"))
    renderer.on_event(ModelRequestFinished(1, 0.1, False))
    renderer.finish_turn("# raw")

    assert out.getvalue() == "# raw\n\n"
    assert "\x1b[" not in out.getvalue()


def test_interactive_streams_markdown_and_does_not_repeat_final_text():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(ModelRequestStarted(1, 2))
    renderer.on_event(TextDelta("# 标题\n\n"))
    renderer.on_event(TextDelta("正文 **粗体**\n"))
    renderer.on_event(ModelRequestFinished(1, 0.25, False))
    renderer.finish_turn("# 标题\n\n正文 **粗体**\n")

    text = out.getvalue()
    assert text.startswith("  Thought for 1s (ctrl+o to expand)\n\n")
    assert "● 标题" in text
    assert "正文 粗体" in text
    assert "**" not in text
    assert re.search(
        r"\n\n✻ Sautéed for \d+[a-z]*(?: \d+[a-z]+)* · done \d{1,2}:\d{2} (?:AM|PM)\n\n$",
        text,
    )
    assert text.count("标题") == 1
    assert "模型响应" not in text


def test_interactive_fallback_renders_final_response_without_deltas():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(ModelRequestStarted(1, 1))
    renderer.on_event(ModelRequestFinished(1, 0.03, False))
    renderer.finish_turn("**最终**回答")

    text = out.getvalue()
    assert "最终回答" in text
    assert "**" not in text
    assert text.count("最终回答") == 1


def test_model_events_with_no_text_still_show_status():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(ModelRequestStarted(1, 1))
    renderer.on_event(ModelRequestFinished(1, 0.50, True))
    renderer.finish_turn("")

    text = out.getvalue()
    assert "  Thought for 1s (ctrl+o to expand)\n\n" in text
    assert re.search(
        r"✻ Sautéed for \d+[a-z]*(?: \d+[a-z]+)* · done \d{1,2}:\d{2} (?:AM|PM)\n\n$",
        text,
    )
    assert "模型响应" not in text


def test_tool_start_formats_args_and_truncates_values():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallStarted(
            call_id="c1",
            name="Write",
            arguments={"file_path": "notes/a.txt", "content": "x" * 100},
            requires_approval=True,
        )
    )

    text = out.getvalue()
    assert text.startswith("● Write(")
    assert 'file_path="notes/a.txt"' in text
    assert "content=" in text
    assert "…" in text
    assert "x" * 80 not in text


def test_tool_start_empty_args():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallStarted("c1", "count_words", {}, False)
    )
    assert out.getvalue() == "● count_words()\n"


def test_read_grep_glob_and_generic_success_summaries():
    cases = [
        (
            "Read",
            {
                "file_path": "/w/a.txt",
                "path": "a.txt",
                "content": "1\ta\n2\tb",
                "start_line": 1,
                "end_line": 2,
                "num_lines": 2,
                "total_lines": 5,
                "has_more": True,
            },
            "已读取 a.txt（第 1-2 行，共 5 行），还有更多",
        ),
        (
            "Glob",
            {"filenames": ["/w/a.py", "/w/b.py"], "truncated": True},
            "共 2 个文件（结果已截断）",
        ),
        (
            "Grep",
            {
                "mode": "files_with_matches",
                "filenames": ["/w/a.txt"],
                "num_files": 1,
                "content": None,
                "num_lines": None,
                "num_matches": None,
                "truncated": False,
            },
            "匹配 1 个文件",
        ),
        ("count_words", {"count": 3}, '{"count": 3}'),
    ]
    for name, data, expected in cases:
        renderer, out = make_renderer()
        renderer.start_turn()
        renderer.on_event(
            ToolCallFinished(
                call_id="c1",
                name=name,
                arguments={},
                result=ToolResult.success(data),
                approval="not_required",
                duration_seconds=0.01,
            )
        )
        text = out.getvalue()
        assert f"  ⎿ {expected} (0.01s)\n" in text

    content = "\n".join(f"/w/a.txt:{index}: m{index}" for index in range(7))
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="Grep",
            arguments={},
            result=ToolResult.success(
                {
                    "mode": "content",
                    "filenames": ["/w/a.txt"],
                    "num_files": 1,
                    "content": content,
                    "num_lines": 7,
                    "num_matches": 7,
                    "truncated": False,
                }
            ),
            approval="not_required",
            duration_seconds=0.01,
        )
    )
    text = out.getvalue()
    assert "  ⎿ 找到 7 处匹配 (0.01s)\n" in text
    assert "    /w/a.txt:0: m0\n" in text
    assert "    /w/a.txt:4: m4\n" in text
    assert "    /w/a.txt:5: m5" not in text
    assert "    … +2 lines\n" in text

    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="Glob",
            arguments={},
            result=ToolResult.success(
                {
                    "filenames": [f"/w/f{index}.py" for index in range(7)],
                    "truncated": False,
                }
            ),
            approval="not_required",
            duration_seconds=0.01,
        )
    )
    text = out.getvalue()
    assert "  ⎿ 共 7 个文件 (0.01s)\n" in text
    assert "    /w/f4.py\n" in text
    assert "    /w/f5.py" not in text
    assert "    … +2 lines\n" in text

def test_tool_failure_and_denied_are_marked_and_no_diff():
    for approval, error in [
        ("not_required", "参数错误: bad"),
        ("denied", "用户拒绝执行: 不要写"),
    ]:
        renderer, out = make_renderer()
        renderer.start_turn()
        renderer.on_event(
            ToolCallFinished(
                call_id="c1",
                name="Edit",
                arguments={
                    "file_path": "a.txt",
                    "old_string": "a",
                    "new_string": "b",
                },
                result=ToolResult.failure(error),
                approval=approval,
                duration_seconds=0.0,
            )
        )
        text = out.getvalue()
        assert f"  ⎿ ✗ {error} (0.00s)\n" in text
        assert "    - " not in text
        assert "    + " not in text


def test_write_diff_new_and_updated():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="Write",
            arguments={"file_path": "a.txt", "content": "a\nb"},
            result=ToolResult.success(
                {"path": "a.txt", "bytes": 3},
                metadata={"diff": {"path": "a.txt", "before": None, "after": "a\nb"}},
            ),
            approval="approved",
            duration_seconds=0.02,
        )
    )
    renderer.on_event(
        ToolCallFinished(
            call_id="c2",
            name="Write",
            arguments={"file_path": "a.txt", "content": "new"},
            result=ToolResult.success(
                {"path": "a.txt", "bytes": 3},
                metadata={"diff": {"path": "a.txt", "before": "old", "after": "new"}},
            ),
            approval="approved",
            duration_seconds=0.03,
        )
    )
    text = out.getvalue()
    assert "  ⎿ 已创建 a.txt (+2 -0, 0.02s)\n" in text
    assert "    + a\n" in text
    assert "    + b\n" in text
    assert "  ⎿ 已更新 a.txt (+1 -1, 0.03s)\n" in text
    assert "    - old\n" in text
    assert "    + new\n" in text


def test_edit_diff_and_long_diff_truncation():
    before = "\n".join(f"old{i}" for i in range(20))
    after = "\n".join(f"new{i}" for i in range(20))
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="Edit",
            arguments={
                "file_path": "a.txt",
                "old_string": before,
                "new_string": after,
            },
            result=ToolResult.success(
                {"path": "a.txt", "replaced": 1},
                metadata={"diff": {"path": "a.txt", "before": before, "after": after}},
            ),
            approval="approved",
            duration_seconds=0.04,
        )
    )
    text = out.getvalue()
    assert "  ⎿ 已修改 a.txt (+20 -20, 0.04s)\n" in text
    assert text.count("\n    - ") == 12
    assert text.count("\n    + ") == 0
    assert "    … +28 lines\n" in text


def test_edit_diff_falls_back_to_arguments_without_metadata():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="Edit",
            arguments={
                "file_path": "a.txt",
                "old_string": "old",
                "new_string": "new",
            },
            result=ToolResult.success({"path": "a.txt", "replaced": 1}),
            approval="approved",
            duration_seconds=0.01,
        )
    )
    text = out.getvalue()
    assert "  ⎿ 已修改 a.txt (+1 -1, 0.01s)\n" in text
    assert "    - old\n" in text
    assert "    + new\n" in text


def test_truncated_result_summary_has_marker():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="count_words",
            arguments={},
            result=ToolResult.success({"count": 1}, truncated=True),
            approval="not_required",
            duration_seconds=0.01,
        )
    )
    assert "（结果已截断） (0.01s)" in out.getvalue()


def test_color_enabled_adds_ansi_and_color_disabled_removes_it():
    event = ToolCallFinished(
        call_id="c1",
        name="Write",
        arguments={"file_path": "a.txt", "content": "new"},
        result=ToolResult.success(
            {"path": "a.txt", "bytes": 3},
            metadata={"diff": {"path": "a.txt", "before": "old", "after": "new"}},
        ),
        approval="approved",
        duration_seconds=0.01,
    )
    colored, out_color = make_renderer(color=True)
    colored.start_turn()
    colored.on_event(ToolCallStarted("c1", "Write", {"file_path": "a.txt"}, True))
    colored.on_event(event)
    assert "\x1b[" in out_color.getvalue()

    plain, out_plain = make_renderer(color=False)
    plain.start_turn()
    plain.on_event(ToolCallStarted("c1", "Write", {"file_path": "a.txt"}, True))
    plain.on_event(event)
    assert "\x1b[" not in out_plain.getvalue()


def test_abort_turn_flushes_partial_line():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(ModelRequestStarted(1, 1))
    renderer.on_event(TextDelta("partial"))
    renderer.abort_turn()
    text = out.getvalue()
    assert "partial\n" in text
    assert "模型响应" not in text


def test_history_replay_renders_markdown_and_read_only_tool_blocks():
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
                    "content": "1\thi\n2\tthere",
                    "start_line": 1,
                    "end_line": 2,
                    "num_lines": 2,
                    "total_lines": 2,
                    "has_more": False,
                }
            ),
        },
        {"role": "assistant", "content": "内容如下：\n\n**hi**\n- there\n"},
    ]
    renderer, out = make_renderer()
    renderer.render_history(messages, prompt="❯ ")

    text = out.getvalue()
    assert "❯ 读取 a.txt\n" in text
    assert '● Read(file_path="/w/a.txt")\n' in text
    assert "  ⎿ 已读取 a.txt（第 1-2 行，共 2 行）\n" in text
    assert "● 内容如下：" in text
    assert "**" not in text
    assert "hi\n" in text
    assert "• there\n" in text
    assert "模型响应" not in text
    assert "\x1b[" not in text


def test_history_replay_uses_diff_fallback_and_omits_fabricated_timing():
    messages = [
        {"role": "user", "content": "改文件"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "Edit",
                        "arguments": json.dumps(
                            {
                                "file_path": "a.txt",
                                "old_string": "old",
                                "new_string": "new",
                            }
                        ),
                    },
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "c1",
            "content": json.dumps(
                {
                    "file_path": "a.txt",
                    "path": "a.txt",
                    "replaced": 1,
                    "replace_all": False,
                }
            ),
        },
        {"role": "assistant", "content": "已修改。"},
    ]
    renderer, out = make_renderer()
    renderer.render_history(messages, prompt="❯ ")

    text = out.getvalue()
    assert (
        '● Edit(file_path="a.txt", old_string="old", new_string="new")\n'
        in text
    )
    assert "  ⎿ 已修改 a.txt (+1 -1)\n" in text
    assert "    - old\n" in text
    assert "    + new\n" in text
    assert "(0.00s)" not in text
    assert "已创建" not in text


def test_history_replay_parses_failure_and_truncation():
    messages = [
        {"role": "user", "content": "写文件"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "Write",
                        "arguments": json.dumps(
                            {"file_path": "a.txt", "content": "x"}
                        ),
                    },
                },
                {
                    "id": "c2",
                    "type": "function",
                    "function": {
                        "name": "Read",
                        "arguments": json.dumps({"file_path": "/w/b.txt"}),
                    },
                },
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "c1",
            "content": "错误: 用户拒绝执行: 不要写",
        },
        {
            "role": "tool",
            "tool_call_id": "c2",
            "content": json.dumps(
                {
                    "file_path": "/w/b.txt",
                    "path": "b.txt",
                    "content": "1\tx",
                    "start_line": 1,
                    "end_line": 1,
                    "num_lines": 1,
                    "total_lines": 1,
                    "has_more": False,
                }
            )
            + "\n...[已截断]",
        },
        {"role": "assistant", "content": "结束"},
    ]
    renderer, out = make_renderer()
    renderer.render_history(messages, prompt="❯ ")
    text = out.getvalue()
    assert "  ⎿ ✗ 用户拒绝执行: 不要写\n" in text
    assert "  ⎿ 已读取 b.txt（第 1-1 行，共 1 行）（结果已截断）\n" in text


def test_history_replay_noop_when_not_interactive():
    renderer, out = make_renderer(interactive=False)
    renderer.render_history(
        [{"role": "user", "content": "hi"}],
        prompt="❯ ",
    )
    assert out.getvalue() == ""


def test_bash_tool_call_header_prefers_description_and_collapses_whitespace():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallStarted(
            "c1",
            "Bash",
            {
                "command": "pytest -q",
                "description": "  Run\n  tests\tnow  ",
            },
            True,
        )
    )
    assert out.getvalue() == "● Bash(Run tests now)\n"

    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallStarted(
            "c1",
            "Bash",
            {"command": "echo   a\n echo b"},
            True,
        )
    )
    assert out.getvalue() == "● Bash(echo a echo b)\n"

    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(ToolCallStarted("c1", "Bash", {}, True))
    assert out.getvalue() == "● Bash()\n"


def test_bash_long_description_is_truncated_in_header():
    renderer, out = make_renderer()
    renderer.start_turn()
    long_description = "描述" * 100
    renderer.on_event(
        ToolCallStarted(
            "c1",
            "Bash",
            {"command": "true", "description": long_description},
            True,
        )
    )
    text = out.getvalue().strip()
    assert text == "● Bash(" + long_description[:159] + "…)"
    assert 'command=' not in text


def test_bash_success_result_renders_output_details_and_truncation():
    output = "first line\n" + "\n".join(f"detail {i}" for i in range(7))
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="Bash",
            arguments={"command": "cmd", "description": "运行"},
            result=ToolResult.success(
                output,
                metadata={
                    "bash": {
                        "exit_code": 0,
                        "timed_out": False,
                        "truncated": True,
                        "return_code_interpretation": None,
                    }
                },
            ),
            approval="approved",
            duration_seconds=0.05,
        )
    )
    text = out.getvalue()
    assert "  ⎿ first line（结果已截断） (0.05s)\n" in text
    assert "    detail 0\n" in text
    assert "    detail 4\n" in text
    assert "    detail 5" not in text
    assert "    … +2 lines\n" in text


def test_bash_empty_output_uses_interpretation_or_default():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="Bash",
            arguments={"command": "test -f missing"},
            result=ToolResult.success(
                "(Bash completed with no output)",
                metadata={
                    "bash": {
                        "return_code_interpretation": "Condition is false",
                        "truncated": False,
                    }
                },
            ),
            approval="approved",
            duration_seconds=0.01,
        )
    )
    assert "  ⎿ Condition is false (0.01s)\n" in out.getvalue()

    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="Bash",
            arguments={"command": "true"},
            result=ToolResult.success("(Bash completed with no output)"),
            approval="approved",
            duration_seconds=0.01,
        )
    )
    assert "  ⎿ （无输出） (0.01s)\n" in out.getvalue()


def test_bash_failure_renders_multiline_error_and_truncation_marker():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="Bash",
            arguments={"command": "cmd"},
            result=ToolResult.failure(
                "Exit code 3\nout\nerr",
                metadata={"bash": {"truncated": True}},
            ),
            approval="approved",
            duration_seconds=0.02,
        )
    )
    text = out.getvalue()
    assert "  ⎿ ✗ Exit code 3（结果已截断） (0.02s)\n" in text
    assert "    out\n" in text
    assert "    err\n" in text

    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(
        ToolCallFinished(
            call_id="c1",
            name="Bash",
            arguments={"command": "cmd"},
            result=ToolResult.failure("Command timed out after 0.1s\npartial"),
            approval="approved",
            duration_seconds=0.10,
        )
    )
    text = out.getvalue()
    assert "  ⎿ ✗ Command timed out after 0.1s (0.10s)\n" in text
    assert "    partial\n" in text


def test_bash_history_replay_uses_description_and_saved_text():
    messages = [
        {"role": "user", "content": "跑命令"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "Bash",
                        "arguments": json.dumps(
                            {
                                "command": "echo hola",
                                "description": "打印问候",
                            }
                        ),
                    },
                },
                {
                    "id": "c2",
                    "type": "function",
                    "function": {
                        "name": "Bash",
                        "arguments": json.dumps({"command": "false"}),
                    },
                },
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "hola"},
        {
            "role": "tool",
            "tool_call_id": "c2",
            "content": "错误: Exit code 1\nbad",
        },
        {"role": "assistant", "content": "结束"},
    ]
    renderer, out = make_renderer()
    renderer.render_history(messages, prompt="❯ ")

    text = out.getvalue()
    assert "● Bash(打印问候)\n" in text
    assert "● Bash(false)\n" in text
    assert "  ⎿ hola\n" in text
    assert "  ⎿ ✗ Exit code 1\n" in text
    assert "    bad\n" in text
    assert "command=" not in text
    assert "(0.0" not in text


def test_shell_mode_renders_command_and_result_block():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.start_shell_command("ls -al")
    renderer.finish_shell_command(
        ToolResult.success(
            "total 180\nfile-a\nfile-b",
            metadata={"bash": {"exit_code": 0, "truncated": False}},
        )
    )
    text = out.getvalue()
    assert text.startswith("! ls -al\n")
    assert "  ⎿ total 180\n" in text
    assert "    file-a\n" in text
    assert "    file-b\n" in text
    assert "0.0" not in text

    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.start_shell_command("sh -c 'exit 3'")
    renderer.finish_shell_command(ToolResult.failure("Exit code 3\nbad"))
    text = out.getvalue()
    assert text.startswith("! sh -c 'exit 3'\n")
    assert "  ⎿ ✗ Exit code 3\n" in text
    assert "    bad\n" in text


def test_shell_context_history_replay_renders_read_only_block():
    messages = [
        {"role": "user", "content": "之前的问题"},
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
                "<bash-input>false</bash-input>\n"
                "<bash-stdout></bash-stdout>"
                "<bash-stderr>Exit code 1</bash-stderr>"
            ),
        },
        {"role": "assistant", "content": "命令失败"},
    ]
    renderer, out = make_renderer()
    renderer.render_history(messages, prompt="❯ ")

    text = out.getvalue()
    assert "❯ 之前的问题\n" in text
    assert "! pwd\n  ⎿ /tmp/ws\n" in text
    assert "! false\n  ⎿ ✗ Exit code 1\n" in text
    assert "<bash-input>" not in text
    assert "(0.0" not in text


def test_shell_block_above_the_fold_wrapping_and_four_line_rule():
    from helloagent.cli.renderer import format_shell_block

    lines = [f"line-{i}" for i in range(10)]
    folded = format_shell_block(
        ToolResult.success("\n".join(lines)),
        expanded=False,
        columns=80,
        color=False,
    )
    assert folded[0] == "  ⎿ line-0"
    assert folded[1] == "    line-1"
    assert folded[2] == "    line-2"
    assert folded[3] == "    … +7 lines (ctrl+o to expand)"
    assert len(folded) == 4

    four_lines = format_shell_block(
        ToolResult.success("a\nb\nc\nd"),
        expanded=False,
        columns=80,
        color=False,
    )
    assert four_lines == [
        "  ⎿ a",
        "    b",
        "    c",
        "    d",
    ]

    wrapped = format_shell_block(
        ToolResult.success("x" * 30),
        expanded=False,
        columns=25,
        color=False,
    )
    assert wrapped == ["  ⎿ " + "x" * 15, "    " + "x" * 15]

    expanded = format_shell_block(
        ToolResult.success("\n".join(lines)),
        expanded=True,
        columns=80,
        color=False,
    )
    assert len(expanded) == 10
    assert expanded[-1] == "    line-9"
    assert all("ctrl+o to expand" not in line for line in expanded)


def test_interactive_shell_and_model_blocks_use_blank_line_spacing():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.start_shell_command("pwd")
    renderer.finish_shell_command(ToolResult.success("/tmp"))
    renderer.on_event(ModelRequestStarted(1, 2))
    renderer.on_event(TextDelta("answer\n"))
    renderer.on_event(ModelRequestFinished(1, 0.5, False))
    renderer.finish_turn("answer\n")

    text = out.getvalue()
    assert text.startswith(
        "! pwd\n"
        "  ⎿ /tmp\n\n"
        "  Thought for 1s (ctrl+o to expand)\n\n"
        "● answer\n\n"
    )
    assert text.count("Thought for") == 1
    assert re.search(
        r"✻ Sautéed for \d+[a-z]*(?: \d+[a-z]+)* · done "
        r"\d{1,2}:\d{2} (?:AM|PM)\n\n$",
        text,
    )


def test_interactive_tool_blocks_use_blank_line_spacing():
    renderer, out = make_renderer()
    renderer.start_turn()
    renderer.on_event(ModelRequestStarted(1, 2))
    renderer.on_event(ModelRequestFinished(1, 0.2, True))
    renderer.on_event(
        ToolCallStarted(
            "c1", "Bash", {"command": "pwd"}, True
        )
    )
    renderer.on_event(
        ToolCallFinished(
            "c1",
            "Bash",
            {"command": "pwd"},
            ToolResult.success("/tmp"),
            "approved",
            0.10,
        )
    )
    renderer.on_event(
        ToolCallStarted(
            "c2", "Bash", {"command": "ls"}, True
        )
    )
    renderer.on_event(
        ToolCallFinished(
            "c2",
            "Bash",
            {"command": "ls"},
            ToolResult.success("a.txt"),
            "approved",
            0.10,
        )
    )
    renderer.on_event(ModelRequestStarted(2, 4))
    renderer.on_event(TextDelta("done\n"))
    renderer.on_event(ModelRequestFinished(2, 0.3, False))
    renderer.finish_turn("done\n")

    text = out.getvalue()
    assert (
        "  Thought for 1s (ctrl+o to expand)\n\n"
        "● Bash(pwd)\n"
        "  ⎿ /tmp (0.10s)\n\n"
        "● Bash(ls)\n"
        "  ⎿ a.txt (0.10s)\n\n"
        "  Thought for 1s (ctrl+o to expand)\n\n"
        "● done\n\n"
    ) in text
    assert text.count("✻ Sautéed") == 1
    assert re.search(
        r"✻ Sautéed for \d+[a-z]*(?: \d+[a-z]+)* · done "
        r"\d{1,2}:\d{2} (?:AM|PM)\n\n$",
        text,
    )


def test_interactive_history_replay_uses_block_spacing_without_status():
    renderer, out = make_renderer()
    messages = [
        {"role": "user", "content": "hi"},
        {
            "role": "assistant",
            "content": "hello",
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "Bash",
                        "arguments": '{"command":"pwd"}',
                    },
                }
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "/tmp"},
        {
            "role": "user",
            "content": (
                "<bash-input>pwd</bash-input>\n"
                "<bash-stdout>/tmp</bash-stdout>"
                "<bash-stderr></bash-stderr>"
            ),
        },
        {"role": "assistant", "content": "done"},
    ]

    renderer.render_history(messages, prompt="❯ ")

    assert out.getvalue() == (
        "❯ hi\n\n"
        "● hello\n\n"
        "● Bash(pwd)\n"
        "  ⎿ /tmp\n\n"
        "! pwd\n"
        "  ⎿ /tmp\n\n"
        "● done\n\n"
    )
    assert "Thought for" not in out.getvalue()
    assert "Sautéed" not in out.getvalue()


def test_turn_status_verb_cycles_per_turn():
    renderer, out = make_renderer()
    for prompt in ("first", "second"):
        renderer.start_turn()
        renderer.on_event(ModelRequestStarted(1, 2))
        renderer.on_event(TextDelta(f"{prompt}\n"))
        renderer.on_event(ModelRequestFinished(1, 0.1, False))
        renderer.finish_turn(f"{prompt}\n")

    text = out.getvalue()
    assert re.search(r"✻ Sautéed for .* · done .*", text)
    assert re.search(r"✻ Baked for .* · done .*", text)


def test_history_replay_write_without_metadata_uses_written_action():
    messages = [
        {"role": "user", "content": "写文件"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "Write",
                        "arguments": json.dumps(
                            {"file_path": "a.txt", "content": "new"}
                        ),
                    },
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "c1",
            "content": json.dumps(
                {
                    "file_path": "a.txt",
                    "path": "a.txt",
                    "type": "create",
                    "bytes": 3,
                }
            ),
        },
        {"role": "assistant", "content": "完成"},
    ]
    renderer, out = make_renderer()
    renderer.render_history(messages, prompt="❯ ")
    text = out.getvalue()
    assert '● Write(file_path="a.txt", content="new")\n' in text
    assert "  ⎿ 已写入 a.txt (+1 -0)\n" in text
    assert "    + new\n" in text
