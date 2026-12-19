# 项目路线与进度

> 本页记录 v1.0 的范围、开发检查点与当前进度。验收场景清单见
> [docs/practice/v1.0/scenarios.md](https://github.com/zjykzj/HelloAgent/blob/main/docs/practice/v1.0/scenarios.md)；
> 架构与契约见 [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md)；
> 实践文档见 [动手 Agent](docs/practice/index.md)。

- 定位：**用 Python 从零实现一个迷你 Claude Code CLI，按 Claude Code 的可观察行为学习基础 Agent 能力。**
- 原则：每个大版本都是独立可运行的完整程序；先写 spec 再实现，再用假 LLM 测试；不预留未实现阶段的结构。

## 1. v1.0 目标与范围

**目标**：跑通“用户输入 → 模型决策 → 调用工具 → 回传结果 → 模型继续 → 最终回答”的最小闭环，
并作为独立完整的命令行程序运行。

包含：

- 配置读取与校验（`.env` / 环境变量）；
- 非流式 LLM 客户端与 Function Calling 解析；
- 工具契约（`ToolSpec` / `ToolResult`）与工具网关；
- 三个只读工具：`Read`、`Glob`、`Grep`；
- Agent 循环、进程内消息历史、最大轮数护栏与失败回滚；
- 最小交互式 CLI；
- 假 LLM 单测。

## 2. 开发检查点

> 每个 `v0.N.x` 表示一个开发阶段：`v0.N.0` 是阶段初始检查点，`v0.N.1+` 是该阶段内的修补 tag。

| 阶段 tag | 内容 | 状态 |
|---|---|---|
| `v0.1.x` | 工程骨架与配置 | ✅ `v0.1.0` |
| `v0.2.x` | 非流式 LLM 客户端与 Function Calling 解析 | ✅ `v0.2.0` |
| `v0.3.x` | 工具契约与网关 | ✅ `v0.3.0` |
| `v0.4.x` | Read / Glob / Grep 只读工具 | ✅ `v0.4.0` |
| `v0.5.x` | Agent 循环、护栏与失败回滚 | ✅ `v0.5.0` |
| `v0.6.x` | 最小交互式 CLI | ✅ `v0.6.0` |
| `v0.7.x` | 契约、文档与最终验收 | ✅ `v0.7.0`、`v0.7.1`、`v0.7.2`、`v0.7.3` |
| `v1.0.0` | 正式发布（人工验收后） | ⏳ 待人工验收 |

详见 [v1.0 最小 Agent 实现](docs/practice/v1.0/implementation.md)。
