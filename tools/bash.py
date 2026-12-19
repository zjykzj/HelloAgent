"""Bash 工具:在当前工作目录执行 shell 命令。"""
import subprocess

from tools._util import truncate
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

MAX_TIMEOUT = 120

TOOL = ToolSpec(
    name="Bash",
    description="在当前工作目录执行 shell 命令,返回退出码、标准输出和标准错误。适合运行测试、查看状态或执行命令行工具。",
    parameters={
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "要执行的 shell 命令"},
            "timeout": {
                "type": "number",
                "description": "超时秒数,默认 30,最大 120",
            },
        },
        "required": ["command"],
    },
    read_only=False,
)


def bash(command: str, timeout: float = 30) -> ToolResult:
    """执行命令并捕获输出。"""
    try:
        timeout_value = min(max(float(timeout), 0.1), MAX_TIMEOUT)
    except (TypeError, ValueError):
        return ToolResult.failure("参数错误: timeout 必须是数字")
    try:
        proc = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout_value,
        )
    except subprocess.TimeoutExpired:
        return ToolResult.failure(f"命令执行超时({timeout_value:g} 秒)")
    except Exception as exc:
        return ToolResult.failure(f"命令执行失败: {exc}")

    stdout, out_truncated = truncate(proc.stdout or "")
    stderr, err_truncated = truncate(proc.stderr or "")
    return ToolResult.success(
        {
            "exit_code": proc.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "truncated": out_truncated or err_truncated,
        }
    )


register(TOOL, bash)
