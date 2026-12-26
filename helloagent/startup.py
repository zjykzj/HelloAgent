"""启动装配：创建工作区工具、模型客户端、上下文管理与 Agent。"""
from __future__ import annotations

from typing import Sequence

from helloagent.agent import Agent, LLMBackend
from helloagent.approval import Approver
from helloagent.config import Settings
from helloagent.context import ContextManager, LLMSummarizer
from helloagent.llm import LLMClient
from helloagent.session import CompactionState
from tools import register_workspace_tools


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
