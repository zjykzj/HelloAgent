# Module Spec：CLI 交互层（helloagent/cli/）

> **Version:** v7.0 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；核对方式：`claude --help`、包内 `sdk-tools.d.ts`、包内实现/二进制字符串）。
> **对齐目标（v1–v4 范围）:** 补入 `-v`/`--version`、`/status` 显示版本、`--resume` 可选搜索词、裸输入退出别名 `:q`/`:q!`/`:wq`/`:wq!`；文件工具调用/结果块使用 Claude Code 的 `Glob`/`Grep`/`Read`/`Write`/`Edit` 名称与参数；其余显式差异见 §4 与 `architecture.md`。

## 1. 职责

提供 v4.0 命令行界面：按 Claude Code 风格管理自动会话（默认保存、继续最近会话、恢复/选择会话、分叉会话）、在恢复已有会话时按正常对话格式回放历史对话、解析工作区与会话参数、读取用户输入、在修改文件或执行模型请求的 `Bash` 命令前展示确认提示、支持用户以 `!` 前缀直接执行本地 shell 命令并自动请求模型回应、通过 Agent 事件回调渲染模型请求状态、文本增量、工具过程、文件差异、`Bash` 命令输出摘要与 Markdown 回复、按终端能力降级、调用 Agent、打印最终回复与可读错误、在每轮调用结束后保存会话。
CLI 只依赖 `interfaces/spec_agent_facade.md`、`interfaces/spec_agent_events.md`、`interfaces/spec_approval_contract.md` 与 `interfaces/spec_session_context_contract.md` 暴露的接口，不直接访问消息历史内部结构或 LLM 客户端内部。

**显式差异（相对本地 Claude Code 2.1.289）**：不提供 `--print`/`-p`、`--output-format`、`--input-format`、`--model`、`--settings`、`--add-dir`、`--allowedTools`/`--disallowedTools`、`--permission-mode`、`--agents`、`--mcp-config`、`--plugin-dir`、`--name`、`--worktree` 等参数；不提供完整 TUI/底部固定输入区/状态栏/插件 HUD/IDE/Remote/Cloud/账号登录/会话搜索与重命名；会话选择器为分页行式而非全屏可搜索选择器；`--no-session-persistence` 可交互使用（Claude Code 仅 `--print`）；`/status` 不显示账号/API 连通性/工具状态；`/context` 为文本分解而非彩色网格；不显示模型内部思考；Markdown 渲染仅支持所列子集；`Ctrl+O` 只展开 shell blocks；不提供 `:q` 等之外的更多快捷键与 completions；不实现 Claude Code 的内部提示词、品牌/图标与遥测；其余命令与权限能力按后续主题逐步纳入。

## 2. 启动方式

入口：

```text
python -m helloagent [--workspace DIR]
                     [-v | --version]
                     [-c | --continue]
                     [-r | --resume [SESSION_ID_OR_SEARCH]]
                     [--fork-session]
                     [--session-id UUID]
                     [--no-session-persistence]
```

参数说明：

| 参数 | 说明 |
|---|---|
| `--workspace DIR` | 工作区根目录（默认当前目录）；Claude Code 无此参数（其工作目录由启动目录/`--add-dir` 决定），这是 HelloAgent 的固定工作区入口 |
| `-v` / `--version` | 向标准输出输出 `HelloAgent v<version>` 并返回退出码 `0`；不加载 `.env`、不读取配置或会话，不进入交互循环；与其他参数同时提供时按 argparse 解析顺序处理（本参数处理后直接退出） |
| `-c` / `--continue` | 恢复当前工作区最近更新的合法会话 |
| `-r` / `--resume [SESSION_ID_OR_SEARCH]` | 参数为规范小写 UUID 时恢复指定会话；为其他非空文本时打开会话选择器并把该文本作为搜索词（大小写不敏感匹配会话 ID 或预览）；不带参数时列出当前工作区会话并通过终端选择 |
| `--fork-session` | 与 `--continue` 或 `--resume` 配合使用：把恢复出的历史复制到新的会话 UUID，原会话不变 |
| `--session-id UUID` | 为新建会话指定 UUID；必须合法且当前工作区不存在同名会话 |
| `--no-session-persistence` | 不读取、不保存会话文件；保持临时会话行为 |

参数校验（argparse 使用错误，输出用法并以退出码 2 结束）：

- `-v`/`--version` 与 `--continue`、`--resume`、`--fork-session`、`--session-id`、`--no-session-persistence` 同时提供时仍按解析顺序先输出版本并返回 0（argparse 互斥校验不针对版本参数）；实际实现也可在所有参数解析后对 `version` 优先处理；
- `--continue` 与 `--resume` 不能同时使用；
- `--fork-session` 只能与 `--continue` 或 `--resume` 一起使用；
- `--session-id` 不能与 `--continue`、`--resume`、`--fork-session`、`--no-session-persistence` 同时使用；
- `--no-session-persistence` 不能与 `--continue`、`--resume`、`--fork-session`、`--session-id` 同时使用；
- 不提供 `--session NAME` 自定义命名会话参数。

启动流程：

0. 若解析到 `-v`/`--version`：向标准输出输出 `HelloAgent v<version>\n` 并返回退出码 `0`；不调用 `load_settings`、不创建会话存储、不构建 Agent；
1. 解析参数并调用 `load_settings(workspace=args.workspace)`；
   - 配置错误（`ConfigError`）输出 `配置错误: <消息>` 到标准错误并返回退出码 `1`；
2. 选择会话并加载初始历史（此阶段任何 `SessionError` 输出 `会话错误: <消息>` 到标准错误并返回退出码 `1`；不输出启动信息、不进入交互循环、不覆盖会话文件）：
   - `--no-session-persistence`：`store = None`，`session_id = None`，`initial_history = []`；不访问会话目录；
   - 否则创建 `SessionStore(settings.session_dir)`（`load` / `load_existing` 返回 `SessionData`，含完整消息与可选压缩检查点）：
     - `--continue`：调用 `store.latest_session(settings.workspace_root)`；返回 `None` 时抛 `SessionError("没有可恢复的会话")`；否则取摘要的 `session_id`，调用 `store.load_existing(session_id, settings.workspace_root)`；
     - `--resume SESSION_ID`（带非空值且为规范小写 UUID）：校验并调用 `store.load_existing(args.resume, settings.workspace_root)`；
     - `--resume SEARCH`（带非空值但不是规范 UUID）：按搜索词打开会话选择器；调用 `store.list_sessions(settings.workspace_root)` 并过滤 `session_id` 或 `preview` 包含该文本（忽略大小写）的会话；无匹配时抛 `SessionError("没有匹配的会话: <SEARCH>")`；列表与分页格式同上，标题为 `可恢复会话（搜索: <SEARCH>）: 共 <total> 个，第 <page>/<pages> 页`；
     - `--resume`（不带 ID 或空字符串）：调用 `store.list_sessions(settings.workspace_root)`；列表为空时抛 `SessionError("没有可恢复的会话")`；向标准输出分页显示可恢复会话并读取选择（每页最多 5 条）：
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
5. 配置与会话加载成功并构建好 Agent 后、进入交互循环前，向标准输出输出启动信息（不包含 API Key）：
   - 标准输出不是 TTY（重定向、注入输出流等）时，保持单行格式：启用会话持久化时为 `HelloAgent · <model> · <workspace_root> · 会话: <session_id>`，`--no-session-persistence` 时为 `HelloAgent · <model> · <workspace_root>`，后接一个空行；工作区路径展示解析后的绝对路径；
   - 标准输出是 TTY 时，输出 Claude Code 风格布局的三行启动横幅（使用 HelloAgent 自己的 `HA` 图标）：
     ```text
       ╭──────╮   HelloAgent v<version>
       │  HA  │   <model> · 会话: <session_id>
       ╰──────╯   <workspace 显示路径>
     ```
     临时模式第二行会话部分为 `临时会话`；<workspace 显示路径> 在工作区位于用户主目录下时以 `~/<相对路径>` 展示（主目录本身为 `~`），否则展示绝对路径；后接两个空行；图标在支持颜色时使用 ANSI 样式，`NO_COLOR` 时使用纯文本；
6. 若加载的 `session_data.messages` 非空，在启动信息之后、进入交互循环前向标准输出按正常对话格式回放恢复历史（格式见 §3.5）；默认新建的空会话与 `--no-session-persistence` 无历史时不输出历史；
7. 若启用会话持久化（`store is not None` 且 `session_id is not None`），构造保存回调：
   `save_session(messages, compaction) -> store.save(session_id, settings.workspace_root, messages, compaction)`；
   交给 `run_chat(..., save_session=save_session)`；`--no-session-persistence` 时传递 `None`；
8. `run_chat` 的返回值作为进程退出码。

## 3. 交互循环

### 3.1 输入

- 非交互或注入输出流时，在标准输出显示纯文本提示符 `› ` 后读取一行输入，不输出分隔线；
- 默认交互终端（未注入 `input_fn` 且未传入自定义 `output` 且标准输出是 TTY、`TERM` 不是 `dumb`）：
  - 提示符使用 `❯ `；满足颜色条件（未设置 `NO_COLOR` 且 `readline` 可用）时使用 ANSI 样式（加粗/青色），否则纯文本；
  - 在读取输入前同时输出提示符上方与下方的水平分隔线 `─`（长度为终端列数，最小 20），并将光标定位回提示符后；分隔线在输入为空时保留并重绘提示符行，非空输入提交后光标移到下分隔线下方继续输出（分隔线保留在用户输入与回答之间）；
  - 交互终端以外（重定向、注入输入/输出流）不输出分隔线；
- 如果运行环境提供 GNU `readline`，CLI 启动时加载它，使方向键移动光标、退格等基础终端行编辑生效；
  如果环境不提供 `readline`，退化为普通 `input()`，不影响启动与输入；
- 未注入 `input_fn` 且未传入自定义 `output` 时，将提示符（交互终端为 `❯ `，否则 `› `）交给内置 `input()`，让行编辑库
  获知提示符；注入 `input_fn` 或传入自定义 `output` 时，由 `run_chat()` 将纯文本提示符 `› ` 写入指定输出流后
  读取，不依赖终端行编辑；
- 如果终端以 `surrogateescape` 方式解码非法字节而产生代理字符，CLI 在调用 Agent 前先尝试按
  `surrogateescape` 还原原始字节并以 UTF-8 替换解码；仍无法处理时用替换字符替代，
  避免正常输入被编码校验直接拒绝；
- 空行或仅包含空白字符的输入忽略，不调用 Agent、不触发保存；在默认交互 TTY 中清掉该空回车产生的提示符行
  （向上移动一行并清除该行）后重新显示提示符，避免提示符堆叠；非 TTY 或注入输入流保持原行为；
- `exit` / `quit` / `:q` / `:q!` / `:wq` / `:wq!`（忽略大小写与首尾空白）退出程序，不触发额外保存（已完成轮次已保存）；
- 输入先去除首尾空白；以 `/` 开头的输入按本地斜杠命令处理（不发送给模型，不写入对话历史）；以 `!` 开头的输入按用户 shell mode 处理（见 §3.1.1），不发送给模型工具调用循环前的用户消息解析；命令名匹配忽略大小写，未知命令提示保留用户输入原文；除 `/compact` 外，其余斜杠命令需与命令名完全一致（不接受额外参数）：
  - `/help`：向标准输出输出可用命令说明（包含 `/help`、`/status`、`/context`、`/compact`、`/exit`、`/quit` 以及输入 `exit` / `quit` 也可退出的提示）；
  - `/status`：若提供 `status_provider` 则向标准输出输出其返回文本；`main` 提供的默认内容首行为 `版本: v<version>`，随后为 `模型: <model>`、`工作区: <workspace_root>`、`会话: <session_id>`（关闭保存时为 `会话: 临时会话`），存在压缩检查点时追加 `压缩检查点: 覆盖 <covered_message_count> 条消息`；不再在 `/status` 中输出上下文用量或实际输入 token（改由 `/context` 查询）；不显示 Claude Code 账号、API 连通性与工具状态；
  - `/context`：本地只读查询当前上下文用量分解，向标准输出输出：
    ```text
    上下文使用情况（近似估算）
    已用: ≈ <used> / <max> tokens (<percent>%)
      系统指令: ≈ <system_tokens> tokens
      工具说明: ≈ <tools_tokens> tokens
      压缩摘要: ≈ <summary_tokens> tokens（覆盖 <covered> 条消息）
      会话消息: ≈ <messages_tokens> tokens（保留 <active> 条，共 <total> 条）
    剩余: ≈ <remaining> tokens (<remaining_percent>%)
    最近实际输入: <actual> tokens
    ```
    其中 `percent` 与 `remaining_percent` 按 §3.4 的百分比规则计算；`压缩摘要` 行仅当 `covered_message_count > 0` 或 `summary_tokens > 0` 时输出；`最近实际输入` 行仅当 `actual_prompt_tokens` 非空时输出；`/context` 不调用模型、不触发摘要/压缩/裁剪、不修改历史或会话文件；Agent 不提供 `context_breakdown()` 或返回 `None` 时向错误输出流输出 `错误: 当前 Agent 不支持上下文查看` 并继续输入循环；
  - `/compact [指令]`：命令名后以空白分隔的文本作为可选压缩指令（去除首尾空白；无指令时为 `None`），调用 `Agent.compact(instructions=...)` 手动压缩当前对话并刷新用量；成功向标准输出输出 `已压缩上下文。`（不输出额外用量行），并立即调用保存回调持久化压缩检查点；Agent 不支持压缩时向错误输出流输出 `错误: 当前 Agent 不支持压缩`，压缩抛异常时输出 `错误: <消息>`，均不退出循环、不改旧检查点；`/compact` 执行期间按 Ctrl+C 时取消本次压缩，输出换行与 `已取消当前请求。`，保持旧检查点并回到输入循环；成功压缩后重置阈值警告状态；
  - `/exit` / `/quit`：同 `exit` / `quit` 退出；
  - 未知 `/xxx`：向错误输出流输出 `错误: 未知命令: <原始输入>（输入 /help 查看可用命令）`，不发送给模型；
- 输入提示符读取阶段 EOF（Ctrl+D）或 Ctrl+C 退出程序；
- 退出码为 `0`。

### 3.1.1 用户 shell mode（`!` 前缀）

- 非交互/注入输入：输入去除首尾空白后以 `!` 开头时进入用户 shell mode：去掉第一个 `!` 并去除首尾空白得到命令字符串；命令为空时向错误输出流输出 `错误: 命令不能为空` 并继续输入循环（不执行、不调用模型、不修改历史、不触发保存）；
- 交互 TTY（未注入 input/output、stdout 为 TTY 且 stdin 为 TTY）：使用轻量 raw/cbreak 行编辑器（不再依赖 GNU readline 的行编辑），维护输入模式 `prompt` / `bash`，行为对齐 Claude Code shell mode：
  - 普通提示符为 `❯ `；在空输入框输入第一个 `!` 时不写入缓冲区，而是切换为 shell mode：提示符变为 `! ` 并使用洋红色（`bashBorder` 对应 ANSI magenta/加粗）；上下分隔线同步变为洋红色；底部显示 `! shell mode` 提示；
  - shell mode 中输入普通文本（含粘贴的 `! command` 中 `!` 后的内容）进入命令缓冲区；再次输入 `!` 作为普通字符；空缓冲区时按 `Backspace`、`Esc` 或 `Ctrl+U` 返回普通 `prompt` 模式；空命令按回车不提交；提交非空命令后执行并自动回到 `prompt` 模式；
  - 行编辑器支持可打印 UTF-8 字符、Backspace/Delete、左右方向键、Home/End、`Ctrl+U`、`Ctrl+W`、`Ctrl+D`(空输入 EOF)、`Ctrl+C` 与 `Ctrl+O`；进入交互会话时设置 cbreak 并在退出/异常时恢复终端属性；输入框按终端宽度绘制分隔线并定位光标；
  - 交互输入框提示框不写入 transcript blocks；提交后清除当前提示框，用户普通输入以 `❯ <message>` 文本块写入 transcript（块末尾保留一个空行以分隔后续 block），shell 输入以 `! <command>` header 写入 shell block；
- 用户 shell mode 是用户显式发起的直接命令，不是模型工具调用：
  - 不经过模型，不弹出 `y/N` 确认，不写入模型工具调用/结果消息配对；
  - 通过 `Agent.run_user_shell(command)` 直接使用已注册 `Bash` 工具，共享同一会话 cwd、净化环境、默认超时、输出上限（默认 30000 字符，可由 `BASH_MAX_OUTPUT_LENGTH` 覆盖）、退出码语义与非沙箱边界；
  - 命令仍在非交互子进程中运行；`!` 不能指定超时或描述，按默认执行策略执行；
  - 若 Agent 不提供 `run_user_shell` / `chat_user_shell`，向错误输出流输出 `错误: 当前 Agent 不支持直接命令` 并继续输入循环；
- shell output block 展示：
  - 输出内容取模型可见结果文本（成功 `data`，空输出显示退出码解释文本或 `（无输出）`；失败 `error`；`metadata["bash"]["truncated"]`/`result.truncated` 为真时首行追加 `（结果已截断）`）；不显示耗时；
  - 第一行前缀 `  ⎿ `（失败为 `  ⎿ ✗ `，`color=True` 时红色），后续行前缀 4 个空格；
  - **当前/最新 shell block 默认展开**：显示完整模型可见输出（受 Bash 工具输出上限约束，默认 30000 字符），因此第一条 `!` 命令可直接看到全部输出行；
  - **开始执行下一条 `!` 命令时**，上一条 shell block 转为历史 block 并按 Claude Code above-the-fold 规则折叠：
    - 可用宽度 `max(终端列数 - 10, 10)`，按显示宽度对每行折行（中文宽字符按 2 列）；
    - 默认显示前 3 行；若总行数恰好为 4 行，则显示全部 4 行、不显示 footer；
    - 总行数超过 4 行时显示前 3 行，并追加 dim 样式 `    … +N lines (ctrl+o to expand)`（`N = 总行数 - 3`）；
  - `Ctrl+O` 切换 transcript 展开状态：展开时所有 shell block 显示完整保存文本且不显示折叠 footer；再次 `Ctrl+O` 恢复默认（最新 block 展开、历史 block 折叠）；切换后重绘 transcript 并重绘当前输入提示框；
  - 非交互/注入流：无交互折叠与 Ctrl+O，输出纯文本 `! <command>` 与展开的 `  ⎿ ...` 输出块（无 ANSI）；随后仍按纯文本输出来自模型自动回应的最终回复；
  - 命令失败、超时、启动失败或网关错误同样是普通结果显示，不崩溃；
- 交互 transcript 重绘：
  - 交互 TTY 维护 transcript blocks：`text` blocks（启动横幅/恢复历史、普通用户输入、模型事件与回复、斜杠命令输出、上下文提示等）与 `shell` blocks（命令与完整结果）；模型/命令输出先进入 pending 文本，下一次输入前提交为 text block；每个 block 的文本按 §3.3.1 的块间距规则保存（块之间恰好一个空行），shell block 在结果块后保留一个空行；
  - 新 shell block 开始时：先刷新 pending 文本、将旧 shell block 标记为历史，若此前有 shell block 则用 `\x1b[H\x1b[2J` 清屏并重绘所有 blocks（旧 shell 折叠、文本与空行保留），再输出新 `! <command>` header；Ctrl+O 同样清屏重绘 blocks，重绘结果必须与实时输出保持相同的块间空行与折叠状态；
  - `main` 在交互 TTY 下把启动横幅与恢复历史渲染到内存缓冲并作为 `initial_output` 传给 `run_chat`，纳入 transcript blocks；启动横幅后仍保留两个空行；非交互路径保持直接输出；
- 命令完成并展示后，自动调用 `Agent.chat_user_shell(command, result, on_event=renderer.on_event)` 触发一次模型响应：
  - 模型上下文包含 shell 上下文用户消息（标签格式见 `spec_session_context_contract.md`）；
  - 渲染模型事件/最终回复与普通模型回合相同，`renderer.start_turn()` 在展示 shell 结果块之后、模型请求之前调用；
  - 正常结束或模型错误时执行每轮保存；模型系统级错误回滚该轮模型新增消息但保留 shell 上下文消息，保存回滚后的状态；
  - 模型请求/工具调用期间 `Ctrl+C` 取消按现有规则输出 `已取消当前请求。` 并保存；shell 命令执行期间 `Ctrl+C` 由命令执行单元终止进程组，交互终端输出 `已取消当前请求。` / 非交互输出换行与 `已取消当前请求。`，不追加历史、不调用模型、不保存；
- `!` shell 命令与输出作为会话历史一部分保存与恢复；恢复/继续/分叉时的历史回放规则见 §3.5。

### 3.2 终端确认器

`helloagent/cli/terminal_approver.py` 提供 `TerminalApprover`，实现 `Approver` 接口：

- 构造可注入 `input_fn` 与输出流 `output`，默认使用当前 `input` 与 `sys.stdout`，便于测试；
- `approve(request)` 输出确认提示，包含：
  - 工具名：`将执行: <tool_name>`；
  - 操作摘要：`操作: <summary>`；
  - 对 `Bash` 请求：输出 `命令:`，随后按完整命令原文逐行输出 `  <命令行>`（保留换行与空行，命令为空时输出 `  （空）`）；**不得截断、省略或改写命令**；`target_path` 与 `preview` 不输出；
  - 对非 `Bash` 请求：`target_path` 非空时输出 `目标: <target_path>`；`request.preview` 非空时输出 `预览:`，随后按行输出 `  <预览行>`（每行前加两个空格）；
  - 询问行：`允许执行？[y/N]（拒绝可输入 n <原因>） `（默认拒绝；输出流满足 TTY、未设置 `NO_COLOR` 且 `TERM` 不是 `dumb` 时可使用 ANSI 样式，否则纯文本）；不提供“不再询问/以后都允许”选项；
- `Bash` 确认提示只展示操作摘要与完整命令；工作目录由命令执行单元维护，不在确认请求中伪造或改写；确认不是安全检查也不是沙箱；
- 读取一行回答并去除首尾空白、忽略大小写：
  - 回答为 `y` 或 `yes` 时返回允许；
  - 回答为 `n`、`no`，或在 `n`/`no` 后以空格/`:`/`：` 跟随文本时返回拒绝（`reason="用户拒绝执行"`，跟随文本作为 `feedback`，去除首尾空白并截断到最多 200 字符；无跟随文本时 `feedback=""`）；
  - 其他回答、空回答、读取到 EOF 或 Ctrl+C 均返回拒绝（`reason="用户拒绝执行"` 或 `"用户中止确认"`，`feedback=""`）；
- 输入结束或中断时不抛出未处理异常；每次调用独立询问，不缓存之前的允许结果；恢复会话后仍逐次确认；
- 确认器只展示请求与返回决定，不判断哪些工具需要确认，不执行工具，不写历史或会话文件。

### 3.3 过程渲染、Markdown 与终端降级

`run_chat` 创建 `helloagent/cli/renderer.py` 的 `TerminalRenderer`，在调用 Agent 时把 `renderer.on_event` 作为 `on_event` 回调传入；`helloagent/cli/markdown.py` 提供增量 Markdown 渲染。渲染器只消费事件与最终回复，不修改 Agent 历史、不参与确认与回滚。

#### 3.3.1 交互模式与降级

- `interactive = (input_fn is None and output is None and is_tty(out))`；只有默认交互终端且输出为 TTY（且 `TERM != "dumb"`）时启用事件渲染、过程块、Markdown 排版；`color = interactive and supports_color(out)`（`NO_COLOR` 存在时不启用 ANSI 颜色）；
- `interactive=False`（重定向、管道、测试注入输入函数/输出流、`TERM=dumb` 等）时：
  - 忽略所有过程事件，不输出模型状态、工具块、差异、截断提示、Markdown 排版或 ANSI 控制符；
  - 正常回复仍按原方式输出：`response.text` 非空时原样写入并追加一个空行（`text + "\n\n"`），空回复不输出额外内容；
- `interactive=True` 且 `color=False`（`NO_COLOR`）：不输出 ANSI 颜色/样式码（仍保留终端光标定位所需的必要控制序列），保留可读的过程文本、差异行与 Markdown 结构转换；
- **交互 transcript block 间距（对齐 Claude Code 2.1.289）**：交互终端中每个顶层 block 之前（除输出中的首个 block 外）恰好保留一个空行，block 内各行相邻；顶层 block 包括：
  - 用户输入 `❯ <message>`；
  - shell block：`! <command>` 与紧随的 `  ⎿ ...` 结果/详情行作为一个 block，结果块后保留空行；
  - 模型处理摘要状态行 `  Thought for <duration> (ctrl+o to expand)`；
  - 助手正文 `● ...`（流式 Markdown 作为同一 block，正文内部空行保留）；
  - 工具调用 block：`● <name>(<args>)` 与紧随的 `  ⎿ ...` 结果/详情/diff 行作为一个 block；
  - 回合结束状态行 `✻ <Verb> for <duration> · done <time>`；
  - 恢复历史回放中的上述 block；
  - 斜杠命令输出、上下文提示与取消提示等提示 block；
  连续 shell block、连续工具调用 block 之间同样保留一个空行；输出的最后状态/提示之后与下方提示框上分隔线之间保留一个空行；启动横幅后仍保留两个空行；不得在 block 内或开头产生多余空行（除用户可见内容自身的空行外）；非交互/注入流不应用此块间距，保持纯文本输出；
- 渲染/事件回调异常不影响 Agent 执行、历史、保存与最终回复：Agent 负责隔离 `on_event` 异常；渲染器自身按纯文本降级路径仍能显示最终回复。

#### 3.3.2 模型请求与文本增量

交互终端中按事件顺序输出：

- `ModelRequestStarted`：记录本轮模型请求开始时间；不向 transcript 写入持久等待行。在 live TTY（out 提供 transcript UI 通道）中，于当前输出行显示仅临时可见的 Claude Code 风格工作状态 `✻ <PresentParticiple>…`（dim 样式，不写入 transcript blocks、不进入历史/会话）；开始输出正文、工具块或处理摘要、模型完成、取消或错误时清除该临时行；非 live 交互路径不输出该临时行；
- `TextDelta`：把文字片段交给增量 Markdown 渲染器，按到达顺序输出已完成的行；不显示模型内部思考内容；助手正文第一次产生可见渲染结果时，先输出 Claude Code 风格模型处理摘要行（若本轮尚未输出）：
  ```text
    Thought for <duration> (ctrl+o to expand)
  ```
  该行使用 dim 样式（支持颜色时可叠加 italic），`<duration>` 为从本轮模型请求开始到首次可见输出的耗时（按 Claude Code duration 格式格式化为整数秒，最小 `1s`，如 `1s`、`1m 2s`）；该行只表示处理耗时，不包含模型内部思考内容；随后在首行前加 `● ` 前缀（支持颜色时着色）；摘要行与后续 block 之间保留一个空行；
- `ModelRequestFinished`：刷新 Markdown 渲染器未完成的行/表格（同样遵守首次可见输出的 `● ` 前缀）；若本轮尚未输出可见正文（包括无正文但有工具调用的轮次），则在此输出上述 `  Thought for <duration> (ctrl+o to expand)` 摘要行；不再输出旧 `✻ 模型响应 (...)` 行；
- 若最终回复没有任何文本增量（例如模型后端不支持流式或测试替身直接返回完整回复），在 `finish_turn` 时把 `response.text` 送入同一 Markdown 渲染器兜底输出并加 `● ` 前缀；已经通过文本增量输出过文本时不得重复输出最终回复；兜底正文同样位于处理摘要行之后、回合结束状态行之前；
- 回合结束状态行（每个成功回合一次，只在交互终端）：`finish_turn` 在正文/工具块之后输出一行 dim 样式
  ```text
  ✻ <Verb> for <duration> · done <time>
  ```
  其中 `<Verb>` 按轮次从 Claude Code 动词集合 `Sautéed`、`Baked`、`Brewed`、`Churned`、`Cogitated`、`Cooked`、`Crunched`、`Worked` 中确定性循环选择（首轮为 `Sautéed`）；`<duration>` 为本回合从 `start_turn` 到 `finish_turn` 的耗时，使用 Claude Code duration 格式（不足 1 秒显示 `0s`，否则向下取整秒；超过 1 分钟使用 `<m>m <s>s` 等复合格式）；`<time>` 为本地时间 12 小时制 `h:mm AM/PM`（小时不补零）；状态行前后各保留一个空行；
- 每个模型轮次各输出一次处理摘要；模型失败或取消时不输出回合结束状态行；没有发生任何模型请求的回合不输出处理摘要或回合结束状态行。

Markdown 渲染（增量或兜底）支持以下子集：

- 标题：行首 `#`~`######` 与一个空格，去掉标记并加粗/着色；
- 粗体：`**文字**`，去掉标记并使用粗体（不处理代码块内文字）；
- 行内代码：反引号包裹内容，去掉反引号并着色；
- 代码块：` ``` ` 围栏之间的行按代码样式输出，去掉围栏行；
- 列表：无序列表 `- `/`* `/`+ ` 转为 `• ` 并保留缩进；有序列表保留编号；
- 表格：Markdown 管道表格渲染为盒式表格（`┌┬┐`、`├┼┤`、`└┴┘` 与 `│` 边框），按显示宽度对齐并支持中文等宽字符；
- 其它 Markdown 标记不要求转换，按原文输出；行内样式在表格单元格与列表项中同样生效；表格在流式输入中可缓冲到块结束再输出；
- `interactive=False` 时不做 Markdown 转换，保持原始纯文本输出。

#### 3.3.3 工具调用与结果

交互终端中按事件顺序输出，工具头在确认之前出现（因此随后是终端确认提示），结果在确认与执行之后出现：

- `ToolCallStarted`：
  - 保证从新行开始，并在顶层 block 边界保留一个空行，输出 `● <name>(<args_summary>)`；
  - 对 `Bash`：`args_summary` 优先取 `description` 去除首尾空白并折叠换行/连续空白为单个空格；若为空则取 `command` 折叠空白后的文本；结果超过 160 字符时截断到 159 字符并追加 `…`；无 `command`/`description` 时输出 `Bash()`；不把 `command` 以 `command="..."` 的 JSON 参数形式显示；
  - 对其他工具：`args_summary` 按参数插入顺序格式化为 `key=value` 并以 `, ` 连接；字符串值使用 JSON 字符串表示（转义换行），其他值使用紧凑 JSON 或 `str`；
  - 单个值文本超过 60 字符时截断到 59 字符并追加 `…`；完整参数摘要超过 160 字符时截断到 159 字符并追加 `…`；无参数时输出 `name()`；
  - 不打印模型内部思考或完整大文件内容；
- `ToolCallFinished`：
  - 紧接 `ToolCallStarted` 的同一 block 输出（不插入空行），保证从新行开始，第一行以 `  ⎿ ` 开头；后续 block（下一次工具调用、模型请求摘要、回合结束状态）前保留一个空行；
  - 成功：`  ⎿ <summary> (<duration:.2f>s)`；
  - 失败（含被拒绝）：`  ⎿ ✗ <error> (<duration:.2f>s)`；拒绝状态的错误文本包含 `用户拒绝执行`（如有反馈则包含反馈）；使用事件中的实际耗时（被拒绝为 `0.00s`）；
  - 摘要生成规则：
    - `Write` / `Edit` 成功：使用结果 `metadata["diff"]`（缺失时从工具参数推导）比较 `before` 与 `after`：
      - `Write` 且 `before is None` → `已创建 <path> (+<added> -<removed>, <duration:.2f>s)`；
      - `Write` 且 `before is not None` → `已更新 <path> (+<added> -<removed>, <duration:.2f>s)`；
      - `Edit` → `已修改 <path> (+<added> -<removed>, <duration:.2f>s)`；
      - 详情输出发生变化的行：删除行以 `    - ` 开头，新增行以 `    + ` 开头；差异行超过 12 行时只输出前 12 行，再输出 `    … +<remaining> lines`；
      - 失败或被拒绝时不输出差异；
    - `Bash` 成功：读取 `metadata["bash"]`（缺失时视为空字典）：
      - 若 `result.data` 为非空字符串且不是 `(Bash completed with no output)`：取清洗后的文本行；摘要为第一行（超过 160 字符截断到 159 字符并追加 `…`），其余行作为详情（最多前 5 行，超过时追加 `    … +<remaining> lines`）；
      - 若 `result.data` 为 `(Bash completed with no output)` 或空：若 `return_code_interpretation` 非空则摘要使用该解释文本，否则摘要为 `（无输出）`；无详情；
      - 若 `metadata["bash"]["truncated"]` 或 `result.truncated` 为真：摘要末尾追加 `（结果已截断）`；
      - 若 `result.data` 不是字符串：按其他工具未知形状处理；
    - `Bash` 失败（含超时、非零退出码、启动失败、拒绝）：错误文本可能包含多行；摘要为第一行（可截断到 160 字符并追加 `…`；`Exit code <N>` / `Command timed out after ...` / `用户拒绝执行...` 等保留），其余行作为详情（最多前 5 行，超过时追加 `    … +<remaining> lines`）；`metadata["bash"]["truncated"]` 为真时摘要末尾追加 `（结果已截断）`；不输出命令差异；
    - `Read` 成功：`已读取 <path>（第 <start>-<end> 行，共 <total> 行）`（`path` 取结果中的工作区相对路径；`has_more=True` 时追加 `，还有更多`）；
    - `Grep` 成功：按 `mode` 生成摘要：`files_with_matches` / `count` 为 `匹配 <num_files> 个文件`（`truncated=True` 时追加 `（结果已截断）`），`content` 为 `找到 <num_matches> 处匹配`（`truncated=True` 时追加 `（结果已截断）`）；详情取 `content` / `filenames` 的前 5 行，超过时追加 `    … +<remaining> lines`；
    - `Glob` 成功：摘要 `共 <len(filenames)> 个文件`（`truncated=True` 时追加 `（结果已截断）`），详情每个文件名一行，最多前 5 行，超过时追加 `    … +<remaining> lines`；
    - 其他工具或未知形状：将结果数据转为紧凑单行 JSON/字符串，超过 160 字符时截断并追加 `…`；
    - 若 `result.truncated=True`，在摘要末尾追加 `（结果已截断）`；
  - 详情行统一缩进 4 个空格；输出所有结果后刷新输出流；
- 颜色（仅在 `color=True` 时）：模型处理摘要行与回合结束状态行使用 dim 样式（处理摘要行可叠加 italic），live TTY 临时工作状态使用 dim 样式；工具头、成功/失败与差异增删行可使用 ANSI 样式区分（如失败红色、增行绿色、删行红色、工具头加粗）；纯文本内容与 `color=False` 时一致。

### 3.4 回复、错误与每轮保存

- 调用 `agent.chat(message, on_event=renderer.on_event)`；调用前先 `renderer.start_turn()`；
- 若调用被 Ctrl+C 中断（`KeyboardInterrupt`），Agent 已回滚本轮新增消息：先调用 `renderer.abort_turn()` 刷新/收尾当前显示；交互终端随后输出 `已取消当前请求。`；非交互模式保持原输出（换行 + `已取消当前请求。`）；按每轮保存时机调用保存回调持久化回滚后的状态，然后继续下一轮输入，不退出程序；不打印 `错误: ...`；
- 正常返回时：调用 `renderer.finish_turn(response.text)` 完成 Markdown 刷新、兜底输出、交互终端的回合结束状态行（`✻ <Verb> for <duration> · done <time>`）与末尾空行；非交互模式下效果与旧行为一致（回复文本非空时输出原文并追加空行）；空回复在非交互模式下不输出额外空行；交互终端中成功回合（发生过模型请求时）结束后与下一提示框前保留一个空行；
- 捕获以下异常时，先调用 `renderer.abort_turn()` 刷新部分输出并收尾当前显示行，再向标准错误输出 `错误: <消息>`，然后继续下一轮输入，不退出程序：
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
- 工具调用过程与最终回复分开渲染，不写入完整历史或会话文件；使用者在确认提示中的拒绝不是程序错误，不打印错误堆栈；
- **上下文阈值与压缩提示**：正常回答与错误路径不再输出 `上下文: ≈ ...` 原始用量行；每次 Agent 调用结束后，若 Agent 提供 `context_usage()` 且结果非空：
  - `fallback=True` 时向标准输出写出一行 `摘要失败，已按组裁剪。`；
  - 否则 `compacted=True` 时向标准输出写出一行 `上下文已自动整理。`；
  - 估算用量达到阈值的 80% 及以上（`used_tokens * 100 >= max_tokens * 80`）且当前尚未处于阈值警告状态时，输出警告行：
    `⚠ 上下文已使用 <percent>%；可输入 /compact 手动压缩，接近上限时会自动整理上下文。`
    其中 `<percent>` 按 `(used_tokens * 200 + max_tokens) // (2 * max_tokens)` 四舍五入到整数；用量回落至 80% 以下或 `/compact` 成功后重置警告状态，避免每轮重复刷屏；
  - 未达到阈值且未发生压缩/兜底时不输出任何上下文行；
  - `<used_tokens>`/`<max_tokens>` 仅在 `/context` 中输出（千分位格式）；
  - 警告/压缩提示在输出流满足 TTY、未设置 `NO_COLOR` 且 `TERM` 不是 `dumb` 时使用 ANSI 样式，纯文本内容不变；
  - 尚未产生上下文用量时不输出；用量为近似 token 估算值；
- 确认提示输出到与普通输出相同的输出流（默认标准输出），与最终回复区分。

### 3.5 恢复会话历史回放

继续、按 ID 恢复、从列表选择恢复或分叉已有会话时，CLI 在启动信息之后、提示符之前，把 `SessionData.messages` 按与正常运行期间一致的展示格式只读回放到标准输出，使恢复后的界面与未中断的对话一致。回放不增加标题、角色标签或压缩摘要，不修改 `messages` / `compaction`、不重新执行历史工具调用、不恢复历史授权。

- 触发条件：`session_data.messages` 非空；默认新建空会话与 `--no-session-persistence` 无历史时不输出历史；即使存在压缩检查点，也回放完整会话消息，摘要只属于模型上下文视图，不在终端历史中显示；
- 交互终端（标准输出是 TTY）通过 `TerminalRenderer.render_history(messages, prompt=...)` 渲染，规则与实时展示一致：
  - `user` 消息：普通用户消息以提示符 `❯ ` 前缀输出一行（颜色规则与输入提示符一致）；若内容符合 shell 上下文格式（`<bash-input>...</bash-input>` 加 `<bash-stdout>/<bash-stderr>`），则回放为 `! <command>` 头与只读 Bash 结果块（`  ⎿` 摘要/详情/失败/截断，无耗时、不重新执行、不伪造退出码解释）；
  - `assistant` 正文：使用同一 Markdown 渲染器渲染（标题、粗体、行内代码、代码块、列表、盒式表格），首次可见正文前加 `● ` 前缀；`content` 为空或仅空白时跳过正文；
  - `assistant` 的 `tool_calls`：逐个解析工具名与参数 JSON，输出 `● <name>(<args>)` 头（`Bash` 使用与实时相同的描述/命令摘要规则，不使用 `command=...` 参数形式）；随后按 `tool_call_id` 查找紧随的 `tool` 结果消息，按其中序列化的结果内容（成功 JSON/文本或 `错误: ...`，含 `...[已截断]` 标记）调用与实时相同的摘要/差异/截断规则输出 `  ⎿ ...`；`Bash` 历史结果没有运行时 `metadata["bash"]`，按保存的文本内容解析输出摘要与详情（无耗时、不伪造解释信息）；
  - 历史结果没有持久化的耗时/确认记录，因此回放不显示 `(0.xxs)` 耗时（不伪造）；`Write` 无展示元数据时以 `已写入` 展示参数 `content` 的差异，`Edit` 可从参数 `old_string`/`new_string` 重建差异；失败结果按 `✗` 展示错误文本；
  - 回放不输出模型请求等待/处理摘要/回合结束状态；运行期事件、耗时与颜色不写入会话文件，也不在回放中伪造；
  - 历史回放遵循 §3.3.1 的顶层 block 间距：用户提示块、shell block、助手正文块与工具调用块之间各保留一个空行；连续工具调用块之间保留空行；回放结束后保留一个空行再接提示符；
- 非 TTY 或注入输出流时保持纯文本回放：沿用 `helloagent/cli/transcript.py` 的 `render_session_transcript(messages, *, prompt="› ") -> str`，只输出用户消息与最终助手正文，不输出工具过程/Markdown 排版/ANSI；普通 user 消息保持 `› <content>`，shell 上下文消息输出可读的 `! <command>` 与已保存输出/错误文本（不输出 XML 标签）；
- 按原始消息顺序输出，回放结束后直接接正常输入提示符，不添加分隔标题或“历史结束”标记；不包含系统指令、访问密钥或确认结果；
- 回放只读：不重新执行历史工具调用、不恢复授权、不修改输入消息、压缩检查点或会话文件；
- 测试通过标准输出捕获、FakeTTY 或直接调用渲染函数验证；交互回放验证 Markdown/工具块/前缀与无耗时，非交互回放保持纯文本。

### 3.6 可测试接口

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
    initial_output: str = "",
) -> int: ...


def main(argv: Sequence[str] | None = None) -> int: ...
```

- `run_chat` 传入 `None` 时使用当前的 `input`、`sys.stdout`、`sys.stderr`；
- `run_chat` 根据输入/输出是否被注入和输出流是否为 TTY 创建 `TerminalRenderer`；调用 Agent 时传入 `on_event=renderer.on_event`；渲染器不得修改 Agent 返回的历史或错误语义；`TerminalRenderer.render_history(messages, *, prompt)` 供交互式恢复历史回放只读使用；
- `save_session` 为可选的保存回调：接收 `agent.conversation_messages()` 返回的消息列表与 `agent.conversation_compaction()` 返回的压缩检查点；回调抛出 `SessionError` 时由 `run_chat` 输出 `会话保存错误: ...` 并继续；
- `status_provider` 为可选状态文本提供者，供 `/status` 使用；默认实现首行输出 `版本: v<version>`，并继续提供模型/工作区/会话/压缩检查点信息；
- `initial_output` 为可选初始渲染文本（启动横幅与恢复历史），由 `main` 在交互 TTY 下捕获后传入并写入 transcript blocks；缺省为空字符串；非交互调用方保持直接输出；
- `helloagent/cli/renderer.py` 的 `TerminalRenderer` 与 `helloagent/cli/markdown.py` 的流式 Markdown 渲染器应可独立测试；测试使用假输出流与显式 `interactive`/`color` 开关验证输出、截断、差异、Markdown、`NO_COLOR` 与非交互降级，不依赖真实终端或真实模型；
- `main` 解析命令行参数、加载配置、选择并加载会话（含压缩检查点）、构建确认器与 Agent，然后调用 `run_chat`；
- `helloagent/__main__.py` 调用 `main()` 并将返回值作为进程退出码。

## 4. 不包含（相对 Claude Code 2.1.289 的显式差异）

- `--print`/`-p`、`--output-format`、`--input-format`、`--model`、`--settings`、`--add-dir`、`--allowedTools`/`--disallowedTools`、`--permission-mode`、`--agents`、`--mcp-config`、`--plugin-dir`、`--name`、`--worktree` 等 Claude Code 启动参数；`--no-session-persistence` 允许在交互模式使用（Claude Code 仅 `--print`）；不提供 `--session NAME` 自定义命名会话；
- 会话搜索（除 `--resume <搜索词>` 的行式过滤外）、删除、重命名、云同步、非交互会话管理，以及 Claude Code 全屏会话选择器/快捷键；
- 多行编辑、自定义补全、语法高亮、完整 TUI、固定底部输入区、状态栏/插件 HUD、IDE/Remote/Cloud/账号登录；
- 除 `/help`、`/status`、`/context`、`/compact`、`/exit`、`/quit` 外的斜杠命令（`/clear`、`/init`、`/memory`、`/model`、`/config`、`/permissions` 等按后续主题纳入）；不接受 `!` 命令中的超时/描述参数、后台转交或交互式 TTY 命令；
- `/status` 的账号/API 连通性/工具状态与 `/context` 的彩色网格/`all` 面板；模型内部思考/推理内容展示、按键展开完整工具输出（交互状态行 `  Thought for <duration> (ctrl+o to expand)` 仅作为 Claude Code 风格耗时摘要占位，不包含可展开的思考正文）；
- 会话级授权、`Yes, and don't ask again` 或“以后都允许”选项（权限规则与“不再询问”属于后续权限主题）；
- 后台任务、`run_in_background`、命令沙箱/`dangerouslyDisableSandbox`、命令白名单、交互式 TTY 命令、内置网络访问工具、文件删除工具；
- 项目记忆文件注入（`CLAUDE.md`/`AGENTS.md`）、设置文件层级、会话内搜索/摘要编辑与交互式 transcript viewer；恢复会话按 §3.5 只读回放历史（交互终端含只读工具块，非 TTY 为纯文本），不展示运行期过程、耗时或压缩摘要；
