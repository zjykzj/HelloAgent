# 01 模型

> 一句话：模型是 Agent 的推理引擎，负责理解上下文并生成文本或工具调用建议；它只提出建议，执行与约束由 Runtime 负责。

## 本章定位

本章对应 Agent 架构中的核心单元 **模型（Model）**。

模型读取指令与上下文，理解任务、进行推理，并输出文本或结构化动作建议。官方文档与工程实践关注的重点是：如何理解模型的能力与限制（推理、思考、上下文窗口、工具调用、幻觉），如何选择模型与设置参数，以及为什么仍需外部状态、校验与护栏。后续的上下文装配、工具协议、编排循环与安全边界，都是在模型能力之上构建的工程保障。

## 核心问题

1. 模型能做什么、不能做什么？为什么会输出不确定或幻觉内容？
2. Token 与上下文窗口如何约束输入、输出、成本与延迟？
3. 推理模型与标准模型、思考模式、输出长度等设置如何影响行为与取舍？
4. 如何按任务选择模型，并在能力、延迟与成本之间平衡？
5. 为什么模型只负责“提议”，实际执行与安全边界必须由外部系统承担？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [LLM 的能力边界](llm-capabilities-and-limits.md) | 概率生成、无跨调用状态、知识截止、幻觉与非确定性；对状态外置、校验与工具使用的要求 |
| [Token、上下文与成本](tokens-context-and-cost.md) | Token 与上下文窗口、输入/输出预算、上下文腐化、成本与延迟 |
| [模型设置与选型](model-settings-and-selection.md) | 标准模型与推理模型、Extended thinking、上下文长度、工具调用与结构化输出能力、模型选型方法 |

## 与相邻单元的关系

- **指令与上下文（02）**：模型每次调用只看到本次传入的指令与上下文；上下文工程决定模型能利用哪些信息。
- **工具与动作（03）**：模型通过工具调用（Function Calling / Tool use）提出动作建议；参数校验、权限与执行由 Runtime 与工具层负责。
- **编排与运行时（04）**：循环决定何时调用模型、传入什么上下文以及何时停止；模型负责单步决策。
- **状态与记忆（06）**：模型不会自动保存跨调用状态；历史、会话与长期记忆由外部系统维护并按需装配进上下文。
- **护栏与安全（07）**：模型可能被提示注入影响或产生错误建议；权限、审批与输入输出校验必须由代码强制执行。

## 最小实现映射

最小 Agent 在“模型”单元上至少需要：

- 封装模型客户端，集中管理模型名、服务地址、鉴权与请求参数；
- 解析回复中的文本与工具调用，保留原始 assistant 消息以便回写历史；
- 对非法 JSON 或非对象参数做安全降级，并交给后续校验；
- 将模型与网络错误包装为明确错误类型，便于上层重试、回滚或报错；
- 控制输入/输出 Token 预算与上下文长度；
- 不把安全、权限与状态一致性寄托在模型自身。

## FAQ

1. 为什么说模型只是 Agent 的一个单元？
   Agent 还包含指令与上下文、工具与动作、编排与运行时、状态与记忆、护栏与安全、观测与评测等单元。模型提供推理与生成能力，实际能做什么由整个系统决定。
2. 本章为什么不绑定具体厂商 SDK 的调用细节？
   本课程是原理书，关注模型能力、设置与设计约束；具体 API 与 SDK 用法应以对应厂商官方文档为准。
3. 模型选型是越强越好吗？
   不是。更强模型通常带来更高成本与延迟；应先建立任务评测基线，再按任务复杂度、工具调用稳定性、延迟与成本选择。
4. 学会模型的能力边界对写 Agent 有什么帮助？
   能判断哪些工作交给模型推理、哪些必须通过工具、检索或代码完成，以及为什么需要外部状态、输出校验与安全边界。

## 参考来源

- [Models — OpenAI](https://developers.openai.com/api/docs/models)
- [Reasoning — OpenAI](https://developers.openai.com/api/docs/guides/reasoning)
- [Function calling — OpenAI](https://developers.openai.com/api/docs/guides/function-calling)
- [Models overview — Anthropic](https://platform.claude.com/docs/en/models/overview)
- [Extended thinking — Anthropic](https://platform.claude.com/docs/en/build-with-claude/extended-thinking)
- [Context windows — Anthropic](https://platform.claude.com/docs/en/build-with-claude/context-windows)

> 本章内容为基于 OpenAI / Anthropic 官方资料的整理与改写；如与官方最新文档不一致，以官方为准。
