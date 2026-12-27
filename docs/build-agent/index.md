# 构建 Agent

> 以可运行实现为主线的 Agent 入门课程：每个主题交付一个完整可运行的 Agent，从能力与架构出发，逐单元讲清原理与实现。

## 课程定位

本课程从 **Agent 能解决什么问题、使用者能获得什么功能** 出发，每个主题完成一个可运行、可验证的 Agent 实现，并沿主题逐步增加能力。

课程按**实现产物**组织内容，而不是先铺开全部理论：

- 先说明这一版 Agent 对外提供什么功能、明确不做什么；
- 再设计它的架构，说明由哪些单元构成、如何协作；
- 然后逐单元讲解所需原理与实现要点；
- 最后组装、测试并验收。

每个主题对应一个代码大版本的 Agent 能力范围；同一大版本内的小版本只做实现与交互优化，不扩张 Agent 能力，也不改写主题正文。

每个主题都遵循同一结构，读者始终知道“现在学的内容服务于哪项能力”。

## 主题统一结构

每个主题分为三篇：

| 篇 | 回答的问题 | 内容 |
|---|---|---|
| 第一篇 能力与架构 | 使用者能做什么？开发者怎么拆？ | 使用场景、功能清单、边界与非目标；单元划分、职责边界、数据流、依赖方向、接口约定 |
| 第二篇 单元原理 | 每个单元为什么存在、怎么工作？ | 职责边界、核心概念、工作机制、最小实现要点、常见错误、官方依据 |
| 第三篇 组装与验证 | 怎么证明实现可用？ | 实现顺序、失败路径、确定性测试、验收场景、完成检查清单、后续边界 |

## 当前主题

| 主题 | 交付目标 | 状态 |
|---|---|---|
| [01 最小 Agent 实现](01-minimal-agent/index.md) | 在终端里连续提问、可按需使用工具的最小 Agent | 已提供 |
| [02 工作区 Agent 实现](02-workspace-agent/index.md) | 在指定工作区内读写文件、修改前需确认的工作区 Agent | 已提供 |
| [03 有记忆的 Agent 实现](03-memory-agent/index.md) | 自动保存与恢复 UUID 会话、支持 `/compact` 与上下文用量提示的 Agent | 已提供 |
| [04 可执行命令的 Agent 实现](04-command-agent/index.md) | 在固定初始工作目录中非交互执行命令、保持/重置工作目录、限制超时输出并逐次确认的 Agent | 已提供 |

后续主题将在此基础上递增能力；每个主题仍然是一个完整可运行的 Agent。

## 参考来源与实现边界

- 本课程的概念、协议与工程原则基于 OpenAI 与 Anthropic 的官方文档、指南和工程文章整理与改写；
- 官方资料并不规定唯一的模块划分或代码架构，课程中的单元划分与接口形状属于**教学参考实现选择**，会与官方规范区分说明；
- 每篇文档末尾列出对应的官方参考来源；如与官方最新文档不一致，以官方为准。

## 阅读建议

1. 先读当前主题的[能力与边界](01-minimal-agent/01-capabilities.md)，明确这一版 Agent 对外提供什么功能；
2. 再读[架构与单元](01-minimal-agent/02-architecture.md)，建立开发层面的整体结构；
3. 按单元顺序阅读第二篇，理解每个单元的原理与最小实现要点；
4. 最后按[组装、测试与边界](01-minimal-agent/08-assembly-and-testing.md)实现并验收；
5. 实现语言与框架不限；接口以行为约定描述，代码片段仅用于说明职责与数据流。

## 参考来源

- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [Building agents — OpenAI](https://developers.openai.com/tracks/building-agents)
- [Agent SDK overview — Anthropic](https://code.claude.com/docs/en/agent-sdk/overview)
