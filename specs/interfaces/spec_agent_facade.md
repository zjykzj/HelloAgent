# Agent Facade:交互层与编排层的接口契约

> **Version:** v1.0 | **Last Updated:** 2026-12-17

## 1. 目的

定义交互层(CLI / Web / HTTP API)对编排层的**唯一依赖面**。
交互层不得 import 编排层内部实现,只通过本 facade 消费。

## 2. 类契约:Agent

| 方法 | 签名 | 说明 |
|---|---|---|
| `__init__` | `(llm: LLMClient \| None = None)` | llm 缺省时自建 LLMClient |
| `chat` | `(message: str) -> AgentResponse` | 处理一条用户消息,返回最终答复(可能包含多步工具调用) |
| `reset` | `() -> None` | 清空会话历史(保留系统提示词) |
| `history` | `() -> list[dict]` | 返回当前会话历史副本(调试用) |

异常:`chat` 达到最大工具调用轮数时抛 `AgentError`;LLM 调用失败不抛异常(返回错误文本,见 modules/spec_agent_loop.md)。

## 3. 回复协议:AgentResponse

| 字段 | 类型 | 说明 |
|---|---|---|
| text | str | 文本答复(必有):自然语言总结 / 澄清提问 |
| result | Any \| None | 结果块(可选):最后一轮**成功**工具调用的 ToolResult.data |
| steps | list[ToolCallRecord] | 过程记录:本轮每次工具调用的 name / arguments / result / elapsed |

语义要点:

- **文本与结构分离**:自然语言由 LLM 负责(text),结构化数据由工具负责(result),互不代替
- **澄清提问** = 无工具调用轮次的 text,不设独立字段
- **最后一轮工具失败时 result 为 None**(steps 仍完整保留)

## 4. 稳定性承诺

本契约是"换框架只改编排层"命题的验收基线:

- V2(framework/)必须提供与本契约一致的 Agent 兼容壳(Pi 包在内)
- 客观验收:`scratch/cli/` 零改动 + contracts/ 双跑全绿
- 变更规则:任何行为变更走 spec 先行(SDD),主版本号递增
