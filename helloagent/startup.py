"""启动装配：注册工作区工具，创建模型客户端、Agent 并注入确认器。"""
from __future__ import annotations

from helloagent.agent import Agent, LLMBackend
from helloagent.approval import Approver
from helloagent.config import Settings
from helloagent.llm import LLMClient
from tools import register_workspace_tools


def build_agent(
    settings: Settings,
    *,
    llm: LLMBackend | None = None,
    approver: Approver | None = None,
) -> Agent:
    """按配置装配可运行的 Agent。"""
    register_workspace_tools(settings.workspace_root)
    backend = LLMClient(settings) if llm is None else llm
    return Agent(
        backend,
        max_rounds=settings.max_rounds,
        workspace_root=settings.workspace_root,
        approver=approver,
    )
