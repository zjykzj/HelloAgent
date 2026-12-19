# 验收场景契约

验收标准:实现必须满足以下可观察行为。当前由 `tests/` 的假 LLM 单测覆盖。
后续版本的新增验收节点见 [docs/project/roadmap.md](../docs/project/roadmap.md),实现通过后在本文档固化。

| # | 场景 | 输入 | 预期 | 状态 |
|---|---|---|---|---|
| 1 | 普通问答 | 一条普通用户消息 | 模型文本流式输出,返回 `AgentResponse(text, steps)` | ✅ 单测覆盖 |
| 2 | 本地斜杠命令 | `/help`、`/clear`、`/exit`、`/compact` | CLI 本地处理,不调用 LLM;未知 `/xxx` 本地报错 | ✅ 单测覆盖 |
| 3 | Read 工具 | "读取 README.md 前 10 行" | 调用 Read,返回带行号内容,只读工具无需确认 | ✅ 单测覆盖 |
| 4 | Write / Edit 权限 | 创建或修改文件 | 执行前确认;`y/a` 允许并执行,`n` 拒绝且结果回传模型 | ✅ 单测覆盖 |
| 5 | Bash 工具 | "运行 python --version" | 执行前确认;返回 exit_code/stdout/stderr | ✅ 单测覆盖 |
| 6 | 工具错误兜底 | 读取不存在文件、未知工具、坏参数 | 返回 `ToolResult(ok=False)`,不崩溃,错误回传模型 | ✅ 单测覆盖 |
| 7 | 错误与回滚 | LLM 调用失败 / 用户 Ctrl+C 中断 | 回滚本轮历史,友好错误提示,无悬挂 tool_call | ✅ 单测覆盖 |
| 8 | 会话持久化 | 退出后 `--continue` / `--resume <id>` | 恢复历史继续对话 | ✅ 单测覆盖 |
| 9 | 上下文压缩 | `/compact` | 历史压缩为摘要,消息数减少且可继续对话 | ✅ 单测覆盖 |
| 10 | 单测 | `python -m pytest tests/ -v` | 全部通过,使用假 LLM 不调真实 API | ✅ 单测覆盖 |
