# Module:LLM 客户端与配置(helloagent/llm.py、helloagent/config.py)

> **Version:** v2.0 | **Last Updated:** 2026-12-19

## 1. 职责

编排层访问 LLM 的唯一通道;编排层不直接依赖任何 SDK。
**换模型 / 换 SDK 只改此模块。** 对外提供流式文本回调与工具调用增量解析,
并把 SDK/网络错误包装为统一的 `LLMError`。

## 2. 类型契约

| 类型 | 字段 | 说明 |
|---|---|---|
| ToolCall | id: str, name: str, arguments: dict | 一次工具调用请求 |
| LLMReply | raw: dict, text: str \| None, tool_calls: list[ToolCall] | raw 为 OpenAI 消息格式的 assistant 消息,可直接追加回会话历史 |
| LLMError | message: str, kind: str, detail: str | 统一的 LLM 错误;`str(err)` 返回 message |

`LLMError.kind` 取值:

| kind | 含义 |
|---|---|
| config | 未配置 API Key |
| auth | 鉴权失败 |
| rate_limit | 限流或额度不足 |
| connection | 网络连接失败 |
| timeout | 请求超时 |
| bad_request | 请求参数/上下文非法 |
| encoding | 输入/上下文包含无法编码的字符 |
| unknown | 未归类的模型服务错误 |

`detail` 保存原始异常文本,仅在 `--verbose` 时展示。

## 3. 接口契约:LLMClient

- `__init__() -> None`
  - 读取配置;未配置 `DEEPSEEK_API_KEY` 时抛 `LLMError(kind="config")`
  - SDK 客户端 `max_retries=2`(瞬时错误自动重试)
- `complete(messages: list[dict], tools: list[dict], on_text_delta: Callable[[str], None] | None = None) -> LLMReply`
  - 内部以 `stream=True` 调模型,逐段累积文本与 `tool_calls` 增量;
  - 收到非空文本增量时调用 `on_text_delta(delta)`;
  - 模型请求工具调用 → 返回 `tool_calls`;否则返回 `text`;
  - 模型输出非法 JSON 参数 → 该次调用 `arguments={}`,由工具返回"参数错误"兜底;
  - 任 SDK/网络/编码异常 → 包装为 `LLMError` 上抛,由编排层回滚并交给 CLI 展示;
  - `raw` 为符合 OpenAI 消息格式的 assistant 字典(含 content / tool_calls),即使流式也返回完整消息。

## 4. 配置契约(helloagent/config.py)

配置从项目根目录 `.env`(存在则加载)与环境变量读取;同名时环境变量优先。

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| DEEPSEEK_API_KEY | ""(必填) | 未配置则 LLMClient 构造失败 |
| DEEPSEEK_BASE_URL | https://api.deepseek.com | OpenAI 兼容端点 |
| DEEPSEEK_MODEL | deepseek-flash | 使用的模型名 |
| DEEPSEEK_DISABLE_THINKING | 1 | 1=关闭思考模式(保证工具调用结构化输出);0=打开 |
| DEEPSEEK_TEMPERATURE | 0.7 | 采样温度 |
| DEEPSEEK_MAX_TOKENS | 2048 | 单次回复上限 |
| MAX_TOOL_ROUNDS | 10 | 单请求内工具调用最大轮数(由编排循环消费) |
| HELLOAGENT_SESSION_DIR | `.helloagent/sessions` | 会话 JSONL 存放目录(相对当前工作目录) |
| HELLOAGENT_MEMORY_FILE | `CLAUDE.md` | 项目记忆文件名(相对当前工作目录;为空则不加载) |

> `.env` 不入库;配置在程序启动时读取。
