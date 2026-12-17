# Tool Contract:ToolSpec / ToolResult / 网关协议

> **Version:** v1.0 | **Last Updated:** 2026-12-17

## 1. 目的

定义编排层与应用层之间的唯一耦合点:每个算法以"工具"形态暴露,通过网关自注册、被查询、被调度。
任何 Agent 框架(手写或 Pi)只通过本契约接触应用层,不得接触算法实现细节。

## 2. ToolSpec —— 工具元数据契约

| 字段 | 类型 | 说明 |
|---|---|---|
| name | str | 工具唯一名,全工程唯一;重名注册抛 ValueError(启动期错误,直接暴露) |
| description | str | 何时调用该工具;LLM 据此决策 |
| parameters | dict | JSON Schema(object);LLM 据此生成调用参数 |

## 3. ToolResult —— 工具结果契约

| 字段 | 类型 | 说明 |
|---|---|---|
| ok | bool | 成功标志 |
| data | Any | ok=True 时结果数据(v1 为数字;将来可为指标 JSON / 产物路径) |
| error | str | ok=False 时错误消息,回传给 LLM 由其向用户解释 |

- 构造:`ToolResult.success(data)` / `ToolResult.failure(error)`
- **错误不抛异常**:工具失败一律以 ok=False 返回,错误消息成为 LLM 上下文
- v2 预留:artifact_paths 字段(产物路径,如可视化图片)

## 4. 网关协议(register / get_schemas / call)

### register(spec, fn)

- 工具文件 import 时调用,完成自注册
- 重名注册抛 ValueError

### get_schemas() -> list[dict]

- 汇总全部已注册工具契约,转为 OpenAI/DeepSeek FC 协议格式
- 返回结构:`[{"type": "function", "function": {name, description, parameters}}]`

### call(name, arguments) -> ToolResult

- 按名调度执行;**任何失败一律返回 ok=False 的 ToolResult,不抛异常**:
  - 未知工具 → error 以 `"未知工具:"` 开头
  - 参数缺失/多余/类型错误 → error 以 `"参数错误:"` 开头
  - 工具内部未预期异常 → error 以 `"工具执行失败:"` 开头

## 5. 工具文件模板

每个算法一个文件,三步:

```python
# tools/mytool.py
def mytool(a: float) -> ToolResult:
    """算法实现:纯函数,对 LLM 无感知"""
    return ToolResult.success(a)

TOOL = ToolSpec(
    name="mytool",
    description="何时使用该工具。",
    parameters={"type": "object", "properties": {...}, "required": [...]},
)

register(TOOL, mytool)   # import 时自注册
```

并在 `tools/__init__.py` 中 import 该模块(显式登记,导入即注册)。

## 6. 框架可替换性

- 换 Agent 框架时,框架侧只接触本网关协议:**适配做在网关级(一次),不做在工具级(N 次)**
- 框架若要求工具 async / 有状态,扩展本契约(一次),不逐工具改
- 客观验收:`tools/` 零改动
