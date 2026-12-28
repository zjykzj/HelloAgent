# CLAUDE.md

## Quick Reference(Read First)

- **工程定位**:HelloAgent —— 按《构建 Agent》课程主题 04 实现的可执行命令的工作区 Agent CLI,用 Python 从零实现
- **架构红线**:依赖单向 `helloagent/cli/ → helloagent/(agent / events / approval / startup / session / context) → tools/__init__.py(网关) → 各工具文件`,禁止反向;tools/ 零框架依赖;core 前端无关;确认器通过接口注入;过程事件通过回调发出且不进入历史/会话;会话存储与上下文管理独立;不预留未实现阶段的目录或空壳
- **契约权威**:`specs/`(WHAT:interfaces/、HOW:modules/、Why:architecture.md)——改动契约走 SDD(spec 先行,见 §Spec Maintenance)
- **文档分层**:`docs/build-agent/`《构建Agent》讲 Agent 能力/架构/原理,《能力与边界》给出具体使用者操作、命令、交互与终端示例(不写内部实现);`docs/handbook/`《HelloAgent 实践手册》做能力地图(`capabilities.md`)与最新版使用说明(`usage.md`);`specs/` 定义 HelloAgent 的精确实现契约(含 CLI 交互/输出/错误/校验格式);代码与测试按 specs 实现;实践手册不展开契约或源码(见 §Documentation Layers & Boundaries)
- **验收清单**:`docs/build-agent/04-command-agent/11-assembly-and-testing.md`
- **测试**:`python -m pytest tests/ -v`(假 LLM(含流式) / 假确认器 / 假摘要器 / 事件回调与受控输出流,不调真实 API;必须在项目根目录执行)
- **启动**:`python -m helloagent [--workspace DIR] [-v|--version] [-c|--continue] [-r|--resume [SESSION_ID_OR_SEARCH]] [--fork-session] [--session-id UUID] [--no-session-persistence]`(项目根目录;工作区也可由 `HELLOAGENT_WORKSPACE` 指定;会话目录由 `HELLOAGENT_SESSION_DIR` 指定;上下文预算由 `HELLOAGENT_CONTEXT_TOKENS` 指定)
- **新增工具**:普通纯计算工具在 `tools/` 新文件(函数 + `TOOL = ToolSpec(...)` + `register(TOOL, fn)`),并在 `tools/__init__.py` 中 import;工作区文件工具在 `tools/workspace_tools.py` 中通过 `register_workspace_tools(workspace_root)` 在启动时注册;命令执行工具在 `tools/command_tools.py` 中通过 `register_command_tools(workspace_root, env=...)` 在启动时注册,绑定固定工作区、净化后环境与执行策略;写入类工具与 `Bash` 设置 `requires_approval=True`
- **文档修改先对齐**:修改任何文档(`docs/`、`README*`、`CLAUDE.md`、`specs/` 等)前,必须先与用户对齐修改思路,等用户确认后再实施
- **对齐本地 Claude Code**:涉及与 Claude Code 行为对齐的文档工程/specs 时,先核对本地安装(`claude --version`、`readlink -f "$(command -v claude)"`、包内 `sdk-tools.d.ts` 与实现/`strings`);不足时再查官方文档;在 spec 头部写明参考版本与显式差异;不得凭记忆编造行为或绕过权限/安全限制;详见 §Claude Code Alignment Reference
- **提交语言**:git commit message 与 CHANGELOG.md 一律使用英文;详见 `/maestro:commit`
- **标签与发布**:大版本开发开始时先创建 GitHub `ROADMAP vX.Y.0` issue,检查点完成后更新其阶段/复选框;功能/修复检查点完成后按用户指示提交、创建 annotated tag 并推送;GitHub Release 仅在用户明确指示后创建;详见 §Tagging & Release Workflow

## Project Overview

HelloAgent 是一个学习型 Agent 工程:LLM(DeepSeek,OpenAI 兼容协议)作为编排层,
通过 Function Calling 调用应用层工具;v3.0 在 v2.0 工作区 Agent 之上增加 Claude Code 风格的自动 UUID 会话持久化与上下文压缩,
v3.1/v3.2 在同一能力范围内增强文件工具、审批交互、请求取消、上下文整理与终端事件渲染,
v4.0 在保留上述能力的基础上新增与 Claude Code `Bash` 操作语义对齐的命令执行能力,
v4.1 在同一能力范围内对齐 Claude Code 文件工具、CLI 参数与交互细节,
是一个完整、独立、可运行的、可执行命令的工作区 Agent 程序。

当前能力(v4.1):

- 配置读取与校验:`.env` / 环境变量 / `--workspace`,工作区根目录与上下文预算解析并校验;会话目录可配置为会话根目录;缺失或非法值抛 `ConfigError`;
- LLM 客户端:`complete()` 非流式(含无工具摘要请求复用)与 `stream()` 流式响应;解析文本与 `tool_calls`,流式组装文字增量与工具调用参数片段,非法参数 JSON 降级为 `{}`,失败包装为 `LLMError`;
- 工具契约与网关:`ToolSpec`(含 `requires_approval` 程序侧标记)/ `ToolResult`(含可选展示 `metadata`)、注册、Schema 汇总、确认要求查询、按名调度、统一失败兜底与结果截断(`MAX_RESULT_CHARS=30000`);
- 内置工具:工作区文件工具 `Glob` / `Grep` / `Read`(只读)与 `Write` / `Edit`(需要确认,成功结果带 diff 展示元数据);`Bash` 命令执行工具(需要确认,非交互 shell、会话级 cwd、超时与进程组清理、30000 字符输出截断与环境变量覆盖、退出码语义与 `metadata["bash"]`);保留纯计算工具 `count_words`;
- 权限与审批:确认请求 / 确认结果 / 确认器接口,默认拒绝;`Bash` 确认请求携带操作摘要与完整命令原文(不截断/不改写),终端确认器逐行展示完整命令;无确认器、EOF、中断、异常或回答不明确一律拒绝;确认结果不持久化,恢复历史不恢复授权;
- 会话与上下文:默认自动新建 UUID 会话、按工作区项目子目录存放、版本化会话文件、消息配对校验、原子保存、会话列表与最近会话摘要;支持继续最近会话、按 ID/列表恢复、分叉会话、指定会话 ID 与显式临时模式;恢复/继续/分叉已有会话时在交互终端按正常对话展示格式只读回放(用户提示符+助手 Markdown 正文+只读工具调用/结果块,不伪造历史耗时/确认;非 TTY 保持纯文本用户消息+最终助手正文;不显示角色标签或压缩摘要;运行期事件不持久化、不重放);上下文预算近似 token 估算、只读 `/context` 用量分解、80% 阈值去重提示与自动整理提示、完整轮次自动摘要、压缩检查点持久化与恢复、手动 `/compact`、摘要注入与摘要失败兜底裁剪;
- Agent 循环:系统提示词(含 Bash 使用约定与用户 `!` shell 上下文标签说明)、完整历史(含初始历史)、模型上下文视图、流式优先/非流式回退、多步工具调用、写入/命令执行前确认、拒绝结果配对写回、字符串工具结果原样序列化、最大轮数护栏、失败回滚(不撤销命令副作用),以及只读过程事件(模型请求开始/结束、文本增量、工具调用开始/结束);支持用户 `!` shell mode 的直接执行与自动模型回应;
- CLI:`python -m helloagent [--workspace DIR] [-v|--version] [-c|--continue] [-r|--resume [SESSION_ID_OR_SEARCH]] [--fork-session] [--session-id UUID] [--no-session-persistence]`,默认自动保存 UUID 会话、会话选择器（支持按搜索词过滤）、每轮保存、终端确认器、`exit` / `quit` / `:q` / `:q!` / `:wq` / `:wq!` / EOF、`! <命令>` 用户 shell mode;`/status` 显示版本;交互终端渲染 Claude Code 风格块间距与状态行（临时工作状态、`  Thought for <duration> (ctrl+o to expand)`、`✻ <Verb> for <duration> · done <h:mm AM/PM>`）、文本增量、工具调用块、结果摘要、diff、截断、`!` 命令块、Bash 输出摘要/失败与 Markdown,非交互/注入流只输出纯文本最终回复(用户直接 `!` 命令块除外),`NO_COLOR` 关闭颜色;
- 启动装配:`helloagent/startup.py` 注册工作区文件工具与 `Bash` 命令工具(注入固定工作区、净化后环境与执行策略)、创建客户端/上下文管理/Agent、注入确认器与初始历史;会话选择、加载与保存由 CLI 通过会话存储完成;
- 假 LLM(含流式) / 假确认器 / 假摘要器 / 渲染器与 Markdown 单元测试,以及基于临时工作区与轻量本地命令的确定性命令执行测试。

当前进度与路线见 `docs/handbook/capabilities.md` 与本地 `PLANS/ROADMAP_FUTURE.md`;历史进度见 GitHub issues #1、#3、#4,v4.0 检查点见 GitHub issue #5 (`ROADMAP v4.0.0`,已关闭);架构原理与决策记录见 `specs/architecture.md`;学习文档见 `docs/build-agent/`,能力与使用文档见 `docs/handbook/`。

## Specifications

`specs/` 是契约的权威定义(单一事实源):

- interfaces/(WHAT):工具契约 + 网关协议、审批契约、Agent facade、Agent 过程事件契约、会话与上下文契约
- modules/(HOW):配置、启动装配、LLM 客户端(含流式)、权限与审批、Agent 循环(含事件与流式调用)、CLI 交互层(含事件渲染、Markdown 与降级)、内置工具行为、命令执行、会话与上下文
- architecture.md(Why):定位、架构原则与关键设计决策

| 内容 | 位置 |
|---|---|
| 每次改动都要读:红线、命令、坑 | CLAUDE.md(本文件) |
| 契约权威定义(签名 / 协议 / 语义) | specs/(interfaces/ WHAT、modules/ HOW) |
| 为什么(架构原理、决策记录) | specs/architecture.md |
| 什么时候做(版本范围、开发检查点) | `docs/handbook/capabilities.md`、本地 `PLANS/ROADMAP_FUTURE.md`；历史见 GitHub issues #1/#3/#4,v4.0 见 #5 |
| 怎么学(课程) | `docs/build-agent/`（《构建 Agent》课程，当前主题为 `04-command-agent/`） |
| 看能力、怎么用 | `docs/handbook/`（《HelloAgent 实践手册》：`capabilities.md`、`usage.md`） |
| 怎么验收(场景清单) | `docs/build-agent/04-command-agent/11-assembly-and-testing.md` |

CLAUDE.md 不重复定义契约,只引用;发现重复时以 specs/ 为准并删掉此处副本。

## Documentation Layers & Boundaries

各类产物职责固定,禁止互相混写;课程与代码在能力语义与架构层面对齐,具体产品交互细节以 `specs/` 为权威:

| 产物 | 位置 | 定位 | 负责 | 不负责 |
|---|---|---|---|---|
| 课程文档(《构建Agent》) | `docs/build-agent/` | 面向学习者的 Agent 入门课程,以可运行实现为主线;每个主题锚定一个代码大版本的 Agent 能力范围 | 大版本能力与边界、架构与单元、单元原理、组装/测试/验收;基于 OpenAI/Anthropic 官方资料;能力与边界给出具体使用者操作、斜杠命令、交互回答、快捷键与终端示例(按 Claude Code 可观察操作模型/参考 CLI) | 不绑定本工程内部文件路径、类名、函数名或代码走读;不定义内部协议、持久化格式或精确契约;不承担产品说明书;不随大版本内的小版本优化重写架构与单元原理正文 |
| 实践手册(《HelloAgent 实践手册》) | `docs/handbook/` | 面向使用者与读者的能力地图和最新版本文档 | 能力域全景、当前状态与逐版本路线(可含明确标注的规划项);最新 release 的安装、配置与使用说明 | 不引用 specs、契约或源码;不写代码走读;使用说明不描述未发布功能;不替代课程原理教材 |
| 契约规格(specs) | `specs/` | HelloAgent 代码实现的单一事实源 | 接口与模块契约:精确行为、命令、输出/错误文案、状态转换、持久化格式、失败与测试边界 | 不作为教学课程;不重复课程原理讲解;不描述未实现的未来能力 |
| 代码工程 | `helloagent/`、`tools/`、`tests/`、`README*`、`CHANGELOG.md` | 参考实现与交付物 | 按 specs 实现并通过确定性测试;项目介绍与版本记录 | 不反向定义契约;行为变更必须先更新 specs;不预支未实现结构 |
| 设计笔记(本地) | `CLI_UI_FUTURE.md` 等(不入库/不入站) | 方案探索与未来方向 | 选项、原型、风险与推进建议 | 不构成契约;不进入课程或 specs,除非决定实施 |

文档工程公共配置(站点首页、导航模板、静态资源)位于 `docs/index.md`、`mkdocs.yml` 与 `docs/html/`（含 `css/`、`js/`、`img/`、`overrides/`）。

归属判定:

- 确定或改变**大版本 Agent 能力边界**(新工具类别/命令执行/项目记忆/权限规则/新工作流等)→ 新增或更新对应课程主题(能力与架构),再更新 specs,实现代码与测试,并同步更新能力地图与使用说明;
- **同一大版本内的小版本优化**(实现细节、CLI 命令/排版/展示、事件/流式、错误文案、性能、工具参数增强等,不扩张 Agent 能力边界)→ **不重写课程架构与单元原理正文**;用户可见的操作、交互与终端呈现变化可同步补充到对应主题《能力与边界》;按 SDD 更新 `specs/`,补代码与测试,并同步能力地图、`README*`/`CHANGELOG.md` 与发布时使用说明;
- 小版本中出现值得教学的新原理时,以扩展阅读或后续新主题补充,不重写现有主题主体;
- 方案探索与取舍 → 设计笔记;确定实施后再转为 specs 或课程主题;
- 能力全景与版本规划 → `docs/handbook/capabilities.md`(非规范,可含规划项,状态明确标注);
- 用户使用说明 → `docs/handbook/usage.md` / `README*`,不反向定义契约。

对齐规则:

- 课程与参考实现对齐的是能力语义、架构边界、模块职责、数据流与关键约束;课程《能力与边界》可展示具体 CLI 操作、交互与终端示例并对齐 Claude Code 可观察操作模型;精确输出/错误/退出码/校验规则以 `specs/` 为权威;
- **课程主题与大版本能力范围绑定**:每个主题定义一个代码大版本的 Agent 能力范围;同大版本下的小版本只做实现与交互优化,不扩张能力边界,不重写架构与单元原理正文;用户可见操作、交互与终端呈现优化可同步补充到《能力与边界》;小版本精确契约与增强记录在能力地图、specs、代码与发布文档中;
- 同一精确规则只保留一处权威定义:精确契约以 `specs/` 为准,课程只描述行为与原理及示意示例;发现重复或冲突时以 specs 为准并收敛课程中的副本;
- 《HelloAgent 实践手册》只做能力导航与最新版用法说明,不引用具体 `specs/` 或代码片段;能力地图可描述规划项,使用说明只描述最新 release;
- 课程文档规范见 `specs/spec_course_docs.md`;契约修改遵循 SDD(见 §Spec Maintenance)。

### Claude Code Alignment Reference（本地参考）

**行为对齐原则**：

- 本工程涉及的功能以本地 Claude Code 为行为基准（当前基线 2.1.289）：能力语义、操作流程、常用斜杠命令与交互体验优先复刻 Claude Code 的可观察行为，不自行设计简化版或“玩具式”的替代操作；
- 不要求产品级全覆盖，也不要求某个功能的全部操作都实现；但已纳入阶段范围的常用操作应尽量完整（尤其常用 slash commands），省略或暂不支持的具体操作必须在相应 spec 中列为显式差异；
- 只复刻可观察行为与操作模型，不复制 Claude Code 的源码、专有提示词、品牌/图标或内部实现；不绕过其权限/安全限制；无法在本地验证的行为不得凭记忆编造；
- 每阶段涉及的 Claude Code 参考版本、核对方式与显式差异写入相关 spec 头部；课程文档保持独立，不绑定精确终端 UI 或输出文案。

当课程主题或 spec 明确声明“对齐 Claude Code”时,按以下步骤获取参考依据(当前基线:本地 Claude Code CLI 2.1.289):

1. **确认版本**:`claude --version`,并把版本号写入相关 spec 的参考基准说明;
2. **定位本地安装**:`readlink -f "$(command -v claude)"` 找到全局包目录;工具参数 schema 优先读取包内 `sdk-tools.d.ts`(当前位于 `<npm-global>/lib/node_modules/@anthropic-ai/claude-code/sdk-tools.d.ts`);默认值、超时、输出截断、目录回读、退出码语义、确认交互等运行时行为通过包内实现文件与 `strings` 核对;
3. **验证方式**:优先只读静态核对;可在不越权的前提下做本地命令行模拟。若权限/安全策略拒绝,不得绕过,改用静态证据或官方文档;
4. **记录来源与边界**:spec 头部写明参考版本;与 Claude Code 不一致或暂不支持的能力(如 v4 的后台任务、沙箱、权限规则、超大输出落盘)必须在 spec 中列为显式差异,而不是暗示已对齐;
5. **不得拍脑袋**:本地信息不足时再查官方文档/网络检索并说明依据;无法确认的行为不写成 Claude Code 既有行为;
6. **计划文档不入库**:对齐对照表等探索记录放在本地 `PLANS/`(如 `PLANS/V4_PLAN.md`),提交内容只保留澄清后的课程/specs。

## Architecture

依赖方向(单一事实源在 specs/modules/index.md):

```
helloagent/cli/ → helloagent/(agent / events / approval / startup / session / context) → tools/__init__.py(网关) → 各工具文件
```

硬约束:

1. **依赖单向,禁止反向**:tools/ 内工具文件不 import helloagent/;编排层不 import 具体工具文件(通过 `tools` 包公开的网关/注册接口)
2. **tools/ 零框架依赖**:工具 = 函数 + ToolSpec 元数据,对 LLM 无感知
3. **core 前端无关**:CLI 只消费 Agent facade、过程事件、审批契约与会话存储接口,核心不依赖任何前端;事件回调由 CLI 在 `chat(..., on_event=...)` 传入,回调异常被隔离,渲染不改变核心状态
4. **权限与审批独立**:`helloagent/approval.py` 不依赖 CLI、模型客户端、会话存储或具体工具
5. **会话与上下文独立**:`helloagent/session.py`、`helloagent/context.py` 不依赖 CLI、Agent 核心或具体模型客户端;`context.py` 只通过 `Summarizer` 协议调用摘要能力
6. **核心不读写会话文件**:Agent 只维护完整历史、通过 `ContextManager.build` 构造模型上下文视图、发出只读过程事件并提供不含系统指令的完整历史快照
7. **工作区固定**:文件工具只接受启动时注入的工作区根目录,不接受模型传入的根目录;命令执行工具接收同一固定工作区根目录作为初始 cwd 与越界重置目标,不接受模型传入工作目录;命令执行不是沙箱,工作区不是路径边界
8. **不预支未来结构**:不创建未实现功能的目录或空壳
9. **v4.0 边界**:无后台任务/`run_in_background`、无容器/OS 沙箱与 `dangerouslyDisableSandbox`、无 allow/ask/deny 权限规则或“不再询问”、无命令白名单、无交互式 TTY 命令、无超大输出落盘文件、无 shell profile/alias 继承、无网络工具、无文件删除工具、无模型内部思考展示、无完整 TUI、无项目记忆注入、无向量记忆/RAG/MCP、无多 Agent、无会话搜索/重命名/删除/云同步、无会话级授权

数据流:CLI 选择/恢复/分叉会话并加载初始历史、在提示符前展示恢复历史 → 用户消息入完整历史 → 循环(上下文视图构造(按需摘要/裁剪) → 模型请求(`stream` 优先，否则 `complete`) → 事件回调发出请求开始/文本增量/结束 → tool_calls 解析 → 需要确认则请求确认 → 网关调度工具(文件工具或 `Bash` 命令执行) → 工具事件与结果回传)
→ 最终文本答复 → 交互入口渲染过程/最终回复(非交互流仅纯文本最终回复)并保存当前完整历史;拒绝执行则生成失败工具结果写回历史后继续循环;事件不写入历史/会话/步骤记录;`Bash` 的运行期 cwd 不写入历史或会话文件。详见 docs/build-agent/04-command-agent/ 与 specs/modules/spec_agent_loop.md。

## Critical Implementation Details

1. **Agent 循环**(helloagent/agent.py):`Agent(llm, *, max_rounds=10, workspace_root=None, system_prompt=None, approver=None, initial_history=None, context_manager=None)`;
   `chat(message, *, on_event=None)` 校验消息可 UTF-8 编码与 `on_event` 可调用后记录起点并追加 user 消息;`on_event=None` 时无事件开销;
   `initial_history` 为非系统消息,构造时用 `validate_messages` 校验并深拷贝;完整历史首条为系统指令,其后为初始历史与本轮真实消息;
   循环最多 `max_rounds` 轮:每轮用 `context_manager.build(...)` 构造模型上下文视图,发出 `ModelRequestStarted(round_index, message_count)`;若模型后端有可调用的 `stream(messages, tools, on_text_delta=None)` 则优先调用并把非空文字片段转发为 `TextDelta`,否则调用 `llm.complete(messages, tools)`;成功后发出 `ModelRequestFinished(round_index, duration_seconds, has_tool_calls)`;
   追加 `reply.raw`;有 `tool_calls` 则逐个处理:
   查询 `tools.registry.requires_approval(name)`,在确认/执行前发出 `ToolCallStarted(call_id, name, arguments=参数深拷贝, requires_approval)`;
   需要确认时调用 `helloagent.approval.request_approval(...)`,允许则调用网关并记录 `approval="approved"`(计时),拒绝则生成 `ToolResult.failure("用户拒绝执行")` 并记录 `approval="denied"`(耗时 `0.0`);
   不需要确认则直接调用网关并计时,`approval="not_required"`;
   结果产生后发出 `ToolCallFinished(call_id, name, arguments=深拷贝, result=结果深拷贝, approval, duration_seconds)`;事件回调普通异常被隔离忽略,事件不写入历史/步骤/会话;
   每个调用记录 `ToolCallRecord(call_id, ..., approval)` 并追加 `role=tool` 消息;无工具调用返回 `AgentResponse(text, steps)`。
   用户 shell mode:`run_user_shell(command)` 直接调用已注册 `Bash` 工具网关(不经过确认/模型/事件/历史)并返回 `ToolResult`;`chat_user_shell(command, result, *, on_event=None)` 用 `format_shell_context` 追加 `<bash-input>...</bash-input>\n<bash-stdout>...</bash-stdout><bash-stderr>...</bash-stderr>` 的 user 消息后运行模型循环,回滚仅删除 shell 上下文之后新增的模型消息;系统提示词说明这些标签表示用户已亲自执行、无需再次确认或重复执行。
2. **完整历史与快照**:`history()` 返回含 system 的完整历史深拷贝;`conversation_messages()` 返回不含 system 的完整对话消息深拷贝,供 CLI 保存;摘要/裁剪只出现在模型上下文视图,不写回完整历史;确认结果、过程事件、流式片段与展示元数据不写入快照。
3. **失败回滚**:循环内任何系统级异常(含模型错误/流式中断与上下文构造未预期异常)以及 `KeyboardInterrupt` 取消执行 `del self._history[start:]` 回滚本轮新增消息后上抛,保留初始历史与之前轮次;未完成步骤不补发成功结束事件;
   超过最大轮数在循环外抛 `AgentError`,已写入的调用与结果保持配对;使用者拒绝属于工具业务失败,不回滚;摘要失败由 context 内部兜底裁剪,不触发回滚。
4. **LLM 客户端**(helloagent/llm.py):`complete(messages, tools)` 非流式(摘要请求复用);`stream(messages, tools, on_text_delta=None)` 流式(`stream=True`);请求字段为 `model`、`messages`,工具列表非空时附加 `tools` 与 `tool_choice="auto"`,为空时不附加;
   流式按增量累积文字并在非空片段时同步回调 `on_text_delta`(回调异常不包装为 `LLMError`),按 `index` 累积工具调用 `id`/`name`/`arguments` 片段,结束后组装完整 `ModelReply` 与非流式同形;流式失败统一包装 `LLMError` 不返回半成品;
   `tool_calls` 参数非法 JSON 或非对象时降级为 `{}`,并规范化 `raw` 中的 arguments。
5. **配置**(helloagent/config.py):`Settings` 为不可变数据类,字段为 `api_key`、`base_url`、`model`、`max_rounds`、`workspace_root`、`session_dir`、`context_tokens`;
   `load_settings(env=None, *, workspace=None)` 无参时加载 `.env` 后读环境变量,传入 `env` 时只读该映射;
   `workspace` 参数优先于 `HELLOAGENT_WORKSPACE`,再默认当前目录;工作区必须存在且为目录,解析为绝对路径;
   `HELLOAGENT_SESSION_DIR` 默认 `~/.helloagent/sessions`,作为会话根目录,其下按工作区哈希建立项目子目录,解析为绝对路径,已存在但不是目录报 `ConfigError`;
   `HELLOAGENT_CONTEXT_TOKENS` 默认 `32000`,必须为正整数;缺失 API Key、非法格式或无效工作区抛 `ConfigError`。
6. **网关兜底**(tools/registry.py):`call()` 处理未知工具 → `未知工具:`;非 dict 参数或 TypeError → `参数错误:`;其余异常或非 `ToolResult` 返回值 → `工具执行失败:`;一律返回 `ToolResult(ok=False)`,不抛异常;合法结果超过 `MAX_RESULT_CHARS`(30000) 时截断并置 `truncated=True` 并保留 `metadata`;`requires_approval(name)` 查询确认要求(未知工具返回 False);`schemas()` 不暴露程序侧标记。
7. **工具结果序列化**(helloagent/agent.py `_serialize`):成功且 `data` 是字符串 → 原样使用(不 JSON 转义,用于 Bash 输出与占位符,含网关截断文本);成功且 `data` 非字符串 → JSON(失败退化为 str);失败 → `"错误: {error}"`;若 `result.truncated` 为真且文本尚无标记,追加截断标记 `...[已截断]`;`ToolResult.metadata`(含 `metadata["bash"]`)不参与序列化,不进入历史/会话。
8. **系统提示词**(helloagent/agent.py `build_system_prompt`):角色 + 工作区根目录 + 平台 + 工具使用规则(`Glob`/`Grep`/`Read`/`Write`/`Edit`/`count_words`/`Bash` 使用约定:文件工具优先、cwd 持久但 shell 状态不持久、非交互无 TTY、`description`、`timeout` 默认 120000 最大 600000 可被环境变量覆盖、逐次确认、非沙箱边界);每次启动重新生成,不读取 `CLAUDE.md` 或项目记忆文件,也不从会话文件恢复。
9. **权限与审批**(helloagent/approval.py):定义 `ApprovalRequest`(含 `preview` 与 `command` 字段) / `ApprovalDecision`(含 `reason` 与可选 `feedback`) / `Approver` 协议;`build_approval_request` 为 `Write` / `Edit` 生成操作摘要、解析展示用目标路径,并按参数生成截断到 160 字符的 `preview`(`Write` 内容预览、`Edit` 替换前后预览,不读取文件);对 `Bash`,摘要优先取去除首尾空白的非空 `description`,否则为 `执行命令`,`command` 为完整命令原文(不截断、不改写、不折叠换行),`target_path`/`preview` 为空;`request_approval` 在无确认器、EOF/KeyboardInterrupt、异常、无效结果或 `allowed=False` 时一律返回拒绝并保留 `feedback`;每次调用独立确认,不缓存决定,不读写会话文件。
10. **工作区文件工具**(tools/workspace_tools.py、tools/paths.py):`resolve_workspace_path(root, requested, *, require_absolute=False)` 校验非空字符串路径、解析符号链接、按路径层级确认位于根目录内;越界抛 `WorkspacePathError`,工具返回失败结果;`Glob`(`pattern`/`path`,返回 `filenames`/`truncated`) / `Read`(`file_path` 绝对路径、`offset`/`limit`,返回 `cat -n` 带行号内容) / `Grep`(正则搜索、路径/类型过滤、输出模式、上下文与结果上限) 只读(`requires_approval=False`);`Write`(`file_path`/`content`) / `Edit`(`file_path`/`old_string`/`new_string`/`replace_all`) 写入(`requires_approval=True`),通过启动注册时共享的 `FileSnapshotTracker` 要求修改已存在文件前先 `Read` 且内容未在读取后被外部修改(新建文件除外,成功后更新快照;状态仅内存,不跨重启/会话恢复保留),并以同目录临时文件 + `os.replace` 原子写回(失败清理临时文件、保留旧文件),`Edit` 默认仅在原文唯一匹配时替换、`replace_all` 时替换全部匹配;成功结果附带 `metadata={"diff":{"path","before","after"}}`(新建 `before=None`),供 CLI 渲染差异,不进入模型/历史/会话;文件工具不询问用户、不依赖 helloagent,通过 `register_workspace_tools(root)` 在启动时以固定根目录注册。
11. **会话存储**(helloagent/session.py):`SessionError(ValueError)`;`validate_session_id` 只接受规范小写 UUID(`str(uuid.UUID(id)) == id`);`validate_messages` 深拷贝并校验非 system 消息角色、字段与工具调用/结果配对;`CompactionState(covered_message_count, summary, updated_at)` 与 `SessionData(messages, compaction)`;`SessionStore(session_dir)` 的 `project_dir(workspace_root)` 使用工作区解析路径 SHA-256 前 16 位作为项目子目录;`exists` 检查文件是否存在;`load` 缺失返回空 `SessionData`、`load_existing` 缺失抛 `SessionError`;`save(session_id, workspace_root, messages, compaction=None)` 校验旧文件、保留 created_at、更新 updated_at,写入 version=2(兼容读取 version=1) 并校验压缩检查点覆盖范围与工具调用边界,项目目录内临时文件 + `os.replace` 原子替换,失败清理临时文件并保持旧文件;`list_sessions` 跳过临时/非法/损坏/其他工作区文件并按 `updated_at` 降序(同时间按 ID 升序)返回 `SessionSummary(session_id, created_at, updated_at, message_count, preview)`，`latest_session` 返回首项或 None;不提供跨进程锁。
12. **上下文管理**(helloagent/context.py):`ContextManager(max_tokens=32000, summarizer=None, compaction=None)`;`CompactionError`;`WARNING_PERCENT = AUTO_COMPACT_PERCENT = 80`;`estimate_text_tokens` 与 `estimate_payload_tokens`;`ContextBreakdown` 与只读 `describe(*, system_prompt, messages, tools=None)`(按当前检查点估算系统/摘要/工具/消息四项并返回保留与覆盖条数,四项之和等于 `used_tokens`,`remaining_tokens=max(0,max-used)`,不触发摘要/压缩/裁剪、不修改 `compaction` 或 `last_usage`);`build(...)` 先按当前压缩检查点构造 `system(含摘要)+messages[covered:]`;估算低于 80% 阈值返回;达到阈值时只对剩余消息中的较早完整轮次逐轮增量摘要,低于阈值或所有较早轮次摘要且当前轮次不超硬预算时提交 `CompactionState(covered,summary,utc_now())`;摘要失败/缺失且超硬预算进入只读兜底裁剪(保留最新用户消息与最新工具调用组,追加 `更早的对话因长度限制已省略。`),未超硬预算则保留原视图不提交检查点;所有较早轮次摘要后当前轮次仍超硬预算则提交检查点并只读裁剪当前轮次;`compact(messages, *, instructions=None)` 手动摘要已有摘要+剩余消息并把覆盖范围设为全部消息,可选 `instructions` 去除首尾空白后作为 `压缩要求:` 前缀写入每批摘要请求,无内容/无摘要器/失败抛 `CompactionError` 且不改旧检查点,非字符串 `instructions` 抛 `ValueError`;`last_usage` 记录 `ContextUsage`;摘要请求分批且不带工具说明;`LLMSummarizer(llm)` 返回 `reply.text`。
13. **启动装配**(helloagent/startup.py):`build_agent(settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None, context_manager=None)` 注册工作区文件工具与 `Bash` 命令工具(`register_command_tools(settings.workspace_root, env=净化后环境)`),净化环境移除 `DEEPSEEK_API_KEY` 以及任何值等于 `settings.api_key` 的环境变量;缺省创建 `LLMClient(settings)`,缺省创建 `ContextManager(max_tokens=settings.context_tokens, summarizer=LLMSummarizer(backend), compaction=initial_compaction)`,创建 `Agent(...)`;同时提供 `context_manager` 与 `initial_compaction` 抛 `ValueError`;不再加载会话;同一进程重复装配会因工具重名抛 `ValueError`。
14. **CLI**(helloagent/cli/main.py):`main(argv=None)` 解析 `--workspace DIR`、`-v/--version`、`-c/--continue`、`-r/--resume [SESSION_ID_OR_SEARCH]`、`--fork-session`、`--session-id UUID`、`--no-session-persistence` 并校验冲突(冲突时 argparse 退出码 2);`-v/--version` 直接输出 `HelloAgent v<version>` 返回 0，不加载配置/会话;`load_settings` 后由 `_select_session` 创建 `SessionStore` 并选择会话:默认生成 UUID 新会话;`--continue` 取 `latest_session` 并 `load_existing`;`--resume ID` 调 `load_existing`;`--resume` 非 UUID 值按会话 ID/预览搜索过滤，无 ID 用 `list_sessions` 分页打印列表（每页 5 条，显示更新时间/创建时间/消息数/预览）并由 `input()` 选择（空行选本页第 1 项；支持当前页编号、完整会话 ID、唯一 ID 前缀、多页 p/n 翻页；前缀不唯一报错）;`--fork-session` 生成新 UUID 保留旧历史;`--session-id` 校验 UUID 且文件不存在;`--no-session-persistence` 不创建 store;选择/加载 `SessionError` 输出 `会话错误: ...` 并返回 1;创建 `TerminalApprover`,调用 `build_agent`;启动信息：非 TTY 输出原有单行 `HelloAgent · <model> · <workspace_root>[ · 会话: <session_id>]`，交互 TTY 输出 Claude Code 风格三行横幅（`▐▛███▛█`/`HelloAgent vX.Y.Z`、`model · 会话: .../临时会话`、`~/...` 或绝对工作区路径）并加两个空行;若 `session_data.messages` 非空,交互 TTY 用 `TerminalRenderer.render_history(messages, prompt=❯ )` 按实时格式只读回放（提示符、`●` Markdown 正文、只读工具调用/结果块，无伪造耗时/确认），非 TTY 仍用 `helloagent/cli/transcript.py` 纯文本回放用户消息+最终助手正文;新建会话不输出历史;默认自动保存模式下每轮 Agent 调用结束后调用 `store.save(session_id, workspace, agent.conversation_messages(), agent.conversation_compaction())`;`run_chat(..., save_session=None, status_provider=None)` 的保存回调接收 `(messages, compaction)`，捕获 `SessionError` 输出 `会话保存错误: ...` 并继续;正常回答与错误路径不再输出每轮 `上下文:` 行，而是按最近 `context_usage()` 输出 `摘要失败，已按组裁剪。`（fallback）或 `上下文已自动整理。`（compacted），达到 80% 时仅在尚未告警时输出一次 `⚠ 上下文已使用 <percent>%；可输入 /compact 手动压缩，接近上限时会自动整理上下文。`（千分位 + 四舍五入，用量回落或 `/compact` 成功重置警告状态；TTY 支持颜色时使用 ANSI 样式）;斜杠命令 `/help`、`/status`、`/context`、`/compact [指令]`、`/exit`、`/quit` 本地处理不发送给模型，未知 `/xxx` 报错，`/status` 展示版本/模型/工作区/会话/压缩检查点（不再展示上下文用量或实际输入 token），`/context` 只读调用 `Agent.context_breakdown()` 输出系统指令/工具说明/压缩摘要（按需）/会话消息/剩余与最近实际输入（按需）分解，不支持时输出 `错误: 当前 Agent 不支持上下文查看`，`/compact [指令]` 把可选指令传给 `Agent.compact(instructions=...)`，成功输出 `已压缩上下文。` 并立即保存检查点（不输出额外用量行、重置警告状态），失败输出 `错误: ...` 保持旧检查点;`helloagent/cli/terminal_approver.py` 展示确认提示(工具名、操作摘要、目标路径、`preview` 预览、`允许执行？[y/N]（拒绝可输入 n <原因>） `),仅 `y`/`yes` 允许,`n <原因>` 拒绝并携带 `feedback`(≤200 字符),默认拒绝,EOF/Ctrl-C 返回拒绝;`helloagent/cli/terminal_style.py` 统一 TTY/ANSI 判定与样式;
    CLI 启动时条件导入 GNU `readline`;非交互/注入流提示符 `› ` 与纯文本，交互 TTY 提示符 `❯ ` 并在输入前同时绘制上下两条终端宽度分隔线（光标定位回提示符后；空输入清行重绘提示符、保留分隔线；非空提交后光标移到下分隔线下方）；默认路径使用 ANSI 提示符样式，`NO_COLOR` 不使用颜色/样式仍保留必要光标定位；`input("")` 保留行编辑与方向键；`run_chat()` 负责空行忽略、`exit`/`quit`/EOF 退出;捕获 `LLMError` / `AgentError` / `ValueError` 时先 `renderer.abort_turn()`,输出 `错误: ...` 后继续;`agent.chat()` 或 `/compact` 期间的 `KeyboardInterrupt` 取消当前操作，输出换行与 `已取消当前请求。` 后回到输入循环（`chat()` 取消后保存回滚状态，`/compact` 取消保持旧检查点）。
   `run_chat()` 构造 `TerminalRenderer(out, interactive=(input_fn is None and output is None and is_tty(out)), color=supports_color(out) if interactive else False)`，调用 `agent.chat(message, on_event=renderer.on_event)`，正常返回时调用 `renderer.finish_turn(response.text)`；交互终端按 `helloagent/cli/renderer.py` 渲染 Claude Code 风格块间距与状态行：顶层 block 之间恰好一个空行（用户输入、shell 块、处理摘要、助手正文、工具调用块、回合结束状态），`ModelRequestStarted` 不写持久行，live TTY 通过 `InteractiveTranscript` 的 `write_ephemeral/clear_ephemeral` UI 通道显示临时 `✻ <Verb-ing>…`（不进入 transcript blocks），每轮首次可见正文前或 `ModelRequestFinished` 时输出 dim/italic `  Thought for <duration> (ctrl+o to expand)`（耗时最小 1s，按 Claude duration 格式），`finish_turn` 输出一次 dim `✻ <Verb> for <duration> · done <h:mm AM/PM>`（动词按轮循环 `Sautéed`→`Baked`→…）；文本增量/兜底回复、工具调用块、结果摘要、diff/截断与颜色；`Bash` 工具头优先显示 `description`（折叠空白、截断 160 字符）否则命令摘要，结果按保存文本显示首行摘要/详情、解释文本或 `（无输出）`、截断标记与耗时，失败保留首行错误并展示输出详情；`helloagent/cli/markdown.py` 流式渲染标题/粗体/行内代码/代码块/列表/表格；非交互/注入流/`TERM=dumb` 只输出纯文本最终回复（临时忽略所有事件，不输出 ANSI/过程块/Markdown；但用户直接 `!` shell mode 的命令块与结果块在两种模式下都输出纯文本）；`NO_COLOR` 关闭颜色但保留可读结构；渲染器/事件回调异常不影响 Agent 状态与最终回复。`TerminalApprover` 对 `Bash` 请求输出 `命令:` 并逐行前缀两个空格展示完整命令原文(空命令显示 `  （空）`,不截断、不改写、不显示目标/预览),非 Bash 保持原目标/预览展示。`run_chat()` 对以 `!` 开头的输入（非交互）或交互 shell mode 走用户 shell mode：去掉 `!` 取命令，空命令报 `错误: 命令不能为空`，先 `renderer.start_shell_command(command)`（交互 live 用 transcript.start_shell），调用 `agent.run_user_shell(command)`，`renderer.finish_shell_command(result)`（live 用 transcript.finish_shell），再 `renderer.start_turn()` 并自动调用 `agent.chat_user_shell(command, result, on_event=renderer.on_event)`；模型失败/中断回滚模型消息但保留 shell 上下文并照样保存；历史回放用 `parse_shell_context()` 识别 shell 上下文字符串为 `! 命令` + `⎿` 只读块，非 TTY transcript 输出可读命令/输出。
   `helloagent/cli/interactive.py` 提供交互 TTY 的 `RawLineEditor`（cbreak 行编辑、`Prompt`/`bash` 模式切换：空输入 `!` 不写入 buffer 而切换为洋红 `! ` 提示符/洋红分隔线/`! shell mode` 提示，空 buffer 的 Backspace/Esc/Ctrl+U 返回 prompt，支持方向键/Home/End/Ctrl+U/Ctrl+W/Ctrl+D/Ctrl+C/Ctrl+O，退出恢复 termios）与 `InteractiveTranscript`（保存初始 `initial_output`、text blocks、shell blocks 与 pending 输出；每个 block 以空行结尾，`add_initial/add_text/flush_pending/finish_shell` 规范化空行；`write_ephemeral/clear_ephemeral` 显示/清除 `\r\x1b[2K` 临时状态且不进入 blocks；新 `!` 开始时清屏重绘、将旧 shell block 折叠为 above-the-fold 3 行/4 行规则 + `    … +N lines (ctrl+o to expand)`，Ctrl+O 切换全局展开；最新 shell block 默认完整展开）；`TerminalRenderer.format_shell_block` 实现按 `max(columns-10, 10)` 显示宽度折行与以上折叠规则；交互 live TTY 需同时满足 `input_fn/output` 未注入、stdout TTY 且 `sys.stdin.isatty()`，其他情况保持原 append-only/注入测试路径。`main()` 在 TTY 下将启动横幅与恢复历史渲染到 `_TTYCapture` 后作为 `run_chat(..., initial_output=...)` 纳入 transcript blocks。
15. **命令执行**(tools/command_runner.py、tools/command_tools.py):`CommandRunner(workspace_root, *, env=None, shell=None, default_timeout_ms=120000, max_timeout_ms=600000, max_output_chars=30000)` 持有会话级 `cwd`(初始为解析后的固定 `workspace_root`,仅运行期状态,不写入历史/会话);每条命令经系统 shell 以非交互方式执行(`stdin=DEVNULL`、无 TTY、独立进程组),成功退出时回读 `pwd -P`,位于工作区内则保留 cwd,越界/失效则重置为工作区并追加 stderr `Shell cwd was reset to <root>`,失败/超时不更新 cwd;shell 环境变量、别名、函数不跨命令保留;超时先 SIGTERM 再宽限约 0.5 秒后 SIGKILL 整个进程组,保留部分输出;stdout 去开头空白行与末尾空白、stderr 去首尾空白后按序用 `\n` 合并,超过 `max_output_chars` 截断并追加 `\n\n... [N lines truncated] ...`(总长不超过上限,`truncated` 记录在 `metadata["bash"]` 而非网关标志);退出码 0 成功,非零默认失败 `Exit code <N>` + 输出,退出码 1 对 `grep`/`rg`/`egrep`/`fgrep`/`findstr`/`find`/`diff`/`fc`/`test`/`[`/`git diff`/`git grep` 按特殊解释返回成功;`Bash` 参数校验 `command`(拒绝除 `\n`/`\r`/`\t` 外 Unicode Cc 控制字符)、`timeout`(有限正数,超上限钳制)、`description`(字符串);超时错误 `Command timed out after <seconds>s`;成功空输出 `(Bash completed with no output)`;`metadata["bash"]` 记录 `description`/`exit_code`/`timed_out`/`truncated`/`timeout_ms`/`timeout_clamped`/`return_code_interpretation`;命令启动失败返回 `命令启动失败: <原因>`;`Bash` 为 `requires_approval=True`,非沙箱,不 import helloagent;模型 `Bash` 与用户 `!` shell mode 共享同一个已注册 `Bash` 工具实例与 `CommandRunner` cwd。
16. **内置工具登记**:`tools/__init__.py` 显式 import `count_words` 完成导入即注册,并导出 `register_workspace_tools` 与 `register_command_tools`;启动装配注册 5 个文件工具与 1 个 `Bash` 命令工具;内置工具集合为 `count_words` + 5 个文件工具 + `Bash`。
17. **过程事件**(helloagent/events.py、helloagent/agent.py):`ModelRequestStarted(round_index, message_count)`、`TextDelta(text)`、`ModelRequestFinished(round_index, duration_seconds, has_tool_calls)`、`ToolCallStarted(call_id, name, arguments, requires_approval)`、`ToolCallFinished(call_id, name, arguments, result, approval, duration_seconds)`；事件按同步顺序在模型轮次/工具调用阶段发出，参数/结果以深拷贝快照隔离；`Agent.chat(..., on_event=...)` 捕获并忽略回调普通异常；事件不写入历史、步骤记录或会话文件；摘要请求/`compact()` 不产生过程事件；工具开始事件早于确认，拒绝调用也发出结束事件（`approval="denied"`, duration `0.0`）。

## Development Commands

| Command | What It Does |
|---------|--------------|
| `python -m pytest tests/ -v` | 全量单测(假 LLM / 假确认器 / 假摘要器,不调真实 API) |
| `python -m pytest tests/test_config.py -v` | 配置与工作区/会话目录/上下文预算校验单测 |
| `python -m pytest tests/test_llm.py -v` | LLM 客户端非流式/流式解析、工具调用片段组装与错误包装单测 |
| `python -m pytest tests/test_tools.py -v` | 工具契约、网关、截断/元数据与 `count_words` 单测 |
| `python -m pytest tests/test_command_runner.py -v` | 命令执行单元：cwd 持久化/重置、非交互、超时与进程组清理、输出截断、退出码解释与中断清理单测 |
| `python -m pytest tests/test_command_tools.py -v` | `Bash` 工具 schema、参数校验、结果/meta 映射、超时与网关接入单测 |
| `python -m pytest tests/test_workspace_tools.py -v` | 工作区文件工具单测 |
| `python -m pytest tests/test_paths.py -v` | 工作区路径边界校验单测 |
| `python -m pytest tests/test_approval.py -v` | 权限与审批单测 |
| `python -m pytest tests/test_session.py -v` | UUID 校验、项目目录、会话列表/最近会话、消息校验、压缩检查点、原子保存与加载错误单测 |
| `python -m pytest tests/test_context.py -v` | token 预算、分组、自动摘要、压缩检查点、手动 compact、只读用量分解与兜底裁剪单测 |
| `python -m pytest tests/test_agent.py -v` | Agent 循环、初始历史、上下文视图、确认流程、过程事件/流式回退与异常隔离单测 |
| `python -m pytest tests/test_startup.py -v` | 启动装配与上下文/摘要器注入单测 |
| `python -m pytest tests/test_cli.py -v` | CLI 默认自动会话、继续/恢复/选择/分叉、斜杠命令（含 `/context`）、`/compact`、阈值提示、每轮保存、终端确认器与交互渲染集成单测 |
| `python -m pytest tests/test_renderer.py -v` | 事件渲染、块间空行与 Claude 状态行、工具摘要、diff/截断、shell block 折叠、颜色与非交互降级单测 |
| `python -m pytest tests/test_interactive.py -v` | 交互 shell mode 输入状态、提示框样式与 transcript 折叠/Ctrl+O 重绘单测 |
| `python -m pytest tests/test_markdown.py -v` | 流式 Markdown 标题/粗体/行内代码/代码块/列表/表格与颜色降级单测 |
| `python -m helloagent --workspace /path/to/workspace` | 启动交互式有记忆的 Agent CLI（默认自动保存 UUID 会话） |

全部检查:`python -m pytest tests/ -v`

注意:以上命令必须在项目根目录执行(`python -m` 把当前目录加入 sys.path,绝对导入依赖它)。

### 安装

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest
cp .env.example .env              # 填入 DEEPSEEK_API_KEY(必需;.env 不入库)
```

## Tagging & Release Workflow

**Roadmap issue（大版本）**：每个新大版本开始开发前在 GitHub 创建新的 `ROADMAP vX.Y.0` issue（不复用旧大版本 issue），记录确认的范围决策、阶段 tag 线（`vX.Y.0-alpha.N`）与开发检查点复选框；每个检查点按“实现 → 测试通过 → 提交 → annotated tag → 推送代码与 tag（不创建 GitHub Release）→ 更新 issue”更新；正式发布后关闭 issue。小版本/补丁不单独新建 ROADMAP issue，除非用户明确要求。

1. **检查点标签**:功能或修复达到检查点且测试通过后,按“短分支提交 → ff 合并到 `main` → 删除分支”完成 commit;随后按用户指示创建 annotated tag 并推送(GitHub Release 仅在用户明确指示后创建)。
2. **推送与记录**:推送 `main` 和对应 tag;升级/发布记录同步更新 `CHANGELOG.md`、`README*`、`docs/handbook/` 与路线说明。
3. **发布例外**:任何 tag/GitHub Release 都必须由用户明确指示;实现完成后不得自行发布。
4. **完成前验证**:报告推送完成前,必须确认 `git tag --points-at HEAD` 指向本次提交,且 `git ls-remote --tags origin` 中能看到该 tag。
5. **docs-only 提交**:除非用户明确要求单独打 tag,否则随下一个检查点 tag 一并发布。

## Maestro Configuration

{{AI_MODEL_NAME}} = deepseek-flash[1m]
{{AI_MODEL_EMAIL}} = noreply@deepseek.com
{{REPO_URL}} = https://github.com/zjykzj/HelloAgent
{{PACKAGE_NAME}} = none

### Version Bump Locations

| # | File | Field |
|---|------|-------|
| 1 | `CHANGELOG.md` | `## [X.Y.Z] - YYYY-MM-DD` section header |
| 2 | `helloagent/__init__.py` | `__version__` |

## Known Gotchas

### [!] 运行方式

1. **必须在项目根目录运行**:`python -m helloagent` 与 `python -m pytest` 依赖根目录在 sys.path;换目录会 `ModuleNotFoundError`。

### [!] 工具注册

2. **显式登记**:普通工具新增后必须在 `tools/__init__.py` 中 import;工作区文件工具由启动装配调用 `register_workspace_tools(workspace_root)` 注册;命令执行工具由启动装配调用 `register_command_tools(workspace_root, env=净化后环境)` 注册;工具名全工程唯一,重名注册抛 `ValueError`。测试通过 `tests/conftest.py` 自动隔离工具注册表。新增工具后更新测试中精确断言工具集合的用例。
3. **根目录不接受模型参数**:文件工具通过闭包绑定启动时传入的 `workspace_root`;模型只能在 `path` 参数中给出工作区内路径;`Bash` 绑定同一固定工作区作为初始 cwd 与越界重置目标,模型不能传入 cwd 或根目录。

### [!] 配置与会话

4. **API key 缺失即失败**:`.env` 不存在或 `DEEPSEEK_API_KEY` 为空时,`load_settings()` 抛 `ConfigError`,CLI 打印 `配置错误: ...` 并返回 1。CI / 测试不需要 key(单测用假 LLM)。
5. **工作区校验**:工作区必须存在且为目录;显式 `workspace` 参数优先于 `HELLOAGENT_WORKSPACE`,再默认当前目录;解析为绝对路径后固定。
6. **会话目录与预算**:`HELLOAGENT_SESSION_DIR` 默认 `~/.helloagent/sessions` 作为会话根目录,其下按工作区哈希建立项目子目录,解析为绝对路径且已存在时必须是目录;`HELLOAGENT_CONTEXT_TOKENS` 默认 32000,必须为正整数;均可在测试中通过 `load_settings({...})` 注入。
7. **环境变量优先于 .env**;配置在启动时读取,修改后需重启。
8. **会话持久化默认开启**:默认自动新建 UUID 会话并逐轮保存;只有 `--no-session-persistence` 时不读取/创建/保存任何会话文件;上下文预算仍在内存中生效;不提供 `--session NAME`。
9. **会话恢复语义**:`--continue` 与 `--resume` 无 ID 只恢复当前工作区合法会话;`--resume ID` 要求 UUID 存在;`--resume <搜索词>` 按会话 ID/预览过滤后选择;会话加载失败不覆盖原文件;`list_sessions` 跳过损坏/非法文件;`--fork-session` 生成新 UUID 且不改原文件;恢复/继续/分叉已有会话后 CLI 在提示符前只读回放历史（交互 TTY 渲染 Markdown 与只读工具块，非 TTY 纯文本），不重放历史工具、不恢复授权。
10. **恢复历史不恢复授权**:确认结果不写入会话文件;恢复旧会话后,新的写入调用仍逐次确认或默认拒绝;旧历史中的工具调用不会被重新执行。

### [!] 会话与上下文实现

11. **完整历史与模型视图分离**:Agent 的 `_history` 保存真实消息(首条 system);`ContextManager.build` 返回的模型消息只用于本次 LLM 请求;摘要与裁剪说明不写回 `_history`,也不进入 `conversation_messages()` 或会话文件。
12. **工具调用配对不可拆**:压缩按完整轮次/工具调用组处理;保存、恢复、压缩都必须保证 assistant 的 `tool_calls` 与对应 `tool` 结果成对出现;会话文件校验拒绝悬空调用/孤立结果。
13. **原子写入**:`SessionStore.save` 先校验既有文件、保留 `created_at`,写入同目录临时文件后 `os.replace`;失败清理临时文件并抛 `SessionError`,旧文件保持完整;不提供跨进程锁。
14. **摘要失败兜底**:`ContextManager.build` 捕获摘要器缺失/异常/空或非字符串结果,回退到确定性裁剪并在 system 内容追加 `更早的对话因长度限制已省略。`;不得把摘要失败变成系统异常触发回滚。
15. **压缩检查点**:摘要与覆盖条数写入会话文件 `compaction` 字段(version 2)，完整 `messages` 始终保留；自动/手动压缩都只更新检查点；恢复会话时加载检查点直接复用；摘要失败不提交新检查点；`/compact` 由 CLI 本地命令调用 `Agent.compact()` 并立即保存；运行期用量提示不写入会话文件，恢复后不重放历史 `上下文:` 行，当前用量由只读 `/context` 重新计算。
16. **v4.0 不读取项目记忆**:不包含 `HELLOAGENT_MEMORY_FILE` 或 `CLAUDE.md` 注入逻辑。

### [*] 依赖方向

17. **禁止反向 import**:tools/ 不得 import helloagent/;helloagent/ 不得 import 具体工具文件(通过 tools 包公开接口);`session.py`、`context.py` 不 import CLI、Agent 核心、LLM 客户端实现或工具。
18. **CLI 只依赖 facade、事件契约、审批契约与会话存储接口**:`helloagent/cli/` 不直接访问 Agent 内部历史或 LLM 客户端实现;通过 `conversation_messages()` 获取保存快照、通过 `SessionStore` 保存;终端确认器实现 `Approver` 接口并通过启动装配注入 Agent;渲染器只消费事件与最终回复,不写历史/不参与确认与回滚。

### [*] 权限与路径边界

19. **默认拒绝**:无确认器、EOF、KeyboardInterrupt、确认器异常或返回无效结果时一律拒绝;每次需要确认的调用单独确认,无会话级授权。
20. **拒绝不是异常**:拒绝执行由 Agent 核心生成 `ToolResult.failure("用户拒绝执行")`（有非空 `feedback` 时为 `用户拒绝执行: <feedback>`），使用原调用 ID 写回历史,循环继续,不触发回滚。
21. **路径边界由代码强制**:每次文件访问前调用 `resolve_workspace_path`;`..`、越界绝对路径与符号链接逃逸都拒绝;使用者确认不能绕过路径校验;路径校验失败不产生任何文件改动。
22. **编辑匹配规则**:`Edit` 的 `old_string` 非空且 `new_string` 必须不同;默认仅在原文精确出现一次时替换，`replace_all=true` 时替换全部匹配；0 次匹配返回失败且文件不变。

### [*] 编排循环

23. **悬挂 tool_call**:LLM 请求工具调用后、结果回传前若发生异常,历史中会留下无结果的 tool_call,下一次 LLM 调用报错。对策:循环内系统级异常时回滚本轮历史(已实现,勿移除);被拒绝的调用仍须写回配对失败结果。
24. **MAX_ROUNDS 护栏**:单请求最多 `max_rounds` 轮模型调用,超限抛 `AgentError("达到最大轮数(N)，已中止")`;历史保留已配对的调用/结果;被拒绝的调用仍产生工具结果并计入轮数;回滚只撤销本轮新增消息,初始历史与之前轮次保留。
25. **工具错误不抛异常**:工具业务失败(含路径越界、文件错误、匹配失败)以 `ToolResult(ok=False)` 返回;网关 `call()` 是最后的兜底。

### [!] 事件、流式与终端渲染

26. **事件只是观察**:过程事件不写入历史、步骤记录或会话文件;事件参数/结果必须深拷贝快照;回调普通 `Exception` 被隔离忽略，不得触发回滚或中断;不发出模型内部思考内容（`  Thought for ... (ctrl+o to expand)` 仅作为 Claude Code 风格处理耗时占位）或虚构进度。
27. **流式失败整轮回滚**:模型后端提供 `stream` 时 Agent 优先使用，否则回退 `complete`;流式只发文本增量，工具调用参数片段必须完整组装后再解析/确认/执行;流式失败或 `KeyboardInterrupt` 仍整轮回滚，不补发成功结束事件;没有流式增量时由 CLI 最终回复兜底渲染。
28. **渲染只在交互终端**:`interactive` 仅当未注入输入/输出且 `out` 为 TTY 且 `TERM != dumb`;非交互/重定向/注入流只输出纯文本最终回复，忽略所有事件且不输出 ANSI/Markdown、块间距或 Claude 状态行;`NO_COLOR` 关闭 ANSI 但保留可读结构与必要光标控制;交互终端遵循 Claude Code 块间距（顶层 block 间一个空行）与状态行规则（live 临时工作状态、`Thought for` 处理摘要、`✻ ... for ... · done ...` 回合状态每回合一次），不引入 `rich` 等终端依赖。
29. **工具展示元数据不污染模型**:`ToolResult.metadata` 仅供事件/渲染使用，网关截断时保留，`_serialize` 与完整历史/会话文件忽略它;diff 仅用于 `Write`/`Edit` 成功结果，失败/拒绝不展示 diff;`Bash` 的 `metadata["bash"]` 仅用于展示(退出码、超时/截断、解释文本)，历史回放按保存文本解析而不伪造解释。
30. **恢复历史只读渲染**:交互 TTY 中回放复用 `TerminalRenderer.render_history()` 渲染 Markdown 与只读工具调用/结果块，并按块间距在每个顶层 block 之间保留一个空行、末尾保留空行，不输出 `Thought for` 或回合结束状态；历史未持久化的耗时/确认不伪造，`Write` 无展示元数据时以“已写入”展示参数差异；非 TTY 保持纯文本用户消息+最终正文；运行期事件/耗时/diff 不持久化、不重放，历史工具绝不重新执行或恢复授权；`Bash` 历史结果没有元数据时不伪造退出码解释，空输出显示 `（无输出）`。

### [*] 测试

31. **单测不调真实 API**:用 `ScriptedLLM`/流式假模型按脚本回放 `ModelReply` 与文本增量、`FakeOpenAI` 模拟 SDK 响应(含流式 chunk)、假确认器回放允许/拒绝、假摘要器回放摘要/异常、假事件回调记录事件、受控输出流/FakeTTY 验证渲染;文件与命令执行测试使用 `tmp_path` 与轻量本地命令(不使用真实 API、真实终端或长时间运行命令);会话测试使用临时会话目录。
32. **测试隔离**:`tests/conftest.py` 自动保存/恢复工具注册表,避免工作区文件工具与 `Bash` 跨测试污染;配置测试直接传 env 映射;确认流程测试注入假确认器;命令测试使用短超时并清理进程组;会话与上下文测试使用临时目录与假摘要器,不触碰真实用户目录;渲染测试显式传入 `interactive`/`color` 开关与假输出流。

### [*] 命令执行

33. **cwd 只在运行期**:`CommandRunner` 的 `cwd` 初始为固定 `workspace_root`,成功命令后回读 `pwd -P` 且仅在仍位于工作区内时保留,越界/无效则重置并追加 stderr `Shell cwd was reset to <root>`;失败/超时不更新 cwd;cwd 不写入历史/会话,恢复会话从工作区根目录重新开始。shell 变量、别名、函数与 shell 选项不跨命令保留。
34. **非沙箱与密钥隔离**:`Bash` 以当前用户权限非交互运行,可访问工作区外与网络;程序不做命令安全分析;启动装配从命令环境移除 `DEEPSEEK_API_KEY` 及值等于 `settings.api_key` 的变量,但命令仍可能读取用户可读文件(如工作区 `.env`),不得把工作区边界当沙箱。
35. **输出与退出码**:stdout/stderr 分别捕获后清洗合并,模型看到纯文本;超过 `max_output_chars` 由执行器截断并附 `... [N lines truncated] ...`，记录在 `metadata["bash"]["truncated"]`,不设置网关 `truncated`;非零退出码是业务失败 `Exit code <N>` + 输出,特殊命令退出码 1 按解释表成功返回;超时返回 `Command timed out after <seconds>s` 失败并附部分输出;这些结果都写回历史并继续循环,不触发系统回滚。
36. **确认与渲染**:`Bash` 确认提示展示操作摘要与完整命令原文(不截断/不改写)、默认拒绝且无“不再询问”;渲染器工具头显示 `Bash(<description 或命令摘要>)`,结果摘要/详情来自保存文本，历史回放不伪造耗时/解释。
37. **副作用不回滚**:允许执行的命令产生的文件/系统副作用不会因后续模型异常或本轮回滚而撤销;中断/超时时只保证终止命令进程组与清理管道,不负责撤销已发生的副作用。
38. **用户 `!` shell mode**:是用户显式直接命令，不是模型工具调用：不经过确认器/不弹 `y/N`、不写工具调用配对；直接调用已注册 `Bash` 网关，与模型 `Bash` 共享 cwd/环境/超时/输出限制；命令与输出以 `<bash-input>`/`<bash-stdout>`/`<bash-stderr>` 格式写成一条 `role=user` 上下文消息，随后自动触发模型循环；模型失败/取消时只回滚随后模型新增消息、保留该 user 消息。不要把它写进 `assistant.tool_calls`/`role=tool` 配对，也不要为它发 `ToolCallStarted/Finished` 事件。
39. **交互 shell 展示只为 TTY**:prompt/bash 模式切换、above-the-fold、Ctrl+O 与 transcript 清屏重绘只在真实交互 TTY (`stdin.isatty`) 启用；当前最新 shell block 默认完整展开，仅新 `!` 开始时折叠上一条为 3 行（恰好 4 行全部显示）+ `… +N lines (ctrl+o to expand)`；shell block 与后续模型 block/提示框之间保留一个空行，清屏重绘与 Ctrl+O 必须保留该空行；live TTY 请求期间的 `✻ <Verb-ing>…` 临时状态通过 `write_ephemeral/clear_ephemeral` 输出，不进入 transcript blocks，输出正文/取消/错误时必须清除；`RawLineEditor` cbreak 属性必须在退出/异常时恢复；非交互/注入流保持 append-only 纯文本，不依赖 `sys.stdin.isatty()` 的 FakeTTY 测试走旧路径。

## Test Structure

```
tests/
├── conftest.py            # 工具注册表隔离夹具
├── test_config.py         # 配置默认值 / 覆盖 / 工作区 / 会话目录 / 上下文预算 / ConfigError
├── test_llm.py            # 非流式/流式请求 / 文本与工具调用解析/组装 / 非法 JSON / 错误包装
├── test_tools.py          # 工具契约 / 网关兜底 / 截断与 metadata 保留 / requires_approval / count_words
├── test_command_runner.py # 命令执行 / cwd 持久化与重置 / 非交互 / 超时与进程组 / 输出截断 / 退出码 / 环境
├── test_command_tools.py  # Bash schema / 参数校验 / 结果与 metadata / 超时 / 网关接入
├── test_workspace_tools.py # 文件工具 / 搜索 / 编辑 / diff 展示元数据 / 失败结果
├── test_paths.py          # 工作区路径边界校验
├── test_approval.py       # 确认请求 / 默认拒绝 / 确认器接口
├── test_session.py        # UUID / 项目目录 / 列表与最近会话 / 消息校验 / 压缩检查点 / 原子保存 / 加载错误
├── test_context.py        # token 预算 / 消息分组 / 自动摘要 / 压缩检查点 / 手动 compact / 只读用量分解 / 兜底裁剪
├── test_agent.py          # 编排循环 / 初始历史 / 上下文视图 / 确认流程 / 用户 shell mode / 过程事件与流式回退
├── test_startup.py        # 启动装配 / 上下文管理与摘要器注入
├── test_renderer.py       # 事件渲染 / 工具摘要 / diff 与截断 / 块间空行与 Claude 状态行 / shell block 折叠 / 历史回放 / 颜色与非交互降级
├── test_interactive.py    # shell mode 输入状态 / prompt 提示框 / transcript 重绘 / Ctrl+O 展开
├── test_markdown.py       # 流式 Markdown 结构 / 盒式表格对齐 / 分段输入 / 颜色降级
└── test_cli.py            # 输入循环 / 启动横幅与提示框 / 自动会话 / 恢复回放 / 斜杠命令 / `!` shell mode / /context / 阈值提示 / 每轮保存 / 终端确认器 / 交互渲染集成
```

契约场景清单:docs/build-agent/04-command-agent/11-assembly-and-testing.md（v3.0 基线场景见 docs/build-agent/03-memory-agent/10-assembly-and-testing.md）。

## Spec Maintenance

**SDD hard rules:**

1. **Invoke `/maestro:spec` before any edit to `specs/` files** — the methodology must be loaded before touching spec content.
2. **Spec-first ordering**: any feat/fix that affects a contract documented in `specs/` must (a) update the affected spec to the target state **before** implementing, (b) verify the implementation against the spec **after** coding (conformance check), and (c) list the affected spec files in the commit body.
