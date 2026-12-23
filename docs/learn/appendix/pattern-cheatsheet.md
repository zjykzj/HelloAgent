# 模式选型速查

> 基于 OpenAI 与 Anthropic 官方资料整理的工作流与 Agent 模式选型速查。

## 1. Workflow 与 Agent

| 维度 | Workflow（工作流） | Agent（自主代理） |
|---|---|---|
| 控制流 | 由代码预定义 | 由模型在循环中动态决定 |
| 可预测性 | 高 | 较低 |
| 适合任务 | 步骤清晰、稳定的流程 | 开放式、步骤数难预先确定的任务 |
| 成本/延迟 | 较可控 | 随轮次增长，需要预算与停止条件 |
| 典型形态 | Prompt Chaining、Routing、Parallelization、Orchestrator-Workers、Evaluator-Optimizer | 带工具循环的 Agent、多 Agent 协作 |

原则：**从最简单的方案开始**；能用一次模型调用、检索或固定 Workflow 解决的，不引入自主 Agent。

## 2. Workflow 模式速查

| 模式 | 做法 | 适用场景 |
|---|---|---|
| Prompt Chaining | 顺序拆解为多个模型调用，步骤间加程序化检查 | 步骤固定、可分段验证的任务 |
| Routing | 先分类输入，再分派到专门流程 | 输入类型多样、各有专用处理 |
| Parallelization | 并行执行独立子任务（sectioning）或多次采样投票（voting） | 可拆分任务或需要提高一致性 |
| Orchestrator-Workers | 中央模型动态分解任务、委派 worker 并综合结果 | 子任务数量与内容事先不确定 |
| Evaluator-Optimizer | 生成者与评估者循环协作直到达标 | 有明确评价信号、可迭代优化 |

## 3. Agent 循环与停止条件

Agent 由模型在循环中决定下一步动作：

```text
准备上下文 → 调用模型 → 有 tool_calls？
  ├── 是：执行工具 → 结果回传上下文 → 下一轮
  └── 否：返回最终答复 → 结束
```

常见停止条件：最终答复且无待处理工具；达到最大轮数/预算/超时；护栏拦截；等待人工审批；不可恢复错误或用户取消。

## 4. Multi-Agent 协作

| 方式 | 做法 | 适用情况 |
|---|---|---|
| Manager / Agents-as-Tools | 主 Agent 保留最终答复所有权，把专家 Agent 当作受限能力调用 | 由中心协调多个专家能力 |
| Handoffs | 把控制权与会话转交给专家 Agent | 不同职责需要独立 instructions/工具/策略 |
| Orchestrator-Workers（Anthropic） | 主 Agent 分解任务给并行子 Agent，最后综合结果 | 可并行的研究/检索类子任务 |

拆分前先确认确有需要：每个新增 Agent 都会增加 prompts、工具面、状态、权限策略与追踪成本。

## 5. 决策流程

```text
一次模型调用 + 检索/示例能解决? ── 是 ──> 单次调用
      │ 否
步骤固定/可预先编排? ── 是 ──> Workflow（选择上表模式）
      │ 否
需要工具反馈、路径不确定? ── 是 ──> 单 Agent 工具循环
      │
质量要求高且有验证信号? ── 是 ──> 叠加 Evaluator-Optimizer
确实需要多个独立角色/工具/策略? ── 是 ──> Multi-Agent（Manager 或 Handoffs）
```

## 6. 常见反模式

- 简单任务上 Multi-Agent 或复杂编排；
- 固定流程强行用自主 Agent；
- 用提示词代替权限与护栏；
- 没有预算、轮数上限与停止条件；
- 没有评测就不断加复杂度；
- 把提示词约束当成安全边界。

## 参考来源

- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [Multi-agent research system — Anthropic](https://www.anthropic.com/research/multi-agent-research-system)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Multi-agent patterns — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/multi_agent/)
- [Handoffs — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/handoffs/)
