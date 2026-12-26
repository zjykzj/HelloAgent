# Interfaces — Specification Index

> **Status:** Canonical — these documents define the authoritative
> cross-layer contracts for HelloAgent v2.0.

## What This Layer Covers

两层之间的对外契约：

- **工具契约 + 网关协议** —— 编排层与应用层之间的唯一耦合点
- **Agent facade** —— 交互层（CLI）与编排层之间的唯一依赖
- **审批契约** —— 权限与审批单元与确认器实现（交互入口）之间的接口

它们是所有交互前端消费编排层、以及所有工具接入网关时必须共同满足的客观契约。

## Documents

| # | Document | Purpose |
|---|----------|---------|
| 1 | `spec_tool_contract.md` | `ToolSpec`（含确认要求标记）/ `ToolResult` 契约类型 + 网关协议（`register` / `schemas` / `requires_approval` / `call`） |
| 2 | `spec_agent_facade.md` | Agent facade：构造（含工作区与确认器）、`chat`、`history` 与异常契约 |
| 3 | `spec_approval_contract.md` | 确认请求、确认结果、确认器接口与默认拒绝规则 |

## Relationship to Other Layers

- 对应实现：`tools/(spec.py、registry.py)`、`helloagent/(agent.py、approval.py)`——内部结构见 `modules/`
- 验收清单：`docs/02-workspace-agent/09-assembly-and-testing.md` 引用本层定义的语义
- 独立于：具体前端（CLI 只消费本层 facade 与审批接口）

## Reading Order

- 新人 → 先读 `spec_tool_contract.md`，再读 `spec_agent_facade.md` 与 `spec_approval_contract.md`
- 接入新工具 → `spec_tool_contract.md`
- 扩展前端 / 消费 Agent → `spec_agent_facade.md`、`spec_approval_contract.md`
