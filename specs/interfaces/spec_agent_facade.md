# Agent Facade：交互层与编排层的接口契约

> **Version:** v2.0 | **Last Updated:** 2026-12-26

## 1. 目的

定义交互层（CLI）对编排层的**唯一依赖面**。
交互层不得 import 编排层内部实现，只通过本 facade 消费。
本版本不包含事件流、权限、会话持久化与上下文压缩。

## 2. 类型契约

### ToolCallRecord

| 字段 | 类型 | 说明 |
|---|---|---|
| call_id | str | 模型给出的工具调用 ID，与工具结果消息配对 |
| name | str | 工具名 |
| arguments | dict | 模型生成的参数 |
| result | ToolResult | 执行结果（成功数据、错误消息与是否截断） |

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
        cwd: Path | None = None,
        system_prompt: str | None = None,
    ) -> None: ...

    def chat(self, message: str) -> AgentResponse: ...
    def history(self) -> list[dict]: ...
```

- `llm`：实现 `complete(messages, tools) -> ModelReply` 的对象；
- `max_rounds`：单次 `chat()` 允许的最大模型轮数，必须为正整数；
- `cwd`：构造系统提示词时使用的工作目录，默认当前工作目录；
- `system_prompt`：显式指定系统提示词；为空时按 `cwd` 生成默认提示词；
- `history()`：返回当前消息历史副本，仅用于测试与调试；交互层不调用。

## 4. 异常契约

| 异常 | 触发条件 | 历史状态 |
|---|---|---|
| `LLMError` / 模型调用异常 | `llm.complete()` 抛出异常 | 回滚本轮新增消息后上抛 |
| `AgentError` | 超过最大轮数 | 保留已配对的工具调用/结果消息（无悬挂 `tool_call`） |
| `ValueError` | 消息不是字符串或包含无法 UTF-8 编码的字符 | 不修改历史 |

## 5. 稳定性承诺

- 交互层只依赖本 facade 与 `AgentResponse`、`ToolCallRecord`；
- CLI 不直接访问消息历史或 LLM 客户端内部；
- 回复字段与异常语义的变更须先更新本 spec。
