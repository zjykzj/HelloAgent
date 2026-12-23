# Workflow 与 Agent

> 一句话：Workflow 用预定义代码路径编排模型与工具，Agent 让模型动态决定流程与工具使用；前者可预测，后者适合开放任务。

## 为什么需要

“用 LLM 做任务”并不等于“要做一个自主 Agent”。Anthropic 的 *Building Effective Agents* 把 agentic systems 区分为两类：

- **Workflow**：LLM 与工具按预先写好的代码路径运行；
- **Agent**：LLM 动态决定自己的流程与工具使用，直到完成任务。

混淆两者会导致两种问题：为固定流程强加自主 Agent，带来成本、延迟与不可控；或在需要灵活探索的任务里写死所有分支，导致系统脆弱。理解两者边界是模式选型的基础。

## 核心概念与工作机制

### Workflow 与 Agent 的对比

| 维度 | Workflow | Agent |
|---|---|---|
| 控制流归属 | 代码预先定义 | 模型在循环中动态决定 |
| 步骤数量 | 通常固定或可枚举 | 不确定，取决于观察结果 |
| 可预测性 | 高 | 较低 |
| 延迟与成本 | 通常更可控 | 随轮次增长，波动较大 |
| 适用任务 | 步骤清晰、规则稳定 | 开放、路径不确定、需要根据反馈调整 |
| 调试与审计 | 相对容易 | 需要轨迹观测与更强护栏 |
| 典型形式 | 五种 workflow 模式 | 带工具的模型循环、多 Agent |

### 五种常见 Workflow 模式

| 模式 | 机制 | 适用场景 | 注意点 |
|---|---|---|---|
| **Prompt Chaining** | 把任务拆成顺序步骤，步骤间可加入程序化检查（gate） | 步骤固定、可逐段验证 | 步骤划分与错误传播 |
| **Routing** | 先分类输入，再分派给专门的下游提示词/模型/流程 | 输入类型清晰、需专门处理 | 分类错误需兜底与澄清 |
| **Parallelization** | 独立子任务并行（sectioning）或重复采样投票（voting） | 可并行任务或需要多视角降低错误 | 成本增加、汇总逻辑 |
| **Orchestrator-Workers** | 中央模型动态拆解任务、分派给 workers 并综合结果 | 子任务数量/内容不确定 | 编排者瓶颈、上下文压缩 |
| **Evaluator-Optimizer** | 生成者产出，评估者批评，循环修订直到达标 | 质量要求高、有明确评价信号 | 成本、振荡与评估标准 |

> 这五种模式的控制流由代码固定，模型只负责局部生成或评估，因此属于 Workflow。

### Agent 的核心特征

Agent 通常由一个带工具的模型循环构成：

- 模型根据当前目标和观察结果决定下一步动作；
- 可以调用工具、读取结果、调整计划、请求人工输入；
- 直到满足停止条件（最终答复、轮数/预算上限、护栏拦截等）才结束。

模型拥有控制流决定权，因此需要更强的停止条件、状态管理与安全边界。

### OpenAI 的单/多 Agent 视角

OpenAI 的 *A Practical Guide to Building Agents* 将编排分为单 Agent 系统与多 Agent 系统：单 Agent 由一个模型与工具在循环中运行；多 Agent 通过 Manager（agents-as-tools）或 Handoffs 协作。应在单 Agent 无法可靠处理复杂分支或工具选择时再考虑拆分。

## 设计与实现要点

- **先问是否真的需要 Agent**：步骤是否固定？能否用一次模型调用、检索或简单 Workflow 解决？
- **显式控制流**：Workflow 中的分支、并行、循环、超时与兜底由代码明确表达；
- **步骤间校验**：在 Prompt Chaining、Routing 中加入程序化 gate，尽早发现错误；
- **可组合**：可以用 Workflow 包住 Agent，也可以在 Agent 中使用 Workflow 式工具；
- **成本与延迟**：设置调用次数、token 或时间预算；
- **可观测与评测**：Workflow 重点测各步骤与最终结果；Agent 还要评估轨迹、工具选择与停止行为。

## 边界与常见误区

| 误区 | 问题 | 正确做法 |
|---|---|---|
| 把所有任务都做成自主 Agent | 成本高、不可控、难审计 | 步骤固定时用 Workflow |
| 把 Workflow 叫成 Agent | 概念混淆，忽视控制流差异 | 明确控制流由代码还是模型决定 |
| 在 prompt 里描述所有分支 | 模型可能不遵守，难测试 | 分支与兜底放到代码中 |
| Routing 没有兜底 | 分类错误直接失败 | 提供默认路径或澄清机制 |
| 为简单任务引入多 Agent | 增加协调与调试成本 | 先用单 Agent/Workflow 验证 |

## FAQ

1. Workflow 和 Agent 的核心区别是什么？
   Workflow 的控制流预先定义在代码中；Agent 的控制流由模型动态决定。
2. 为什么建议从最简单的方案开始？
   复杂模式增加延迟、成本和调试难度；一次模型调用或简单 Workflow 能解决时不需要自主 Agent。
3. Orchestrator-Workers 和 Multi-Agent 有什么区别？
   Orchestrator-Workers 是预定义的 workflow 模式，由中央模型在固定框架内分派子任务；Multi-Agent 更强调具有独立指令/工具/策略的 Agent 之间协作与交接。
4. Evaluator-Optimizer 何时值得使用？
   当质量要求高、存在明确评价信号（测试、规则或评分器），且迭代能实际提升结果时。

## 参考来源

- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Building agents — OpenAI](https://developers.openai.com/tracks/building-agents)
- [Agents — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/agents/)
