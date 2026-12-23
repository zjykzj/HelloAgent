# 00 Agent 与 Runtime

> 一句话：先建立 Agent 由什么构成、能力边界由什么决定、由谁负责让它运行起来的整体视角，再进入各个核心单元的细节。

## 本章定位

本章是全书的总览。后续 01–08 章分别深入 8 个核心单元，本章先回答一个更基础的问题：**这些单元如何共同组成一个 Agent，以及谁负责让它们协同运行。**

核心区分：

- **Agent** 定义“扮演什么角色、拥有哪些能力、受哪些约束”；
- **Runtime** 决定“如何运行、实际允许发生什么”；
- **模型**负责提出动作建议，Runtime 负责校验、授权与执行。

没有这个视角，容易把 Agent 等同于“模型 + 提示词”，忽略循环、状态、工具执行与安全边界分别归谁负责。

## 核心问题

1. Agent 由什么构成？它的实际能力范围由哪些因素决定？
2. Runtime 是什么、承担哪些职责？为什么不能把它当成可有可无的胶水代码？
3. Agent 与 Runtime 为什么要区分？循环、状态、工具执行和执行环境分别归谁？
4. Run、Turn、Session、State、Event 等运行语义如何区分？
5. 应用自管循环、应用内 SDK、托管服务这些运行形态有哪些取舍？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [Agent 的组件架构](agent-architecture.md) | Agent 的组成、能力边界、模型 / Agent / Runtime 的关系、本地上下文与模型上下文 |
| [Runtime 循环与职责归属](runtime-loop-and-ownership.md) | Runtime 的核心职责、执行循环总览、三种典型运行形态与选型 |
| [运行语义：Run / Turn / Session](run-turn-session.md) | 运行相关术语、停止条件、暂停与失败的区别、会话生命周期 |

## 与相邻单元的关系

- **01 模型**：模型是 Agent 的推理引擎，但只输出文本或工具调用建议；
- **02 指令与上下文**：instructions 与上下文共同限定模型每次能看到什么；
- **03 工具与动作**：工具是 Agent 能力的延伸，Runtime 负责校验与调度；
- **04 编排与运行时**：本章建立循环的总览概念，04 章深入控制流组织与模式选择；
- **05 执行环境**：执行环境是动作实际发生的位置，本章只做总览；
- **06 状态与记忆**：状态与会话的持久化、恢复策略由 06 章展开；
- **07 护栏与安全**：权限、审批、预算等边界在 Runtime 中强制执行；
- **08 观测与评测**：Runtime 产出事件与调用记录，是可观测性的数据来源。

## 最小实现映射

一个最小 Agent Runtime 至少需要做到：

- 加载配置并校验必需项；
- 维护消息历史；
- 装配系统提示词、历史与工具 Schema，调用模型；
- 解析文本与 `tool_calls`，通过工具网关校验并执行工具；
- 将工具结果按 `tool_call_id` 回传历史并继续循环；
- 设置明确的停止条件与最大轮数护栏；
- 失败时保证历史一致、可继续对话；
- 只通过公开入口向交互层暴露能力。

## FAQ

1. 这一章讲什么？
   讲 Agent 与 Runtime 的整体概念：Agent 的组成与能力边界、Runtime 的职责与运行形态、Run / Turn / Session 等运行语义。
2. 为什么在学模型、上下文、工具之前先了解 Agent 与 Runtime？
   因为 Agent 不只是“模型 + 工具调用”，还涉及谁拥有循环、状态存在哪里、工具和环境在哪里执行，以及权限与安全边界由谁落实。
3. Agent 和 Runtime 的关系是什么？
   Agent 是配置与能力定义，Runtime 是承载并执行它的系统；模型负责提出动作建议，Runtime 负责校验、授权与执行。
4. 一个 Agent 的能力范围由什么决定？
   由模型能力、instructions、工具集合、权限/审批、执行环境和上下文预算共同划定的交集决定。
5. 为什么不应该一上来就做多 Agent？
   每增加一个 Agent 都会增加 instructions、工具面、状态、权限策略与追踪成本；应先用单 Agent 验证任务，只有确实需要职责隔离时再拆分。

## 参考来源

本章内容为基于 OpenAI / Anthropic 官方资料的整理与改写；如与官方最新文档不一致，以官方为准。

- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [Building agents with the Claude Agent SDK — Anthropic](https://claude.com/resources/articles/building-agents-with-the-claude-agent-sdk)
- [Agent SDK overview — Anthropic](https://code.claude.com/docs/en/agent-sdk/overview)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Building agents — OpenAI](https://developers.openai.com/tracks/building-agents)
- [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/)
