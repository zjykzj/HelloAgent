# 项目路线与进度

> 本页是版本规划与当前进度的唯一来源。验收场景清单见
> [contracts/scenarios.md](https://github.com/zjykzj/HelloAgent/blob/main/contracts/scenarios.md);
> 架构与契约见 [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md)。

- 定位:**用 Python 从零实现一个迷你 Claude Code CLI,按 Claude Code 的可观察行为逐个复刻基础 Agent 能力。**
- 原则:只做基础闭环;每个阶段对标明确的 Claude Code 行为,先写 spec 再实现,再用假 LLM 测试;
  不为未实现的阶段预留目录或空壳。

## 1. 当前状态

| 版本 | 主题 | 内容 | 状态 |
|---|---|---|---|
| V0.3 | 基础闭环 | CLI 本地命令、流式与中断、基础工具与权限、会话持久化、上下文压缩、项目记忆 | ✅ 2026-12-19 |

V0.3 已具备:

- **CLI 交互**:`/help`、`/clear`、`/status`、`/compact`、`/exit` 本地处理;
  `-p/--print` 非交互模式;`--verbose`、`--yes`、`--continue`、`--resume`;
- **流式与中断**:模型文本流式输出,`Ctrl+C` 中断并回滚本轮;
- **工具集**:`Bash`、`Read`、`Write`、`Edit`、`Glob`、`Grep`;
- **权限系统**:只读工具自动允许;副作用工具确认(一次 / 总是 / 拒绝);
- **错误处理**:`LLMError` 分类提示、工具错误作为结果回传、输入编码校验;
- **会话**:JSONL 持久化、恢复续聊、`/clear`;
- **上下文**:`/compact` 摘要压缩、项目记忆 `CLAUDE.md` 注入、`/status` 粗略 token 估算;
- **测试**:`tests/` 全量假 LLM 单测,不调用真实 API。

## 2. 后续计划

每个阶段仍按"参考 Claude Code 行为 → 写清最小实现与验收 → 更新 specs → 实现 → 假 LLM 测试"推进。

### V0.4 交互体验增强

对标 Claude Code 的终端交互:

- [ ] 输入行编辑与历史记录(方向键),斜杠命令补全;
- [ ] 等待模型/工具时的状态提示(spinner);
- [ ] Markdown / 颜色渲染(仅在 TTY 下启用);
- [ ] 权限模式扩展(例如只读/自动接受编辑/完全自动的简单切换);
- [ ] 生成期间 `Esc` 中断(需要终端按键处理)。

验收:日常交互接近 Claude Code 的基础手感;所有新增行为有单测或可脚本化验证。

### V0.5 工具与权限增强

对标 Claude Code 的基础工具能力:

- [ ] 更稳妥的路径边界与符号链接检查;
- [ ] Bash 长输出/大文件读取的展示优化与日志落盘;
- [ ] 工具结果 diff 展示(编辑文件前预览);
- [ ] 按需增加基础工具(如 TODO 列表、网络请求等),不引入高级沙箱;
- [ ] 工具注册与参数 Schema 的契约校验。

验收:新增工具遵守 `specs/interfaces/spec_tool_contract.md`,不修改编排层。

### V0.6 上下文与记忆增强

- [ ] 更准确的 token 估算与自动压缩阈值;
- [ ] 分层/多文件项目记忆加载与 `/memory` 查看;
- [ ] 会话列表、重命名与删除;
- [ ] 会话文件损坏时的容错与恢复提示。

验收:长对话不超出上下文窗口,压缩后仍能继续任务;会话管理行为可测。

### V0.7 可观测性与回归

- [ ] 每轮 trace 日志(token / 耗时 / 工具调用);
- [ ] 成本统计与 `/cost`;
- [ ] CLI 端到端测试(脚本化输入输出);
- [ ] contracts 场景自动回归。

验收:问题可定位到模型调用、工具执行或权限环节;契约场景一键回归全绿。

## 3. 明确不做(入门范围外)

- 子代理 / 多 Agent 调度;
- hooks、skills、plugins、MCP;
- plan mode / checkpoint / rewind;
- IDE 集成、LSP、图像输入、Notebook;
- 高级沙箱、复杂权限模式、多 provider。

功能开发完善后,再评估与其他 Agent 框架的集成;当前不创建 `framework/` 等占位目录。

## 4. 推进原则

1. **只复刻可观察的基础行为**:每个功能都能在 Claude Code 中找到对应参考,不堆砌高级特性;
2. **契约先行(SDD)**:改动 `specs/` 记录的契约时,先更新 spec 再实现,最后做一致性核对;
3. **核心与前端分离**:`helloagent/` 前端无关,`helloagent/cli/` 只消费 Agent facade;
4. **tools 零框架依赖**:工具保持纯函数与元数据,便于独立测试与复用;
5. **测试不调真实 API**:用脚本化假 LLM、临时目录和假权限处理器覆盖所有行为;
6. **不预支未来结构**:不提前创建未实现阶段的目录或空壳;等功能成熟再重构。
