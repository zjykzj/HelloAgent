"""阶段一核心库(从零手写):Agent 循环与 LLM 客户端封装。

对外接口:
- Agent / AgentError / AgentResponse / ToolCallRecord(scratch.core.agent)
- LLMClient / LLMReply / ToolCall(scratch.core.llm)
"""
from scratch.core.agent import Agent, AgentError, AgentResponse, ToolCallRecord  # noqa: F401
from scratch.core.llm import LLMClient, LLMReply, ToolCall  # noqa: F401
