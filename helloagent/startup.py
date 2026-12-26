"""启动装配：加载会话，创建工作区工具、模型客户端、上下文管理与 Agent。"""
from __future__ import annotations

from typing import Sequence

from helloagent.agent import Agent, LLMBackend
from helloagent.approval import Approver
from helloagent.config import Settings
from helloagent.context import ContextManager, LLMSummarizer
from helloagent.llm import LLMClient
from helloagent.session import SessionStore
from tools import register_workspace_tools


def load_session(
    settings: Settings,
    session_id: str | None = None,
) -> tuple[SessionStore | None, list[dict]]:
    """按会话名加载初始历史；未指定会话名时不访问会话存储。"""
    if session_id is None:
        return None, []
    store = SessionStore(settings.session_dir)
    return store, store.load(session_id, settings.workspace_root)


def build_agent(
    settings: Settings,
    *,
    llm: LLMBackend | None = None,
    approver: Approver | None = None,
    initial_history: Sequence[dict] | None = None,
    context_manager: ContextManager | None = None,
) -> Agent:
    """按配置装配可运行的 Agent。"""
    register_workspace_tools(settings.workspace_root)
    backend = LLMClient(settings) if llm is None else llm
    if context_manager is None:
        context_manager = ContextManager(
            char_budget=settings.context_chars,
            summarizer=LLMSummarizer(backend),
        )
    return Agent(
        backend,
        max_rounds=settings.max_rounds,
        workspace_root=settings.workspace_root,
        approver=approver,
        initial_history=initial_history,
        context_manager=context_manager,
    )
