# 学习 Agent

《学习 Agent》回答的是**通用原理**：这些概念是什么、为什么存在、如何取舍、什么时候用。

***它不绑定 HelloAgent 当前版本的类名、文件路径或命令行参数，因此不会随着项目迭代而过时。***

## 运行时导论与五个层次

《学习 Agent》先用第 00 章建立运行形态视角，再按五个相对稳定的层次展开：

```mermaid
flowchart TB
    U[用户 / 外部输入] --> C[控制层:模式与编排]
    C --> M[模型与上下文层:LLM / Token / Prompt]
    C --> A[行动层:工具 / Function Calling]
    C --> K[知识层:记忆 / RAG]
    A --> E[外部环境:文件 / Shell / 网络]
    R[工程保障层:错误 / 权限 / 观测 / 评测] -.包裹.-> C
    R -.包裹.-> M
    R -.包裹.-> A
    R -.包裹.-> K
```

| 章节 | 层次 | 关注的问题 |
|---|---|---|
| [00 Agent 基础与运行形态](00-agent-and-runtime/index.md) | 运行时导论 | Agent 由什么组成？循环在哪里跑？状态、工具、环境归谁？Run/Turn/Session 如何流转？ |
| [01 模型与上下文基础](01-model-and-context/index.md) | 模型层 | LLM 能做什么、不能做什么？token、上下文窗口与 prompt 如何影响行为？ |
| [02 工具与行动](02-tools-and-action/index.md) | 行动层 | 工具有哪些形态？Function Calling 如何工作？工具如何设计、规模化与回传结果？ |
| [03 控制模式](03-control-patterns/index.md) | 控制层 | ReAct、Plan-and-Execute、ReWOO、Reflection、Workflow、Multi-Agent 等如何选择与组合？ |
| [04 记忆与知识](04-memory-and-knowledge/index.md) | 知识层 | 上下文、会话状态、长期记忆与 RAG 有什么区别、各自怎么工作？ |
| [05 可靠性与评测](05-reliability-and-eval/index.md) | 保障层 | 错误、暂停审批、护栏、可观测性与评测如何设计？ |
| [附录](appendix/pattern-cheatsheet.md) | 参考 | 模式选型速查、进阶地图与术语表 |

## 深度边界

本课程覆盖**基础而完整的概念版图**：核心概念都会讲清定义、机制、权衡与常见误区。

***前沿研究或工程基础设施（如复杂多 Agent 框架、GraphRAG、沙箱内核、Agent 强化学习等）不在正文深入，统一列在 [进阶地图](appendix/advanced-map.md)，供后续按需查阅。***
