# Architecture：定位、原则与决策记录

> **Version:** v4.8 | **Last Updated:** 2026-12-27

## 1. 目的与边界

本文档记录 HelloAgent v3.0 的**架构原理与关键决策（Why）**，回答“为什么这样分层、为什么做这些取舍”。

| 内容 | 权威位置 |
|---|---|
| 跨层契约（WHAT：工具契约、审批契约、Agent facade、会话与上下文契约） | `specs/interfaces/` |
| 模块契约与依赖方向（HOW） | `specs/modules/` |
| 内置工具行为约定 | `specs/modules/spec_builtin_tools.md` |
| 课程与验收场景 | `docs/build-agent/03-memory-agent/`（验收见 `docs/build-agent/03-memory-agent/10-assembly-and-testing.md`） |
| 能力地图与最新版使用说明 | `docs/handbook/`（`capabilities.md`、`usage.md`） |
| 文档分层与课程/契约边界 | `CLAUDE.md` 的 §Documentation Layers & Boundaries、`specs/spec_course_docs.md` |

本文档不重复定义上述内容，只记录其背后的动机与权衡。

## 2. 项目定位

**HelloAgent：按《构建 Agent》课程主题 03 实现的有记忆的 Agent，用 Python 从零实现。**

v3.0 在 v2.0 工作区 Agent 的基础上增加会话保存与恢复、上下文压缩：

- 按 Claude Code 的使用方式管理会话：默认自动创建 UUID 会话并保存；支持继续最近会话、按 ID 或交互式选择恢复会话、恢复时分叉新会话；
- 会话文件按工作区隔离存放，带版本化 JSON（v2，含可选压缩检查点）保存到本机；一个会话绑定一个工作区；
- 会话文件不保存密钥、系统指令或确认授权；恢复历史不会恢复授权；
- 完整历史与模型上下文视图分离：自动/手动压缩更新持久化检查点（摘要 + 已覆盖消息数），不删除完整消息与会话历史；
- 上下文超过 token 预算时按完整轮次摘要较早内容；每轮展示用量与阈值，保留 `/compact` 手动压缩与 `/help`、`/status` 等斜杠命令；摘要失败时使用只读兜底裁剪；
- 恢复、继续或分叉已有会话时，在终端按正常对话格式回放恢复后的会话历史：提示符前缀的用户消息与最终助手正文；不显示角色标签、工具过程或压缩摘要；
- 文件工具、逐次确认、工作区路径边界、回滚与最大轮数语义保持不变。

v3.0 保留纯计算工具 `count_words`；不包含系统命令执行（`run_command`）、网络访问、文件删除、流式输出、步骤过程可视化、项目记忆文件注入、向量记忆/RAG/MCP、会话搜索/重命名/删除/云同步与多 Agent。

## 3. 架构原则

1. **应用层完全无感知**：工具是 Python 函数 + 元数据，不知道 LLM、会话或上下文压缩的存在；文件工具接收启动时注入的工作区根目录，可独立单测、独立调用。
2. **编排层不认识具体工具实现**：只认识工具契约（名字、描述、参数 JSON Schema、确认要求标记），新增工具编排层零改动。
3. **契约就是对外接口**：每个工具以统一契约暴露，网关只认契约。
4. **工具结果统一**：执行结果统一用 `ToolResult` 表示，失败也是正常返回值；超长结果由网关统一截断并标记；错误消息交给 LLM 解释，不抛异常打断对话。
5. **安全边界由代码强制**：路径边界、确认要求与默认拒绝都由程序执行，不依赖系统指令中给模型的文字要求；恢复会话不恢复授权。
6. **确认可替换、可测试**：确认器通过接口注入，终端提示只是其中一种实现，测试可替换为假确认器。
7. **完整历史与模型视图分离**：真实对话消息保存在完整历史与会话文件；模型上下文视图可以含摘要或省略较早内容，但不得改写完整历史。
8. **单向依赖**：CLI 依赖核心、审批接口与会话存储；核心依赖模型客户端、审批接口、工具网关与会话上下文；会话与上下文只依赖标准库与注入的摘要器接口；禁止反向依赖。

## 4. 分层与依赖方向

| 层 | 职责 | 实现 | 契约 |
|---|---|---|---|
| 交互层（CLI） | 解析工作区与会话选项、选择/恢复/分叉会话、按正常对话格式回放恢复历史、读取输入、展示确认提示、调用 Agent、打印回复与错误、每轮后保存会话 | `helloagent/cli/` | `modules/spec_cli.md`、`interfaces/spec_agent_facade.md`、`interfaces/spec_approval_contract.md`、`interfaces/spec_session_context_contract.md` |
| 任务编排层 | 配置、完整历史、Agent 循环、确认步骤、LLM 访问、护栏与回滚、启动装配 | `helloagent/` | `interfaces/spec_agent_facade.md`、`interfaces/spec_session_context_contract.md`、`modules/spec_agent_loop.md`、`modules/spec_approval.md`、`modules/spec_startup.md`、`modules/spec_llm.md`、`modules/spec_config.md` |
| 会话与上下文 | 会话文件读写校验、工作区项目目录、会话列表与摘要、原子写入、上下文预算、消息分组、摘要与兜底裁剪 | `helloagent/session.py`、`helloagent/context.py` | `interfaces/spec_session_context_contract.md`、`modules/spec_session_context.md` |
| 权限与审批 | 确认请求、确认结果、确认器接口、默认拒绝 | `helloagent/approval.py` | `interfaces/spec_approval_contract.md`、`modules/spec_approval.md` |
| 工具网关层 | 工具注册、Schema 汇总、确认要求查询、按名调度、结果截断 | `tools/registry.py`、`tools/__init__.py` | `interfaces/spec_tool_contract.md` |
| 应用层 | 工作区文件工具、路径边界校验、纯计算工具 | `tools/workspace_tools.py`、`tools/paths.py`、`tools/count_words.py` | `interfaces/spec_tool_contract.md`、`modules/spec_builtin_tools.md` |

依赖方向单一事实源见 [`modules/index.md`](modules/index.md)：

```text
helloagent/cli/ → helloagent/（agent / approval / startup / session / context）→ tools/__init__.py（网关）→ 各工具文件
```

关键约束：

- CLI 与 core 分离，核心不依赖任何前端；
- 网关是编排层与应用层之间**唯一的耦合点**；
- 编排层不 import 具体工具文件（启动装配通过 `tools` 包公开的注册接口注册工作区工具）；
- 工具文件不 import 编排层，`tools/` 零框架依赖；
- 权限与审批不依赖终端、模型客户端、会话存储或工具实现；
- 会话与上下文不依赖具体模型客户端、CLI、Agent 核心或工具实现；摘要通过注入的摘要器接口调用；
- 文件工具不接受模型传入的工作区根目录；
- Agent 核心不直接读写会话文件，只通过上下文管理构造模型视图并提供完整历史快照；
- CLI 通过 `SessionStore` 选择、加载与保存会话，并从返回的 `SessionData` 只读渲染恢复历史；启动装配只负责按初始历史与上下文管理创建 Agent。

## 5. 关键设计决策

| 决策项 | 结论 | 理由 |
|---|---|---|
| 参考行为 | 《构建 Agent》主题 03 + Claude Code 风格的会话使用方式 | 与课程文档的 7 单元划分、能力边界和验收场景保持一致；会话命令贴近开发者熟悉的使用方式 |
| LLM 服务商 | DeepSeek | OpenAI 兼容协议，便于用 `openai` SDK 封装 |
| SDK | `openai` SDK | 支持 Function Calling；封装在 `helloagent/llm.py`，换 SDK 只改此模块 |
| LLM 调用方式 | 非流式 | v3.0 一次调用返回完整文本或工具调用，摘要请求复用同一接口；不引入流式 |
| 工具集 | 工作区文件工具 + `count_words` | 保持 v2.0 能力与安全边界；本主题不新增工具 |
| 工作区边界 | 固定工作区根目录 + 应用层路径校验 | 每次访问前解析真实路径并检查包含关系；不是操作系统级沙箱 |
| 确认策略 | 写入工具逐次确认，默认拒绝；确认结果不持久化 | 无确认器、EOF、中断、异常或回答不明确时拒绝；恢复历史不恢复授权 |
| 状态范围 | 自动 UUID 会话 + 默认逐轮保存；`--no-session-persistence` 保留临时模式 | 默认行为对齐 Claude Code：普通运行即可被 `--continue` / `--resume` 恢复；不提供自定义 `--session NAME` |
| 会话恢复方式 | `--continue` 最近会话；`--resume [SESSION_ID]` 按 ID 恢复或打开交互选择器；`--fork-session` 复制为新会话 | 对齐 Claude Code 的会话命令与交互习惯；会话 ID 为规范小写 UUID |
| 恢复后历史回放 | 继续/恢复/分叉已有会话时，在提示符前按正常对话格式回放用户消息与最终助手回复；不显示角色标签、工具过程或压缩摘要 | 对齐 Claude Code 恢复后与未中断对话一致的体验；只读展示，不重新执行工具、不恢复授权、不改写会话文件 |
| 会话目录 | 默认会话根目录 `~/.helloagent/sessions`，其下按工作区哈希建立项目子目录 | 避免不同工作区会话混用，列表与最近会话查询只需扫描当前工作区目录；不提供跨进程锁 |
| 会话文件写入 | 临时文件 + 原子替换 + 版本化 JSON（v2 兼容读取 v1） | 避免中途失败破坏已有会话；加载失败不覆盖原文件；压缩检查点随会话持久化 |
| 上下文预算 | 按消息与工具说明近似估算 token 数（ASCII 约 4 字符/token，非 ASCII 约 1 字符/token），默认 32000 tokens | 不引入 tokenizer 依赖；每轮显示估算用量与阈值，超过阈值自动压缩 |
| 上下文压缩 | 完整历史与模型视图分离；自动/手动压缩写入持久化检查点；摘要失败只读兜底裁剪 | 保留真实历史与工具配对；恢复会话直接复用检查点；摘要失败不中断当前回答 |
| 上下文存储 | 会话文件 v2 保存完整消息与可选压缩检查点 | 原始消息完整保留；恢复后直接复用检查点；`/compact` 手动压缩会立即保存 |
| 配置方案 | `.env` + 环境变量 + CLI 选项 | Key 不入库；显式参数 > 环境变量 > 默认当前目录；会话目录与上下文预算可配置 |
| 工具注册方式 | 纯计算工具导入即注册；工作区文件工具启动时按根目录注册 | 文件工具需要绑定工作区根目录，不能无条件全局注册 |
| 文档与契约分层 | `docs/build-agent/` 课程与验收；`docs/handbook/` 能力地图与最新版使用说明；`specs/` 契约与决策 | 单一事实源，课程文档与代码契约互不重复定义；实践手册不展开契约或源码 |
| 契约变更流程 | SDD：先更新 spec，再实现，最后做一致性核对 | 契约是目标状态，代码向契约看齐 |

## 6. 错误处理原则

- **配置错误**：`load_settings()` 抛出 `ConfigError`，CLI 打印可读提示并退出（退出码 1）。
- **会话选择/加载错误**：`SessionStore.load_existing()` / 列表为空 / 选择无效 / 加载校验失败抛出 `SessionError`；启动阶段输出可读提示并退出（退出码 1），不进入对话、不覆盖原文件。
- **会话保存错误**：`SessionStore.save()` 抛出 `SessionError`；CLI 输出独立错误提示后继续输入循环，内存完整历史保留，目标文件保持旧内容。
- **模型/网络错误**：`LLMClient` 包装为 `LLMError`；Agent 核心回滚本轮新增历史后上抛，CLI 打印错误并继续。摘要请求中的模型错误由上下文管理捕获并转为兜底裁剪。
- **工具业务错误**：工具返回失败 `ToolResult`，由编排层回传给模型解释；路径越界、文件不存在、替换失败均属此类。
- **使用者拒绝执行**：不执行工具，由 Agent 核心生成 `ToolResult.failure("用户拒绝执行")`（若确认决定带非空 `feedback`，错误信息为 `"用户拒绝执行: <feedback>"`），使用原调用 ID 写回历史，循环继续，不回滚。
- **参数/未知工具错误**：工具网关统一返回失败 `ToolResult`，不向编排层抛异常。
- **超长工具结果**：工具网关截断并标记 `truncated=True`，编排层序列化时保留截断说明。
- **超长上下文**：上下文管理按不可拆分消息组摘要或兜底裁剪；单条消息组超预算时整组保留，必要时由模型客户端报错并按模型错误处理。
- **超轮数护栏**：Agent 循环超过 `max_rounds` 时抛出 `AgentError`，保留已配对的调用与结果历史。
- **非法输入**：消息不是字符串或无法进行 UTF-8 编码时，在修改历史前抛出 `ValueError`；非法初始历史在构造 Agent 时抛出 `ValueError`。
- **确认失败**：无确认器、输入结束、中断、确认器异常或无效决定均按拒绝处理（默认拒绝），不触发系统级异常。
