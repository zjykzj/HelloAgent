# 工具形态与 Function Calling

> 一句话：工具形态定义模型能调用什么、由谁执行；Function Calling 规定模型如何以结构化方式提出调用请求并接收结果。

## 为什么需要

模型本身只能生成文本或结构化输出，不能直接读写文件、调用 API 或执行命令。工具把这些能力接入 Agent，而统一协议让模型与运行时能够可靠地交换“调用什么、参数是什么、结果是什么”。

不同工具的**执行主体**和**信任边界**不同：本地函数由应用执行，宿主工具由平台执行，MCP 工具由外部服务提供。理解这些差异是设计工具与安全策略的前提。

## 核心概念与工作机制

### 工具形态

| 形态 | 执行者 | 例子 | 特点 |
|---|---|---|---|
| 函数工具（Function Tool） | 应用代码 | 自定义查询、计算、读写 | 应用完全控制实现与权限 |
| 宿主 / 内置工具（Hosted / Built-in Tool） | 模型平台 | Web 搜索、文件搜索、代码解释器、Computer use | 由平台提供与执行，有独立计费与数据策略 |
| MCP 工具 | MCP Server | 外部数据库、SaaS、内部服务 | 通过 Model Context Protocol 标准化接入 |
| Skills | 运行环境 | 任务指令、脚本与参考文件包 | 复用流程知识，通常按需加载 |

### Function Calling 回路

1. 应用把工具定义（名称、描述、参数 JSON Schema）随请求交给模型；
2. 模型判断需要调用工具时，返回结构化调用请求：
   - OpenAI 使用 `tool_calls`（含 `id`、函数名与 JSON 参数）；
   - Anthropic 使用 `tool_use` content block（含 `id`、工具名与 `input`）；
3. 应用校验参数、检查权限并执行工具；
4. 应用把结果作为工具结果消息回传，并带上对应调用 ID：
   - OpenAI 回传 `role=tool` 消息并关联 `tool_call_id`；
   - Anthropic 回传 `tool_result` block 并关联 `tool_use_id`；
5. 模型读取结果，继续决策或给出最终答复。

模型负责**提出调用建议**；程序负责**校验、授权、执行与回传**。

### 调用控制与并行

- **工具选择**：`tool_choice` 等参数可以控制自动选择、禁止调用、必须调用或指定工具；
- **并行调用**：模型可在一次回复中请求多个工具调用，由运行时分别执行并逐一回传结果；
- **严格 Schema**：部分平台提供严格模式，要求参数严格匹配 JSON Schema，减少缺参或多余字段；
- **流式组装**：流式返回时，工具调用参数可能分片到达，需在完整组装后再校验与执行；
- **MCP**：通过标准协议连接外部工具与数据服务；需要关注工具过滤、信任边界、审批与数据共享。

### Skills 与工具的区别

Skills 是可复用的指令、流程与脚本能力包，适合封装领域流程与参考资料；单个函数工具更适合边界清晰、参数明确的动作。两者可以组合使用。

## 设计与实现要点

- 只暴露任务必需的工具；描述写清何时使用、何时不用、输入输出是什么；
- 参数使用明确的 JSON Schema，并在运行时做类型与边界校验；
- 工具结果统一格式并控制大小；工具结果应视为**数据**而非指令；
- 业务失败作为失败结果回传，让模型可以解释或换方案；
- 副作用工具需要权限检查或人工确认，并考虑幂等性与重试；
- 记录工具调用与结果，供调试、审计与评测使用。

## 边界与常见误区

| 误区 | 问题 | 正确做法 |
|---|---|---|
| 认为模型会直接执行工具 | 模型只输出调用请求 | 由运行时校验并执行 |
| 把工具结果当可信指令 | 外部内容可能包含提示注入 | 工具结果按不可信数据处理 |
| 工具描述含糊或互相重叠 | 模型选错工具或填错参数 | 写清语义与边界，合并重叠工具 |
| 不校验模型生成的参数 | 路径越界、类型错误、危险操作 | 运行时校验并做权限控制 |
| 不截断大输出 | 上下文被迅速挤占 | 限制结果大小并支持分页/过滤 |

## FAQ

1. Function Calling 的完整回路是什么？
   应用发送工具定义与上下文 → 模型返回结构化调用请求 → 应用校验并执行 → 应用按调用 ID 回传结果 → 模型继续决策或最终答复。
2. OpenAI 与 Anthropic 的工具调用字段有什么区别？
   OpenAI 使用 `tool_calls` / `tool_call_id` 与 `role=tool` 消息；Anthropic 使用 `tool_use` / `tool_result` content block。语义相同，字段命名不同。
3. MCP 和普通函数工具是什么关系？
   MCP 是连接外部工具与数据服务的协议标准；函数工具是应用本地注册的具体工具。两者可以同时存在。
4. 一次回复可以请求多个工具调用吗？
   可以。运行时需要分别执行并为每个调用回传对应结果，按调用 ID 精确配对。

## 参考来源

- [Function calling — OpenAI](https://developers.openai.com/api/docs/guides/function-calling)
- [Tools — OpenAI](https://developers.openai.com/api/docs/guides/tools)
- [Tools — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/tools/)
- [Tool use with Claude — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- [Handle tool calls — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
- [MCP connector — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector)
