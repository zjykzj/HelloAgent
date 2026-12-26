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
        "write_file",
        {"path": "notes/todo.md", "content": "x"},
        workspace_root=tmp_path,
    )
    assert request.tool_name == "write_file"
    assert request.summary == "创建或覆盖文件"
    assert request.target_path == str((tmp_path / "notes" / "todo.md").resolve())
    assert request.arguments == {"path": "notes/todo.md", "content": "x"}


def test_build_request_edit_summary_and_other_fallback(tmp_path):
    edit = build_approval_request(
        "edit_file", {"path": "a.txt", "old_text": "a", "new_text": "b"}
    )
    assert edit.summary == "替换文件中的文本"
    assert edit.target_path == "a.txt"
    other = build_approval_request("custom", {})
    assert other.summary == "调用工具 custom"
    assert other.target_path == ""
    assert other.arguments == {}


def test_build_request_copies_arguments():
    arguments = {"path": "a.txt", "content": "x"}
    request = build_approval_request("write_file", arguments)
    assert request.arguments is not arguments


def test_no_approver_defaults_to_deny():
    decision = request_approval("write_file", {"path": "a.txt"}, approver=None)
    assert decision.allowed is False
    assert decision.reason == "未提供确认器"


def test_allow_decision_and_request_received(tmp_path):
    approver = ScriptedApprover([ApprovalDecision.allow()])
    decision = request_approval(
        "write_file",
        {"path": "a.txt", "content": "hi"},
        approver=approver,
        workspace_root=tmp_path,
    )
    assert decision.allowed is True
    assert len(approver.requests) == 1
    request = approver.requests[0]
    assert request.tool_name == "write_file"
    assert request.target_path == str((tmp_path / "a.txt").resolve())


def test_deny_decision_preserves_reason():
    approver = ScriptedApprover([ApprovalDecision.deny("用户拒绝执行")])
    decision = request_approval(
        "edit_file", {"path": "a.txt"}, approver=approver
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
        "write_file", {"path": "a.txt"}, approver=approver
    )
    assert decision.allowed is False
    assert decision.reason == reason


def test_invalid_approver_result_defaults_to_deny():
    approver = ScriptedApprover([True])
    decision = request_approval(
        "write_file", {"path": "a.txt"}, approver=approver
    )
    assert decision.allowed is False
    assert decision.reason == "确认结果无效"


def test_non_boolean_allowed_defaults_to_deny():
    approver = ScriptedApprover([ApprovalDecision(allowed=1)])  # type: ignore[arg-type]
    decision = request_approval(
        "write_file", {"path": "a.txt"}, approver=approver
    )
    assert decision.allowed is False


def test_each_call_is_confirmed_independently():
    approver = ScriptedApprover(
        [ApprovalDecision.allow(), ApprovalDecision.deny("n")]
    )
    first = request_approval(
        "write_file", {"path": "a.txt"}, approver=approver
    )
    second = request_approval(
        "write_file", {"path": "b.txt"}, approver=approver
    )
    assert first.allowed is True
    assert second.allowed is False
    assert len(approver.requests) == 2
