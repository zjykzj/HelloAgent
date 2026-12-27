# Approval Contract：确认请求 / 确认结果 / 确认器接口

> **Version:** v1.1 | **Last Updated:** 2026-12-27

## 1. 目的

定义权限与审批单元与确认器实现（交互入口）之间的跨层契约，以及 Agent 核心生成拒绝结果时使用的决定语义。

## 2. ApprovalRequest —— 确认请求

| 字段 | 类型 | 说明 |
|---|---|---|
| tool_name | str | 待确认的工具名 |
| summary | str | 简短操作摘要，例如“创建或覆盖文件”“替换文件中的文本” |
| target_path | str | 目标路径的展示文本；无路径参数时为空字符串 |
| arguments | dict | 本次工具调用的参数副本 |
| preview | str | 可选的操作预览文本（如编辑前后片段或写入内容摘要），默认空字符串；只用于展示 |

- 确认请求只用于向使用者展示信息；预览只由调用参数构造，不读取工作区文件；
- 确认请求不代替路径校验：使用者允许后，文件工具仍会检查路径是否位于工作区内。

## 3. ApprovalDecision —— 确认结果

| 字段 | 类型 | 说明 |
|---|---|---|
| allowed | bool | 是否允许执行 |
| reason | str | 可选的拒绝说明；`allowed=True` 时为空字符串 |
| feedback | str | 使用者提供的可选拒绝补充原因/反馈；仅用于回传模型，`allowed=True` 时为空字符串 |

- 构造：`ApprovalDecision.allow()` / `ApprovalDecision.deny(reason="", feedback="")`；
- 只有 `allowed=True` 才表示明确允许；其他值按拒绝处理；
- 拒绝时若 `feedback` 非空，Agent 核心把它附加到回传模型的失败工具结果中。

## 4. Approver —— 确认器接口

```python
class Approver(Protocol):
    def approve(self, request: ApprovalRequest) -> ApprovalDecision: ...
```

- 确认器实现由交互入口提供（本版本为终端确认器），启动时注入 Agent 核心；
- 确认器只负责展示确认请求并返回决定，不判断哪些工具需要确认，不执行工具，不修改对话历史；
- 测试中使用假确认器实现同一接口，不依赖真实终端。

## 5. 默认拒绝规则

以下情况一律返回 `ApprovalDecision.deny(...)`，不得视为允许：

- 没有提供确认器（`approver is None`）；
- 确认器抛出 `EOFError` 或 `KeyboardInterrupt`；
- 确认器抛出其他异常或返回非 `ApprovalDecision` 值；
- 确认器返回 `allowed=False`。

确认器返回同意后也不得跳过文件工具自身的路径边界校验。
