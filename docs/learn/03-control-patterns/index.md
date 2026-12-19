# 03 控制模式

> 本章比较常见控制模式的工作机制、适用场景与代价，并给出选型与组合方法。

控制模式（Agent 架构模式）决定了：

- 模型何时被调用、调用多少次；
- 是否先制定显式计划，何时重新规划；
- 是否有自检、反思、多路径探索；
- 哪些步骤由模型决定、哪些由固定流程决定；
- 是否拆分为多个角色协作。

## 本章内容

| 小节 | 模式 | 一句话核心 |
|---|---|---|
| [ReAct](react.md) | ReAct | 推理与行动交替，看到观察结果后再决策 |
| [Plan-and-Execute](plan-and-execute.md) | Plan-and-Execute | 先显式规划，再逐步执行，必要时重规划 |
| [ReWOO](rewoo.md) | ReWOO | 先规划带占位符的工具调用，再执行填充，减少模型调用 |
| [Reflection / Reflexion](reflection.md) | Reflection | 生成后批评、修订，必要时重试 |
| [Workflow](workflow.md) | Workflow | 固定流程/DAG，模型只在部分节点参与 |
| [Multi-Agent](multi-agent.md) | Multi-Agent | 多角色分工协作 |
| [Tree Search / LATS](tree-search.md) | 树搜索 | 多路径探索、评估与回溯 |
| [模式选型与组合](selection.md) | 选型 | 模式选型与组合方法 |

## 三个核心原则

1. **模式位于控制层**，工具与 Function Calling 位于行动层（见 [02 工具与行动](../02-tools-and-action/index.md)），RAG 与 Memory 位于知识层（见 [04 记忆与知识](../04-memory-and-knowledge/index.md)），各层能力可以自由组合；
2. **不存在万能模式**：控制模式是在灵活性、可审计性、成本、延迟与质量之间进行权衡；
3. **从最简单的模式开始**：能用固定 Workflow 或基础 ReAct 解决的问题，在缺乏明确收益时不应优先采用 Multi-Agent 或树搜索。

## FAQ

1. ReAct 与 Plan-and-Execute 的核心区别是什么？
    - ReAct 不显式产出计划，边推理边行动并根据观察调整下一步；Plan-and-Execute 先生成显式计划再逐步执行，可跟踪进度并按结果重规划。前者灵活适合短/不确定交互，后者适合长任务与需要审计的场景。
2. 为什么 ReWOO 能减少模型调用次数？它在什么情况下不适用？
    - ReWOO 把规划与执行分离：一次规划出带占位符的工具调用，执行后填充结果再统一推理，从而减少模型调用次数与 token/延迟；它不适用于下一步参数强依赖上一步观察结果、环境动态变化或需多轮试探的任务。
3. Reflection 应该加在流程的哪些位置？风险是什么？
    - 适合放在最终答复前、工具失败后、关键高风险决策/提交前以及长任务阶段结束时；风险包括成本与延迟增加、自我偏见、反复振荡和上下文膨胀，应结合外部验证信号与停止条件。
4. 给定一个任务，如何判断该用 Workflow、ReAct、Plan-and-Execute 还是多 Agent？
    - 先看步骤是否固定（是→Workflow）；长任务/需审计→Plan-and-Execute；路径不确定的短交互→ReAct；质量要求高且有验证信号→叠加 Reflection；复杂多路径探索且预算允许→Tree Search/LATS；确实需要多个独立角色→Multi-Agent。原则是从最简单的模式开始。

**对应动手实践**：[v1.0 最小 Agent 实现](../../practice/v1.0-minimal-agent.md) 使用 ReAct 风格的 Function Calling 循环作为基线；
[动手 Agent 总览](../../practice/index.md) 中后续版本在此基础上扩展交互与上下文。
