# Agent Facade：交互层与编排层的接口契约

> **Version:** v5.0 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；`sdk-tools.d.ts`、`claude --help` 与包内实现/二进制字符串核对）。
> **显式差异:** 审批为逐次确认（无权限规则/权限模式/always allow）；无项目上下文与设置分层注入（后续主题）；无 Claude Code 内部提示词；其余差异见 `architecture.md` 与相关模块 spec。

## 1. 目的

定义交互层（CLI）对编排层的**唯一依赖面**。
交互层不得 import 编排层内部实现，只通过本 facade 消费。
本版本包含工具执行前确认（权限与审批）的注入、初始历史加载、上下文管理视图、完整历史快照，以及只读过程事件回调；事件类型与顺序见 `specs/interfaces/spec_agent_events.md`。模型流式响应由模型客户端内部组装为完整 `ModelReply`，不在 facade 中暴露协议细节。
`Bash` 命令执行作为需要确认的工具接入 facade 循环；其工作目录、超时、输出限制与进程清理属于工具执行单元，运行期 cwd 不属于 facade 的持久化状态，不进入完整历史或会话文件。v4.0 同时提供用户直接 shell mode（`!` 前缀）的 facade：用户显式命令直接调用同一 `Bash` 执行器并共享 cwd，不需要模型工具确认；命令与输出以带标签的用户上下文消息写入完整历史，并自动触发一次模型响应。

## 2. 类型契约

### ToolCallRecord

| 字段 | 类型 | 说明 |
|---|---|---|
| call_id | str | 模型给出的工具调用 ID，与工具结果消息配对 |
| name | str | 工具名 |
| arguments | dict | 模型生成的参数 |
| result | ToolResult | 执行结果（成功数据、错误消息与是否截断） |
| approval | str | 确认状态：`"not_required"`（默认，无需确认）、`"approved"`（已允许）、`"denied"`（被拒绝） |

### AgentResponse

| 字段 | 类型 | 说明 |
|---|---|---|
| text | str | 本轮最终文本答复（无文本时为空字符串） |
| steps | list[ToolCallRecord] | 本轮每次工具调用的过程记录 |

## 3. 类契约：Agent

```python
class Agent:
    def __init__(
        self,
        llm: LLMBackend,
        *,
        max_rounds: int = 10,
        workspace_root: Path | None = None,
        system_prompt: str | None = None,
        approver: Approver | None = None,
        initial_history: Sequence[dict] | None = None,
        context_manager: ContextManager | None = None,
    ) -> None: ...

    def chat(
        self,
        message: str,
        *,
        on_event: Callable[[AgentEvent], None] | None = None,
    ) -> AgentResponse: ...
    def run_user_shell(self, command: str) -> ToolResult: ...
    def chat_user_shell(
        self,
        command: str,
        result: ToolResult,
        *,
        on_event: Callable[[AgentEvent], None] | None = None,
    ) -> AgentResponse: ...
    def history(self) -> list[dict]: ...
    def conversation_messages(self) -> list[dict]: ...
    def conversation_compaction(self) -> CompactionState | None: ...
    def context_usage(self) -> ContextUsage | None: ...
    def context_breakdown(self) -> ContextBreakdown | None: ...
    def compact(self, instructions: str | None = None) -> ContextUsage | None: ...
```

- `llm`：实现 `complete(messages, tools) -> ModelReply` 的对象；若同时提供 `stream(messages, tools, on_text_delta=None) -> ModelReply`，Agent 优先使用流式入口，否则回退到 `complete`；
- `max_rounds`：单次 `chat()` 允许的最大模型轮数，必须为正整数；
- `workspace_root`：构造系统提示词与确认请求时使用的工作区根目录，默认当前工作目录；启动装配负责校验目录存在；
- `system_prompt`：显式指定系统提示词；为空时按 `workspace_root` 生成默认提示词；
- `approver`：确认器实现；缺省为 `None`，此时需要确认的工具调用默认拒绝；
- `initial_history`：可选的初始对话消息（来自会话恢复），只包含非系统消息；Agent 复制保存，不执行其中的历史工具调用；包含 `system` 角色或结构非法时抛出 `ValueError`；缺省为空；
- `context_manager`：实现 `build(system_prompt=..., messages=..., tools=...) -> list[dict]` 的上下文管理对象；缺省使用默认 `ContextManager`（默认 token 预算 32000，无摘要器，超预算时使用确定性兜底裁剪）；
- `chat(message, *, on_event=None)`：处理一条用户消息。`on_event` 为可选同步过程事件回调，类型与顺序见 `spec_agent_events.md`；`on_event` 不是 `None` 或可调用对象时，在修改历史前抛出 `ValueError`；回调抛出的普通 `Exception` 被隔离并忽略，不影响历史、循环或返回值；`on_event=None` 时行为与无事件机制一致；
- `run_user_shell(command)`：执行用户直接输入的 `!` shell mode 命令。`command` 必须是可编码为 UTF-8 的字符串，否则在执行前抛出 `ValueError`；直接调用已注册的 `Bash` 工具网关（不经过模型循环、不请求确认、不发出过程事件、不修改历史），共享 `Bash` 工具的会话级 cwd、净化环境、默认超时、输出上限与退出码语义；返回 `ToolResult`（含 `metadata["bash"]`）；`Bash` 未注册时返回网关失败结果 `未知工具: Bash`；
- `chat_user_shell(command, result, *, on_event=None)`：把用户直接执行的命令及输出记为一条用户上下文消息（格式见 `spec_session_context_contract.md`），随后自动执行一次模型循环并返回 `AgentResponse`。`command` 必须可编码为 UTF-8、`result` 必须是 `ToolResult`、`on_event` 必须为 `None` 或可调用对象，否则在修改历史前抛出 `ValueError`；成功结果取 `data` 作为 `<bash-stdout>`、空 `<bash-stderr>`，失败结果取 `error` 作为 `<bash-stderr>`、空 `<bash-stdout>`；该上下文消息进入完整历史、模型上下文视图、会话保存与压缩；模型循环发生系统级异常或 `KeyboardInterrupt` 时只回滚该轮模型新增消息，保留用户 shell 上下文消息；过程事件仅描述随后的模型/工具循环，不新增 shell 执行事件；
- `history()`：返回当前消息历史副本（首条为系统指令，其后为初始历史与本轮消息），仅用于测试与调试；
- `conversation_messages()`：返回当前完整对话消息的副本，**不包含系统指令**，包含初始历史与本轮全部真实消息（user / assistant / tool）；用于会话保存与测试；返回副本，外部修改不影响内部状态；
- `context_usage()`：返回最近一次模型上下文视图的 `ContextUsage`（含 `used_tokens`、`max_tokens`、`compacted`、`fallback` 与最近一次模型响应的 `actual_prompt_tokens`）；尚未构建过上下文时返回 `None`；
- `context_breakdown()`：返回基于当前完整历史、当前压缩检查点、系统指令与工具说明的只读 `ContextBreakdown`（见 `spec_session_context_contract.md`），不触发摘要/压缩/裁剪、不修改历史；若上下文管理不支持 `describe` 则为 `None`；结果附带最近一次模型响应的 `actual_prompt_tokens`（如有）；
- `conversation_compaction()`：返回当前上下文管理器持有的 `CompactionState`（如有），供会话保存；
- `compact(instructions=None)`：调用上下文管理的手动压缩接口压缩当前完整对话（不修改完整历史消息），可选 `instructions` 透传为压缩关注点（去除首尾空白，空字符串视为 `None`，非字符串抛 `ValueError`），刷新并返回 `ContextUsage`；上下文管理不支持或压缩失败时抛出异常（`CompactionError` / `ValueError`）；
- 系统指令每次构造时重新生成，不从 `initial_history` 或会话文件恢复。

## 4. 上下文视图与工具调用语义

- 每轮请求模型前，Agent 通过 `context_manager.build(system_prompt=..., messages=<完整对话消息>, tools=schemas())` 构造模型上下文视图；
- 发给模型客户端的是上下文视图与工具说明；完整历史保持不变；
- 摘要失败由上下文管理内部兜底裁剪，不向 Agent 抛出；上下文构建中的未预期异常按系统级异常处理；
- 工具调用前查询工具网关的 `requires_approval(name)`；
- 不需要确认的工具直接执行，步骤记录 `approval="not_required"`；
- 需要确认的工具（`Bash`、`Write`、`Edit`）先经 `request_approval(...)` 取得决定：
  - 允许：再调用网关执行，步骤记录 `approval="approved"`；
  - 拒绝：不调用网关，生成 `ToolResult.failure("用户拒绝执行")`（若确认决定带非空 `feedback`，错误信息为 `"用户拒绝执行: <feedback>"`），使用原调用 ID 写回工具结果消息，步骤记录 `approval="denied"`，循环继续；
- 确认请求与决定不作为独立消息写入模型上下文；模型只看到拒绝对应的失败工具结果；
- 确认结果不写入完整历史快照或会话文件；恢复历史不会恢复任何授权；
- `Bash` 的非零退出码、超时、启动失败、参数错误等工具结果按业务结果写回，不触发系统异常回滚；系统级异常或取消时只回滚本轮新增消息，不撤销已执行命令的外部副作用；
- 过程事件不写入完整历史或步骤记录，也不改变工具调用、确认与回滚语义；事件只用于展示；
- 使用流式模型后端时，文本增量事件只用于即时展示；流式失败或取消仍按整轮回滚；流式响应最终组装的 `ModelReply.raw` 与非流式保持同样的历史形状。

## 5. 异常契约

| 异常 | 触发条件 | 历史状态 |
|---|---|---|
| `ValueError`（构造时） | `max_rounds` 非正整数、`initial_history` 结构非法或包含 system 消息 | 不创建 Agent / 不修改传入历史 |
| `LLMError` / 模型调用异常 | 普通模型请求的 `llm.complete()` 或 `llm.stream()` 抛出异常 | 回滚本轮新增消息后上抛；已发出的文本增量事件不影响历史 |
| `KeyboardInterrupt` | 调用被取消（如交互层 Ctrl+C） | 回滚本轮新增消息后上抛；交互层可捕获并回到输入循环 |
| `AgentError` | 超过最大轮数 | 保留已配对的工具调用/结果消息（无悬挂 `tool_call`） |
| `ValueError`（`chat()`） | 消息不是字符串、包含无法 UTF-8 编码的字符，或 `on_event` 非法 | 不修改历史 |
| `ValueError`（`run_user_shell()` / `chat_user_shell()`） | 命令不是字符串或无法 UTF-8 编码、`result` 不是 `ToolResult`、`on_event` 非法 | 不执行命令 / 不修改历史 |

使用者拒绝执行不是异常；它通过失败工具结果回传给模型。确认器缺失、中断或异常按默认拒绝处理。摘要请求失败由上下文管理转为兜底裁剪，不作为系统异常上抛。

## 6. 稳定性承诺

- 交互层只依赖本 facade、`AgentResponse`、`ToolCallRecord`、`interfaces/spec_agent_events.md`、`interfaces/spec_approval_contract.md` 与 `interfaces/spec_session_context_contract.md`；
- CLI 通过 `conversation_messages()` 获取保存快照，不直接访问内部历史结构或 LLM 客户端内部；
- 回复字段、确认语义、完整历史快照、事件顺序与异常语义的变更须先更新本 spec 与事件 spec。
