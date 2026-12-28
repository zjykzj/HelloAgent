"""Bash 工具与网关接入单测：schema、参数校验、结果映射与 metadata。"""
from __future__ import annotations

import os

import pytest

from tools.command_tools import (
    EMPTY_OUTPUT_PLACEHOLDER,
    register_command_tools,
)
from tools.command_runner import DEFAULT_MAX_OUTPUT_CHARS
from tools.registry import call, requires_approval, schemas
from tools.spec import MAX_RESULT_CHARS


ENV = dict(os.environ)


def register(tmp_path, **kwargs):
    kwargs.setdefault("env", ENV)
    register_command_tools(tmp_path, **kwargs)


def test_bash_schema_and_approval_metadata(tmp_path):
    register(tmp_path)
    schema = next(
        s for s in schemas() if s["function"]["name"] == "Bash"
    )
    function = schema["function"]
    assert function["parameters"]["required"] == ["command"]
    assert set(function["parameters"]["properties"]) == {
        "command",
        "timeout",
        "description",
    }
    assert function["parameters"]["properties"]["command"]["type"] == "string"
    assert function["parameters"]["properties"]["timeout"]["type"] == "number"
    assert (
        function["parameters"]["properties"]["description"]["type"] == "string"
    )
    assert "run_in_background" not in function["parameters"]["properties"]
    assert (
        "dangerouslyDisableSandbox"
        not in function["parameters"]["properties"]
    )
    assert "requires_approval" not in function
    assert requires_approval("Bash") is True
    assert MAX_RESULT_CHARS == 30000
    assert DEFAULT_MAX_OUTPUT_CHARS == 30000


def test_duplicate_registration_rejected(tmp_path):
    register(tmp_path)
    with pytest.raises(ValueError, match="工具名重复"):
        register(tmp_path)


def test_parameter_validation(tmp_path):
    register(tmp_path)

    missing = call("Bash", {})
    assert not missing.ok and missing.error.startswith("参数错误:")

    extra = call("Bash", {"command": "true", "cwd": "/tmp"})
    assert not extra.ok and extra.error.startswith("参数错误:")

    bad_command = call("Bash", {"command": 123})
    assert not bad_command.ok
    assert bad_command.error == "参数错误: command 必须是字符串"

    hidden = call("Bash", {"command": "echo \x1b[31mred"})
    assert not hidden.ok
    assert hidden.error == "参数错误: command 包含不可见控制字符"

    for value in (0, -5, True, False, "100", float("nan"), float("inf")):
        bad_timeout = call("Bash", {"command": "true", "timeout": value})
        assert not bad_timeout.ok
        assert (
            bad_timeout.error
            == "参数错误: timeout 必须是正整数（毫秒）"
        )

    bad_description = call("Bash", {"command": "true", "description": 1})
    assert not bad_description.ok
    assert bad_description.error == "参数错误: description 必须是字符串"


def test_empty_command_and_multiline_command_allowed(tmp_path):
    register(tmp_path)

    empty = call("Bash", {"command": ""})
    assert empty.ok
    assert empty.data == EMPTY_OUTPUT_PLACEHOLDER

    multiline = call("Bash", {"command": "echo first\necho second"})
    assert multiline.ok
    assert multiline.data == "first\nsecond"


def test_success_result_text_and_metadata(tmp_path):
    register(tmp_path)

    result = call(
        "Bash",
        {
            "command": "echo hello",
            "description": "打印问候",
            "timeout": 1500,
        },
    )

    assert result.ok
    assert result.data == "hello"
    assert result.truncated is False
    assert result.metadata == {
        "bash": {
            "description": "打印问候",
            "exit_code": 0,
            "timed_out": False,
            "truncated": False,
            "timeout_ms": 1500,
            "timeout_clamped": False,
            "return_code_interpretation": None,
        }
    }

    empty = call("Bash", {"command": "true"})
    assert empty.ok
    assert empty.data == EMPTY_OUTPUT_PLACEHOLDER
    assert empty.metadata["bash"]["description"] == ""


def test_timeout_clamping_and_error_text(tmp_path):
    register(
        tmp_path,
        default_timeout_ms=60,
        max_timeout_ms=120,
        max_output_chars=300,
    )

    result = call(
        "Bash",
        {
            "command": "printf 'before\\n'; sleep 5",
            "timeout": 5000,
            "description": "等待",
        },
    )

    assert not result.ok
    assert result.error == "Command timed out after 0.12s\nbefore"
    meta = result.metadata["bash"]
    assert meta["timed_out"] is True
    assert meta["exit_code"] is None
    assert meta["timeout_ms"] == 120
    assert meta["timeout_clamped"] is True
    assert meta["return_code_interpretation"] is None


def test_timeout_uses_requested_seconds_format(tmp_path):
    register(tmp_path, default_timeout_ms=1000, max_timeout_ms=1000)

    result = call(
        "Bash",
        {"command": "sleep 5", "timeout": 150},
    )

    assert not result.ok
    assert result.error == "Command timed out after 0.15s"
    assert result.metadata["bash"]["timeout_ms"] == 150
    assert result.metadata["bash"]["timeout_clamped"] is False


def test_nonzero_exit_is_failure_with_merged_output(tmp_path):
    register(tmp_path)

    result = call(
        "Bash",
        {"command": "echo out; echo err >&2; exit 3"},
    )

    assert not result.ok
    assert result.error == "Exit code 3\nout\nerr"
    meta = result.metadata["bash"]
    assert meta["exit_code"] == 3
    assert meta["timed_out"] is False
    assert meta["return_code_interpretation"] is None

    no_output = call("Bash", {"command": "sh -c 'exit 4'"})
    assert not no_output.ok
    assert no_output.error == "Exit code 4"


def test_special_exit_one_is_success_with_interpretation(tmp_path):
    register(tmp_path)

    result = call("Bash", {"command": "test -f missing-file"})

    assert result.ok
    assert result.data == EMPTY_OUTPUT_PLACEHOLDER
    meta = result.metadata["bash"]
    assert meta["exit_code"] == 1
    assert meta["timed_out"] is False
    assert meta["return_code_interpretation"] == "Condition is false"

    first = tmp_path / "a.txt"
    second = tmp_path / "b.txt"
    first.write_text("one\n", encoding="utf-8")
    second.write_text("two\n", encoding="utf-8")
    diff = call("Bash", {"command": "diff a.txt b.txt"})
    assert diff.ok
    assert "one" in diff.data and "two" in diff.data
    assert diff.metadata["bash"]["return_code_interpretation"] == "Files differ"


def test_output_truncation_is_tool_metadata_not_gateway_flag(tmp_path):
    register(tmp_path, max_output_chars=100)

    result = call(
        "Bash",
        {"command": "seq 1 100"},
    )

    assert result.ok
    assert isinstance(result.data, str)
    assert len(result.data) <= 100
    assert "\n\n... [" in result.data
    assert " lines truncated] ..." in result.data
    assert result.truncated is False
    assert result.metadata["bash"]["truncated"] is True


def test_cwd_persists_between_tool_calls(tmp_path):
    (tmp_path / "sub").mkdir()
    register(tmp_path)

    first = call("Bash", {"command": "cd sub"})
    assert first.ok
    second = call("Bash", {"command": "pwd"})
    assert second.ok
    assert second.data == str((tmp_path / "sub").resolve())

    outside = call("Bash", {"command": "cd ../.. && pwd"})
    assert outside.ok
    assert outside.data.endswith(
        f"Shell cwd was reset to {tmp_path.resolve()}"
    )


def test_command_start_failure_returns_tool_failure(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    register(root)
    root.rmdir()

    result = call("Bash", {"command": "echo hi"})

    assert not result.ok
    assert result.error.startswith("命令启动失败:")


def test_register_uses_environment_timeout_and_output_overrides(tmp_path):
    env = {
        "PATH": os.environ.get("PATH", ""),
        "BASH_DEFAULT_TIMEOUT_MS": "1000",
        "BASH_MAX_TIMEOUT_MS": "2000",
        "BASH_MAX_OUTPUT_LENGTH": "50",
    }
    register(tmp_path, env=env)

    result = call(
        "Bash",
        {"command": "seq 1 100", "timeout": 999999},
    )

    assert result.ok
    assert len(result.data) <= 50
    assert result.metadata["bash"]["truncated"] is True
    assert result.metadata["bash"]["timeout_ms"] == 2000
    assert result.metadata["bash"]["timeout_clamped"] is True
