# Module:LLM 客户端(scratch/core/llm.py)

> **Version:** v1.1 | **Last Updated:** 2026-12-17

## 1. 职责

编排层访问 LLM 的唯一通道;编排层不直接依赖任何 SDK。
**换模型 / 换 SDK 只改此模块。**

## 2. 类型契约

| 类型 | 字段 | 说明 |
|---|---|---|
| ToolCall | id: str, name: str, arguments: dict | 一次工具调用请求 |
| LLMReply | raw: dict, text: str \| None, tool_calls: list[ToolCall] | raw 为 OpenAI 消息格式,可直接追加回会话历史 |

## 3. 接口契约:LLMClient

- `__init__`:未配置 DEEPSEEK_API_KEY 时抛 ValueError(配置错误)
- `complete(messages: list[dict], tools: list[dict]) -> LLMReply`
  - 模型请求工具调用 → 返回 tool_calls;否则返回 text
  - 模型输出非法 JSON 参数 → 降级为 `arguments={}`,由工具返回"参数错误"兜底
- SDK 瞬时错误自动重试(max_retries=2);非瞬时错误上抛,由编排层处理(见 spec_agent_loop.md)

## 4. 配置契约(scratch/core/config.py)

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| DEEPSEEK_API_KEY | ""(必填) | 未配置则 LLMClient 构造失败 |
| DEEPSEEK_BASE_URL | https://api.deepseek.com | OpenAI 兼容端点 |
| DEEPSEEK_MODEL | deepseek-flash | v4 系列 flash 模型名 |
| DEEPSEEK_DISABLE_THINKING | 1 | 关闭思考模式,保证工具调用结构化输出 |
| DEEPSEEK_TEMPERATURE | 0.7 | 采样温度 |
| DEEPSEEK_MAX_TOKENS | 2048 | 单次回复上限 |
| MAX_TOOL_ROUNDS | 10 | 单请求内工具调用最大轮数(由编排循环消费,见 spec_agent_loop.md) |

加载方式:项目根目录 `.env`(存在则加载)+ 环境变量;`.env` 不入库。
