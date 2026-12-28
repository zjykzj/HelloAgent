# Interfaces — Specification Index

> **Status:** Canonical — these documents define the authoritative
> cross-layer contracts for HelloAgent v4.0.

## What This Layer Covers

两层之间的对外契约：

- **工具契约 + 网关协议** —— 编排层与应用层之间的唯一耦合点
- **Agent facade** —— 交互层（CLI）与编排层之间的唯一依赖
- **Agent 过程事件** —— 核心向交互层发出的只读观察事件协议
- **审批契约** —— 权限与审批单元与确认器实现（交互入口）之间的接口
- **会话与上下文契约** —— 会话文件格式、会话存储、模型上下文视图与摘要器接口

它们是所有交互前端消费编排层、以及所有工具接入网关时必须共同满足的客观契约。

## Documents

| # | Document | Purpose |
|---|----------|---------|
| 1 | `spec_tool_contract.md` | `ToolSpec`（含确认要求标记）/ `ToolResult`（含展示元数据）契约类型 + 网关协议（`register` / `schemas` / `requires_approval` / `call`），含 Claude Code 对齐文件工具（`Glob`/`Grep`/`Read`/`Write`/`Edit`）、`Bash` 工具接入与 30000 字符结果上限 |
| 2 | `spec_agent_facade.md` | Agent facade：构造（含初始历史、上下文管理与确认器）、`chat`（含过程事件回调）、历史快照与异常契约 |
| 3 | `spec_agent_events.md` | Agent 过程事件类型、顺序、耗时、只读快照与回调隔离契约 |
| 4 | `spec_approval_contract.md` | 确认请求（含 `Bash` 完整命令 `command` 字段）、确认结果、确认器接口与默认拒绝规则 |
| 5 | `spec_session_context_contract.md` | UUID 会话文件格式版本 2（含压缩检查点，兼容读取 v1）、按工作区隔离的 `SessionStore`（加载/保存/列表/最近会话）、`SessionData`/`CompactionState`/`SessionSummary`、`ContextManager`（预算/压缩/`compact`）与 `Summarizer` 接口；命令调用结果按普通工具消息保存，cwd 运行期状态不持久化 |

## Relationship to Other Layers

- 对应实现：`tools/(spec.py、registry.py、command_tools.py、command_runner.py)`、`helloagent/(agent.py、events.py、approval.py、session.py、context.py)`——内部结构见 `modules/`
- 验收清单：`docs/build-agent/04-command-agent/11-assembly-and-testing.md` 引用本层定义的语义（v3.0 基线见 `docs/build-agent/03-memory-agent/10-assembly-and-testing.md`）
- 独立于：具体前端（CLI 只消费本层 facade、过程事件、审批接口与会话存储接口）

## Reading Order

- 新人 → 先读 `spec_tool_contract.md`，再读 `spec_agent_facade.md`、`spec_agent_events.md`、`spec_approval_contract.md` 与 `spec_session_context_contract.md`
- 接入新工具 → `spec_tool_contract.md`
- 命令执行与 `Bash` 工具 → `spec_tool_contract.md`、`modules/spec_command_execution.md`、`spec_approval_contract.md`、`spec_agent_facade.md`
- 扩展前端 / 消费 Agent → `spec_agent_facade.md`、`spec_agent_events.md`、`spec_approval_contract.md`
- 会话持久化 / 上下文压缩 → `spec_session_context_contract.md`
