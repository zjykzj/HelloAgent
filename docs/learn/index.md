# 学习 Agent

> 一套与具体版本解耦的 Agent 原理课程:先建立完整的层次化概念地图,再进入 `动手 Agent` 对照工程实现。

《学习 Agent》回答的是**通用原理**:这些概念是什么、为什么存在、如何取舍、什么时候用。
它不绑定 HelloAgent 当前版本的类名、文件路径或命令行参数,因此不会随着项目迭代而过时。
具体的工程实现、版本变化与代码位置放在 [动手 Agent](../practice/index.md)。

## 运行时导论与五个层次

《学习 Agent》先用第 00 章建立运行形态视角,再按五个相对稳定的层次展开:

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
| [00 Agent 基础与运行形态](00-agent-and-runtime/index.md) | 运行时导论 | Agent 由什么组成?循环在哪里跑?状态、工具、环境归谁?Run/Turn/Session 如何流转? |
| [01 模型与上下文基础](01-model-and-context/index.md) | 模型层 | LLM 能做什么、不能做什么?token、上下文窗口与 prompt 如何影响行为? |
| [02 工具与行动](02-tools-and-action/index.md) | 行动层 | 工具有哪些形态?Function Calling 如何工作?工具如何设计、规模化与回传结果? |
| [03 控制模式](03-control-patterns/index.md) | 控制层 | ReAct、Plan-and-Execute、ReWOO、Reflection、Workflow、Multi-Agent 等如何选择与组合? |
| [04 记忆与知识](04-memory-and-knowledge/index.md) | 知识层 | 上下文、会话状态、长期记忆与 RAG 有什么区别、各自怎么工作? |
| [05 可靠性与评测](05-reliability-and-eval/index.md) | 保障层 | 错误、暂停审批、护栏、可观测性与评测如何设计? |
| [附录](appendix/pattern-cheatsheet.md) | 参考 | 模式选型速查、进阶地图与术语表 |

## 建议阅读顺序

- **第一次系统学习**:按 00 → 01 → 02 → 03 → 04 → 05 顺序阅读,每章先读章节导读;
- **正在实现 Agent**:与 [动手 Agent](../practice/index.md) 并行阅读,每章末尾会指出对应的实践版本;
- **做架构选型**:先看 [模式选型速查](appendix/pattern-cheatsheet.md) 与 [03 控制模式](03-control-patterns/index.md);
- **查术语**:直接查 [术语表](appendix/glossary.md)。

## 与工程文档的关系

| 文档 | 回答的问题 | 是否随版本变化 |
|---|---|---|
| 学习 Agent(本部分) | 原理、模式、权衡、常见误区 | 不随版本变化,只做概念补全与修正 |
| [动手 Agent](../practice/index.md) | 本工程每个大版本实现了什么、怎么实现、如何验收 | 每个大版本完成后更新 |
| [使用与配置](../guide/usage.md) | 当前版本怎么安装、运行、配置与排错 | 跟随当前版本 |
| [specs/](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md) | 接口契约、模块约束与设计决策 | 随工程契约演进 |

## 深度边界

本课程覆盖**基础而完整的概念版图**:核心概念都会讲清定义、机制、权衡与常见误区。
前沿研究或工程基础设施(如复杂多 Agent 框架、GraphRAG、沙箱内核、Agent 强化学习等)
不在正文深入,统一列在 [进阶地图](appendix/advanced-map.md),供后续按需查阅。
