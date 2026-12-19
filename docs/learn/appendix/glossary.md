# 术语表

本页集中解释学习与使用过程中出现的术语。每课首次出现术语时也会结合上下文说明。

## 模型与对话

| 术语 | 含义 |
|---|---|
| LLM(大语言模型) | 根据上下文预测并生成文本的模型。它只负责"说",不能直接执行代码。 |
| Token | 模型处理文本的基本单位。输入与输出的 token 总数决定调用成本,并受上下文窗口限制。 |
| 上下文窗口(Context Window) | 单次模型调用能接收的最大 token 数,包含系统提示词、历史消息与工具 schema。 |
| 提示词(Prompt) | 发给模型的输入文本。 |
| 系统提示词(System Prompt) | 位于消息列表首位的 `system` 消息,用来设定模型的角色、环境与行为规则。 |
| 消息角色(Role) | 对话消息的发送方标识:`system`、`user`、`assistant`、`tool`。 |
| 思维链(Chain-of-Thought, CoT) | 引导模型显式写出中间推理步骤的技术;注意显式推理不一定忠实反映内部决策。 |
| 提示注入(Prompt Injection) | 外部内容中夹带指令,诱导模型偏离原任务或违反规则;需要代码层权限与校验防护。 |
| 流式输出(Streaming) | 模型边生成边返回文本增量,交互层可实时显示。 |
| 多轮 | 会话跨多次请求保留历史,后续问题可以指代前文。 |
| 多步 | 单次请求内连续执行多次工具调用。 |
| 项目记忆(Memory File) | 启动时注入系统提示词的项目约定文件,本工程默认为 `CLAUDE.md`。 |

## Agent 与工具调用

| 术语 | 含义 |
|---|---|
| Agent(智能体) | LLM + 工具 + 循环:模型决策、工具执行、结果回传后再决策。 |
| ReAct | Reasoning + Acting 的概念框架:模型交替进行 Thought(思考)、Action(行动)、Observation(观察)。 |
| Function Calling(FC) | 模型以结构化形式返回函数调用请求(函数名 + 参数)的协议;狭义指调用自定义函数,广义常与 Tool Calling 混用。 |
| Tool Calling / Tool Use | 模型调用外部工具的统称,包括自定义函数、内置工具与远程/MCP 工具;多数语境下与 Function Calling 同义,字段名因厂商而异(如 `tool_calls` / `tool_use`)。 |
| 工具(Tool) | Agent 可以调用的外部能力,本工程中是纯 Python 函数加一份元数据。 |
| 工具 Schema | 描述工具的 `name`、`description` 与参数 `parameters`(JSON Schema),供模型判断何时调用、如何填参。 |
| `tool_choice` | 控制模型是否/必须调用工具的策略(如 auto / none / required 或指定工具)。 |
| 并行工具调用 | 一次模型回复中请求多个工具调用,运行时分别执行并回传结果。 |
| `tool_calls` | 模型回复中请求调用工具的字段,包含每个调用的 `id`、工具名与参数。 |
| `tool_call_id` | 工具调用请求的标识;回传工具结果的消息用它与请求配对。 |
| `ToolSpec` | 工具元数据契约:名字、描述、参数 JSON Schema 与 `read_only` 标记。 |
| `ToolResult` | 工具结果契约:成功标志、结果数据或错误消息。 |
| 工具网关(Gateway) | 负责工具注册、schema 汇总、元数据查询与按名调度的组件;编排层与应用层之间唯一的耦合点。 |
| 任务编排层(Agent 层) | 维护会话历史、驱动循环、决定何时调用 LLM 与工具的层。 |
| 应用层(工具层) | 具体执行任务的工具代码,对 LLM 无感知。 |
| 只读工具(Read-only Tool) | `read_only=True` 的工具,无副作用,执行前无需确认。 |

## 工具生态与规模化

| 术语 | 含义 |
|---|---|
| Hosted / Built-in Tool | 平台或运行时提供并执行的工具,如 Web search、File search、Shell、Computer use 等;有独立计费、数据策略与权限限制。 |
| Custom / Freeform Tool | 模型返回自由文本(可带语法约束)而非 JSON Schema 参数的工具,适合代码/文本类输出。 |
| MCP(Model Context Protocol) | 让 Agent 通过统一协议连接外部工具服务的标准;需关注工具过滤、审批、信任与数据安全。 |
| Skills | 可复用的指令/流程/脚本能力包,按版本加载到运行环境中;不同于单次函数工具。 |
| Namespace | 把一组相关工具分组的命名空间,配合简短描述与按需加载减少上下文占用。 |
| Tool Search / Deferred Loading | 将部分工具延迟加载,模型需要时再搜索并注入 Schema,以降低 token 与初始工具数量。 |
| Programmatic Tool Calling | 模型生成代码(如 JavaScript)在隔离运行时中编排工具调用(循环/并行/条件)。 |
| Strict Mode | 要求函数调用严格符合 JSON Schema 的模式(如 `additionalProperties: false`、所有字段 required)。 |
| `allowed_tools` | 限制模型可调用工具子集的配置(可用于 `tool_choice` 或 MCP 工具过滤)。 |
| `parallel_tool_calls` | 控制一次模型回复是否允许并行请求多个工具调用的开关。 |

## 运行时与执行

| 术语 | 含义 |
|---|---|
| Instructions | Agent 的角色、任务、约束、风格与输出要求等指令;可静态或按上下文动态构造。 |
| Run(运行) | Agent 循环的一次执行实例,可流式消费、暂停与恢复。 |
| Turn(回合) | 一次应用层输入触发的工作单元;一个回合内可包含多次模型与工具调用。 |
| Environment(执行环境) | Agent 执行命令、代码、读写文件的运行环境;可为本地、容器/沙箱或远程环境。 |
| Sandbox(沙箱) | 限制执行环境破坏范围与资源的隔离边界;不能替代权限审批。 |
| Event / Item | Event 是运行中的增量通知;Item 是会话/运行中记录的输入、输出、工具调用与结果等条目。 |
| Approval / Paused Run | 副作用操作前暂停运行等待人工批准/拒绝;应保存可恢复 state,审批后恢复同一个 run。 |
| Interruption / Resumable State | 暂停运行返回的待处理项与可序列化状态,用于延迟审批或中断后续接。 |
| Handoff | 把控制权与后续回复所有权移交专家 Agent 的协作方式。 |
| Agent as Tool | 主 Agent 保留最终答复所有权,把专家 Agent 当受限能力调用的协作方式。 |
| 状态续接策略 | 多轮状态携带方式:本地历史重放、会话对象、服务端会话 ID、服务端响应链 ID;同一对话应只选一种。 |
| 本地上下文(Local Context) | 应用持有、不发送给模型的上下文(认证用户、数据库连接、密钥等),工具执行时按需注入。 |
| Input / Output / Tool Guardrail | 分别在输入进入、最终输出前、具体工具调用前后自动校验并可拦截的护栏类型。 |

## Agent 模式与知识增强

| 术语 | 含义 |
|---|---|
| 控制模式 | Agent 安排"决策—行动—观察"流程的方式,如 ReAct、Plan-and-Execute、Workflow。 |
| Plan-and-Execute | 先产出显式计划再逐步执行,可按观察结果重规划;适合长任务与需要审计的场景。 |
| ReWOO | Reasoning Without Observation:先规划带占位符的工具调用,再执行并填充结果,减少 LLM 调用。 |
| Reflection / Reflexion | 生成后自检、批评并修订,必要时重试;用于提高结果质量。 |
| LATS / Tree Search | 将推理视为树搜索,多路径探索、评估与回溯;适合复杂推理,成本高。 |
| Workflow | 固定流程或 DAG 编排,模型只负责部分节点;稳定可控但灵活性低。 |
| Multi-Agent | 多个角色分工、协作或辩论;适合复杂任务,协调成本高。 |
| RAG(检索增强生成) | 从外部知识库检索相关内容并放入上下文,解决知识获取与时效性问题。 |
| 长期记忆 | 跨会话保存的事实、偏好或经验,不同于当前上下文窗口与单次会话历史。 |
| 上下文工程(Context Engineering) | 设计、裁剪、压缩与组织进入模型上下文的内容,以在预算内提供最有效信息。 |
| HITL(Human-in-the-Loop) | 在关键步骤引入人类确认或干预。 |
| 可观测性 / 评测 | 记录并分析调用轨迹、工具结果、耗时与成本,同时评估最终结果与执行过程。 |
| 轨迹评测(Trajectory Evaluation) | 评估 Agent 执行过程(工具选择、步骤、权限、成本),而不仅看最终答案。 |
| LLM-as-Judge | 用模型按标准评价输出质量;需注意偏好偏差与评分稳定性。 |
| 沙箱(Sandbox) | 限制工具/代码执行破坏范围的隔离环境。 |

## 交互与可靠性

| 术语 | 含义 |
|---|---|
| 斜杠命令(Slash Command) | 以 `/` 开头的本地命令,由 CLI 直接处理,不发送给模型。 |
| 权限确认(Permission) | 执行有副作用的工具前询问用户;支持允许一次、总是允许、拒绝。 |
| 护栏(Guardrail) | 自动校验输入/输出/工具行为并阻止越界的机制;也包含最大轮数、预算、超时等硬性限制。 |
| 回滚(Rollback) | 出错或中断时删除本轮已追加的消息,保证历史完整、没有悬挂的 `tool_call`。 |
| 悬挂 `tool_call` | 历史中有带 `tool_calls` 的 assistant 消息,却缺少对应的 tool 结果消息;下一次模型调用会报错。 |
| `LLMError` | 统一的模型调用错误,带有面向用户的 message、错误类型 kind 与调试 detail。 |
| 事件(Event) | 编排层发给交互层的通知:`TextDelta`、`ToolStart`、`ToolEnd`。 |
| 会话(Session) | 跨多个回合持久的对话与运行状态;本工程保存为 `.helloagent/sessions/<id>.jsonl`。 |
| 压缩(Compact) | 把较长历史交给模型总结为摘要,替换旧消息以节省上下文。 |
| 思考模式(Thinking) | 模型在给出最终答复前输出显式推理过程。本工程默认关闭,以保证工具调用以结构化形式输出。 |
| 假 LLM(Fake LLM) | 测试中按脚本回放回复的替身,用来在不调用真实 API 的情况下验证编排逻辑。 |
| 契约(Specification) | 系统的权威约定,定义接口、行为与边界;本工程位于 `specs/` 与 `contracts/`。 |
