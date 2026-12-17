# LLM 客户端

`LLMClient` 是编排层访问大模型的**唯一通道**,位于 `scratch/core/llm.py`。
编排层不直接依赖 `openai` SDK —— 换模型、换 SDK 只需要改这一个文件。

## 接口

```python
class LLMClient:
    def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply: ...
```

一次调用的返回值有两种形态:

```python
@dataclass
class LLMReply:
    raw: dict                  # OpenAI 消息格式的原始回复,可直接追加回历史
    text: str | None = None    # 最终文本(无工具调用时)
    tool_calls: list[ToolCall] = []   # 模型请求的工具调用
```

`ToolCall` 包含 `id`、`name`、`arguments`(已解析的 dict)。

## 调用时发生了什么

1. **确认配置**:构造 `LLMClient` 时如果没有 `DEEPSEEK_API_KEY`,立即抛 `ValueError`,
   CLI 捕获后打印 `[配置错误]`;
2. **发起请求**:通过 `openai` SDK 调用 DeepSeek 的 OpenAI 兼容端点,
   请求里带上对话历史、工具 schema、模型名、温度、`max_tokens` 等参数;
3. **解析回复**:
   - 有 `tool_calls` → 解析每个调用的函数名和参数,返回 `tool_calls`;
   - 没有 `tool_calls` → 返回 `text`。

## 几个稳妥的设计

| 设计 | 说明 |
|---|---|
| **SDK 自动重试** | 构造客户端时 `max_retries=2`,瞬时网络错误由 SDK 自动重试 |
| **关闭思考模式** | 默认附加 `extra_body={"thinking": {"type": "disabled"}}`,保证工具调用以结构化形式输出 |
| **非法 JSON 降级** | 模型输出的参数字符串无法解析时,降级为 `{}`,交给工具返回"参数错误"兜底 |
| **原始消息回传** | `raw` 是可直接追加回会话历史的 assistant 消息,保证下一轮上下文完整 |

## 配置从哪来

所有参数来自 `scratch/core/config.py`(读取 `.env` / 环境变量):

| 配置 | 默认值 |
|---|---|
| `DEEPSEEK_MODEL` | `deepseek-flash` |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` |
| `DEEPSEEK_DISABLE_THINKING` | `1`(关闭思考) |
| `DEEPSEEK_TEMPERATURE` | `0.7` |
| `DEEPSEEK_MAX_TOKENS` | `2048` |

完整说明见 [配置参考](../guide/config.md)。
