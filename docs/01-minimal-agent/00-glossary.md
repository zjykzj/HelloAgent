# 术语表

> 本主题涉及的中英文术语与简称，按后续各篇文档分别列出，阅读时按需查阅。

本主题的名词集中在这里说明，不要求提前记忆。每一节对应其后的一篇文档，列出该篇新引入或重点使用的术语；正文首次出现时会结合上下文简要说明。代码或字段名保持原样（如 `tool_call_id`）。

> 命名说明：概念与英文术语以 OpenAI 与 Anthropic 官方文档为准；两家用词不同时并列注明。

## 能力与边界

- **工具（tool）**：程序预先提供给模型调用的小函数。模型提出调用请求，程序执行并返回结果；模型看不到工具的内部实现。
- **访问密钥（API key）**：访问模型服务所需的密钥，用于请求鉴权，不应出现在系统指令、对话历史或日志中。
- **终端（terminal）**：通过文字输入输出与程序交互的命令行环境。

## 架构与单元

- **单元（unit）**：按职责划分的实现部分，有明确的责任边界与对外约定。
- **模型（model）**：通过接口接收文本，并生成回答或工具调用请求的服务。
- **消息（message）**：对话中的一条内容，带有角色。
- **角色（role）**：消息的身份标记；本主题使用 `user`（用户）、`assistant`（模型）与 `tool`（工具结果）。
- **系统指令（instructions / system prompt）**：每次请求模型时附带的说明，用来告诉模型扮演什么角色、任务是什么、可以使用哪些工具、回答有什么要求。
    - OpenAI 文档多用 `instructions`，Anthropic 文档多用 `system prompt`。
- **工具调用请求（tool call / tool use）**：模型返回的一项请求，包含调用 ID、工具名与参数。
    - OpenAI 文档多用 `tool call`，Anthropic 文档多用 `tool use`。
- **调用 ID（tool call ID，`tool_call_id`）**：一次工具调用请求的唯一标识，回传结果时使用同一个 ID 进行配对。
    - OpenAI 的字段名为 `tool_call_id`，Anthropic 对应字段名为 `tool_use_id`。
- **工具说明（tool definition）**：用 JSON 写出的工具介绍，包括名称、用途、参数类型与必填项，其中参数部分常用 JSON Schema 描述。模型只能看到工具说明，看不到工具的实现。
- **工具实现（tool implementation）**：按工具说明完成具体功能的函数，接收参数并返回工具结果；不感知模型与对话过程。
- **对话历史（conversation history）**：本次运行期间所有消息组成的有序列表。
- **契约（contract）**：单元之间约定好的数据形状与语义，实现语言可以不同，但含义保持稳定。
- **工具说明结构（ToolSpec）**：工具说明的数据结构，包含名称、用途描述与参数结构。
- **工具结果（ToolResult）**：工具执行的统一结果，包含成功或失败标志、结果数据或错误信息，以及是否发生截断的标记。
- **模型回复（ModelReply）**：模型客户端解析后的回复，包含文字、工具调用请求列表与模型返回的原始消息。
- **原始消息（raw message）**：模型返回的未经改写的原始消息（通常是 `assistant` 消息），必须原样写回对话历史以保持工具调用配对。
- **Agent 响应（AgentResponse）**：Agent 核心返回给交互入口的结果，包含最终文字与可选的步骤记录。
- **步骤记录（step record）**：每次工具调用的摘要记录，包含调用 ID、工具名、成功与否与结果摘要。
- **公开入口（public entry point）**：单元对外暴露的唯一调用接口，例如 Agent 核心对外提供的对话入口。
- **假模型（fake model）**：按脚本回放文字回复、工具调用请求或异常的测试替代品。
- **假工具（fake tool）**：按脚本或固定行为返回工具结果的测试替代品，用于不依赖真实工具实现进行测试。
- **非法输入错误（invalid input error）**：输入不合法时由 Agent 核心在修改历史前拒绝，并向上传递给交互入口的错误。
- **模型客户端（model client）**：负责构造模型请求、解析模型回复并转换模型错误的单元。
- **工具契约与网关（tool contract and gateway）**：负责定义工具说明与结果格式、登记工具、按名执行工具并统一失败结果的单元。
- **Agent 核心（agent core）**：负责组装上下文、维护对话历史、驱动模型与工具循环、控制停止条件与回滚的单元。
- **配置与启动装配（configuration and startup wiring）**：负责读取配置、校验必填项、创建并连接各单元的单元。
- **交互入口（interactive entry）**：负责读取输入、调用 Agent 公开入口、展示回复与错误的单元。
- **依赖方向（dependency direction）**：单元之间“谁依赖或调用谁”的方向；本主题要求依赖单向，避免反向依赖。

## 单元一：模型客户端

- **工具调用参数（tool call arguments）**：模型为一次工具调用生成的参数数据，通常以 JSON 字符串或结构化对象返回。
- **参数降级（argument fallback）**：参数不是合法 JSON 或解析结果不是对象时，转为空对象 `{}`，交给工具网关按参数要求返回失败结果。
- **工具选择策略（tool choice）**：控制模型是否必须调用工具或可自行决定是否调用的请求设置；本主题使用“自动选择”。
- **响应规范化（response normalization）**：把模型返回的工具调用参数解析并整理为一致结构，同时保持与原始消息一致。
- **无状态（stateless）**：模型每次调用只根据本次传入的内容生成回复，本身不保存跨调用的对话状态。
- **幻觉（hallucination）**：模型生成看似合理但缺乏依据或不符合事实的内容。
- **模型错误（model error / LLM error）**：网络、鉴权、协议或服务端错误统一包装后的错误类型。

## 单元二：工具契约与网关

- **工具网关（tool gateway）**：统一登记工具、整理工具说明、按名称执行工具并转换失败结果的部件。
- **工具登记（tool registration / registry）**：把工具说明与函数实现关联起来，供网关按名称查找。
- **按名调度（dispatch by name）**：根据模型请求中的工具名找到并执行对应函数。
- **JSON Schema**：用 JSON 描述参数结构、类型与必填项的格式。
- **纯函数（pure function）**：只根据输入返回结果、不依赖或修改外部状态的函数；本主题的工具实现保持为纯函数。
- **失败兜底（failure fallback）**：把未知工具、参数错误、执行异常与非法返回值统一转换成失败结果的行为。
- **截断（truncation）**：结果超过长度上限时，由工具网关在返回前裁剪内容并标明发生了截断，避免挤占上下文。

## 单元三：Agent 核心

- **上下文（context）**：每次发给模型的全部内容，包括系统指令、对话历史与工具说明。
- **停止条件（stop condition）**：结束重复过程的条件，例如模型不再请求工具或达到最大轮数。
- **最大轮数（max rounds）**：单次用户请求内最多调用模型的轮数上限。
- **回滚（rollback）**：撤销本轮新增的全部消息，恢复到本轮开始前的历史状态。
- **不变量（invariant）**：无论成功还是失败都必须保持成立的历史规则。
- **错误分层（error layering）**：把配置错误、模型错误、工具业务失败、Agent 错误与非法输入错误分开处理。
- **序列化（serialization）**：把工具结果转换成文本，以便写回对话历史。

## 单元四：配置与启动装配

- **配置（configuration）**：程序启动前读取的模型名、服务地址、访问密钥与最大轮数等设置。
- **环境变量（environment variables）**：操作系统提供给程序的键值配置；优先级高于本地配置文件。
- **本地配置文件（local configuration file，如 `.env`）**：存放在本地的配置集合，通常不纳入版本控制。
- **配置校验（configuration validation）**：启动时检查必填项与格式，缺失或非法时尽早失败。
- **依赖注入（dependency injection）**：通过构造函数或显式参数把创建好的对象传给需要它的单元，避免全局可变状态。
- **启动装配（startup wiring）**：在启动阶段集中创建并连接各单元的过程。

## 单元五：交互入口

- **命令行界面（CLI，command-line interface）**：本主题中交互入口的具体实现形态，通过终端读取输入并展示回复与错误。
- **输入循环（input loop）**：重复读取输入、调用 Agent 并展示结果的循环。
- **EOF（end of file）**：输入结束信号；遇到 EOF 时干净退出。
- **错误恢复（error recovery）**：单次错误后给出提示并继续输入循环，而不是退出程序。

## 组装、测试与边界

- **确定性测试（deterministic test）**：输入与预期结果固定、可重复执行的测试；默认不调用真实模型服务。
- **测试隔离（test isolation）**：让测试不依赖真实网络、终端或外部状态，并彼此互不影响。
- **验收场景（acceptance scenario）**：从使用者视角描述的一组可观察行为，用来判断主题是否完成。
- **端到端验证（end-to-end verification）**：把所有单元连接起来，从输入到最终回复完整验证一次。
- **检查清单（checklist）**：完成实现前逐项确认的验收条款。

## 参考来源

- [Function calling — OpenAI](https://developers.openai.com/api/docs/guides/function-calling)
- [Tools — OpenAI](https://developers.openai.com/api/docs/guides/tools)
- [Tool use with Claude — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- [OpenAI Agents SDK — Agents](https://openai.github.io/openai-agents-python/agents/)
- [OpenAI Agents SDK — Tools](https://openai.github.io/openai-agents-python/tools/)
- [Agent SDK overview — Anthropic](https://code.claude.com/docs/en/agent-sdk/overview)
