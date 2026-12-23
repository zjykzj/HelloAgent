# 学习 Agent

《学习 Agent》回答的是**通用原理**：这些概念是什么、为什么存在、如何取舍、什么时候用。它帮助你在阅读和开发 HelloAgent 时理解“为什么这样设计、有哪些机制、需要守住哪些边界、常见坑是什么”。

***它不绑定 HelloAgent 当前版本的类名、文件路径或命令行参数，因此不会随着项目迭代而过时。***

## 全书结构

全书先用第 00 章建立 Agent 与 Runtime 的整体视角，再按五个相对稳定的层次展开，最后用第 06 章把原理组装成最小 Agent 的实现逻辑：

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

| 章节 | 层次 | 核心概念与实现目的 |
|---|---|---|
| [00 Agent 与 Runtime](00-agent-and-runtime/index.md) | Runtime 导论 | Agent 组成与能力边界、Runtime 职责与运行形态；回答 Agent 与 Runtime 分别是什么、为什么区分、各自负责什么，明确循环、状态、工具执行与安全边界的归属 |
| [01 模型与上下文基础](01-model-and-context/index.md) | 模型层 | LLM 能力边界、Token 与上下文预算、Prompt 与指令层次；指导系统提示词、消息历史与上下文管理设计，明确哪些约束必须由代码保证 |
| [02 工具与行动](02-tools-and-action/index.md) | 行动层 | 工具形态、Function Calling 协议、工具契约与 `tool_call` 状态一致性；实现从契约、Schema、网关调度到结果回传的行动闭环 |
| [03 控制模式](03-control-patterns/index.md) | 控制层 | ReAct、Workflow 等控制模式及其选型与组合；确定循环的组织方式、停止条件与模式选型原则 |
| [04 记忆与知识](04-memory-and-knowledge/index.md) | 知识层 | 上下文窗口、会话记忆、长期记忆与 RAG 的区分与协作；指导消息历史、会话状态、回滚与上下文管理策略 |
| [05 可靠性与评测](05-reliability-and-eval/index.md) | 保障层 | 错误分类与重试、护栏与审批、可观测性与评测；通过分层防御、失败回滚、轮数护栏与可重复测试保证可靠性 |
| [06 从原理到实现：最小 Agent 工程](06-from-principles-to-implementation/index.md) | 实现总装 | 模块边界与单向依赖、循环状态不变量、实现顺序与测试检查清单；把前五章组装成可运行、可测试、可扩展的最小 Agent 工程 |
| [附录](appendix/pattern-cheatsheet.md) | 参考 | 模式选型速查、进阶地图与术语表；用于查阅术语、快速选型与延伸阅读 |

## 深度边界

本课程覆盖**基础而完整的概念版图**：核心概念都会讲清定义、机制、权衡与常见误区。

前沿研究或工程基础设施（如复杂多 Agent 框架、GraphRAG、沙箱内核、Agent 强化学习等）不在正文深入，统一列在 [进阶地图](appendix/advanced-map.md)。
