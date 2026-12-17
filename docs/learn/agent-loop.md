# 编排循环

编排循环是 Agent 的心脏,位于 `scratch/core/agent.py` 的 `Agent.chat()`。
它的职责是:维护会话历史,驱动"LLM 决策 ↔ 工具执行",直到模型给出最终答复。

## 循环流程

```python
def chat(self, message: str) -> AgentResponse:
    start = len(self._history)
    self._history.append({"role": "user", "content": message})
    steps = []

    for _ in range(config.MAX_TOOL_ROUNDS):          # 护栏,默认 10 轮
        reply = self._llm.complete(self._history, get_schemas())
        self._history.append(reply.raw)

        if reply.tool_calls:                          # 模型请求调工具
            for tc in reply.tool_calls:
                result = call(tc.name, tc.arguments)  # 网关调度执行
                steps.append(ToolCallRecord(...))
                self._history.append(tool_result_message(...))
            continue                                  # 结果回传后再决策

        return AgentResponse(text=reply.text, result=..., steps=steps)

    raise AgentError("达到最大工具调用轮数")
```

三条关键语义:

1. **单请求多步是循环的自然结果** —— `(3+5)×2` 不需要特殊处理,模型看到第一步结果后自然会请求第二步;
2. **澄清提问零成本** —— 模型不调工具、直接输出问题文本时,循环返回,问题交给用户;
3. **多轮会话** —— `history` 跨 `chat()` 调用保留,所以第二轮说"再乘以 2"时,模型能看到上一轮的结果。

## 会话历史

- 历史是 `list[dict]`,首条为系统提示词;
- 每轮对话会追加:用户消息 → assistant 消息(可能带 `tool_calls`)→ tool 消息(工具结果)→ … → 最终 assistant 文本;
- `reset()` 清空到只剩系统提示词(对应 CLI 的 `清空` 命令);
- `history()` 返回当前历史副本,调试时可以看到模型实际收到的上下文。

## 错误处理与护栏

| 场景 | 行为 |
|---|---|
| 工具返回 `ok=False` | 错误消息以 `错误: {error}` 的形式回传 LLM,由它向用户友好解释 |
| 工具结果序列化 | 成功 → JSON 序列化(`8`、`{"mAP": 0.52}`);失败 → `str` 兜底 |
| LLM 调用失败 | **回滚本轮历史**(删除本轮 user/tool 消息),返回"模型服务调用失败"文本,不抛异常 |
| 超过最大轮数 | 抛 `AgentError("达到最大工具调用轮数(10),已中止")`,CLI 捕获后提示用户 |

### 为什么要回滚历史?

模型请求工具调用后,历史里会有一条带 `tool_calls` 的 assistant 消息。
如果后续 LLM 调用失败、或者工具结果缺失,这条消息就会变成**悬挂的 tool_call** ——
再下一次请求时,模型服务会因为缺少对应的 tool 结果而报错。

所以非瞬时错误发生时,`del self._history[start:]` 会把本轮加入的所有消息删掉,
保证历史始终是"完整、可继续对话"的状态。

### 为什么需要护栏?

如果模型反复请求工具而永不给出文本答复,循环就会无限进行。
`MAX_TOOL_ROUNDS`(默认 10)是硬上限,超过后直接中止并报告错误,避免无限消耗 token。

## 系统提示词

`SYSTEM_PROMPT` 定义了 Agent 的行为约定:

1. 用户要求计算时必须调用工具,不要自己心算;
2. 一次请求可能需要多次调用工具;
3. 工具返回错误时(如除数为零),向用户友好解释;
4. 与计算无关的问题礼貌说明自己只会计算,不调用工具;
5. 回答简洁,使用中文。

> 系统提示词决定了"模型的性格",而循环规则决定了"系统的行为边界" —— 两者配合,模型才稳定地走工具调用路线。

## 可观测性:ToolCallRecord

每次工具调用都会生成一条过程记录:

```python
@dataclass
class ToolCallRecord:
    name: str                 # 工具名
    arguments: dict           # 模型生成的参数
    result: ToolResult        # 执行结果(成功数据或错误消息)
    elapsed: float            # 耗时(秒)
```

这些记录随 `AgentResponse.steps` 返回,CLI 在 `--verbose` 模式下逐条打印,
让你能直接看到模型每一步调了什么工具、传了什么参数、得到了什么结果。

下一步:[工具契约与网关](tool-contract.md) 看工具侧是怎么定义的。
