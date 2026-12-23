# 04 编排与运行时

> 一句话：编排与运行时决定 Agent 如何组织循环——何时调用模型、是否先规划、是否自检反思、是否拆分角色，以及何时停止。

## 本章定位

编排与运行时是 Agent 负责**控制与编排**的核心单元：

- 定义一次任务如何被拆成模型调用、工具调用与状态更新；
- 区分由代码固定流程的 **Workflow** 与由模型自主决策的 **Agent**；
- 比较常见控制模式的机制、适用场景与代价；
- 规定停止条件、预算护栏与错误处理路径。

它与 [00 Agent 与 Runtime](../00-agent-and-runtime/index.md) 的分工是：00 建立 Runtime、循环与运行语义的全局概念；本章深入控制流如何组织、如何选型与组合。它也不同于 [03 工具与动作](../03-tools-and-actions/index.md)：Function Calling 是行动协议，控制模式是决定“何时以及是否调用”的策略，两者正交。

## 核心问题

1. Workflow 与 Agent 的本质区别是什么？何时应该用固定流程、何时让模型决定？
2. 单 Agent 循环的数据流是什么？有哪些明确的停止条件？
3. ReAct、Plan-and-Execute、ReWOO、Reflection、Tree Search 等模式各自如何工作、代价是什么？
4. 什么时候应该拆分 Multi-Agent？有哪些协作方式与风险？
5. 面对一个具体任务，如何选型与组合控制模式？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [单 Agent 循环与停止条件](agent-loop-and-stop-conditions.md) | 循环数据流、伪代码、停止条件与预算护栏 |
| [Workflow 与 Agent](workflows-vs-agents.md) | 预定义代码路径 vs 模型驱动流程；五种 workflow 模式 |
| [Agent 控制模式](agent-control-patterns.md) | ReAct、Plan-and-Execute、ReWOO、Reflection、Tree Search / LATS |
| [多 Agent 与委派](multi-agent-and-delegation.md) | Manager / Agents-as-Tools vs Handoffs；何时拆分与成本 |
| [模式选型与组合](pattern-selection.md) | 选型维度、决策表、组合原则与从简单开始 |

## 与相邻单元的关系

- **上游**：[模型](../01-model/index.md) 提供推理与决策；[指令与上下文](../02-instructions-and-context/index.md) 决定模型看到什么；[工具与动作](../03-tools-and-actions/index.md) 提供可执行动作；
- **下游**：[执行环境](../05-execution-environment/index.md) 承载动作；[状态与记忆](../06-state-and-memory/index.md) 保存循环产生的历史与检查点；
- **横向**：[护栏与安全](../07-guardrails-and-safety/index.md) 提供轮数、预算、审批与拦截；[观测与评测](../08-observability-and-evaluation/index.md) 记录每步轨迹并评估效果。

## 最小实现映射

最小 Agent 需要一个明确的单 Agent 循环：

- 装配上下文并调用模型；
- 解析文本与 `tool_calls`；
- 无工具调用时返回最终答复；
- 有工具调用时执行并通过 tool 消息回传，然后继续下一轮；
- 设置最大轮数/预算等停止条件；
- 异常时保持消息配对并回滚本轮，审批场景可恢复同一运行。

## FAQ

1. Workflow 和 Agent 最大的区别是什么？
   - Workflow 的控制流由预先写好的代码决定；Agent 由模型在循环中动态决定下一步与何时停止。前者可预测，后者适合开放、步骤不确定的任务。
2. 为什么不能所有任务都直接用 Agent？
   - Agent 的灵活性以延迟、成本、不可预测性和调试难度为代价；对于步骤固定的任务，Workflow 更稳定、可审计、易测试。
3. 控制模式和 Function Calling 是什么关系？
   - 两者正交：Function Calling 规定模型如何请求工具与结果如何回传；控制模式规定什么时候、以什么流程调用模型和工具。
4. 从哪种模式开始实现最小 Agent？
   - 从简单的单 Agent 循环（ReAct 式）开始，配合明确停止条件与护栏；除非有明确收益，不要一开始就引入多 Agent 或复杂规划。
5. 生产环境中最容易忽略的编排问题是什么？
   - 停止条件与预算护栏缺失、异常时留下悬挂工具调用、把审批暂停误当成新回合，以及缺少对执行轨迹的观测与评测。
