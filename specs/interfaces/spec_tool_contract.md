# Tool Contract：ToolSpec / ToolResult / 网关协议

> **Version:** v2.0 | **Last Updated:** 2026-12-26

## 1. 目的

定义编排层与应用层之间的唯一耦合点：每个工具以统一契约暴露，通过网关自注册、被查询、被调度。
编排层只通过本契约接触应用层，不得接触工具实现细节。

## 2. ToolSpec —— 工具元数据契约

| 字段 | 类型 | 说明 |
|---|---|---|
| name | str | 工具唯一名，全工程唯一；重名注册抛 `ValueError` |
| description | str | 何时调用该工具；LLM 据此决策 |
| parameters | dict | JSON Schema（object）；LLM 据此生成调用参数 |

`ToolSpec` 不包含权限或只读标记；本版本内置工具为纯计算工具 `count_words`。

## 3. ToolResult —— 工具结果契约

| 字段 | 类型 | 说明 |
|---|---|---|
| ok | bool | 成功标志 |
| data | Any | `ok=True` 时结果数据（可为标量、dict、list 或截断后的文本） |
| error | str | `ok=False` 时错误消息，回传给 LLM 由其向用户解释 |
| truncated | bool | 结果是否因超过长度上限被网关截断，默认 `False` |

- 构造：`ToolResult.success(data)` / `ToolResult.failure(error)`，均可传入 `truncated`；
- **错误不抛异常**：工具失败一律以 `ok=False` 返回，错误消息成为 LLM 上下文；
- **截断由网关完成**：结果文本（成功时为 `data` 的 JSON/字符串表示，失败时为 `error`）
  超过 `MAX_RESULT_CHARS`（12000 字符）时，网关截断该文本并返回 `truncated=True`；
  成功结果被截断时 `data` 为截断后的文本，失败结果被截断时 `error` 为截断后的文本。
  Agent 核心序列化结果时根据 `truncated` 追加截断标记。

## 4. 网关协议（register / schemas / call）

### `register(spec, fn)`

- 工具文件 import 时调用，完成自注册；
- 重名注册抛 `ValueError`。

### `schemas() -> list[dict]`

- 汇总全部已注册工具契约，转为 Function Calling 协议格式；
- 返回结构：`[{"type": "function", "function": {name, description, parameters}}]`。

### `call(name, arguments) -> ToolResult`

- 按名调度执行；**任何失败一律返回 `ok=False` 的 `ToolResult`，不抛异常**：
  - 未知工具 → error 以 `"未知工具:"` 开头；
  - `arguments` 不是 dict 或参数缺失/多余/类型错误 → error 以 `"参数错误:"` 开头；
  - 工具函数抛出未预期异常 → error 以 `"工具执行失败:"` 开头；
  - 工具函数返回值不是 `ToolResult` → error 以 `"工具执行失败:"` 开头；
- 合法 `ToolResult` 返回前统一执行长度上限检查与截断。

## 5. 工具文件模板

每个工具一个文件：

```python
# tools/mytool.py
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

## 6. 调用方无关性

- 编排层只通过本网关协议使用工具；
- 工具不接受框架/UI 相关参数，不 import `helloagent/`；
- 内置工具清单与行为约定见 `specs/modules/spec_builtin_tools.md`。
