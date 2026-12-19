# 04 编排循环

> **你将学到**:Agent 循环如何驱动多步执行、如何结束,以及护栏为什么必要。
> **前置知识**:读完 [03 Function Calling](03-function-calling.md)。**预计阅读**:12 分钟。

## 为什么需要循环

模型一次回复只能做出"当前这一步"的决策。以"把 `notes.txt` 里的 `hello` 改成 `world`"为例,流程必须是:

1. 模型请求 `Read(file_path="notes.txt")`;
2. 程序执行并回传文件内容;
3. 模型看到内容,请求 `Edit(file_path="notes.txt", old_string="hello", new_string="world")`;
4. 程序执行并回传成功;
5. 模型看到结果,给出最终答复。

这是一个"决策 → 执行 → 观察 → 再决策"的循环。循环的每一次迭代都以一次 LLM 调用开始,
根据回复决定是执行工具继续,还是输出最终文本结束。

## 循环的心智模型

最小结构可以抽象成下面的伪代码(概念示意):

```python
def chat(message):
    history.append(user_message(message))

    for round in range(MAX_ROUNDS):
        reply = llm.complete(history, tool_schemas)
        history.append(reply.raw)

        if not reply.tool_calls:
            return reply.text          # 最终答复

        for call in reply.tool_calls:
            result = execute(call)     # 由网关调度
            history.append(tool_message(call.id, result))
        # 结果回传后进入下一轮,让模型继续决策

    raise TooManyRounds()              # 超过护栏
```

几个关键点:

- **循环条件**:是否还有 `tool_calls`。只要模型还在请求工具,循环就继续;
- **历史是载体**:每次模型调用都携带完整历史,所以它能看到上一轮工具的结果;
- **结束方式**:模型不再请求工具(给出答复或澄清提问)时返回;
- **硬上限**:`MAX_ROUNDS` 防止模型反复调用工具却永远不答复。

## 循环的结束方式

| 结束方式 | 触发条件 | 结果 |
|---|---|---|
| 最终答复 | 模型回复中没有 `tool_calls` | 返回自然语言文本 |
| 澄清提问 | 模型回复中没有 `tool_calls`,且内容是问题 | 同样作为文本返回,由用户补充信息 |
| 护栏中止 | 达到最大轮数仍无最终答复 | 报错,避免无限消耗 token |
| LLM 调用失败 | 请求异常且重试后仍失败 | 回滚本轮历史,返回友好错误 |
| 用户中断 | 生成或工具执行期间按下 Ctrl+C | 回滚本轮历史,回到提示符 |

注意"澄清提问"不需要单独机制:模型不调工具、直接输出问题,循环自然结束。

## 一次请求里的 LLM 调用次数

以"修改 `notes.txt`"为例:

| 第几次 LLM 调用 | 模型返回 | 程序动作 |
|---|---|---|
| 1 | `tool_calls: Read(notes.txt)` | 执行 Read,回传内容 |
| 2 | `tool_calls: Edit(notes.txt, hello→world)` | 执行 Edit,回传结果 |
| 3 | 文本答复 | 结束循环,返回结果 |

这里调用了 3 次 LLM、执行了 2 轮工具调用。这也解释了护栏为什么按"轮"计:
每次迭代都会消耗一次 LLM 调用,包括最后给出答复的那一次。

## 护栏为什么必要

模型不是确定性的程序。它可能:

- 反复调用同一个工具,始终不给出文本;
- 面对含糊问题连续试探;
- 因为提示词或工具描述问题陷入循环。

如果没有上限,一次用户输入就可能无限消耗 token 和时间。护栏是一个硬性上限:
超过后中止本次请求并报错,把控制权交回用户。它不保证结果正确,但保证系统**不会失控**。

## 在本工程中的对应

- 循环、历史、权限、回滚、会话、压缩的契约:[specs/modules/spec_agent_loop.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_agent_loop.md)
- 对外接口、事件与异常:[specs/interfaces/spec_agent_facade.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_agent_facade.md)
- 实现:[helloagent/agent.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/agent.py)
- 不调真实 API 的循环测试:[tests/test_agent.py](https://github.com/zjykzj/HelloAgent/blob/main/tests/test_agent.py)
- 配置上限:`MAX_TOOL_ROUNDS`,说明见 [specs/modules/spec_llm.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_llm.md) §4

## 自测与练习

1. 一次需要 2 轮工具调用的请求,总共需要调用几次 LLM?
2. 模型直接反问"你指的是哪个文件?"时,循环如何结束?
3. 如果没有最大轮数限制,可能发生什么?
4. **思考题**:如果把 `MAX_TOOL_ROUNDS` 设为 2,再让它完成"先 Read 后 Edit"的任务,会发生什么?
   (提示:最后一次给出文本答复也需要一轮。)

下一课:[05 消息与记忆](05-messages-and-memory.md)
