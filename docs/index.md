# HelloAgent

> 用 Python 从零实现一个迷你 Claude Code CLI,按 Claude Code 的可观察行为逐个复刻基础 Agent 能力。

HelloAgent 是一个**学习型 Agent 工程**:保留清晰的分层结构与契约,围绕 Claude Code 的基础行为
逐块实现交互、循环、工具、权限、流式、会话与上下文。

当前具备的基础能力:

- **Claude Code 风格 CLI**:本地斜杠命令、流式输出、中断、权限确认;
- **基础 coding 工具**:`Bash`、`Read`、`Write`、`Edit`、`Glob`、`Grep`;
- **权限系统**:只读工具自动允许,副作用工具执行前确认(允许一次 / 总是允许 / 拒绝);
- **会话与上下文**:JSONL 会话持久化、`--continue` / `--resume`、`/compact` 摘要压缩、`CLAUDE.md` 项目记忆。

## 从这里开始

| 我想…… | 入口 |
|---|---|
| 先跑起来,和 Agent 聊两句 | [快速开始](guide/quickstart.md) |
| 查看命令、权限、配置与排错 | [使用与配置](guide/usage.md) |
| 理解 Agent 是怎么工作的 | [学习路径](#learning-path) |
| 查某个术语是什么意思 | [术语表](glossary.md) |
| 看工程契约、架构与设计决策 | [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md) |
| 看版本计划与当前进度 | [项目路线](project/roadmap.md) |

<a id="learning-path"></a>
## 学习路径

按顺序阅读效果最好,预计 50～70 分钟。每一课都包含自测题或练习。

| # | 课程 | 你会弄明白 |
|---|---|---|
| 01 | [什么是 Agent](learn/01-what-is-an-agent.md) | LLM + 工具 + 循环;ReAct 与 Function Calling 的关系 |
| 02 | [Agent 的常见模式与基础概念](learn/02-agent-patterns.md) | ReAct / Plan-and-Execute / ReWOO / Reflection / Workflow / Multi-Agent;RAG、Memory 与评测 |
| 03 | [Function Calling](learn/03-function-calling.md) | 模型如何提出工具调用,参数 Schema 有什么用 |
| 04 | [编排循环](learn/04-agent-loop.md) | 一次请求内如何多步执行,循环如何结束 |
| 05 | [消息与记忆](learn/05-messages-and-memory.md) | 消息角色、会话历史、上下文窗口与回滚 |
| 06 | [工具与错误](learn/06-tools-and-errors.md) | 工具契约、网关边界、只读标记与权限 |
| 07 | [护栏与可靠性](learn/07-guardrails-and-reliability.md) | 失败模式与对应的防护措施 |
| 08 | [动手:添加与破坏](learn/08-build-and-break.md) | 亲手加一个工具,再故意弄坏它看会发生什么 |

## 仓库地图

| 位置 | 内容 |
|---|---|
| `docs/guide/` | 如何使用本工程(快速开始、命令、配置、排错) |
| `docs/learn/` | 如何学习 Agent(概念课与练习) |
| `docs/project/` | 版本规划与当前进度 |
| `specs/` | 契约与实现架构:`interfaces/`(WHAT)、`modules/`(HOW)、`architecture.md`(Why) |
| `contracts/` | 验收场景清单 |
| `helloagent/` | 编排层与 CLI:`agent.py`、`llm.py`、`session.py`、`cli/` |
| `tools/` | 工具网关与内置工具(Bash / Read / Write / Edit / Glob / Grep) |
| `tests/` | 假 LLM 驱动的单元测试,不调用真实 API |
| `CLAUDE.md` | 给 AI 助手与贡献者的工程约定 |

## 当前进度

V0.3 基础闭环已完成:CLI 本地命令、流式与中断、基础工具与权限、会话持久化、上下文压缩与项目记忆。
详见 [项目路线](project/roadmap.md)。
