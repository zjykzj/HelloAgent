# Tool Contract：ToolSpec / ToolResult / 网关协议

> **Version:** v4.0 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；工具 schema 以包内 `sdk-tools.d.ts` 核对）；文件工具采用 Claude Code 的 `Glob`/`Grep`/`Read`/`Write`/`Edit` 名称与参数语义，详见 `specs/modules/spec_builtin_tools.md`。
> **显式差异:** 文件工具仅限工作区内 UTF-8 文本、不支持权限规则/额外目录/图片/PDF/notebook；`Grep` 不使用 ripgrep；`count_words` 为教学扩展；`Bash` 差异见 `spec_command_execution.md`。

## 1. 目的

定义编排层与应用层之间的唯一耦合点：每个工具以统一契约暴露，通过网关自注册、被查询、被调度。
编排层只通过本契约接触应用层，不得接触工具实现细节。

本版本将内置文件工具对齐 Claude Code 的 `Glob`/`Grep`/`Read`/`Write`/`Edit` 名称与输入参数（详见 `specs/modules/spec_builtin_tools.md`），保留 `Bash` 命令执行工具（输入参数与 Claude Code 的 `Bash` 工具 schema 对齐，详见 `specs/modules/spec_command_execution.md`），并把网关统一结果上限调整为 30000 字符；`ToolResult.metadata` 继续用于向前端提供展示材料，不进入模型结果。

## 2. ToolSpec —— 工具元数据契约

| 字段 | 类型 | 说明 |
|---|---|---|
| name | str | 工具唯一名，全工程唯一；重名注册抛 `ValueError` |
| description | str | 何时调用该工具；LLM 据此决策 |
| parameters | dict | JSON Schema（object）；LLM 据此生成调用参数 |
| requires_approval | bool | 程序侧确认要求标记，默认 `False`；为 `True` 时 Agent 核心在执行前必须取得用户允许 |

- `requires_approval` 只用于程序判断是否进入确认流程，**不随 `schemas()` 返回给模型**；
- 本版本内置工具：
  - `count_words`：`requires_approval=False`；
  - `Glob`、`Grep`、`Read`：只读文件工具，`requires_approval=False`；
  - `Write`、`Edit`：写入文件工具，`requires_approval=True`；
  - `Bash`：命令执行工具，`requires_approval=True`；
- 工具说明中的确认要求由契约定义，模型不能通过参数或文字修改。

## 3. ToolResult —— 工具结果契约

| 字段 | 类型 | 说明 |
|---|---|---|
| ok | bool | 成功标志 |
| data | Any | `ok=True` 时结果数据（可为标量、dict、list、截断后的文本或 `Bash` 的纯文本输出） |
| error | str | `ok=False` 时错误消息，回传给 LLM 由其向用户解释 |
| truncated | bool | 结果是否因超过网关长度上限被网关截断，默认 `False` |
| metadata | dict \| None | 可选的展示元数据，默认 `None`；不序列化给模型，不进入历史或会话文件，事件回调与前端渲染可使用 |

- 构造：`ToolResult.success(data, *, truncated=False, metadata=None)` / `ToolResult.failure(error, *, truncated=False, metadata=None)`；
- **错误不抛异常**：工具失败一律以 `ok=False` 返回，错误消息成为 LLM 上下文；路径越界、文件不存在、匹配失败等也是业务失败；
- **使用者拒绝执行**同样以 `ToolResult.failure("用户拒绝执行")` 表示（若确认决定带非空 `feedback`，错误信息为 `"用户拒绝执行: <feedback>"`），由 Agent 核心生成并写回历史，不经过工具实现；
- **截断由网关完成**：结果文本（成功时为 `data` 的 JSON/字符串表示，失败时为 `error`）
  超过 `MAX_RESULT_CHARS`（30000 字符）时，网关截断该文本并返回 `truncated=True`；
  成功结果被截断时 `data` 为截断后的文本，失败结果被截断时 `error` 为截断后的文本；
- **`Bash` 工具的输出截断属于工具自身输出上限**（默认 30000 字符，见 `spec_command_execution.md`），通过 `metadata["bash"]["truncated"]` 展示，不设置网关 `truncated`；
- **`metadata` 仅用于展示**：网关截断结果时保留原 `metadata`；Agent 序列化回传给模型的工具结果时忽略 `metadata`，历史与步骤记录也不依赖它；事件回调收到的是快照副本，前端可以读取但不能依赖它做权限或执行决策。

## 4. 网关协议（register / schemas / requires_approval / call）

### `register(spec, fn)`

- 工具文件或启动装配调用，完成注册；
- 重名注册抛 `ValueError`。

### `schemas() -> list[dict]`

- 汇总全部已注册工具契约，转为 Function Calling 协议格式；
- 返回结构：`[{"type": "function", "function": {name, description, parameters}}]`；
- 不包含 `requires_approval` 等程序侧元数据。

### `requires_approval(name) -> bool`

- 按工具名返回工具说明中的 `requires_approval`；
- 未知工具名返回 `False`（后续 `call()` 会返回“未知工具”失败结果）。

### `call(name, arguments) -> ToolResult`

- 按名调度执行；**任何失败一律返回 `ok=False` 的 `ToolResult`，不抛异常**：
  - 未知工具 → error 以 `"未知工具:"` 开头；
  - `arguments` 不是 dict 或参数缺失/多余/类型错误 → error 以 `"参数错误:"` 开头；
  - 工具函数抛出未预期异常 → error 以 `"工具执行失败:"` 开头；
  - 工具函数返回值不是 `ToolResult` → error 以 `"工具执行失败:"` 开头；
- 合法 `ToolResult` 返回前统一执行长度上限检查与截断；
- 网关不询问使用者，也不判断是否已获得确认；确认由 Agent 核心在调用网关前完成。

## 5. 工具文件模板

普通纯计算工具文件：

```python
# tools/mytool.py
from tools.registry import register
from tools.spec import ToolResult, ToolSpec


def mytool(a: str) -> ToolResult:
    """工具实现：纯函数，对 LLM 无感知。"""
    return ToolResult.success({"value": a})


TOOL = ToolSpec(
    name="mytool",
    description="何时使用该工具。",
    parameters={"type": "object", "properties": {...}, "required": [...]},
)

register(TOOL, mytool)   # import 时自注册
```

并在 `tools/__init__.py` 中显式 import 该模块（导入即注册）。

工作区文件工具由 `tools/workspace_tools.py` 提供工厂/注册函数：启动装配传入固定的工作区根目录后注册，工具实现不读取环境变量、不接受模型传入的根目录。路径解析与边界校验使用 `tools/paths.py` 的纯函数完成。

命令执行工具由 `tools/command_tools.py`（内部可使用 `tools/command_runner.py`）提供注册函数：启动装配传入固定工作区根目录、净化后的命令环境与执行策略后注册；参数与行为见 `specs/modules/spec_command_execution.md`，不 import `helloagent/`。

## 6. 调用方无关性

- 编排层只通过本网关协议使用工具；
- 工具不接受框架/UI 相关参数，不 import `helloagent/`；
- 文件工具只接受启动时注入的工作区根目录作为参数，不接受模型修改根目录；
- 命令工具只接受启动时注入的工作区根目录、环境与策略，不接受模型传入工作目录；
- 内置工具清单与行为约定见 `specs/modules/spec_builtin_tools.md` 与 `specs/modules/spec_command_execution.md`。
