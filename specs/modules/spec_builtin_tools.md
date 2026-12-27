# Module Spec: 内置工具契约（工作区文件工具、Bash 与 count_words）

> **Version:** v4.1 | **Last Updated:** 2026-12-27

## 1. 范围

当前版本内置工具位于 `tools/`，包括工作区文件工具、`Bash` 命令执行工具与保留的纯计算工具：

| 工具 | 用途 | `requires_approval` |
|---|---|---|
| `list_files` | 列出工作区内目录内容（支持递归与通配符过滤） | `False` |
| `read_file` | 按行范围读取工作区文件并返回行号信息 | `False` |
| `search_text` | 在工作区文件内搜索文本（支持字面/正则与路径过滤） | `False` |
| `write_file` | 在工作区内创建或覆盖文件 | `True` |
| `edit_file` | 按精确原文替换工作区文件中的文本 | `True` |
| `Bash` | 通过系统 shell 非交互执行本地命令（参数与行为见 `spec_command_execution.md`） | `True` |
| `count_words` | 统计给定文本中的单词数量 | `False` |

通用约定：

- 文件工具不执行系统命令、不访问网络、不删除文件；`Bash` 工具的完整行为、工作目录持久化、超时、输出限制、退出码语义与安全边界见 `specs/modules/spec_command_execution.md`；
- 所有失败（参数缺失、类型不符、路径越界、文件错误、命令参数错误等）以 `ToolResult.failure(...)` 返回，不抛异常；命令非零退出码与超时同样以 `ToolResult.failure(...)` 返回；
- 工具结果过长时由工具网关按 `specs/interfaces/spec_tool_contract.md` 统一截断并标记；`Bash` 自身先按 `spec_command_execution.md` 的输出上限截断并标记；
- 工具函数不 import `helloagent/`，可独立调用与测试；
- 文件工具在启动注册时共享一个内存中的文件读取状态跟踪器（`FileSnapshotTracker`）：`read_file` 成功后记录目标文件完整内容的哈希；`write_file`/`edit_file` 修改已存在文件前检查必须先读取且文件内容未在读取后被外部修改；状态不写入会话文件，不跨进程/重启保留；
- `count_words` 在 `tools/__init__.py` 中显式 import，导入即注册；
- 工作区文件工具由 `tools/workspace_tools.py` 的 `register_workspace_tools(workspace_root)` 在启动时注册；文件工具创建时绑定固定工作区根目录，不接受模型在参数中指定根目录；
- 命令执行工具由 `tools/command_tools.py` 的 `register_command_tools(workspace_root, ...)` 在启动时注册；其 `Bash` 工具绑定固定工作区根目录的初始 cwd、净化后的命令环境与执行策略，不接受模型传入工作目录；模型 `Bash` 工具调用需要确认，用户 `!` shell mode 直接调用同一已注册 `Bash` 工具但由交互入口显式发起，不经过确认、共享同一执行器与 cwd；
- 路径解析与边界校验由 `tools/paths.py` 完成，所有文件工具在每次访问前调用；`write_file`、`edit_file` 与 `Bash` 的 `ToolSpec.requires_approval=True`，由 Agent 核心负责确认，工具自身不询问用户；文件工具的路径边界不适用于 `Bash` 命令。

## 2. 工作区路径边界

`resolve_workspace_path(workspace_root, requested_path) -> Path`：

- `requested_path` 必须是非空字符串，否则返回参数错误（工具返回 `参数错误: path 必须是非空字符串`）；
- 相对路径相对于工作区根目录组合；绝对路径允许但最终必须在工作区内；
- 解析 `.`、`..` 与符号链接得到真实路径后，按路径层级判断是否位于工作区根目录内（不能只比较字符串前缀）；
- 越界时抛出 `WorkspacePathError`，工具捕获后返回 `ToolResult.failure("路径超出工作区: <requested_path>")`；
- 目标不存在时也要解析已存在的父级路径与符号链接后再判断边界；
- 路径校验失败不读取、不创建、不修改任何文件；
- 使用者确认不能绕过路径校验。

## 3. 文件工具

### 3.1 list_files

参数：

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| path | str | 否 | `"."` | 工作区内的目录路径 |
| recursive | bool | 否 | `False` | 是否递归列出子目录中的条目 |
| pattern | str | 否 | 无 | 可选 glob 通配符，按条目名称或相对工作区路径（POSIX）匹配 |

行为：

- 解析并检查工作区路径；不存在返回 `ToolResult.failure("列出失败: 路径不存在: <path>")`；不是目录返回 `"列出失败: 不是目录: <path>"`；
- `recursive` 不是布尔值或 `pattern` 不是非空字符串（如提供）时返回 `参数错误:`；
- 返回 `data={"entries": [{"name": str, "path": str, "type": "directory" | "file"}]}`：
  - `name` 为条目自身名称，`path` 为相对工作区的 POSIX 路径；
  - 默认只列直接子项，按 `path` 升序排序；`recursive=True` 时递归遍历目录且不跟随符号链接，跳过指向工作区外的条目；
  - 提供 `pattern` 时只保留名称或相对路径匹配该通配符的条目（大小写敏感、按路径层级匹配，`*` 不跨越 `/`）；
- 读取目录失败返回 `"列出失败: <原因>"`。

### 3.2 read_file

参数：

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| path | str | 是 | — | 工作区内的文件路径 |
| start_line | int | 否 | `1` | 起始行号（从 1 开始） |
| max_lines | int | 否 | `200` | 最多读取的行数，不得超过 500 |

行为：

- `start_line`、`max_lines` 必须是正整数（布尔值不算整数）；`max_lines > 500` 返回 `参数错误:`；
- 路径越界、不存在、不是文件（`"读取失败: 不是文件: <path>"`）、不是 UTF-8 文本（`"读取失败: 文件不是 UTF-8 文本"`）或读取失败均返回失败结果，错误信息以 `"读取失败:"` 开头（路径越界保持 `"路径超出工作区:"`）；
- 文件为空且 `start_line == 1` 时返回空 `content`、`total_lines=0`、`end_line=0`、`has_more=False`、`lines=[]`；
- `start_line` 超过文件总行数时返回 `"读取失败: 起始行超出文件范围（共 <N> 行）"`；
- 成功返回 `data={"path": str, "start_line": int, "end_line": int, "total_lines": int, "has_more": bool, "content": str, "lines": [{"line": int, "text": str}]}`：
  - `path` 为相对工作区的 POSIX 路径；
  - `content` 为选中行以 `"\n"` 连接；
  - `lines` 按顺序列出选中行及其从 1 开始的文件内行号；
  - 当 `end_line < total_lines` 时 `has_more=True`，可用后续 `start_line` 继续读取；
- 结果总长度仍受网关 `MAX_RESULT_CHARS` 截断约束。

### 3.3 search_text

参数：

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| pattern | str | 是 | — | 要搜索的文字；默认按字面子串匹配，`regex=True` 时按正则表达式匹配 |
| path | str | 否 | `"."` | 工作区内的文件或目录路径 |
| max_matches | int | 否 | `50` | 最多返回的匹配数量，不得超过 200 |
| regex | bool | 否 | `False` | 是否将 `pattern` 作为 Python 正则表达式解释 |
| path_pattern | str | 否 | 无 | 可选 glob 通配符（大小写敏感、按路径层级匹配），只搜索文件名或相对工作区路径匹配的文件 |

行为：

- `pattern` 必须是非空字符串，否则返回 `参数错误:`；`max_matches` 必须是正整数且不超过 200，否则返回 `参数错误:`；`regex` 不是布尔值或 `path_pattern` 不是非空字符串（如提供）时返回 `参数错误:`；
- `regex=True` 且表达式非法时返回 `"参数错误: 无效的正则表达式: <原因>"`；
- 路径越界返回 `"路径超出工作区:"`；不存在返回 `"搜索失败: 路径不存在: <path>"`；既不是文件也不是目录返回 `"搜索失败: 路径不是文件或目录: <path>"`；
- 目录搜索递归遍历工作区内文件，不跟随指向工作区外的符号链接；无法读取或不是 UTF-8 文本的文件跳过；提供 `path_pattern` 时只搜索匹配的文件；
- 每行按字面子串或正则匹配，`text` 截断为最多 200 个字符；
- 成功返回 `data={"matches": [{"path": str, "line": int, "text": str}], "has_more": bool}`：
  - `path` 为相对工作区的 POSIX 路径，按文件路径与行号排序；
  - `has_more=True` 表示因达到 `max_matches` 上限而提前停止搜索。

### 3.4 write_file

参数：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| path | str | 是 | 工作区内的目标文件路径 |
| content | str | 是 | 要写入的完整文本 |

行为：

- `ToolSpec.requires_approval=True`；Agent 核心在调用前取得确认；
- 参数类型不符返回 `参数错误:`；路径越界返回 `"路径超出工作区:"`；
- 目标存在且为目录时返回 `"写入失败: 不是文件: <path>"`；
- 目标已存在时，必须先通过 `read_file` 读取当前文件，且当前内容与读取时一致；否则分别返回 `"写入失败: 请先读取文件: <path>"` 或 `"写入失败: 文件已被外部修改，请重新读取: <path>"`，且不修改文件；创建新文件不要求先读取；
- 必要时在工作区内创建父目录；以 UTF-8 写入，文件不存在则创建，存在则覆盖；
- 写回采用同目录临时文件 + `os.replace` 原子替换；失败时清理临时文件，已有目标文件保持旧内容；成功后更新该文件的读取状态快照；
- 成功返回 `data={"path": str, "bytes": int}`，`path` 为相对工作区的 POSIX 路径，`bytes` 为 UTF-8 编码后的字节数；同时返回展示元数据 `metadata={"diff": {"path": str, "before": str | None, "after": str}}`：覆盖已有文件时 `before` 为覆盖前完整文本，`after` 为写入后完整文本；创建新文件时 `before=None`、`after` 为写入内容；
- 写入失败返回 `"写入失败: <原因>"`，不附带差异元数据。

### 3.5 edit_file

参数：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| path | str | 是 | 工作区内的目标文件路径 |
| old_text | str | 是 | 要匹配的原文，必须是非空字符串 |
| new_text | str | 是 | 替换后的文本，可为空字符串 |

行为：

- `ToolSpec.requires_approval=True`；Agent 核心在调用前取得确认；
- 参数类型不符或 `old_text` 为空返回 `参数错误:`；路径越界返回 `"路径超出工作区:"`；
- 路径不存在返回 `"替换失败: 路径不存在: <path>"`；不是文件返回 `"替换失败: 不是文件: <path>"`；不是 UTF-8 文本返回 `"替换失败: 文件不是 UTF-8 文本"`；
- 必须先通过 `read_file` 读取当前文件，且当前内容与读取时一致；否则分别返回 `"替换失败: 请先读取文件: <path>"` 或 `"替换失败: 文件已被外部修改，请重新读取: <path>"`，且不修改文件；
- `old_text` 出现 0 次返回 `"替换失败: 未找到匹配的原文"`；出现多次返回 `"替换失败: 原文匹配到多处，请提供更精确的原文"`；
- 只在 `old_text` 精确且唯一匹配时替换一次并写回 UTF-8；写回采用同目录临时文件 + `os.replace` 原子替换，失败时清理临时文件并保持原文件不变；成功后更新该文件的读取状态快照；成功返回 `data={"path": str, "replaced": 1}`，`path` 为相对工作区的 POSIX 路径；同时返回展示元数据 `metadata={"diff": {"path": str, "before": str, "after": str}}`，其中 `before` 为替换前完整文本、`after` 为替换后完整文本；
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
