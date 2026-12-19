# 学习 Agent

《学习 Agent》回答的是**通用原理**：这些概念是什么、为什么存在、如何取舍、什么时候用。它提供通用的基础 Agent 概念、原理、设计取舍和实现逻辑，让你在开发本工程时知道“为什么这样设计、有哪些机制、需要守住哪些边界、常见坑是什么”。

***它不绑定 HelloAgent 当前版本的类名、文件路径或命令行参数，因此不会随着项目迭代而过时。***

## Runtime 导论、五个层次与实现总装

《学习 Agent》先用第 00 章建立 Agent 与 Runtime 的整体视角，再按五个相对稳定的层次展开，最后用第 06 章把原理组装成最小 Agent 的实现逻辑：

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

| 章节 | 层次 | 关注重点 |
|---|---|---|
| [00 Agent 与 Runtime](00-agent-and-runtime/index.md) | Runtime 导论 | Agent 组成与能力范围、Runtime 概念与好处、Run/Turn/Session 语义、Runtime 形态、执行环境与沙箱 |
| [01 模型与上下文基础](01-model-and-context/index.md) | 模型层 | LLM 能力边界、Token 与上下文预算、Prompt 与指令层次 |
| [02 工具与行动](02-tools-and-action/index.md) | 行动层 | 工具形态、Function Calling 协议、工具设计、调用协议与规模化 |
| [03 控制模式](03-control-patterns/index.md) | 控制层 | ReAct、Plan-and-Execute、ReWOO、Reflection、Workflow、Multi-Agent、树搜索与选型组合 |
| [04 记忆与知识](04-memory-and-knowledge/index.md) | 知识层 | 上下文与会话状态、长期记忆、RAG 检索增强生成 |
| [05 可靠性与评测](05-reliability-and-eval/index.md) | 保障层 | 错误与重试、护栏与人工审批、可观测性、评测 |
| [06 从原理到实现：最小 Agent 工程](06-from-principles-to-implementation/index.md) | 实现总装 | 参考架构与模块边界、循环状态不变量、实现顺序与测试检查清单 |
| [附录](appendix/pattern-cheatsheet.md) | 参考 | 模式选型速查、进阶地图与术语表 |

## 阅读路径

- **基础主线**：00 → 01 → 02（工具形态、Function Calling、工具设计、工具循环协议）→ 03（ReAct、Workflow、模式选型与组合）→ 04（上下文与会话）→ 05 → 06；
- **按需/扩展**：02 的工具规模化；03 的 Plan-and-Execute、ReWOO、Reflection、Multi-Agent、Tree Search / LATS；04 的长期记忆、RAG；
- **查阅型**：附录的模式选型速查、术语表、进阶地图。

基础主线覆盖实现最小 Agent 所需的概念与实现逻辑；扩展内容用于后续能力评估与选型，不是最小实现的必需项。

## 深度边界

本课程覆盖**基础而完整的概念版图**：核心概念都会讲清定义、机制、权衡与常见误区。

***前沿研究或工程基础设施（如复杂多 Agent 框架、GraphRAG、沙箱内核、Agent 强化学习等）不在正文深入，统一列在 [进阶地图](appendix/advanced-map.md)，供后续按需查阅。***
