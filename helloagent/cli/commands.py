"""本地斜杠命令:全部在 CLI 本地处理,不发送给 LLM。"""
import json
from dataclasses import dataclass
from pathlib import Path

from helloagent.agent import Agent
from helloagent.session import Session

HELP_TEXT = """可用命令:
  /help      显示本帮助
  /clear     清空当前会话历史
  /status    显示模型、工作目录、会话 ID、历史消息数与估算 token
  /compact   压缩当前会话上下文
  /exit      退出程序(/quit 同义)

快捷键:
  Ctrl+C     生成期间中断当前请求;输入提示符下放弃当前输入行
  Ctrl+D     退出程序"""


@dataclass
class CommandContext:
    agent: Agent
    session: Session
    model: str
    cwd: Path


def estimate_tokens(messages: list[dict]) -> int:
    """粗略估算 token 数(按 JSON 字符数 / 4)。"""
    chars = sum(len(json.dumps(message, ensure_ascii=False)) for message in messages)
    return max(1, chars // 4)


def execute_command(text: str, context: CommandContext) -> tuple[str, bool]:
    """执行本地命令,返回(要打印的文本, 是否退出)。"""
    parts = text.strip().split(maxsplit=1)
    name = parts[0].lower()

    if name in {"/exit", "/quit"}:
        return "再见!", True
    if name == "/help":
        return HELP_TEXT, False
    if name == "/clear":
        context.agent.reset()
        return "已清空对话历史。", False
    if name == "/status":
        history = context.agent.history()
        non_system = max(0, len(history) - 1)
        lines = [
            f"模型: {context.model}",
            f"工作目录: {context.cwd}",
            f"会话: {context.session.id}",
            f"历史消息: {non_system} 条",
            f"估算 token: ~{estimate_tokens(history)}",
        ]
        return "\n".join(lines), False
    if name == "/compact":
        before = max(0, len(context.agent.history()) - 1)
        if before == 0:
            return "当前没有可压缩的对话历史。", False
        context.agent.compact()
        after = max(0, len(context.agent.history()) - 1)
        return f"上下文已压缩: {before} 条消息 → {after} 条消息", False

    return f"未知命令: {name}。输入 /help 查看可用命令。", False
