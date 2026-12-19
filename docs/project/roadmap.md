# 项目路线与进度

> 本页是版本规划与当前进度的唯一来源。验收场景清单见
> [contracts/scenarios.md](https://github.com/zjykzj/HelloAgent/blob/main/contracts/scenarios.md)；
> 架构与契约见 [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md)；
> 已完成版本的实践文档见 [动手 Agent](../practice/index.md)。

- 定位：**用 Python 从零实现一个迷你 Claude Code CLI，按 Claude Code 的可观察行为逐个复刻基础 Agent 能力。**
- 原则：只做基础闭环；每个大版本对标明确的 Claude Code 行为，先写 spec 再实现，再用假 LLM 测试；
  不为未实现的阶段预留目录或空壳；**功能完成后才更新《动手 Agent》对应版本页**。

## 1. 版本总览

| 版本 | 主题 | 包含内容 | 状态 |
|---|---|---|---|
| **v1.0** | 最小 Agent 实现 | 配置、LLM 客户端、Function Calling、最小编排循环、护栏、错误回滚、工具契约与网关、只读工具、假 LLM 单测 | ✅ 已完成 |
| **v2.0** | 安全可用的编码助手 | 流式输出与事件、Ctrl+C 中断、完整基础工具集、权限确认、本地斜杠命令、`-p` 模式、错误分类 | ✅ 已完成 |
| **v3.0** | 会话与上下文 | JSONL 会话持久化、`--continue` / `--resume`、`/clear`、`/status`、`/compact`、`CLAUDE.md` 项目记忆 | ✅ 已完成 |
| **v4.0** | 交互体验增强 | 行编辑/历史/补全、spinner、Markdown/颜色渲染、权限模式、Esc 中断 | ⏳ 计划 |
| **v5.0** | 上下文与记忆增强 | 自动压缩、更精确 token 估算、分层记忆、会话列表/重命名/删除 | ⏳ 计划 |
| **v6.0** | 可观测性与回归 | trace 日志、`/cost`、CLI 端到端测试、contracts 自动回归 | ⏳ 计划 |

> 《动手 Agent》只编写已完成版本（v1.0、v2.0、v3.0）。
> v4.0 及以后在功能完成并验收前不写入实践正文。

## 2. 已完成版本摘要

### v1.0 最小 Agent 实现

- LLM 客户端与配置、Function Calling 解析、非法 JSON 降级；
- `ToolSpec` / `ToolResult` 契约与工具网关；
- 只读工具：Read / Glob / Grep；
- Agent 循环、系统提示词、多步工具调用、护栏与失败回滚；
- 假 LLM 单测。

详见 [v1.0 最小 Agent 实现](../practice/v1.0-minimal-agent.md)。

### v2.0 安全可用的编码助手

- 流式输出、事件（TextDelta / ToolStart / ToolEnd）、Ctrl+C 中断；
- 基础 coding 工具：Bash / Read / Write / Edit / Glob / Grep；
- 权限模型：`read_only`、允许一次 / 总是允许 / 拒绝、fail-safe 默认拒绝；
- 本地斜杠命令、非交互 `-p`、`--verbose`、`--yes`；
- `LLMError` 分类与输入编码校验。

详见 [v2.0 安全可用的编码助手](../practice/v2.0-coding-assistant.md)。

### v3.0 会话与上下文

- JSONL 会话持久化、`--continue` / `--resume`；
- `/clear`、`/status`、`/compact`；
- `CLAUDE.md` 项目记忆注入系统提示词；
- 会话错误处理（不存在/损坏/非法 ID）、压缩失败保持原历史。

详见 [v3.0 会话与上下文](../practice/v3.0-sessions-and-context.md)。

## 3. 后续版本计划

### v4.0 交互体验增强

对标 Claude Code 的终端交互：

- [ ] 输入行编辑与历史记录（方向键），斜杠命令补全；
- [ ] 等待模型/工具时的状态提示（spinner）；
- [ ] Markdown / 颜色渲染（仅在 TTY 下启用）；
- [ ] 权限模式扩展（例如只读/自动接受编辑/完全自动的简单切换）；
- [ ] 生成期间 `Esc` 中断（需要终端按键处理）。

验收：日常交互接近 Claude Code 的基础手感；新增行为有单测或可脚本化验证。

### v5.0 上下文与记忆增强

- [ ] 更准确的 token 估算与自动压缩阈值；
- [ ] 分层/多文件项目记忆加载与 `/memory` 查看；
- [ ] 会话列表、重命名与删除；
- [ ] 会话文件损坏时的容错与恢复提示。

验收：长对话不超出上下文窗口，压缩后仍能继续任务；会话管理行为可测。

### v6.0 可观测性与回归

- [ ] 每轮 trace 日志（token / 耗时 / 工具调用）；
- [ ] 成本统计与 `/cost`；
- [ ] CLI 端到端测试（脚本化输入输出）；
- [ ] contracts 场景自动回归。

验收：问题可定位到模型调用、工具执行或权限环节；契约场景一键回归全绿。

## 4. 明确不做（入门范围外）

- 子代理 / 多 Agent 调度；
- hooks、skills、plugins、MCP；
- plan mode / checkpoint / rewind；
- IDE 集成、LSP、图像输入、Notebook；
- 高级沙箱、复杂权限模式、多 provider。

功能开发完善后，再评估与其他 Agent 框架的集成；当前不创建 `framework/` 等占位目录。

## 5. 推进原则

1. **只复刻可观察的基础行为**：每个功能都能在 Claude Code 中找到对应参考，不堆砌高级特性；
2. **契约先行（SDD）**：改动 `specs/` 记录的契约时，先更新 spec 再实现，最后做一致性核对；
3. **核心与前端分离**：`helloagent/` 前端无关，`helloagent/cli/` 只消费 Agent facade；
4. **tools 零框架依赖**：工具保持纯函数与元数据，便于独立测试与复用；
5. **测试不调真实 API**：用脚本化假 LLM、临时目录和假权限处理器覆盖所有行为；
6. **文档节奏**：《学习 Agent》保持完整稳定；《动手 Agent》仅在大版本完成后更新；
7. **不预支未来结构**：不提前创建未实现阶段的目录或空壳；等功能成熟再重构。
