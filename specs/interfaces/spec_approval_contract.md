# Approval Contract：确认请求 / 确认结果 / 确认器接口

> **Version:** v1.4 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；确认交互语义由 `claude --help` 与包内实现/二进制字符串核对）。
> **显式差异:** 本契约采用逐次 `y/N` 行式确认与反馈；不提供 Claude Code 的 allow/ask/deny 规则、权限模式、`Yes, and don't ask again`、Hooks 或沙箱判断（后续权限与安全主题）。

## 1. 目的

定义权限与审批单元与确认器实现（交互入口）之间的跨层契约，以及 Agent 核心生成拒绝结果时使用的决定语义。
v1.2 为 `Bash` 命令执行确认增加完整命令字段，并要求初始确认不截断命令原文。

## 2. ApprovalRequest —— 确认请求

| 字段 | 类型 | 说明 |
|---|---|---|
| tool_name | str | 待确认的工具名 |
| summary | str | 简短操作摘要，例如“创建或覆盖文件”“替换文件中的文本”“执行命令”；`Bash` 有 `description` 时使用其摘要 |
| target_path | str | 目标路径的展示文本；无路径参数时为空字符串（`Bash` 为空字符串） |
| arguments | dict | 本次工具调用的参数副本 |
| preview | str | 可选的操作预览文本（如编辑前后片段或写入内容摘要），默认空字符串；只用于展示 |
| command | str | `Bash` 的完整命令原文（不截断、不改写）；非 `Bash` 工具为空字符串 |

- 确认请求只用于向使用者展示信息；预览只由调用参数构造，不读取工作区文件；
- 对 `Bash`：`summary` 优先取非空 `description`，否则为“执行命令”；`command` 是完整命令原文（含换行，`arguments["command"]` 的副本，不做截断/省略/改写）；`target_path` 与 `preview` 为空字符串；
- 确认请求不代替路径校验：使用者允许后，文件工具仍会检查路径是否位于工作区内；
- 确认请求不代替命令执行约束与安全检查：`Bash` 的非沙箱边界、超时、输出上限与 `cwd` 持久化由命令执行单元执行；确认不分析命令是否安全，也不限制命令工作范围。

## 3. ApprovalDecision —— 确认结果

| 字段 | 类型 | 说明 |
|---|---|---|
| allowed | bool | 是否允许执行 |
| reason | str | 可选的拒绝说明；`allowed=True` 时为空字符串 |
| feedback | str | 使用者提供的可选拒绝补充原因/反馈；仅用于回传模型，`allowed=True` 时为空字符串 |

- 构造：`ApprovalDecision.allow()` / `ApprovalDecision.deny(reason="", feedback="")`；
- 只有 `allowed=True` 才表示明确允许；其他值按拒绝处理；
- 拒绝时若 `feedback` 非空，Agent 核心把它附加到回传模型的失败工具结果中；
- 确认决定只影响当前一次调用，不持久化，不在恢复会话后复用；v4.0 不提供“不再询问”/会话级授权。

## 4. Approver —— 确认器接口

```python
class Approver(Protocol):
    def approve(self, request: ApprovalRequest) -> ApprovalDecision: ...
```

- 确认器实现由交互入口提供（本版本为终端确认器），启动时注入 Agent 核心；
- 确认器只负责展示确认请求并返回决定，不判断哪些工具需要确认，不执行工具，不修改命令/工作目录/超时，不修改对话历史；
- 确认器不能改写命令；终端确认器必须向使用者展示完整命令原文与操作摘要；
- 测试中使用假确认器实现同一接口，不依赖真实终端。
- 用户主动输入的 `!` shell mode 命令不是模型工具调用，不经过确认请求/确认器流程，不弹出额外 `y/N` 确认；模型发起的 `Bash` 工具调用仍始终经过上述逐次确认与默认拒绝规则。

## 5. 默认拒绝规则

以下情况一律返回 `ApprovalDecision.deny(...)`，不得视为允许：

- 没有提供确认器（`approver is None`）；
- 确认器抛出 `EOFError` 或 `KeyboardInterrupt`；
- 确认器抛出其他异常或返回非 `ApprovalDecision` 值；
- 确认器返回 `allowed=False`。

确认器返回同意后也不得跳过文件工具自身的路径边界校验或命令执行单元的超时、输出上限与环境净化。
