# 模式选型与组合

> 一句话：不存在万能模式；根据任务结构、可审计性、成本、延迟与风险，从最简单的可行模式开始，并只在评测显示收益时增加复杂度。

## 为什么需要

同一个任务可以用一次模型调用、固定 Workflow、单 Agent 循环或多 Agent 完成。不同模式在灵活性、可预测性、成本与延迟上差异很大。主流指南（Anthropic *Building Effective Agents*、OpenAI *A Practical Guide to Building Agents*）都建议：先尝试最简单的方案，只有在明确提升效果时才增加复杂度。

## 核心概念与工作机制

### 选型维度

| 维度 | 要问的问题 |
|---|---|
| 任务结构 | 步骤是否固定？能否预先枚举分支？ |
| 步骤依赖 | 下一步是否强依赖上一步观察结果？ |
| 可审计性 | 是否需要可预测、可追踪的固定路径？ |
| 成本与延迟 | 调用次数、token 与响应时间预算是否允许？ |
| 质量要求 | 是否需要评估与迭代修订？是否有验证信号？ |
| 风险 | 是否涉及副作用、权限与人工审批？ |

### 场景到模式

| 场景 | 更合适的模式 | 原因 |
|---|---|---|
| 步骤固定、规则稳定 | Workflow（如 Prompt Chaining / Routing） | 可预测、可控、易审计 |
| 独立子任务可并行 | Parallelization | 缩短延迟、汇总结果 |
| 子任务动态拆分与汇总 | Orchestrator-Workers | 由中心模型动态分解与综合 |
| 质量要求高且有评价信号 | Evaluator-Optimizer | 按标准迭代改进 |
| 路径不确定、需根据观察调整 | Agent 工具循环 | 模型动态决定下一步 |
| 需要不同职责、工具面或策略 | Multi-Agent（Manager 或 Handoffs） | 隔离指令、工具与权限 |

### 决策路径

```text
步骤是否固定? ── 是 ──> Workflow（提示链 / 路由 / 并行 / 编排者-工作者）
      │ 否
路径不确定、需要工具反馈? ── 是 ──> 单 Agent 工具循环
      │
质量要求高且有验证信号? ── 是 ──> 叠加 Evaluator-Optimizer
      │
确实需要不同职责/工具/策略? ── 是 ──> Multi-Agent（Manager / Handoffs）
```

### 组合原则

- Workflow 与 Agent 可以组合：固定流程包住需要动态决策的节点；
- Evaluator-Optimizer 可以作为关键步骤或失败后的增强；
- 工具协议、上下文工程、记忆、护栏与可观测性是横跨所有模式的能力，不是控制模式。

## 设计与实现要点

- **先简单后复杂**：优先一次模型调用、固定 Workflow 或单 Agent 循环；
- **显式控制流**：分支、循环、超时与兜底由代码表达，不藏在 prompt 里；
- **设置预算与停止条件**：限制轮数、调用次数、token、时间与费用；
- **用评测驱动选型**：比较任务成功率、步骤数、工具正确性、成本与延迟；
- **保留可审计性**：记录计划、工具调用、评估意见与停止原因；
- **高风险操作**：加入权限检查与人工审批，并做好状态恢复。

## 边界与常见误区

- 简单任务上 Multi-Agent 或复杂评估循环；
- 固定流程强行使用自主 Agent；
- 长任务只靠单次循环、没有计划与进度跟踪；
- 把 RAG / Memory / 工具误称为控制模式；
- 用提示词代替权限与护栏；
- 没有评测就不断加复杂度。

## FAQ

1. 如何判断该用 Workflow 还是 Agent？
   看步骤是否固定、是否需要根据中间结果动态调整；固定流程用 Workflow，开放且路径不确定用 Agent。
2. 什么时候需要 Multi-Agent？
   任务确实需要不同的 instructions、工具面、安全策略或输出所有权，且单 Agent 难以可靠处理时。
3. 如何验证模式选择是否合理？
   用评测比较成功率、步骤数、工具调用正确性、成本、延迟与安全性，确认复杂度带来实际收益。
4. 为什么不能只靠提示词控制流程？
   模型可能不遵守指令；复杂的控制流、兜底与权限应由代码和 Runtime 强制实现。

## 参考来源

- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Building agents — OpenAI](https://developers.openai.com/tracks/building-agents)
- [Multi-agent patterns — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/multi_agent/)
- [Running agents — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/running_agents/)
