# Module Spec: Agent 循环（helloagent/agent.py）

> **Version:** v5.0 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；`sdk-tools.d.ts`、`claude --help` 与包内实现/二进制字符串核对）。工具调用循环与系统提示词中的工具名称按 Claude Code `Glob`/`Grep`/`Read`/`Write`/`Edit`/`Bash` 对齐；显式差异见 `architecture.md` 与各工具 spec 头部。

## 1. 职责

维护完整对话历史，驱动 Agent 循环（模型决策 ↔ 确认 ↔ 工具执行），实现最大轮数护栏与失败回滚；支持加载初始历史，并通过上下文管理构造发给模型的上下文视图。
对外暴露 Agent facade（见 `interfaces/spec_agent_facade.md`），并在循环过程中向调用方发出只读过程事件（见 `interfaces/spec_agent_events.md`）。
模型后端提供流式入口时优先通过流式入口调用并转发文本增量；不提供时回退到 `complete()`。确认步骤位于模型提出工具调用请求之后、工具网关执行之前；路径边界由文件工具执行，不由本模块承担；`Bash` 命令的工作目录持久化、超时、输出限制与进程清理由命令执行单元承担；会话文件读写、摘要与裁剪由会话与上下文单元承担；终端渲染不由本模块承担。
`Bash` 的非零退出码、超时、启动失败、参数错误与拒绝都属于工具业务结果：写回工具结果消息并继续循环，不触发系统级回滚；历史回滚只撤销本轮新增消息，不撤销命令已经产生的外部副作用。

用户通过 CLI `!` shell mode 直接输入的命令不经过模型工具调用与确认：`Agent.run_user_shell(command)` 直接调用工具网关的 `Bash` 工具（共享同一会话 cwd 与执行策略）并返回 `ToolResult`，不修改历史、不发出过程事件；随后 CLI 调用 `Agent.chat_user_shell(command, result, on_event=...)` 把规范化的 shell 上下文用户消息追加到完整历史，并自动执行一次模型循环。该循环的系统级异常或 `KeyboardInterrupt` 只回滚 shell 上下文消息之后新增的模型消息，保留用户直接命令的上下文记录。

## 2. 循环语义

`chat(message, *, on_event=None)` 流程：

1. 校验 `message` 是字符串且可编码为 UTF-8，且 `on_event` 为 `None` 或可调用对象；否则抛出 `ValueError`（不修改历史）；
2. 记录本轮起点 `start = len(history)`，追加 user 消息到完整历史；
3. 循环（最多 `max_rounds` 轮，轮次从 1 开始计数）：
   - 取当前工具说明 `schemas()`；
   - 通过上下文管理构造模型上下文视图：
     `context_messages = context_manager.build(system_prompt=self._system_prompt, messages=<不含系统指令的完整对话消息>, tools=schemas)`；
     若上下文构造抛出未预期异常，按系统级异常处理（见下）；摘要请求不产生过程事件；
   - 发出 `ModelRequestStarted(round_index, message_count=len(context_messages))`；
   - 记录模型开始时间并调用模型：
     - 若 `llm` 提供可调用的 `stream(messages, tools, on_text_delta=None)`，调用它；每收到非空文字片段，通过事件回调发出 `TextDelta(piece)`；
     - 否则调用 `llm.complete(context_messages, schemas())`，不发出 `TextDelta`；
     - 若抛出异常，执行 `del history[start:]` 回滚本轮新增消息后上抛；不补发 `ModelRequestFinished`；
   - 模型成功后发出 `ModelRequestFinished(round_index, duration_seconds=<实际耗时>, has_tool_calls=bool(reply.tool_calls))`；
   - 追加 assistant 原始消息 `reply.raw` 到完整历史；
   - 若 `reply.tool_calls` 非空：
     - 逐个处理工具调用：
       - 查询 `tools.registry.requires_approval(name)`；
       - 发出 `ToolCallStarted(call_id, name, arguments=参数快照, requires_approval)`；
       - 若需要确认：调用 `request_approval(name, arguments, approver=self._approver, workspace_root=self._workspace_root)`；
         - 决定为拒绝：不调用工具网关，生成 `ToolResult.failure("用户拒绝执行")`（若拒绝决定带非空 `feedback`，错误信息为 `"用户拒绝执行: <feedback>"`），确认状态 `denied`，执行耗时 `0.0`；
         - 决定为允许：调用工具网关 `call(name, arguments)` 并测量实际调用耗时，确认状态 `approved`；
       - 若不需要确认：直接调用工具网关 `call(name, arguments)` 并测量实际调用耗时，确认状态 `not_required`；
       - 发出 `ToolCallFinished(call_id, name, arguments=参数快照, result=结果快照, approval, duration_seconds=<实际执行耗时>)`；
     - 记录 `ToolCallRecord(call_id, name, arguments, result, approval)`；
     - 把结果序列化为 `role="tool"`、`tool_call_id=call.id` 的消息追加回完整历史；
     - 继续下一轮循环（被拒绝的调用同样产生一条工具结果消息）；
   - 若没有工具调用：
     - 返回 `AgentResponse(text=reply.text or "", steps=steps)`；
4. 循环次数用尽仍有工具调用 → 抛出
   `AgentError("达到最大轮数(N)，已中止")`；
5. `AgentError` 不回滚历史，已追加的 `tool_calls` 均有对应 tool 结果，保证历史配对完整；
6. 循环内发生 `KeyboardInterrupt`（调用被取消）与系统级异常相同：执行 `del history[start:]` 回滚本轮新增消息后上抛，保留初始历史与之前轮次；未完成步骤不补发成功结束事件。

## 3. 完整历史与初始历史

- 完整历史为 `list[dict]`，包含系统提示词、初始历史与本轮消息：
  - 首条为当前启动生成的 system 提示词；
  - 其后为构造 Agent 时传入的 `initial_history`（不含系统指令的副本）；
  - 之后跨 `chat()` 调用追加真实对话消息；
- 初始历史只包含 `user` / `assistant` / `tool` 消息；Agent 复制保存，外部修改传入列表不影响内部状态；包含 `system` 角色或结构非法时构造抛出 `ValueError`；初始历史中的工具调用不会被重新执行；
- 每轮追加顺序：user → assistant（可能带 `tool_calls`）→ tool（每个工具一条）→ … → 最终 assistant 文本；
- 某个 assistant 消息含多个 `tool_calls` 时，按返回顺序逐一处理与回传；需要确认的调用逐个确认；
- 被拒绝的调用必须生成一条 `role="tool"` 消息，内容为序列化后的失败结果，使用原调用 ID；
- 确认请求、确认器交互与确认决定不作为消息写入模型上下文；模型通过工具结果中的 `错误: 用户拒绝执行`（或 `错误: 用户拒绝执行: <feedback>`）得知结果；
- 完整历史本身不写入摘要或裁剪说明，只在内存与保存快照中保留真实消息；用户 `!` shell mode 的命令与输出以带标签的 `role="user"` 消息追加，属于真实历史消息；
- 过程事件、文本增量、耗时、确认状态与展示用元数据不写入完整历史、步骤记录或会话文件；`run_user_shell()` 不发出过程事件，`chat_user_shell()` 仅由其随后的模型/工具循环发出过程事件；
- 消息历史只保存在当前进程内；持久化由交互入口调用会话存储完成，Agent 不读写会话文件；
- `history()` 返回完整历史副本（含 system），仅用于测试与调试；
- `conversation_messages()` 返回不含 system 的完整对话消息副本，供交互入口保存与测试使用；外部修改副本不影响内部状态。

## 4. 模型上下文视图

- 每次调用模型前都通过注入的 `context_manager.build(...)` 构造模型上下文视图；
- `context_manager` 缺省时使用默认 `ContextManager`（默认预算 32000 tokens、无摘要器，超预算时确定性兜底裁剪）；
- 传入 `messages` 为不含系统指令的完整对话消息；传入 `tools` 为本次 `schemas()` 结果；
- 上下文视图只用于本次模型调用，不追加到完整历史；摘要与兜底裁剪说明不进入完整历史快照；
- 每次模型响应后，若 `reply.usage` 存在且含整数 `prompt_tokens`，记录为最近一次实际输入 token，供 `Agent.context_usage()` 与 `Agent.context_breakdown()` 使用；
- `context_breakdown()` 只读调用上下文管理的 `describe(...)`（若可用），传入当前系统指令、完整对话消息与工具说明，并用最近一次实际输入 token 填充 `actual_prompt_tokens`；不触发摘要/压缩/裁剪，不修改历史；上下文管理不支持 `describe` 时返回 `None`；
- 模型调用优先使用后端的流式入口；流式失败时与完整调用失败一致：整轮回滚并上抛 `LLMError`；没有流式入口时回退到 `complete`，不产生 `TextDelta`；
- 摘要失败由上下文管理内部处理为兜底裁剪，不作为异常触发回滚；上下文管理抛出的未预期异常属于系统级异常，按 §6 处理。

## 5. 工具结果序列化

- 成功且被网关截断 → 使用网关返回的截断文本（字符串），不再二次序列化；
- 成功且 `data` 是字符串 → 直接使用该字符串作为工具消息文本（用于 `Bash` 命令输出与占位文本，不进行 JSON 引号转义）；
- 成功且 `data` 不是字符串 → `json.dumps(data, ensure_ascii=False)`；序列化失败退化为 `str(data)`；
- 失败 → `"错误: {error}"`；
- 若 `result.truncated` 为真且结果文本尚未包含截断标记，追加 `\n...[已截断]`；
- `ToolResult.metadata` 不参与序列化，不写入模型上下文、步骤记录或会话文件（包括 `metadata["bash"]` 的执行/截断/解释信息）；`Bash` 自身输出截断标记已经包含在字符串结果中，不因 `metadata` 另行追加；
- `Bash` 的非零退出码错误序列化为 `错误: Exit code <N>\n<输出>`（无输出时为 `错误: Exit code <N>`）；超时错误序列化为 `错误: Command timed out after <seconds>s\n<输出>`（无输出时无换行）；
- 命令工具输出中的 `(Bash completed with no output)` 与截断标记 `... [N lines truncated] ...` 作为普通结果文本原样写回历史；
- 拒绝执行仍序列化为 `错误: 用户拒绝执行` 或 `错误: 用户拒绝执行: <feedback>`。

## 6. 系统提示词与错误边界

默认系统提示词包含：

- 角色定位（命令行助手）；
- 工作区根目录与操作系统；
- 工具使用约定：
  - 按模式查找文件使用 `Glob`，按正则搜索文件内容使用 `Grep`，读取文件使用 `Read`；创建/覆盖文件使用 `Write`，按精确原文替换文件内容使用 `Edit`；统计文本单词数量时使用 `count_words`；
  - 需要运行测试、git、构建或其他本地命令时使用 `Bash`；读取/搜索/编辑文件时优先使用专用文件工具，而不是用 shell 命令替代；
  - 确认可以读取工作区里的文件，但命令拥有当前用户权限且不是沙箱；不要执行未经用户授权的越权或破坏性操作；
  - `Bash` 的工作目录在命令之间持久化（初始为工作区根目录；离开工作区会被重置）；shell 状态（变量、别名、函数）不跨命令保留；每条命令都是非交互的，不提供 TTY；不要请求需要人工输入或长期驻留的命令；
  - 调用 `Bash` 时提供简洁的 `description`（主动语态描述做什么），命令保持聚焦以减少输出；可选 `timeout` 为毫秒数（默认 120000，最大 600000；可被环境变量覆盖，见 `spec_command_execution.md`）；
  - 每次模型调用 `Bash` 执行前程序会请求用户确认；模型不能假定会被允许；用户直接执行 `!` 命令时，命令与输出会以 `<bash-input>`、`<bash-stdout>`、`<bash-stderr>` 标签出现在用户消息中，表示用户已亲自运行，不需要再次确认或重复执行；
- 工具返回错误时向用户解释原因并尝试调整；
- 回答简洁、使用中文。

系统提示词每次构造 Agent 时重新生成，不读取会话文件中的系统指令，也不读取项目记忆文件，不包含访问密钥。确认要求、文件路径边界、命令工作目录、超时与输出限制由程序强制执行，不依赖系统提示词中的文字要求。

- 无确认器、输入结束、中断、确认器异常或无效决定均按拒绝处理（由 `approval` 入口返回拒绝）；
- 拒绝属于工具业务失败：写回失败结果，循环继续，不触发回滚；之前已允许并执行的调用保留；
- `Bash` 的退出码非零、超时、命令启动失败与工具业务失败同样写回失败/成功结果并继续循环，不触发系统级回滚；
- 系统级异常（普通模型请求错误、上下文构造未预期异常、`KeyboardInterrupt` 取消、未预期程序异常）撤销本轮新增消息后上抛；撤销只移除 `start` 之后的本轮新增消息，加载的初始历史与之前轮次保留；
- 回滚只处理历史消息，不撤销已被允许执行的命令产生的文件/系统副作用；命令执行单元在中断时负责终止子进程组并清理；
- 超过最大轮数错误保留已配对历史；
- 确认结果不持久化；恢复历史不会影响新的确认要求；命令工作目录（运行时状态）不写入历史或会话文件，恢复会话时从工作区根目录重新开始。

## 7. 过程事件与回调隔离

- 事件类型、字段与顺序以 `interfaces/spec_agent_events.md` 为准；本模块负责在模型请求开始/结束、文本增量、工具调用开始/结束阶段发出事件；
- 事件回调只在 `chat()` 调用参数中传入；回调为 `None` 时行为与无事件机制完全一致；事件不写入完整历史、步骤记录或会话文件；
- 事件中的参数与结果使用独立快照副本；回调修改事件字段不得影响模型上下文、工具参数、执行结果或历史；
- 每次调用事件回调时捕获并忽略普通 `Exception`，不触发回滚或中断；不捕获/吞掉 `KeyboardInterrupt` 与 `SystemExit`；
- 模型请求与工具执行耗时使用单调计时；模型耗时在成功完成时写入 `ModelRequestFinished`，工具耗时仅统计网关执行时间，被拒绝时为 `0.0`；
- 工具开始事件早于确认请求，工具结束事件在结果与确认状态确定后发出；被拒绝的调用同样发出结束事件；
- 流的文本增量只用于展示；上下文压缩产生的摘要请求、`compact()` 与保存恢复不发出过程事件；不发出模型内部思考或虚构进度。
