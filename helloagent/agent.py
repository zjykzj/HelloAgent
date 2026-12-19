"""任务编排层:Agent 循环 + 会话历史 + 权限策略 + 会话持久化。"""
import json
import platform
import time
from pathlib import Path
from typing import Any

from helloagent import config
from helloagent.llm import LLMClient, LLMError
from helloagent.session import Session
from helloagent.types import (
    AgentEvent,
    AgentResponse,
    EventCallback,
    PermissionDecision,
    PermissionHandler,
    TextDelta,
    ToolCallRecord,
    ToolEnd,
    ToolStart,
)
from tools.registry import call, get_schemas, get_spec
from tools.spec import ToolResult

MAX_MEMORY_CHARS = 20000

BASE_SYSTEM_PROMPT = """你是 HelloAgent,一个运行在命令行里的编程助手(迷你 Claude Code)。

当前工作目录: {cwd}
操作系统: {platform}

行为规则:
1. 使用提供的工具完成任务:读取文件用 Read,修改文件用 Edit 或 Write,创建文件用 Write,
   执行命令用 Bash,查找文件用 Glob,搜索内容用 Grep。
2. 修改文件前先用 Read 查看内容,不要猜测未读过的文件内容。
3. 有副作用的工具(Bash / Write / Edit)可能需要用户确认;被拒绝时尊重用户决定并说明原因。
4. 工具返回错误时,向用户解释原因并尝试修复或换一种做法。
5. 回答简洁,使用中文。"""


def build_system_prompt(
    cwd: Path | None = None,
    memory_file: str | None = None,
) -> str:
    """构造系统提示词,并按需注入项目记忆文件。"""
    working_dir = Path.cwd() if cwd is None else Path(cwd)
    memory_name = config.MEMORY_FILE if memory_file is None else memory_file
    prompt = BASE_SYSTEM_PROMPT.format(cwd=working_dir, platform=platform.system())

    if memory_name:
        memory_path = Path(memory_name).expanduser()
        if not memory_path.is_absolute():
            memory_path = working_dir / memory_path
        if memory_path.is_file():
            try:
                content = memory_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                content = ""
            if content:
                if len(content) > MAX_MEMORY_CHARS:
                    content = content[:MAX_MEMORY_CHARS] + "\n...[内容已截断]"
                prompt += f"\n\n# 项目约定({memory_name})\n{content}"
    return prompt


class ChatAborted(Exception):
    """用户在生成/工具执行期间中断。"""


class AgentError(Exception):
    """编排层异常(如达到最大工具调用轮数)。"""


class Agent:
    def __init__(
        self,
        llm: LLMClient | None = None,
        *,
        permission_handler: PermissionHandler | None = None,
        session: Session | None = None,
        memory_file: str | None = None,
    ) -> None:
        self._llm = llm or LLMClient()
        self._permission_handler = permission_handler
        self._session = session
        self._always_allowed: set[str] = set()
        self._system_prompt = build_system_prompt(memory_file=memory_file)

        self._history: list[dict] = [{"role": "system", "content": self._system_prompt}]
        if session is not None:
            self._history.extend(
                message
                for message in session.load()
                if message.get("role") != "system"
            )

    def chat(
        self,
        message: str,
        on_event: EventCallback | None = None,
    ) -> AgentResponse:
        """处理一条用户消息,支持流式事件与工具执行。"""
        if not isinstance(message, str):
            raise ValueError("消息必须是字符串")
        try:
            message.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("消息包含无法编码的字符,请检查输入编码。") from exc

        start = len(self._history)
        self._history.append({"role": "user", "content": message})
        steps: list[ToolCallRecord] = []

        def emit(event: AgentEvent) -> None:
            if on_event is not None:
                on_event(event)

        def on_delta(piece: str) -> None:
            if piece:
                emit(TextDelta(piece))

        try:
            for _ in range(config.MAX_TOOL_ROUNDS):
                try:
                    reply = self._llm.complete(
                        self._history,
                        get_schemas(),
                        on_text_delta=on_delta,
                    )
                except LLMError:
                    raise
                except Exception as exc:
                    raise LLMError(
                        "模型服务调用失败。", kind="unknown", detail=str(exc)
                    ) from exc

                self._history.append(reply.raw)

                if reply.tool_calls:
                    for tool_call in reply.tool_calls:
                        self._execute_tool(tool_call, steps, emit)
                    continue

                response = AgentResponse(text=reply.text or "", steps=steps)
                self._save_session()
                return response

            raise AgentError(
                f"达到最大工具调用轮数({config.MAX_TOOL_ROUNDS}),已中止"
            )

        except KeyboardInterrupt as exc:
            del self._history[start:]
            raise ChatAborted() from exc
        except LLMError:
            del self._history[start:]
            raise

    def _execute_tool(
        self,
        tool_call: Any,
        steps: list[ToolCallRecord],
        emit: Any,
    ) -> None:
        spec = get_spec(tool_call.name)
        allowed = True
        if (
            spec is not None
            and not spec.read_only
            and spec.name not in self._always_allowed
        ):
            decision = PermissionDecision.DENY
            if self._permission_handler is not None:
                try:
                    decision = self._permission_handler(spec, tool_call.arguments)
                except KeyboardInterrupt:
                    raise
                except Exception:
                    decision = PermissionDecision.DENY
            if decision == PermissionDecision.ALLOW_ALWAYS:
                self._always_allowed.add(spec.name)
            elif decision != PermissionDecision.ALLOW_ONCE:
                allowed = False

        started = time.perf_counter()
        if allowed:
            emit(ToolStart(tool_call.name, tool_call.arguments))
            result = call(tool_call.name, tool_call.arguments)
            elapsed = time.perf_counter() - started
        else:
            result = ToolResult.failure("用户拒绝了工具调用")
            elapsed = 0.0

        record = ToolCallRecord(
            name=tool_call.name,
            arguments=tool_call.arguments,
            result=result,
            elapsed=elapsed,
        )
        steps.append(record)
        emit(ToolEnd(record))
        self._history.append(
            {
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": _serialize(result),
            }
        )

    def reset(self) -> None:
        """清空会话历史(保留系统提示词),并同步清空会话存储。"""
        self._history = [{"role": "system", "content": self._system_prompt}]
        if self._session is not None:
            self._session.clear()

    def compact(self) -> str:
        """把当前会话压缩为摘要;无历史消息时返回空字符串。"""
        conversation = self._history[1:]
        if not conversation:
            return ""

        messages = [
            {
                "role": "system",
                "content": (
                    "你是一个对话摘要助手。请把下面的对话压缩成简洁的要点,"
                    "保留关键事实、文件路径、执行过的命令与未完成事项。"
                ),
            },
            *conversation,
            {"role": "user", "content": "请把以上对话压缩为摘要,用于继续对话。"},
        ]
        try:
            reply = self._llm.complete(messages, [])
        except LLMError:
            raise
        except KeyboardInterrupt as exc:
            raise ChatAborted() from exc
        except Exception as exc:
            raise LLMError(
                "模型服务调用失败。", kind="unknown", detail=str(exc)
            ) from exc

        summary = (reply.text or "").strip()
        if not summary:
            raise LLMError("上下文压缩失败:模型未返回摘要。", kind="unknown")

        self._history = [
            {"role": "system", "content": self._system_prompt},
            {"role": "assistant", "content": f"[对话摘要]\n{summary}"},
        ]
        self._save_session()
        return summary

    def history(self) -> list[dict]:
        """当前会话历史(调试/测试用)。"""
        return list(self._history)

    def _save_session(self) -> None:
        if self._session is not None:
            self._session.save(self._history[1:])


def _serialize(result: ToolResult) -> str:
    """工具结果转成回传给 LLM 的文本:成功给数据,失败给错误消息。"""
    if result.ok:
        try:
            return json.dumps(result.data, ensure_ascii=False)
        except (TypeError, ValueError):
            return str(result.data)
    return f"错误: {result.error}"
