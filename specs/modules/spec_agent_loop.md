# Module Spec: Agent 循环（helloagent/agent.py）

> **Version:** v4.3 | **Last Updated:** 2026-12-27

## 1. 职责

维护完整对话历史，驱动 Agent 循环（模型决策 ↔ 确认 ↔ 工具执行），实现最大轮数护栏与失败回滚；支持加载初始历史，并通过上下文管理构造发给模型的上下文视图。
对外暴露 Agent facade（见 `interfaces/spec_agent_facade.md`）。
确认步骤位于模型提出工具调用请求之后、工具网关执行之前；路径边界由文件工具执行，不由本模块承担；会话文件读写、摘要与裁剪由会话与上下文单元承担。

## 2. 循环语义

`chat(message)` 流程：

1. 校验 `message` 是字符串且可编码为 UTF-8；否则抛出 `ValueError`（不修改历史）；
2. 记录本轮起点 `start = len(history)`，追加 user 消息到完整历史；
3. 循环（最多 `max_rounds` 轮）：
   - 取当前工具说明 `schemas()`；
   - 通过上下文管理构造模型上下文视图：
     `context_messages = context_manager.build(system_prompt=self._system_prompt, messages=<不含系统指令的完整对话消息>, tools=schemas)`；
     若上下文构造抛出未预期异常，按系统级异常处理（见下）；
   - 调用 `llm.complete(context_messages, schemas())`；若抛出异常，执行
     `del history[start:]` 回滚本轮新增消息后上抛；
   - 追加 assistant 原始消息 `reply.raw` 到完整历史；
   - 若 `reply.tool_calls` 非空：
     - 逐个处理工具调用：
       - 查询 `tools.registry.requires_approval(name)`；
       - 若需要确认：调用 `request_approval(name, arguments, approver=self._approver, workspace_root=self._workspace_root)`；
         - 决定为拒绝：不调用工具网关，生成 `ToolResult.failure("用户拒绝执行")`（若拒绝决定带非空 `feedback`，错误信息为 `"用户拒绝执行: <feedback>"`），确认状态 `denied`；
         - 决定为允许：调用工具网关 `call(name, arguments)`，确认状态 `approved`；
       - 若不需要确认：直接调用工具网关 `call(name, arguments)`，确认状态 `not_required`；
     - 记录 `ToolCallRecord(call_id, name, arguments, result, approval)`；
     - 把结果序列化为 `role="tool"`、`tool_call_id=call.id` 的消息追加回完整历史；
     - 继续下一轮循环（被拒绝的调用同样产生一条工具结果消息）；
   - 若没有工具调用：
     - 返回 `AgentResponse(text=reply.text or "", steps=steps)`；
4. 循环次数用尽仍有工具调用 → 抛出
   `AgentError("达到最大轮数(N)，已中止")`；
5. `AgentError` 不回滚历史，已追加的 `tool_calls` 均有对应 tool 结果，保证历史配对完整；
6. 循环内发生 `KeyboardInterrupt`（调用被取消）与系统级异常相同：执行 `del history[start:]` 回滚本轮新增消息后上抛，保留初始历史与之前轮次。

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
- 完整历史本身不写入摘要或裁剪说明，只在内存与保存快照中保留真实消息；
- 消息历史只保存在当前进程内；持久化由交互入口调用会话存储完成，Agent 不读写会话文件；
- `history()` 返回完整历史副本（含 system），仅用于测试与调试；
- `conversation_messages()` 返回不含 system 的完整对话消息副本，供交互入口保存与测试使用；外部修改副本不影响内部状态。

## 4. 模型上下文视图

- 每次调用模型前都通过注入的 `context_manager.build(...)` 构造模型上下文视图；
- `context_manager` 缺省时使用默认 `ContextManager`（默认预算 32000 tokens、无摘要器，超预算时确定性兜底裁剪）；
- 传入 `messages` 为不含系统指令的完整对话消息；传入 `tools` 为本次 `schemas()` 结果；
- 上下文视图只用于本次模型调用，不追加到完整历史；摘要与兜底裁剪说明不进入完整历史快照；
- 每次模型响应后，若 `reply.usage` 存在且含整数 `prompt_tokens`，记录为最近一次实际输入 token，供 `Agent.context_usage()` 展示；
- 摘要失败由上下文管理内部处理为兜底裁剪，不作为异常触发回滚；上下文管理抛出的未预期异常属于系统级异常，按 §6 处理。

## 5. 工具结果序列化

- 成功且未被截断 → `json.dumps(data, ensure_ascii=False)`；序列化失败退化为 `str(data)`；
- 成功且被网关截断 → 使用网关返回的截断文本（字符串），不再二次序列化；
- 失败 → `"错误: {error}"`；
- 若 `result.truncated` 为真且结果文本尚未包含截断标记，追加 `\n...[已截断]`。

## 6. 系统提示词与错误边界

默认系统提示词包含：

- 角色定位（命令行助手）；
- 工作区根目录与操作系统；
- 工具使用约定：列出、读取、搜索工作区文件；创建/覆盖或替换文件前程序会请求确认；统计文本单词数量时使用 `count_words`；
- 只操作工作区内的文件，不执行系统命令或访问网络；
- 工具返回错误时向用户解释原因并尝试调整；
- 回答简洁、使用中文。

系统提示词每次构造 Agent 时重新生成，不读取会话文件中的系统指令，也不读取项目记忆文件，不包含访问密钥。确认要求与路径边界由程序强制执行，不依赖系统提示词中的文字要求。

- 无确认器、输入结束、中断、确认器异常或无效决定均按拒绝处理（由 `approval` 入口返回拒绝）；
- 拒绝属于工具业务失败：写回失败结果，循环继续，不触发回滚；之前已允许并执行的调用保留；
- 系统级异常（普通模型请求错误、上下文构造未预期异常、`KeyboardInterrupt` 取消、未预期程序异常）撤销本轮新增消息后上抛；撤销只移除 `start` 之后的本轮新增消息，加载的初始历史与之前轮次保留；
- 超过最大轮数错误保留已配对历史；
- 确认结果不持久化；恢复历史不会影响新的确认要求。
