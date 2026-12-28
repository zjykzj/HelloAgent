# Session & Context Contract：会话文件 / 会话存储 / 上下文视图 / 摘要器

> **Version:** v4.7 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；`--continue`/`--resume`/`--fork-session`/`--session-id`/`--no-session-persistence` 与 `/compact` 行为由 `claude --help`、包内实现/二进制字符串核对）。
> **显式差异:** 会话文件为本工程版本化 JSON（非 Claude Code 内部 transcript 格式），会话 ID 仅接受规范小写 UUID；上下文 token 数为启发式估算而非 Claude Code tokenizer/自动压缩窗口；不提供 `/clear`、`/resume` 等后续命令、会话搜索/删除/重命名/云同步、跨进程锁。

## 1. 目的

定义 v3.0「有记忆的 Agent」中会话与上下文单元的跨单元契约：

- 会话文件格式、会话 ID 校验、工作区绑定与消息校验规则；
- 交互入口 / 启动装配与会话存储之间的 `load` / `save` / 列表与最近会话查询接口；
- Agent 核心与上下文管理之间的模型上下文构造接口；
- 上下文管理调用模型生成摘要时使用的摘要器接口。

本版本使用 UUID 会话与按工作区隔离的项目目录，并新增可持久化的压缩检查点（compaction checkpoint）、手动压缩接口与 `/compact` 所需契约；`SessionData` 同时供交互入口只读渲染恢复后的会话历史。摘要算法、原子写入与压缩状态更新细节见 `specs/modules/spec_session_context.md`。
`Bash` 命令工具调用与结果作为普通 `assistant.tool_calls` / `role="tool"` 消息保存、校验、压缩与恢复；命令执行器的会话级 cwd 是运行期状态，不写入会话文件；恢复会话时命令从工作区根目录重新开始。用户通过 `!` shell mode 直接执行的命令及输出也作为一条普通 `role="user"` 消息保存、压缩与恢复，内容采用固定标签格式（见 §消息结构），不构成工具调用配对。

## 2. SessionError —— 会话错误

```python
class SessionError(ValueError):
    """会话 ID 非法、会话不存在、会话文件损坏、工作区不匹配、消息不合法或保存失败。"""
```

- 继承 `ValueError`，表示启动或运行阶段可向使用者报告的会话类错误；
- 启动选择、加载或校验失败时由交互入口输出可读提示并以非零退出码结束；
- 运行期保存失败时由交互入口输出可读提示并继续，不覆盖原文件、不修改内存历史；
- 错误消息不得包含访问密钥。

## 3. 会话文件格式（version = 2）

会话文件为 UTF-8 JSON 对象，文件名固定为 `<session_id>.json`；位于当前工作区对应的项目子目录中：`<session_dir>/<workspace-key>/<session_id>.json`。

| 字段 | 类型 | 说明 |
|---|---|---|
| `version` | int | 会话文件格式版本，当前保存写出版本为 `2`，兼容读取版本 `1` |
| `session_id` | str | 会话 UUID（小写规范形式），必须与请求的会话 ID 一致 |
| `workspace_root` | str | 会话绑定的工作区根目录的绝对路径；加载时与当前工作区解析结果比较 |
| `created_at` | str | 创建时间的 ISO-8601 UTC 字符串；后续保存保持原值 |
| `updated_at` | str | 最后一次成功保存时间的 ISO-8601 UTC 字符串 |
| `messages` | list[dict] | 非系统消息列表，保持原始消息字段与顺序；始终保留完整对话 |
| `compaction` | object \| null | 可选压缩检查点；存在时包含 `covered_message_count`（0..`len(messages)` 的整数）、非空 `summary` 字符串、`updated_at` ISO-8601 UTC 字符串 |

`messages` 中允许的消息结构：

| role | 必需字段 | 说明 |
|---|---|---|
| `user` | `content: str` | 用户输入；用户直接 `!` shell mode 的上下文消息使用固定格式 `<bash-input>命令</bash-input>\n<bash-stdout>输出或空</bash-stdout><bash-stderr>错误或空</bash-stderr>`（成功命令把模型可见输出放在 stdout、stderr 为空；失败命令把错误文本放在 stderr、stdout 为空），校验时按普通 user 消息处理 |
| `assistant` | 可选 `content: str \| null`，可选 `tool_calls: list[dict]` | 模型原始消息；包含工具调用请求时保留 `id`、`type="function"`、`function.name`、`function.arguments` |
| `tool` | `tool_call_id: str`、`content: str` | 工具结果消息，必须与同一轮中某个 assistant 工具调用 ID 对应 |

格式约束：

- 不允许 `system` 角色进入会话文件；系统指令每次启动重新生成；
- 不保存 API Key、模型名、服务地址、确认结果、步骤记录或系统指令；`compaction.summary` 是允许持久化的压缩检查点摘要，且不替代完整 `messages`；
- 消息校验必须检查角色、字段类型及工具调用/工具结果配对：每个带 `tool_calls` 的 assistant 消息之后的所有 `tool` 消息都必须引用其中的调用 ID，且所有调用 ID 都必须有对应结果；出现悬空调用、孤立结果、未完成配对即进入下一 assistant/user 消息时视为不合法；
- `compaction.covered_message_count` 必须位于 `0..len(messages)`，且不能拆开工具调用与结果：`messages[:covered]` 与 `messages[covered:]` 都必须能通过消息配对校验；
- 当前保存写入 `version=2`；加载时兼容读取 `version=1`（视为 `compaction=None`），保存后升级为 `version=2`；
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

### `load(session_id, workspace_root)` / `load_existing(session_id, workspace_root)`

```python
@dataclass(frozen=True)
class CompactionState:
    covered_message_count: int
    summary: str
    updated_at: str


@dataclass
class SessionData:
    messages: list[dict]
    compaction: CompactionState | None = None
```

- 在校验会话 ID 后才推导并访问文件路径；
- `load` 在会话文件不存在时返回 `SessionData(messages=[])`，不创建目录或文件，不报错；
- `load_existing` 在会话文件不存在时抛出 `SessionError("会话不存在: ...")`（用于 `--continue` / `--resume` 等显式恢复场景）；
- 会话文件存在时读取并校验：JSON 对象、版本为 1 或 2、`session_id` 一致、`workspace_root` 与传入工作区解析结果一致、`messages` 通过消息校验；版本 2 校验可选 `compaction`；
- 返回 `SessionData`，其中 `messages` 为深拷贝，`compaction` 为 `CompactionState` 或 `None`；调用方修改返回值不影响存储或后续读取；
- 调用方可将返回的 `messages` 只读用于按正常对话格式回放恢复后的会话历史（交互入口的会话历史回放）；交互终端把符合 shell 上下文格式的 user 消息回放为 `! 命令` 与只读结果块，非 TTY 回放为可读命令/输出文本；`compaction` 用于模型上下文视图；展示不得重新执行历史工具调用、恢复历史授权或改写会话文件；
- 任何读取、解析或校验失败都抛出 `SessionError`，不修改、不覆盖原文件。

### `save(session_id, workspace_root, messages, compaction=None)`

- 校验会话 ID、工作区路径、待保存消息与可选的 `CompactionState`；不合法时抛出 `SessionError`，不写文件；
- 目标会话文件不存在时创建项目目录与文件，`created_at` 与 `updated_at` 均设为当前 UTC 时间；
- 目标会话文件已存在时，必须先读取并校验既有记录（规则与 `load` 相同）：校验失败抛出 `SessionError`，不覆盖损坏或工作区不匹配的文件；校验通过则保留原 `created_at`，更新 `updated_at`；
- 写入版本 2 记录：保留完整 `messages`，`compaction` 为 `CompactionState` 的字典形式或 `null`；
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

## 5. ContextManager、ContextUsage、ContextBreakdown 与摘要器接口

```python
DEFAULT_CONTEXT_TOKENS = 32000
WARNING_PERCENT = 80
AUTO_COMPACT_PERCENT = WARNING_PERCENT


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


@dataclass(frozen=True)
class ContextBreakdown:
    used_tokens: int
    max_tokens: int
    system_prompt_tokens: int
    summary_tokens: int
    tools_tokens: int
    messages_tokens: int
    active_message_count: int
    total_message_count: int
    covered_message_count: int
    actual_prompt_tokens: int | None = None

    @property
    def remaining_tokens(self) -> int: ...


class Summarizer(Protocol):
    def summarize(self, messages: list[dict]) -> str: ...


class CompactionError(ValueError):
    """手动压缩失败或没有可压缩内容。"""


class ContextManager:
    def __init__(
        self,
        *,
        max_tokens: int = DEFAULT_CONTEXT_TOKENS,
        summarizer: Summarizer | None = None,
        compaction: CompactionState | None = None,
    ) -> None: ...

    @property
    def max_tokens(self) -> int: ...

    @property
    def compaction(self) -> CompactionState | None: ...

    @property
    def last_usage(self) -> ContextUsage | None: ...

    def build(
        self,
        *,
        system_prompt: str,
        messages: Sequence[dict],
        tools: Sequence[dict] | None = None,
    ) -> list[dict]: ...

    def describe(
        self,
        *,
        system_prompt: str,
        messages: Sequence[dict],
        tools: Sequence[dict] | None = None,
    ) -> ContextBreakdown: ...

    def compact(
        self,
        messages: Sequence[dict],
        *,
        instructions: str | None = None,
    ) -> CompactionState: ...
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
- 每次 `build` 更新 `last_usage`：`used_tokens` 为返回视图的估算 token 数，`max_tokens` 为阈值，`compacted` 表示本次构建产生或扩展了压缩检查点/裁剪，`fallback` 表示本次进入兜底裁剪，`actual_prompt_tokens` 默认为 `None`（由 Agent 在调用模型后补充最近一次响应的实际输入 token）。

### `ContextManager.describe`

- 只读估算当前上下文组成，不触发摘要、压缩、裁剪，不修改 `compaction`、`last_usage`、完整消息或会话文件；
- 输入校验与 `build` 一致（`messages` 必须是消息序列，压缩检查点覆盖范围不能超过消息数）；
- 按当前 `compaction` 构造与 `build` 相同语义的当前视图：系统指令（含摘要说明）与 `messages[covered_message_count:]`；
- 返回 `ContextBreakdown`：
  - `used_tokens` 与 `build` 的估算口径一致；`max_tokens` 为上下文预算；
  - `system_prompt_tokens` 为原始系统指令的近似 token 数；
  - `summary_tokens` 为加入压缩摘要/说明带来的增量估算；
  - `tools_tokens` 为工具说明 JSON 的近似 token 数；
  - `messages_tokens` 为总用量扣除以上部分后的其余近似值（含保留消息与消息开销，使四项之和等于 `used_tokens`）；
  - `active_message_count` 为当前保留的消息条数，`total_message_count` 为完整消息条数，`covered_message_count` 为当前压缩检查点覆盖条数；
  - `actual_prompt_tokens` 默认 `None`，由 Agent 在返回时补充最近一次模型响应的实际输入 token；
  - `remaining_tokens` 为 `max(0, max_tokens - used_tokens)`；
- 估算均为近似值，不代表精确 tokenizer 结果。

### 预算与压缩规则

1. 预算按将发送的模型消息（含系统消息）与工具说明的估算 token 数计算；
2. 估算未达到自动压缩触发阈值（`estimate * 100 >= max_tokens * AUTO_COMPACT_PERCENT`，`AUTO_COMPACT_PERCENT = 80`）时：系统消息内容为原始 `system_prompt`，后接全部消息副本；
3. 存在 `compaction` 时，模型上下文视图 = 系统指令（含 `compaction.summary`）+ `messages[covered_message_count:]`；完整 `messages` 不变；
4. 达到触发阈值且存在摘要器时，仅对当前剩余消息中较早的**完整轮次**做增量摘要（把已有摘要与新轮次合并），每次成功后检查是否低于触发阈值；低于时更新 `compaction` 检查点并返回视图；所有较早轮次已摘要且当前轮次不超过硬预算 `max_tokens` 时也提交检查点并返回；不拆分工具调用与结果；
5. 摘要器为 `None`、抛出异常、返回空字符串或非字符串时，不提交新的检查点：若基准视图超过硬预算 `max_tokens` 则改为确定性的只读兜底裁剪（丢弃最旧完整轮次/当前轮次较早工具组，保留最新用户消息与最新工具调用组），并在系统消息中追加：
   `更早的对话因长度限制已省略。`；若未超过硬预算则返回原视图（`compacted=False, fallback=False`）；
6. 所有较早轮次已摘要但当前轮次仍超过硬预算时，提交已成功生成的检查点，并对当前轮次做只读兜底裁剪；
7. 摘要生成与兜底裁剪均不得向模型发送不合法的消息序列；最新用户消息与最近工具调用组必须保留；
8. 摘要请求通过摘要器接口发送，消息中不携带工具说明；`LLMSummarizer` 负责以空工具列表调用模型客户端并返回文字；摘要请求本身过长时按 `max_tokens` 估算分批摘要；
9. `compact(messages, *, instructions=None)` 为手动压缩入口：把已有摘要与 `messages[covered:]` 合并生成新摘要，设置 `covered_message_count=len(messages)` 并返回/保存新 `CompactionState`，不修改完整消息；可选 `instructions`（字符串，去除首尾空白后非空时作为压缩关注点写入摘要请求的 `压缩要求` 部分；非字符串抛 `ValueError`）；没有可压缩内容、摘要器缺失或摘要失败时抛出 `CompactionError`，已有检查点保持不变；
10. 摘要检查点随会话保存；恢复会话时加载检查点并直接使用，不要求重新摘要。

## 6. 不变量

- 完整历史只包含真实消息（user / assistant / tool），不包含摘要或裁剪说明；
- 会话文件与完整历史消息始终满足工具调用/结果配对；
- 会话文件不含系统指令与密钥；
- 加载失败不得覆盖原文件；保存失败不得破坏旧文件；
- 通过确认的调用或拒绝的调用都只以工具结果消息形式进入历史；确认结果不持久化；
- 摘要失败属于上下文管理的内部回退，不是系统级异常，不触发 Agent 回滚；
- 上下文用量与阈值仅用于近似展示与压缩判断，不改变会话文件中保存的完整消息；
- 手动 `/compact` 与自动压缩只更新压缩检查点，不删除 `messages` 中的原始记录；恢复会话直接复用检查点；
- `Bash` 调用与结果参与完整历史、会话文件与上下文压缩；命令工作目录不是会话字段，恢复会话后 cwd 回到工作区根目录；命令工具展示元数据 `metadata["bash"]` 不进入会话文件。
- `!` user shell 上下文消息按普通 user 消息进入完整历史、会话文件、上下文压缩与摘要；它不包含工具调用/结果配对，也不保存运行期 cwd 或展示元数据；恢复会话只回放保存的命令与输出，不重新执行命令。

## 7. 稳定性承诺

- 交互入口与启动装配只通过 `SessionStore`、`SessionError`、`SessionSummary` 使用会话存储，不直接拼 JSON 或读写会话文件；
- Agent 核心只通过 `ContextManager.build` 构造模型上下文视图，通过 `ContextManager.describe` 提供只读上下文分解，不实现分组、摘要或裁剪算法；
- `SessionStore` 与 `ContextManager` 只依赖标准库与注入的摘要器接口，不依赖 CLI、模型客户端实现、工具实现或 Agent 核心；
- 会话文件格式、错误语义、上下文视图结构与摘要失败兜底规则的变更须先更新本 spec。
