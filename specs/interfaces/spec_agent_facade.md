# Agent Facade：交互层与编排层的接口契约

> **Version:** v3.0 | **Last Updated:** 2026-12-26

## 1. 目的

定义交互层（CLI）对编排层的**唯一依赖面**。
交互层不得 import 编排层内部实现，只通过本 facade 消费。
本版本包含工具执行前确认（权限与审批）的注入；不包含事件流、会话持久化与上下文压缩。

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
    ) -> None: ...

    def chat(self, message: str) -> AgentResponse: ...
    def history(self) -> list[dict]: ...
```

- `llm`：实现 `complete(messages, tools) -> ModelReply` 的对象；
- `max_rounds`：单次 `chat()` 允许的最大模型轮数，必须为正整数；
- `workspace_root`：构造系统提示词与确认请求时使用的工作区根目录，默认当前工作目录；启动装配负责校验目录存在；
- `system_prompt`：显式指定系统提示词；为空时按 `workspace_root` 生成默认提示词；
- `approver`：确认器实现；缺省为 `None`，此时需要确认的工具调用默认拒绝；
- `history()`：返回当前消息历史副本，仅用于测试与调试；交互层不调用。

## 4. 工具调用与确认语义

- 工具调用前查询工具网关的 `requires_approval(name)`；
- 不需要确认的工具直接执行，步骤记录 `approval="not_required"`；
- 需要确认的工具先经 `request_approval(...)` 取得决定：
  - 允许：再调用网关执行，步骤记录 `approval="approved"`；
  - 拒绝：不调用网关，生成 `ToolResult.failure("用户拒绝执行")`，使用原调用 ID 写回工具结果消息，步骤记录 `approval="denied"`，循环继续；
- 确认请求与决定不作为独立消息写入模型上下文；模型只看到拒绝对应的失败工具结果。

## 5. 异常契约

| 异常 | 触发条件 | 历史状态 |
|---|---|---|
| `LLMError` / 模型调用异常 | `llm.complete()` 抛出异常 | 回滚本轮新增消息后上抛 |
| `AgentError` | 超过最大轮数 | 保留已配对的工具调用/结果消息（无悬挂 `tool_call`） |
| `ValueError` | 消息不是字符串或包含无法 UTF-8 编码的字符 | 不修改历史 |

使用者拒绝执行不是异常；它通过失败工具结果回传给模型。确认器缺失、中断或异常按默认拒绝处理。

## 6. 稳定性承诺

- 交互层只依赖本 facade、`AgentResponse`、`ToolCallRecord` 与 `interfaces/spec_approval_contract.md`；
- CLI 不直接访问消息历史或 LLM 客户端内部；
- 回复字段、确认语义与异常语义的变更须先更新本 spec。
