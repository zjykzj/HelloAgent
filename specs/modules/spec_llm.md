# Module Spec: LLM 客户端（llm）

> **Version:** v2.3 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；`claude --help` 与模型/流式行为由包内实现核对）。
> **显式差异:** 本工程使用 DeepSeek 的 OpenAI 兼容协议与 `openai` SDK，而非 Claude Code 的 Anthropic 账户/API、模型目录与多 Provider 路由；不实现 thinking 内容展示/模型选择器；工具调用采用 OpenAI Function Calling 表示。

## 1. 职责

`helloagent/llm.py` 是编排层访问模型的唯一通道，封装 DeepSeek 的 OpenAI 兼容协议。
本模块负责一次非流式完整补全请求或一次流式补全请求，把响应解析并组装成统一回复结构，并把底层异常包装为 `LLMError`。

本模块不读取环境变量（配置由 `Settings` 注入），不执行工具，不维护会话历史，不发出 Agent 事件，不进行终端渲染。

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
    def stream(
        self,
        messages: list[dict],
        tools: list[dict],
        on_text_delta: Callable[[str], None] | None = None,
    ) -> ModelReply: ...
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
- 不附加采样参数或厂商专属扩展参数；
- 摘要请求继续使用本入口且不携带工具。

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
    （`arguments` 为规范化后的 JSON 字符串）；
- `usage`：若响应包含 `usage` 对象，则解析其中的 `prompt_tokens`、`completion_tokens`、`total_tokens`；
  字段缺失或不是整数（`bool` 不算整数）时对应字段为 `None`；响应不包含 `usage` 时 `usage=None`。

## 5. `stream` 行为

### 5.1 请求参数

- 请求字段与 `complete` 相同，但设置 `stream=True`；
- 当 `tools` 非空时同样附加 `tools` 与 `tool_choice="auto"`；为空时省略；
- 不主动附加 `stream_options`、采样参数或厂商专属扩展参数；
- 请求前与 `complete` 一样校验 `messages` 与 `tools` 可序列化并编码为 UTF-8，失败时抛出 “输入或上下文包含无法编码的字符”类 `LLMError`。

### 5.2 流式消费

- 逐个消费响应流中的 chunk；没有 choices 的 chunk 跳过内容处理，但仍可读取其中的 `usage`；
- 对第一个 choice 的 `delta`：
  - `content` 为非空字符串片段时，按到达顺序追加到文本缓冲；
  - 若提供 `on_text_delta`，对每个非空文字片段同步调用一次回调 `on_text_delta(piece)`；
  - `on_text_delta` 自身抛出的异常不转换为 `LLMError`，也不被吞掉，按原异常向上传播（Agent 事件发射层负责隔离回调异常）；
  - `tool_calls` 片段按 `index` 累积（`index` 缺失时使用该片段在 delta 列表中的序号）：
    - `id` 取第一个非空值；缺失时最终退化为 `call_{index}`；
    - `name` 按到达顺序拼接非空片段；
    - `arguments` 按到达顺序拼接非空字符串片段；
  - 工具调用参数片段不调用 `on_text_delta`；
- 若 chunk 包含 `usage` 对象，按与 `complete` 相同的字段规则解析，取最后一个非空 `usage`；没有任何 `usage` 时 `usage=None`；
- 流结束后按 index 升序组装工具调用，解析规则与 `complete` 相同（非法 JSON 或非对象降级为 `{}`），`raw` 结构与 `complete` 一致。

### 5.3 结果与失败

- 返回 `ModelReply(raw, text, tool_calls, usage)`；`text` 为全部文字片段按序拼接结果；
- 对同一完整内容，流式与非流式组装出的 `raw`、`text`、`tool_calls` 语义一致；`tool_calls[].function.arguments` 为规范化后的 JSON 字符串；
- 流式请求或流迭代过程中出现底层异常时，统一包装为 `LLMError("模型服务调用失败。", detail=...)`，不返回半成品 `ModelReply`；不捕获 `KeyboardInterrupt`；
- 不把已经回调出去的文本增量写入任何历史或状态；历史由 Agent 核心在得到完整回复后处理。

## 6. 不包含

- Agent 过程事件协议、事件回调隔离与终端渲染；
- Markdown、diff、颜色、等待提示与输出降级；
- 工具执行、权限判断与历史维护；
- 自动从流式回退到非流式调用（是否使用流式入口由 Agent 核心根据后端能力决定）；
- 针对不同 HTTP 状态码的细分错误类型。
