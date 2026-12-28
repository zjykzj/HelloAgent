# HelloAgent

> 🧭 **从第一性原理出发，亲手构建一个完整、透明、可扩展的 AI Agent** —— HelloAgent 是一个学习型 Python 实现，遵循主流 Agent 原理。
>
> 它在工具调用、上下文管理、会话持久化、安全边界与命令执行等核心机制上保持清晰、可读、可验证，并在已纳入范围的操作与交互细节上对齐 Claude Code（显式差异见使用说明与 specs）。

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://github.com/zjykzj/HelloAgent/releases"><img src="https://img.shields.io/github/v/release/zjykzj/HelloAgent?display_name=tag&sort=semver&label=release&color=2f9e44" alt="Latest release"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="specs/architecture.md"><img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD"></a>
  <br>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-OpenAI%20compatible-00a67e" alt="OpenAI-compatible SDK"></a>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <a href="docs/index.md"><img src="https://img.shields.io/badge/docs-Course%20%26%20Handbook-0b7285" alt="Documentation"></a>
  <a href="specs/architecture.md"><img src="https://img.shields.io/badge/alignment-Claude%20Code-7c3aed" alt="Claude Code aligned"></a>
</p>

HelloAgent 是一个用 Python 从零实现的 Agent 工程项目，也是《构建 Agent》课程的参考实现。它围绕主流 Agent 的核心机制——工具调用、上下文管理、会话持久化、权限审批与命令执行——逐步搭建清晰的模块边界和可验证的工程结构，并在已纳入范围的操作与交互细节上对齐 Claude Code（显式差异见使用说明与 specs），让抽象的 Agent 原理成为可以直接运行、阅读、测试和扩展的系统。

---

## 📦 安装

需要 Python 3.12+。

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest

cp .env.example .env              # 然后填入 DEEPSEEK_API_KEY=sk-xxxx
```

`DEEPSEEK_API_KEY` 必填；缺失时 CLI 会打印配置错误并退出。单测不需要 key。

---

## 🚀 快速开始

必须在仓库根目录运行；`python -m` 依赖这一点：

```bash
python -m helloagent --workspace /path/to/workspace
```

默认每次启动都会新建一个 UUID 会话，显示会话 ID，并在每轮结束后自动保存。会话按工作区存放在 `~/.helloagent/sessions/` 下的项目子目录中，可通过 `HELLOAGENT_SESSION_DIR` 覆盖根目录。

继续与恢复会话：

```bash
python -m helloagent --continue                    # 继续当前工作区最近一次会话
python -m helloagent --resume                      # 打开会话选择器
python -m helloagent --resume <SESSION_ID>         # 恢复指定会话
python -m helloagent --resume <SESSION_ID> --fork-session  # 复制为新会话后继续
python -m helloagent --session-id <UUID>           # 用指定 UUID 新建会话
python -m helloagent --no-session-persistence      # 临时会话，不读写会话文件
```

上下文压缩使用近似 token 预算，可通过 `HELLOAGENT_CONTEXT_TOKENS` 调整（默认 `32000`）。普通对话不逐轮打印用量行，可输入 `/context` 只读查看当前组成；达到 80% 阈值时提示一次，并自动整理较早的完整轮次。

示例会话：

```text
HelloAgent · deepseek-flash · /path/to/workspace · 会话: 7b0c1a8e-4c8e-4d1b-9b0a-1f2e3d4c5b6a

› 请帮我总结 notes/todo.md 的内容

...

› 把 notes/todo.md 里的“待办”改成“已完成”

将执行: Edit
操作: 替换文件中的文本
目标: /path/to/workspace/notes/todo.md
预览:
  替换前: 待办
  替换后: 已完成
允许执行？[y/N]（拒绝可输入 n <原因>） y

› 运行测试并总结失败原因

将执行: Bash
操作: 运行项目测试套件
命令:
  pytest -q
允许执行？[y/N]（拒绝可输入 n <原因>） y

...

› exit
```

下次运行 `python -m helloagent --continue` 即可继续这段对话。在交互终端中，继续、恢复或分叉已有会话会按实时对话的渲染格式回放此前的对话：用户提示符、Markdown 助手正文与只读工具调用/结果块（历史未持久化耗时与确认记录，因此不伪造）；非 TTY 输出保持纯文本。不同工作区各自拥有独立的会话目录；会话文件与工作区绑定，损坏、版本不支持或工作区不匹配时会明确报错。

查看、读取和搜索工作区的工具会自动执行；创建、覆盖、替换文件或执行 `Bash` 命令的工具在执行前一定会询问确认，默认拒绝。文件写入展示简短的内容或替换预览；`Bash` 展示操作摘要与完整命令原文（不截断）。只有明确输入 `y` 或 `yes` 才会允许；输入 `n <原因>` 会在拒绝时把简短原因回传给模型，其他输入、空输入、EOF 或 Ctrl+C 都按拒绝处理。在交互终端中 CLI 会流式显示回答、展示过程状态与工具/命令/差异块，并按 Markdown 渲染最终回复；重定向或非交互输出保持纯文本最终回答。
交互命令：`/help`、`/status`（含版本信息）、`/context`（只读查看上下文用量分解）、`/compact [指令]`（手动压缩上下文，可附加关注点）、`/exit`、`/quit`；未知斜杠命令在本地处理，不发送给模型。`python -m helloagent --version` 查看版本。输入 `exit`、`quit`、`:q`、`:q!`、`:wq`、`:wq!`，或在输入提示符按 `Ctrl+D` / `Ctrl+C` 退出；Agent 请求或 `/compact` 执行期间按 `Ctrl+C` 会取消当前操作并回到提示符。

### 🖥️ 流式输出与终端渲染

- **Agent 事件与流式响应**：`LLMClient.stream()` 消费模型文字增量并把工具调用参数片段组装为与非流式一致的完整回复与历史形状；流式失败仍整轮回滚。
- **过程展示**：交互终端显示 Claude Code 风格启动横幅与分隔线提示框、顶层 block 之间一个空行、模型请求期间的临时工作状态、每轮请求的 `  Thought for <duration> (ctrl+o to expand)` 处理耗时摘要、每回合结束的 `✻ <Verb> for <duration> · done <h:mm AM/PM>` 状态、`● Tool(args)` 工具头、`⎿` 结果摘要、安全的 `… +N lines` 截断，以及 `Write` / `Edit` 成功后的文件差异。`Thought` 行只是耗时占位，不展示模型内部思考正文。
- **Markdown**：交互终端用纯 Python 流式渲染器呈现标题、粗体、行内代码、代码块、列表与盒式对齐表格；助手正文以 `● ` 开头，恢复历史回放复用同一渲染只读展示。
- **终端降级**：非 TTY、重定向、注入输出流或 `TERM=dumb` 时只输出纯文本最终回答；`NO_COLOR` 关闭 ANSI 样式但保留可读结构；不展示或编造模型内部思考。
- **过程不落盘**：事件、耗时、差异与颜色不进入历史或会话文件；恢复会话在交互终端按同一渲染格式只读回放历史（非 TTY 保持纯文本），不重新执行工具、不恢复授权。

### 🛠️ 内置工具

| 工具 | 用途 | 需要确认 |
|---|---|---|
| `Glob` | 按 glob 模式查找工作区文件（最多 100 条，按修改时间排序） | 否 |
| `Grep` | 按正则搜索工作区文件内容，支持路径/类型过滤、输出模式与上下文行 | 否 |
| `Read` | 按行范围读取工作区 UTF-8 文件并返回带行号内容（默认 2000 行） | 否 |
| `Write` | 在工作区内创建或覆盖文件 | 是 |
| `Edit` | 按精确原文替换工作区文件内容（可 `replace_all`） | 是 |
| `Bash` | 通过非交互系统 shell 执行本地命令 | 是 |
| `count_words` | 统计给定文本中的单词数量 | 否 |

文件工具只在配置的工作区根目录内操作；路径越界（包括 `..`、工作区外的绝对路径以及指向工作区外的符号链接）由程序强制拒绝，即使已经确认也会被工具拒绝。工作区边界是应用层面的访问限制，不是操作系统级沙箱。`Bash` 以前启动用户权限运行且不是沙箱：可能访问工作区外路径、网络或系统资源，命令副作用不会由程序回滚。v4.x 不包含后台任务、容器/操作系统沙箱、命令白名单或权限规则，也不新增内置文件删除或网络工具。修改已有文件前需先读取当前内容；若读取后文件被外部修改，写入会被拒绝并提示重新读取（新建文件不需要先读取）。

### ⚡ 命令执行

- **Claude Code 对齐的 `Bash` 工具**：参数为 `command`（必填）、`timeout`（可选毫秒数，默认 `120000`、最大 `600000`，超上限钳制）与 `description`（可选展示摘要）；不接受工作目录参数；默认超时/最大超时/输出上限可用 `BASH_DEFAULT_TIMEOUT_MS`、`BASH_MAX_TIMEOUT_MS`、`BASH_MAX_OUTPUT_LENGTH` 环境变量覆盖（输出上限最大 `150000`）。
- **会话工作目录**：初始为固定工作区根目录；成功命令后可在工作区内保持 cwd，离开工作区或目录失效时重置回根目录并追加 `Shell cwd was reset to <root>`；失败/超时不更新 cwd；shell 变量、别名、函数不跨命令保留；cwd 是运行期状态，不写入会话文件。
- **非交互执行与输出**：stdout/stderr 分别捕获、清洗并合并为纯文本回传模型；默认上限 `30000` 字符，超出附 `... [N lines truncated] ...`；成功且无输出使用 `(Bash completed with no output)`。
- **超时与退出码**：超时终止整个进程组（SIGTERM → 宽限 → SIGKILL）并返回 `Command timed out after <seconds>s` 与部分输出；非零退出默认返回 `Exit code <N>` 与输出，搜索/比较/测试类命令的退出码 1 按特殊语义解释（`No matches found`、`Files differ`、`Condition is false` 等）。
- **逐次确认**：提示展示操作摘要（`description` 或默认）与完整命令原文（不截断、不改写）；默认拒绝、可带拒绝反馈，不提供“不再询问”或会话级授权；命令输出与展示元数据不写入会话文件。
- **用户 shell mode（`!`）**：空输入框按 `!` 切换为 Claude Code 风格 shell mode（洋红色 `! ` 提示符、分隔线变色、`! shell mode` 提示；空输入按 `Backspace`/`Esc`/`Ctrl+U` 返回普通模式）；命令由用户直接执行（不经过模型工具调用与额外 `y/N` 确认），与 `Bash` 共享会话 cwd 与执行策略，展示 `! <命令>` 与 `⎿` 结果块并自动请求模型回应。当前 shell 输出完整展开；开始下一条 `!` 时上一条折叠为 above-the-fold（3 行 + `… +N lines (ctrl+o to expand)`，恰好 4 行不折叠），`Ctrl+O` 切换全部 shell block 展开/收起；随会话保存，恢复时只读回放。

### 🧠 会话与上下文

- **自动保存 UUID 会话**：默认启动即新建 UUID 会话，并在每轮结束后用带版本号的 JSON 文件通过临时文件加原子替换保存。
- **Claude Code 风格恢复**：`--continue` 继续当前工作区最近会话；`--resume` 打开分页选择器（支持编号、完整 ID、唯一 ID 前缀以及 p/n 翻页）或按会话 ID 恢复；`--resume <搜索词>` 按会话 ID/预览过滤；`--fork-session` 复制为新会话；`--session-id` 新建指定 UUID 会话。
- **正常对话格式回放**：交互终端中，继续、恢复或分叉已有会话时按实时对话格式回放用户提示符、Markdown 助手正文与只读工具调用/结果块；非 TTY 保持纯文本。历史回放只读，不重新执行历史工具、不恢复授权，也不改写会话文件。
- **工作区隔离**：会话文件放在按工作区生成的项目子目录中；一个会话只属于一个工作区，损坏、版本不支持或工作区不匹配时明确报错，不会悄悄清空原文件。
- **上下文用量与压缩**：普通对话不再逐轮打印原始用量行；输入 `/context` 只读查看系统指令、工具说明、压缩摘要、会话消息、剩余预算与最近实际输入 token 的近似分解。达到 80% 时提示一次（用量回落或 `/compact` 成功后重置）；自动整理较早的完整轮次并保留工具调用/结果配对，同时输出简短的整理或兜底裁剪提示；输入 `/compact [指令]` 可立即手动压缩并保存压缩检查点。
- **完整记录保留**：压缩更新版本化检查点（覆盖条数 + 摘要）但不删除原始消息；恢复会话直接复用检查点；会话文件兼容读取版本 1。
- **安全边界不变**：恢复历史不会恢复授权；新的写入调用仍逐次确认，工作区路径边界仍由程序强制校验。

### 🗺️ 当前进度

- v1.0.0：最小 Agent，已于 2026-12-26 发布。
- v2.0.0：工作区 Agent，已于 2026-12-26 发布。
- v3.0.0：有记忆的 Agent，已于 2026-12-27 发布。
- v3.1.0：文件工具、审批体验、CLI 与上下文压缩增强，已于 2026-12-27 发布。
- v3.2.0：终端过程渲染、Markdown、流式事件与降级，已于 2026-12-27 发布（与 v3.x 能力边界一致）。
- v4.0.0：可执行命令的 Agent，新增 Claude Code 对齐的 `Bash` 命令执行、会话工作目录持久化、用户 shell mode 与 Claude Code 风格交互排版，已于 2026-12-27 发布。
- v4.1.0：工作区文件工具与 CLI 的 Claude Code 对齐版本，包含 `Glob`/`Grep`/`Read`/`Write`/`Edit`、`--version`、`/status` 版本显示、`--resume` 搜索、退出别名、Bash 环境变量覆盖以及表格与确认输入修复，已于 2026-12-28 发布。

检查点见 [ROADMAP v1.0.0](https://github.com/zjykzj/HelloAgent/issues/1)、[ROADMAP v2.0.0](https://github.com/zjykzj/HelloAgent/issues/3)、[ROADMAP v3.0.0](https://github.com/zjykzj/HelloAgent/issues/4) 与 [ROADMAP v4.0.0](https://github.com/zjykzj/HelloAgent/issues/5)。

---

## 🔧 开发

### 🧪 测试

单测由脚本化假 LLM（含流式片段）、假确认器、假摘要器与受控输出流驱动，不调用真实 API，也不依赖真实终端。

```bash
python -m pytest tests/ -v               # 全量单测（项目根目录执行）
```

### 🧩 新增工具

在 `tools/` 新建文件（函数 + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`），并在 `tools/__init__.py` 中 import。工作区文件工具通过 `register_workspace_tools(workspace_root)` 在启动时绑定固定根目录，并使用 `tools/paths.py` 校验路径；`Bash` 命令工具通过 `register_command_tools(workspace_root, env=...)` 在启动时注册，并注入净化后的命令环境。

### 📚 文档

- [文档首页](docs/index.md) —— 两套并列文档入口
- **构建 Agent 课程**
  - [课程总览](docs/build-agent/index.md) —— 能力、架构、单元原理与测试
  - [01 最小 Agent 实现](docs/build-agent/01-minimal-agent/index.md)
  - [02 工作区 Agent 实现](docs/build-agent/02-workspace-agent/index.md)
  - [03 有记忆的 Agent 实现](docs/build-agent/03-memory-agent/index.md)
  - [04 可执行命令的 Agent 实现](docs/build-agent/04-command-agent/index.md)
- **HelloAgent 实践手册**
  - [手册导读](docs/handbook/index.md) —— 能力地图与最新版使用说明
  - [能力地图](docs/handbook/capabilities.md) —— 能力全景与版本路线
  - [使用说明](docs/handbook/usage.md) —— 最新发布版本用法
- [契约与架构](specs/architecture.md) —— 设计决策与规格
