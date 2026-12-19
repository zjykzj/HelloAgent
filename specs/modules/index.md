# Modules — Specification Index

> **Status:** Canonical — these documents define the authoritative
> module contracts for HelloAgent.

## What This Layer Covers

内部模块契约:模块的公开接口、设计约束、依赖方向。**实现细节不在此定义。**

## 架构与依赖方向(单一事实源)

```
helloagent/cli/ → helloagent/ → tools/__init__.py(网关) → 各工具文件
```

硬约束:

- **单向,禁止反向**:tools/ 内工具文件不 import helloagent/;编排层不 import 具体工具文件
- **tools/ 零框架依赖**:工具 = 纯函数 + ToolSpec 元数据,对 LLM 无感知
- **core 前端无关**:核心不 import 任何前端;CLI 只消费 Agent facade
- **不预留未实现阶段**:功能完善后才评估其他集成,不创建空壳目录

## Documents

| # | Document | Purpose |
|---|----------|---------|
| 1 | `spec_llm.md` | LLMClient 流式接口、错误包装与配置契约 |
| 2 | `spec_agent_loop.md` | 编排循环:历史、权限、回滚、会话、压缩、项目记忆 |
| 3 | `spec_cli.md` | CLI 参数、斜杠命令、渲染、权限确认、会话选择 |
| 4 | `spec_builtin_tools.md` | 内置工具(Bash/Read/Write/Edit/Glob/Grep)行为契约 |

## Relationship to Other Layers

- interfaces/(WHAT)定义跨层契约;modules/(HOW)定义各模块如何满足
- 架构原理与决策记录见 [architecture.md](../architecture.md)
- 验收场景见 `contracts/scenarios.md`

## Reading Order

- 新人 → 先读 [architecture.md](../architecture.md) 与 interfaces/,再读本层
- 改核心 → 对应模块 spec
- 加工具 → `modules/spec_builtin_tools.md` 与 `interfaces/spec_tool_contract.md`
