# Token、上下文与成本

> 一句话：Token 是模型处理文本的计量单位，上下文窗口是单次调用输入与输出的总预算；预算分配直接影响可用信息、成本与延迟。

## 为什么需要

Agent 每次调用模型都要携带指令、历史消息、工具定义、工具结果与当前输入，这些内容都会占用上下文窗口并产生 Token 消耗与延迟。上下文管理不当会导致请求超限、关键信息被截断、成本上升，或者模型因信息过多而表现下降。

理解 Token、上下文窗口与预算，是设计上下文装配、历史管理、工具输出截断与模型选型的基础。

## 核心概念与工作机制

### Token 与上下文窗口

模型使用对应的 tokenizer 将文本切分为 Token 后处理；Token 不等于字符或单词，不同模型与语言的切分比例不同。上下文窗口是单次请求能够容纳的最大 Token 数，通常同时包含输入与输出，例如：

```text
输入（指令 + 历史 + 工具定义 + 工具结果 + 检索内容 + 当前输入）
+ 输出（本次回复与工具调用）
<= 上下文窗口
```

Anthropic 的 Context windows 文档说明上下文窗口包含输入与输出 Token；OpenAI Models 文档也列出各模型的上下文与输出限制。不同模型窗口大小与输出上限不同，应按具体模型核对。

### 上下文腐化（Context Rot）

上下文窗口大不代表可以无限塞满。Anthropic 的 Context Engineering 文章指出，上下文是有限资源：随着 Token 数量增加，模型准确回忆和利用其中信息的能力会下降，需要追求**最小的高信号 Token 集合**，而不是预加载所有可用信息。

### 成本与延迟

- 输入与输出 Token 都会计入用量，上下文越长，成本与处理延迟通常越高；
- Agent 的工具循环会每轮重新携带历史与工具定义，成本随轮数累积；
- 官方文档提供用量统计与成本控制建议；具体计费与缓存能力以各厂商当前文档为准。

## 设计与实现要点

- **先预留输出**：根据任务设置最大输出 Token，保证输入预算不超过 `上下文窗口 - 输出预留`。
- **工具输出有界**：在工具或网关层限制文件读取、搜索结果与 API 返回的长度，截断时标明并提供继续获取方式。
- **控制历史增长**：使用摘要压缩、上下文清理、滑动窗口或按需检索（见 [上下文工程](../02-instructions-and-context/context-engineering.md)）。
- **精简固定开销**：只暴露必要工具，保持工具描述与系统指令简洁清晰。
- **保留关键信息**：裁剪时保住系统约束、当前任务、未完成步骤与工具调用配对关系，不要静默丢弃。
- **统计与监控**：记录每轮输入/输出 Token、延迟与截断情况；用对应 tokenizer 或服务返回的 usage 统计，并留安全余量。
- **不把窗口当记忆**：窗口是单次调用的工作集，跨调用历史由状态管理维护。

## 边界与常见误区

| 误区 | 正确理解 |
|---|---|
| 上下文窗口就是“记忆” | 窗口是单次调用的工作集；跨调用需要程序维护历史 |
| 窗口越大效果越好 | 信息过多会增加成本、延迟并可能降低模型利用效果 |
| Token 等于单词或字符 | Token 由 tokenizer 决定，不同模型与语言比例不同 |
| 只算输入，忽略输出预留 | 输入与输出共享窗口，预留不足会失败或截断 |
| 超长就直接截断尾部 | 可能丢失约束或破坏工具配对；应按优先级和结构裁剪 |
| 把所有工具结果都放进上下文 | 应筛选、截断、按需加载，保持高信号 |

## FAQ

1. 如何估算一次调用的 Token 预算？
   先确定上下文窗口与最大输出，再统计或估算指令、工具定义、历史、工具结果与当前输入的 Token，确保总和不超过窗口并留余量。
2. 为什么上下文越长模型表现可能越差？
   上下文是有限资源，Token 越多模型准确回忆与利用信息的能力可能下降（context rot），噪声也会干扰判断。
3. 工具结果太大怎么办？
   在工具层限制输出并标明截断，提供偏移、过滤或分页继续获取；上下文组装时按优先级裁剪。
4. 如何降低 Agent 的 Token 成本？
   精简指令与工具描述、限制工具输出、压缩或清理历史、按需检索、减少不必要的循环轮数。
5. 为什么不能用字符数直接换算 Token？
   不同模型 tokenizer 对中文、英文、代码的切分差异很大；应使用对应模型统计并保留估算余量。

## 参考来源

- [Context windows — Anthropic](https://platform.claude.com/docs/en/build-with-claude/context-windows)
- [Effective context engineering for AI agents — Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Context editing — Anthropic](https://platform.claude.com/docs/en/build-with-claude/context-editing)
- [Models — OpenAI](https://developers.openai.com/api/docs/models)
- [Prompt engineering — OpenAI](https://developers.openai.com/api/docs/guides/prompt-engineering)
