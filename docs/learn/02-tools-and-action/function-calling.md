# Function Calling

> 一句话:Function Calling 是模型向运行时提出"调用某个工具"的结构化协议,模型只负责提议,程序负责校验与执行。

> **术语说明**:在多数 API 文档与工程语境中,Function Calling 与 Tool Calling / Tool Use 基本指同一件事 ——
> 模型以结构化形式请求调用外部能力。细究起来,Function Calling 更强调"调用自定义函数(函数名 + 参数 JSON)"
> 这种具体机制;Tool Calling 更广义,统称模型调用自定义函数、内置工具(搜索、代码执行等)或远程/MCP 工具的能力。
> 不同厂商的字段名也不同:OpenAI 兼容 API 使用 `tools` / `tool_calls`,Anthropic 使用 `tool_use` / `tool_result`。
> 本课程在协议层把两者视为同义;说到"工具"时指能力,说到"函数"时通常指其进程内实现形式。

## 为什么需要 Function Calling

如果让模型用自由文本表达调用意图,例如:

```text
Action: read_file
Input: notes.txt
```

程序就必须靠正则或规则解析文本:模型换个措辞、漏个字段、格式写错,解析就失败。
Function Calling 把调用信息放进结构化字段(工具名 + 参数 JSON),让程序无需猜测语义。

需要区分三个相关概念:

| 概念 | 解决什么 |
|---|---|
| Function Calling | 模型返回结构化的工具调用请求 |
| 结构化输出(JSON Schema / Structured Outputs) | 约束模型输出符合某个 JSON 结构 |
| 代码执行(Code Interpreter / 沙箱) | 模型生成代码并由受控环境执行 |

Function Calling 本身**不执行代码**也不保证参数正确;它只是协议。

## 一次调用的完整回路

```mermaid
sequenceDiagram
    participant R as Agent 运行时
    participant M as LLM
    participant T as 工具

    R->>M: 消息历史 + 工具 Schema 列表
    M-->>R: tool_calls: [{id, name, arguments}]
    R->>R: 校验参数、权限
    R->>T: 执行工具
    T-->>R: 结果(成功数据或错误消息)
    R->>M: role=tool 消息(含 tool_call_id)
    M-->>R: 最终文本,或下一次 tool_calls
```

角色分工:

- **模型**:根据任务与工具描述,决定是否需要工具、用哪个、参数是什么;
- **运行时**:校验参数、检查权限、执行工具、捕获错误、回传结果;
- **工具**:执行具体动作,返回结构化结果或错误。

## 工具 Schema:模型看到什么

每个工具通常以以下信息提供给模型:

| 字段 | 作用 | 设计要点 |
|---|---|---|
| `name` | 唯一标识 | 简短、稳定、无歧义 |
| `description` | 说明何时使用 | 写使用场景、限制与反例,而不只是功能 |
| `parameters` | JSON Schema | 参数类型、必填、枚举、范围、描述 |
| `required` | 必填参数 | 模型漏参会导致校验失败 |

`parameters` 是 JSON Schema,例如:

```json
{
  "type": "object",
  "properties": {
    "path": {"type": "string", "description": "文件路径"},
    "limit": {"type": "integer", "description": "最多读取行数", "minimum": 1}
  },
  "required": ["path"]
}
```

此外还有 `tool_choice`(选择策略)概念:

- `auto`:模型自行决定是否调用;
- `none`:禁止调用;
- `required` / 指定工具:强制或限定调用(不同提供方支持程度不同)。

## 模型返回什么

当模型决定调用工具时,回复中通常包含一个或多个工具调用请求:

```json
{
  "tool_calls": [
    {
      "id": "call_1",
      "type": "function",
      "function": {
        "name": "read",
        "arguments": "{\"path\": \"notes.txt\"}"
      }
    }
  ]
}
```

注意:

- `arguments` 通常是**JSON 字符串**,需要运行时解析;
- 一次回复可能包含多个调用(并行工具调用);
- 模型可能给出未知工具名、缺参、参数类型错误或非法 JSON;
- 模型可能不调用工具,直接输出自然语言回复。

## 运行时必须兜住的异常

| 情况 | 运行时处理 |
|---|---|
| 非法 JSON 参数 | 解析失败降级为空参数 / 返回明确错误 |
| 参数缺失、多余、类型错误 | 校验失败,返回失败结果 |
| 未知工具名 | 返回"未知工具"失败结果 |
| 请求多个工具 | 逐个校验执行,分别回传结果 |
| 工具执行抛异常 | 兜底捕获,转成失败结果 |

**核心原则**:不信任模型给出的任何参数;所有安全、路径、权限、类型校验都在运行时做。

## 协议之外:控制循环

Function Calling 只解决"模型如何提出工具调用、运行时如何回传结果"。
至于一轮调用之后是继续调用、先做计划还是结束,属于**控制循环**的设计问题,
在下一章 [03 控制模式](../03-control-patterns/index.md) 中讨论。

## FAQ

1. Function Calling 中模型和程序各自负责什么?
    - 模型负责根据任务与工具 Schema 决定是否调用、调用哪个工具以及生成 `name` 和 `arguments`;程序负责解析校验参数、检查权限、执行工具、捕获错误,并以 `role=tool` 消息回传结果;随后模型继续决策。
2. `arguments` 为什么需要运行时解析和校验?
    - `arguments` 是模型生成的 JSON 字符串,可能是非法 JSON、缺参、类型错误或包含危险参数;运行时必须解析并校验类型、范围和权限后才能执行,不能信任模型输出。
3. `description` 写得含糊会带来什么后果?
    - 模型可能无法判断何时使用该工具、选错工具、误解参数或漏传参数,导致调用失败或行为不稳定;因此描述要写清使用场景、边界与参数含义。
4. 一次模型回复请求两个工具时,运行时应该怎么处理?
    - 运行时逐个解析、校验并执行(可以顺序或并行);每个调用都必须有一条带对应 `tool_call_id` 的 tool 结果消息;失败也要返回失败结果,不能漏回传造成悬挂调用。
