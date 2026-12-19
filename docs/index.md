# HelloAgent

> 用 Python 从零实现一个迷你 Claude Code CLI，按 Claude Code 的可观察行为逐个复刻基础 Agent 能力。

| 文档 | 定位 | 更新节奏 |
|---|---|---|
| **[学习 Agent](learn/index.md)** | 原理书：按层次系统讲解 Agent 的核心概念、模式与工程保障 | 一次写完整，只做概念维护 |
| **[动手 Agent](practice/index.md)** | 实践书：基于本工程，按大版本记录已完成能力、实现步骤与验收 | 每个大版本完成后更新 |
| **[使用与配置](guide/usage.md)** | 当前版本的安装、CLI、权限、配置与排错 | 跟随当前版本 |

## 学习 Agent

0. [Agent 基础与运行形态](learn/00-agent-and-runtime/index.md) —— Agent 组成、Run/Turn/Session、运行形态与职责归属、执行环境与沙箱
1. [模型与上下文基础](learn/01-model-and-context/index.md) —— LLM 能力边界、Token/上下文、Prompt 与提示注入
2. [工具与行动](learn/02-tools-and-action/index.md) —— 工具形态、Function Calling、工具设计、工具循环协议、工具规模化
3. [控制模式](learn/03-control-patterns/index.md) —— ReAct、Plan-and-Execute、ReWOO、Reflection、Workflow、Multi-Agent、Tree Search 与选型
4. [记忆与知识](learn/04-memory-and-knowledge/index.md) —— 上下文与会话状态续接、长期记忆、RAG
5. [可靠性与评测](learn/05-reliability-and-eval/index.md) —— 错误与重试、暂停审批、护栏、可观测性、评测
