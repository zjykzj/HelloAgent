"""启动装配：注册工作区文件工具与 Bash 命令工具、创建模型客户端、上下文管理与 Agent。"""
from __future__ import annotations

import os
from typing import Sequence

from helloagent.agent import Agent, LLMBackend
from helloagent.approval import Approver
from helloagent.config import Settings
from helloagent.context import ContextManager, LLMSummarizer
from helloagent.llm import LLMClient
from helloagent.session import CompactionState
from tools import register_command_tools, register_workspace_tools


def _command_environment(api_key: str) -> dict[str, str]:
    """构造命令子进程环境，移除用于访问模型的访问密钥。"""
    env = dict(os.environ)
    env.pop("DEEPSEEK_API_KEY", None)
    if api_key:
        for key in [name for name, value in env.items() if value == api_key]:
            env.pop(key, None)
    return env


def build_agent(
    settings: Settings,
    *,
    llm: LLMBackend | None = None,
    approver: Approver | None = None,
    initial_history: Sequence[dict] | None = None,
    initial_compaction: CompactionState | None = None,
    context_manager: ContextManager | None = None,
) -> Agent:
    """按配置装配可运行的 Agent。"""
    register_workspace_tools(settings.workspace_root)
    register_command_tools(
        settings.workspace_root,
        env=_command_environment(settings.api_key),
    )
    backend = LLMClient(settings) if llm is None else llm
    if context_manager is None:
        context_manager = ContextManager(
            max_tokens=settings.context_tokens,
            summarizer=LLMSummarizer(backend),
            compaction=initial_compaction,
        )
    elif initial_compaction is not None:
        raise ValueError("initial_compaction 与 context_manager 不能同时提供")
    return Agent(
        backend,
        max_rounds=settings.max_rounds,
        workspace_root=settings.workspace_root,
        approver=approver,
        initial_history=initial_history,
        context_manager=context_manager,
    )
