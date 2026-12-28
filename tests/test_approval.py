"""权限与审批单测：确认请求构造、默认拒绝与确认器接口。"""
import pytest

from helloagent.approval import (
    ApprovalDecision,
    ApprovalRequest,
    build_approval_request,
    request_approval,
)


class ScriptedApprover:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def approve(self, request: ApprovalRequest) -> ApprovalDecision:
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def test_build_request_summary_and_resolved_target(tmp_path):
    request = build_approval_request(
        "Write",
        {"file_path": "notes/todo.md", "content": "x"},
        workspace_root=tmp_path,
    )
    assert request.tool_name == "Write"
    assert request.summary == "创建或覆盖文件"
    assert request.target_path == str((tmp_path / "notes" / "todo.md").resolve())
    assert request.arguments == {"file_path": "notes/todo.md", "content": "x"}
    assert request.command == ""


def test_build_request_bash_uses_full_command_and_description_summary():
    command = "echo first\n\n" + "x" * 5000 + "\necho last"
    request = build_approval_request(
        "Bash",
        {
            "command": command,
            "description": "  运行 命令  ",
            "timeout": 1500,
        },
    )
    assert request.tool_name == "Bash"
    assert request.summary == "运行 命令"
    assert request.command == command
    assert request.target_path == ""
    assert request.preview == ""
    assert request.arguments == {
        "command": command,
        "description": "  运行 命令  ",
        "timeout": 1500,
    }


def test_build_request_bash_default_summary_and_invalid_shapes():
    assert build_approval_request("Bash", {"command": "ls"}).summary == "执行命令"
    assert (
        build_approval_request(
            "Bash", {"command": "ls", "description": "   "}
        ).summary
        == "执行命令"
    )
    assert (
        build_approval_request(
            "Bash", {"command": "ls", "description": 123}
        ).summary
        == "执行命令"
    )
    missing = build_approval_request("Bash", {})
    assert missing.command == ""
    assert missing.summary == "执行命令"
    non_string = build_approval_request("Bash", {"command": ["ls"]})
    assert non_string.command == ""


def test_request_approval_forwards_untruncated_bash_command():
    command = "echo line1\n" + "y" * 4000
    approver = ScriptedApprover([ApprovalDecision.allow()])
    decision = request_approval(
        "Bash",
        {"command": command, "description": "长命令"},
        approver=approver,
    )
    assert decision.allowed is True
    assert len(approver.requests) == 1
    assert approver.requests[0].command == command
    assert approver.requests[0].summary == "长命令"


def test_build_request_edit_summary_and_other_fallback(tmp_path):
    edit = build_approval_request(
        "Edit", {"file_path": "a.txt", "old_string": "a", "new_string": "b"}
    )
    assert edit.summary == "替换文件中的文本"
    assert edit.target_path == "a.txt"
    other = build_approval_request("custom", {})
    assert other.summary == "调用工具 custom"
    assert other.target_path == ""
    assert other.arguments == {}


def test_build_request_copies_arguments():
    arguments = {"file_path": "a.txt", "content": "x"}
    request = build_approval_request("Write", arguments)
    assert request.arguments is not arguments


def test_build_request_preview_for_write_and_edit():
    write = build_approval_request(
        "Write", {"file_path": "a.txt", "content": "hello"}
    )
    assert write.preview == "内容: hello"

    empty = build_approval_request(
        "Write", {"file_path": "a.txt", "content": ""}
    )
    assert empty.preview == "内容: （空）"

    edit = build_approval_request(
        "Edit", {"file_path": "a.txt", "old_string": "old", "new_string": "new"}
    )
    assert edit.preview == "替换前: old\n替换后: new"

    other = build_approval_request("custom", {"content": "x"})
    assert other.preview == ""


def test_build_request_preview_truncates_long_values():
    long_text = "x" * 200
    request = build_approval_request(
        "Write", {"file_path": "a.txt", "content": long_text}
    )
    assert request.preview == "内容: " + "x" * 160 + "…"

    edit = build_approval_request(
        "Edit",
        {"file_path": "a.txt", "old_string": long_text, "new_string": ""},
    )
    assert edit.preview == "替换前: " + "x" * 160 + "…\n替换后: （空）"


def test_deny_feedback_is_preserved():
    approver = ScriptedApprover(
        [ApprovalDecision.deny("用户拒绝执行", feedback="请改用其他文件")]
    )
    decision = request_approval(
        "Edit", {"file_path": "a.txt"}, approver=approver
    )
    assert decision.allowed is False
    assert decision.reason == "用户拒绝执行"
    assert decision.feedback == "请改用其他文件"


def test_no_approver_defaults_to_deny():
    decision = request_approval("Write", {"file_path": "a.txt"}, approver=None)
    assert decision.allowed is False
    assert decision.reason == "未提供确认器"


def test_allow_decision_and_request_received(tmp_path):
    approver = ScriptedApprover([ApprovalDecision.allow()])
    decision = request_approval(
        "Write",
        {"file_path": "a.txt", "content": "hi"},
        approver=approver,
        workspace_root=tmp_path,
    )
    assert decision.allowed is True
    assert len(approver.requests) == 1
    request = approver.requests[0]
    assert request.tool_name == "Write"
    assert request.target_path == str((tmp_path / "a.txt").resolve())


def test_deny_decision_preserves_reason():
    approver = ScriptedApprover([ApprovalDecision.deny("用户拒绝执行")])
    decision = request_approval(
        "Edit", {"file_path": "a.txt"}, approver=approver
    )
    assert decision.allowed is False
    assert decision.reason == "用户拒绝执行"


@pytest.mark.parametrize(
    ("raised", "reason"),
    [
        (EOFError(), "用户中止确认"),
        (KeyboardInterrupt(), "用户中止确认"),
        (RuntimeError("boom"), "确认失败"),
    ],
)
def test_approver_exception_defaults_to_deny(raised, reason):
    approver = ScriptedApprover([raised])
    decision = request_approval(
        "Write", {"file_path": "a.txt"}, approver=approver
    )
    assert decision.allowed is False
    assert decision.reason == reason


def test_invalid_approver_result_defaults_to_deny():
    approver = ScriptedApprover([True])
    decision = request_approval(
        "Write", {"file_path": "a.txt"}, approver=approver
    )
    assert decision.allowed is False
    assert decision.reason == "确认结果无效"


def test_non_boolean_allowed_defaults_to_deny():
    approver = ScriptedApprover([ApprovalDecision(allowed=1)])  # type: ignore[arg-type]
    decision = request_approval(
        "Write", {"file_path": "a.txt"}, approver=approver
    )
    assert decision.allowed is False


def test_each_call_is_confirmed_independently():
    approver = ScriptedApprover(
        [ApprovalDecision.allow(), ApprovalDecision.deny("n")]
    )
    first = request_approval(
        "Write", {"file_path": "a.txt"}, approver=approver
    )
    second = request_approval(
        "Write", {"file_path": "b.txt"}, approver=approver
    )
    assert first.allowed is True
    assert second.allowed is False
    assert len(approver.requests) == 2
