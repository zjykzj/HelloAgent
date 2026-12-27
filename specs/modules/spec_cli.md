# Module Spec：CLI 交互层（helloagent/cli/）

> **Version:** v5.9 | **Last Updated:** 2026-12-27

## 1. 职责

提供 v3.0 命令行界面：按 Claude Code 风格管理自动会话（默认保存、继续最近会话、恢复/选择会话、分叉会话）、在恢复已有会话时按正常对话格式回放历史对话、解析工作区与会话参数、读取用户输入、在修改文件前展示确认提示、调用 Agent、打印最终回复与可读错误、在每轮调用结束后保存会话。
CLI 只依赖 `interfaces/spec_agent_facade.md`、`interfaces/spec_approval_contract.md` 与 `interfaces/spec_session_context_contract.md` 暴露的接口，不直接访问消息历史内部结构或 LLM 客户端内部。

## 2. 启动方式

入口：

```text
python -m helloagent [--workspace DIR]
                     [-c | --continue]
                     [-r | --resume [SESSION_ID]]
                     [--fork-session]
                     [--session-id UUID]
                     [--no-session-persistence]
```

参数说明：

| 参数 | 说明 |
|---|---|
| `--workspace DIR` | 工作区根目录（默认当前目录） |
| `-c` / `--continue` | 恢复当前工作区最近更新的合法会话 |
| `-r` / `--resume [SESSION_ID]` | 带 ID 时恢复指定会话；不带 ID 时列出当前工作区会话并通过终端选择 |
| `--fork-session` | 与 `--continue` 或 `--resume` 配合使用：把恢复出的历史复制到新的会话 UUID，原会话不变 |
| `--session-id UUID` | 为新建会话指定 UUID；必须合法且当前工作区不存在同名会话 |
| `--no-session-persistence` | 不读取、不保存会话文件；保持临时会话行为 |

参数校验（argparse 使用错误，输出用法并以退出码 2 结束）：

- `--continue` 与 `--resume` 不能同时使用；
- `--fork-session` 只能与 `--continue` 或 `--resume` 一起使用；
- `--session-id` 不能与 `--continue`、`--resume`、`--fork-session`、`--no-session-persistence` 同时使用；
- `--no-session-persistence` 不能与 `--continue`、`--resume`、`--fork-session`、`--session-id` 同时使用；
- 不提供 `--session NAME` 自定义命名会话参数。

启动流程：

1. 解析参数并调用 `load_settings(workspace=args.workspace)`；
   - 配置错误（`ConfigError`）输出 `配置错误: <消息>` 到标准错误并返回退出码 `1`；
2. 选择会话并加载初始历史（此阶段任何 `SessionError` 输出 `会话错误: <消息>` 到标准错误并返回退出码 `1`；不输出启动信息、不进入交互循环、不覆盖会话文件）：
   - `--no-session-persistence`：`store = None`，`session_id = None`，`initial_history = []`；不访问会话目录；
   - 否则创建 `SessionStore(settings.session_dir)`（`load` / `load_existing` 返回 `SessionData`，含完整消息与可选压缩检查点）：
     - `--continue`：调用 `store.latest_session(settings.workspace_root)`；返回 `None` 时抛 `SessionError("没有可恢复的会话")`；否则取摘要的 `session_id`，调用 `store.load_existing(session_id, settings.workspace_root)`；
     - `--resume SESSION_ID`（带非空 ID）：校验并调用 `store.load_existing(args.resume, settings.workspace_root)`；
     - `--resume`（不带 ID）：调用 `store.list_sessions(settings.workspace_root)`；列表为空时抛 `SessionError("没有可恢复的会话")`；向标准输出分页显示可恢复会话并读取选择（每页最多 5 条）：
       ```text
       可恢复会话: 共 <total> 个，第 <page>/<pages> 页
         [1] <session_id>
             更新: <updated_at>  创建: <created_at>  <message_count> 条消息
             预览: <preview 或（无预览）>
         ...
       选择会话 [1-N]（回车选择 1）: 
       ```
       单页时询问行为 `选择会话 [1-N]（回车选择 1）: `；多页时为 `选择会话 [1-N]（回车选择本页第 1 项，p 上一页，n 下一页）: `。输入空行选择当前页第 1 项；输入当前页序号 `1..N` 选择对应项；多页时输入 `p`/`prev`、`n`/`next`（忽略大小写）翻页并重新显示；输入完整 `session_id` 或唯一前缀（忽略大小写）在全部会话中匹配唯一会话；前缀匹配多个时抛 `SessionError("会话 ID 前缀不唯一: <输入>")`；输入结束、中断、越界或无法识别时抛 `SessionError`（`已取消会话选择` 或 `无效的会话选择`）；选中后调用 `store.load_existing(session_id, settings.workspace_root)`；
     - 默认（新建会话）：`session_id = args.session_id`（若提供则先 `validate_session_id`，并检查 `store.exists(session_id, workspace_root)`；已存在时抛 `SessionError("会话已存在: <session_id>")`），否则生成 `str(uuid.uuid4())`；`initial_history = []`；
     - 若指定 `--fork-session`：在已成功加载旧会话历史后，生成新的 `session_id = str(uuid.uuid4())`；`initial_history` 保持为旧会话历史；原会话文件不修改；
3. 创建终端确认器 `TerminalApprover()`；
4. 调用 `helloagent.startup.build_agent(settings, approver=approver, initial_history=session_data.messages, initial_compaction=session_data.compaction)` 注册工作区文件工具并创建模型客户端、上下文管理（含压缩检查点）与 Agent；
5. 配置与会话加载成功并构建好 Agent 后、进入交互循环前，向标准输出输出一行启动信息：
   - 启用会话持久化（默认、新建、继续、恢复或分叉）：`HelloAgent · <model> · <workspace_root> · 会话: <session_id>`；
   - `--no-session-persistence`：`HelloAgent · <model> · <workspace_root>`；
   - 后接一个空行；不包含 API Key；标准输出为 TTY 且支持颜色时产品名可加粗显示，否则使用纯文本；工作区路径展示 `Settings.workspace_root`（解析后的绝对路径）；
6. 若加载的 `session_data.messages` 非空，在启动信息之后、进入交互循环前向标准输出按正常对话格式回放恢复历史（格式见 §3.4）；默认新建的空会话与 `--no-session-persistence` 无历史时不输出历史；
7. 若启用会话持久化（`store is not None` 且 `session_id is not None`），构造保存回调：
   `save_session(messages, compaction) -> store.save(session_id, settings.workspace_root, messages, compaction)`；
   交给 `run_chat(..., save_session=save_session)`；`--no-session-persistence` 时传递 `None`；
8. `run_chat` 的返回值作为进程退出码。

## 3. 交互循环

### 3.1 输入

- 在标准输出显示提示符 `› ` 后读取一行输入；
- 在默认交互终端中（未注入 `input_fn` 且未传入自定义 `output`），仅当标准输出是 TTY、未设置
  `NO_COLOR`、`TERM` 不是 `dumb` 且 GNU `readline` 可用时，提示符使用 ANSI 样式（加粗/青色）；
  不满足条件或使用注入的输入/输出流时使用纯文本 `› `；
- 如果运行环境提供 GNU `readline`，CLI 启动时加载它，使方向键移动光标、退格等基础终端行编辑生效；
  如果环境不提供 `readline`，退化为普通 `input()`，不影响启动与输入；
- 未注入 `input_fn` 且未传入自定义 `output` 时，将提示符 `› ` 交给内置 `input()`，让行编辑库
  获知提示符；注入 `input_fn` 或传入自定义 `output` 时，由 `run_chat()` 将提示符写入指定输出流后
  读取，不依赖终端行编辑；
- 如果终端以 `surrogateescape` 方式解码非法字节而产生代理字符，CLI 在调用 Agent 前先尝试按
  `surrogateescape` 还原原始字节并以 UTF-8 替换解码；仍无法处理时用替换字符替代，
  避免正常输入被编码校验直接拒绝；
- 空行或仅包含空白字符的输入忽略，不调用 Agent、不触发保存；在默认交互 TTY 中清掉该空回车产生的提示符行
  （向上移动一行并清除该行）后重新显示提示符，避免提示符堆叠；非 TTY 或注入输入流保持原行为；
- `exit` / `quit`（忽略大小写与首尾空白）退出程序，不触发额外保存（已完成轮次已保存）；
- 输入先去除首尾空白；以 `/` 开头的输入按本地斜杠命令处理（不发送给模型，不写入对话历史）；命令名匹配忽略大小写，未知命令提示保留用户输入原文；除 `/compact` 外，其余斜杠命令需与命令名完全一致（不接受额外参数）：
  - `/help`：向标准输出输出可用命令说明（包含 `/help`、`/status`、`/compact`、`/exit`、`/quit` 以及输入 `exit` / `quit` 也可退出的提示）；
  - `/status`：若提供 `status_provider` 则向标准输出输出其返回文本；`main` 提供的默认内容为 `模型: <model>`、`工作区: <workspace_root>`、`会话: <session_id>`（关闭保存时为 `会话: 临时会话`），存在压缩检查点时追加 `压缩检查点: 覆盖 <covered_message_count> 条消息`，若 `context_usage().actual_prompt_tokens` 非空则追加 `实际输入: <actual_prompt_tokens:,> tokens`（千分位格式）；随后输出当前上下文用量（格式同 §3.3）；
  - `/compact [指令]`：命令名后以空白分隔的文本作为可选压缩指令（去除首尾空白；无指令时为 `None`），调用 `Agent.compact(instructions=...)` 手动压缩当前对话并刷新用量；成功向标准输出输出 `已压缩上下文。` 与刷新后的上下文用量，并立即调用保存回调持久化压缩检查点；Agent 不支持压缩时向错误输出流输出 `错误: 当前 Agent 不支持压缩`，压缩抛异常时输出 `错误: <消息>`，均不退出循环、不改旧检查点；`/compact` 执行期间按 Ctrl+C 时取消本次压缩，输出换行与 `已取消当前请求。`，保持旧检查点并回到输入循环；
  - `/exit` / `/quit`：同 `exit` / `quit` 退出；
  - 未知 `/xxx`：向错误输出流输出 `错误: 未知命令: <原始输入>（输入 /help 查看可用命令）`，不发送给模型；
- 输入提示符读取阶段 EOF（Ctrl+D）或 Ctrl+C 退出程序；
- 退出码为 `0`。

### 3.2 终端确认器

`helloagent/cli/terminal_approver.py` 提供 `TerminalApprover`，实现 `Approver` 接口：

- 构造可注入 `input_fn` 与输出流 `output`，默认使用当前 `input` 与 `sys.stdout`，便于测试；
- `approve(request)` 输出确认提示，包含：
  - 工具名：`将执行: <tool_name>`；
  - 操作摘要：`操作: <summary>`；
  - 目标路径：`target_path` 非空时输出 `目标: <target_path>`；
  - 操作预览：`request.preview` 非空时输出 `预览:`，随后按行输出 `  <预览行>`（每行前加两个空格）；
  - 询问行：`允许执行？[y/N]（拒绝可输入 n <原因>） `（默认拒绝；输出流满足 TTY、未设置 `NO_COLOR` 且 `TERM` 不是 `dumb` 时可使用 ANSI 样式，否则纯文本）；
- 读取一行回答并去除首尾空白、忽略大小写：
  - 回答为 `y` 或 `yes` 时返回允许；
  - 回答为 `n`、`no`，或在 `n`/`no` 后以空格/`:`/`：` 跟随文本时返回拒绝（`reason="用户拒绝执行"`，跟随文本作为 `feedback`，去除首尾空白并截断到最多 200 字符；无跟随文本时 `feedback=""`）；
  - 其他回答、空回答、读取到 EOF 或 Ctrl+C 均返回拒绝（`reason="用户拒绝执行"` 或 `"用户中止确认"`，`feedback=""`）；
- 输入结束或中断时不抛出未处理异常；每次调用独立询问，不缓存之前的允许结果；恢复会话后仍逐次确认；
- 确认器只展示请求与返回决定，不判断哪些工具需要确认，不执行工具，不写历史或会话文件。

### 3.3 回复、错误与每轮保存

- 调用 `agent.chat(message)`；
- 若调用被 Ctrl+C 中断（`KeyboardInterrupt`），Agent 已回滚本轮新增消息：向标准输出写出换行与 `已取消当前请求。`，按每轮保存时机调用保存回调持久化回滚后的状态，然后继续下一轮输入，不退出程序；不打印 `错误: ...`；
- 正常返回时：回复文本非空时输出到标准输出并追加一个空行，使下一轮提示符与回复之间有空行分隔；空回复不输出额外空行；
- 捕获以下异常，输出 `错误: <消息>` 到标准错误后继续下一轮输入，不退出程序：
  - `LLMError`（模型调用失败）；
  - `AgentError`（超过最大轮数）；
  - `ValueError`（如输入无法 UTF-8 编码）。
- **每轮保存时机**：每次调用 `agent.chat(message)` 结束后——无论正常返回还是捕获到上述异常——如果提供 `save_session`，调用
  `save_session(messages, compaction)`，其中 `messages = agent.conversation_messages()`，`compaction = agent.conversation_compaction()`（若 Agent 不提供该方法则为 `None`）：
  - 正常回复：保存包含本轮完整消息的完整历史；
  - 模型失败：Agent 已回滚本轮新增消息，保存回滚后的状态；
  - 达到最大轮数：Agent 保留已配对调用与结果，保存保留的历史；
  - 非法输入：历史未修改，保存状态不变；
  - 调用 `save_session` 遇到 `SessionError` 时，向错误输出流输出 `会话保存错误: <消息>` 并继续；不退出程序、不清空内存历史、不覆盖会话文件；
  - 保存错误提示独立于本轮回复/错误提示，不吞掉二者；
  - 空行、退出命令与 EOF 不调用 Agent，也不触发保存。
- 回复中的工具调用过程不单独打印；v3.0 只输出最终文本；使用者在确认提示中的拒绝不是程序错误，不打印错误堆栈；
- **上下文用量提示**：每次 Agent 调用结束后（正常回复或运行期错误处理路径），若 Agent 提供 `context_usage()` 且结果非空，向标准输出写出一行上下文用量：
  `上下文: ≈ <used_tokens> / <max_tokens> tokens (<percent>%)`
  - `<used_tokens>` 与 `<max_tokens>` 使用英文逗号作为千分位分隔符（如 `4,120`、`32,000`）；
  - `<percent>` 为四舍五入到整数的百分比：`max_tokens > 0` 时按 `(used_tokens * 200 + max_tokens) // (2 * max_tokens)` 计算，否则为 `0`；
  - `compacted=True, fallback=False` 时追加 `（本轮已自动压缩）`；
  - `fallback=True` 时追加 `（摘要失败，已按组裁剪）`；
  - 当估算用量达到阈值的 80% 及以上（`used_tokens * 100 >= max_tokens * 80`）时，再输出警告行：
    `⚠ 上下文已使用 <percent>%；可输入 /compact 手动压缩，接近上限时会自动整理上下文。`
    （输出流满足 TTY、未设置 `NO_COLOR` 且 `TERM` 不是 `dumb` 时可使用 ANSI 样式，纯文本内容不变）
  - 尚未产生上下文用量时不输出；用量为近似 token 估算值；
- 确认提示输出到与普通输出相同的输出流（默认标准输出），与最终回复区分。

### 3.4 恢复会话历史回放

继续、按 ID 恢复、从列表选择恢复或分叉已有会话时，CLI 在启动信息之后、提示符之前，把 `SessionData.messages` 按与正常运行期间一致的对话格式只读回放到标准输出，使恢复后的界面与未中断的对话一致。回放不增加标题、角色标签、工具过程区块或压缩摘要，也不修改 `messages` / `compaction`、不重新执行历史工具调用、不恢复历史授权。

- 触发条件：`session_data.messages` 非空；默认新建空会话与 `--no-session-persistence` 无历史时不输出历史；即使存在压缩检查点，也回放完整会话消息，摘要只属于模型上下文视图，不在终端历史中显示；
- 回放格式与正常对话一致：
  - `user` 消息：以正常输入提示符前缀输出一行，如 `› <content>`；默认交互终端且支持颜色时提示符样式与正常输入一致，否则使用纯文本 `› `；
  - 最终 `assistant` 消息（`content` 非空且无工具调用）：输出正文并追加一个空行，与正常回复后的输出一致；不显示 `助手:` 等角色标签；
  - 含工具调用的 assistant 消息与 `tool` 结果消息不显示（正常运行期间同样只展示最终文本）；`content` 为空或仅空白且无工具调用的 assistant 消息跳过；
- 按原始消息顺序输出，回放文本结束后直接接正常输入提示符，不添加分隔标题或“历史结束”标记；
- 回放只输出用户消息与最终助手正文，不输出工具结果内容；不包含系统指令、访问密钥或确认结果；
- 实现由 `helloagent/cli/transcript.py` 的 `render_session_transcript(messages, *, prompt="› ") -> str` 返回回放文本（无可见消息时返回空字符串）；`main` 在结果非空时直接写入标准输出，随后由输入循环显示正常提示符；
- 测试通过标准输出捕获或直接调用渲染函数验证；回放结果与用户看到的正常对话文本一致，且不修改输入数据。

### 3.5 可测试接口

`helloagent/cli/main.py` 提供：

```python
def run_chat(
    agent: Agent,
    *,
    input_fn: Callable[[], str] | None = None,
    output: TextIO | None = None,
    error: TextIO | None = None,
    save_session: Callable[[list[dict], CompactionState | None], None] | None = None,
    status_provider: Callable[[], str] | None = None,
) -> int: ...


def main(argv: Sequence[str] | None = None) -> int: ...
```

- `run_chat` 传入 `None` 时使用当前的 `input`、`sys.stdout`、`sys.stderr`；
- `save_session` 为可选的保存回调：接收 `agent.conversation_messages()` 返回的消息列表与 `agent.conversation_compaction()` 返回的压缩检查点；回调抛出 `SessionError` 时由 `run_chat` 输出 `会话保存错误: ...` 并继续；
- `status_provider` 为可选状态文本提供者，供 `/status` 使用；
- `main` 解析命令行参数、加载配置、选择并加载会话（含压缩检查点）、构建确认器与 Agent，然后调用 `run_chat`；
- `helloagent/__main__.py` 调用 `main()` 并将返回值作为进程退出码。

## 4. 不包含

- `--print` / 非交互批处理模式、`--output-format`、`--model`、`--name`、`--session NAME` 自定义命名会话；
- 会话搜索、删除、重命名、云同步与非交互会话管理；
- 多行编辑、自定义补全与语法高亮；
- 除 `/help`、`/status`、`/compact`、`/exit`、`/quit` 外的斜杠命令；
- 流式输出、工具过程渲染、模型思考内容展示；
- 会话级授权或“以后都允许”选项；
- 系统命令执行、网络访问、文件删除；
- 项目记忆文件注入、会话内搜索/摘要编辑与交互式 transcript viewer（例如按键展开完整工具输出）；恢复会话只按正常对话格式回放用户消息与最终助手正文，不展示工具过程或压缩摘要。
