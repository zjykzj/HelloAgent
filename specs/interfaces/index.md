# Interfaces — Specification Index

> **Status:** Canonical — these documents define the authoritative
> cross-layer contracts for HelloAgent.

## What This Layer Covers

两层之间的对外契约:

- **工具契约 + 网关协议** —— 编排层与应用层之间的唯一耦合点
- **Agent facade** —— 交互层(CLI / Web)与编排层之间的唯一依赖

它们是阶段一(scratch/ 从零手写)与阶段二(framework/ Pi Agent)**必须共同满足**的客观契约,
即"换框架只改编排层"命题的验收依据。

## Documents

| # | Document | Purpose |
|---|----------|---------|
| 1 | `spec_tool_contract.md` | ToolSpec/ToolResult 契约类型 + 网关协议(register / get_schemas / call) |
| 2 | `spec_agent_facade.md` | Agent facade:chat / reset / history 与 AgentResponse 回复协议 |

## Relationship to Other Layers

- 对应实现:tools/(spec.py、registry.py)、scratch/core/(agent.py)——内部结构见 `modules/`
- 验收清单:contracts/scenarios.md 引用本层定义的语义
- 独立于:任何具体 Agent 框架(手写与 Pi 均须满足)

## Reading Order

- 新人 → 先读 `spec_tool_contract.md`,再读 `spec_agent_facade.md`
- 接入新工具 → `spec_tool_contract.md` §5 模板
- 换前端 / 换框架(V1 / V2)→ `spec_agent_facade.md` §4 稳定性承诺
