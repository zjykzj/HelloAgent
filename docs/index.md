# HelloAgent

> 入门对话 Agent 工程:大语言模型负责理解与决策,通过 Function Calling 调用应用层工具,循环直到任务完成。

HelloAgent 是一个**从零手写、零框架依赖**的对话 Agent。当前内置加减乘除四个工具,
用来把 Agent 的核心机制讲清楚:Function Calling、编排循环、工具契约、多轮对话与错误处理。

## 从这里开始

| 我想…… | 入口 |
|---|---|
| 先跑起来,和 Agent 聊两句 | [快速开始](guide/quickstart.md) |
| 修改配置、看懂输出、排查错误 | [使用与配置](guide/usage.md) |
| 理解 Agent 是怎么工作的 | [学习路径](#learning-path) |
| 查某个术语是什么意思 | [术语表](glossary.md) |
| 看工程契约、架构与设计决策 | [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md) |
| 看版本计划与当前进度 | [项目路线](project/roadmap.md) |

<a id="learning-path"></a>
## 学习路径

按顺序阅读效果最好,预计 45～60 分钟。每一课都包含自测题或练习。

| # | 课程 | 你会弄明白 |
|---|---|---|
| 01 | [什么是 Agent](learn/01-what-is-an-agent.md) | LLM + 工具 + 循环;ReAct 与 Function Calling 的关系 |
| 02 | [Function Calling](learn/02-function-calling.md) | 模型如何提出工具调用,参数 Schema 有什么用 |
| 03 | [编排循环](learn/03-agent-loop.md) | 一次请求内如何多步执行,循环如何结束 |
| 04 | [消息与记忆](learn/04-messages-and-memory.md) | 消息角色、会话历史、上下文窗口与回滚 |
| 05 | [工具与错误](learn/05-tools-and-errors.md) | 工具契约、网关边界、为什么错误不抛异常 |
| 06 | [护栏与可靠性](learn/06-guardrails-and-reliability.md) | 失败模式与对应的防护措施 |
| 07 | [动手:添加与破坏](learn/07-build-and-break.md) | 亲手加一个工具,再故意弄坏它看会发生什么 |

## 仓库地图

| 位置 | 内容 |
|---|---|
| `docs/guide/` | 如何使用本工程(安装、配置、排错) |
| `docs/learn/` | 如何学习 Agent(概念课与练习) |
| `docs/project/` | 版本规划与当前进度 |
| `specs/` | 契约与实现架构:`interfaces/`(WHAT)、`modules/`(HOW)、`architecture.md`(Why) |
| `contracts/` | 跨阶段验收场景清单 |
| `CLAUDE.md` | 给 AI 助手与贡献者的工程约定 |

## 当前进度

V0.1 地基与 V0.2 对话闭环已完成,V0.3 会话工程化进行中。详见 [项目路线](project/roadmap.md)。
