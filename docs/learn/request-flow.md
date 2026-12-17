# 一次对话的完整流程

这一页跟着一句 `算一下 (3+5)×2` 走完整个请求,看看从输入到输出之间发生了什么。

## 时序图

```mermaid
sequenceDiagram
    participant U as 用户
    participant CLI as CLI 交互层
    participant A as Agent 编排层
    participant L as LLM(DeepSeek)
    participant G as 工具网关
    participant T as add / multiply

    U->>CLI: 算一下 (3+5)×2
    CLI->>A: agent.chat(message)
    A->>L: complete(历史 + 工具 schema)
    L-->>A: tool_calls: add(3, 5)
    A->>G: call("add", {a:3, b:5})
    G->>T: add(3, 5)
    T-->>G: ToolResult(ok, data=8)
    G-->>A: ToolResult(ok, data=8)
    A->>L: 回传工具结果
    L-->>A: tool_calls: multiply(8, 2)
    A->>G: call("multiply", {a:8, b:2})
    G->>T: multiply(8, 2)
    T-->>G: ToolResult(ok, data=16)
    G-->>A: ToolResult(ok, data=16)
    A->>L: 回传工具结果
    L-->>A: 文本:"(3 + 5) × 2 = 16"
    A-->>CLI: AgentResponse(text, result=16, steps=[...])
    CLI->>U: 打印回复与结果
```

## 分步说明

### 1. 用户消息进入历史

CLI 调用 `agent.chat("算一下 (3+5)×2")`。Agent 把这条消息追加到会话历史:

```python
self._history.append({"role": "user", "content": message})
```

历史是一个 `list[dict]`,第一条始终是系统提示词(角色、规则、工具使用约定)。

### 2. 第一次调用 LLM

Agent 调用 `llm.complete(history, get_schemas())`:

- `history` 是当前全部对话;
- `get_schemas()` 从网关取出所有工具的契约,转成 FC 协议格式(`name` / `description` / `parameters`)。

模型判断"先算 3+5",返回一个工具调用请求:

```json
{"name": "add", "arguments": {"a": 3, "b": 5}}
```

### 3. 网关执行工具并回传结果

Agent 把模型的原始回复追加进历史,然后对每个工具调用:

- 调网关 `call("add", {"a": 3, "b": 5})`;
- 网关找到注册的 `add` 函数并执行,得到 `ToolResult(ok=True, data=8)`;
- 把结果序列化成 tool 消息追加回历史(`"role": "tool"`)。

### 4. 第二次循环:模型看到 8 后继续决策

因为还有工具调用,循环继续。模型这次看到历史里已经有 `add` 的结果 `8`,
于是请求第二个工具调用:

```json
{"name": "multiply", "arguments": {"a": 8, "b": 2}}
```

网关执行 `multiply` 返回 `16`,同样回传历史。

### 5. 模型给出最终答复

第三次调用 LLM,这次模型不再请求工具,而是返回文本:

> (3 + 5) × 2 = 16

循环结束,Agent 返回 `AgentResponse`。

## 返回给交互层的数据

```python
AgentResponse(
    text="(3 + 5) × 2 = 16",          # 自然语言答复(由 LLM 生成)
    result=16,                        # 最后一轮成功工具的结果数据
    steps=[                           # 过程记录(供 --verbose 展示)
        ToolCallRecord("add", {"a": 3, "b": 5}, ToolResult(True, 8), 0.001),
        ToolCallRecord("multiply", {"a": 8, "b": 2}, ToolResult(True, 16), 0.000),
    ],
)
```

- **文本与结构分离**:自然语言由 LLM 负责(`text`),结构化数据由工具负责(`result`);
- `steps` 记录每一次工具调用的名字、参数、结果和耗时,仅在 `--verbose` 时打印。

## 如果出错会怎样

| 情况 | 流程上的变化 |
|---|---|
| 用户问 "5除以0" | `divide` 返回 `ToolResult(ok=False, error="除数不能为零")`,错误消息作为工具结果回传,模型据此向用户解释 |
| 模型给的参数不合法 | 网关捕获并返回 `参数错误: ...`,同样回传模型处理 |
| LLM 调用失败 | 回滚本轮历史,返回"模型服务调用失败"文本,不抛异常 |
| 工具调用超过 10 轮 | 抛出 `AgentError`,CLI 捕获后打印错误提示 |

下一步:[编排循环](agent-loop.md) 详细讲解循环本身的规则与边界。
