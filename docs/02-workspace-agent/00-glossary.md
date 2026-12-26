# 术语表

> 本主题涉及的中英文术语与简称，按后续各篇文档分别列出，阅读时按需查阅。

本主题的名词集中在这里说明，不要求提前记忆。每一节对应其后的一篇文档，列出该篇新引入或重点使用的术语；正文首次出现时会结合上下文简要说明。代码或字段名保持原样（如 `tool_call_id`、`requires_approval`）。

上一主题已经出现的基础术语（如模型、消息、系统指令、工具调用请求、调用 ID、对话历史等）在本主题中保持原义；本表重点列出本主题新增与需要再次强调的术语。

> 命名说明：概念与英文术语以 OpenAI 与 Anthropic 官方文档为准；两家用词不同时并列注明。本主题中“确认器”“确认请求”等接口名称属于教学参考实现选择，不是官方规定的唯一名称。

## 能力与边界

- **工作区（workspace）**：使用者交给 Agent 操作的一个目录；程序只允许在这个目录及其子目录内查看、读取、搜索和修改文件。
- **工作区根目录（workspace root）**：工作区对应的最上层目录；所有文件路径都相对于它解析，或最终必须落在它里面。
- **工作区边界（workspace boundary）**：程序对文件访问范围的限制：只允许工作区根目录及其子目录内的路径。它是应用层的访问限制，不是操作系统级的隔离环境。
- **确认（confirmation / approval）**：在执行会修改文件的工具之前，向使用者说明将要进行的操作并等待允许或拒绝。官方资料中常用 human-in-the-loop 或 tool approval 表述。
- **确认提示（confirmation prompt）**：终端里展示给使用者的询问，包含工具名、操作摘要与目标路径，默认选择为拒绝。
- **拒绝执行（denial）**：使用者不允许某一次文件修改；对应的工具不会执行，文件保持原样。
- **只读操作（read-only operation）**：只查看内容、不改变工作区文件的动作，如列出目录、读取文件、搜索文本。

## 架构与单元

- **单元（unit）**：按职责划分的实现部分，有明确的责任边界与对外约定。
- **契约（contract）**：单元之间约定好的数据形状与语义，实现语言可以不同，但含义保持稳定。
- **工具说明结构（ToolSpec）**：工具说明的数据结构，包含名称、用途描述、参数结构与确认要求标记。
- **确认要求标记（`requires_approval`）**：工具说明中的程序侧字段，表示调用该工具前是否需要使用者确认；默认不需要，写入类工具需要。
- **工具结果（ToolResult）**：工具执行的统一结果，包含成功或失败标志、结果数据或错误信息，以及是否发生截断的标记；使用者拒绝执行也表示为失败结果。
- **模型回复（ModelReply）**：模型客户端解析后的回复，包含文字、工具调用请求列表与模型返回的原始消息。
- **Agent 响应（AgentResponse）**：Agent 核心返回给交互入口的结果，包含最终文字与可选的步骤记录。
- **步骤记录（step record）**：每次工具调用的摘要记录，包含调用 ID、工具名、是否经过确认、成功与否与结果摘要。
- **只读工具（read-only tool）**：只查看、不改变工作区内容的工具，如列目录、读文件、搜索文本；本主题中无需确认。
- **写入工具（write tool）**：会创建、覆盖或修改工作区文件的工具；本主题中执行前必须获得使用者确认。执行后会改变程序外部状态的操作常称为有副作用的操作（side effect），这类工具也常称为有副作用的工具（side-effecting tool）。
- **权限与审批（permission and approval）**：负责在需要确认的工具执行前收集使用者决定的单元；它不执行工具，也不直接绑定某一种交互方式。
- **确认器（approver）**：获取使用者决定的实现，例如终端里的文字问答或测试中的脚本替代品；它实现统一的确认接口，由交互入口提供并交给 Agent 核心使用。
- **确认请求（approval request）**：交给确认器与使用者查看的信息，至少包含工具名与操作摘要，通常还包含目标路径。
- **审批策略（approval policy）**：决定哪些工具调用必须进入确认流程的规则；本主题中只读工具直接执行，写入工具必须逐次确认。
- **默认拒绝（default deny / fail closed）**：在没有确认器、输入结束、中断或无法获得明确允许时，按拒绝处理，不执行工具。
- **路径边界校验（workspace path validation）**：每次文件工具调用前，对目标路径做解析与范围检查，确保最终路径位于工作区内。
- **依赖方向（dependency direction）**：单元之间“谁依赖或调用谁”的方向；本主题继续要求依赖单向，避免反向依赖。

## 单元一：模型客户端

- **工具调用参数（tool call arguments）**：模型为一次工具调用生成的参数数据，通常以 JSON 字符串或结构化对象返回。
- **参数降级（argument fallback）**：参数不是合法 JSON 或解析结果不是对象时，转为空对象 `{}`，交给工具网关按参数要求返回失败结果。
- **工具选择策略（tool choice）**：控制模型是否必须调用工具或可自行决定是否调用的请求设置；本主题继续使用“自动选择”。
- **响应规范化（response normalization）**：把模型返回的工具调用参数解析并整理为一致结构，同时保持与原始消息一致。
- **无状态（stateless）**：模型每次调用只根据本次传入的内容生成回复，本身不保存跨调用的对话状态。
- **模型错误（model error / LLM error）**：网络、鉴权、协议或服务端错误统一包装后的错误类型。
- **原始消息（raw message）**：模型返回的未经改写的原始消息（通常是 `assistant` 消息），必须原样写回对话历史以保持工具调用配对。

## 单元二：工具契约与网关

- **工具网关（tool gateway）**：统一登记工具、整理工具说明、按名称执行工具并转换失败结果的部件。
- **工具登记（tool registration / registry）**：把工具说明与函数实现关联起来，供网关按名称查找。
- **按名调度（dispatch by name）**：根据模型请求中的工具名找到并执行对应函数。
- **JSON Schema**：用 JSON 描述参数结构、类型与必填项的格式。
- **失败兜底（failure fallback）**：把未知工具、参数错误、执行异常与非法返回值统一转换成失败结果的行为。
- **截断（truncation）**：结果超过长度上限时，由工具网关在返回前裁剪内容并标明发生了截断，避免挤占上下文。
- **路径解析（path resolution / normalization）**：把相对路径与工作区根目录组合，消除 `.`、`..` 并解析符号链接，得到唯一的真实目标路径。
- **相对路径（relative path）**：相对于某个基准目录（本主题为工作区根目录）的路径。
- **绝对路径（absolute path）**：从文件系统根目录开始描述的完整路径；本主题中只有最终落在工作区内的绝对路径才可能被接受。
- **路径越界（path traversal / out-of-workspace path）**：通过 `..`、绝对路径或符号链接指向工作区之外的位置；所有文件工具必须拒绝。
- **符号链接（symbolic link / symlink）**：指向另一个文件或目录的特殊文件；校验路径时必须先解析其真实指向，防止借符号链接逃出工作区。
- **行范围读取（line-range read）**：只读取文件的指定行范围，而不是一次读出整个文件，用于控制返回内容大小。
- **精确替换（exact replacement）**：按完全匹配的原文查找目标位置并替换；原文不存在或出现多次时返回失败，不猜测替换哪一处。
- **覆盖写入（overwrite）**：目标文件已存在时用新内容覆盖原内容；本主题中属于需要确认的操作。

## 单元三：权限与审批

- **人工确认（human-in-the-loop / tool approval）**：在 Agent 执行有副作用的动作前，把决定权交回使用者；官方资料常用 human-in-the-loop 或 tool approval 表述。
- **单次确认（per-call approval）**：每一次需要确认的工具调用都单独询问，不复用之前的允许结果，也没有会话级永久授权。
- **确认流程（approval flow）**：Agent 核心发现工具需要确认后，由权限与审批构造确认请求、交给确认器、获得允许或拒绝决定的过程。
- **确认结果（approval decision）**：使用者对一次确认请求的决定，分为允许与拒绝两种。
- **拒绝结果（denial result）**：使用者拒绝后生成的标准失败结果，内容说明“用户拒绝执行”，用于回传模型而不是中断程序。
- **不可绕过（non-bypassable）**：确认要求与路径边界由程序代码强制执行，不依赖系统指令中给模型的文字要求，也不允许模型自行跳过。
- **确认器实现（approver implementation）**：实现确认器接口的具体部件，例如终端确认器；它只负责收集与返回使用者决定，不负责判断哪些工具需要确认。

## 单元四：Agent 核心

- **上下文（context）**：每次发给模型的全部内容，包括系统指令、对话历史与工具说明。
- **停止条件（stop condition）**：结束重复过程的条件，例如模型不再请求工具或达到最大轮数。
- **最大轮数（max rounds）**：单次用户请求内最多调用模型的轮数上限。
- **回滚（rollback）**：撤销本轮新增的全部消息，恢复到本轮开始前的历史状态。
- **不变量（invariant）**：无论成功还是失败都必须保持成立的历史规则。
- **错误分层（error layering）**：把配置错误、模型错误、工具业务失败、Agent 错误与非法输入错误分开处理。
- **序列化（serialization）**：把工具结果转换成文本，以便写回对话历史。
- **工具业务失败（tool business failure）**：工具正常返回的失败结果，例如路径越界、文件不存在或使用者拒绝执行；它作为结果回传模型，不触发回滚。

## 单元五：配置与启动装配

- **配置（configuration）**：程序启动前读取的模型名、服务地址、访问密钥、最大轮数与工作区根目录等设置。
- **环境变量（environment variables）**：操作系统提供给程序的键值配置；优先级高于本地配置文件。
- **本地配置文件（local configuration file，如 `.env`）**：存放在本地的配置集合，通常不纳入版本控制。
- **配置校验（configuration validation）**：启动时检查必填项与格式，缺失或非法时尽早失败；本主题还包括检查工作区根目录是否存在且为目录。
- **依赖注入（dependency injection）**：通过构造函数或显式参数把创建好的对象传给需要它的单元，避免全局可变状态。
- **启动装配（startup wiring）**：在启动阶段集中创建并连接各单元的过程。
- **工作区根目录配置（workspace root configuration）**：启动时确定并固定的工作区路径；确定后，工具只能使用该路径，不能由模型在调用时改变。

## 单元六：交互入口

- **命令行界面（CLI，command-line interface）**：本主题中交互入口的具体实现形态，通过终端读取输入、展示确认提示与回复。
- **输入循环（input loop）**：重复读取输入、调用 Agent 并展示结果的循环。
- **EOF（end of file）**：输入结束信号；在普通输入时遇到 EOF 干净退出，在确认提示中遇到 EOF 按拒绝处理。
- **错误恢复（error recovery）**：单次错误后给出提示并继续输入循环，而不是退出程序。
- **默认否（default no）**：确认提示的默认结果为拒绝；只有使用者明确输入肯定回答时才允许执行。
- **中断（interrupt）**：使用者通过键盘中断（如 Ctrl-C）中止当前输入；在确认提示中按拒绝处理，不执行修改文件的工具。

## 组装、测试与边界

- **确定性测试（deterministic test）**：输入与预期结果固定、可重复执行的测试；默认不调用真实模型服务。
- **测试隔离（test isolation）**：让测试不依赖真实网络、终端或外部状态，并彼此互不影响；文件测试使用临时工作区目录。
- **假确认器（fake approver）**：按脚本返回允许或拒绝决定的测试替代品，用于不依赖真实终端验证确认流程。
- **验收场景（acceptance scenario）**：从使用者视角描述的一组可观察行为，用来判断主题是否完成。
- **端到端验证（end-to-end verification）**：把所有单元连接起来，从输入到最终回复完整验证一次。
- **检查清单（checklist）**：完成实现前逐项确认的验收条款。

## 参考来源

- [Function calling — OpenAI](https://developers.openai.com/api/docs/guides/function-calling)
- [Tools — OpenAI](https://developers.openai.com/api/docs/guides/tools)
- [Tool use with Claude — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- [Writing effective tools for agents — Anthropic](https://www.anthropic.com/engineering/writing-tools-for-agents)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [OpenAI Agents SDK — Agents](https://openai.github.io/openai-agents-python/agents/)
- [OpenAI Agents SDK — Tools](https://openai.github.io/openai-agents-python/tools/)
- [Agent SDK overview — Anthropic](https://code.claude.com/docs/en/agent-sdk/overview)
