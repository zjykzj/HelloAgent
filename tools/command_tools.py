"""Bash 命令工具：参数校验、执行结果映射与启动注册。"""
from __future__ import annotations

import math
import unicodedata
from pathlib import Path
from typing import Mapping

from tools.command_runner import (
    DEFAULT_COMMAND_TIMEOUT_MS,
    DEFAULT_MAX_OUTPUT_CHARS,
    MAX_COMMAND_TIMEOUT_MS,
    CommandRunner,
    CommandStartError,
    render_command_output,
)
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

EMPTY_OUTPUT_PLACEHOLDER = "(Bash completed with no output)"
TIMEOUT_ERROR_PREFIX = "Command timed out after"

BASH_SPEC = ToolSpec(
    name="Bash",
    description=(
        "通过系统 shell 非交互执行本地命令，例如运行测试、git 或构建命令。"
        "命令在新的非交互 shell 中执行，工作目录在命令之间保留；"
        "读取、搜索或编辑工作区文件时优先使用专用文件工具。"
        "执行前会请求用户确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "要执行的命令",
            },
            "timeout": {
                "type": "number",
                "description": (
                    "可选超时毫秒数（前台命令最大 "
                    f"{MAX_COMMAND_TIMEOUT_MS}）"
                ),
            },
            "description": {
                "type": "string",
                "description": (
                    "清晰简洁的主动语态操作描述，用于展示与确认摘要，"
                    "不改变命令执行"
                ),
            },
        },
        "required": ["command"],
    },
    requires_approval=True,
)


def command_tool(runner: CommandRunner):
    """构造绑定到执行器的 Bash 工具函数。"""

    def bash(
        command: str,
        timeout: int | float | None = None,
        description: str | None = None,
    ) -> ToolResult:
        if not isinstance(command, str):
            return ToolResult.failure("参数错误: command 必须是字符串")
        if _has_hidden_control_char(command):
            return ToolResult.failure(
                "参数错误: command 包含不可见控制字符"
            )
        if timeout is not None:
            if (
                isinstance(timeout, bool)
                or not isinstance(timeout, (int, float))
                or not math.isfinite(timeout)
                or timeout <= 0
            ):
                return ToolResult.failure(
                    "参数错误: timeout 必须是正整数（毫秒）"
                )
        if description is not None and not isinstance(description, str):
            return ToolResult.failure(
                "参数错误: description 必须是字符串"
            )

        try:
            result = runner.run(command, timeout_ms=timeout)
        except CommandStartError as exc:
            return ToolResult.failure(f"命令启动失败: {exc}")

        output, _ = render_command_output(
            result.stdout,
            result.stderr,
            max_output_chars=runner.max_output_chars,
        )
        metadata = {
            "bash": {
                "description": description if description is not None else "",
                "exit_code": result.exit_code,
                "timed_out": result.timed_out,
                "truncated": result.truncated,
                "timeout_ms": result.timeout_ms,
                "timeout_clamped": result.timeout_clamped,
                "return_code_interpretation": (
                    result.return_code_interpretation
                ),
            }
        }

        if result.timed_out:
            header = (
                f"{TIMEOUT_ERROR_PREFIX} "
                f"{_format_seconds(result.timeout_ms)}s"
            )
            error = f"{header}\n{output}" if output else header
            return ToolResult.failure(error, metadata=metadata)

        if result.exit_code == 0 or result.return_code_interpretation is not None:
            data = output if output else EMPTY_OUTPUT_PLACEHOLDER
            return ToolResult.success(data, metadata=metadata)

        if result.exit_code is None:
            return ToolResult.failure(
                "命令执行失败: 未获取退出码", metadata=metadata
            )
        header = f"Exit code {result.exit_code}"
        error = f"{header}\n{output}" if output else header
        return ToolResult.failure(error, metadata=metadata)

    return bash


def register_command_tools(
    workspace_root: Path,
    *,
    env: Mapping[str, str] | None = None,
    shell: str | None = None,
    default_timeout_ms: int = DEFAULT_COMMAND_TIMEOUT_MS,
    max_timeout_ms: int = MAX_COMMAND_TIMEOUT_MS,
    max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
) -> None:
    """在启动时按固定工作区、环境与执行策略注册 Bash 工具。"""
    runner = CommandRunner(
        workspace_root,
        env=env,
        shell=shell,
        default_timeout_ms=default_timeout_ms,
        max_timeout_ms=max_timeout_ms,
        max_output_chars=max_output_chars,
    )
    register(BASH_SPEC, command_tool(runner))


def _has_hidden_control_char(text: str) -> bool:
    for char in text:
        if char in {"\n", "\r", "\t"}:
            continue
        if unicodedata.category(char) == "Cc":
            return True
    return False


def _format_seconds(timeout_ms: int | float) -> str:
    seconds = float(timeout_ms) / 1000.0
    text = f"{seconds:.6f}".rstrip("0").rstrip(".")
    return text or "0"
