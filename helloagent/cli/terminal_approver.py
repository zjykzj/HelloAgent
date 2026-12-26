"""终端确认器：展示确认请求并收集使用者决定。"""
from __future__ import annotations

import sys
from typing import Callable, TextIO

from helloagent.approval import ApprovalDecision, ApprovalRequest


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
        if request.target_path:
            lines.append(f"目标: {request.target_path}")
        prompt = "允许执行？[y/N] "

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

        if isinstance(answer, str) and answer.strip().lower() in {"y", "yes"}:
            return ApprovalDecision.allow()
        return ApprovalDecision.deny("用户拒绝执行")
