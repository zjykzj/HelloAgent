# Modules — Specification Index

> **Status:** Canonical — these documents define the authoritative
> module contracts for HelloAgent v2.0.

## What This Layer Covers

内部模块契约：模块的公开接口、设计约束、依赖方向。**实现细节不在此定义。**

## 架构与依赖方向（单一事实源）

```text
helloagent/cli/ → helloagent/（agent / approval / startup）→ tools/__init__.py（网关）→ 各工具文件
```

硬约束：

- **单向，禁止反向**：`tools/` 内工具文件不 import `helloagent/`；编排层不 import 具体工具文件（只通过 `tools` 包公开的网关/注册接口）
- **tools/ 零框架依赖**：工具 = 函数 + `ToolSpec` 元数据，对 LLM 无感知
- **core 前端无关**：核心不 import 任何前端；确认器由交互入口实现并通过接口注入
- **权限与审批独立**：`helloagent/approval.py` 不依赖 CLI、模型客户端或具体工具
- **工作区固定**：文件工具接收启动时传入的工作区根目录，不接受模型提供的根目录
- **不预留未实现结构**：当前版本不创建未使用的目录或空壳

## Documents

| # | Document | Purpose |
|---|----------|---------|
| 1 | `spec_config.md` | 配置读取、默认值、工作区路径校验与 `ConfigError` 契约 |
| 2 | `spec_startup.md` | 启动装配：注册工作区工具、创建客户端与 Agent、注入确认器 |
| 3 | `spec_llm.md` | `LLMClient` 非流式接口、回复解析与错误契约 |
| 4 | `spec_approval.md` | 权限与审批：确认请求构造、确认器接口调用与默认拒绝 |
| 5 | `spec_agent_loop.md` | Agent 循环、历史、确认步骤、拒绝结果、回滚与护栏契约 |
| 6 | `spec_cli.md` | CLI 参数、启动、输入循环、终端确认器与错误处理契约 |
| 7 | `spec_builtin_tools.md` | 内置工作区文件工具与 `count_words` 行为契约 |

## Relationship to Other Layers

- interfaces/（WHAT）定义跨层契约；modules/（HOW）定义各模块如何满足
- 架构原理与决策记录见 [architecture.md](../architecture.md)
- 验收场景见 `docs/02-workspace-agent/09-assembly-and-testing.md`

## Reading Order

- 新人 → 先读 [architecture.md](../architecture.md) 与 interfaces/，再读本层
- 改核心 → `spec_agent_loop.md`、`spec_startup.md`
- 改确认流程 → `spec_approval.md`、`spec_cli.md`
- 加工具 → `modules/spec_builtin_tools.md` 与 `interfaces/spec_tool_contract.md`
