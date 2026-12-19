# Tool Contract:ToolSpec / ToolResult / 网关协议

> **Version:** v2.0 | **Last Updated:** 2026-12-19

## 1. 目的

定义编排层与应用层之间的唯一耦合点:每个工具以"工具"形态暴露,通过网关自注册、被查询、被调度。
编排层只通过本契约接触应用层,不得接触工具实现细节。

## 2. ToolSpec —— 工具元数据契约

| 字段 | 类型 | 说明 |
|---|---|---|
| name | str | 工具唯一名,全工程唯一;重名注册抛 ValueError(启动期错误,直接暴露) |
| description | str | 何时调用该工具;LLM 据此决策 |
| parameters | dict | JSON Schema(object);LLM 据此生成调用参数 |
| read_only | bool | 是否只读(默认 False)。True 表示无副作用,可跳过执行前确认;False 表示有副作用,受权限策略约束 |

`read_only` 只作为元数据暴露给编排层;网关不自行做权限判断,发送给模型的 schema 也不包含该字段。

## 3. ToolResult —— 工具结果契约

| 字段 | 类型 | 说明 |
|---|---|---|
| ok | bool | 成功标志 |
| data | Any | ok=True 时结果数据(可为标量、dict 或 list) |
| error | str | ok=False 时错误消息,回传给 LLM 由其向用户解释 |

- 构造:`ToolResult.success(data)` / `ToolResult.failure(error)`
- **错误不抛异常**:工具失败一律以 ok=False 返回,错误消息成为 LLM 上下文

## 4. 网关协议(register / get_schemas / get_spec / call)

### register(spec, fn)

- 工具文件 import 时调用,完成自注册
- 重名注册抛 ValueError

### get_schemas() -> list[dict]

- 汇总全部已注册工具契约,转为 OpenAI/DeepSeek FC 协议格式
- 返回结构:`[{"type": "function", "function": {name, description, parameters}}]`

### get_spec(name) -> ToolSpec | None

- 按工具名查询元数据,供编排层判断 `read_only` 与记录信息
- 未注册返回 None

### call(name, arguments) -> ToolResult

- 按名调度执行;**任何失败一律返回 ok=False 的 ToolResult,不抛异常**:
  - 未知工具 → error 以 `"未知工具:"` 开头
  - 参数缺失/多余/类型错误 → error 以 `"参数错误:"` 开头
  - 工具内部未预期异常 → error 以 `"工具执行失败:"` 开头

## 5. 工具文件模板

每个算法一个文件:

```python
# tools/mytool.py
def mytool(a: float) -> ToolResult:
    """工具实现:纯函数,对 LLM 无感知"""
    return ToolResult.success(a)

TOOL = ToolSpec(
    name="mytool",
    description="何时使用该工具。",
    parameters={"type": "object", "properties": {...}, "required": [...]},
    read_only=True,  # 有副作用的工具设为 False
)

register(TOOL, mytool)   # import 时自注册
```

并在 `tools/__init__.py` 中 import 该模块(显式登记,导入即注册)。

## 6. 调用方无关性

- 编排层只通过本网关协议使用工具:**适配做在网关级(一次),不做在工具级**
- 工具不接受框架/UI 相关参数,不 import `helloagent/`
- 内置工具清单与行为约定见 `specs/modules/spec_builtin_tools.md`
