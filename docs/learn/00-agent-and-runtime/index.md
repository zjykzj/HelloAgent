# 00 Agent 基础与运行形态

> 在进入模型、工具、控制模式之前,先建立"一个 Agent 系统由哪些部件组成、谁负责运行循环、状态放在哪里"的运行时视角。

理解 ReAct、Function Calling 这些局部概念还不够。一个真实 Agent 系统还要回答:

- Agent 由哪些部分组成?instructions、tools、guardrails、output 分别扮演什么角色?
- 一次运行、一个回合、一个会话之间是什么关系?
- 循环是应用自己跑、用 SDK 跑,还是由托管服务跑?
- 状态存在本地、SDK 会话还是服务端?工具在哪里执行?执行环境是什么?
- 暂停等待人工审批、失败、取消有什么区别?如何恢复?

本章给出这些运行时概念,后续章节再展开模型、工具、控制模式、记忆与可靠性。

## 本章内容

| 小节 | 主题 | 核心问题 |
|---|---|---|
| [Agent 的组成](agent-components.md) | Agent 定义 | 一个 Agent 有哪些配置与能力?哪些上下文不应该发给模型? |
| [运行语义:Run / Turn / Session](run-turn-session.md) | 执行模型 | 循环怎么走?暂停、恢复、结果与状态是什么关系? |
| [运行形态与职责归属](runtime-ownership.md) | 谁运行循环 | 应用自管、SDK、托管服务各管什么?如何取舍? |
| [执行环境与沙箱](environment-and-sandbox.md) | 运行环境 | 命令和文件在哪里执行?沙箱解决什么问题? |

## 为什么先读这一章

| 没有运行时视角 | 有了运行时视角 |
|---|---|
| 把 Agent 等同于 prompt + 模型 | 知道 instructions、tools、guardrails、output 的完整组成 |
| 以为工具调用完就结束 | 知道循环在什么条件下继续、暂停或返回结果 |
| 把审批等待当成新的一轮对话 | 知道 pause / resume 应恢复同一个 run 的状态 |
| 不清楚状态该由谁保存 | 知道本地重放、会话对象、服务端状态各自适合什么场景 |
| 忽略工具在哪里执行 | 知道函数工具、托管工具与沙箱环境的边界 |

## 与其他章节的关系

- [01 模型与上下文基础](../01-model-and-context/index.md):模型调用的能力边界与上下文预算;
- [02 工具与行动](../02-tools-and-action/index.md):工具形态、Function Calling 与执行协议;
- [03 控制模式](../03-control-patterns/index.md):ReAct、Plan-and-Execute、多 Agent 等控制策略;
- [04 记忆与知识](../04-memory-and-knowledge/index.md):会话历史、状态续接、长期记忆与 RAG;
- [05 可靠性与评测](../05-reliability-and-eval/index.md):错误、暂停审批、护栏、可观测性与评测。

## FAQ

1. 为什么在学模型、工具、控制模式之前先了解"运行形态"?
    - 因为 Agent 不只是"模型 + 工具调用",还涉及谁拥有循环、状态存在哪里、工具和环境在哪里执行;同一套 ReAct/Function Calling 概念在不同运行形态下的实现、运维与安全边界不同。
2. 本章区分哪几个核心概念?
    - Agent 的组成;Run / Turn / Session / Event / Item 等运行语义;循环与状态/工具/环境的职责归属;执行环境与沙箱边界。
3. 一个 Agent 由哪些核心部分组成?
    - 模型与模型设置、instructions、工具,以及可选的 guardrails/approvals、handoffs、structured output;name/identity 用于追踪与路由。
4. 运行形态有哪些典型选择?
    - 应用自管循环(直接调用模型 API)、应用内 SDK/框架运行器、托管 Agent 服务(managed harness);差别主要在循环、状态、工具执行与执行环境的归属和运维负担。
5. 为什么不应该一上来就做多 Agent?
    - 每增加一个 Agent 就增加一份 instructions、工具面、状态、权限策略与追踪成本;应先用单 Agent 验证任务,只有确实需要不同职责/工具/策略隔离时再拆分。

**对应动手实践**:[v1.0 最小 Agent 实现](../../practice/v1.0-minimal-agent.md) 展示了应用自管循环的最小形态;
[v3.0 会话与上下文](../../practice/v3.0-sessions-and-context.md) 展示了本地会话状态的一种实现。
