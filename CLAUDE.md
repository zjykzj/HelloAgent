# CLAUDE.md

## Quick Reference(Read First)

- **工程定位**:HelloAgent —— 按《构建 Agent》课程主题 03 实现的有记忆的工作区 Agent CLI,用 Python 从零实现
- **架构红线**:依赖单向 `helloagent/cli/ → helloagent/(agent / events / approval / startup / session / context) → tools/__init__.py(网关) → 各工具文件`,禁止反向;tools/ 零框架依赖;core 前端无关;确认器通过接口注入;过程事件通过回调发出且不进入历史/会话;会话存储与上下文管理独立;不预留未实现阶段的目录或空壳
- **契约权威**:`specs/`(WHAT:interfaces/、HOW:modules/、Why:architecture.md)——改动契约走 SDD(spec 先行,见 §Spec Maintenance)
- **文档分层**:`docs/build-agent/`《构建Agent》只讲 Agent 能力/架构/原理(实现无关);`docs/handbook/`《HelloAgent 实践手册》做能力地图(`capabilities.md`)与最新版使用说明(`usage.md`);`specs/` 定义 HelloAgent 的精确实现契约(含 CLI 交互/输出格式);代码与测试按 specs 实现;CLI/展示细节归 specs,不进课程;实践手册不展开契约或源码(见 §Documentation Layers & Boundaries)
- **验收清单**:`docs/build-agent/03-memory-agent/10-assembly-and-testing.md`
- **测试**:`python -m pytest tests/ -v`(假 LLM(含流式) / 假确认器 / 假摘要器 / 事件回调与受控输出流,不调真实 API;必须在项目根目录执行)
- **启动**:`python -m helloagent [--workspace DIR] [-c|--continue] [-r|--resume [SESSION_ID]] [--fork-session] [--session-id UUID] [--no-session-persistence]`(项目根目录;工作区也可由 `HELLOAGENT_WORKSPACE` 指定;会话目录由 `HELLOAGENT_SESSION_DIR` 指定;上下文预算由 `HELLOAGENT_CONTEXT_TOKENS` 指定)
- **新增工具**:普通纯计算工具在 `tools/` 新文件(函数 + `TOOL = ToolSpec(...)` + `register(TOOL, fn)`),并在 `tools/__init__.py` 中 import;工作区文件工具在 `tools/workspace_tools.py` 中通过 `register_workspace_tools(workspace_root)` 在启动时注册;写入类工具设置 `requires_approval=True`
- **文档修改先对齐**:修改任何文档(`docs/`、`README*`、`CLAUDE.md`、`specs/` 等)前,必须先与用户对齐修改思路,等用户确认后再实施
- **对齐本地 Claude Code**:涉及与 Claude Code 行为对齐的文档工程/specs 时,先核对本地安装(`claude --version`、`readlink -f "$(command -v claude)"`、包内 `sdk-tools.d.ts` 与实现/`strings`);不足时再查官方文档;在 spec 头部写明参考版本与显式差异;不得凭记忆编造行为或绕过权限/安全限制;详见 §Claude Code Alignment Reference
- **提交语言**:git commit message 与 CHANGELOG.md 一律使用英文;详见 `/maestro:commit`
- **标签与发布**:大版本开发开始时先创建 GitHub `ROADMAP vX.Y.0` issue,检查点完成后更新其阶段/复选框;功能/修复检查点完成后按用户指示提交、创建 annotated tag 并推送;GitHub Release 仅在用户明确指示后创建;详见 §Tagging & Release Workflow

## Project Overview

HelloAgent 是一个学习型 Agent 工程:LLM(DeepSeek,OpenAI 兼容协议)作为编排层,
通过 Function Calling 调用应用层工具;v3.0 在 v2.0 工作区 Agent 之上增加 Claude Code 风格的自动 UUID 会话持久化与上下文压缩,
v3.1/v3.2 在同一能力范围内增强文件工具、审批交互、请求取消、上下文整理与终端事件渲染,
是一个完整、独立、可运行的、有记忆的工作区文件 Agent 程序。

当前能力(v3.2):

- 配置读取与校验:`.env` / 环境变量 / `--workspace`,工作区根目录与上下文预算解析并校验;会话目录可配置为会话根目录;缺失或非法值抛 `ConfigError`;
- LLM 客户端:`complete()` 非流式(含无工具摘要请求复用)与 `stream()` 流式响应;解析文本与 `tool_calls`,流式组装文字增量与工具调用参数片段,非法参数 JSON 降级为 `{}`,失败包装为 `LLMError`;
- 工具契约与网关:`ToolSpec`(含 `requires_approval` 程序侧标记)/ `ToolResult`(含可选展示 `metadata`)、注册、Schema 汇总、确认要求查询、按名调度、统一失败兜底与结果截断;
- 内置工具:工作区文件工具 `list_files` / `read_file` / `search_text`(只读)与 `write_file` / `edit_file`(需要确认,成功结果带 diff 展示元数据);保留纯计算工具 `count_words`;
- 权限与审批:确认请求 / 确认结果 / 确认器接口,默认拒绝;无确认器、EOF、中断、异常或回答不明确一律拒绝;确认结果不持久化,恢复历史不恢复授权;
- 会话与上下文:默认自动新建 UUID 会话、按工作区项目子目录存放、版本化会话文件、消息配对校验、原子保存、会话列表与最近会话摘要;支持继续最近会话、按 ID/列表恢复、分叉会话、指定会话 ID 与显式临时模式;恢复/继续/分叉已有会话时在交互终端按正常对话展示格式只读回放(用户提示符+助手 Markdown 正文+只读工具调用/结果块,不伪造历史耗时/确认;非 TTY 保持纯文本用户消息+最终助手正文;不显示角色标签或压缩摘要;运行期事件不持久化、不重放);上下文预算近似 token 估算、只读 `/context` 用量分解、80% 阈值去重提示与自动整理提示、完整轮次自动摘要、压缩检查点持久化与恢复、手动 `/compact`、摘要注入与摘要失败兜底裁剪;
- Agent 循环:系统提示词、完整历史(含初始历史)、模型上下文视图、流式优先/非流式回退、多步工具调用、写入前确认、拒绝结果配对写回、最大轮数护栏、失败回滚,以及只读过程事件(模型请求开始/结束、文本增量、工具调用开始/结束);
- CLI:`python -m helloagent [--workspace DIR] [-c|--continue] [-r|--resume [SESSION_ID]] [--fork-session] [--session-id UUID] [--no-session-persistence]`,默认自动保存 UUID 会话、会话选择器、每轮保存、终端确认器、`exit` / `quit` / EOF;交互终端渲染模型等待/耗时、文本增量、工具调用块、结果摘要、diff、截断与 Markdown,非交互/注入流只输出纯文本最终回复,`NO_COLOR` 关闭颜色;
- 启动装配:`helloagent/startup.py` 注册工作区工具、创建客户端/上下文管理/Agent、注入确认器与初始历史;会话选择、加载与保存由 CLI 通过会话存储完成;
- 假 LLM(含流式) / 假确认器 / 假摘要器 / 渲染器与 Markdown 单元测试。

当前进度与路线见 `docs/handbook/capabilities.md` 与本地 `PLANS/ROADMAP_FUTURE.md`;历史进度见 GitHub issues #1、#3、#4,v4.0 规划见 GitHub issue #5 (`ROADMAP v4.0.0`);架构原理与决策记录见 `specs/architecture.md`;学习文档见 `docs/build-agent/`,能力与使用文档见 `docs/handbook/`。

## Specifications

`specs/` 是契约的权威定义(单一事实源):

- interfaces/(WHAT):工具契约 + 网关协议、审批契约、Agent facade、Agent 过程事件契约、会话与上下文契约
- modules/(HOW):配置、启动装配、LLM 客户端(含流式)、权限与审批、Agent 循环(含事件与流式调用)、CLI 交互层(含事件渲染、Markdown 与降级)、内置工具行为、会话与上下文
- architecture.md(Why):定位、架构原则与关键设计决策

| 内容 | 位置 |
|---|---|
| 每次改动都要读:红线、命令、坑 | CLAUDE.md(本文件) |
| 契约权威定义(签名 / 协议 / 语义) | specs/(interfaces/ WHAT、modules/ HOW) |
| 为什么(架构原理、决策记录) | specs/architecture.md |
| 什么时候做(版本范围、开发检查点) | `docs/handbook/capabilities.md`、本地 `PLANS/ROADMAP_FUTURE.md`；历史见 GitHub issues #1/#3/#4,v4.0 见 #5 |
| 怎么学(课程) | `docs/build-agent/`（《构建 Agent》课程，当前主题为 `03-memory-agent/`） |
| 看能力、怎么用 | `docs/handbook/`（《HelloAgent 实践手册》：`capabilities.md`、`usage.md`） |
| 怎么验收(场景清单) | `docs/build-agent/03-memory-agent/10-assembly-and-testing.md` |

CLAUDE.md 不重复定义契约,只引用;发现重复时以 specs/ 为准并删掉此处副本。

## Documentation Layers & Boundaries

各类产物职责固定,禁止互相混写;课程与代码在能力语义与架构层面对齐,具体产品交互细节以 `specs/` 为权威:

| 产物 | 位置 | 定位 | 负责 | 不负责 |
|---|---|---|---|---|
| 课程文档(《构建Agent》) | `docs/build-agent/` | 面向学习者的 Agent 入门课程,以可运行实现为主线;每个主题锚定一个代码大版本的 Agent 能力范围 | 大版本能力与边界、架构与单元、单元原理、组装/测试/验收;基于 OpenAI/Anthropic 官方资料;用户可观察行为的示例 | 不绑定本工程文件路径、类名、函数名或命令行参数;不写代码走读;不定义精确 CLI 输出字符串、退出码或参数校验;不承担产品说明书;不随大版本内的小版本优化反复改写 |
| 实践手册(《HelloAgent 实践手册》) | `docs/handbook/` | 面向使用者与读者的能力地图和最新版本文档 | 能力域全景、当前状态与逐版本路线(可含明确标注的规划项);最新 release 的安装、配置与使用说明 | 不引用 specs、契约或源码;不写代码走读;使用说明不描述未发布功能;不替代课程原理教材 |
| 契约规格(specs) | `specs/` | HelloAgent 代码实现的单一事实源 | 接口与模块契约:精确行为、命令、输出/错误文案、状态转换、持久化格式、失败与测试边界 | 不作为教学课程;不重复课程原理讲解;不描述未实现的未来能力 |
| 代码工程 | `helloagent/`、`tools/`、`tests/`、`README*`、`CHANGELOG.md` | 参考实现与交付物 | 按 specs 实现并通过确定性测试;项目介绍与版本记录 | 不反向定义契约;行为变更必须先更新 specs;不预支未实现结构 |
| 设计笔记(本地) | `CLI_UI_FUTURE.md` 等(不入库/不入站) | 方案探索与未来方向 | 选项、原型、风险与推进建议 | 不构成契约;不进入课程或 specs,除非决定实施 |

文档工程公共配置(站点首页、导航模板、静态资源)位于 `docs/index.md`、`mkdocs.yml` 与 `docs/html/`（含 `css/`、`js/`、`img/`、`overrides/`）。

归属判定:

- 确定或改变**大版本 Agent 能力边界**(新工具类别/命令执行/项目记忆/权限规则/新工作流等)→ 新增或更新对应课程主题(能力与架构),再更新 specs,实现代码与测试,并同步更新能力地图与使用说明;
- **同一大版本内的小版本优化**(实现细节、CLI 命令/排版/展示、事件/流式、错误文案、性能、工具参数增强等,不扩张 Agent 能力边界)→ **不修改课程主题正文**;直接按 SDD 更新 `specs/`,补代码与测试,并同步能力地图、`README*`/`CHANGELOG.md` 与发布时使用说明;
- 小版本中出现值得教学的新原理时,以扩展阅读或后续新主题补充,不重写现有主题主体;
- 方案探索与取舍 → 设计笔记;确定实施后再转为 specs 或课程主题;
- 能力全景与版本规划 → `docs/handbook/capabilities.md`(非规范,可含规划项,状态明确标注);
- 用户使用说明 → `docs/handbook/usage.md` / `README*`,不反向定义契约。

对齐规则:

- 课程与参考实现对齐的是能力语义、架构边界、模块职责、数据流与关键约束;CLI 排版/日志/命令细节属于参考实现选择,由 specs 定义;
- **课程主题与大版本能力范围绑定**:每个主题定义一个代码大版本的 Agent 能力范围;同大版本下的小版本只做实现与交互优化,不扩张能力边界,也不改写主题正文;小版本增强记录在能力地图、specs、代码与发布文档中;
- 同一精确规则只保留一处权威定义:精确契约以 `specs/` 为准,课程只描述行为与原理;发现重复或冲突时以 specs 为准并收敛课程中的副本;
- 《HelloAgent 实践手册》只做能力导航与最新版用法说明,不引用具体 `specs/` 或代码片段;能力地图可描述规划项,使用说明只描述最新 release;
- 课程文档规范见 `specs/spec_course_docs.md`;契约修改遵循 SDD(见 §Spec Maintenance)。

### Claude Code Alignment Reference（本地参考）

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
7. **工作区固定**:文件工具只接受启动时注入的工作区根目录,不接受模型传入的根目录
8. **不预支未来结构**:不创建未实现功能的目录或空壳
9. **v3.2 边界**:无系统命令执行(`run_command`)、无网络访问、无文件删除、无模型内部思考展示、无完整 TUI、无项目记忆注入、无向量记忆/RAG/MCP、无多 Agent、无会话搜索/重命名/删除/云同步、无会话级授权

数据流:CLI 选择/恢复/分叉会话并加载初始历史、在提示符前展示恢复历史 → 用户消息入完整历史 → 循环(上下文视图构造(按需摘要/裁剪) → 模型请求(`stream` 优先，否则 `complete`) → 事件回调发出请求开始/文本增量/结束 → tool_calls 解析 → 需要确认则请求确认 → 网关调度工具 → 工具事件与结果回传)
→ 最终文本答复 → 交互入口渲染过程/最终回复(非交互流仅纯文本最终回复)并保存当前完整历史;拒绝执行则生成失败工具结果写回历史后继续循环;事件不写入历史/会话/步骤记录。详见 docs/build-agent/03-memory-agent/ 与 specs/modules/spec_agent_loop.md。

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
6. **网关兜底**(tools/registry.py):`call()` 处理未知工具 → `未知工具:`;非 dict 参数或 TypeError → `参数错误:`;其余异常或非 `ToolResult` 返回值 → `工具执行失败:`;一律返回 `ToolResult(ok=False)`,不抛异常;合法结果超过 `MAX_RESULT_CHARS` 时截断并置 `truncated=True` 并保留 `metadata`;`requires_approval(name)` 查询确认要求(未知工具返回 False);`schemas()` 不暴露程序侧标记。
7. **工具结果序列化**(helloagent/agent.py `_serialize`):成功 → JSON(失败退化为 str);失败 → `"错误: {error}"`;若 `result.truncated` 为真,追加截断标记 `...[已截断]`;`ToolResult.metadata` 不参与序列化。
8. **系统提示词**(helloagent/agent.py `build_system_prompt`):角色 + 工作区根目录 + 平台 + 工具使用规则(`list_files`/`read_file`/`search_text`/`write_file`/`edit_file`/`count_words`);每次启动重新生成,不读取 `CLAUDE.md` 或项目记忆文件,也不从会话文件恢复。
9. **权限与审批**(helloagent/approval.py):定义 `ApprovalRequest`(含 `preview` 预览) / `ApprovalDecision`(含 `reason` 与可选 `feedback`) / `Approver` 协议;`build_approval_request` 为 `write_file` / `edit_file` 生成操作摘要、解析展示用目标路径,并按参数生成截断到 160 字符的 `preview`(`write_file` 内容预览、`edit_file` 替换前后预览,不读取文件);`request_approval` 在无确认器、EOF/KeyboardInterrupt、异常、无效结果或 `allowed=False` 时一律返回拒绝并保留 `feedback`;每次调用独立确认,不缓存决定,不读写会话文件。
10. **工作区文件工具**(tools/workspace_tools.py、tools/paths.py):`resolve_workspace_path(root, requested)` 校验非空字符串路径、解析符号链接、按路径层级确认位于根目录内;越界抛 `WorkspacePathError`,工具返回失败结果;`list_files`(支持 `recursive`/`pattern`,返回 `name`/`path`/`type`) / `read_file`(返回 `content` 与带行号的 `lines`) / `search_text`(支持 `regex`/`path_pattern`) 只读(`requires_approval=False`);`write_file` / `edit_file` 写入(`requires_approval=True`),通过启动注册时共享的 `FileSnapshotTracker` 要求修改已存在文件前先 `read_file` 且内容未在读取后被外部修改(新建文件除外,成功后更新快照;状态仅内存,不跨重启/会话恢复保留),并以同目录临时文件 + `os.replace` 原子写回(失败清理临时文件、保留旧文件),`edit_file` 仅在原文唯一匹配时替换;成功结果附带 `metadata={"diff":{"path","before","after"}}`(新建 `before=None`),供 CLI 渲染差异,不进入模型/历史/会话;文件工具不询问用户、不依赖 helloagent,通过 `register_workspace_tools(root)` 在启动时以固定根目录注册。
11. **会话存储**(helloagent/session.py):`SessionError(ValueError)`;`validate_session_id` 只接受规范小写 UUID(`str(uuid.UUID(id)) == id`);`validate_messages` 深拷贝并校验非 system 消息角色、字段与工具调用/结果配对;`CompactionState(covered_message_count, summary, updated_at)` 与 `SessionData(messages, compaction)`;`SessionStore(session_dir)` 的 `project_dir(workspace_root)` 使用工作区解析路径 SHA-256 前 16 位作为项目子目录;`exists` 检查文件是否存在;`load` 缺失返回空 `SessionData`、`load_existing` 缺失抛 `SessionError`;`save(session_id, workspace_root, messages, compaction=None)` 校验旧文件、保留 created_at、更新 updated_at,写入 version=2(兼容读取 version=1) 并校验压缩检查点覆盖范围与工具调用边界,项目目录内临时文件 + `os.replace` 原子替换,失败清理临时文件并保持旧文件;`list_sessions` 跳过临时/非法/损坏/其他工作区文件并按 `updated_at` 降序(同时间按 ID 升序)返回 `SessionSummary(session_id, created_at, updated_at, message_count, preview)`，`latest_session` 返回首项或 None;不提供跨进程锁。
12. **上下文管理**(helloagent/context.py):`ContextManager(max_tokens=32000, summarizer=None, compaction=None)`;`CompactionError`;`WARNING_PERCENT = AUTO_COMPACT_PERCENT = 80`;`estimate_text_tokens` 与 `estimate_payload_tokens`;`ContextBreakdown` 与只读 `describe(*, system_prompt, messages, tools=None)`(按当前检查点估算系统/摘要/工具/消息四项并返回保留与覆盖条数,四项之和等于 `used_tokens`,`remaining_tokens=max(0,max-used)`,不触发摘要/压缩/裁剪、不修改 `compaction` 或 `last_usage`);`build(...)` 先按当前压缩检查点构造 `system(含摘要)+messages[covered:]`;估算低于 80% 阈值返回;达到阈值时只对剩余消息中的较早完整轮次逐轮增量摘要,低于阈值或所有较早轮次摘要且当前轮次不超硬预算时提交 `CompactionState(covered,summary,utc_now())`;摘要失败/缺失且超硬预算进入只读兜底裁剪(保留最新用户消息与最新工具调用组,追加 `更早的对话因长度限制已省略。`),未超硬预算则保留原视图不提交检查点;所有较早轮次摘要后当前轮次仍超硬预算则提交检查点并只读裁剪当前轮次;`compact(messages, *, instructions=None)` 手动摘要已有摘要+剩余消息并把覆盖范围设为全部消息,可选 `instructions` 去除首尾空白后作为 `压缩要求:` 前缀写入每批摘要请求,无内容/无摘要器/失败抛 `CompactionError` 且不改旧检查点,非字符串 `instructions` 抛 `ValueError`;`last_usage` 记录 `ContextUsage`;摘要请求分批且不带工具说明;`LLMSummarizer(llm)` 返回 `reply.text`。
13. **启动装配**(helloagent/startup.py):`build_agent(settings, *, llm=None, approver=None, initial_history=None, initial_compaction=None, context_manager=None)` 注册工作区文件工具,缺省创建 `LLMClient(settings)`,缺省创建 `ContextManager(max_tokens=settings.context_tokens, summarizer=LLMSummarizer(backend), compaction=initial_compaction)`,创建 `Agent(...)`;同时提供 `context_manager` 与 `initial_compaction` 抛 `ValueError`;不再加载会话;同一进程重复装配会因工具重名抛 `ValueError`。
14. **CLI**(helloagent/cli/main.py):`main(argv=None)` 解析 `--workspace DIR`、`-c/--continue`、`-r/--resume [SESSION_ID]`、`--fork-session`、`--session-id UUID`、`--no-session-persistence` 并校验冲突(冲突时 argparse 退出码 2);`load_settings` 后由 `_select_session` 创建 `SessionStore` 并选择会话:默认生成 UUID 新会话;`--continue` 取 `latest_session` 并 `load_existing`;`--resume ID` 调 `load_existing`;`--resume` 无 ID 用 `list_sessions` 分页打印列表（每页 5 条，显示更新时间/创建时间/消息数/预览）并由 `input()` 选择（空行选本页第 1 项；支持当前页编号、完整会话 ID、唯一 ID 前缀、多页 p/n 翻页；前缀不唯一报错）;`--fork-session` 生成新 UUID 保留旧历史;`--session-id` 校验 UUID 且文件不存在;`--no-session-persistence` 不创建 store;选择/加载 `SessionError` 输出 `会话错误: ...` 并返回 1;创建 `TerminalApprover`,调用 `build_agent`;启动信息：非 TTY 输出原有单行 `HelloAgent · <model> · <workspace_root>[ · 会话: <session_id>]`，交互 TTY 输出 Claude Code 风格三行横幅（`▐▛███▛█`/`HelloAgent vX.Y.Z`、`model · 会话: .../临时会话`、`~/...` 或绝对工作区路径）并加两个空行;若 `session_data.messages` 非空,交互 TTY 用 `TerminalRenderer.render_history(messages, prompt=❯ )` 按实时格式只读回放（提示符、`●` Markdown 正文、只读工具调用/结果块，无伪造耗时/确认），非 TTY 仍用 `helloagent/cli/transcript.py` 纯文本回放用户消息+最终助手正文;新建会话不输出历史;默认自动保存模式下每轮 Agent 调用结束后调用 `store.save(session_id, workspace, agent.conversation_messages(), agent.conversation_compaction())`;`run_chat(..., save_session=None, status_provider=None)` 的保存回调接收 `(messages, compaction)`，捕获 `SessionError` 输出 `会话保存错误: ...` 并继续;正常回答与错误路径不再输出每轮 `上下文:` 行，而是按最近 `context_usage()` 输出 `摘要失败，已按组裁剪。`（fallback）或 `上下文已自动整理。`（compacted），达到 80% 时仅在尚未告警时输出一次 `⚠ 上下文已使用 <percent>%；可输入 /compact 手动压缩，接近上限时会自动整理上下文。`（千分位 + 四舍五入，用量回落或 `/compact` 成功重置警告状态；TTY 支持颜色时使用 ANSI 样式）;斜杠命令 `/help`、`/status`、`/context`、`/compact [指令]`、`/exit`、`/quit` 本地处理不发送给模型，未知 `/xxx` 报错，`/status` 仅展示模型/工作区/会话/压缩检查点（不再展示上下文用量或实际输入 token），`/context` 只读调用 `Agent.context_breakdown()` 输出系统指令/工具说明/压缩摘要（按需）/会话消息/剩余与最近实际输入（按需）分解，不支持时输出 `错误: 当前 Agent 不支持上下文查看`，`/compact [指令]` 把可选指令传给 `Agent.compact(instructions=...)`，成功输出 `已压缩上下文。` 并立即保存检查点（不输出额外用量行、重置警告状态），失败输出 `错误: ...` 保持旧检查点;`helloagent/cli/terminal_approver.py` 展示确认提示(工具名、操作摘要、目标路径、`preview` 预览、`允许执行？[y/N]（拒绝可输入 n <原因>） `),仅 `y`/`yes` 允许,`n <原因>` 拒绝并携带 `feedback`(≤200 字符),默认拒绝,EOF/Ctrl-C 返回拒绝;`helloagent/cli/terminal_style.py` 统一 TTY/ANSI 判定与样式;
    CLI 启动时条件导入 GNU `readline`;非交互/注入流提示符 `› ` 与纯文本，交互 TTY 提示符 `❯ ` 并在输入前同时绘制上下两条终端宽度分隔线（光标定位回提示符后；空输入清行重绘提示符、保留分隔线；非空提交后光标移到下分隔线下方）；默认路径使用 ANSI 提示符样式，`NO_COLOR` 不使用颜色/样式仍保留必要光标定位；`input("")` 保留行编辑与方向键；`run_chat()` 负责空行忽略、`exit`/`quit`/EOF 退出;捕获 `LLMError` / `AgentError` / `ValueError` 时先 `renderer.abort_turn()`,输出 `错误: ...` 后继续;`agent.chat()` 或 `/compact` 期间的 `KeyboardInterrupt` 取消当前操作，输出换行与 `已取消当前请求。` 后回到输入循环（`chat()` 取消后保存回滚状态，`/compact` 取消保持旧检查点）。
   `run_chat()` 构造 `TerminalRenderer(out, interactive=(input_fn is None and output is None and is_tty(out)), color=supports_color(out) if interactive else False)`，调用 `agent.chat(message, on_event=renderer.on_event)`，正常返回时调用 `renderer.finish_turn(response.text)`；交互终端按 `helloagent/cli/renderer.py` 渲染模型等待/耗时、文本增量/兜底回复、工具调用块、结果摘要、diff/截断与颜色，`helloagent/cli/markdown.py` 流式渲染标题/粗体/行内代码/代码块/列表/表格；非交互/注入流/`TERM=dumb` 只输出纯文本最终回复（临时忽略所有事件，不输出 ANSI/过程块/Markdown）；`NO_COLOR` 关闭颜色但保留可读结构；渲染器/事件回调异常不影响 Agent 状态与最终回复。
15. **内置工具登记**:`tools/__init__.py` 显式 import `count_words` 完成导入即注册,并导出 `register_workspace_tools`;启动装配注册 5 个文件工具;内置工具集合为 `count_words` + 5 个文件工具,本版本不新增工具。
16. **过程事件**(helloagent/events.py、helloagent/agent.py):`ModelRequestStarted(round_index, message_count)`、`TextDelta(text)`、`ModelRequestFinished(round_index, duration_seconds, has_tool_calls)`、`ToolCallStarted(call_id, name, arguments, requires_approval)`、`ToolCallFinished(call_id, name, arguments, result, approval, duration_seconds)`；事件按同步顺序在模型轮次/工具调用阶段发出，参数/结果以深拷贝快照隔离；`Agent.chat(..., on_event=...)` 捕获并忽略回调普通异常；事件不写入历史、步骤记录或会话文件；摘要请求/`compact()` 不产生过程事件；工具开始事件早于确认，拒绝调用也发出结束事件（`approval="denied"`, duration `0.0`）。

## Development Commands

| Command | What It Does |
|---------|--------------|
| `python -m pytest tests/ -v` | 全量单测(假 LLM / 假确认器 / 假摘要器,不调真实 API) |
| `python -m pytest tests/test_config.py -v` | 配置与工作区/会话目录/上下文预算校验单测 |
| `python -m pytest tests/test_llm.py -v` | LLM 客户端非流式/流式解析、工具调用片段组装与错误包装单测 |
| `python -m pytest tests/test_tools.py -v` | 工具契约、网关、截断/元数据与 `count_words` 单测 |
| `python -m pytest tests/test_workspace_tools.py -v` | 工作区文件工具单测 |
| `python -m pytest tests/test_paths.py -v` | 工作区路径边界校验单测 |
| `python -m pytest tests/test_approval.py -v` | 权限与审批单测 |
| `python -m pytest tests/test_session.py -v` | UUID 校验、项目目录、会话列表/最近会话、消息校验、压缩检查点、原子保存与加载错误单测 |
| `python -m pytest tests/test_context.py -v` | token 预算、分组、自动摘要、压缩检查点、手动 compact、只读用量分解与兜底裁剪单测 |
| `python -m pytest tests/test_agent.py -v` | Agent 循环、初始历史、上下文视图、确认流程、过程事件/流式回退与异常隔离单测 |
| `python -m pytest tests/test_startup.py -v` | 启动装配与上下文/摘要器注入单测 |
| `python -m pytest tests/test_cli.py -v` | CLI 默认自动会话、继续/恢复/选择/分叉、斜杠命令（含 `/context`）、`/compact`、阈值提示、每轮保存、终端确认器与交互渲染集成单测 |
| `python -m pytest tests/test_renderer.py -v` | 事件渲染、工具摘要、diff/截断、颜色与非交互降级单测 |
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

2. **显式登记**:普通工具新增后必须在 `tools/__init__.py` 中 import;工作区文件工具由启动装配调用 `register_workspace_tools(workspace_root)` 注册;工具名全工程唯一,重名注册抛 `ValueError`。测试通过 `tests/conftest.py` 自动隔离工具注册表。新增工具后更新测试中精确断言工具集合的用例。
3. **根目录不接受模型参数**:文件工具通过闭包绑定启动时传入的 `workspace_root`;模型只能在 `path` 参数中给出工作区内路径。

### [!] 配置与会话

4. **API key 缺失即失败**:`.env` 不存在或 `DEEPSEEK_API_KEY` 为空时,`load_settings()` 抛 `ConfigError`,CLI 打印 `配置错误: ...` 并返回 1。CI / 测试不需要 key(单测用假 LLM)。
5. **工作区校验**:工作区必须存在且为目录;显式 `workspace` 参数优先于 `HELLOAGENT_WORKSPACE`,再默认当前目录;解析为绝对路径后固定。
6. **会话目录与预算**:`HELLOAGENT_SESSION_DIR` 默认 `~/.helloagent/sessions` 作为会话根目录,其下按工作区哈希建立项目子目录,解析为绝对路径且已存在时必须是目录;`HELLOAGENT_CONTEXT_TOKENS` 默认 32000,必须为正整数;均可在测试中通过 `load_settings({...})` 注入。
7. **环境变量优先于 .env**;配置在启动时读取,修改后需重启。
8. **会话持久化默认开启**:默认自动新建 UUID 会话并逐轮保存;只有 `--no-session-persistence` 时不读取/创建/保存任何会话文件;上下文预算仍在内存中生效;不提供 `--session NAME`。
9. **会话恢复语义**:`--continue` 与 `--resume` 无 ID 只恢复当前工作区合法会话;`--resume ID` 要求 UUID 存在;会话加载失败不覆盖原文件;`list_sessions` 跳过损坏/非法文件;`--fork-session` 生成新 UUID 且不改原文件;恢复/继续/分叉已有会话后 CLI 在提示符前只读回放历史（交互 TTY 渲染 Markdown 与只读工具块，非 TTY 纯文本），不重放历史工具、不恢复授权。
10. **恢复历史不恢复授权**:确认结果不写入会话文件;恢复旧会话后,新的写入调用仍逐次确认或默认拒绝;旧历史中的工具调用不会被重新执行。

### [!] 会话与上下文实现

11. **完整历史与模型视图分离**:Agent 的 `_history` 保存真实消息(首条 system);`ContextManager.build` 返回的模型消息只用于本次 LLM 请求;摘要与裁剪说明不写回 `_history`,也不进入 `conversation_messages()` 或会话文件。
12. **工具调用配对不可拆**:压缩按完整轮次/工具调用组处理;保存、恢复、压缩都必须保证 assistant 的 `tool_calls` 与对应 `tool` 结果成对出现;会话文件校验拒绝悬空调用/孤立结果。
13. **原子写入**:`SessionStore.save` 先校验既有文件、保留 `created_at`,写入同目录临时文件后 `os.replace`;失败清理临时文件并抛 `SessionError`,旧文件保持完整;不提供跨进程锁。
14. **摘要失败兜底**:`ContextManager.build` 捕获摘要器缺失/异常/空或非字符串结果,回退到确定性裁剪并在 system 内容追加 `更早的对话因长度限制已省略。`;不得把摘要失败变成系统异常触发回滚。
15. **压缩检查点**:摘要与覆盖条数写入会话文件 `compaction` 字段(version 2)，完整 `messages` 始终保留；自动/手动压缩都只更新检查点；恢复会话时加载检查点直接复用；摘要失败不提交新检查点；`/compact` 由 CLI 本地命令调用 `Agent.compact()` 并立即保存；运行期用量提示不写入会话文件，恢复后不重放历史 `上下文:` 行，当前用量由只读 `/context` 重新计算。
16. **v3.2 不读取项目记忆**:不包含 `HELLOAGENT_MEMORY_FILE` 或 `CLAUDE.md` 注入逻辑。

### [*] 依赖方向

17. **禁止反向 import**:tools/ 不得 import helloagent/;helloagent/ 不得 import 具体工具文件(通过 tools 包公开接口);`session.py`、`context.py` 不 import CLI、Agent 核心、LLM 客户端实现或工具。
18. **CLI 只依赖 facade、事件契约、审批契约与会话存储接口**:`helloagent/cli/` 不直接访问 Agent 内部历史或 LLM 客户端实现;通过 `conversation_messages()` 获取保存快照、通过 `SessionStore` 保存;终端确认器实现 `Approver` 接口并通过启动装配注入 Agent;渲染器只消费事件与最终回复,不写历史/不参与确认与回滚。

### [*] 权限与路径边界

19. **默认拒绝**:无确认器、EOF、KeyboardInterrupt、确认器异常或返回无效结果时一律拒绝;每次需要确认的调用单独确认,无会话级授权。
20. **拒绝不是异常**:拒绝执行由 Agent 核心生成 `ToolResult.failure("用户拒绝执行")`（有非空 `feedback` 时为 `用户拒绝执行: <feedback>`），使用原调用 ID 写回历史,循环继续,不触发回滚。
21. **路径边界由代码强制**:每次文件访问前调用 `resolve_workspace_path`;`..`、越界绝对路径与符号链接逃逸都拒绝;使用者确认不能绕过路径校验;路径校验失败不产生任何文件改动。
22. **编辑匹配规则**:`edit_file` 只在 `old_text` 非空且精确出现一次时替换;0 次或多次返回失败且文件不变。

### [*] 编排循环

23. **悬挂 tool_call**:LLM 请求工具调用后、结果回传前若发生异常,历史中会留下无结果的 tool_call,下一次 LLM 调用报错。对策:循环内系统级异常时回滚本轮历史(已实现,勿移除);被拒绝的调用仍须写回配对失败结果。
24. **MAX_ROUNDS 护栏**:单请求最多 `max_rounds` 轮模型调用,超限抛 `AgentError("达到最大轮数(N)，已中止")`;历史保留已配对的调用/结果;被拒绝的调用仍产生工具结果并计入轮数;回滚只撤销本轮新增消息,初始历史与之前轮次保留。
25. **工具错误不抛异常**:工具业务失败(含路径越界、文件错误、匹配失败)以 `ToolResult(ok=False)` 返回;网关 `call()` 是最后的兜底。

### [!] 事件、流式与终端渲染

26. **事件只是观察**:过程事件不写入历史、步骤记录或会话文件;事件参数/结果必须深拷贝快照;回调普通 `Exception` 被隔离忽略，不得触发回滚或中断;不发出模型内部思考或虚构进度。
27. **流式失败整轮回滚**:模型后端提供 `stream` 时 Agent 优先使用，否则回退 `complete`;流式只发文本增量，工具调用参数片段必须完整组装后再解析/确认/执行;流式失败或 `KeyboardInterrupt` 仍整轮回滚，不补发成功结束事件;没有流式增量时由 CLI 最终回复兜底渲染。
28. **渲染只在交互终端**:`interactive` 仅当未注入输入/输出且 `out` 为 TTY 且 `TERM != dumb`;非交互/重定向/注入流只输出纯文本最终回复，忽略所有事件且不输出 ANSI/Markdown;`NO_COLOR` 关闭 ANSI 但保留纯文本结构;不引入 `rich` 等终端依赖。
29. **工具展示元数据不污染模型**:`ToolResult.metadata` 仅供事件/渲染使用，网关截断时保留，`_serialize` 与完整历史/会话文件忽略它;diff 仅用于 `write_file`/`edit_file` 成功结果，失败/拒绝不展示 diff。
30. **恢复历史只读渲染**:交互 TTY 中回放复用 `TerminalRenderer.render_history()` 渲染 Markdown 与只读工具调用/结果块；历史未持久化的耗时/确认不伪造，`write_file` 无展示元数据时以“已写入”展示参数差异；非 TTY 保持纯文本用户消息+最终正文；运行期事件/耗时/diff 不持久化、不重放，历史工具绝不重新执行或恢复授权。

### [*] 测试

31. **单测不调真实 API**:用 `ScriptedLLM`/流式假模型按脚本回放 `ModelReply` 与文本增量、`FakeOpenAI` 模拟 SDK 响应(含流式 chunk)、假确认器回放允许/拒绝、假摘要器回放摘要/异常、假事件回调记录事件、受控输出流/FakeTTY 验证渲染;文件测试使用 `tmp_path`;会话测试使用临时会话目录;不新增真实 API、真实终端或真实 TTY 测试。
32. **测试隔离**:`tests/conftest.py` 自动保存/恢复工具注册表,避免工作区文件工具跨测试污染;配置测试直接传 env 映射;确认流程测试注入假确认器;会话与上下文测试使用临时目录与假摘要器,不触碰真实用户目录;渲染测试显式传入 `interactive`/`color` 开关与假输出流。

## Test Structure

```
tests/
├── conftest.py            # 工具注册表隔离夹具
├── test_config.py         # 配置默认值 / 覆盖 / 工作区 / 会话目录 / 上下文预算 / ConfigError
├── test_llm.py            # 非流式/流式请求 / 文本与工具调用解析/组装 / 非法 JSON / 错误包装
├── test_tools.py          # 工具契约 / 网关兜底 / 截断与 metadata 保留 / requires_approval / count_words
├── test_workspace_tools.py # 文件工具 / 搜索 / 编辑 / diff 展示元数据 / 失败结果
├── test_paths.py          # 工作区路径边界校验
├── test_approval.py       # 确认请求 / 默认拒绝 / 确认器接口
├── test_session.py        # UUID / 项目目录 / 列表与最近会话 / 消息校验 / 压缩检查点 / 原子保存 / 加载错误
├── test_context.py        # token 预算 / 消息分组 / 自动摘要 / 压缩检查点 / 手动 compact / 只读用量分解 / 兜底裁剪
├── test_agent.py          # 编排循环 / 初始历史 / 上下文视图 / 确认流程 / 过程事件与流式回退
├── test_startup.py        # 启动装配 / 上下文管理与摘要器注入
├── test_renderer.py       # 事件渲染 / 工具摘要 / diff 与截断 / 历史回放 / 颜色与非交互降级
├── test_markdown.py       # 流式 Markdown 结构 / 盒式表格对齐 / 分段输入 / 颜色降级
└── test_cli.py            # 输入循环 / 启动横幅与提示框 / 自动会话 / 恢复回放 / 斜杠命令 / /context / 阈值提示 / 每轮保存 / 终端确认器 / 交互渲染集成
```

契约场景清单:docs/build-agent/03-memory-agent/10-assembly-and-testing.md。

## Spec Maintenance

**SDD hard rules:**

1. **Invoke `/maestro:spec` before any edit to `specs/` files** — the methodology must be loaded before touching spec content.
2. **Spec-first ordering**: any feat/fix that affects a contract documented in `specs/` must (a) update the affected spec to the target state **before** implementing, (b) verify the implementation against the spec **after** coding (conformance check), and (c) list the affected spec files in the commit body.
