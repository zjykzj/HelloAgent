"""任务编排层：Agent 循环、完整历史、上下文视图、确认步骤、护栏与失败回滚。"""
from __future__ import annotations

import copy
import json
import platform
import time
from dataclasses import replace
from pathlib import Path
from typing import Protocol, Sequence

from helloagent.approval import Approver, request_approval
from helloagent.context import (
    ContextBreakdown,
    ContextManager,
    ContextUsage,
    DEFAULT_CONTEXT_TOKENS,
)
from helloagent.events import (
    AgentEvent,
    EventCallback,
    ModelRequestFinished,
    ModelRequestStarted,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
)
from helloagent.llm import ModelReply
from helloagent.session import CompactionState, validate_messages
from helloagent.types import (
    AgentResponse,
    ToolCallRecord,
    format_shell_context,
)
from tools.registry import call, requires_approval, schemas
from tools.spec import TRUNCATE_MARKER, ToolResult


class LLMBackend(Protocol):
    """Agent 需要的最小模型接口。"""

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelReply: ...


class AgentError(Exception):
    """编排层异常（如达到最大轮数）。"""


BASE_SYSTEM_PROMPT = """你是 HelloAgent，一个运行在命令行里的助手。

当前工作区: {workspace_root}
操作系统: {platform}

行为规则:
1. 列出、读取或搜索工作区文件时优先使用 list_files、read_file 或 search_text 工具，不要用 shell 命令替代；创建、覆盖或修改文件时使用 write_file 或 edit_file。
2. 需要运行测试、git、构建或其他本地命令时使用 Bash 工具；读取、搜索、编辑文件时优先使用专用文件工具。Bash 拥有当前用户的权限，不是沙箱，也不会自动撤销命令产生的副作用；不要执行未经用户授权的越权或破坏性操作。
3. Bash 的工作目录在命令之间保留（初始为工作区根目录，离开工作区会被重置）；shell 状态（变量、别名、函数）不会跨命令保留；每条命令都是非交互的，不提供 TTY，不要请求需要人工输入或长期驻留的命令。
4. 调用 Bash 时提供简洁的 description（用主动语态描述做什么），命令保持聚焦以减少输出；可选 timeout 为毫秒数（默认 120000，最大 600000）。
5. 每次模型调用 Bash 执行前程序会请求用户确认，模型不能假定会被允许；确认可以读取工作区里的文件，但命令拥有当前用户权限且不是沙箱。
6. 用户可能用 ! 直接运行本地命令；这类命令与输出会以 <bash-input>、<bash-stdout>、<bash-stderr> 标签出现在用户消息中，表示用户已亲自执行，不需要你再次确认或重复执行，可据此继续协助。
7. 统计文本中的单词数量时使用 count_words 工具。
8. 工具返回错误时，向用户解释原因并尝试换一种做法。
9. 回答简洁，使用中文。"""


def build_system_prompt(workspace_root: Path | None = None) -> str:
    """构造默认系统提示词。"""
    working_dir = (
        Path.cwd().resolve()
        if workspace_root is None
        else Path(workspace_root).resolve()
    )
    return BASE_SYSTEM_PROMPT.format(
        workspace_root=working_dir, platform=platform.system()
    )


class Agent:
    """维护完整历史并驱动模型、确认与工具的循环。"""

    def __init__(
        self,
        llm: LLMBackend,
        *,
        max_rounds: int = 10,
        workspace_root: Path | None = None,
        system_prompt: str | None = None,
        approver: Approver | None = None,
        initial_history: Sequence[dict] | None = None,
        context_manager: ContextManager | None = None,
    ) -> None:
        if max_rounds <= 0:
            raise ValueError("max_rounds 必须是正整数")
        self._llm = llm
        self._max_rounds = max_rounds
        self._workspace_root = (
            Path.cwd().resolve()
            if workspace_root is None
            else Path(workspace_root).resolve()
        )
        self._approver = approver
        self._system_prompt = (
            system_prompt
            if system_prompt is not None
            else build_system_prompt(self._workspace_root)
        )
        validated_initial = (
            validate_messages(initial_history)
            if initial_history is not None
            else []
        )
        self._context_manager = (
            context_manager
            if context_manager is not None
            else ContextManager(max_tokens=DEFAULT_CONTEXT_TOKENS)
        )
        self._last_prompt_tokens: int | None = None
        self._history: list[dict] = [
            {"role": "system", "content": self._system_prompt},
            *validated_initial,
        ]

    def chat(
        self,
        message: str,
        *,
        on_event: EventCallback | None = None,
    ) -> AgentResponse:
        """处理一条用户消息，返回最终文本与工具调用记录。"""
        if not isinstance(message, str):
            raise ValueError("消息必须是字符串")
        if on_event is not None and not callable(on_event):
            raise ValueError("on_event 必须是可调用对象或 None")
        try:
            message.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("消息包含无法编码的字符，请检查输入编码。") from exc

        start = len(self._history)
        self._history.append({"role": "user", "content": message})
        return self._run_loop(start=start, on_event=on_event)

    def run_user_shell(self, command: str) -> ToolResult:
        """执行用户直接输入的 shell mode 命令，不经过模型确认或历史修改。"""
        self._validate_shell_command(command)
        return call("Bash", {"command": command})

    def chat_user_shell(
        self,
        command: str,
        result: ToolResult,
        *,
        on_event: EventCallback | None = None,
    ) -> AgentResponse:
        """记录用户直接执行的命令与结果，并自动运行模型循环。"""
        self._validate_shell_command(command)
        if not isinstance(result, ToolResult):
            raise ValueError("result 必须是 ToolResult")
        if on_event is not None and not callable(on_event):
            raise ValueError("on_event 必须是可调用对象或 None")
        content = format_shell_context(command, result)
        self._history.append({"role": "user", "content": content})
        # 回滚只撤销此次模型循环新增的消息，保留用户直接命令的上下文记录。
        start = len(self._history)
        return self._run_loop(start=start, on_event=on_event)

    @staticmethod
    def _validate_shell_command(command: str) -> None:
        if not isinstance(command, str):
            raise ValueError("命令必须是字符串")
        try:
            command.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("命令包含无法编码的字符，请检查输入编码。") from exc

    def _run_loop(
        self,
        *,
        start: int,
        on_event: EventCallback | None,
    ) -> AgentResponse:
        steps: list[ToolCallRecord] = []

        def emit(event: AgentEvent) -> None:
            if on_event is None:
                return
            try:
                on_event(event)
            except Exception:
                pass

        def on_text_delta(piece: str) -> None:
            if isinstance(piece, str) and piece:
                emit(TextDelta(text=piece))

        try:
            for round_index in range(1, self._max_rounds + 1):
                tool_schemas = schemas()
                context_messages = self._context_manager.build(
                    system_prompt=self._system_prompt,
                    messages=self._history[1:],
                    tools=tool_schemas,
                )
                emit(
                    ModelRequestStarted(
                        round_index=round_index,
                        message_count=len(context_messages),
                    )
                )
                model_started = time.perf_counter()
                stream_fn = getattr(self._llm, "stream", None)
                if callable(stream_fn):
                    reply = stream_fn(
                        context_messages,
                        tool_schemas,
                        on_text_delta=on_text_delta,
                    )
                else:
                    reply = self._llm.complete(context_messages, tool_schemas)
                model_duration = time.perf_counter() - model_started
                emit(
                    ModelRequestFinished(
                        round_index=round_index,
                        duration_seconds=model_duration,
                        has_tool_calls=bool(reply.tool_calls),
                    )
                )

                usage = getattr(reply, "usage", None)
                self._last_prompt_tokens = (
                    usage.prompt_tokens
                    if usage is not None
                    else None
                )
                self._history.append(reply.raw)

                if not reply.tool_calls:
                    return AgentResponse(text=reply.text or "", steps=steps)

                for tool_call in reply.tool_calls:
                    needs_approval = requires_approval(tool_call.name)
                    emit(
                        ToolCallStarted(
                            call_id=tool_call.id,
                            name=tool_call.name,
                            arguments=copy.deepcopy(tool_call.arguments),
                            requires_approval=needs_approval,
                        )
                    )
                    approval_status = "not_required"
                    duration = 0.0
                    if needs_approval:
                        decision = request_approval(
                            tool_call.name,
                            tool_call.arguments,
                            approver=self._approver,
                            workspace_root=self._workspace_root,
                        )
                        if decision.allowed:
                            approval_status = "approved"
                            tool_started = time.perf_counter()
                            result = call(tool_call.name, tool_call.arguments)
                            duration = time.perf_counter() - tool_started
                        else:
                            approval_status = "denied"
                            error = "用户拒绝执行"
                            feedback = decision.feedback
                            if isinstance(feedback, str) and feedback.strip():
                                error = f"{error}: {feedback.strip()}"
                            result = ToolResult.failure(error)
                    else:
                        tool_started = time.perf_counter()
                        result = call(tool_call.name, tool_call.arguments)
                        duration = time.perf_counter() - tool_started

                    emit(
                        ToolCallFinished(
                            call_id=tool_call.id,
                            name=tool_call.name,
                            arguments=copy.deepcopy(tool_call.arguments),
                            result=copy.deepcopy(result),
                            approval=approval_status,
                            duration_seconds=duration,
                        )
                    )
                    steps.append(
                        ToolCallRecord(
                            call_id=tool_call.id,
                            name=tool_call.name,
                            arguments=tool_call.arguments,
                            result=result,
                            approval=approval_status,
                        )
                    )
                    self._history.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": _serialize(result),
                        }
                    )
        except BaseException:
            del self._history[start:]
            raise

        raise AgentError(f"达到最大轮数({self._max_rounds})，已中止")

    def history(self) -> list[dict]:
        """返回当前完整消息历史副本（含系统指令，测试与调试用）。"""
        return copy.deepcopy(self._history)

    def conversation_messages(self) -> list[dict]:
        """返回不含系统指令的完整对话消息副本，供会话保存与测试使用。"""
        return copy.deepcopy(self._history[1:])

    def context_usage(self) -> ContextUsage | None:
        """返回最近一次模型上下文视图的估算用量与阈值。"""
        last = getattr(self._context_manager, "last_usage", None)
        if last is None:
            return None
        return ContextUsage(
            used_tokens=last.used_tokens,
            max_tokens=last.max_tokens,
            compacted=last.compacted,
            fallback=last.fallback,
            actual_prompt_tokens=self._last_prompt_tokens,
        )

    def conversation_compaction(self) -> CompactionState | None:
        """返回当前会话的压缩检查点，供持久化保存。"""
        return getattr(self._context_manager, "compaction", None)

    def context_breakdown(self) -> ContextBreakdown | None:
        """只读返回当前上下文的近似组成，不触发压缩或摘要。"""
        describe = getattr(self._context_manager, "describe", None)
        if not callable(describe):
            return None
        breakdown = describe(
            system_prompt=self._system_prompt,
            messages=self._history[1:],
            tools=schemas(),
        )
        return replace(
            breakdown,
            actual_prompt_tokens=self._last_prompt_tokens,
        )

    def compact(self, instructions: str | None = None) -> ContextUsage | None:
        """手动压缩当前完整对话并刷新上下文用量。"""
        if instructions is not None:
            if not isinstance(instructions, str):
                raise ValueError("instructions 必须是字符串或 None")
            instructions = instructions.strip() or None
        compact_fn = getattr(self._context_manager, "compact", None)
        if not callable(compact_fn):
            raise ValueError("当前上下文管理不支持手动压缩")
        compact_fn(self._history[1:], instructions=instructions)
        self._context_manager.build(
            system_prompt=self._system_prompt,
            messages=self._history[1:],
            tools=schemas(),
        )
        return self.context_usage()


def _serialize(result: ToolResult) -> str:
    """工具结果转成回传给 LLM 的文本。"""
    if result.ok:
        if isinstance(result.data, str):
            text = result.data
        else:
            try:
                text = json.dumps(result.data, ensure_ascii=False)
            except (TypeError, ValueError):
                text = str(result.data)
    else:
        text = f"错误: {result.error}"
    if result.truncated and TRUNCATE_MARKER not in text:
        text += TRUNCATE_MARKER
    return text
