# 多 Agent 与任务委派

> 一句话：多 Agent 通过 Manager（agents-as-tools）或 Handoffs 协作；它能提升并行与专业分工，但会显著增加协调、成本与追踪复杂度。

## 为什么需要

单个 Agent 的工具、指令与职责过多时，可能出现复杂条件分支或工具选择困难。多 Agent 可以把不同职责、工具面或安全策略隔离到独立 Agent 中，并通过委派或交接协作。

但多 Agent 也会增加 prompts、工具面、状态、权限与追踪成本，因此官方资料都建议先验证单 Agent，只有确实需要隔离时再拆分。

## 核心概念与工作机制

### 两种主要协作方式

| 方式 | 机制 | 控制权 |
|---|---|---|
| **Manager / Agents-as-Tools** | 中央 Manager 把专家 Agent 当工具调用，汇总结果并负责最终答复 | Manager 保留最终输出所有权 |
| **Handoffs（移交）** | 当前 Agent 把控制权与对话转交给专家 Agent | 专家接管后续处理与回复 |

OpenAI Agents SDK 同时提供 handoffs 与 multi-agent patterns 支持；选择时需明确谁负责最终结果、状态如何传递以及如何避免循环交接。

### Anthropic 的多 Agent 研究系统

Anthropic 的多 Agent 研究系统采用 **orchestrator-worker** 结构：

- lead agent 负责分析任务、制定策略并分派子任务；
- 多个 subagent 并行探索不同方向，拥有独立上下文；
- subagent 返回摘要，lead agent 综合结果；
- 适合需要广泛并行探索的研究类任务。

代价包括：token 消耗显著增加、协调与同步开销、重复工作与错误传播；对强依赖共享上下文或紧密协作的任务，单 Agent 往往更合适。

### 何时拆分 Agent

适合拆分的信号：

- 需要不同的 instructions 或角色职责；
- 需要不同的工具面（某些工具不应暴露给其他 Agent）；
- 需要不同的权限/审批策略；
- 需要不同的输出所有权；
- 单个 Agent 出现复杂 if-then-else 逻辑或工具过载。

## 设计与实现要点

- 明确每个 Agent 的职责、工具面、权限与输出所有权；
- 选择 Manager 还是 Handoffs：需要统一答复时优先 Manager；需要专门角色接管时用 Handoffs；
- 控制交接输入与过滤，避免循环移交与上下文无限增长；
- 为子任务设置预算、超时与最大轮数；
- 子 Agent 返回简洁摘要而不是完整轨迹；
- 全链路追踪与评测：记录委派、交接、成本与失败。

## 边界与常见误区

| 误区 | 问题 | 正确做法 |
|---|---|---|
| 简单任务也拆多 Agent | 协调与成本高于收益 | 先用单 Agent 验证 |
| 职责与所有权不清 | 互相推诿或重复工作 | 明确角色、工具与最终负责者 |
| 不做工具治理就拆 Agent | 工具选择问题被放大 | 先合并/改描述，再考虑拆分 |
| 子 Agent 返回全部中间结果 | 编排者上下文膨胀 | 返回摘要与必要证据 |
| 缺少追踪与预算 | 成本与失败难定位 | 全链路 trace 与预算护栏 |

## FAQ

1. Manager 和 Handoffs 有什么区别？
   Manager 把专家 Agent 当工具调用并保留最终答复所有权；Handoffs 把控制权与后续回复转交给专家 Agent。
2. Anthropic 的多 Agent 研究系统适合什么任务？
   需要广泛并行探索、子任务可拆分且结果可汇总的研究类任务。
3. 为什么不应过早拆分多 Agent？
   多 Agent 会增加 prompts、工具面、状态、权限与追踪成本，且协调开销可能超过收益。
4. 什么情况下应该拆分？
   需要不同 instructions、工具面、安全策略或输出所有权，且单 Agent 已难以可靠处理时。

## 参考来源

- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Handoffs — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/handoffs/)
- [Multi-agent patterns — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/multi_agent/)
- [How we built our multi-agent research system — Anthropic](https://www.anthropic.com/research/multi-agent-research-system)
- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
