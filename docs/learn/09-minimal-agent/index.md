# 09 最小 Agent 工程

> 一句话：把前八章的核心单元组装成一个可运行、可测试、可扩展的最小 Agent：模块边界清晰、循环状态一致、失败可回滚、行为可重复验证。

## 本章定位

前八章分别讲解了 Agent 的核心单元；本章是**实现总装**，回答如何把这些单元组织成一个完整程序：

- 模块如何划分，依赖方向是什么；
- 一次请求在系统中如何流动；
- 循环必须遵守哪些不变量；
- 按什么顺序实现、用什么方式测试；
- 怎样判断一个最小 Agent 已经可用。

本章讨论通用实现逻辑，不绑定具体语言、框架或类名；精确接口以具体工程的契约为准。本章的参考架构与检查清单是**综合 OpenAI 与 Anthropic 官方指南及 SDK 实践的教学整理**，不是某一家官方规定的唯一结构。

## 核心问题

1. 最小 Agent 需要哪些模块？每个模块负责什么、不负责什么？
2. 模块之间应该保持怎样的依赖方向与契约？
3. 一次用户请求的完整数据流是什么？循环何时继续、何时停止？
4. 失败、超轮数、非法输入时如何保持历史一致？
5. 如何用确定性测试覆盖 Agent 行为，并给出验收标准？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [参考架构与模块边界](reference-architecture.md) | 五个核心模块、职责边界、单向依赖、契约形状、常见架构错误 |
| [循环、状态与不变量](agent-loop-and-invariants.md) | 回合数据流、循环伪代码、必须保持的不变量、错误分层、状态范围 |
| [实现顺序与测试策略](implementation-and-testing.md) | 增量实现顺序、确定性测试矩阵、完成检查清单、扩展检查清单、反模式 |

## 与相邻单元的关系

- **00 整体视角**：提供 Runtime 与运行语义的概念基础；
- **01 模型**：对应模型客户端与上下文装配；
- **02 指令与上下文**：对应系统提示词、历史与工具 Schema 的组织；
- **03 工具与动作**：对应工具契约、网关与 `tool` 消息协议；
- **04 编排与运行时**：对应循环的组织方式与停止条件；
- **05 执行环境**：对应工具实际执行位置与环境隔离；
- **06 状态与记忆**：对应消息历史、检查点与回滚；
- **07 护栏与安全**：对应错误分层、权限边界与轮数护栏；
- **08 观测与评测**：对应调用记录、可观测性与确定性测试。

## 最小实现映射

最小可用 Agent 应当具备：

- 配置加载与启动校验；
- 非流式模型调用，解析文本与 `tool_calls`；
- 工具契约与网关：注册、Schema 汇总、按名调度、失败兜底；
- 至少一个可独立测试的工具；
- 受护栏约束的循环：历史、多步工具调用、最大轮数、失败回滚；
- 最小交互前端：输入循环、最终回复、错误后继续；
- 确定性测试覆盖配置、解析、工具、循环、回滚与前端。

## FAQ

1. 这一章和前面八章是什么关系？
   前面八章按核心单元讲概念、机制与取舍；本章把它们串成完整实现：模块边界、数据流、不变量、错误处理与测试。
2. 学完这一章就能直接写代码吗？
   能获得编写最小 Agent 所需的通用实现逻辑和检查清单；具体接口签名与行为细节应参考对应工程的契约文档。
3. 为什么这一章不绑定具体类名和函数签名？
   原理书要长期稳定；类名与签名会随版本调整。把契约放在具体工程中，可以避免文档重复和过期。
4. 最小 Agent 可以省掉哪些东西？
   可以按范围省掉多 Agent、长期记忆、RAG、复杂规划、流式与持久化；但不能省掉输入校验、工具契约、明确停止条件、失败状态一致性与可重复测试。

## 参考来源

本章内容为基于 OpenAI / Anthropic 官方资料的整理与改写；如与官方最新文档不一致，以官方为准。

- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [OpenAI Agents SDK — Quickstart](https://openai.github.io/openai-agents-python/quickstart/)
- [OpenAI Agents SDK — Agents](https://openai.github.io/openai-agents-python/agents/)
- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [Building agents with the Claude Agent SDK — Anthropic](https://claude.com/resources/articles/building-agents-with-the-claude-agent-sdk)
- [Agent SDK overview — Anthropic](https://code.claude.com/docs/en/agent-sdk/overview)
