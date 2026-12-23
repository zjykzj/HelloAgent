# 03 工具与动作

> 一句话：工具与动作让模型从“只能生成文本”扩展到“可以读取数据、调用服务并执行动作”，是 Agent 连接外部世界的动作能力。

## 本章定位

工具与动作是 Agent 核心单元中负责“做事”的部分：

- 定义模型可以使用哪些工具、工具如何描述与调用；
- 规定工具调用与结果回传的消息协议；
- 处理工具数量增长带来的上下文成本与选择准确性问题。

本章聚焦**工具契约与调用协议**；动作在哪里执行、如何隔离属于 [执行环境](../05-execution-environment/index.md)，权限与审批属于 [护栏与安全](../07-guardrails-and-safety/index.md)。

## 核心问题

1. 工具有哪些形态与来源？模型如何发现并调用工具？
2. Function Calling / Tool Use 的完整回路是什么？模型与程序各自负责什么？
3. 如何设计工具契约、描述、参数、结果与错误信息，让模型稳定调用？
4. 工具调用与结果如何配对？出现异常或悬挂调用时如何保持状态一致？
5. 工具数量增长后，如何控制上下文成本并保持选择准确性？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [工具形态与 Function Calling](tool-surfaces-and-function-calling.md) | 函数工具、宿主工具、MCP、Skills；调用回路、Schema、并行调用与流式组装 |
| [工具设计](tool-design.md) | Agent-Computer Interface；命名、描述、参数 Schema、校验、错误语义与结果格式 |
| [工具循环与状态一致性](tool-loop-and-state-consistency.md) | 调用与结果配对、多工具调用、悬挂调用、失败回滚与错误分层 |
| [工具规模化](tool-scaling.md) | 上下文成本、选择准确性、命名空间、按需加载、程序化与并行调用、工具治理 |

## 与相邻单元的关系

- **上游**：[模型](../01-model/index.md) 决定是否发起工具调用；[指令与上下文](../02-instructions-and-context/index.md) 决定工具 Schema 与工具结果如何进入上下文；
- **协作**：[编排与运行时](../04-orchestration-and-runtime/index.md) 驱动工具调用循环并决定继续或停止；
- **下游**：[执行环境](../05-execution-environment/index.md) 决定工具在何处执行；[护栏与安全](../07-guardrails-and-safety/index.md) 决定权限、审批与副作用约束。

## 最小实现映射

最小 Agent 至少需要：

- 一个统一的工具契约（名称、描述、参数 JSON Schema）；
- 工具注册与 Schema 汇总，供模型请求时使用；
- 按名称调度工具，捕获未知工具、参数错误与执行异常并返回统一失败结果；
- 正确回传工具结果消息并维护调用 ID 配对；
- 对工具输出做有界截断，避免挤占上下文。

## FAQ

1. 工具和动作有什么区别？
   工具（Tool）是被模型调用并执行的外部函数或服务；动作（Action）是工具被调用后实际产生的操作。工具是契约，动作是执行结果。
2. 工具执行失败应该抛异常吗？
   预期内的业务失败（参数无效、文件不存在、无匹配结果等）应返回失败结果，让模型解释或换方案；运行时或协议级故障才向上抛出。
3. 新增工具需要改 Agent 核心吗？
   不需要。核心只通过工具契约与网关按名称调度，新增工具只需注册新契约。

## 参考来源

- [Function calling — OpenAI](https://developers.openai.com/api/docs/guides/function-calling)
- [Tools — OpenAI](https://developers.openai.com/api/docs/guides/tools)
- [Tool use with Claude — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- [Writing effective tools for agents — Anthropic](https://www.anthropic.com/engineering/writing-tools-for-agents)
- [Tools — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/tools/)

本章内容为基于 OpenAI / Anthropic 官方资料的整理与改写；如与官方最新文档不一致，以官方为准。
