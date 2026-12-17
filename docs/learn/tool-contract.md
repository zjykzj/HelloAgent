# 工具契约与网关

工具是 Agent 真正"干活"的部分。为了让编排层能调用各种工具,
本工程把每个工具定义成一份**契约**:元数据(`ToolSpec`)+ 执行结果(`ToolResult`),
由**工具网关**统一注册和调度。

## ToolSpec:工具的说明书

```python
@dataclass
class ToolSpec:
    name: str            # 工具唯一名,如 "add"
    description: str     # 何时调用该工具;LLM 据此决策
    parameters: dict     # JSON Schema;LLM 据此生成调用参数
```

模型就是靠 `description` 和 `parameters` 知道"什么时候该调用、参数该怎么填"。
以加法工具为例:

```python
TOOL = ToolSpec(
    name="add",
    description="计算两个数的和。当用户要求两个数相加时使用。",
    parameters={
        "type": "object",
        "properties": {
            "a": {"type": "number", "description": "第一个加数"},
            "b": {"type": "number", "description": "第二个加数"},
        },
        "required": ["a", "b"],
    },
)
```

## ToolResult:错误也是正常返回值

```python
@dataclass
class ToolResult:
    ok: bool             # 成功标志
    data: Any = None     # ok=True:结果数据
    error: str = ""      # ok=False:错误消息
```

- `ToolResult.success(data)` —— 成功;
- `ToolResult.failure(error)` —— 失败。

**错误不抛异常**:比如除数为零时,`divide` 返回:

```python
if b == 0:
    return ToolResult.failure("除数不能为零")
```

错误消息并没有"炸掉"程序,而是作为工具结果回传给 LLM,
由模型组织成一句友好的解释告诉用户。这比抛异常更符合对话场景。

## 网关的三个接口

网关在 `tools/registry.py`,是编排层与应用层之间**唯一的耦合点**:

| 接口 | 作用 |
|---|---|
| `register(spec, fn)` | 注册工具;工具文件 import 时自注册,重名直接抛 `ValueError` |
| `get_schemas()` | 汇总所有工具契约,转成 FC 协议格式发给模型 |
| `call(name, arguments)` | 按名调度执行,返回 `ToolResult` |

`call()` 是最后的兜底,**任何失败都返回 `ok=False`,不抛异常**:

| 失败情形 | 返回的错误消息 |
|---|---|
| 工具不存在 | `未知工具: xxx` |
| 参数缺失 / 多余 / 类型错误 | `参数错误: ...` |
| 工具内部未预期的异常 | `工具执行失败: ...` |

## 工具的写法

每个算法占一个文件,三步走:

```python
# tools/add.py
def add(a: float, b: float) -> ToolResult:
    return ToolResult.success(a + b)

TOOL = ToolSpec(name="add", description="...", parameters={...})

register(TOOL, add)   # import 时自注册
```

然后在 `tools/__init__.py` 中导入该模块(`import` 即完成注册)。
当前内置四个工具:`add`、`subtract`、`multiply`、`divide`。

## 为什么要这样设计?

- **工具对 LLM 无感知**:算法只是纯函数 + 元数据,可以独立单测、被普通程序直接调用;
- **编排层不认识具体工具**:它只通过网关拿 schema、调 `call()`,新增工具无需改编排层;
- **适配只做在网关**:无论编排层怎么实现,与工具打交道的方式都收敛在网关这一处。

> 本页是导读,契约的权威定义在仓库的 `specs/interfaces/spec_tool_contract.md`。

下一步:[LLM 客户端](llm-client.md) 看模型调用这一层。
