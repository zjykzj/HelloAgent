# Agent Facade:交互层与编排层的接口契约

> **Version:** v2.0 | **Last Updated:** 2026-12-19

## 1. 目的

定义交互层(CLI / 未来的 Web / HTTP API)对编排层的**唯一依赖面**。
交互层不得 import 编排层内部实现,只通过本 facade 消费。

## 2. 类型契约

### PermissionDecision

权限处理器的返回值:

| 值 | 含义 |
|---|---|
| ALLOW_ONCE | 本次允许 |
| ALLOW_ALWAYS | 本次允许,并在当前 Agent 实例内记住该工具 |
| DENY | 拒绝本次工具调用 |

### PermissionHandler

`(spec: ToolSpec, arguments: dict) -> PermissionDecision`

- 仅在调用 `read_only=False` 的工具前调用;
- Agent 未提供处理器时,有副作用工具默认被拒绝(DENY);
- `ALLOW_ALWAYS` 按工具名记住,同一 Agent 实例后续调用不再询问;
- 被拒绝的工具不执行,Agent 生成失败 `ToolResult` 回传模型。

### AgentEvent

`on_event` 回调收到的事件(联合类型):

| 事件 | 字段 | 触发时机 |
|---|---|---|
| TextDelta | text: str | 模型流式输出文本增量 |
| ToolStart | name: str, arguments: dict | 工具确认允许后、执行前 |
| ToolEnd | record: ToolCallRecord | 工具执行结束(含被拒绝的情况) |

### ToolCallRecord

| 字段 | 类型 | 说明 |
|---|---|---|
| name | str | 工具名 |
| arguments | dict | 模型生成的参数 |
| result | ToolResult | 执行结果(成功数据或错误消息) |
| elapsed | float | 耗时(秒) |

### AgentResponse

| 字段 | 类型 | 说明 |
|---|---|---|
| text | str | 文本答复(必有):自然语言总结 / 澄清提问 |
| steps | list[ToolCallRecord] | 本轮每次工具调用的过程记录 |

## 3. 类契约:Agent

| 方法 | 签名 | 说明 |
|---|---|---|
| `__init__` | `(llm: LLMClient \| None = None, *, permission_handler: PermissionHandler \| None = None, session: Session \| None = None, memory_file: str \| None = None)` | llm 缺省时自建 LLMClient;session 缺省不持久化;memory_file 缺省读取配置默认值 |
| `chat` | `(message: str, on_event: Callable[[AgentEvent], None] \| None = None) -> AgentResponse` | 处理一条用户消息,支持流式事件与工具执行 |
| `reset` | `() -> None` | 清空会话历史(保留系统提示词);若绑定 session 同步清空存储 |
| `compact` | `() -> str` | 压缩当前会话历史为摘要;无历史消息时返回空字符串 |
| `history` | `() -> list[dict]` | 返回当前会话历史副本(调试/测试用) |

## 4. 异常契约

| 异常 | 触发条件 | 历史状态 |
|---|---|---|
| `LLMError` | LLM 配置/网络/鉴权/请求失败 | 回滚本轮新增消息后上抛 |
| `ChatAborted` | 用户在生成/工具执行期间中断(KeyboardInterrupt) | 回滚本轮新增消息后上抛 |
| `AgentError` | 超过最大工具调用轮数 | 保留已配对的工具调用/结果消息(无悬挂 tool_call) |
| `ValueError` | 用户消息包含无法 UTF-8 编码的字符 | 不修改历史 |

## 5. 稳定性承诺

- 交互层只依赖本 facade 与事件类型;CLI 不直接访问会话历史或 LLM 客户端内部;
- 事件类型、回复字段、权限语义的变更须先更新本 spec。
