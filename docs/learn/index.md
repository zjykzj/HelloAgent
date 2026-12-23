# 学习 Agent

《学习 Agent》系统讲解 LLM Agent 的核心概念、工程组件与实现方法：先从整体视角理解 Agent 的架构与运行方式，再逐个掌握核心单元，最后组装成一个可运行、可测试的最小 Agent。

本课程不绑定 HelloAgent 当前版本的类名、文件路径或命令行参数，也不以某个框架或厂商 API 为唯一蓝本；概念与术语对齐当前主流 Agent 工程实践（如 Anthropic《Building Effective Agents》与 Context Engineering、OpenAI《A Practical Guide to Building Agents》、Model Context Protocol 等），便于迁移到不同实现。

核心单元章节内容基于 OpenAI 与 Anthropic 官方文档、指南与工程文章整理与改写，各章末尾列出对应参考来源；本课程只做简化与重组，不替代官方原文。

## 整体视角：Agent 的组件架构

主流的 Agent 不是“模型 + 提示词”的一次性调用，而是一个由 Runtime 驱动的闭环系统：

- **模型**负责理解、推理，并生成文本或动作建议；
- **Runtime** 负责装配上下文、调用模型、调度工具、维护状态，并在明确条件下停止；
- **护栏与安全**、**观测与评测**横跨整个循环；
- **执行环境**是工具与动作实际发生的位置。

> 这些核心单元是**协作组件**，不是严格的上下层关系。主流资料通常以组件、模块或运行时职责描述 Agent 架构，并没有类似网络协议栈的统一分层标准。

```mermaid
flowchart TB
    U[用户输入 / 外部事件] --> CTX
    subgraph RT[Agent Runtime：编排循环]
        CTX[上下文装配<br/>Instructions / 历史 / 工具 Schema] --> LLM[模型调用<br/>文本 / tool_calls]
        LLM --> LOOP[循环控制<br/>继续 / 停止 / 护栏]
        LOOP -->|tool_calls| GW[工具网关<br/>参数校验 / 权限 / 调度]
        GW --> STATE[状态管理<br/>历史 / 检查点 / 回滚]
        STATE --> CTX
    end
    LOOP -->|最终答复| OUT[返回结果]
    GW --> TOOLS[工具与动作<br/>本地函数 / API / MCP]
    TOOLS --> ENV[执行环境<br/>文件 / 进程 / 网络 / 沙箱]
    MEM[状态与记忆<br/>工作记忆 / 会话 / 长期记忆 / RAG] -.-> CTX
    GUARD[护栏与安全<br/>校验 / 权限 / 审批 / 预算] -.-> LOOP
    GUARD -.-> GW
    OBS[观测与评测<br/>事件 / 追踪 / 指标 / 评测] -.-> LOOP
    OBS -.-> STATE
```

### 核心单元与实现目的

| 核心单元 | 职责 | 实现目的 |
|---|---|---|
| 模型（Model） | 理解输入、推理并生成文本或动作建议 | 决定推理与生成能力上限；模型只提议，不直接执行 |
| 指令与上下文（Instructions & Context） | 系统提示词、任务约束、消息历史、工具 Schema、检索结果 | 决定模型每次能看到什么；在有限上下文预算内装配高信号信息 |
| 工具与动作（Tools & Actions） | 本地函数、外部 API、MCP、宿主工具 | 扩展模型的能力边界；以统一契约完成参数校验、执行与结果回传 |
| 编排与运行时（Orchestration & Runtime） | 装配上下文 → 调用模型 → 执行工具 → 回传结果 → 循环或停止 | 明确循环、状态与执行的归属；管理停止条件、轮数护栏、异常与回滚 |
| 执行环境（Execution Environment） | 文件系统、进程、网络、容器/沙箱 | 决定动作实际发生的位置与可触达范围；提供隔离、资源限制与生命周期管理 |
| 状态与记忆（State & Memory） | 工作记忆/上下文窗口、会话状态、检查点、长期记忆、RAG | 让多轮交互可继续、失败可恢复；区分上下文、会话、长期记忆与外部知识 |
| 护栏与安全（Guardrails & Safety） | 输入/输出校验、权限、人工审批、预算/超时限制、提示注入防护、秘密隔离 | 把提示词软约束落成代码硬边界，控制副作用与安全风险 |
| 观测与评测（Observability & Evaluation） | 事件、日志、追踪、指标、结果与轨迹评测 | 让 Agent 可调试、可审计、可回归；同时评估最终结果与执行过程 |

## 课程结构

课程按 **整体视角 → 核心单元 → 最小实现** 三个学习阶段组织：

| 阶段 | 模块 | 核心内容 |
|---|---|---|
| 整体视角 | [00 Agent 与 Runtime](00-agent-and-runtime/index.md) | Agent 定义与组件架构；Runtime 执行循环；Run / Turn / Session；运行形态与执行环境总览 |
| 核心单元 | [01 模型](01-model/index.md) | LLM 的能力边界与概率性；Token 与上下文窗口；模型设置与选型；模型为什么只提议、不执行 |
| 核心单元 | [02 指令与上下文](02-instructions-and-context/index.md) | 系统提示词与指令层次；上下文组成（指令、历史、工具 Schema、检索结果）；上下文预算与上下文工程 |
| 核心单元 | [03 工具与动作](03-tools-and-actions/index.md) | Function Calling；工具形态（函数 / 宿主 / MCP / Skills）；工具契约与描述；参数校验、结果回传与 `tool_call` 配对；工具规模化 |
| 核心单元 | [04 编排与运行时](04-orchestration-and-runtime/index.md) | Workflow 与 Agent 的区别；Prompt Chaining、Routing、Parallelization、Orchestrator-Workers、Evaluator-Optimizer；Agent 循环、停止条件与预算；Multi-Agent 与任务委派 |
| 核心单元 | [05 执行环境](05-execution-environment/index.md) | 文件系统、进程与网络；容器与沙箱隔离；资源限制、环境生命周期与工具执行位置 |
| 核心单元 | [06 状态与记忆](06-state-and-memory/index.md) | 上下文窗口/工作记忆；会话状态、检查点与回滚；长期记忆；RAG 与外部知识 |
| 核心单元 | [07 护栏与安全](07-guardrails-and-safety/index.md) | 输入/输出校验；权限、人工审批与 HITL；提示注入与数据保护；轮数/预算/超时限制 |
| 核心单元 | [08 观测与评测](08-observability-and-evaluation/index.md) | 事件、日志与追踪；指标与成本；结果评测与轨迹评测；离线评测与回归 |
| 最小实现 | [09 最小 Agent 工程](09-minimal-agent/index.md) | 模块边界与依赖方向；循环状态不变量；实现顺序；测试策略与检查清单 |

## 学习方式

1. **整体视角（00）**：先建立 Agent 的组件架构与 Runtime 循环心智模型，知道每个核心单元在系统中的位置和职责。
2. **核心单元（01–08）**：逐个学习每个单元的定义、机制、设计取舍与实现目的；每个单元都回答“它是什么、为什么需要、如何实现、边界与常见误区”。
3. **最小实现（09）**：把前两部分组装成可运行、可测试的最小 Agent，掌握模块边界、循环不变量、失败处理与验证方法。

## 深度边界

本课程覆盖基础而完整的 Agent 概念版图：核心概念都会讲清定义、机制、权衡与常见误区。

前沿研究或工程基础设施（如复杂多 Agent 框架、GraphRAG、沙箱内核、Agent 强化学习等）不在正文深入，统一列在 [进阶地图](appendix/advanced-map.md)。

## 参考框架

- [Anthropic — Building effective agents](https://www.anthropic.com/research/building-effective-agents)
- [Anthropic — Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Anthropic — Writing effective tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents)
- [Anthropic — Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)
- [Anthropic — Building agents with the Claude Agent SDK](https://claude.com/resources/articles/building-agents-with-the-claude-agent-sdk)
- [Anthropic — Claude Code sandboxing](https://www.anthropic.com/research/claude-code-sandboxing)
- [OpenAI — A Practical Guide to Building Agents](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [OpenAI — Building agents](https://developers.openai.com/tracks/building-agents)
- [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/)
- [Model Context Protocol](https://modelcontextprotocol.io/)
