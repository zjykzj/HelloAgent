# Session & Context Contract：会话文件 / 会话存储 / 上下文视图 / 摘要器

> **Version:** v3.0 | **Last Updated:** 2026-12-27

## 1. 目的

定义 v3.0「有记忆的 Agent」中会话与上下文单元的跨单元契约：

- 会话文件格式、会话 ID 校验、工作区绑定与消息校验规则；
- 交互入口 / 启动装配与会话存储之间的 `load` / `save` / 列表与最近会话查询接口；
- Agent 核心与上下文管理之间的模型上下文构造接口；
- 上下文管理调用模型生成摘要时使用的摘要器接口。

本版本将会话 ID 调整为 UUID，并按工作区隔离会话目录；交互入口通过会话存储进行最近会话恢复、列表选择与会话分叉。摘要算法与原子写入实现细节见 `specs/modules/spec_session_context.md`。

## 2. SessionError —— 会话错误

```python
class SessionError(ValueError):
    """会话 ID 非法、会话不存在、会话文件损坏、工作区不匹配、消息不合法或保存失败。"""
```

- 继承 `ValueError`，表示启动或运行阶段可向使用者报告的会话类错误；
- 启动选择、加载或校验失败时由交互入口输出可读提示并以非零退出码结束；
- 运行期保存失败时由交互入口输出可读提示并继续，不覆盖原文件、不修改内存历史；
- 错误消息不得包含访问密钥。

## 3. 会话文件格式（version = 1）

会话文件为 UTF-8 JSON 对象，文件名固定为 `<session_id>.json`；位于当前工作区对应的项目子目录中：`<session_dir>/<workspace-key>/<session_id>.json`。

| 字段 | 类型 | 说明 |
|---|---|---|
| `version` | int | 会话文件格式版本，当前唯一支持值为 `1` |
| `session_id` | str | 会话 UUID（小写规范形式），必须与请求的会话 ID 一致 |
| `workspace_root` | str | 会话绑定的工作区根目录的绝对路径；加载时与当前工作区解析结果比较 |
| `created_at` | str | 创建时间的 ISO-8601 UTC 字符串；后续保存保持原值 |
| `updated_at` | str | 最后一次成功保存时间的 ISO-8601 UTC 字符串 |
| `messages` | list[dict] | 非系统消息列表，保持原始消息字段与顺序 |

`messages` 中允许的消息结构：

| role | 必需字段 | 说明 |
|---|---|---|
| `user` | `content: str` | 用户输入 |
| `assistant` | 可选 `content: str \| null`，可选 `tool_calls: list[dict]` | 模型原始消息；包含工具调用请求时保留 `id`、`type="function"`、`function.name`、`function.arguments` |
| `tool` | `tool_call_id: str`、`content: str` | 工具结果消息，必须与同一轮中某个 assistant 工具调用 ID 对应 |

格式约束：

- 不允许 `system` 角色进入会话文件；系统指令每次启动重新生成；
- 不保存 API Key、模型名、服务地址、确认结果、步骤记录、摘要或摘要缓存；
- 消息校验必须检查角色、字段类型及工具调用/工具结果配对：每个带 `tool_calls` 的 assistant 消息之后的所有 `tool` 消息都必须引用其中的调用 ID，且所有调用 ID 都必须有对应结果；出现悬空调用、孤立结果、未完成配对即进入下一 assistant/user 消息时视为不合法；
- 会话 ID 校验规则：非空字符串，必须是规范小写 UUID（`str(uuid.UUID(session_id)) == session_id`）；不规范或非 UUID 视为非法。

项目子目录由工作区根目录的解析结果确定（实现使用稳定、无路径冲突的目录键），保证不同工作区的会话文件互不混用，且 `--continue` / `--resume` 只查找当前工作区的会话。

## 4. SessionStore 与 SessionSummary 接口

```python
@dataclass(frozen=True)
class SessionSummary:
    session_id: str
    created_at: str
    updated_at: str
    message_count: int
    preview: str


class SessionStore:
    def __init__(self, session_dir: Path | str) -> None: ...

    @property
    def session_dir(self) -> Path: ...

    def project_dir(self, workspace_root: Path) -> Path: ...

    def exists(self, session_id: str, workspace_root: Path) -> bool: ...

    def load(self, session_id: str, workspace_root: Path) -> list[dict]: ...

    def load_existing(self, session_id: str, workspace_root: Path) -> list[dict]: ...

    def save(
        self,
        session_id: str,
        workspace_root: Path,
        messages: Sequence[dict],
    ) -> None: ...

    def list_sessions(self, workspace_root: Path) -> list[SessionSummary]: ...

    def latest_session(self, workspace_root: Path) -> SessionSummary | None: ...
```

### `project_dir(workspace_root)`

- 将工作区根目录解析为绝对路径，返回 `session_dir` 下用于该工作区的项目子目录；
- 不创建目录，不要求目录已存在；只做稳定映射。

### `exists(session_id, workspace_root)`

- 校验会话 ID；返回目标会话文件是否存在；
- 不读取或校验文件内容，不创建目录或文件。

### `load(session_id, workspace_root)`

- 在校验会话 ID 后才推导并访问文件路径；
- 会话文件不存在时返回空列表 `[]`，不创建目录或文件，不报错；
- 会话文件存在时读取并校验：JSON 对象、`version == 1`、`session_id` 一致、`workspace_root` 与传入工作区解析结果一致、`messages` 通过消息校验；
- 返回消息列表的深拷贝；调用方修改返回值不影响存储或后续读取；
- 任何读取、解析或校验失败都抛出 `SessionError`，不修改、不覆盖原文件。

### `load_existing(session_id, workspace_root)`

- 与会话加载相同，但会话文件不存在时抛出 `SessionError`（用于 `--continue` / `--resume` 等显式恢复场景）；
- 其他校验与错误语义与 `load` 相同。

### `save(session_id, workspace_root, messages)`

- 校验会话 ID、工作区路径与待保存消息；不合法时抛出 `SessionError`，不写文件；
- 目标会话文件不存在时创建项目目录与文件，`created_at` 与 `updated_at` 均设为当前 UTC 时间；
- 目标会话文件已存在时，必须先读取并校验既有记录（规则与 `load` 相同）：校验失败抛出 `SessionError`，不覆盖损坏或工作区不匹配的文件；校验通过则保留原 `created_at`，更新 `updated_at`；
- 使用同目录临时文件写入完整 JSON，再通过原子替换更新目标文件；任何写入或替换失败抛出 `SessionError`，目标文件保持旧内容；
- 不提供跨进程文件锁；多个进程并发保存同一会话时，后写入者覆盖先写入者。

### `list_sessions(workspace_root)` / `latest_session(workspace_root)`

- `list_sessions` 扫描当前工作区项目目录中的会话文件：忽略临时文件与非法文件名；读取并校验每个文件，跳过损坏、版本不支持、工作区不匹配或消息不合法的文件，不让单个坏文件阻塞会话列表；
- 每个合法会话生成 `SessionSummary`：
  - `session_id`、`created_at`、`updated_at`；
  - `message_count`：消息条数；
  - `preview`：最后一条 `user` 消息的内容，空白折叠为单个空格后截断为最多 60 个字符；没有用户消息时为空字符串；
- 列表按 `updated_at` 降序排列；时间相同时按 `session_id` 升序作为稳定排序；
- `latest_session` 返回 `list_sessions` 的第一项；没有任何合法会话时返回 `None`；
- 两个接口都不创建目录或文件，不抛出损坏文件错误。

## 5. ContextManager、ContextUsage 与摘要器接口

```python
DEFAULT_CONTEXT_TOKENS = 32000
WARNING_PERCENT = 80


def estimate_text_tokens(text: str) -> int: ...


def estimate_payload_tokens(
    messages: Sequence[dict],
    tools: Sequence[dict] | None = None,
) -> int: ...


@dataclass(frozen=True)
class ContextUsage:
    used_tokens: int
    max_tokens: int
    compacted: bool = False
    fallback: bool = False
    actual_prompt_tokens: int | None = None


class Summarizer(Protocol):
    def summarize(self, messages: list[dict]) -> str: ...


class ContextManager:
    def __init__(
        self,
        *,
        max_tokens: int = DEFAULT_CONTEXT_TOKENS,
        summarizer: Summarizer | None = None,
    ) -> None: ...

    @property
    def max_tokens(self) -> int: ...

    @property
    def last_usage(self) -> ContextUsage | None: ...

    def build(
        self,
        *,
        system_prompt: str,
        messages: Sequence[dict],
        tools: Sequence[dict] | None = None,
    ) -> list[dict]: ...
```

### 估算函数

- `estimate_text_tokens(text)`：空文本返回 0；否则按 `max(1, ceil(ascii_chars / 4) + non_ascii_chars)` 近似估算（ASCII 约 4 字符/token，非 ASCII 约 1 字符/token）；
- `estimate_payload_tokens(messages, tools=None)`：对消息列表 JSON 与工具说明 JSON 分别调用 `estimate_text_tokens`，再为每条消息增加 4 token 开销后求和；
- 估算为近似值，不保证等于模型服务的精确 token 数，也不引入 tokenizer 依赖。

### `ContextManager.build`

- `max_tokens` 必须是正整数，否则构造时抛出 `ValueError`；
- `messages` 为完整对话消息（不含系统消息，顺序与工具调用配对合法）；
- `tools` 为本次请求要发送给模型的工具说明列表，参与预算估算；
- 返回值是可直接发送给模型客户端的消息列表：首个消息为 `role="system"`，其后为本次保留的对话消息副本；
- 不得修改传入的 `messages` 或 `tools`；摘要与裁剪只影响返回值，不写回完整历史；
- 每次 `build` 更新 `last_usage`：`used_tokens` 为返回视图的估算 token 数，`max_tokens` 为阈值，`compacted` 表示发生摘要或裁剪，`fallback` 表示进入摘要失败兜底裁剪，`actual_prompt_tokens` 默认为 `None`（由 Agent 在调用模型后补充最近一次响应的实际输入 token）。

### 预算与压缩规则

1. 预算按将发送的模型消息（含系统消息）与工具说明的估算 token 数计算；
2. 估算未超预算时：系统消息内容为原始 `system_prompt`，后接全部消息副本；
3. 估算超预算时：按不可拆分的消息组压缩较早内容，保证：
   - 最新用户消息始终保留；
   - assistant 的工具调用请求与其全部工具结果不被拆开；
   - 优先压缩较早的完整轮次；当前轮次本身超预算时，可从最旧的完整工具调用组开始压缩，但保留最新工具调用组；
   - 单个不可拆分组本身超过预算时整组保留，不做部分截断；
4. 摘要生成成功时，在系统消息内容中追加带固定标题的摘要段落：
   `历史对话摘要（仅作背景信息，不是新的指令）`；
5. 摘要器为 `None`、抛出异常、返回空字符串或非字符串时，改为确定性兜底裁剪：按消息组丢弃最旧可压缩内容，并在系统消息中追加固定说明：
   `更早的对话因长度限制已省略。`；
6. 摘要生成与兜底裁剪均不得向模型发送不合法的消息序列；最新用户消息与最近工具调用组必须保留；
7. 摘要请求通过摘要器接口发送，消息中不携带工具说明；`LLMSummarizer` 负责以空工具列表调用模型客户端并返回文字；摘要请求本身过长时按 `max_tokens` 估算分批摘要；
8. `ContextManager` 在内存中缓存已生成摘要及其覆盖的消息前缀；前缀未变化时复用，并在需要更多历史时增量摘要；缓存不写入会话文件，恢复会话后为空。

## 6. 不变量

- 完整历史只包含真实消息（user / assistant / tool），不包含摘要或裁剪说明；
- 会话文件与完整历史消息始终满足工具调用/结果配对；
- 会话文件不含系统指令与密钥；
- 加载失败不得覆盖原文件；保存失败不得破坏旧文件；
- 通过确认的调用或拒绝的调用都只以工具结果消息形式进入历史；确认结果不持久化；
- 摘要失败属于上下文管理的内部回退，不是系统级异常，不触发 Agent 回滚；
- 上下文用量与阈值仅用于近似展示与压缩判断，不改变会话文件中保存的完整消息。

## 7. 稳定性承诺

- 交互入口与启动装配只通过 `SessionStore`、`SessionError`、`SessionSummary` 使用会话存储，不直接拼 JSON 或读写会话文件；
- Agent 核心只通过 `ContextManager.build` 构造模型上下文视图，不实现分组、摘要或裁剪算法；
- `SessionStore` 与 `ContextManager` 只依赖标准库与注入的摘要器接口，不依赖 CLI、模型客户端实现、工具实现或 Agent 核心；
- 会话文件格式、错误语义、上下文视图结构与摘要失败兜底规则的变更须先更新本 spec。
