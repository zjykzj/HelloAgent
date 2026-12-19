# 03 Function Calling

> **你将学到**:模型如何提出工具调用、工具 Schema 的作用,以及运行时需要兜住哪些异常。
> **前置知识**:读完 [01 什么是 Agent](01-what-is-an-agent.md) 与 [02 Agent 的常见模式与基础概念](02-agent-patterns.md)。**预计阅读**:10 分钟。

## 为什么需要 Function Calling

假设模型想读取一个文件,它怎么让程序知道该调用哪个工具、传什么参数?

如果靠自由文本,比如让模型输出 `read notes.txt`,程序就需要自己解析和猜测:
工具名对不对?参数顺序是什么?用户说了"打开"还是"查看"该映射到哪个工具?格式稍变就可能解析失败。

Function Calling 把这件事变成结构化协议:程序先告诉模型"有哪些工具、怎么传参",
模型需要时直接返回结构化请求。程序不需要理解自然语言,只需要校验并执行协议字段。

## 一次工具调用的完整回路

```mermaid
sequenceDiagram
    participant R as Agent 运行时
    participant M as LLM
    participant T as 工具

    R->>M: 消息历史 + 工具 Schema 列表
    M-->>R: tool_calls: [{id, name, arguments}]
    R->>T: 按 name 和 arguments 执行
    T-->>R: 结果(成功数据或错误消息)
    R->>M: role=tool 消息(id 对应 tool_call_id)
    M-->>R: 最终文本,或下一次 tool_calls
```

模型**只提出调用请求,不执行任何代码**。真正执行工具的是你的程序,这一点很重要:
它意味着所有安全校验、参数校验、权限控制都必须在运行时做,不能信任模型给的参数。

## 模型看到的工具长什么样

每个工具通过三样信息介绍给模型:

| 字段 | 作用 | 写法要点 |
|---|---|---|
| `name` | 工具的唯一标识 | 简短、语义明确,如 `Read` |
| `description` | 模型据此判断"什么时候该用它" | 写清使用场景,而不是只写函数做什么 |
| `parameters` | JSON Schema,模型据此生成参数 | 定义类型、必填项,给每个参数写说明 |

一个通用例子(不是本工程代码):

```json
{
  "name": "power",
  "description": "计算 a 的 b 次方。当用户要求幂运算时使用。",
  "parameters": {
    "type": "object",
    "properties": {
      "a": {"type": "number", "description": "底数"},
      "b": {"type": "number", "description": "指数"}
    },
    "required": ["a", "b"]
  }
}
```

`description` 和参数说明不是装饰。模型靠它们选择工具、决定参数值;
描述含糊时,模型可能选错工具或漏传参数。

## 运行时必须兜住的异常

模型是概率系统,它给出的调用请求不一定合法。一个健壮的运行时至少要处理:

| 情况 | 典型处理 |
|---|---|
| 请求未知工具 | 返回一条错误结果,让模型知道工具不存在 |
| 参数缺失、多余或类型不对 | 校验失败,返回参数错误信息 |
| 参数 JSON 无法解析 | 降级为空参数或报错,交给下一层兜底 |
| 一次回复请求多个工具 | 逐个执行,分别回传结果 |
| 模型不调用工具 | 按普通文本答复处理 |

还有一个配置项 `tool_choice`:它决定模型是否被允许或必须调用工具。
本工程使用 `auto`,由模型自行判断是否需要工具。

## 在本工程中的对应

- 工具元数据与网关协议:[specs/interfaces/spec_tool_contract.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_tool_contract.md)
- 内置工具 Schema 的定义方式:[tools/read.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/read.py)、[tools/spec.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/spec.py)
- 网关对未知工具、参数错误的兜底:[tools/registry.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/registry.py)
- 模型回复解析与非法 JSON 降级:[specs/modules/spec_llm.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_llm.md)、[helloagent/llm.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/llm.py)
- 动手观察:运行 `python -m helloagent --verbose`,看模型请求的工具名与参数。

## 自测与练习

1. 模型返回 `tool_calls` 后,是谁真正执行了工具?
2. 为什么 `description` 和参数说明会影响工具调用质量?
3. 如果模型请求了一个不存在的工具,运行时应该抛异常还是返回错误结果?为什么?
4. **练习**:为 `power(a, b)` 写一份工具 Schema,要求参数带说明、两个参数必填。

下一课:[04 编排循环](04-agent-loop.md)
