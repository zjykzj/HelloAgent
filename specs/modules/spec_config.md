# Module Spec: 配置（config）

> **Version:** v4.3 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；`--model`/`--settings` 与环境变量入口由 `claude --help` 核对）。
> **显式差异:** 当前版本使用 DeepSeek/OpenAI 兼容配置（`.env` + `DEEPSEEK_*`/`HELLOAGENT_*` 环境变量 + CLI 参数），不读取 Claude Code 用户/项目/本地/受管 `settings.json`、账号凭据或 `--model`/`--settings`；`--workspace` 为本工程扩展参数；设置分层与项目记忆属于后续主题。

## 1. 职责

`helloagent/config.py` 负责从 `.env`、环境变量与启动时显式参数读取运行配置、应用默认值并校验必填项与格式。
配置只在启动时读取一次；其他模块通过 `Settings` 实例接收配置，不直接读取环境变量。

工作区根目录、会话目录与上下文预算在本模块确定并解析为固定值；运行时模块不得重新读取当前目录或环境变量。

## 2. 公开接口

```python
class ConfigError(ValueError):
    """配置缺失或格式非法。"""


def default_session_dir() -> Path: ...


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    max_rounds: int = 10
    workspace_root: Path = field(default_factory=lambda: Path.cwd().resolve())
    session_dir: Path = field(default_factory=default_session_dir)
    context_tokens: int = 32000


def load_settings(
    env: Mapping[str, str] | None = None,
    *,
    workspace: str | Path | None = None,
) -> Settings: ...
```

- `load_settings()` 无参数调用时先加载项目根目录的 `.env`（不覆盖已有环境变量），再从 `os.environ` 读取；
- 传入 `env` 映射时只从该映射读取，便于测试和显式注入；
- `workspace` 参数用于启动时显式指定工作区（例如命令行参数）；它优先于环境变量与默认值；
- 会话 ID 由 CLI 选择或生成，不进入 `Settings`；
- 所有可选字段缺失或空白时使用默认值；`DEEPSEEK_API_KEY` 为空时抛出 `ConfigError`；
- 数值格式非法时抛出 `ConfigError`，错误消息包含字段名；
- 工作区路径不存在、不是目录或无法解析时抛出 `ConfigError`，错误消息包含工作区路径但不包含密钥；
- 会话目录无法解析或路径已存在但不是目录时抛出 `ConfigError`；目录不存在本身允许，第一次保存时创建。

## 3. 环境变量与默认值

| 来源 / 环境变量 | Settings 字段 | 默认值 | 校验 |
|---|---|---|---|
| `DEEPSEEK_API_KEY` | `api_key` | 无（必填） | 去除首尾空白后不能为空 |
| `DEEPSEEK_BASE_URL` | `base_url` | `https://api.deepseek.com` | 非空字符串 |
| `DEEPSEEK_MODEL` | `model` | `deepseek-flash` | 非空字符串 |
| `MAX_ROUNDS` | `max_rounds` | `10` | 可解析为正整数 |
| `HELLOAGENT_WORKSPACE` | `workspace_root` | 当前目录（解析为绝对路径） | 必须存在且为目录；去除首尾空白；空白视为未指定 |
| `load_settings(..., workspace=...)` 显式参数 | `workspace_root` | — | 优先于 `HELLOAGENT_WORKSPACE`；同样必须存在且为目录 |
| `HELLOAGENT_SESSION_DIR` | `session_dir` | `~/.helloagent/sessions`（解析为绝对路径） | 去除首尾空白；空白视为未指定；`expanduser()` 后解析为绝对路径；已存在但不是目录时报配置错误；作为会话根目录，其下按工作区建立项目子目录 |
| `HELLOAGENT_CONTEXT_TOKENS` | `context_tokens` | `32000` | 可解析为正整数（布尔值不适用）；空白视为未指定 |

优先级：显式 `workspace` 参数 > `HELLOAGENT_WORKSPACE` > 默认当前目录；其余配置沿用环境变量 > `.env` > 默认值。

## 4. 错误行为

- 缺少 API Key：`ConfigError("缺少 DEEPSEEK_API_KEY...")`；
- 整数字段（`MAX_ROUNDS`、`HELLOAGENT_CONTEXT_TOKENS`）无法解析或非正数：`ConfigError`，消息包含环境变量名；
- 工作区目录不存在 / 不是目录 / 无法解析：`ConfigError`，消息包含工作区路径；
- 会话目录无法解析或已存在但不是目录：`ConfigError`，消息包含会话目录路径；
- 以上错误在 CLI 启动阶段捕获并输出，退出码为 `1`；
- 不把 API Key 写入任何错误消息。

## 5. 约束

- 不包含项目记忆文件等当前版本不使用的配置项；
- 工作区根目录在 `load_settings` 中解析为 `Path.resolve()` 的绝对路径并固定；
- 会话目录在 `load_settings` 中执行 `expanduser().resolve()` 并固定，不要求启动时已存在，但已存在时必须为目录；不同工作区的会话文件由 `SessionStore` 放在其下的项目子目录中；
- `default_session_dir()` 返回 `Path.home() / ".helloagent" / "sessions"` 解析后的绝对路径；
- 模块不依赖其他 `helloagent` 模块或 `tools`。
