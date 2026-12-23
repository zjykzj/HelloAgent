# 上下文与会话状态

> 一句话：会话状态保存跨回合的对话历史与运行结果；上下文窗口决定单次调用能看到多少，二者需要通过保存、编辑与压缩配合管理。

## 为什么需要

模型的每次调用只根据当前上下文工作，不会自动记住之前回合。Agent 需要：

- 在多轮对话中保留历史，让后续问题可以指代前文；
- 保存工具调用与结果，保证消息配对与状态一致；
- 在上下文接近上限时编辑、压缩或清理，避免超出窗口与成本失控；
- 在失败、暂停或重启后能够恢复会话。

## 核心概念与工作机制

### 上下文窗口与会话状态

- **上下文窗口（Context Window）**：单次模型调用能接收的最大 Token 数，包含系统提示词、历史消息、工具 Schema、工具结果与当前输入等。
- **会话状态（Session State）**：一次会话跨多个回合保留的历史、检查点与运行状态。
- **上下文工程（Context Engineering）**：在每一步模型调用前，选择与维护进入上下文的 Token 集合。

### OpenAI 的状态管理方式

- **Agents SDK Sessions**：Runner 在每个回合前加载已有会话历史，运行结束后保存新消息；实现可以是内存、SQLite 或其他存储。
- **Responses API conversation state**：常见方式包括使用 `previous_response_id` 由服务端维护前序上下文、手动回传历史 output items、或使用 Conversations API 持久化会话对象。
- **Context management / context strategies**：控制哪些历史消息、附件与工具结果进入后续模型调用。

### Anthropic 的上下文管理能力

- **Context windows**：说明模型上下文容量与 Token 使用方式。
- **Context editing**：按策略清理旧的工具结果或思考块，控制上下文增长。
- **Compaction**：在上下文达到阈值时对较早对话进行摘要，用摘要继续会话。
- **Context engineering**：通过压缩、工具结果清理、结构化笔记与按需检索管理长期运行 Agent 的上下文。

### 状态范围

| 状态类型 | 内容 | 是否发给模型 |
|---|---|---|
| 模型可见状态 | 系统提示词、对话历史、工具 Schema 与工具结果 | 是 |
| 运行时本地状态 | 检查点、配置、密钥、连接、待处理操作 | 否 |
| 持久化状态 | 保存到存储的会话历史与检查点 | 恢复时按需装配 |

## 设计与实现要点

- 选择**一种**状态续接策略并保持一致，避免同时混用 SDK 会话与服务端会话标识；
- 保存历史时保留工具调用与结果的配对关系，恢复时校验完整性；
- 为每个回合设置检查点，失败时回滚本轮新增消息；
- 使用上下文编辑或压缩控制长度，设置阈值并预留输出 Token；
- 持久化时避免写入密钥、凭据等敏感信息；
- 会话恢复与环境恢复分开处理。

## 边界与常见误区

- **把上下文窗口当持久存储**：窗口有限，历史需要运行时保存；
- **混用多种会话续接方式**：可能导致历史重复或状态不一致；
- **只保存 assistant 文本而丢弃工具调用**：恢复后消息配对不完整；
- **失败后不回滚**：留下悬挂工具调用污染后续请求；
- **无限追加历史**：Token 成本与延迟增长，模型准确利用信息的能力下降。

## FAQ

1. 上下文窗口与会话状态有什么区别？
   上下文窗口是单次调用可见的 Token 范围；会话状态是跨回合保存的历史与运行状态，需要按需装配进上下文。
2. OpenAI Agents SDK 的 Sessions 做什么？
   在每次运行前加载已有历史、运行结束后保存新消息，使多轮对话自动保持上下文。
3. Anthropic 的 context editing 和 compaction 有什么区别？
   context editing 按策略清理上下文中的特定内容（如旧工具结果）；compaction 将较早对话摘要为更短的上下文继续使用。
4. 会话历史保存时要注意什么？
   保存成对的消息并校验恢复后的配对关系；不要保存密钥与敏感本地上下文。
5. 为什么一个对话只建议使用一种续接策略？
   同时使用多种状态机制可能导致历史重复、覆盖或顺序错乱，难以保证一致性。

## 参考来源

- [Sessions — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/sessions/)
- [Conversation state — OpenAI API](https://developers.openai.com/api/docs/guides/conversation-state)
- [Context management — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/context/)
- [Context windows — Anthropic](https://platform.claude.com/docs/en/build-with-claude/context-windows)
- [Context editing — Anthropic](https://platform.claude.com/docs/en/build-with-claude/context-editing)
- [Compaction — Anthropic](https://platform.claude.com/docs/en/build-with-claude/compaction)
