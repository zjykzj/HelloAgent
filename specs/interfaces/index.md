# Interfaces — Specification Index

> **Status:** Canonical — these documents define the authoritative
> cross-layer contracts for HelloAgent v1.0.

## What This Layer Covers

两层之间的对外契约：

- **工具契约 + 网关协议** —— 编排层与应用层之间的唯一耦合点
- **Agent facade** —— 交互层（CLI）与编排层之间的唯一依赖

它们是所有交互前端消费编排层、以及所有工具接入网关时必须共同满足的客观契约。

## Documents

| # | Document | Purpose |
|---|----------|---------|
| 1 | `spec_tool_contract.md` | `ToolSpec` / `ToolResult` 契约类型 + 网关协议（`register` / `get_schemas` / `get_spec` / `call`） |
| 2 | `spec_agent_facade.md` | Agent facade：构造、`chat`、`history` 与异常契约 |

## Relationship to Other Layers

- 对应实现：`tools/(spec.py、registry.py)`、`helloagent/(agent.py)`——内部结构见 `modules/`
- 验收清单：`docs/practice/v1.0/scenarios.md` 引用本层定义的语义
- 独立于：具体前端（CLI 只消费本层 facade）

## Reading Order

- 新人 → 先读 `spec_tool_contract.md`，再读 `spec_agent_facade.md`
- 接入新工具 → `spec_tool_contract.md`
- 扩展前端 / 消费 Agent → `spec_agent_facade.md`
