# 02 指令与上下文

> 一句话：指令与上下文决定模型每次调用能看到什么、遵循什么，是 Agent 行为的直接输入。

## 本章定位

本章对应 Agent 架构中的核心单元 **指令与上下文（Instructions & Context）**。

模型每次调用只能依赖本次请求携带的内容：系统/开发者指令定义角色、任务、约束与输出要求；上下文承载历史消息、工具定义、工具结果、检索内容与当前输入。如何设计指令层次、组织上下文，并在有限上下文预算内筛选高信号信息，直接决定模型表现与 Agent 稳定性。

## 核心问题

1. 系统/开发者/用户指令如何分层？系统提示词应写到什么颗粒度？
2. 一次模型调用的上下文包含哪些部分？如何分配输入与输出预算？
3. 上下文过长或噪声过多时，官方推荐哪些管理与清理策略？
4. 静态指令与动态指令如何区分和构造？
5. 为什么 instructions 只是软约束，哪些边界必须由代码保证？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [Prompt 与指令层次](prompts-and-instructions.md) | 消息角色、指令层次、系统提示词设计（right altitude）、静态/动态 instructions、软约束与硬约束 |
| [上下文组成与预算](context-composition.md) | 上下文组成、Token 预算、工具结果与历史管理、截断与压缩 |
| [上下文工程](context-engineering.md) | 上下文工程定义与原则；compaction、context editing、按需检索、结构化笔记、子 Agent 隔离 |

## 与相邻单元的关系

- **模型（01）**：指令与上下文是模型调用的直接输入；上下文窗口与 Token 预算由模型能力决定。
- **工具与动作（03）**：工具定义与工具结果属于上下文；工具描述质量影响模型选择与参数生成。
- **编排与运行时（04）**：编排循环决定何时装配上下文、何时压缩历史以及回传哪些工具结果。
- **状态与记忆（06）**：历史消息、会话状态、长期记忆与 RAG 为上下文提供内容；本章关注单次调用的上下文装配。
- **护栏与安全（07）**：工具结果与外部内容是数据而非指令，可能携带提示注入；安全边界必须由代码与 Runtime 强制执行。

## 最小实现映射

最小 Agent 在“指令与上下文”单元上至少需要：

- 构造系统提示词：角色、任务约束、输出要求与安全的运行时信息；
- 维护消息历史，每次调用把历史与工具定义一起传给模型；
- 为输出预留 Token，必要时截断或压缩历史与工具输出；
- 明确区分指令与外部数据，避免把密钥或本地上下文写入提示词；
- 不把安全与权限寄托在指令上，而由代码实现。

## FAQ

1. Prompt 工程与上下文工程是什么关系？
   Prompt 工程侧重指令与提示词的写法；上下文工程管理模型推理时全部可见信息（指令、历史、工具定义、工具结果、检索内容等）的筛选与维护。
2. 为什么系统提示词不是越长越好？
   冗长、重复或冲突的指令会占用预算并干扰模型；官方建议写出清晰目标与边界，保持合适的颗粒度与稳定性。
3. 工具结果应该放在什么位置、如何对待？
   工具结果是外部数据，应通过明确的消息结构或标记与指令区分；进入上下文前应截断、过滤并校验。
4. 多轮对话的历史要全部保留吗？
   不一定。官方文档提供 compaction、context editing、按需检索与结构化笔记等策略，可在保留关键状态的同时控制上下文长度。
5. 为什么“提示词写清楚就安全了”是错的？
   模型可能忽略指令或受提示注入影响；参数校验、权限、审批、沙箱与预算护栏必须在代码中强制执行。

## 参考来源

- [Effective context engineering for AI agents — Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Prompt engineering overview — Anthropic](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/overview)
- [Context windows — Anthropic](https://platform.claude.com/docs/en/build-with-claude/context-windows)
- [Prompt engineering — OpenAI](https://developers.openai.com/api/docs/guides/prompt-engineering)
- [Conversation state — OpenAI](https://developers.openai.com/api/docs/guides/conversation-state)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)

> 本章内容为基于 OpenAI / Anthropic 官方资料的整理与改写；如与官方最新文档不一致，以官方为准。
