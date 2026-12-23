# Agent 控制模式

> 一句话：Agent 侧的控制模式主要分为工具循环、Evaluator-Optimizer（生成-评估-修订）与 Orchestrator-Workers（中心编排者-工作者）；它们可以与固定 Workflow 组合使用。

## 为什么需要

同样的模型与工具，可以按不同方式组织：边做边看、先生成再评估、或拆给多个子任务执行。不同模式在灵活性、成本、延迟与质量控制上各有取舍，必须根据任务结构选择。

## 核心概念与工作机制

### 1. 工具循环（Agent Loop）

- 模型接收目标、上下文与工具，决定下一步行动；
- 需要工具时返回调用请求，运行时执行并回传观察结果；
- 模型根据结果调整，直到给出最终答复或满足停止条件。

这是最基础的 Agent 控制方式，适合路径不确定、需要根据中间结果调整的短到中等任务。关键设计点：最大轮数、预算/超时、工具错误作为观察、状态一致性。

### 2. Evaluator-Optimizer（生成-评估-修订）

- 一个模型（或角色）负责生成内容；
- 另一个评估者按明确标准批评或打分；
- 循环修订直到满足标准或达到重试上限。

适合质量要求高、存在明确评价信号（测试、规则、评分器）的任务。需要注意评估成本、自我偏见与振荡，最好结合外部验证信号与停止条件。

### 3. Orchestrator-Workers（中心编排者-工作者）

- 中央模型根据任务动态拆解子任务；
- 把子任务交给 worker（模型调用、子 Agent 或工具）执行；
- 汇总结果并决定是否继续拆解。

适合子任务数量与内容事先不确定、但需要集中协调的任务。关键设计点：编排者的上下文与预算、worker 结果摘要与压缩、失败传播与兜底。

### 模式之间的关系

- 这些模式可以嵌套与组合：例如 Orchestrator-Workers 的某个 worker 内部使用工具循环；Evaluator-Optimizer 可以在关键节点叠加；
- 可与固定 Workflow 组合：Workflow 决定流程骨架，Agent 模式负责需要动态决策的节点；
- 多 Agent 协作（Manager / Handoffs）在 [多 Agent 与任务委派](multi-agent-and-delegation.md) 中单独讨论。

## 设计与实现要点

- **从最简单模式开始**：优先工具循环或固定 Workflow；只有在评测显示明确收益时才引入评估循环或中心编排；
- **显式预算与停止**：为每种模式设置轮数、调用次数、token 或时间上限；
- **外部验证**：Evaluator-Optimizer 尽量结合测试、规则或工具反馈，而非只靠模型自评；
- **状态与观测**：保存计划、评估意见与子任务结果，便于审计、恢复与调试；
- **失败语义**：工具失败作为观察进入循环；系统级错误按策略中断与恢复。

## 边界与常见误区

- 没有预算与停止条件的无限评估/循环；
- 只用模型自评作为唯一质量信号；
- 编排者把全部中间结果塞进上下文导致膨胀；
- 简单任务过度使用评估循环或中心编排；
- 把控制模式与工具协议混为一谈（两者正交）。

## FAQ

1. 最基础的 Agent 控制模式是什么？
   工具循环：模型决定下一步、运行时执行工具并回传结果，模型继续直到停止条件。
2. Evaluator-Optimizer 适合什么任务？
   质量要求高、有明确评价标准或验证信号、且迭代能实际提升结果的任务。
3. Orchestrator-Workers 的主要成本在哪里？
   编排者的上下文与调用开销、worker 结果汇总、失败传播与整体延迟。
4. 这些模式能组合吗？
   能。模式之间可以嵌套，也可以与固定 Workflow 组合，关键是明确控制流归属与预算。

## 参考来源

- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Building agents — OpenAI](https://developers.openai.com/tracks/building-agents)
- [Running agents — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/running_agents/)
- [Multi-agent patterns — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/multi_agent/)
