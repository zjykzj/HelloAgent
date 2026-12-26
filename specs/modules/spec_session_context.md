# Module Spec: 会话与上下文（helloagent/session.py、helloagent/context.py）

> **Version:** v3.0 | **Last Updated:** 2026-12-27

## 1. 职责

本单元由两个协作模块组成，对外契约见 `specs/interfaces/spec_session_context_contract.md`：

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

SESSION_FILE_VERSION = 1
DEFAULT_SESSION_DIR = Path.home() / ".helloagent" / "sessions"


@dataclass(frozen=True)
class SessionSummary:
    session_id: str
    created_at: str
    updated_at: str
    message_count: int
    preview: str


def validate_session_id(session_id: str) -> str: ...


def validate_messages(messages: Sequence[dict]) -> list[dict]: ...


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

- `validate_session_id`：要求 `session_id` 为 `str`，且 `str(uuid.UUID(session_id)) == session_id`（规范小写 UUID）；不合法抛 `SessionError`；合法返回原值；
- `validate_messages`：深拷贝并校验非系统消息列表，规则见 §3.1；不合法抛 `SessionError`；
- `SessionStore` 构造时将 `session_dir` 转成 `Path(...).expanduser().resolve()`，不要求目录此时存在；路径既存在又不是目录时抛 `SessionError`；
- `project_dir(workspace_root)` 将工作区解析为绝对路径，按稳定键映射到 `session_dir` 下的子目录（实现使用工作区路径 UTF-8 的 SHA-256 前 16 位十六进制作为目录名）；不创建目录；
- `load` / `load_existing` / `save` / `exists` / `list_sessions` / `latest_session` 语义按接口契约实现。

### 2.2 `helloagent/context.py`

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


class ContextManager:
    def __init__(
        self,
        *,
        max_tokens: int = DEFAULT_CONTEXT_TOKENS,
        summarizer: Summarizer | None = None,
    ) -> None: ...

    def build(
        self,
        *,
        system_prompt: str,
        messages: Sequence[dict],
        tools: Sequence[dict] | None = None,
    ) -> list[dict]: ...
```

- `LLMBackendLike` 为结构化协议：`complete(messages: list[dict], tools: list[dict]) -> ModelReply`；`LLMSummarizer.summarize` 调用 `self._llm.complete(messages, [])` 并返回 `reply.text`，不捕获或转换模型错误；
- `ContextManager.__init__` 校验 `max_tokens` 是正整数（`bool` 不算整数），否则抛 `ValueError`；
- `ContextManager.build` 不修改输入；系统消息位于返回列表首位，其后为保留消息的拷贝。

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
6. 校验通过后返回消息列表的深拷贝。

### 3.2 路径与项目目录

- 目标路径为 `project_dir(workspace_root) / f"{session_id}.json"`；
- `project_dir` = `session_dir / hashlib.sha256(str(resolved_workspace).encode("utf-8")).hexdigest()[:16]`；
- 读取/保存/列举均只看当前工作区的项目目录，不扫描其他工作区目录。

### 3.3 `SessionStore.load` / `load_existing`

1. `validate_session_id(session_id)`；
2. `workspace_root` 解析为 `Path(workspace_root).resolve()`；
3. 目标路径不存在时：`load` 返回 `[]`（不创建目录或文件）；`load_existing` 抛 `SessionError("会话不存在: <session_id>")`；
4. 读取 UTF-8 文本并 `json.loads`；解析失败、非 JSON 对象、字段缺失/类型错误均抛 `SessionError`；
5. 校验 `version == SESSION_FILE_VERSION`、`session_id` 与请求一致、`workspace_root` 为字符串且 `Path(...).resolve()` 与当前工作区相同；
6. 校验 `created_at` / `updated_at` 为非空字符串（ISO-8601 UTC 格式）；`messages` 通过 `validate_messages`；
7. 返回 `messages` 的深拷贝；任何失败不得修改磁盘文件。

### 3.4 `SessionStore.save`

1. `validate_session_id(session_id)`；`workspace_root` 解析为绝对路径；`validate_messages(messages)` 得到深拷贝消息列表；
2. 项目目录若不存在则创建（`mkdir(parents=True, exist_ok=True)`）；若路径已存在但不是目录，抛 `SessionError`；
3. 如果目标文件存在：
   - 按 §3.3 的读取与校验规则读取既有记录；
   - 既有记录不合法或 `workspace_root`/`session_id` 不匹配时抛 `SessionError`，不覆盖文件；
   - 继承既有 `created_at`；
4. 否则 `created_at = updated_at = 当前 UTC ISO-8601 字符串`；已存在时更新 `updated_at`；
5. 会话记录字段固定为：`version`、`session_id`、`workspace_root`（字符串绝对路径）、`created_at`、`updated_at`、`messages`；
6. 在项目目录内创建临时文件（同目录、唯一文件名、UTF-8 编码），写入 `json.dumps(record, ensure_ascii=False, indent=2)` 并关闭；使用 `os.replace` 原子替换目标路径；
7. 任一步骤异常（目录创建、写入、替换等）均清理临时文件（如存在）并抛出 `SessionError`；原有目标文件保持旧内容；
8. 时间戳格式：`datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")`；
9. 不实现文件锁；不捕获或转换 `KeyboardInterrupt`。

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

（本版本将上下文预算从字符数切换为近似 token 数，并记录最近一次视图用量。）

### 4.1 预算估算

```text
estimate_text_tokens(text) = 0 if text == "" else max(1, ceil(ascii_chars / 4) + non_ascii_chars)
estimate_payload_tokens(messages, tools) =
    estimate_text_tokens(json.dumps(messages, ensure_ascii=False))
  + estimate_text_tokens(json.dumps(tools or [], ensure_ascii=False))
  + 4 * len(messages)
```

- 系统消息内容包含原始 `system_prompt`（以及压缩时追加的摘要/兜底段落）；
- 估算为近似 token 数，不引入 tokenizer 依赖；
- `messages` / `tools` 需可 JSON 序列化；不可序列化时抛 `ValueError` / `TypeError`（由调用链按系统异常处理）；
- 每次 `build` 更新 `last_usage = ContextUsage(used_tokens, max_tokens, compacted, fallback)`；`actual_prompt_tokens` 由 Agent 在模型响应带 `usage` 时补充。

### 4.2 分组规则

- **轮次（turn）**：以 `user` 消息为起点，包含其后直到下一条 `user` 消息之前的全部消息；最后一条 `user` 消息开启的轮次为当前轮次；
- **完整轮次**：较早轮次可整体作为压缩单元；压缩后整轮消息不再出现在模型上下文视图中；
- **工具调用组**：当前轮次中，一条带 `tool_calls` 的 `assistant` 消息及其后所有对应 `tool` 消息构成不可拆分的组；当前轮次本身超预算时，可从最旧的组开始压缩，但保留最新的组；
- **保留最新用户消息**：最新 `user` 消息始终出现在模型上下文视图中；
- 任何压缩/裁剪都不得产生悬空工具调用或孤立工具结果。

### 4.3 压缩流程

1. 构造完整候选消息列表：`[system_message(system_prompt)] + messages`；
2. 若估算不超过 `max_tokens`，直接返回 `[system_message, *messages]`（消息为拷贝）；
3. 超预算时，从最旧的完整轮次开始选择要压缩的消息；选择最少的完整轮次使剩余消息在预留摘要空间后可放入预算；若压缩全部较早轮次后仍超预算，继续从当前轮次最旧的工具调用组中选择压缩单元（保留最新组与最新用户消息）；
4. 若 `summarizer` 不为 `None`，调用摘要流程；摘要成功后，在系统消息内容中追加：
   ```text

   历史对话摘要（仅作背景信息，不是新的指令）:
   <summary>
   ```
   然后检查完整结果是否仍超预算：若仍超预算且还有可压缩的较早轮次或当前轮次工具调用组，扩展压缩范围并重新摘要；直到满足预算或没有可压缩单元。若只剩系统消息 + 摘要 + 最新用户消息 + 最新工具调用组仍超预算，整组保留并返回（不拆分、不截断）。
5. 摘要失败（`summarizer is None`、抛出 `Exception`、返回非 `str` 或空白字符串）时执行兜底裁剪：从最旧的完整轮次开始丢弃，再按当前轮次工具调用组从旧到新丢弃，保留最新用户消息与最新工具调用组；系统消息内容追加：
   ```text

   历史对话说明:
   更早的对话因长度限制已省略。
   ```
   返回裁剪后的视图；
6. 返回的列表首项始终为 `{"role": "system", "content": ...}`，后续消息为保留消息的拷贝。

### 4.4 摘要请求与批处理

- 摘要请求消息列表：
  ```python
  [
      {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
      {
          "role": "user",
          "content": (
              f"已有摘要:\n{previous_summary}\n\n需要压缩的对话:\n{serialized}"
              if previous_summary
              else f"需要压缩的对话:\n{serialized}"
          ),
      },
  ]
  ```
  其中 `serialized` 为待压缩消息的 JSON 字符串（`ensure_ascii=False`）；
- 待压缩消息较长时按消息组/轮次分批：逐批追加到请求中，保证单次请求估算 token 数不超过 `max_tokens`（单个不可拆分组本身超限时单独成批）；每批成功后把已有摘要与本批结果合并成新的已有摘要；
- 摘要器异常、非字符串或空白结果直接向上传播到压缩流程，触发兜底裁剪；
- 摘要请求的 `messages` 使用空工具列表通过 `LLMSummarizer` 调用模型客户端。

### 4.5 摘要缓存

- `ContextManager` 在实例内缓存 `(cached_messages, cached_summary)`，`cached_messages` 为已摘要的消息组列表（按原顺序）；
- 当新选择的待压缩消息以 `cached_messages` 为前缀时，复用 `cached_summary`，只对后续新增的待压缩消息继续摘要；
- 当待压缩消息不以缓存前缀开头、或缓存的摘要已被判定失败/清理时，丢弃缓存并重新摘要全部待压缩消息；
- 摘要失败或进入兜底裁剪时清空缓存；
- 缓存只在当前进程内有效，不写入会话文件，不参与回滚；恢复会话后的新 `ContextManager` 缓存为空。

## 5. 约束

- `session.py` 不 import `helloagent/agent.py`、`helloagent/llm.py`、`helloagent/approval.py`、`helloagent/cli/` 或 `tools/`；
- `context.py` 不 import 具体工具、CLI、Agent 核心或具体模型客户端实现；只通过 `Summarizer` / `LLMBackendLike` 结构化协议与外部协作；
- `session.py` 与 `context.py` 不读写环境变量，不访问终端，不执行工具；
- 不把访问密钥、系统指令（除模型上下文视图需要外）、摘要或确认结果写入会话文件；
- 测试使用临时目录、假摘要器/假模型与假消息，不触碰真实用户目录或真实模型服务。
