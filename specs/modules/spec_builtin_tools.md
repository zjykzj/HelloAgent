# Module Spec: 内置工具契约（工作区文件工具、Bash 与 count_words）

> **Version:** v5.0 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准：** 本地 Claude Code CLI 2.1.289（`claude --version`；工具输入 schema 以包内 `sdk-tools.d.ts` 为准，行为与描述由包内实现/二进制字符串核对）。
> **显式差异：** 文件工具只支持工作区内的 UTF-8 文本与常规文件；不支持图片/PDF/Jupyter notebook 读取、目录外访问或额外目录授权、权限规则/权限模式、`NotebookEdit`、删除工具；`Grep` 使用 Python 正则表达式而非 ripgrep 二进制，不解析 `.gitignore`（仅跳过 `.git` 目录）；`count_words` 是 HelloAgent 的教学扩展工具，不属于 Claude Code 工具集；`Bash` 的显式差异见 `spec_command_execution.md`。

## 1. 范围

当前版本内置工具位于 `tools/`，包括与 Claude Code 对齐的工作区文件工具、`Bash` 命令执行工具与保留的纯计算工具：

| 工具 | 用途 | `requires_approval` |
|---|---|---|
| `Glob` | 按 glob 模式查找工作区内的文件路径 | `False` |
| `Grep` | 在工作区文件内容中按正则表达式搜索 | `False` |
| `Read` | 按行范围读取工作区文本文件，返回带行号的内容 | `False` |
| `Write` | 在工作区内创建或覆盖文件 | `True` |
| `Edit` | 按精确原文替换工作区文件中的文本 | `True` |
| `Bash` | 通过系统 shell 非交互执行本地命令（参数与行为见 `spec_command_execution.md`） | `True` |
| `count_words` | 统计给定文本中的单词数量 | `False` |

通用约定：

- 文件工具不执行系统命令、不访问网络、不删除文件；`Bash` 工具的完整行为、工作目录持久化、超时、输出限制、退出码语义与安全边界见 `specs/modules/spec_command_execution.md`；
- 所有失败（参数缺失、类型不符、路径越界、文件错误、命令参数错误等）以 `ToolResult.failure(...)` 返回，不抛异常；命令非零退出码与超时同样以 `ToolResult.failure(...)` 返回；
- 工具结果过长时由工具网关按 `specs/interfaces/spec_tool_contract.md` 统一截断并标记；`Bash` 自身先按 `spec_command_execution.md` 的输出上限截断并标记；
- 工具函数不 import `helloagent/`，可独立调用与测试；
- 文件工具在启动注册时共享一个内存中的文件读取状态跟踪器（`FileSnapshotTracker`）：`Read` 成功后记录目标文件完整内容的哈希；`Write`/`Edit` 修改已存在文件前检查必须先读取且文件内容未在读取后被外部修改；状态不写入会话文件，不跨进程/重启保留；
- `count_words` 在 `tools/__init__.py` 中显式 import，导入即注册；
- 工作区文件工具由 `tools/workspace_tools.py` 的 `register_workspace_tools(workspace_root)` 在启动时注册；文件工具创建时绑定固定工作区根目录，不接受模型在参数中指定根目录；
- 命令执行工具由 `tools/command_tools.py` 的 `register_command_tools(workspace_root, ...)` 在启动时注册；其 `Bash` 工具绑定固定工作区根目录的初始 cwd、净化后的命令环境与执行策略，不接受模型传入工作目录；模型 `Bash` 工具调用需要确认，用户 `!` shell mode 直接调用同一已注册 `Bash` 工具但由交互入口显式发起，不经过确认、共享同一执行器与 cwd；
- 路径解析与边界校验由 `tools/paths.py` 完成，所有文件工具在每次访问前调用；`Write`、`Edit` 与 `Bash` 的 `ToolSpec.requires_approval=True`，由 Agent 核心负责确认，工具自身不询问用户；文件工具的路径边界不适用于 `Bash` 命令。

## 2. 工作区路径边界

`resolve_workspace_path(workspace_root, requested_path, *, require_absolute=False) -> Path`：

- `requested_path` 必须是非空字符串，否则返回参数错误（工具返回 `参数错误: <参数名> 必须是非空字符串`）；
- `Read`/`Write`/`Edit` 的 `file_path` 必须是绝对路径（对齐 Claude Code 工具说明）；不是绝对路径时返回 `参数错误: file_path 必须是绝对路径`；
- `Glob`/`Grep` 的 `path` 可省略或提供绝对路径/工作区相对路径；相对路径相对于工作区根目录组合；
- 绝对路径允许但最终必须在工作区内；解析 `.`、`..` 与符号链接得到真实路径后，按路径层级判断是否位于工作区根目录内（不能只比较字符串前缀）；
- 越界时抛出 `WorkspacePathError`，工具捕获后返回 `ToolResult.failure("路径超出工作区: <requested_path>")`；
- 目标不存在时也要解析已存在的父级路径与符号链接后再判断边界；
- 路径校验失败不读取、不创建、不修改任何文件；
- 使用者确认不能绕过路径校验。

## 3. 文件工具

### 3.1 Glob

参数（对齐 Claude Code `GlobInput`）：

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| pattern | str | 是 | — | 要匹配的 glob 模式；支持 `*`、`?`、`**`、`[...]` 与 `{a,b}` 等常用语法 |
| path | str | 否 | 工作区根目录 | 搜索目录；绝对路径或工作区相对路径，解析后必须位于工作区内 |

行为：

- `pattern` 必须是非空字符串，否则返回 `参数错误: pattern 必须是非空字符串`；`path` 如提供必须是字符串；
- 解析并检查 `path`；不存在返回 `ToolResult.failure("搜索失败: 路径不存在: <path>")`；不是目录返回 `"搜索失败: 不是目录: <path>"`；越界返回 `"路径超出工作区: <path>"`；
- 在搜索目录内递归查找匹配 `pattern` 的常规文件（不返回目录）；不跟随指向工作区外或失效的符号链接；
- 结果按修改时间降序排列（最新在前），修改时间相同按绝对路径升序；最多返回 100 条，超过时 `truncated=True`；
- 成功返回 `data={"filenames": [str], "truncated": bool}`：
  - `filenames` 为匹配文件的绝对路径 POSIX 字符串列表；
  - 搜索目录读取失败返回 `"搜索失败: <原因>"`。

### 3.2 Read

参数（对齐 Claude Code `FileReadInput`；不支持 `pages`/PDF、图片与 notebook）：

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| file_path | str | 是 | — | 待读取文件的绝对路径 |
| offset | int | 否 | `1` | 起始行号（从 1 开始，正整数） |
| limit | int | 否 | `2000` | 最多读取的行数（正整数） |

行为：

- `file_path` 必须是绝对路径且位于工作区内；`offset`、`limit` 必须是正整数（布尔值不算整数），否则返回 `参数错误:`；
- 文件不存在返回 `"读取失败: 路径不存在: <file_path>"`；不是文件返回 `"读取失败: 不是文件: <path>"`；不是 UTF-8 文本返回 `"读取失败: 文件不是 UTF-8 文本"`；文件为空返回 `"读取失败: 文件为空: <path>"`；读取失败返回 `"读取失败: <原因>"`（路径越界保持 `"路径超出工作区:"`）；
- `offset` 超过文件总行数时返回 `"读取失败: 起始行超出文件范围（共 <N> 行）"`；
- 读取第 `offset` 行到第 `min(offset + limit - 1, total_lines)` 行，按 `cat -n` 风格输出：每行格式为 `<行号>\t<该行原文>`，行号从 `offset` 开始，多行以 `"\n"` 连接（保留行内前导空白，不包含行号前缀之外的内容修改）；
- 成功返回 `data={"file_path": str, "path": str, "content": str, "start_line": int, "end_line": int, "num_lines": int, "total_lines": int, "has_more": bool}`：
  - `file_path` 为解析后的绝对路径字符串；`path` 为相对工作区的 POSIX 路径；
  - `content` 为上述带行号文本；`start_line`/`end_line` 为实际读取起止行号；`num_lines` 为读取行数；`total_lines` 为文件总行数；`has_more` 表示 `end_line < total_lines`；
- 成功读取后把完整文件内容的哈希记录到共享 `FileSnapshotTracker`；结果总长度仍受网关 `MAX_RESULT_CHARS` 截断约束。

### 3.3 Grep

参数（对齐 Claude Code `GrepInput`）：

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| pattern | str | 是 | — | 正则表达式搜索模式；非空字符串 |
| path | str | 否 | 工作区根目录 | 搜索的文件或目录；绝对路径或工作区相对路径，解析后必须位于工作区内 |
| glob | str | 否 | 无 | 按路径 glob 过滤文件（例如 `*.py`、`src/**/*.ts`） |
| output_mode | str | 否 | `"files_with_matches"` | `"content"`（匹配行）、`"files_with_matches"`（仅文件路径）、`"count"`（每文件匹配数） |
| -B | int | 否 | 无 | 每条匹配前显示的上下文行数；仅 `content` 模式有效，非 `content` 模式忽略 |
| -A | int | 否 | 无 | 每条匹配后显示的上下文行数；仅 `content` 模式有效，非 `content` 模式忽略 |
| -C | int | 否 | 无 | `context` 的别名，表示匹配前后各显示的上下文行数；仅 `content` 模式有效 |
| context | int | 否 | 无 | 匹配前后各显示的上下文行数；仅 `content` 模式有效 |
| -n | bool | 否 | `True` | 是否在 `content` 模式中显示行号；仅 `content` 模式有效 |
| -i | bool | 否 | `False` | 是否忽略大小写 |
| -o | bool | 否 | `False` | `content` 模式中只显示匹配到的非空文本，每个匹配一行；仅 `content` 模式有效 |
| type | str | 否 | 无 | 按文件类型过滤（如 `py`、`js`、`ts`、`go`、`rs`、`md`、`json` 等常见类型） |
| head_limit | int | 否 | `250` | 最多返回的输出条目数；`0` 表示不限制 |
| offset | int | 否 | `0` | 在应用 `head_limit` 前跳过的条目数 |
| multiline | bool | 否 | `False` | 是否允许正则跨行匹配 |

行为：

- 参数类型/取值非法返回 `参数错误:`；`output_mode` 不属于上述三个值、`type` 不被支持或正则表达式非法（`参数错误: 无效的正则表达式: <原因>`）返回参数错误；`head_limit` 必须是非负整数，`offset` 必须是非负整数，上下文行数必须是非负整数（布尔值不算整数）；
- 解析并检查 `path`；越界返回 `"路径超出工作区:"`；不存在返回 `"搜索失败: 路径不存在: <path>"`；既不是文件也不是目录返回 `"搜索失败: 路径不是文件或目录: <path>"`；
- 搜索范围为指定文件，或递归遍历指定目录内的常规文件；跳过 `.git` 目录、指向工作区外或失效的符号链接、无法读取或不是 UTF-8 文本的文件；提供 `glob` 时按工作区相对 POSIX 路径匹配（`*.py` 可匹配任意目录下 `.py` 文件）；提供 `type` 时按扩展名映射过滤（至少覆盖 `py`、`js`、`ts`、`tsx`、`jsx`、`json`、`md`、`txt`、`yaml`/`yml`、`toml`、`go`、`rs`、`java`、`c`、`cpp`、`h`、`hpp`、`rb`、`php`、`sh`/`bash`、`html`、`css`、`scss`、`xml`、`sql`；未知类型返回参数错误）；
- 匹配使用 Python `re` 正则语义；`-i` 启用忽略大小写；`multiline=False` 时逐行匹配，`multiline=True` 时允许模式跨行匹配（`.` 可匹配换行）；
- `offset` 与 `head_limit` 作用于结果条目（文件条目、输出行或计数条目），`head_limit=0` 不限制；结果按绝对路径升序、同文件内按行号升序排列；`truncated=True` 表示存在因 `head_limit` 未输出的条目；
- 成功返回 `data={"mode": str, "filenames": [str], "num_files": int, "content": str | None, "num_lines": int | None, "num_matches": int | None, "truncated": bool}`：
  - 三种模式都返回 `filenames`（相关文件的绝对路径 POSIX 字符串列表）、`num_files` 与 `truncated`；
  - `files_with_matches`：`filenames` 为有匹配的文件路径（应用 `offset`/`head_limit`），`content=None`、`num_lines=None`、`num_matches=None`；
  - `content`：`content` 为输出行文本，匹配行格式 `<绝对路径>:<行号>:<文本>`（`-n=False` 时省略行号与紧随分隔符），上下文行格式 `<绝对路径>-<行号>-<文本>`；`-o=True` 时只输出匹配到的非空子串（每条匹配一行，带路径与行号前缀）；`num_lines` 为输出行数；`num_matches` 为限制前匹配总数；上下文行按 `-B`/`-A`/`-C`/`context` 展开并去重；
  - `count`：`filenames` 为有匹配的文件路径，`content` 为每文件一行 `<绝对路径>:<匹配数>`，`num_lines` 为计数条目数，`num_matches` 为所有匹配总数；
- 结果总长度仍受网关 `MAX_RESULT_CHARS` 截断约束。

### 3.4 Write

参数（对齐 Claude Code `FileWriteInput`）：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| file_path | str | 是 | 工作区内的目标文件绝对路径 |
| content | str | 是 | 要写入的完整文本 |

行为：

- `ToolSpec.requires_approval=True`；Agent 核心在调用前取得确认；
- `file_path` 必须是绝对路径且位于工作区内；参数类型不符返回 `参数错误:`；路径越界返回 `"路径超出工作区:"`；
- 目标存在且为目录时返回 `"写入失败: 不是文件: <path>"`；
- 目标已存在时，必须先通过 `Read` 读取当前文件，且当前内容与读取时一致；否则分别返回 `"写入失败: 请先读取文件: <path>"` 或 `"写入失败: 文件已被外部修改，请重新读取: <path>"`，且不修改文件；创建新文件不要求先读取；
- 必要时在工作区内创建父目录；以 UTF-8 写入，文件不存在则创建，存在则覆盖；
- 写回采用同目录临时文件 + `os.replace` 原子替换；失败时清理临时文件，已有目标文件保持旧内容；成功后更新该文件的读取状态快照；
- 成功返回 `data={"file_path": str, "path": str, "type": "create" | "update", "bytes": int}`：`file_path` 为绝对路径，`path` 为相对工作区 POSIX 路径，`type` 区分新建/覆盖，`bytes` 为 UTF-8 编码后的字节数；同时返回展示元数据 `metadata={"diff": {"path": str, "before": str | None, "after": str}}`：覆盖已有文件时 `before` 为覆盖前完整文本，`after` 为写入后完整文本；创建新文件时 `before=None`、`after` 为写入内容；
- 写入失败返回 `"写入失败: <原因>"`，不附带差异元数据。

### 3.5 Edit

参数（对齐 Claude Code `FileEditInput`）：

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| file_path | str | 是 | — | 工作区内的目标文件绝对路径 |
| old_string | str | 是 | — | 要匹配的原文，必须是非空字符串 |
| new_string | str | 是 | — | 替换后的文本，必须与 `old_string` 不同 |
| replace_all | bool | 否 | `False` | 是否替换全部匹配；默认只替换唯一匹配 |

行为：

- `ToolSpec.requires_approval=True`；Agent 核心在调用前取得确认；
- `file_path` 必须是绝对路径且位于工作区内；参数类型不符、`old_string` 为空、`new_string` 与 `old_string` 相同或 `replace_all` 非布尔值时返回 `参数错误:`；路径越界返回 `"路径超出工作区:"`；
- 文件不存在返回 `"替换失败: 路径不存在: <path>"`；不是文件返回 `"替换失败: 不是文件: <path>"`；不是 UTF-8 文本返回 `"替换失败: 文件不是 UTF-8 文本"`；
- 必须先通过 `Read` 读取当前文件，且当前内容与读取时一致；否则分别返回 `"替换失败: 请先读取文件: <path>"` 或 `"替换失败: 文件已被外部修改，请重新读取: <path>"`，且不修改文件；
- `old_string` 出现 0 次返回 `"替换失败: 未找到匹配的原文"`；
- `replace_all=False` 且 `old_string` 出现多次返回 `"替换失败: 原文匹配到多处，请提供更精确的原文或设置 replace_all=true"`；
- `replace_all=False` 且唯一匹配时替换一次；`replace_all=True` 时替换全部匹配并记录替换次数；写回采用同目录临时文件 + `os.replace` 原子替换，失败时清理临时文件并保持原文件不变；成功后更新该文件的读取状态快照；成功返回 `data={"file_path": str, "path": str, "replaced": int, "replace_all": bool}`，`path` 为相对工作区 POSIX 路径；同时返回展示元数据 `metadata={"diff": {"path": str, "before": str, "after": str}}`，其中 `path` 为相对工作区 POSIX 路径，`before` 为替换前完整文本、`after` 为替换后完整文本；
- 写入失败返回 `"替换失败: <原因>"`，不附带差异元数据。

## 4. count_words

参数：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| text | str | 是 | 待统计的文本 |

行为：

- `requires_approval=False`，保留上一版本行为；
- 按空白分词统计单词数量，等价于 `len(text.split())`；
- 成功返回 `data={"count": int}`、`truncated=False`；
- 空字符串或仅空白文本返回 `count=0`；
- 参数缺失由网关返回参数错误；`text` 不是字符串时由工具实现返回失败结果，
  `error` 以 `"参数错误:"` 开头；
- 结果确定、无副作用，适合确定性测试。
