"""CLI 入口:参数解析、交互循环、非交互模式、权限确认与会话选择。"""
import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from helloagent import __version__, config
from helloagent.agent import Agent, AgentError, ChatAborted
from helloagent.cli.commands import CommandContext, execute_command
from helloagent.cli.render import Renderer
from helloagent.llm import LLMClient, LLMError
from helloagent.session import Session, SessionError
from helloagent.types import PermissionDecision, PermissionHandler
from tools.spec import ToolSpec


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="helloagent",
        description="HelloAgent:用 Python 从零实现的迷你 Claude Code CLI",
    )
    parser.add_argument(
        "-p",
        "--print",
        dest="print_prompt",
        metavar="PROMPT",
        help="非交互模式:执行一条消息,输出答复后退出",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="自动允许有副作用的工具(仅用于明确授权的非交互场景)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="显示完整工具参数/结果/耗时与原始错误详情",
    )
    session_group = parser.add_mutually_exclusive_group()
    session_group.add_argument(
        "--continue",
        dest="continue_session",
        action="store_true",
        help="恢复最近一次会话继续对话",
    )
    session_group.add_argument(
        "--resume",
        metavar="SESSION_ID",
        help="恢复指定 ID 的会话",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"HelloAgent {__version__}",
    )
    return parser


def _print_error(exc: Exception, verbose: bool) -> None:
    print(f"错误: {exc}", file=sys.stderr)
    detail = getattr(exc, "detail", "")
    if verbose and detail:
        print(f"详情: {detail}", file=sys.stderr)


def _interactive_permission_handler() -> PermissionHandler:
    def prompt(spec: ToolSpec, arguments: dict) -> PermissionDecision:
        print(f"\n需要执行工具: {spec.name}", file=sys.stderr)
        try:
            args_text = json.dumps(arguments, ensure_ascii=False)
        except (TypeError, ValueError):
            args_text = str(arguments)
        print(f"参数: {args_text[:400]}", file=sys.stderr)
        try:
            choice = input("允许执行? [y] 一次 / [a] 总是 / [n] 拒绝 (默认 n): ")
        except (EOFError, KeyboardInterrupt):
            print()
            return PermissionDecision.DENY
        choice = choice.strip().lower()
        if choice in {"y", "yes"}:
            return PermissionDecision.ALLOW_ONCE
        if choice in {"a", "always"}:
            return PermissionDecision.ALLOW_ALWAYS
        return PermissionDecision.DENY

    return prompt


def _make_permission_handler(args: argparse.Namespace) -> PermissionHandler:
    if args.yes:
        return lambda spec, arguments: PermissionDecision.ALLOW_ALWAYS
    if args.print_prompt is not None:
        return lambda spec, arguments: PermissionDecision.DENY
    return _interactive_permission_handler()


def _open_session(args: argparse.Namespace) -> Session:
    if args.resume:
        return Session.from_id(args.resume, config.SESSION_DIR)
    if args.continue_session:
        return Session.latest(config.SESSION_DIR)
    return Session.create(config.SESSION_DIR)


def _valid_encoding(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _run_print_mode(agent: Agent, prompt: str, args: argparse.Namespace) -> int:
    if not _valid_encoding(prompt):
        print("错误: 输入包含无法编码的字符,请检查终端编码或重新输入。", file=sys.stderr)
        return 1

    renderer = Renderer(
        verbose=args.verbose,
        show_tools=args.verbose,
    )
    renderer.start_turn()
    try:
        response = agent.chat(prompt, on_event=renderer.on_event)
    except ChatAborted:
        renderer.finish_turn()
        print("已中断当前请求。", file=sys.stderr)
        return 130
    except (LLMError, AgentError, ValueError, SessionError) as exc:
        renderer.finish_turn()
        _print_error(exc, args.verbose)
        return 1
    renderer.finish_turn()
    renderer.ensure_response_text(response.text)
    return 0


def _run_interactive(
    agent: Agent,
    session: Session,
    args: argparse.Namespace,
) -> int:
    print(
        f"HelloAgent {__version__} | 模型: {config.DEEPSEEK_MODEL} | 会话: {session.id}"
    )
    print(f"工作目录: {Path.cwd()}")
    print("输入消息开始对话;输入 /help 查看命令,/exit 或 Ctrl+D 退出。\n")

    renderer = Renderer(verbose=args.verbose, show_tools=True)
    context = CommandContext(
        agent=agent,
        session=session,
        model=config.DEEPSEEK_MODEL,
        cwd=Path.cwd(),
    )

    while True:
        try:
            text = input("你> ").strip()
        except EOFError:
            print("\n再见!")
            return 0
        except KeyboardInterrupt:
            print()
            continue

        if not text:
            continue
        if not _valid_encoding(text):
            print(
                "错误: 输入包含无法编码的字符,请检查终端编码或重新输入。",
                file=sys.stderr,
            )
            continue

        if text.startswith("/"):
            try:
                output, should_exit = execute_command(text, context)
            except (LLMError, AgentError, ChatAborted, SessionError) as exc:
                _print_error(exc, args.verbose)
                continue
            if output:
                print(output)
            if should_exit:
                return 0
            continue

        renderer.start_turn()
        try:
            response = agent.chat(text, on_event=renderer.on_event)
        except ChatAborted:
            renderer.finish_turn()
            print("已中断当前请求。")
            continue
        except (LLMError, AgentError, ValueError, SessionError) as exc:
            renderer.finish_turn()
            _print_error(exc, args.verbose)
            continue
        renderer.finish_turn()
        renderer.ensure_response_text(response.text)


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    try:
        llm = LLMClient()
    except LLMError as exc:
        _print_error(exc, args.verbose)
        return 1

    try:
        session = _open_session(args)
        agent = Agent(
            llm=llm,
            permission_handler=_make_permission_handler(args),
            session=session,
            memory_file=config.MEMORY_FILE,
        )
    except SessionError as exc:
        _print_error(exc, args.verbose)
        return 1

    if args.print_prompt is not None:
        return _run_print_mode(agent, args.print_prompt, args)
    return _run_interactive(agent, session, args)
