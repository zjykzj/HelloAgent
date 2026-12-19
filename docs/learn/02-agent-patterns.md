# 02 Agent 的常见模式与基础概念

> **你将学到**:Agent 的控制模式全景(ReAct、Plan-and-Execute、ReWOO、Reflection、Tree Search、Workflow、Multi-Agent)、
> 支撑概念(Function Calling、Memory、RAG、Planning、Guardrails、评测),以及 HelloAgent 当前处在哪一格。
> **前置知识**:读完 [01 什么是 Agent](01-what-is-an-agent.md)。**预计阅读**:15 分钟。

## 先分清:这些概念不在同一层

初学时很容易把所有热词放在一起比较,但它们其实分属不同层次:

| 层次 | 代表概念 | 回答的问题 |
|---|---|---|
| 控制模式 | ReAct、Plan-and-Execute、ReWOO、Reflection、LATS、Workflow、Multi-Agent | Agent 按什么流程做决策与迭代? |
| 协议与能力 | Function Calling、Tool Schema、MCP | 模型怎样提出调用、与工具交换结构化信息? |
| 知识与状态 | 上下文窗口、会话历史、长期记忆、RAG | 模型从哪里获得信息与状态? |
| 工程保障 | 权限、沙箱、护栏、HITL、可观测性、评测 | 怎么让系统安全、可控、可改进? |

所以:

- **ReAct 是一种控制模式**,不是 Agent 的全部;
- **Function Calling 是协议**,不是控制模式;
- **RAG 和 Memory 是知识/状态能力**,可以组合进任何控制模式;
- 实际工程很少只用一种模式,通常是组合使用。

## 常见控制模式

| 模式 | 核心思路 | 更适合的场景 | 主要代价 |
|---|---|---|---|
| **ReAct** | 推理与行动交替:Thought → Action → Observation → 再决策 | 路径不确定、短任务、实时交互 | 多次 LLM 调用;可能绕路或循环 |
| **Plan-and-Execute** | 先产出显式计划,再逐步执行;可按观察重规划 | 长任务、步骤清晰、需要审计 | 计划可能过时,需要重规划机制 |
| **ReWOO** | 先一次性规划出带占位符的工具调用(Reasoning Without Observation),再执行并填充结果 | 工具步骤可预先规划、希望减少 LLM 调用与延迟 | 对强依赖中间观察的任务不适用 |
| **Reflection / Reflexion** | 生成 → 自检/批评 → 修订,必要时重试 | 结果质量要求高、允许重试 | 增加调用次数与延迟 |
| **LATS / Tree Search** | 把推理视为树搜索:多路径探索、评估、回溯 | 复杂推理、需要多路径探索 | 成本与延迟最高 |
| **Workflow** | 用固定流程 / DAG 编排步骤,模型只负责部分节点 | 流程固定、强调稳定可控 | 灵活性低,不适合开放任务 |
| **Multi-Agent** | 多个角色分工、协作、辩论或汇总 | 跨专业、复杂协作任务 | 协调与通信成本高,调试困难 |

几点澄清:

- ReWOO 的核心价值是**把规划与执行拆开以减少 LLM 调用和 token**,不是因为"子任务独立"才用;
- Reflection 往往作为**关键节点的增强**而不必贯穿全程;
- Workflow 严格说更接近确定性编排,只有在节点内才使用模型决策;
- Tree Search / LATS 成本很高,通常只用于值得探索的复杂任务。

## 支撑概念

### Function Calling 与 ReAct 的关系

- **Function Calling** 是 Action / Observation 的结构化协议:模型返回工具名 + 参数,程序执行后回传结果;
- **ReAct** 是控制策略:推理与行动交替进行,看到观察结果再决定下一步;
- 早期的 ReAct 靠文本提示词输出 `Thought/Action/Observation` 再解析;
  现代实现通常用 Function Calling 承载 Action 与 Observation,更稳定。

### 上下文、记忆与 RAG

三者都影响"模型能看到什么",但职责不同:

| 概念 | 含义 | 例子 |
|---|---|---|
| 上下文窗口 / 工作记忆 | 单次模型调用能看到的全部输入 | 系统提示词、当前对话、工具 Schema |
| 会话记忆 | 跨请求保留的历史与产物 | 消息历史、JSONL 会话、`/compact` 摘要 |
| 长期记忆 | 跨会话保存的事实、偏好、经验 | 用户偏好、项目约定、历史结论 |
| RAG(检索增强生成) | 从外部知识库检索相关内容并放进上下文 | 文档切片、embedding、向量检索、重排 |

RAG 不是"训练模型",也不是"记忆"本身:它解决**外部知识获取与时效性问题**;
记忆解决**状态与经验保留问题**;两者都可以作为工具或上下文注入组合进 Agent。

### Planning

把任务拆成步骤、识别依赖、安排顺序,并根据结果调整计划。
Plan-and-Execute、ReWOO 都包含显式规划;ReAct 则把规划隐含在每一步推理里。

### 工具、权限与人类在环(HITL)

- 工具有 Schema 描述,模型只提出调用,运行时负责校验与执行;
- 副作用操作需要权限确认或沙箱隔离;
- 高风险节点可以引入人类确认(Human-in-the-Loop);
- 护栏负责轮数、预算、回滚等硬性边界。

### 可观测性与评测

- **可观测性**:记录每轮模型调用、工具参数/结果、耗时、token;
- **评测**:既看最终答案,也看执行轨迹(用了哪些工具、是否多绕路、是否越权);
- 单测用假 LLM 可以稳定覆盖循环、错误、权限等行为。

## 实践里怎么组合

典型组合:用 **Plan-and-Execute** 搭主流程,局部子任务用 **ReAct**,
关键节点加 **Reflection** 校验,再用 **RAG** 取资料、**Memory** 保存进度与偏好,
通过 **Tools** 执行动作,配合权限、护栏与日志评测。

但要注意:**模式越复杂,成本和调试难度越高**。
入门项目通常从最简单的 ReAct + 工具循环开始,确有需要再引入规划、反思或检索。

## HelloAgent 处于哪一格

| 能力 | 当前状态 | 说明 |
|---|---|---|
| Function Calling | ✅ | 工具 Schema + 结构化 `tool_calls` |
| ReAct 风格循环 | ✅ 基础版 | 推理与工具调用交替;显式思考默认关闭 |
| 工具与权限 | ✅ 基础版 | 6 个基础工具;只读自动允许,副作用确认 |
| 会话记忆 | ✅ 基础版 | 消息历史、JSONL 持久化、`/compact` 摘要 |
| Guardrails | ✅ 基础版 | 最大轮数、权限拒绝、失败/中断回滚、输入校验 |
| Plan-and-Execute / ReWOO | ❌ | 没有显式计划器;多步由模型在循环中自行决定 |
| Reflection / Reflexion | ❌ | 没有自检或修订节点 |
| LATS / Tree Search | ❌ | 没有多路径搜索 |
| Workflow 引擎 | ❌ | 自由对话式编排;仅本地斜杠命令是确定性路由 |
| Multi-Agent | ❌ | 单 Agent |
| 长期记忆 / RAG | ❌ | 只有静态 `CLAUDE.md` 项目约定,没有检索与向量存储 |
| 可观测性 / 评测 | ⚠️ 基础 | `--verbose` 工具过程与假 LLM 单测;暂无 trace 落盘与成本统计 |

本工程选择先把**最小闭环**做扎实:Function Calling + ReAct 式循环 + 工具 + 权限 + 会话 + 护栏。
理解了这条主线,再来看其他模式,就能清楚它们分别是在控制流程、记忆还是知识层做扩展。

## 自测与练习

1. ReAct 和 Function Calling 是同一层概念吗?各自回答什么问题?
2. 什么场景更适合 Plan-and-Execute 而不是 ReAct?
3. RAG、Memory、Context Window 三者有什么区别?
4. HelloAgent 当前实现了表中的哪些能力?如果要在循环中加入 Reflection,应该加在哪一步?
5. **练习**:为"自动定位并修复某个仓库的失败测试"设计一种模式组合,并说明每一步为什么需要该模式。

下一课:[03 Function Calling](03-function-calling.md)
