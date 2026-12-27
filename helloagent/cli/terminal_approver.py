"""终端确认器：展示确认请求并收集使用者决定。"""
from __future__ import annotations

import sys
from typing import Callable, TextIO

from helloagent.approval import ApprovalDecision, ApprovalRequest
from helloagent.cli.terminal_style import CONFIRM_COLOR, style

MAX_DENIAL_FEEDBACK_CHARS = 200


def _denial_feedback(answer: str) -> str:
    text = answer.strip()
    lowered = text.lower()
    for prefix in ("no", "n"):
        if lowered == prefix:
            return ""
        if lowered.startswith(prefix):
            rest = text[len(prefix) :]
            if rest[:1] in {" ", ":", "："}:
                feedback = rest.lstrip(" :：").strip()
                return feedback[:MAX_DENIAL_FEEDBACK_CHARS]
            return ""
    return ""


class TerminalApprover:
    """在终端逐次询问是否允许执行一个工具调用。"""

    def __init__(
        self,
        *,
        input_fn: Callable[[], str] | None = None,
        output: TextIO | None = None,
    ) -> None:
        self._input_fn = input_fn
        self._output = output

    def approve(self, request: ApprovalRequest) -> ApprovalDecision:
        out = sys.stdout if self._output is None else self._output
        lines = [f"将执行: {request.tool_name}", f"操作: {request.summary}"]
        if request.tool_name == "Bash":
            lines.append("命令:")
            if request.command == "":
                lines.append("  （空）")
            else:
                lines.extend(
                    f"  {line}" for line in request.command.split("\n")
                )
        else:
            if request.target_path:
                lines.append(f"目标: {request.target_path}")
            if request.preview:
                lines.append("预览:")
                lines.extend(
                    f"  {line}" for line in request.preview.splitlines()
                )
        prompt = style(
            "允许执行？[y/N]（拒绝可输入 n <原因>） ",
            CONFIRM_COLOR,
            out,
        )

        try:
            if self._input_fn is None and self._output is None:
                out.write("\n".join(lines) + "\n")
                out.flush()
                answer = input(prompt)
            else:
                out.write("\n".join(lines) + "\n" + prompt)
                out.flush()
                answer = input() if self._input_fn is None else self._input_fn()
        except (EOFError, KeyboardInterrupt):
            out.write("\n")
            out.flush()
            return ApprovalDecision.deny("用户中止确认")

        text = answer.strip() if isinstance(answer, str) else ""
        if text.lower() in {"y", "yes"}:
            return ApprovalDecision.allow()
        feedback = _denial_feedback(text) if isinstance(answer, str) else ""
        return ApprovalDecision.deny("用户拒绝执行", feedback=feedback)
