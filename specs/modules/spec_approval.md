# Module Spec: 权限与审批（helloagent/approval.py）

> **Version:** v2.0 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；确认交互与工具摘要由 `claude --help`、包内实现/二进制字符串核对）。
> **显式差异:** 当前为逐次 `y/N` 行式确认；不提供 Claude Code 权限对话框里的 `Yes, and don't ask again`、allow/ask/deny 规则、权限模式、Hooks 或沙箱判断；这些属于后续权限与安全主题。

## 1. 职责

`helloagent/approval.py` 定义确认请求、确认结果、确认器接口与审批入口：

- 把一次待确认的工具调用整理成 `ApprovalRequest`；
- 调用注入的 `Approver` 并返回 `ApprovalDecision`；
- 执行默认拒绝规则（无确认器、输入结束、中断、异常、无效结果一律拒绝）。

本模块不判断哪些工具需要确认（由 Agent 核心查询 `tools.registry.requires_approval`），不执行工具，不校验文件路径，不解析或分析 shell 命令，不修改消息历史，不访问终端或标准输入，不保存会话级授权。用户直接输入的 `!` shell mode 命令由交互入口显式发起，不经过本模块；模型发起的 `Bash` 调用仍按逐次确认与默认拒绝处理。

## 2. 公开接口

```python
@dataclass(frozen=True)
class ApprovalRequest:
    tool_name: str
    summary: str
    target_path: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    preview: str = ""
    command: str = ""


@dataclass(frozen=True)
class ApprovalDecision:
    allowed: bool
    reason: str = ""
    feedback: str = ""

    @classmethod
    def allow(cls) -> "ApprovalDecision": ...
    @classmethod
    def deny(cls, reason: str = "", feedback: str = "") -> "ApprovalDecision": ...


class Approver(Protocol):
    def approve(self, request: ApprovalRequest) -> ApprovalDecision: ...


def build_approval_request(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    workspace_root: Path | None = None,
) -> ApprovalRequest: ...


def request_approval(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    approver: Approver | None,
    workspace_root: Path | None = None,
) -> ApprovalDecision: ...
```

## 3. 行为约定

### 3.1 构造确认请求

`build_approval_request`：

- 内置工具的操作摘要：
  - `Write` → `"创建或覆盖文件"`；
  - `Edit` → `"替换文件中的文本"`；
  - `Bash` → `arguments["description"]` 去除首尾空白后非空字符串时使用该文本作为摘要，否则使用 `"执行命令"`；
  - 其他工具 → `"调用工具 <tool_name>"`；
- `arguments` 保存参数副本；
- 对 `Bash`：
  - `command` 为 `arguments["command"]` 的完整字符串副本（若缺失或不是字符串则为空字符串）；**不截断、不省略、不改写、不折叠换行**；
  - `target_path=""`、`preview=""`；
  - 不解析 shell 语法，不检查命令是否安全，不修改命令、描述或超时；
- 对其他工具：
  - 若 `arguments["file_path"]` 是非空字符串：
    - 提供 `workspace_root` 时，绝对路径原样展示（不检查是否越界，实际越界仍由文件工具拒绝）；相对路径相对于工作区根目录解析为展示用绝对路径；
    - 未提供 `workspace_root` 时直接使用原始字符串；
    - 无 `file_path` 参数时再检查 `arguments["path"]`，规则相同；均为空时 `target_path=""`；
  - `command=""`；
  - 生成展示用 `preview`（只使用 `arguments`，不读取工作区文件）：
    - `Write` 且 `content` 是字符串：`内容: <预览文本>`；
    - `Edit` 且 `old_string`、`new_string` 都是字符串：`替换前: <预览文本>\n替换后: <预览文本>`；
    - 其他情况为空字符串；
    - 每段预览文本最多 160 个字符，超出时截断并追加 `…`；空字符串显示为 `（空）`。

### 3.2 审批入口

`request_approval` 按以下顺序处理：

1. `approver is None` → `ApprovalDecision.deny("未提供确认器")`；
2. 构造 `ApprovalRequest`；
3. 调用 `approver.approve(request)`：
   - 抛出 `(EOFError, KeyboardInterrupt)` → `ApprovalDecision.deny("用户中止确认")`；
   - 抛出其他 `Exception` → `ApprovalDecision.deny("确认失败")`；
   - 返回值不是 `ApprovalDecision` → `ApprovalDecision.deny("确认结果无效")`；
4. 返回值为 `ApprovalDecision(allowed=True)` 时原样返回允许；否则返回拒绝决定（保留原 `reason` 与 `feedback`；非字符串 `feedback` 视为空字符串）；
5. 不缓存任何决定，每次调用独立进入审批；不提供“不再询问”/会话级授权（属于后续权限规则版本）。

## 4. 约束

- 不 import `helloagent/agent.py`、`helloagent/llm.py` 或 `helloagent/cli/`；
- 不 import `tools/` 具体实现；只依赖标准库与接口定义；
- 错误与默认拒绝不向调用方抛异常（确认器异常在审批入口内转换为拒绝）；
- 命令确认只是把完整命令与描述交给使用者决定，不是安全检查也不是沙箱；命令的超时、输出限制、工作目录与进程清理由命令执行单元负责；
- 测试使用注入的假确认器覆盖允许、拒绝、无确认器、中断与异常路径，并断言 `Bash` 确认请求包含完整命令原文与描述摘要。
