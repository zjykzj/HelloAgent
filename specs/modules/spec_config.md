# Module Spec: 配置（config）

> **Version:** v1.0 | **Last Updated:** 2026-12-19

## 1. 职责

`helloagent/config.py` 负责从 `.env` 与环境变量读取运行配置、应用默认值并校验必填项。
配置只在启动时读取一次；其他模块通过 `Settings` 实例接收配置，不直接读取环境变量。

## 2. 公开接口

```python
class ConfigError(ValueError):
    """配置缺失或格式非法。"""


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    disable_thinking: bool = True
    temperature: float = 0.7
    max_tokens: int = 2048
    max_tool_rounds: int = 10


def load_settings(env: Mapping[str, str] | None = None) -> Settings: ...
```

- `load_settings()` 无参数调用时先加载项目根目录的 `.env`（不覆盖已有环境变量），再从 `os.environ` 读取。
- 传入 `env` 映射时只从该映射读取，便于测试和显式注入。
- 所有字段缺失时使用默认值；`DEEPSEEK_API_KEY` 为空时抛出 `ConfigError`。
- 数值或布尔值格式非法时抛出 `ConfigError`，错误消息包含字段名。

## 3. 环境变量与默认值

| 环境变量 | Settings 字段 | 默认值 | 校验 |
|---|---|---|---|
| `DEEPSEEK_API_KEY` | `api_key` | 无（必填） | 去除首尾空白后不能为空 |
| `DEEPSEEK_BASE_URL` | `base_url` | `https://api.deepseek.com` | 非空字符串 |
| `DEEPSEEK_MODEL` | `model` | `deepseek-flash` | 非空字符串 |
| `DEEPSEEK_DISABLE_THINKING` | `disable_thinking` | `True` | `1/true/yes/on` 或 `0/false/no/off` |
| `DEEPSEEK_TEMPERATURE` | `temperature` | `0.7` | 可解析为 float 且 `>= 0` |
| `DEEPSEEK_MAX_TOKENS` | `max_tokens` | `2048` | 可解析为正整数 |
| `MAX_TOOL_ROUNDS` | `max_tool_rounds` | `10` | 可解析为正整数 |

## 4. 错误行为

- 缺少 API Key：`ConfigError("缺少 DEEPSEEK_API_KEY...")`。
- `DEEPSEEK_DISABLE_THINKING` 不在允许值内：`ConfigError`，说明合法取值。
- 整数字段无法解析或非正数：`ConfigError`，消息包含环境变量名。
- `DEEPSEEK_TEMPERATURE` 无法解析或为负数：`ConfigError`。
- 以上错误在 CLI 启动阶段捕获并输出，退出码为 `1`。

## 5. 约束

- 不包含会话目录、项目记忆文件等 v1.0 不使用的配置项。
- 模块不依赖其他 `helloagent` 模块或 `tools`。
