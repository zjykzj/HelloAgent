# 术语表

本页按《学习 Agent》的核心单元组织常用术语。正文首次出现术语时也会结合上下文说明。

## Agent 与 Runtime

| 术语 | 含义 |
|---|---|
| Agent（智能体） | 由模型、instructions、工具、护栏等配置组成的系统，在 Runtime 驱动下通过工具与环境交互。 |
| Runtime（运行时） | 承载并执行 Agent 的系统：装配上下文、调用模型、驱动循环、执行工具、维护状态、落实约束并管理环境。 |
| Model Call（模型调用） | 向 LLM 发送一次请求并得到回复。 |
| Turn（回合） | 一次应用层输入触发的工作单元，可包含多次模型调用与工具执行。 |
| Run（运行） | Agent 循环的一次执行实例，可流式消费、暂停与恢复。 |
| Session（会话） | 跨多个 Turn 保留的持久状态容器。 |
| State（状态） | 可序列化、用于恢复运行所需的上下文、历史与未完成步骤。 |
| Event / Item / Result | Event 是运行中的增量通知；Item 是会话/运行中保存的输入输出与动作条目；Result 是运行结束时返回的应用层输出。 |
| Interruption（中断） | 运行因审批等原因暂停时返回的待处理项。 |
| 运行形态（Runtime Ownership） | 循环、状态、工具执行与环境等职责由谁承担：应用自管循环、应用内 SDK、托管服务。 |
| 本地上下文（Local Context） | 应用持有、不发送给模型的上下文（认证用户、数据库连接、密钥等）。 |

## 模型与上下文

| 术语 | 含义 |
|---|---|
| LLM（大语言模型） | 根据上下文预测并生成文本的概率模型；只负责“说”，不能直接执行动作。 |
| Token | 模型处理文本的基本单位；输入与输出 Token 总量决定成本并受上下文窗口限制。 |
| 上下文窗口（Context Window） | 单次模型调用能接收的最大 Token 数，包含 instructions、历史消息、工具 Schema 与工具结果等。 |
| 上下文腐化（Context Rot） | 上下文越长，模型准确回忆与利用其中信息的能力下降的现象。 |
| 提示词（Prompt） | 发给模型的输入文本；广义上包含系统提示词、用户输入与上下文内容。 |
| 系统提示词（System Prompt） | 设定模型角色、行为规则与安全运行时信息的指令。 |
| Instructions | Agent 的角色、任务、约束、风格与输出要求；可静态配置或动态构造。 |
| 消息角色（Role） | 对话消息的发送方标识：`system`、`developer`、`user`、`assistant`、`tool` 等。 |
| 上下文工程（Context Engineering） | 在每一步模型推理前，策展并维护最优 Token 集合的策略与实践。 |
| 思维链（Chain-of-Thought） | 引导模型显式写出中间推理步骤的技术；显式推理不一定是内部决策的可靠记录。 |
| 推理模型（Reasoning Model） | 在回答前进行更长内部推理的模型，通常以更高延迟/成本换取推理质量。 |
| 结构化输出（Structured Output） | 让模型按指定 Schema 返回结构化数据的能力。 |
| 采样参数（Temperature / Top-p） | 控制生成随机性与多样性的解码参数。 |

## 工具与动作

| 术语 | 含义 |
|---|---|
| Tool（工具） | Agent 可以调用的外部能力；通常由名称、描述、参数 Schema 与执行实现组成。 |
| Function Calling | 模型以结构化方式返回函数调用请求（名称 + 参数）的协议；常与 Tool Calling 混用。 |
| Tool Calling / Tool Use | 模型调用外部工具的统称，包括自定义函数、宿主工具与远程/MCP 工具。 |
| 工具 Schema | 描述工具的 `name`、`description` 与参数 `parameters`（JSON Schema）。 |
| `tool_calls` | 模型回复中请求工具调用的字段，包含调用 id、工具名与参数。 |
| `tool_call_id` | 工具调用请求的标识；回传结果的 tool 消息用它与请求配对。 |
| `tool_choice` | 控制模型是否/必须调用工具的策略（如 auto / none / required 或指定工具）。 |
| 并行工具调用（Parallel Tool Calls） | 一次模型回复中请求多个工具调用，运行时分别执行并回传结果。 |
| Agent-Computer Interface（ACI） | 面向 Agent 的工具接口设计，包括清晰的工具语义、参数、输出与错误信息。 |
| Hosted / Built-in Tool | 平台或运行时提供并执行的工具，如 Web 搜索、文件搜索、Shell、Computer use 等。 |
| MCP（Model Context Protocol） | 让 Agent 通过统一协议连接外部工具与数据服务的标准。 |
| Skills | 可复用的指令/流程/脚本能力包，按需加载到运行环境中。 |
| Namespace | 把一组相关工具分组的命名空间，配合简短描述与按需加载减少上下文占用。 |
| Deferred Loading / Tool Search | 将部分工具延迟加载，需要时再搜索并注入 Schema，以降低初始上下文占用。 |
| Programmatic Tool Calling | 模型生成代码在隔离运行时中编排工具调用（循环、并行、条件）。 |
| 幂等（Idempotent） | 同一操作重复执行不会产生额外副作用的性质。 |
| 悬挂 `tool_call` | 历史中存在带 `tool_calls` 的 assistant 消息却缺少对应 tool 结果；后续模型请求会失败。 |

## 执行环境

| 术语 | 含义 |
|---|---|
| Environment（执行环境） | Agent 执行命令、读写文件、运行代码的环境；可为本地、容器/沙箱或远程环境。 |
| Sandbox（沙箱） | 限制执行环境破坏范围与资源使用的隔离边界；不能替代权限审批。 |
| Session / Environment / Sandbox | 会话保存对话与状态；环境保存文件、进程与产物；沙箱是隔离与资源限制边界，生命周期各自独立。 |
| Code Interpreter | 在隔离环境中执行模型生成代码的工具形态。 |
| Computer Use | 模型操作浏览器或桌面界面的能力形态。 |
| 最小权限（Least Privilege） | 只授予完成任务所需的文件、网络、进程与凭据权限。 |

## 状态与记忆

| 术语 | 含义 |
|---|---|
| 工作记忆 / 上下文窗口 | 当前一次模型调用可见的全部 Token，不是持久存储。 |
| 会话状态（Session State） | 一次会话跨多个请求保存的历史、检查点与运行状态。 |
| 长期记忆（Long-term Memory） | 跨会话保存的事实、偏好与经验，需要主动读写、更新与遗忘。 |
| RAG（检索增强生成） | 从外部知识库检索相关内容注入上下文，解决知识获取与时效性问题。 |
| Agentic RAG | 由 Agent 动态决定检索计划、查询与多轮检索的 RAG 形态。 |
| Embedding / Rerank | 将文本映射为向量用于检索，以及对候选结果重新排序。 |
| Chunking | 将文档切分为可检索片段的过程。 |
| 记忆污染（Memory Contamination） | 错误或被注入的信息写入记忆并长期影响后续行为。 |
| 检查点（Checkpoint） | 记录本轮开始时的状态位置，用于失败回滚或恢复。 |

## 编排与控制模式

| 术语 | 含义 |
|---|---|
| Orchestration（编排） | 决定何时调用模型、执行工具、继续或停止的控制组织方式。 |
| Workflow（工作流） | 由预定义代码路径编排 LLM 与工具的模式，可预测、可审计。 |
| Agent（自主代理模式） | 由模型动态决定流程与工具使用的模式；需要反馈与明确停止条件。 |
| Prompt Chaining | 把任务拆成顺序步骤，步骤间加入程序化检查。 |
| Routing | 对输入分类后分发到专门的后续处理。 |
| Parallelization | 并行执行独立子任务（分段）或重复采样投票。 |
| Orchestrator-Workers | 中央模型动态分解任务、委派给 worker 并综合结果。 |
| Evaluator-Optimizer | 生成者与评估者循环协作，直到满足质量标准。 |
| ReAct | Reasoning + Acting：推理与行动交替，根据观察结果决定下一步。 |
| Plan-and-Execute | 先生成显式计划，再逐步执行并按结果重规划（研究性模式，见进阶地图）。 |
| ReWOO | 先规划带占位符的工具调用，再执行并填充结果，减少模型调用（研究性模式，见进阶地图）。 |
| Reflection / Reflexion | 生成后自检、批评并修订；基础课通过 Evaluator-Optimizer 介绍迭代改进。 |
| Tree Search / LATS | 把推理视为树搜索，多路径探索、评估与回溯（研究性模式，见进阶地图）。 |
| Multi-Agent | 多个 Agent 通过 Manager（agents-as-tools）或 Handoff 协作。 |
| Handoff | 把控制权与后续回复所有权转交专家 Agent。 |
| Agent as Tool | 主 Agent 保留最终答复所有权，把专家 Agent 当作受限能力调用。 |

## 护栏与安全

| 术语 | 含义 |
|---|---|
| Guardrail（护栏） | 自动校验输入、输出或工具行为并阻止越界的机制；也包含轮数、预算、超时等硬性限制。 |
| Permission（权限） | 控制哪些动作允许执行、哪些需要确认或禁止。 |
| Approval（审批） | 高风险或副作用操作前暂停等待人工批准/拒绝。 |
| HITL（Human-in-the-Loop） | 在关键步骤引入人类确认、决策或干预。 |
| 提示注入（Prompt Injection） | 不可信内容中夹带指令，诱导模型偏离原任务或违反规则。 |
| 间接提示注入（Indirect Prompt Injection） | 注入指令隐藏在工具结果、网页或文档等外部数据中。 |
| 风险分级（Risk Tier） | 按只读/写入、可逆性、权限与财务影响划分工具风险。 |
| Tripwire | 触发安全拦截的检测点或信号。 |
| 数据最小化（Data Minimization） | 只向外部工具或模型发送完成动作所必需的字段。 |

## 观测与评测

| 术语 | 含义 |
|---|---|
| Observability（可观测性） | 通过事件、日志、追踪与指标理解 Agent 行为与性能。 |
| Trace / Span | 一次请求的完整调用链及其中的单个操作片段。 |
| Trajectory Evaluation（轨迹评测） | 评估执行过程（工具选择、步骤、权限、成本），而不仅看最终答案。 |
| Outcome Evaluation（结果评测） | 评估最终输出是否正确、完整、满足要求。 |
| LLM-as-Judge | 用模型按标准评价输出质量；需注意偏好偏差与评分稳定性。 |
| Eval-driven Development | 用评测集与指标驱动提示词、工具与模型变更的开发方式。 |
| 离线 / 在线评测 | 离线使用固定数据集回归；在线观察真实流量与用户反馈。 |
| Fake LLM / 假模型 | 测试中按脚本回放回复的替身，用于不调用真实 API 的确定性验证。 |
| Smoke Test（冒烟测试） | 可选的人工真实 API 验证，不纳入确定性回归。 |
| 契约测试（Contract Test） | 验证模块接口、错误语义与边界行为的测试。 |
| 回滚（Rollback） | 出错或中断时删除本轮已追加消息，保证历史完整、无悬挂 `tool_call`。 |
