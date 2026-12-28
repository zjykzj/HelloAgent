"""v4.0 可执行命令的工作区 Agent 交互式 CLI（会话管理、命令确认、过程渲染与终端降级）。"""
from __future__ import annotations

import argparse
import io
import shutil
import sys
import uuid
from pathlib import Path
from typing import Callable, Sequence, TextIO

try:
    import readline as _readline
except ImportError:  # pragma: no cover - platform-dependent
    _readline = None

from helloagent import __version__
from helloagent.agent import Agent, AgentError
from helloagent.cli.interactive import (
    InteractiveTranscript,
    RawLineEditor,
)
from helloagent.cli.renderer import TerminalRenderer
from helloagent.cli.terminal_approver import TerminalApprover
from helloagent.cli.terminal_style import (
    BOLD,
    BRAND_COLOR,
    CLEAR_LINE,
    COLOR_PROMPT,
    COLOR_RICH_PROMPT,
    DIM,
    PROMPT,
    RICH_PROMPT,
    WARNING_COLOR,
    is_tty,
    style,
    supports_color,
)
from helloagent.cli.transcript import render_session_transcript
from helloagent.config import ConfigError, Settings, load_settings
from helloagent.context import WARNING_PERCENT
from helloagent.llm import LLMError
from helloagent.session import (
    CompactionState,
    SessionData,
    SessionError,
    SessionStore,
    SessionSummary,
    validate_session_id,
)
from helloagent.startup import build_agent

def _prompt_for(
    out: TextIO,
    terminal_input: bool,
    *,
    rich: bool = False,
) -> str:
    prompt = RICH_PROMPT if rich else PROMPT
    if terminal_input and _readline is not None and supports_color(out):
        return COLOR_RICH_PROMPT if rich else COLOR_PROMPT
    return prompt


def _display_workspace(workspace_root: Path) -> str:
    root = Path(workspace_root)
    try:
        home = Path.home()
        relative = root.resolve().relative_to(home.resolve())
    except (ValueError, OSError):
        return str(root)
    if str(relative) == ".":
        return "~"
    return f"~/{relative.as_posix()}"


def _print_startup_header(
    settings: Settings,
    session_id: str | None = None,
    *,
    output: TextIO | None = None,
) -> None:
    out = sys.stdout if output is None else output
    suffix = f" · 会话: {session_id}" if session_id is not None else ""
    if is_tty(out):
        session_text = (
            f"会话: {session_id}"
            if session_id is not None
            else "临时会话"
        )
        logo_one = style("  ╭──────╮", BRAND_COLOR, out)
        logo_two = style("  │  HA  │", BRAND_COLOR, out)
        logo_three = style("  ╰──────╯", BRAND_COLOR, out)
        out.write(
            f"{logo_one}   HelloAgent v{__version__}\n"
            f"{logo_two}   {settings.model} · {session_text}\n"
            f"{logo_three}   {_display_workspace(settings.workspace_root)}\n\n\n"
        )
    else:
        name = style("HelloAgent", BOLD, out)
        out.write(
            f"{name} · {settings.model} · "
            f"{settings.workspace_root}{suffix}\n\n"
        )
    out.flush()


def _print_resumed_transcript(
    session_data: SessionData,
    *,
    output: TextIO | None = None,
) -> None:
    out = sys.stdout if output is None else output
    if is_tty(out):
        renderer = TerminalRenderer(
            out,
            interactive=True,
            color=supports_color(out),
        )
        renderer.render_history(
            session_data.messages,
            prompt=_prompt_for(out, True, rich=True),
        )
        out.flush()
        return
    rendered = render_session_transcript(
        session_data.messages,
        prompt=_prompt_for(out, True),
    )
    if not rendered:
        return
    out.write(rendered)
    out.flush()


def _normalize_input(line: str) -> str:
    """将终端可能以 surrogateescape 解码的行还原为可 UTF-8 编码的文本。"""
    try:
        line.encode("utf-8")
        return line
    except UnicodeEncodeError:
        pass
    try:
        raw = line.encode("utf-8", errors="surrogateescape")
    except UnicodeEncodeError:
        return line.encode("utf-8", errors="replace").decode("utf-8")
    return raw.decode("utf-8", errors="replace")


def _context_percent(used_tokens: int, max_tokens: int) -> int:
    if max_tokens <= 0:
        return 0
    return (used_tokens * 200 + max_tokens) // (2 * max_tokens)


def _display_context_breakdown(breakdown, out: TextIO) -> None:
    used_tokens = breakdown.used_tokens
    max_tokens = breakdown.max_tokens
    percent = _context_percent(used_tokens, max_tokens)
    remaining = breakdown.remaining_tokens
    remaining_percent = _context_percent(remaining, max_tokens)
    out.write("上下文使用情况（近似估算）\n")
    out.write(
        f"已用: ≈ {used_tokens:,} / {max_tokens:,} tokens ({percent}%)\n"
    )
    out.write(
        f"  系统指令: ≈ {breakdown.system_prompt_tokens:,} tokens\n"
    )
    out.write(
        f"  工具说明: ≈ {breakdown.tools_tokens:,} tokens\n"
    )
    if (
        breakdown.covered_message_count > 0
        or breakdown.summary_tokens > 0
    ):
        out.write(
            f"  压缩摘要: ≈ {breakdown.summary_tokens:,} tokens"
            f"（覆盖 {breakdown.covered_message_count} 条消息）\n"
        )
    out.write(
        f"  会话消息: ≈ {breakdown.messages_tokens:,} tokens"
        f"（保留 {breakdown.active_message_count} 条，共 "
        f"{breakdown.total_message_count} 条）\n"
    )
    out.write(
        f"剩余: ≈ {remaining:,} tokens ({remaining_percent}%)\n"
    )
    if breakdown.actual_prompt_tokens is not None:
        out.write(
            f"最近实际输入: {breakdown.actual_prompt_tokens:,} tokens\n"
        )
    out.flush()


def _notify_context_state(
    agent: Agent,
    out: TextIO,
    warning_shown: bool,
    *,
    block_spacing: bool = False,
) -> bool:
    usage_fn = getattr(agent, "context_usage", None)
    if not callable(usage_fn):
        return warning_shown
    usage = usage_fn()
    if usage is None:
        return warning_shown

    suffix = "\n\n" if block_spacing else "\n"
    wrote = False
    if usage.fallback:
        out.write(
            style("摘要失败，已按组裁剪。", WARNING_COLOR, out) + suffix
        )
        wrote = True
    elif usage.compacted:
        out.write(
            style("上下文已自动整理。", WARNING_COLOR, out) + suffix
        )
        wrote = True

    max_tokens = usage.max_tokens
    used_tokens = usage.used_tokens
    at_threshold = (
        max_tokens > 0
        and used_tokens * 100 >= max_tokens * WARNING_PERCENT
    )
    if at_threshold and not warning_shown:
        percent = _context_percent(used_tokens, max_tokens)
        warning = (
            f"⚠ 上下文已使用 {percent}%；可输入 /compact 手动压缩，"
            "接近上限时会自动整理上下文。"
        )
        out.write(style(warning, WARNING_COLOR, out) + suffix)
        warning_shown = True
        wrote = True
    elif not at_threshold:
        warning_shown = False
    if wrote:
        out.flush()
    return warning_shown


SESSION_PAGE_SIZE = 5


class _TTYCapture(io.StringIO):
    """让启动信息/恢复历史按 TTY 交互格式写入内存缓冲。"""

    def isatty(self) -> bool:
        return True


def _render_session_page(
    out: TextIO,
    sessions: list[SessionSummary],
    page: int,
    *,
    search: str | None = None,
) -> None:
    total = len(sessions)
    pages = (total + SESSION_PAGE_SIZE - 1) // SESSION_PAGE_SIZE
    start = page * SESSION_PAGE_SIZE
    page_sessions = sessions[start : start + SESSION_PAGE_SIZE]
    if search is not None:
        title = f"可恢复会话（搜索: {search}）"
    else:
        title = "可恢复会话"
    out.write(f"{title}: 共 {total} 个，第 {page + 1}/{pages} 页\n")
    for index, summary in enumerate(page_sessions, start=1):
        preview = summary.preview if summary.preview else "（无预览）"
        out.write(f"  [{index}] {summary.session_id}\n")
        out.write(
            f"      更新: {summary.updated_at}  创建: {summary.created_at}  "
            f"{summary.message_count} 条消息\n"
        )
        out.write(f"      预览: {preview}\n")


def _pick_session(
    store: SessionStore,
    workspace_root,
    *,
    input_fn: Callable[[], str] | None = None,
    output: TextIO | None = None,
    search: str | None = None,
) -> tuple[str, SessionData]:
    sessions = store.list_sessions(workspace_root)
    if search is not None:
        needle = search.lower()
        sessions = [
            summary
            for summary in sessions
            if needle in summary.session_id.lower()
            or needle in summary.preview.lower()
        ]
        if not sessions:
            raise SessionError(f"没有匹配的会话: {search}")
    elif not sessions:
        raise SessionError("没有可恢复的会话")
    out = sys.stdout if output is None else output
    pages = (len(sessions) + SESSION_PAGE_SIZE - 1) // SESSION_PAGE_SIZE
    page = 0
    while True:
        _render_session_page(out, sessions, page, search=search)
        out.flush()
        if pages > 1:
            prompt = (
                "选择会话 [1-N]（回车选择本页第 1 项，"
                "p 上一页，n 下一页）: "
            )
        else:
            prompt = "选择会话 [1-N]（回车选择 1）: "
        try:
            if input_fn is None and output is None:
                answer = input(prompt)
            else:
                out.write(prompt)
                out.flush()
                answer = input() if input_fn is None else input_fn()
        except (EOFError, KeyboardInterrupt) as exc:
            raise SessionError("已取消会话选择") from exc
        text = answer.strip()
        lowered = text.lower()
        if pages > 1 and lowered in {"p", "prev"}:
            page = max(0, page - 1)
            continue
        if pages > 1 and lowered in {"n", "next"}:
            page = min(pages - 1, page + 1)
            continue
        start = page * SESSION_PAGE_SIZE
        page_sessions = sessions[start : start + SESSION_PAGE_SIZE]
        selected: SessionSummary | None = None
        if not text:
            selected = page_sessions[0]
        else:
            if text.isdigit():
                index = int(text)
                if 1 <= index <= len(page_sessions):
                    selected = page_sessions[index - 1]
            if selected is None:
                matches = [
                    summary
                    for summary in sessions
                    if summary.session_id.lower().startswith(lowered)
                ]
                if len(matches) == 1:
                    selected = matches[0]
                elif len(matches) > 1:
                    raise SessionError(f"会话 ID 前缀不唯一: {text}")
        if selected is None:
            raise SessionError("无效的会话选择")
        return selected.session_id, store.load_existing(
            selected.session_id, workspace_root
        )


def _select_session(
    settings: Settings,
    args: argparse.Namespace,
) -> tuple[SessionStore | None, str | None, SessionData]:
    if args.no_session_persistence:
        return None, None, SessionData(messages=[])

    store = SessionStore(settings.session_dir)
    if args.continue_session:
        summary = store.latest_session(settings.workspace_root)
        if summary is None:
            raise SessionError("没有可恢复的会话")
        session_id = summary.session_id
        data = store.load_existing(session_id, settings.workspace_root)
    elif args.resume is not None:
        if args.resume:
            try:
                validate_session_id(args.resume)
            except SessionError:
                session_id, data = _pick_session(
                    store,
                    settings.workspace_root,
                    search=args.resume,
                )
            else:
                session_id = args.resume
                data = store.load_existing(
                    session_id, settings.workspace_root
                )
        else:
            session_id, data = _pick_session(store, settings.workspace_root)
    else:
        if args.session_id is not None:
            validate_session_id(args.session_id)
            if store.exists(args.session_id, settings.workspace_root):
                raise SessionError(f"会话已存在: {args.session_id}")
            session_id = args.session_id
        else:
            session_id = str(uuid.uuid4())
        data = SessionData(messages=[])

    if args.fork_session:
        session_id = str(uuid.uuid4())
    return store, session_id, data


_EXIT_COMMANDS = {"exit", "quit", ":q", ":q!", ":wq", ":wq!"}


_HELP_TEXT = """可用命令:
  /help      显示本帮助
  /status    显示当前会话与环境信息
  /context   查看当前上下文用量分解
  /compact   手动压缩当前上下文（/compact <指令> 可附加关注点）
  /exit      退出
  /quit      退出

输入 ! <命令> 可直接执行本地命令（不经过模型，随后自动请求模型回应）。
输入 exit、quit、:q、:q!、:wq 或 :wq! 也可以退出。
"""


def run_chat(
    agent: Agent,
    *,
    input_fn: Callable[[], str] | None = None,
    output: TextIO | None = None,
    error: TextIO | None = None,
    save_session: Callable[[list[dict], CompactionState | None], None] | None = None,
    status_provider: Callable[[], str] | None = None,
    initial_output: str = "",
) -> int:
    """运行交互输入循环；返回进程退出码。"""
    reader = input if input_fn is None else input_fn
    base_out = sys.stdout if output is None else output
    out = base_out
    err = sys.stderr if error is None else error
    terminal_input = input_fn is None and output is None
    tty_terminal = terminal_input and is_tty(base_out)
    live_tty = tty_terminal and sys.stdin.isatty()
    prompt = _prompt_for(base_out, terminal_input, rich=tty_terminal)
    color = supports_color(base_out) if tty_terminal else False
    transcript = None
    editor = None
    if live_tty:
        transcript = InteractiveTranscript(base_out, color=color)
        if initial_output:
            transcript.add_initial(initial_output)
        out = transcript.stream
        renderer = TerminalRenderer(out, interactive=True, color=color)
        editor = RawLineEditor(transcript, color=color)
    else:
        renderer = TerminalRenderer(
            out,
            interactive=tty_terminal,
            color=color,
        )
        if initial_output:
            out.write(initial_output)
            out.flush()

    def write_rule() -> str:
        width = max(20, shutil.get_terminal_size((80, 24)).columns)
        return style("─" * width, DIM, out)

    def draw_prompt_frame() -> None:
        if not tty_terminal:
            return
        rule = write_rule()
        out.write(rule + "\n")
        out.write("\n")
        out.write(rule + "\n")
        out.write("\x1b[2A\r")
        out.flush()

    def read_line() -> str:
        if terminal_input:
            return input(prompt)
        out.write(PROMPT)
        out.flush()
        return reader()

    def save_current() -> None:
        if save_session is None:
            return
        compaction_fn = getattr(agent, "conversation_compaction", None)
        compaction = compaction_fn() if callable(compaction_fn) else None
        try:
            save_session(agent.conversation_messages(), compaction)
        except SessionError as exc:
            err.write(f"会话保存错误: {exc}\n")
            err.flush()

    need_frame = tty_terminal and not live_tty
    warning_shown = False
    try:
        if editor is not None:
            editor.start()
        while True:
            shell_command: str | None = None
            if live_tty:
                try:
                    kind, raw_line = editor.read_line(
                        on_toggle=transcript.toggle_expanded
                    )
                except (EOFError, KeyboardInterrupt):
                    out.write("\n")
                    out.flush()
                    return 0
                if kind == "bash":
                    shell_command = _normalize_input(raw_line).strip()
                    if not shell_command:
                        continue
                    message = ""
                else:
                    message = _normalize_input(raw_line).strip()
                    if not message:
                        continue
                    if message.lower() in _EXIT_COMMANDS:
                        return 0
                    transcript.add_text(f"{prompt}{message}\n")
            else:
                if tty_terminal and need_frame:
                    draw_prompt_frame()
                try:
                    line = read_line()
                except (EOFError, KeyboardInterrupt):
                    out.write("\n")
                    out.flush()
                    return 0

                message = _normalize_input(line).strip()
                if not message:
                    if tty_terminal:
                        out.write(CLEAR_LINE)
                        out.flush()
                        need_frame = False
                    continue
                if tty_terminal:
                    out.write("\n")
                    out.flush()
                    need_frame = True
                if message.lower() in _EXIT_COMMANDS:
                    out.write("\n")
                    out.flush()
                    return 0

            if shell_command is None and message.startswith("/"):
                command = message.lower()
                if command in {"/exit", "/quit"}:
                    out.write("\n")
                    out.flush()
                    return 0
                if command == "/help":
                    out.write(_HELP_TEXT)
                    if tty_terminal:
                        out.write("\n")
                    out.flush()
                    continue
                if command == "/status":
                    if status_provider is not None:
                        status_text = status_provider().rstrip()
                    else:
                        status_text = f"版本: v{__version__}"
                    if status_text:
                        out.write(status_text + "\n")
                    if tty_terminal:
                        out.write("\n")
                    out.flush()
                    continue
                if command == "/context":
                    breakdown_fn = getattr(
                        agent, "context_breakdown", None
                    )
                    if not callable(breakdown_fn):
                        err.write("错误: 当前 Agent 不支持上下文查看\n")
                        err.flush()
                        continue
                    try:
                        breakdown = breakdown_fn()
                    except Exception as exc:
                        err.write(f"错误: {exc}\n")
                        err.flush()
                        continue
                    if breakdown is None:
                        err.write("错误: 当前 Agent 不支持上下文查看\n")
                        err.flush()
                        continue
                    _display_context_breakdown(breakdown, out)
                    if tty_terminal:
                        out.write("\n")
                    out.flush()
                    continue
                if message.split(maxsplit=1)[0].lower() == "/compact":
                    parts = message.split(maxsplit=1)
                    instructions = (
                        parts[1].strip() if len(parts) > 1 else None
                    ) or None
                    compact_fn = getattr(agent, "compact", None)
                    if not callable(compact_fn):
                        err.write("错误: 当前 Agent 不支持压缩\n")
                        err.flush()
                        continue
                    try:
                        compact_fn(instructions=instructions)
                    except KeyboardInterrupt:
                        out.write(
                            "\n已取消当前请求。\n\n"
                            if tty_terminal
                            else "\n已取消当前请求。\n"
                        )
                        out.flush()
                        continue
                    except Exception as exc:
                        err.write(f"错误: {exc}\n")
                        err.flush()
                        continue
                    out.write("已压缩上下文。\n")
                    warning_shown = False
                    if tty_terminal:
                        out.write("\n")
                    out.flush()
                    save_current()
                    continue
                err.write(f"错误: 未知命令: {message}（输入 /help 查看可用命令）\n")
                err.flush()
                continue

            if shell_command is None and message.startswith("!"):
                command = message[1:].strip()
                if not command:
                    err.write("错误: 命令不能为空\n")
                    err.flush()
                    continue
                shell_command = command

            if shell_command is not None:
                shell_fn = getattr(agent, "run_user_shell", None)
                chat_shell_fn = getattr(agent, "chat_user_shell", None)
                if not callable(shell_fn) or not callable(chat_shell_fn):
                    err.write("错误: 当前 Agent 不支持直接命令\n")
                    err.flush()
                    continue
                if live_tty:
                    transcript.start_shell(shell_command)
                else:
                    renderer.start_shell_command(shell_command)
                try:
                    shell_result = shell_fn(shell_command)
                except KeyboardInterrupt:
                    if tty_terminal:
                        out.write("已取消当前请求。\n\n")
                    else:
                        out.write("\n已取消当前请求。\n")
                    out.flush()
                    continue
                except Exception as exc:
                    err.write(f"错误: {exc}\n")
                    err.flush()
                    continue
                if live_tty:
                    transcript.finish_shell(shell_command, shell_result)
                else:
                    renderer.finish_shell_command(shell_result)
                renderer.start_turn()
                try:
                    response = chat_shell_fn(
                        shell_command,
                        shell_result,
                        on_event=renderer.on_event,
                    )
                except KeyboardInterrupt:
                    renderer.abort_turn()
                    if tty_terminal:
                        out.write("已取消当前请求。\n\n")
                    else:
                        out.write("\n已取消当前请求。\n")
                    out.flush()
                    save_current()
                    continue
                except (LLMError, AgentError, ValueError) as exc:
                    renderer.abort_turn()
                    err.write(f"错误: {exc}\n")
                    err.flush()
                    warning_shown = _notify_context_state(
                        agent,
                        out,
                        warning_shown,
                        block_spacing=tty_terminal,
                    )
                    save_current()
                    continue
                renderer.finish_turn(response.text)
                warning_shown = _notify_context_state(
                    agent,
                    out,
                    warning_shown,
                    block_spacing=tty_terminal,
                )
                save_current()
                continue

            renderer.start_turn()
            try:
                response = agent.chat(message, on_event=renderer.on_event)
            except KeyboardInterrupt:
                renderer.abort_turn()
                if tty_terminal:
                    out.write("已取消当前请求。\n\n")
                else:
                    out.write("\n已取消当前请求。\n")
                out.flush()
                save_current()
                continue
            except (LLMError, AgentError, ValueError) as exc:
                renderer.abort_turn()
                err.write(f"错误: {exc}\n")
                err.flush()
                warning_shown = _notify_context_state(
                    agent,
                    out,
                    warning_shown,
                    block_spacing=tty_terminal,
                )
                save_current()
                continue

            renderer.finish_turn(response.text)
            warning_shown = _notify_context_state(
                agent,
                out,
                warning_shown,
                block_spacing=tty_terminal,
            )
            save_current()
    except KeyboardInterrupt:
        out.write("\n")
        out.flush()
        return 0
    finally:
        if editor is not None:
            editor.close()


def main(argv: Sequence[str] | None = None) -> int:
    """解析参数、加载配置与会话、构建 Agent 并启动交互循环。"""
    parser = argparse.ArgumentParser(
        prog="helloagent", description="HelloAgent 有记忆的 Agent"
    )
    parser.add_argument(
        "--workspace",
        metavar="DIR",
        default=None,
        help="工作区根目录（默认当前目录）",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="store_true",
        help="显示版本号并退出",
    )
    parser.add_argument(
        "-c",
        "--continue",
        dest="continue_session",
        action="store_true",
        help="继续当前工作区最近一次会话",
    )
    parser.add_argument(
        "-r",
        "--resume",
        nargs="?",
        const="",
        default=None,
        metavar="SESSION_ID_OR_SEARCH",
        help="恢复指定会话 ID、按搜索词筛选会话，或省略参数打开会话选择器",
    )
    parser.add_argument(
        "--fork-session",
        action="store_true",
        help="与 --continue 或 --resume 一起使用，复制到新会话 ID",
    )
    parser.add_argument(
        "--session-id",
        default=None,
        metavar="UUID",
        help="为新建会话指定 UUID",
    )
    parser.add_argument(
        "--no-session-persistence",
        action="store_true",
        help="不读取或保存会话文件（临时会话）",
    )
    args = parser.parse_args(argv)

    if args.version:
        print(f"HelloAgent v{__version__}")
        return 0

    if args.continue_session and args.resume is not None:
        parser.error("--continue 与 --resume 不能同时使用")
    if args.fork_session and not (
        args.continue_session or args.resume is not None
    ):
        parser.error("--fork-session 必须与 --continue 或 --resume 一起使用")
    if args.no_session_persistence and (
        args.continue_session
        or args.resume is not None
        or args.fork_session
        or args.session_id is not None
    ):
        parser.error("--no-session-persistence 不能与其他会话选项一起使用")
    if args.session_id is not None and (
        args.continue_session
        or args.resume is not None
        or args.fork_session
    ):
        parser.error("--session-id 不能与恢复或分叉会话选项一起使用")

    try:
        settings = load_settings(workspace=args.workspace)
    except ConfigError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 1

    try:
        store, session_id, session_data = _select_session(settings, args)
    except SessionError as exc:
        print(f"会话错误: {exc}", file=sys.stderr)
        return 1

    approver = TerminalApprover()
    agent = build_agent(
        settings,
        approver=approver,
        initial_history=session_data.messages,
        initial_compaction=session_data.compaction,
    )
    initial_output = ""
    if is_tty(sys.stdout):
        capture = _TTYCapture()
        _print_startup_header(settings, session_id, output=capture)
        _print_resumed_transcript(session_data, output=capture)
        initial_output = capture.getvalue()
    else:
        _print_startup_header(settings, session_id)
        _print_resumed_transcript(session_data)

    save_session = None
    if store is not None and session_id is not None:
        def save_session(
            messages: list[dict],
            compaction: CompactionState | None,
        ) -> None:
            store.save(
                session_id,
                settings.workspace_root,
                messages,
                compaction,
            )

    def status_provider() -> str:
        lines = [
            f"版本: v{__version__}",
            f"模型: {settings.model}",
            f"工作区: {settings.workspace_root}",
            f"会话: {session_id or '临时会话'}",
        ]
        compaction_fn = getattr(agent, "conversation_compaction", None)
        compaction = compaction_fn() if callable(compaction_fn) else None
        if compaction is not None:
            lines.append(
                f"压缩检查点: 覆盖 {compaction.covered_message_count} 条消息"
            )
        return "\n".join(lines)

    return run_chat(
        agent,
        save_session=save_session,
        status_provider=status_provider,
        initial_output=initial_output,
    )
