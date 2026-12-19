# HelloAgent

> 用 Python 从零实现一个迷你 Claude Code CLI,按 Claude Code 的可观察行为逐个复刻基础 Agent 能力。

文档分为两本书,再加一份当前版本的使用说明:

| 文档 | 定位 | 更新节奏 |
|---|---|---|
| **[学习 Agent](learn/index.md)** | 原理书:按层次系统讲解 Agent 的核心概念、模式与工程保障 | 一次写完整,只做概念维护 |
| **[动手 Agent](practice/index.md)** | 实践书:基于本工程,按大版本记录已完成能力、实现步骤与验收 | 每个大版本完成后更新 |
| **[使用与配置](guide/usage.md)** | 当前版本的安装、CLI、权限、配置与排错 | 跟随当前版本 |

## 学习 Agent

以运行时导论 + 五个层次组织,不绑定当前工程实现:

0. [00 Agent 基础与运行形态](learn/00-agent-and-runtime/index.md) —— Agent 组成、Run/Turn/Session、运行形态与职责归属、执行环境与沙箱
1. [01 模型与上下文基础](learn/01-model-and-context/index.md) —— LLM 能力边界、Token/上下文、Prompt 与提示注入
2. [02 工具与行动](learn/02-tools-and-action/index.md) —— 工具形态、Function Calling、工具设计、工具循环协议、工具规模化
3. [03 控制模式](learn/03-control-patterns/index.md) —— ReAct、Plan-and-Execute、ReWOO、Reflection、Workflow、Multi-Agent、Tree Search 与选型
4. [04 记忆与知识](learn/04-memory-and-knowledge/index.md) —— 上下文与会话状态续接、长期记忆、RAG
5. [05 可靠性与评测](learn/05-reliability-and-eval/index.md) —— 错误与重试、暂停审批、护栏、可观测性、评测

附录:[模式选型速查](learn/appendix/pattern-cheatsheet.md) ·
[进阶地图](learn/appendix/advanced-map.md) ·
[术语表](learn/appendix/glossary.md)

## 动手 Agent

基于本工程的版本化实践(当前已完成 v1.0～v3.0):

| 版本 | 主题 |
|---|---|
| [v1.0 最小 Agent 实现](practice/v1.0-minimal-agent.md) | 配置、LLM 客户端、工具契约与网关、ReAct 循环、护栏与回滚 |
| [v2.0 安全可用的编码助手](practice/v2.0-coding-assistant.md) | 流式与中断、6 个基础工具、权限确认、本地命令与错误分类 |
| [v3.0 会话与上下文](practice/v3.0-sessions-and-context.md) | JSONL 会话、恢复、`/compact` 压缩、`CLAUDE.md` 项目记忆 |

后续版本只记录在 [项目路线](project/roadmap.md),功能完成后才会写入《动手 Agent》。

## 快速入口

- 先跑起来 → [快速开始](guide/quickstart.md)
- 命令、权限、配置与排错 → [使用与配置](guide/usage.md)
- 工程契约与设计决策 → [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md)
- 验收场景 → [contracts/scenarios.md](https://github.com/zjykzj/HelloAgent/blob/main/contracts/scenarios.md)
- 版本计划与当前进度 → [项目路线](project/roadmap.md)

## 当前状态

当前实现覆盖 v1.0～v3.0:CLI 本地命令、流式输出与中断、基础 coding 工具与权限、
会话持久化与恢复、上下文压缩与项目记忆。详见 [项目路线](project/roadmap.md)。
