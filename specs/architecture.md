# Architecture：定位、原则与决策记录

> **Version:** v7.0 | **Last Updated:** 2026-12-28

## 1. 目的与边界

本文档记录 HelloAgent v4.0（《构建 Agent》主题 04「可执行命令的 Agent」及其既有能力）的**架构原理与关键决策（Why）**，回答“为什么这样分层、为什么做这些取舍”。

| 内容 | 权威位置 |
|---|---|
| 跨层契约（WHAT：工具契约、审批契约、Agent facade、事件、会话与上下文契约） | `specs/interfaces/` |
| 模块契约与依赖方向（HOW） | `specs/modules/` |
| 命令执行工具与执行器行为 | `specs/modules/spec_command_execution.md` |
| 内置工具行为约定 | `specs/modules/spec_builtin_tools.md` |
| 课程与验收场景 | `docs/build-agent/04-command-agent/`（验收见 `docs/build-agent/04-command-agent/11-assembly-and-testing.md`） |
| 能力地图与最新版使用说明 | `docs/handbook/`（`capabilities.md`、`usage.md`） |
| 文档分层与课程/契约边界 | `CLAUDE.md` 的 §Documentation Layers & Boundaries、`specs/spec_course_docs.md` |

本文档不重复定义上述内容，只记录其背后的动机与权衡。

### Claude Code 对齐基准与显式差异（v1–v4 范围）

**参考基线：** 本地 Claude Code CLI 2.1.289（`claude --version`；安装路径 `/home/zjykzj/software/npm/node-v22.14.0-linux-x64/lib/node_modules/@anthropic-ai/claude-code/bin/claude.exe`）。
**核对方式：** `claude --version`、`claude --help`、包内 `sdk-tools.d.ts` 的 `ToolInputSchemas`/输出类型，以及包内实现/二进制字符串（含命令描述、超时/输出常量、确认提示与设置路径）。

v1–v4 范围内本轮对齐目标（各 spec 头部同步记录）：

- 文件工具采用 Claude Code 的 `Glob`/`Grep`/`Read`/`Write`/`Edit` 名称与输入 schema，保留工作区路径边界、读后修改保护、原子写入与差异展示（详见 `modules/spec_builtin_tools.md`）；
- CLI 增加 `-v`/`--version`、`/status` 版本行、`--resume <搜索词>` 过滤与裸输入退出别名 `:q`/`:q!`/`:wq`/`:wq!`（详见 `modules/spec_cli.md`）；
- `Bash` 支持 `BASH_DEFAULT_TIMEOUT_MS`/`BASH_MAX_TIMEOUT_MS`/`BASH_MAX_OUTPUT_LENGTH` 环境覆盖并保持既有前台命令语义（详见 `modules/spec_command_execution.md`）；
- 其余已发布能力（会话、上下文、审批、流式事件、`!` shell mode、终端呈现）保持已对齐的可观察操作，并补齐各 spec 头部的显式差异记录。

**显式差异（截至 v1–v4，不在当前 01–04 主题内实现的项等待后续主题）：**

- 服务商/认证/配置：使用 DeepSeek OpenAI 兼容端点与 `.env`/环境变量，不使用 Claude Code Anthropic 账号、OAuth、settings 文件层级、`--model`/`--settings`、多 Provider；
- 项目记忆与配置分层、`/clear`、`/init`、`/memory`、`/model`、`/config` 等属于后续主题；权限规则（allow/ask/deny）、权限模式、`/permissions`、Hooks、沙箱与 `dangerouslyDisableSandbox` 属于后续权限/安全主题；
- 后台任务/`run_in_background`/自动转后台/`Ctrl+B` 属于后续主题；超大输出落盘文件、shell profile 快照/alias 继承不在当前 Bash 范围（输出仅在 30000 字符默认上限内截断）；仅 POSIX shell，不支持 PowerShell/Windows 与 Windows 专属退出码解释；
- 文件工具仅支持工作区内 UTF-8 文本；不支持图片/PDF/Jupyter notebook、额外目录授权、`NotebookEdit`、删除工具；`Grep` 使用 Python 正则且不解析 `.gitignore`（仅跳过 `.git`）；`count_words` 为教学扩展；
- 审批为逐次 `y/N` 确认与反馈，无 `Yes, and don't ask again`/权限规则/权限模式/工具状态；终端渲染为自有中文 UI/HA 品牌、Markdown 子集、`Ctrl+O` 仅展开 shell blocks，不提供完整 TUI、固定底部输入区、状态栏/插件 HUD、按键展开完整工具输出、内部思考展示、`/status` 账号/API 连通性、`/context` 彩色网格；
- 会话为版本化 JSON 存储、规范 UUID ID、启发式 token 估算与自有压缩策略；不提供 Claude Code transcript 格式、tokenizer、会话搜索/重命名/删除/云同步、多进程锁；`--no-session-persistence` 可交互使用（Claude Code 仅 `--print`）；`--resume` 行式分页选择器而非全屏选择器；
- 无 headless `--print`/`-p`、`--output-format`、SDK/IDE/Remote/Cloud/团队能力；不复制 Claude Code 源码、提示词、品牌/图标或内部实现。

## 2. 项目定位

**HelloAgent：按《构建 Agent》课程主题 04 实现的可执行命令的 Agent，用 Python 从零实现。**

v3.0 在 v2.0 工作区 Agent 的基础上增加会话保存与恢复、上下文压缩；v3.1 增强文件工具、审批与交互；v3.2 在保持核心能力边界不变的前提下增加终端渲染与流式事件；v4.0 在保留以上能力的基础上新增与 Claude Code `Bash` 操作语义对齐的命令执行能力：

- 工具名 `Bash`，输入参数与 Claude Code `Bash` 工具对齐：`command`（必填字符串）、`timeout`（可选毫秒数，默认 120000、最大 600000，超上限钳制）、`description`（可选，用于展示与确认摘要）；不提供 `run_in_background` 与 `dangerouslyDisableSandbox`；默认超时/最大超时/内联输出上限可由 `BASH_DEFAULT_TIMEOUT_MS`/`BASH_MAX_TIMEOUT_MS`/`BASH_MAX_OUTPUT_LENGTH` 环境变量覆盖（见 `modules/spec_command_execution.md`）；
- 通过系统 shell 非交互执行命令：标准输入为 `/dev/null`、不分配 TTY；支持管道、重定向与命令组合；支持 POSIX shell；每条命令是新的 shell，shell 状态（变量、别名、函数等）不跨命令保留；
- 命令工作目录在命令之间持久化：初始为启动时固定的工作区根目录；命令成功且最终目录仍在工作区内时保留，离开工作区或目录失效时重置回工作区根目录并向 stderr 追加 `Shell cwd was reset to <workspace_root>`；cwd 是运行期状态，不写入会话文件，恢复会话时从工作区根目录重新开始；
- 输出：内部区分 stdout/stderr，模型看到合并后的文本（清理首尾空白/空行）；成功且为空返回 `(Bash completed with no output)`；默认内联上限 30000 字符，超过时按开头截断并追加 `... [N lines truncated] ...`；`metadata["bash"]` 记录展示用执行信息，不进入模型或历史；
- 退出码：0 成功；非零默认作为工具错误，内容以 `Exit code <N>` 开头并附输出；`grep/rg/egrep/fgrep/findstr`、`find`、`diff/fc`、`test/[`、`git diff`、`git grep` 等退出码 1 按 Claude Code 语义解释为非错误并记录在展示元数据；超时终止整个命令进程组并返回 `Command timed out after ...` 工具错误（不实现自动转后台）；
- 确认：`Bash` 标记为需要确认；每次执行前展示 `Bash`、操作摘要（`description` 或默认）与完整命令原文（不截断、不改写）；默认拒绝、逐次确认、可带拒绝反馈；不持久化授权、不恢复历史授权；不提供“不再询问”（权限规则属于后续版本）；
- 明确非沙箱：固定初始 cwd 不是路径边界；命令以当前用户权限运行，可访问工作区外路径、网络与系统资源；程序不做命令安全检查；超时与中断清理进程组；命令副作用不自动撤销；
- 渲染：`● Bash(<description 或命令摘要>)`、`⎿` 输出摘要、耗时、截断与退出码错误；交互 transcript 按 Claude Code 规则以空行分隔顶层 block，模型请求使用 `  Thought for <duration> (ctrl+o to expand)` 处理摘要与 `✻ <Verb> for <duration> · done <time>` 回合结束状态（live TTY 请求期间显示临时工作状态）；恢复历史按保存文本只读回放；
- 用户 shell mode：CLI 输入以 `!` 开头时由用户显式直接执行命令，不经过模型工具调用与 `y/N` 确认，直接使用同一 `Bash` 执行器并共享会话 cwd；命令与输出以带标签的 user 上下文消息进入历史，随后自动触发模型回应；模型发起的 `Bash` 调用仍逐次确认；
- shell mode 交互与展示：交互 TTY 使用轻量 raw/cbreak 行编辑器维护 `prompt`/`bash` 输入模式（`!` 切换为洋红 `! ` 提示符、洋红分隔线与 `! shell mode` 提示）；当前 shell block 展开完整输出，开始下一条 `!` 时旧 block 折叠为 Claude Code 风格 above-the-fold（3 行 + `… +N lines (ctrl+o to expand)`）；`Ctrl+O` 切换全局展开；交互 transcript blocks 同时按块间距规则保存并在清屏重绘时保留空行与折叠状态；这需要交互 transcript blocks 与 ANSI 清屏重绘，但仅限定在交互 TTY，不实现完整固定底部输入区 TUI，非交互路径保持 append-only 纯文本；
- 启动装配把净化后的命令环境传给命令执行工具（移除模型访问密钥）；工作区路径边界继续只约束文件工具；
- 文件工具按 Claude Code 对齐为 `Glob`/`Grep`/`Read`/`Write`/`Edit` 名称与输入参数（保留工作区路径边界、读后修改保护、原子写入与差异展示）；会话、上下文预算/压缩/摘要失败兜底、斜杠命令、恢复历史回放、流式事件与终端降级语义保持并补齐对齐基准；

当前版本保留纯计算工具 `count_words`；不包含后台任务、`run_in_background`、命令沙箱、allow/ask/deny 权限规则或“不再询问”、命令白名单、交互式 TTY 命令、超大输出落盘文件、shell profile 快照/alias 继承、网络工具、文件删除工具、项目记忆文件注入、向量记忆/RAG/MCP、会话搜索/重命名/删除、云同步与多 Agent。

## 3. 架构原则

1. **应用层完全无感知**：工具是 Python 函数 + 元数据，不知道 LLM、会话或上下文压缩的存在；文件工具接收启动时注入的工作区根目录；命令执行工具接收固定工作区根目录的初始 cwd、净化后的环境与执行策略，可独立单测、独立调用。
2. **编排层不认识具体工具实现**：只认识工具契约（名字、描述、参数 JSON Schema、确认要求标记），新增工具编排层零改动；`Bash` 通过同一网关与确认流程接入。
3. **契约就是对外接口**：每个工具以统一契约暴露，网关只认契约。
4. **工具结果统一**：执行结果统一用 `ToolResult` 表示，失败也是正常返回值；超长结果由网关统一截断并标记；错误消息交给 LLM 解释，不抛异常打断对话；`Bash` 的模型可见结果是文本，展示信息放在 `ToolResult.metadata`。
5. **安全边界由代码强制**：路径边界、确认要求与默认拒绝都由程序执行，不依赖系统指令中给模型的文字要求；恢复会话不恢复授权；`Bash` 的确认不是安全检查也不是沙箱。
6. **确认可替换、可测试**：确认器通过接口注入，终端提示只是其中一种实现，测试可替换为假确认器。
7. **完整历史与模型视图分离**：真实对话消息保存在完整历史与会话文件；模型上下文视图可以含摘要或省略较早内容，但不得改写完整历史。
8. **过程可观察且与状态分离**：Agent 核心只发出只读事件，事件回调与渲染错误不影响历史、工具执行、确认或回滚；事件不写入完整历史或会话文件；流式文字增量只用于展示，完整回复才进入历史。
9. **渲染与终端能力分离**：事件渲染、Markdown、diff、颜色与降级属于交互入口；模型客户端只负责流式组装回复，核心不打印终端，也不绑定具体前端能力。
10. **单向依赖**：CLI 依赖核心、事件契约、审批接口与会话存储；核心依赖模型客户端、审批接口、工具网关与会话上下文；会话与上下文只依赖标准库与注入的摘要器接口；命令执行器只依赖标准库；禁止反向依赖。
11. **命令边界诚实**：命令执行器不提供路径/网络/系统隔离；工作目录固定只决定初始相对路径起点；确认提示展示完整命令，由使用者承担判断；历史回滚只撤销消息，不撤销命令副作用。

## 4. 分层与依赖方向

| 层 | 职责 | 实现 | 契约 |
|---|---|---|---|
| 交互层（CLI） | 解析工作区与会话选项、选择/恢复/分叉会话、按正常对话格式回放恢复历史、读取输入、展示文件写入与 `Bash` 确认提示（完整命令）、处理用户 `!` shell mode 并调用 facade 直接执行与自动回应、调用 Agent 并消费过程事件、渲染状态/工具过程/`Bash` 摘要/差异/Markdown 与终端降级、处理本地斜杠命令（含只读 `/context`）、打印回复与错误、每轮后保存会话 | `helloagent/cli/` | `modules/spec_cli.md`、`interfaces/spec_agent_facade.md`、`interfaces/spec_agent_events.md`、`interfaces/spec_approval_contract.md`、`interfaces/spec_session_context_contract.md` |
| 任务编排层 | 配置、完整历史、Agent 循环、确认步骤、LLM 访问、过程事件发射、工具结果序列化、护栏与回滚、启动装配 | `helloagent/` | `interfaces/spec_agent_facade.md`、`interfaces/spec_agent_events.md`、`interfaces/spec_session_context_contract.md`、`modules/spec_agent_loop.md`、`modules/spec_approval.md`、`modules/spec_startup.md`、`modules/spec_llm.md`、`modules/spec_config.md` |
| 会话与上下文 | 会话文件读写校验、工作区项目目录、会话列表与摘要、原子写入、上下文预算、消息分组、摘要与兜底裁剪 | `helloagent/session.py`、`helloagent/context.py` | `interfaces/spec_session_context_contract.md`、`modules/spec_session_context.md` |
| 权限与审批 | 确认请求、确认结果、确认器接口、默认拒绝；`Bash` 完整命令进入确认请求 | `helloagent/approval.py` | `interfaces/spec_approval_contract.md`、`modules/spec_approval.md` |
| 工具网关层 | 工具注册、Schema 汇总、确认要求查询、按名调度、结果截断、展示元数据保留 | `tools/registry.py`、`tools/__init__.py` | `interfaces/spec_tool_contract.md` |
| 应用层 | 工作区文件工具、路径边界校验、纯计算工具、文件差异展示元数据；`Bash` 命令执行与输出/超时/cwd/退出码/环境处理 | `tools/workspace_tools.py`、`tools/paths.py`、`tools/count_words.py`、`tools/command_tools.py`、`tools/command_runner.py` | `interfaces/spec_tool_contract.md`、`modules/spec_builtin_tools.md`、`modules/spec_command_execution.md` |

依赖方向单一事实源见 [`modules/index.md`](modules/index.md)：

```text
helloagent/cli/ → helloagent/（agent / events / approval / startup / session / context）→ tools/__init__.py（网关）→ 各工具文件
```

关键约束：

- CLI 与 core 分离，核心不依赖任何前端；事件通过 CLI 传入的回调发出，核心不 import CLI；
- 网关是编排层与应用层之间**唯一的耦合点**；
- 编排层不 import 具体工具文件（启动装配通过 `tools` 包公开的注册接口注册工作区文件工具与命令执行工具）；
- 工具文件不 import 编排层，`tools/` 零框架依赖；命令执行器只依赖标准库；
- 权限与审批不依赖终端、模型客户端、会话存储或工具实现，不分析命令内容；
- 会话与上下文不依赖具体模型客户端、CLI、Agent 核心或工具实现；摘要通过注入的摘要器接口调用；
- 文件工具不接受模型传入的工作区根目录；命令执行工具不接受模型传入的工作目录，其会话级 cwd 只在工具运行期维护；
- Agent 核心不直接读写会话文件，只通过上下文管理构造模型视图、提供只读上下文组成查询与完整历史快照并发出过程事件；
- CLI 通过 `SessionStore` 选择、加载与保存会话，并从返回的 `SessionData` 只读渲染恢复历史；启动装配只负责按初始历史与上下文管理创建 Agent；事件渲染不写历史、不参与确认与回滚。

## 5. 关键设计决策

| 决策项 | 结论 | 理由 |
|---|---|---|
| 参考行为 | 《构建 Agent》主题 04 + Claude Code `Bash` 工具可观察操作语义（本地 2.1.289 核对） | 课程定义 v4.0 能力边界；命令工具名、参数、超时、cwd、输出与退出码语义对齐 Claude Code，避免自行发明交互行为 |
| LLM 服务商 | DeepSeek | OpenAI 兼容协议，便于用 `openai` SDK 封装 |
| SDK | `openai` SDK | 支持 Function Calling；封装在 `helloagent/llm.py`，换 SDK 只改此模块 |
| LLM 调用方式 | 普通对话流式优先、非流式兜底；摘要请求保持非流式 | 流式响应让终端获得文本增量；客户端负责组装完整回复与工具调用，历史仍只追加完整消息；摘要请求不触发过程事件，避免上下文维护干扰交互 |
| 工具集 | 工作区文件工具 `Glob`/`Grep`/`Read`/`Write`/`Edit` + `Bash` + `count_words` | 文件工具名称/输入 schema 对齐 Claude Code，保留 v2.0 能力与工作区路径边界；`Bash` 提供本地命令执行；`count_words` 保留纯计算示例 |
| 工作区边界 | 文件工具固定工作区根目录 + 应用层路径校验；命令以同一根目录为初始 cwd 与越界重置目标，但不是沙箱 | 文件边界只约束文件工具；命令以当前用户权限运行，确认是程序层操作把关；不能把固定 cwd 当成隔离 |
| `Bash` 参数与策略 | `command`/`timeout`(ms)/`description`；默认 120000ms、最大 600000ms（超上限钳制，可用 `BASH_DEFAULT_TIMEOUT_MS`/`BASH_MAX_TIMEOUT_MS` 覆盖）；输出默认 30000 字符并截断标记（可用 `BASH_MAX_OUTPUT_LENGTH` 覆盖，上限 150000） | 对齐 Claude Code `Bash` schema 与默认行为；不含后台任务与沙箱参数；参数不暴露工作目录或环境 |
| 命令工作目录 | 会话级运行期 cwd 初始工作区根目录；命令成功且 cwd 位于工作区内时更新；越界/失效重置回根目录并提示；不持久化到会话文件 | 对齐 Claude Code “工作目录持久、shell 状态不持久”；恢复会话从工作区根目录开始；不在历史中混入运行期状态 |
| 命令输出与退出码 | 模型看到 stdout+stderr 合并文本；空结果返回 `(Bash completed with no output)`；非零退出码默认工具错误 `Exit code N` + 输出；常见搜索/比较命令退出码 1 特殊解释为非错误；执行/截断/解释元数据仅用于展示 | 对齐 Claude Code 的模型可见输出与错误语义；结构化展示需要不污染历史与模型上下文；避免模型误判 grep/rg 无匹配为故障 |
| 命令超时边界 | 超时终止整个进程组并返回超时错误与部分输出；不实现自动转后台 | 后台长任务/进程管理不在 v4.0 范围；超时不能让命令继续占用资源或挂起对话 |
| 命令执行环境 | 继承启动进程环境并移除模型访问密钥；新 shell 不加载 profile 快照/alias；不实现沙箱 | 避免模型密钥泄露给命令；v4 明确边界，shell profile 快照与沙箱留待后续 |
| 确认策略 | 文件写入与 `Bash` 逐次确认，默认拒绝；`Bash` 展示操作摘要与完整命令；确认结果不持久化 | 无确认器、EOF、中断、异常或回答不明确时拒绝；恢复历史不恢复授权；不提供“不再询问”，权限规则属于后续权限主题 |
| 状态范围 | 自动 UUID 会话 + 默认逐轮保存；`--no-session-persistence` 保留临时模式 | 默认行为对齐 Claude Code：普通运行即可被 `--continue` / `--resume` 恢复；不提供自定义 `--session NAME` |
| 会话恢复方式 | `--continue` 最近会话；`--resume [VALUE]` 按 UUID 恢复或打开分页选择器（非 UUID 文本作为搜索词）；`--fork-session` 复制为新会话 | 对齐 Claude Code 的会话命令与交互习惯；会话 ID 为规范小写 UUID；选择器为行式分页，非全屏 |
| 恢复后历史回放 | 交互终端按正常对话展示格式只读回放用户消息、助手 Markdown 正文与工具调用/结果块（含 `Bash` 命令与输出摘要，结果无耗时/确认记录时不伪造）；非 TTY 保持纯文本用户消息与最终助手正文；不显示角色标签或压缩摘要；运行期事件不持久化、不重放 | 对齐 Claude Code 恢复后与未中断对话一致的体验；只读展示，不重新执行工具、不恢复授权、不改写会话文件 |
| 过程事件 | Agent 核心通过可选回调发出只读过程事件（模型请求开始/结束、文本增量、工具调用开始/结束） | 核心最清楚循环阶段但不应绑定终端；事件与渲染分离，渲染错误不影响状态，事件不进入历史或会话文件 |
| 终端渲染与降级 | CLI 渲染等待/耗时、工具调用块（`Bash` 按描述/命令摘要）、结果摘要、diff、截断与 Markdown；非交互/注入流为纯文本最终回复，`NO_COLOR` 关闭颜色 | 终端体验接近 Claude Code 的“能看”；保持测试与管道可用，展示细节集中在 CLI 渲染层与 `spec_cli` |
| 会话目录 | 默认会话根目录 `~/.helloagent/sessions`，其下按工作区哈希建立项目子目录 | 避免不同工作区会话混用，列表与最近会话查询只需扫描当前工作区目录；不提供跨进程锁 |
| 会话文件写入 | 临时文件 + 原子替换 + 版本化 JSON（v2 兼容读取 v1） | 避免中途失败破坏已有会话；加载失败不覆盖原文件；压缩检查点随会话持久化 |
| 上下文预算与展示 | 按消息与工具说明近似估算 token 数（ASCII 约 4 字符/token，非 ASCII 约 1 字符/token），默认 32000 tokens；普通对话不逐轮打印原始用量，通过只读 `/context` 按需查询组成，达到阈值时仅提示一次 | 不引入 tokenizer 依赖；对齐 Claude Code 的按需查看与低噪声提示，避免每轮刷屏且不持久化运行期用量 |
| 上下文压缩 | 完整历史与模型视图分离；自动/手动压缩写入持久化检查点；摘要失败只读兜底裁剪 | 保留真实历史与工具配对；恢复会话直接复用检查点；摘要失败不中断当前回答 |
| 上下文存储 | 会话文件 v2 保存完整消息与可选压缩检查点 | 原始消息完整保留；恢复后直接复用检查点；`/compact` 手动压缩会立即保存 |
| 配置方案 | `.env` + 环境变量 + CLI 选项 | Key 不入库；显式参数 > 环境变量 > 默认当前目录；会话目录与上下文预算可配置 |
| 工具注册方式 | 纯计算工具导入即注册；工作区文件工具与 `Bash` 启动时按根目录注册 | 文件工具与命令执行器需要绑定工作区根目录/初始 cwd 与执行策略，不能无条件全局注册 |
| 文档与契约分层 | `docs/build-agent/` 课程与验收；`docs/handbook/` 能力地图与最新版使用说明；`specs/` 契约与决策 | 单一事实源，课程文档与代码契约互不重复定义；实践手册不展开契约或源码 |
| 契约变更流程 | SDD：先更新 spec，再实现，最后做一致性核对 | 契约是目标状态，代码向契约看齐 |

## 6. 错误处理原则

- **配置错误**：`load_settings()` 抛出 `ConfigError`，CLI 打印可读提示并退出（退出码 1）。
- **会话选择/加载错误**：`SessionStore.load_existing()` / 列表为空 / 选择无效 / 加载校验失败抛出 `SessionError`；启动阶段输出可读提示并退出（退出码 1），不进入对话、不覆盖原文件。
- **会话保存错误**：`SessionStore.save()` 抛出 `SessionError`；CLI 输出独立错误提示后继续输入循环，内存完整历史保留，目标文件保持旧内容。
- **模型/网络错误**：`LLMClient` 包装为 `LLMError`；无论流式还是非流式，Agent 核心回滚本轮新增历史后上抛，CLI 结束当前渲染并打印错误后继续。摘要请求中的模型错误由上下文管理捕获并转为兜底裁剪。
- **过程事件与渲染错误**：事件回调抛出的普通异常被 Agent 核心隔离并忽略，不改变历史、工具执行、保存或最终回复；渲染器自身异常不影响 Agent 状态，非交互降级仍显示纯文本最终回复。
- **工具业务错误**：工具返回失败 `ToolResult`，由编排层回传给模型解释；路径越界、文件不存在、替换失败均属此类。
- **命令业务结果**：参数错误、不可见控制字符由工具/网关返回失败结果；命令非零退出码默认返回 `Exit code <N>` 失败结果；特殊搜索/比较命令退出码 1 按非错误解释记录在元数据；正常输出与失败输出都作为普通工具结果消息写回，不触发系统级回滚。
- **命令超时 / 启动失败 / 取消**：超时终止进程组并返回 `Command timed out after <seconds>s` 失败结果与部分输出；shell/目录不可用返回 `命令启动失败:` 失败结果；执行期间取消由命令执行器终止进程组、清理后上抛，Agent 回滚本轮历史，命令外部副作用保留。
- **使用者拒绝执行**：不执行工具，由 Agent 核心生成 `ToolResult.failure("用户拒绝执行")`（若确认决定带非空 `feedback`，错误信息为 `"用户拒绝执行: <feedback>"`），使用原调用 ID 写回历史，循环继续，不回滚。
- **参数/未知工具错误**：工具网关统一返回失败 `ToolResult`，不向编排层抛异常。
- **超长工具结果**：`Bash` 先按 30000 字符自身输出上限截断并附 `... [N lines truncated] ...` 标记；工具网关继续对超过 30000 字符的结果截断并标记 `truncated=True`，编排层序列化时保留截断说明；命令自身截断通过 `metadata["bash"]["truncated"]` 展示。
- **超长上下文**：上下文管理按不可拆分消息组摘要或兜底裁剪；单条消息组超预算时整组保留，必要时由模型客户端报错并按模型错误处理。
- **超轮数护栏**：Agent 循环超过 `max_rounds` 时抛出 `AgentError`，保留已配对的调用与结果历史。
- **非法输入**：消息不是字符串或无法进行 UTF-8 编码时，在修改历史前抛出 `ValueError`；非法初始历史在构造 Agent 时抛出 `ValueError`。
- **确认失败**：无确认器、输入结束、中断、确认器异常或无效决定均按拒绝处理（默认拒绝），不触发系统级异常。