# 06 状态与记忆

> 一句话：状态与记忆管理跨模型调用、跨回合、跨会话保存的上下文与信息，让多轮交互可继续、失败可恢复，并按需使用外部知识。

## 本章定位

本章对应核心单元 **状态与记忆（State & Memory）**。

模型本身不保存对话状态，每次调用只看到当前传入的上下文；因此需要由运行时管理：

- **上下文窗口 / 工作记忆**：单次模型调用可见的 Token；
- **会话状态**：一次会话跨多个回合保留的历史与运行状态；
- **长期记忆**：跨会话保存的事实、偏好与经验；
- **RAG / 外部知识**：从外部知识库检索内容并放入上下文。

与 [02 指令与上下文](../02-instructions-and-context/index.md) 的分工是：02 关注单次模型调用的上下文装配；本章关注跨调用、跨回合与跨会话的状态、持久化、压缩与知识检索。

本章内容为基于 OpenAI / Anthropic 官方资料的整理与改写；如与官方最新文档不一致，以官方为准。

## 核心问题

1. 上下文窗口、会话状态、长期记忆与 RAG 有什么区别？
2. 如何保存、恢复与续接会话历史？有哪些状态管理方式？
3. 上下文变长时，如何编辑、压缩与清理？
4. 长期记忆如何读写、更新与遗忘？与 RAG 有什么不同？
5. RAG 的基本流程、常见失败模式与实现要点是什么？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [上下文与会话状态](context-and-session-state.md) | 上下文窗口、会话历史、OpenAI Sessions 与 conversation state、Anthropic context editing / compaction、持久化与恢复 |
| [长期记忆](long-term-memory.md) | Anthropic Memory tool、跨会话记忆的写入与检索、记忆与 RAG 的区别、污染与隐私 |
| [RAG 检索增强生成](rag.md) | OpenAI File search、Anthropic Contextual retrieval、检索流程、引用、失败模式与评测 |

## 与相邻单元的关系

- **02 指令与上下文**：单次调用如何装配上下文；本章管理跨调用与跨会话的状态与知识。
- **04 编排与运行时**：循环与回合产生状态；本章定义如何保存、压缩与恢复。
- **07 护栏与安全**：记忆与检索内容可能包含不可信输入；需要隔离、数据边界与隐私控制。
- **08 观测与评测**：记忆与 RAG 的效果需要通过评测验证，避免过时或错误信息影响结果。

## 最小实现映射

最小 Agent 通常只需要：

- 进程内消息历史，跨回合保留对话；
- 按 `tool_call_id` 保持工具调用与结果配对；
- 失败时回滚本轮新增消息，保证历史一致；
- 对工具输出做有界截断，避免上下文膨胀；
- 不实现会话持久化、长期记忆与 RAG，但保留清晰边界以便后续扩展。

## FAQ

1. 上下文窗口就是记忆吗？
   不是。上下文窗口是单次调用可见的临时工作区；会话状态与长期记忆需要运行时主动保存和装配。
2. 会话恢复和环境恢复是一回事吗？
   不是。会话保存历史与运行状态；环境中的文件与进程有独立生命周期。
3. 长期记忆和 RAG 有什么区别？
   长期记忆保存 Agent 交互中形成的事实、偏好与经验；RAG 从外部知识库检索资料。两者可以组合，但解决的问题不同。
4. 上下文太长怎么办？
   可以使用上下文编辑、压缩/摘要、工具结果清理与按需检索等策略；具体能力以所用平台文档为准。
5. 最小 Agent 需要长期记忆或 RAG 吗？
   不需要。先保证消息历史与状态一致；有跨会话或外部知识需求时再按需引入。

## 参考来源

- [Sessions — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/sessions/)
- [Conversation state — OpenAI API](https://developers.openai.com/api/docs/guides/conversation-state)
- [Context management — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/context/)
- [Effective context engineering for AI agents — Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Context windows — Anthropic](https://platform.claude.com/docs/en/build-with-claude/context-windows)
- [Context editing — Anthropic](https://platform.claude.com/docs/en/build-with-claude/context-editing)
