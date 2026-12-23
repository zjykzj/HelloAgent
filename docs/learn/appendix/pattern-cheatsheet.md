# 模式选型速查

> 一页纸速查：按任务特征选择工作流或控制模式、叠加能力并规避常见反模式。

## 1. Workflow 与 Agent

| 维度 | Workflow（工作流） | Agent（自主代理） |
|---|---|---|
| 控制流 | 由代码预定义 | 由模型动态决定 |
| 可预测性 | 高 | 较低 |
| 适合任务 | 步骤清晰、稳定的流程 | 开放式、步骤数难预先确定的任务 |
| 成本/延迟 | 较低且可控 | 随步数增长，需要预算与停止条件 |
| 典型模式 | Prompt Chaining、Routing、Parallelization、Orchestrator-Workers、Evaluator-Optimizer | ReAct、Plan-and-Execute、ReWOO、Reflection、Tree Search、Multi-Agent |

原则：**从最简单的模式开始**；能用一次 LLM 调用或固定 Workflow 解决的问题，不引入自主 Agent 或复杂编排。

## 2. Workflow 模式速查

| 模式 | 做法 | 适用场景 |
|---|---|---|
| Prompt Chaining | 顺序拆解为多个模型调用，步骤间加程序化检查 | 步骤固定、可分段验证的任务 |
| Routing | 先分类输入，再分发到专门处理 | 输入类型多样、各自有专用流程 |
| Parallelization | 独立子任务并行（sectioning）或多次采样投票（voting） | 可拆分任务或需要提高一致性 |
| Orchestrator-Workers | 中央模型动态分解任务、委派 worker 并综合结果 | 子任务数量与内容事先不确定 |
| Evaluator-Optimizer | 生成者与评估者循环协作直到达标 | 有明确质量评估信号、可迭代优化 |

## 3. Agent 控制模式速查

| 场景 | 更合适的模式 | 原因 |
|---|---|---|
| 路径不确定、短任务、实时交互 | ReAct | 按观察结果逐步调整，灵活 |
| 长任务、步骤清晰、需要审计 | Plan-and-Execute | 显式计划可跟踪、可重规划 |
| 工具步骤可预先规划、想降低延迟/调用数 | ReWOO | 规划与执行分离，减少模型调用 |
| 结果质量要求高、允许重试 | Reflection / Reflexion | 自检与修订提升质量 |
| 复杂推理、需要多路径探索 | LATS / Tree Search | 多分支探索、评估、回溯 |
| 流程固定、强调稳定可控 | Workflow | 确定性、可审计、成本可控 |
| 跨专业、复杂协作任务 | Multi-Agent | 角色分工与并行 |

## 4. 决策流程

```text
步骤是否固定? ── 是 ──> Workflow
      │ 否
长任务/需审计? ── 是 ──> Plan-and-Execute（子步骤可内嵌 ReAct）
      │ 否
工具调用可预先规划? ── 是 ──> ReWOO
      │ 否
短任务/交互/路径不定? ── 是 ──> ReAct
      │
质量要求高且有验证信号? ── 是 ──> 叠加 Reflection
需要多路径探索且预算允许? ── 是 ──> LATS / Tree Search
真的需要多个独立角色? ── 是 ──> Multi-Agent
```

## 5. 能力叠加（与模式正交）

| 能力 | 作用 | 常见组合方式 |
|---|---|---|
| Tools / Function Calling | 执行动作、获取结果 | 所有模式的基础 |
| Context Engineering | 在预算内提供高信号上下文 | 覆盖每一步模型调用 |
| RAG | 获取外部知识 | 作为工具或上下文预处理 |
| Memory / State | 保存会话与长期状态 | 上下文注入 + 读写策略 |
| Reflection | 质量检查与修订 | 关键节点/失败后 |
| Guardrails / Permissions | 安全与边界 | 包裹整个流程 |
| Observability / Evaluation | 可诊断、可回归 | 全流程覆盖 |

## 6. 权衡对照

| 模式 | 灵活性 | 可审计性 | 成本 | 延迟 | 实现复杂度 |
|---|---|---|---|---|---|
| Workflow | 低 | 高 | 低～中 | 低 | 低 |
| ReAct | 高 | 中 | 中 | 中 | 低 |
| Plan-and-Execute | 中高 | 高 | 中高 | 中 | 中 |
| ReWOO | 中 | 中高 | 中低 | 中低 | 中 |
| Reflection | 取决于基模式 | 中 | 高 | 高 | 中 |
| Tree Search / LATS | 高 | 中 | 很高 | 很高 | 高 |
| Multi-Agent | 高 | 低～中 | 高 | 高 | 很高 |

## 7. 常见反模式

- 简单任务上 Multi-Agent / LATS；
- 固定流程强行用自主 Agent；
- 长任务只靠 ReAct、无计划与进度状态；
- 把 RAG / Memory 当作控制模式；
- 用提示词代替权限与护栏；
- 没有评测就不断加复杂度。

## 8. 组合示例

**自动修复失败测试**

```text
Plan-and-Execute(定位 → 复现 → 修改 → 验证)
  ├── 定位/修改子步骤: ReAct + Tools(Read/Edit/Bash/Grep)
  ├── 验证节点: 确定性测试 + Reflection(失败时分析原因)
  ├── 上下文: 项目约定 + 必要文件内容（按需读取）
  └── 权限与日志: 副作用确认 + 全流程 trace
```

**企业知识问答**

```text
Workflow / ReAct + RAG
  ├── 检索工具: 文档召回 + 重排 + 引用
  ├── 长期记忆: 用户偏好与历史结论
  ├── 无依据时拒答/澄清
  └── 评测: 检索召回 + 回答忠实度
```
