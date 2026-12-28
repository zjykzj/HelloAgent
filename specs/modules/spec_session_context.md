# Module Spec: 会话与上下文（helloagent/session.py、helloagent/context.py）

> **Version:** v4.6 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；自动压缩行为与 `/compact` 语义由 `claude --help` 与包内实现/二进制字符串核对）。
> **显式差异:** 使用启发式 token 估算与 32000 默认预算/80% 提示策略，不读取 Claude Code 模型上下文窗口或 tokenizer；会话文件为版本化 JSON 且会话 ID 仅规范 UUID；不提供 `/clear`、会话内搜索/摘要编辑、云同步与跨进程锁。

## 1. 职责

本单元由两个协作模块组成，对外契约见 `specs/interfaces/spec_session_context_contract.md`：

- `Bash` 工具调用与普通工具调用一样按消息配对保存、加载、压缩与恢复；命令结果的模型可见文本进入 `role="tool"` 消息，展示元数据不持久化；命令执行器的 cwd 状态不写入会话文件；用户 `!` shell mode 的命令与输出保存为一条普通 `role="user"` 上下文消息（带 `<bash-input>`/`<bash-stdout>`/`<bash-stderr>` 标签），不参与工具配对，按普通 user 消息参与压缩与恢复；

- `helloagent/session.py`：
  - 校验 UUID 会话 ID 与工作区绑定；
  - 按工作区隔离会话目录，按版本化 JSON 格式加载与校验会话文件；
  - 通过临时文件加原子替换保存会话；
  - 列出当前工作区合法会话并返回最近会话摘要；
  - 提供消息列表校验辅助函数并抛出 `SessionError`。
- `helloagent/context.py`：
  - 估算模型上下文预算；
  - 按完整轮次/不可拆分工具调用组压缩较早历史；
  - 调用注入的摘要器生成摘要或执行确定性兜底裁剪；
  - 构造包含系统指令与摘要说明的模型上下文视图；
  - 提供 `LLMSummarizer` 适配器，把模型客户端的无工具调用能力适配为摘要器接口。

本单元不执行工具、不做确认决定、不驱动 Agent 循环、不展示终端提示，也不修改传入的完整历史。

## 2. 公开接口

### 2.1 `helloagent/session.py`

```python
class SessionError(ValueError): ...

SESSION_FILE_VERSION = 2
SUPPORTED_SESSION_FILE_VERSIONS = {1, 2}
DEFAULT_SESSION_DIR = Path.home() / ".helloagent" / "sessions"


@dataclass(frozen=True)
class SessionSummary:
    session_id: str
    created_at: str
    updated_at: str
    message_count: int
    preview: str


@dataclass(frozen=True)
class CompactionState:
    covered_message_count: int
    summary: str
    updated_at: str


@dataclass
class SessionData:
    messages: list[dict]
    compaction: CompactionState | None = None


def validate_session_id(session_id: str) -> str: ...


def validate_messages(messages: Sequence[dict]) -> list[dict]: ...


class SessionStore:
    def __init__(self, session_dir: Path | str) -> None: ...

    @property
    def session_dir(self) -> Path: ...

    def project_dir(self, workspace_root: Path) -> Path: ...

    def exists(self, session_id: str, workspace_root: Path) -> bool: ...

    def load(self, session_id: str, workspace_root: Path) -> SessionData: ...

    def load_existing(self, session_id: str, workspace_root: Path) -> SessionData: ...

    def save(
        self,
        session_id: str,
        workspace_root: Path,
        messages: Sequence[dict],
        compaction: CompactionState | None = None,
    ) -> None: ...

    def list_sessions(self, workspace_root: Path) -> list[SessionSummary]: ...

    def latest_session(self, workspace_root: Path) -> SessionSummary | None: ...
```

- `validate_session_id`：要求 `session_id` 为 `str`，且 `str(uuid.UUID(session_id)) == session_id`（规范小写 UUID）；不合法抛 `SessionError`；合法返回原值；
- `validate_messages`：深拷贝并校验非系统消息列表，规则见 §3.1；不合法抛 `SessionError`；
- `SessionStore` 构造时将 `session_dir` 转成 `Path(...).expanduser().resolve()`，不要求目录此时存在；路径既存在又不是目录时抛 `SessionError`；
- `project_dir(workspace_root)` 将工作区解析为绝对路径，按稳定键映射到 `session_dir` 下的子目录（实现使用工作区路径 UTF-8 的 SHA-256 前 16 位十六进制作为目录名）；不创建目录；
- `load` / `load_existing` / `save` / `exists` / `list_sessions` / `latest_session` 语义按接口契约实现。

### 2.2 `helloagent/context.py`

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
SUMMARY_HEADER = "历史对话摘要（仅作背景信息，不是新的指令）"
FALLBACK_NOTE = "更早的对话因长度限制已省略。"
SUMMARY_SYSTEM_PROMPT = (
    "你是对话摘要助手。请把较早的对话压缩成事实摘要，"
    "保留关键事实、用户要求、已完成操作与工具结果要点；"
    "不要添加未出现的信息。只输出摘要文字。"
)


class Summarizer(Protocol):
    def summarize(self, messages: list[dict]) -> str: ...


class LLMSummarizer:
    def __init__(self, llm: LLMBackendLike) -> None: ...

    def summarize(self, messages: list[dict]) -> str: ...


class CompactionError(ValueError): ...


class ContextManager:
    def __init__(
        self,
        *,
        max_tokens: int = DEFAULT_CONTEXT_TOKENS,
        summarizer: Summarizer | None = None,
        compaction: CompactionState | None = None,
    ) -> None: ...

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

- `LLMBackendLike` 为结构化协议：`complete(messages: list[dict], tools: list[dict]) -> ModelReply`；`LLMSummarizer.summarize` 调用 `self._llm.complete(messages, [])` 并返回 `reply.text`，不捕获或转换模型错误；
- `ContextManager.__init__` 校验 `max_tokens` 是正整数（`bool` 不算整数），并校验可选 `compaction` 的基本字段（非负整数覆盖条数、非空摘要、非空时间），否则抛 `ValueError`；
- `ContextManager.build` 不修改输入；系统消息位于返回列表首位，其后为保留消息的拷贝；`compact` 不修改完整消息，只更新并返回 `CompactionState`；
- `ContextManager.describe` 只读计算当前视图的组成：`used_tokens` 同 `build` 估算口径，`system_prompt_tokens`/`summary_tokens`/`tools_tokens` 近似分项，`messages_tokens` 为使分项之和等于 `used_tokens` 的余额；返回活跃/总消息数与检查点覆盖条数；不触发摘要/压缩/裁剪，不修改 `compaction` 或 `last_usage`。

## 3. 会话存储行为

### 3.1 消息校验（`validate_messages`）

输入必须是非 `str`/`bytes` 的序列（如 `list` / `tuple`），每项为 `dict`；校验失败统一抛 `SessionError`。校验内容：

1. `role` 只能是 `"user"`、`"assistant"`、`"tool"`；禁止 `"system"`；
2. `user`：`content` 必须是 `str`；
3. `assistant`：
   - `content` 可缺省、为 `None` 或为 `str`；
   - 若存在 `tool_calls`，必须是列表；每项为 `dict`，包含非空字符串 `id`、`type == "function"`、`function` 为 `dict`，其中 `name` 是非空字符串、`arguments` 是字符串；
4. `tool`：`tool_call_id` 是非空字符串，`content` 是字符串；
5. 配对检查：遇到带 `tool_calls` 的 assistant 消息时，记录其全部调用 ID 为待配对集合；随后必须出现 `role="tool"` 且 `tool_call_id` 属于待配对集合的消息，每个调用 ID 恰好对应一条结果；在待配对集合清空前，不得出现下一条 assistant/user 消息；没有待配对调用时出现 `tool` 消息也视为不合法；
6. 校验通过后返回消息列表的深拷贝；`user` 消息内容可以是普通输入或 `!` shell mode 上下文标签文本，两者均按字符串内容校验，不要求解析标签。

### 3.2 路径与项目目录

- 目标路径为 `project_dir(workspace_root) / f"{session_id}.json"`；
- `project_dir` = `session_dir / hashlib.sha256(str(resolved_workspace).encode("utf-8")).hexdigest()[:16]`；
- 读取/保存/列举均只看当前工作区的项目目录，不扫描其他工作区目录。

### 3.3 `SessionStore.load` / `load_existing`

1. `validate_session_id(session_id)`；
2. `workspace_root` 解析为 `Path(workspace_root).resolve()`；
3. 目标路径不存在时：`load` 返回 `SessionData(messages=[])`（不创建目录或文件）；`load_existing` 抛 `SessionError("会话不存在: <session_id>")`；
4. 读取 UTF-8 文本并 `json.loads`；解析失败、非 JSON 对象、字段缺失/类型错误均抛 `SessionError`；
5. 校验 `version in SUPPORTED_SESSION_FILE_VERSIONS`（1 或 2）、`session_id` 与请求一致、`workspace_root` 为字符串且 `Path(...).resolve()` 与当前工作区相同；
6. 校验 `created_at` / `updated_at` 为非空字符串（ISO-8601 UTC 格式）；`messages` 通过 `validate_messages`；
7. 版本 2 校验可选 `compaction`（见 §3.6）；版本 1 视为 `compaction=None`；
8. 返回 `SessionData(messages=深拷贝, compaction=...)`；任何失败不得修改磁盘文件。

### 3.4 `SessionStore.save`

1. `validate_session_id(session_id)`；`workspace_root` 解析为绝对路径；`validate_messages(messages)` 得到深拷贝消息列表；若 `compaction` 非 `None`，校验其为 `CompactionState`、覆盖范围与边界合法（见 §3.6）；
2. 项目目录若不存在则创建（`mkdir(parents=True, exist_ok=True)`）；若路径已存在但不是目录，抛 `SessionError`；
3. 如果目标文件存在：
   - 按 §3.3 的读取与校验规则读取既有记录；
   - 既有记录不合法或 `workspace_root`/`session_id` 不匹配时抛 `SessionError`，不覆盖文件；
   - 继承既有 `created_at`；
4. 否则 `created_at = updated_at = utc_now()`；已存在时更新 `updated_at`；
5. 会话记录字段固定为：`version`（2）、`session_id`、`workspace_root`（字符串绝对路径）、`created_at`、`updated_at`、`messages`、`compaction`（对象或 `null`）；
6. 在项目目录内创建临时文件（同目录、唯一文件名、UTF-8 编码），写入 `json.dumps(record, ensure_ascii=False, indent=2)` 并关闭；使用 `os.replace` 原子替换目标路径；
7. 任一步骤异常（目录创建、写入、替换等）均清理临时文件（如存在）并抛出 `SessionError`；原有目标文件保持旧内容；
8. 时间戳格式：`datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")`（`utc_now()`）；
9. 不实现文件锁；不捕获或转换 `KeyboardInterrupt`。

### 3.6 压缩检查点校验

`compaction` 为 `None` 时合法。否则必须为对象并满足：

1. `covered_message_count` 是非负整数（`bool` 不算整数）且不超过 `len(messages)`；
2. `summary` 为非空字符串，`updated_at` 为合法 ISO-8601 UTC 字符串；
3. 边界不能拆开工具调用与结果：`validate_messages(messages[:covered_message_count])` 与 `validate_messages(messages[covered_message_count:])` 都必须通过；不满足时视为会话文件不合法并抛 `SessionError`。
4. 加载版本 1 会话文件时不要求 `compaction`；保存时统一写入版本 2。

### 3.5 `SessionStore.exists` / `list_sessions` / `latest_session`

- `exists`：校验会话 ID 与工作区路径后，检查目标文件是否存在；不读取内容、不创建目录；
- `list_sessions`：
  1. 计算项目目录；目录不存在时返回 `[]`；
  2. 遍历目录中文件名以 `.json` 结尾、且去后缀后为合法 UUID 的普通文件；忽略临时文件、子目录与非法文件名；
  3. 对每个文件尝试按 §3.3 的读取与校验规则解析；读取或校验失败的文件跳过，不向调用方抛错；
  4. 为每个合法会话构造 `SessionSummary`：
     - `message_count = len(messages)`；
     - `preview`：逆序查找最后一条 `role="user"` 且 `content` 为字符串的消息，将其空白折叠为单个空格并 `strip()` 后取前 60 个字符；没有用户消息时为空字符串；
  5. 按 `(updated_at, session_id)` 排序：`updated_at` 降序，相同则 `session_id` 升序；
  6. 返回列表；不创建目录或文件；
- `latest_session`：调用 `list_sessions` 并返回第一项或 `None`；列表为空时不抛错。

## 4. 上下文管理行为

### 4.1 预算估算

```text
estimate_text_tokens(text) = 0 if text == "" else max(1, ceil(ascii_chars / 4) + non_ascii_chars)
estimate_payload_tokens(messages, tools) =
    estimate_text_tokens(json.dumps(messages, ensure_ascii=False))
  + estimate_text_tokens(json.dumps(tools or [], ensure_ascii=False))
  + 4 * len(messages)
```

- 系统消息内容包含原始 `system_prompt`（以及压缩检查点摘要/兜底说明）；
- 估算为近似 token 数，不引入 tokenizer 依赖；
- 每次 `build` 更新 `last_usage = ContextUsage(used_tokens, max_tokens, compacted, fallback)`；`actual_prompt_tokens` 由 Agent 在模型响应带 `usage` 时补充；
- `describe` 按当前 `compaction` 计算与 `build` 相同的基准视图组成（不执行摘要/压缩/裁剪），`remaining_tokens = max(0, max_tokens - used_tokens)`。

### 4.2 持久化压缩检查点与分组规则

- `CompactionState.covered_message_count` 表示完整历史中前 N 条消息已被摘要覆盖；`messages[N:]` 是当前未压缩的活跃消息；
- **轮次（turn）**：以 `user` 消息为起点，包含其后直到下一条 `user` 消息之前的全部消息；最后一条 `user` 消息开启的轮次为当前轮次；
- 自动压缩只压缩活跃消息中较早的**完整轮次**，当前轮次整轮保留；
- **工具调用组**：一条带 `tool_calls` 的 `assistant` 消息及其后所有对应 `tool` 消息构成不可拆分的组；兜底裁剪当前轮次时也不得拆开该组，且保留最新用户消息与最新工具调用组；
- 任何压缩/裁剪都不得产生悬空工具调用或孤立工具结果；检查点边界必须落在合法消息组边界。

### 4.3 自动压缩流程（`build`）

- 自动压缩触发阈值：`AUTO_COMPACT_PERCENT = WARNING_PERCENT = 80`；当基准视图估算满足 `estimate * 100 >= max_tokens * 80`（达到预算的 80%）时触发自动压缩，而不是等到 100% 才处理；
- 摘要增量进行，停止条件为估算低于触发阈值（`estimate * 100 < max_tokens * 80`）或所有较早完整轮次都已摘要；若所有较早轮次已摘要且当前轮次不超过硬预算 `max_tokens`，提交检查点并返回当前轮次视图（`compacted=True, fallback=False`）；
1. 读取当前 `compaction`（如有），计算 `covered` 与 `active = messages[covered:]`；
2. 构造基准系统内容：有摘要时为 `_with_summary(system_prompt, summary)`，否则为原 `system_prompt`；
3. 估算基准视图（系统消息 + active 消息 + tools）；若 `base_estimate * 100 < max_tokens * AUTO_COMPACT_PERCENT`，直接返回并记录 `compacted=False, fallback=False`；
4. 达到阈值且存在摘要器、且 active 中存在较早完整轮次时，从最旧完整轮次开始逐轮增量摘要（已有摘要 + 新轮次，按批处理），生成候选 `CompactionState` 与新视图；若新视图估算低于触发阈值，将其提交为 `self._compaction` 并返回，记录 `compacted=True, fallback=False`；
5. 若摘要器抛出异常、返回空字符串或非字符串：**不提交**新的检查点；若基准视图超过硬预算 `max_tokens` 则进入只读兜底视图（见 §4.5），记录 `compacted=True, fallback=True`；若基准视图未超过硬预算则返回原视图，记录 `compacted=False, fallback=False`；
6. 若所有较早完整轮次都已摘要但当前轮次仍超过硬预算：提交已成功得到的检查点，并对当前轮次做只读兜底裁剪（保留最新用户消息与最新工具调用组），记录 `compacted=True, fallback=True`；
7. 若 active 中没有可压缩的较早完整轮次：达到阈值但未超过硬预算时返回原视图（`compacted=False, fallback=False`）；超过硬预算时进入只读兜底裁剪；不会修改完整消息，也不会删除会话记录。

### 4.4 手动压缩流程（`compact`）

1. 可选 `instructions`：非 `None` 时必须是字符串（否则抛出 `ValueError`），去除首尾空白后空字符串视为无指令；
2. 校验完整消息与已有 `compaction` 的覆盖范围；若完整消息为空、`active` 为空（已经全部压缩）、摘要器缺失或摘要失败，抛出 `CompactionError`，不改变已有检查点；
3. 输入为已有摘要（如有）与 `active` 消息；按消息组/轮次分批调用摘要器；若提供了 `instructions`，每批摘要请求都包含 `压缩要求:\n<instructions>\n\n` 前缀；
4. 成功后生成新的 `CompactionState(covered_message_count=len(messages), summary=新摘要, updated_at=utc_now())` 并设置为当前检查点，返回该状态；
5. `compact` 不修改完整 `messages`，也不向消息历史追加内容；调用方（CLI）在成功后触发一次会话保存，使检查点持久化。

### 4.5 只读兜底裁剪视图

- 生成系统内容时保留现有摘要（如有）并追加：
  ```text

  历史对话说明:
  更早的对话因长度限制已省略。
  ```
- 按不可拆分单位从最旧完整轮次开始丢弃，再按当前轮次较早的完整工具调用组开始丢弃，始终保留最新用户消息与最新工具调用组；
- 若单个不可拆分组本身超过预算，整组保留；
- 只读兜底不修改 `compaction` 与完整消息；如果模型仍报上下文过长，走模型错误路径。

### 4.6 摘要请求与批处理

- 摘要请求消息列表：
  ```python
  [
      {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
      {
          "role": "user",
          "content": (
              (f"压缩要求:\n{instructions}\n\n" if instructions else "")
              + (
                  f"已有摘要:\n{previous_summary}\n\n"
                  if previous_summary
                  else ""
              )
              + f"需要压缩的对话:\n{serialized}"
          ),
      },
  ]
  ```
  其中 `serialized` 为待压缩消息的 JSON 字符串（`ensure_ascii=False`）；`instructions` 仅在手动压缩传入且非空时出现；
- 待压缩消息较长时按消息组分批：逐批追加到请求中，保证单次请求估算 token 数不超过 `max_tokens`（单个不可拆分组本身超限时单独成批）；每批成功后把已有摘要与本批结果合并成新的已有摘要；
- 摘要器异常、非字符串或空白结果直接向上传播到压缩流程，触发兜底或 `CompactionError`；
- 摘要请求的 `messages` 使用空工具列表通过 `LLMSummarizer` 调用模型客户端。

## 5. 约束

- `session.py` 不 import `helloagent/agent.py`、`helloagent/llm.py`、`helloagent/approval.py`、`helloagent/cli/` 或 `tools/`；
- `context.py` 不 import 具体工具、CLI、Agent 核心或具体模型客户端实现；只通过 `Summarizer` / `LLMBackendLike` 结构化协议与外部协作；
- `session.py` 与 `context.py` 不读写环境变量，不访问终端，不执行工具；
- 不把访问密钥、系统指令（除模型上下文视图需要外）、摘要或确认结果写入会话文件；
- 测试使用临时目录、假摘要器/假模型与假消息，不触碰真实用户目录或真实模型服务。
