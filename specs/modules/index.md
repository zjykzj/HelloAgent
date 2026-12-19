# Modules — Specification Index

> **Status:** Canonical — these documents define the authoritative
> module contracts for HelloAgent.

## What This Layer Covers

内部模块契约:模块的公开接口、设计约束、依赖方向。**实现细节不在此定义。**

## 架构与依赖方向(单一事实源)

```
scratch/cli/ → scratch/core/ → tools/__init__.py(网关) → 各工具文件
```

硬约束:

- **单向,禁止反向**:tools/ 内算法文件不 import 编排层;编排层不 import 具体算法文件
- **tools/ 零框架依赖**:算法 = 纯函数 + ToolSpec 元数据,对 LLM 无感知
- **core 前端无关**:core 不 import 任何前端;CLI / Web 纯消费

## Documents

| # | Document | Purpose |
|---|----------|---------|
| 1 | `spec_llm.md` | LLMClient 接口与配置契约 |
| 2 | `spec_agent_loop.md` | 编排循环:会话历史、护栏、回滚、步骤记录 |

## Relationship to Other Layers

- interfaces/(WHAT)定义跨层契约;modules/(HOW)定义各模块如何满足
- 阶段二 framework/ 替换本层的 core 部分,同样受 interfaces/ 约束
- 架构原理与决策记录见 [architecture.md](../architecture.md)

## Reading Order

- 新人 → 先读 [architecture.md](../architecture.md) 与 interfaces/,再读本层
- 改核心 → 对应模块 spec
