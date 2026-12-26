# Module Spec: LLM 客户端（llm）

> **Version:** v2.1 | **Last Updated:** 2026-12-27

## 1. 职责

`helloagent/llm.py` 是编排层访问模型的唯一通道，封装 DeepSeek 的 OpenAI 兼容协议。
本模块只负责一次非流式补全请求、把响应解析成统一回复结构，并把底层异常包装为 `LLMError`。

本模块不读取环境变量（配置由 `Settings` 注入），不执行工具，不维护会话历史。

## 2. 公开接口

```python
@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class ModelUsage:
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


@dataclass
class ModelReply:
    raw: dict
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: ModelUsage | None = None


class LLMError(Exception):
    def __init__(self, message: str, *, detail: str = "") -> None: ...


class LLMClient:
    def __init__(self, settings: Settings) -> None: ...
    def complete(self, messages: list[dict], tools: list[dict]) -> ModelReply: ...
```

## 3. 构造约定

- 使用 `Settings` 中的 `api_key`、`base_url` 构造 `openai.OpenAI(api_key=..., base_url=..., max_retries=2)`；
- 不缓存全局客户端，不在构造阶段读取 `.env`；
- 模型名来自 `Settings.model`。

## 4. `complete` 行为

### 4.1 请求参数

- 请求字段：`model`、`messages`；
- **非流式**调用，不设置 `stream`；
- 当 `tools` 非空时附加 `tools=tools` 与 `tool_choice="auto"`；`tools` 为空时省略这两个字段；
- 不附加采样参数或厂商专属扩展参数。

### 4.2 回复解析

- 取第一个 choice 的 `message`；
- `content` 转成 `text`（空值统一为 `""`）；
- 每个 `tool_call` 解析为 `ToolCall(id, name, arguments)`：
  - `id` 缺失时退化为 `call_{index}`；
  - `arguments` 是 JSON 字符串时解析为 dict；
  - JSON 非法或解析结果不是对象时降级为 `{}`，不抛异常；
- `raw` 是可直接追加到消息历史的 assistant 消息 dict：
  - `role="assistant"`；
  - 文本非空时包含 `content`；
  - 存在工具调用时包含 `tool_calls` 列表，每项包含
    `id`、`type="function"`、`function.name`、`function.arguments`
    （`arguments` 为规范化后的 JSON 字符串）。
- `usage`：若响应包含 `usage` 对象，则解析其中的 `prompt_tokens`、`completion_tokens`、`total_tokens`；
  字段缺失或不是整数（`bool` 不算整数）时对应字段为 `None`；响应不包含 `usage` 时 `usage=None`。

### 4.3 输入校验与错误包装

- 请求前校验 `messages` 与 `tools` 可序列化并编码为 UTF-8；失败时抛出
  `LLMError`，消息说明“输入或上下文包含无法编码的字符”；
- SDK 调用或其他底层异常统一包装为 `LLMError("模型服务调用失败。", detail=...)`；
- `detail` 保留原始异常文本，供调试与测试使用，不直接作为用户主提示；
- `complete` 不捕获或转换 `KeyboardInterrupt`。

## 5. 不包含

- 流式增量、事件回调与中断处理；
- 工具执行、权限判断与历史维护；
- 针对不同 HTTP 状态码的细分错误类型。
