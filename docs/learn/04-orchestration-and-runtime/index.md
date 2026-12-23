# 04 编排与运行时

> 一句话：编排与运行时决定 Agent 如何组织循环——何时调用模型、是否拆分步骤或角色、如何自检，以及何时停止。

## 本章定位

编排与运行时是 Agent 负责**控制与编排**的核心单元：

- 区分由代码固定流程的 **Workflow** 与由模型自主决策的 **Agent**；
- 说明常见的 workflow 模式与 Agent 循环；
- 介绍多 Agent 协作方式与适用边界；
- 规定停止条件、预算护栏与模式选型原则。

与 [00 Agent 与 Runtime](../00-agent-and-runtime/index.md) 的分工：00 建立 Runtime、循环与运行语义的全局概念；本章深入控制流如何组织与选型。它与 [03 工具与动作](../03-tools-and-actions/index.md) 正交：Function Calling 是行动协议，编排决定何时以及是否调用。

## 核心问题

1. Workflow 与 Agent 的本质区别是什么？何时应该用固定流程、何时让模型决定？
2. 单 Agent 循环的数据流是什么？有哪些明确的停止条件？
3. 常见的 workflow 模式与 Agent 控制方式有哪些？
4. 多 Agent 有哪些协作方式？何时应该拆分 Agent？
5. 如何根据任务结构、成本、延迟与可审计性选择模式？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [Agent 循环与停止条件](agent-loop-and-stop-conditions.md) | 单 Agent 循环、数据流、停止条件、轮数/预算护栏与错误处理 |
| [Workflow 与 Agent](workflows-vs-agents.md) | 两者区别；Prompt Chaining、Routing、Parallelization、Orchestrator-Workers、Evaluator-Optimizer |
| [Agent 控制模式](agent-control-patterns.md) | Agent 工具循环、Evaluator-Optimizer、Orchestrator-Workers 的机制与适用场景 |
| [多 Agent 与任务委派](multi-agent-and-delegation.md) | Manager / Agents-as-Tools、Handoffs、Anthropic 多 Agent 研究系统与成本 |
| [模式选型与组合](pattern-selection.md) | 选型维度、决策路径、组合原则与常见反模式 |

## 与相邻单元的关系

- **上游**：[00 整体视角](../00-agent-and-runtime/index.md) 提供 Runtime 与运行语义；[02 指令与上下文](../02-instructions-and-context/index.md) 决定每步模型输入；[03 工具与动作](../03-tools-and-actions/index.md) 提供工具协议；
- **下游**：[05 执行环境](../05-execution-environment/index.md) 承载动作执行；[06 状态与记忆](../06-state-and-memory/index.md) 管理循环状态；[07 护栏与安全](../07-guardrails-and-safety/index.md) 约束停止与审批；[08 观测与评测](../08-observability-and-evaluation/index.md) 记录与评估轨迹。

## 最小实现映射

最小 Agent 至少需要：

- 一个受最大轮数约束的模型-工具循环；
- 明确的停止条件：无工具调用即返回最终答复，或达到轮数/预算上限；
- 工具调用失败作为观察结果回传，系统级错误回滚本轮；
- 记录每步模型调用与工具调用，便于调试与评测；
- 从单 Agent 与简单模式开始，出现明确收益再增加复杂度。

## FAQ

1. Workflow 和 Agent 的核心区别是什么？
   Workflow 的控制流预先定义在代码中；Agent 的控制流由模型在循环中动态决定。前者可预测、可审计，后者适合开放且步骤不确定的任务。
2. 为什么建议从最简单的模式开始？
   复杂模式会增加延迟、成本和调试难度；如果一次模型调用、固定 workflow 或单 Agent 循环能解决，就不需要更复杂的编排。
3. 多 Agent 什么时候值得使用？
   当任务确实需要不同的 instructions、工具面、安全策略或输出所有权，并且拆分带来的收益超过协调与成本开销时。
4. 单 Agent 循环什么时候停止？
   模型给出无工具调用的最终答复；或达到最大轮数、预算、超时、护栏拦截、审批暂停、错误或取消。

## 参考来源

- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [Building agents with the Claude Agent SDK — Anthropic](https://claude.com/resources/articles/building-agents-with-the-claude-agent-sdk)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Running agents — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/running_agents/)
- [Multi-agent patterns — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/multi_agent/)

本章内容为基于 OpenAI / Anthropic 官方资料的整理与改写；如与官方最新文档不一致，以官方为准。
