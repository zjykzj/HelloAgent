# Modules — Specification Index

> **Status:** Canonical — these documents define the authoritative
> module contracts for HelloAgent v4.0.

## What This Layer Covers

内部模块契约：模块的公开接口、设计约束、依赖方向。**实现细节不在此定义。**

## 架构与依赖方向（单一事实源）

```text
helloagent/cli/ → helloagent/（agent / events / approval / startup / session / context）→ tools/__init__.py（网关）→ 各工具文件
```

硬约束：

- **单向，禁止反向**：`tools/` 内工具文件不 import `helloagent/`；编排层不 import 具体工具文件（只通过 `tools` 包公开的网关/注册接口）
- **tools/ 零框架依赖**：工具 = 函数 + `ToolSpec` 元数据，对 LLM 无感知；命令执行工具（`tools/command_tools.py` / `tools/command_runner.py`）只依赖标准库
- **core 前端无关**：核心不 import 任何前端；确认器由交互入口实现并通过接口注入；过程事件通过 CLI 传入的回调发出，核心只依赖事件数据结构，不 import CLI，渲染错误不影响核心状态
- **权限与审批独立**：`helloagent/approval.py` 不依赖 CLI、模型客户端、会话存储或具体工具
- **会话与上下文独立**：`helloagent/session.py`、`helloagent/context.py` 不依赖 CLI、Agent 核心或具体模型客户端；`context.py` 只通过 `Summarizer` 协议调用摘要能力
- **核心不读写会话文件**：Agent 只维护完整历史并通过 `ContextManager.build` 构造模型上下文视图，提供不含系统指令的完整历史快照；会话选择与保存由 CLI 通过 `SessionStore` 完成
- **工作区固定**：文件工具接收启动时传入的工作区根目录，不接受模型提供的根目录；命令执行工具接收同一固定工作区根目录作为初始 cwd 与越界重置目标，不接受模型传入工作目录；命令执行不是沙箱
- **命令状态隔离**：命令执行器持有会话级运行期 cwd，不写入历史或会话文件；启动装配传入净化后的环境（不包含模型访问密钥）
- **不预留未实现结构**：当前版本不创建未使用的目录或空壳

## Documents

| # | Document | Purpose |
|---|----------|---------|
| 1 | `spec_config.md` | 配置读取、默认值、工作区/会话目录/上下文预算校验与 `ConfigError` 契约 |
| 2 | `spec_startup.md` | 启动装配：注册工作区文件工具与 `Bash` 工具、净化命令环境、创建客户端/上下文/Agent、注入确认器与初始历史 |
| 3 | `spec_llm.md` | `LLMClient` 非流式与流式接口、回复解析/组装、文本增量回调与错误契约（含无工具请求复用） |
| 4 | `spec_approval.md` | 权限与审批：确认请求构造（含 `Bash` 完整命令）、确认器接口调用与默认拒绝 |
| 5 | `spec_agent_loop.md` | Agent 循环、完整历史、初始历史、模型上下文视图、过程事件与流式调用边界、确认步骤、工具结果序列化、拒绝/命令失败结果、回滚与护栏契约 |
| 6 | `spec_cli.md` | CLI 参数、会话选择、启动与恢复历史回放、输入循环、过程事件渲染（含 `Bash`）、diff/Markdown/终端降级、终端确认器、每轮保存与错误处理契约 |
| 7 | `spec_builtin_tools.md` | 内置工作区文件工具（`Glob`/`Grep`/`Read`/`Write`/`Edit`，含展示元数据）、`Bash` 工具注册与 `count_words` 行为契约 |
| 8 | `spec_session_context.md` | 会话存储（UUID/工作区项目目录/列表/最近会话/格式校验/原子写入/压缩检查点）与上下文管理（token 预算/分组/摘要/兜底/手动 `compact`）行为契约 |
| 9 | `spec_command_execution.md` | `Bash` 命令执行器：参数、cwd 持久化与重置、非交互 shell、超时与进程组清理、输出捕获/截断、退出码解释、环境净化与非沙箱边界 |

## Relationship to Other Layers

- interfaces/（WHAT）定义跨层契约；modules/（HOW）定义各模块如何满足
- 架构原理与决策记录见 [architecture.md](../architecture.md)
- 文档分层与边界（课程 `docs/build-agent/`、实践手册 `docs/handbook/` ↔ `specs/` ↔ 代码工程）见项目根目录 `CLAUDE.md` 的 §Documentation Layers & Boundaries；CLI 交互与展示行为以 `spec_cli.md` 为权威契约
- 课程文档编写规范见 [spec_course_docs.md](../spec_course_docs.md)
- 课程验收场景见 `docs/build-agent/04-command-agent/11-assembly-and-testing.md`（v3.0 基线见 `docs/build-agent/03-memory-agent/10-assembly-and-testing.md`）

## Reading Order

- 新人 → 先读 [architecture.md](../architecture.md) 与 interfaces/，再读本层
- 改核心 → `spec_agent_loop.md`、`spec_startup.md`
- 改事件、流式或终端呈现 → `spec_agent_events.md`、`spec_llm.md`、`spec_agent_loop.md`、`spec_cli.md`
- 改确认流程 → `spec_approval.md`、`spec_cli.md`
- 改命令执行 → `spec_command_execution.md`、`spec_builtin_tools.md`、`spec_cli.md`、`spec_startup.md`
- 改会话或上下文 → `spec_session_context.md`、`spec_cli.md`、`spec_config.md`
- 加工具 → `modules/spec_builtin_tools.md` 与 `interfaces/spec_tool_contract.md`
