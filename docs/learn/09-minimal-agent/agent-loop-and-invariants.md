# 循环、状态与不变量

> 一句话：一次用户请求是一个受护栏约束的循环；无论成功、失败还是停止，消息历史都必须保持可继续调用模型的一致状态。

## 为什么需要

Agent 的可靠性主要不取决于“能调用一次模型”，而取决于循环在成功、失败与停止时是否一致：

- 模型请求了工具调用但没有回传结果，下一次请求会直接失败；
- 模型调用失败后留下半截历史，后续对话不可用；
- 循环没有明确停止条件，可能无限消耗；
- 大工具输出把上下文挤爆，关键信息丢失。

## 核心概念与工作机制

### 一次请求的数据流

1. **校验输入**：检查类型与编码；在修改历史前拒绝非法输入；
2. **设置检查点**：记录本轮开始时的历史位置，供失败回滚；
3. **追加用户消息**：将输入写入历史；
4. **进入循环**（最多 N 轮）：
   - 将历史与当前工具 Schema 交给模型；
   - 解析文本与 `tool_calls`，保留原始 assistant 消息；
   - 无工具调用：返回最终文本，本轮结束；
   - 有工具调用：逐个通过网关校验并执行，把结果序列化为带对应 `tool_call_id` 的 tool 消息追加到历史，然后进入下一轮；
5. **护栏与结束**：达到最大轮数、预算、超时或审批暂停时按明确策略结束；运行失败时回滚本轮并上抛。

### 循环伪代码

```python
def run_turn(user_input):
    validate(user_input)
    checkpoint = len(history)

    try:
        history.append(user_message(user_input))

        for _ in range(max_tool_rounds):
            reply = llm.complete(history, tool_schemas())
            history.append(reply.assistant_message)

            if not reply.tool_calls:
                return final_response(reply.text)

            for call in reply.tool_calls:
                result = tool_gateway.call(call.name, call.arguments)
                history.append(tool_message(call.id, serialize(result)))

    except FatalTurnError:
        truncate_history(checkpoint)
        raise

    # 超过最大轮数：历史中的调用与结果已保持配对
    raise MaxToolRoundsExceeded()
```

说明：

- `FatalTurnError` 代表模型/网络、协议或运行时错误，需要回滚本轮；
- 工具业务失败不是 `FatalTurnError`，而是作为失败结果追加到历史后继续循环；
- 超过最大轮数属于护栏停止：不留下悬挂调用，是否额外回滚由产品策略决定，但必须显式定义并保持一致；
- 审批暂停应保存可恢复状态，批准/拒绝后恢复同一个 run，而不是新建用户回合。

### 必须保持的不变量

| 不变量 | 含义 | 破坏后的后果 |
|---|---|---|
| 消息配对 | 每个带 `tool_calls` 的 assistant 消息，后续都有 `tool_call_id` 对应的 tool 结果 | 下一次模型请求直接失败 |
| 唯一标识 | 同一 assistant 消息中的 `tool_call_id` 唯一，结果按 id 精确配对 | 结果错配或模型误解 |
| 原子回滚 | 本轮失败后历史要么完整保留成功步骤，要么回滚到本轮起点，不保留半截状态 | 历史污染、后续请求不可用 |
| 失败可回传 | 预期业务失败与参数错误以失败结果返回给模型 | 循环中断，模型无法解释或换方案 |
| 明确停止 | 最终答复、最大轮数/预算/超时、护栏拦截、审批暂停、取消或致命错误都有明确停止路径 | 死循环、资源耗尽或状态不一致 |
| 结果有界 | 大输出截断或摘要后再进入上下文 | 上下文膨胀、成本上升、关键信息被挤占 |
| 输入先校验 | 在修改历史前校验输入 | 失败请求污染历史 |
| 秘密隔离 | 密钥、应用本地上下文不进入模型历史 | 数据泄露 |

### 错误分层与处理方式

| 情况 | 例子 | 处理方式 | 历史 |
|---|---|---|---|
| 输入非法 | 无法编码的文本、类型错误 | 修改状态前拒绝，返回可读错误 | 不修改 |
| 工具业务失败 | 文件不存在、无匹配、参数缺失 | 工具/网关返回失败结果，作为 tool 消息回传模型 | 保持配对 |
| 未知工具 | 模型调用了不存在的工具 | 网关统一返回失败结果，让模型调整 | 保持配对 |
| 模型/网络失败 | 超时、鉴权、SDK 异常 | 包装为明确错误，回滚本轮并向上报告 | 回滚到检查点 |
| 超轮数/预算 | 模型持续请求工具 | 护栏停止，报告可读错误 | 保留已配对调用与结果 |
| 审批暂停 | 副作用操作待确认 | 保存可恢复状态与待处理项，审批后恢复同一 run | 可序列化恢复 |

原则：**预期内的工具失败是数据，系统级失败是异常。**

### 多工具调用与结果序列化

- 模型一次回复可请求多个工具调用；逐个执行并回传，每个调用都必须有对应结果；
- 顺序执行便于复现；若并行执行，仍需按调用 id 配对并保证结果顺序稳定；
- 工具结果优先序列化为紧凑 JSON；无法序列化时退化为字符串；失败结果使用统一错误格式；
- 结果进入上下文前检查大小，按规则截断并标明截断标记。

### 状态范围

- **模型可见状态**：系统提示词、user/assistant/tool 消息与工具 Schema；
- **运行时本地状态**：检查点、配置、连接、密钥、待处理审批、追踪信息，不发给模型；
- **持久化状态**：跨请求保存历史与会话时，必须保存成对的消息并校验恢复后的配对关系；
- **状态变更入口**：所有历史修改集中在循环内部的状态转换处。

## 设计与实现要点

- 循环开始前校验输入并记录检查点；
- 循环内任何不可恢复异常都回滚本轮新增消息；
- 工具执行失败不抛异常，统一转成失败结果；
- 为每轮模型调用设置最大轮数/预算/超时护栏；
- 序列化工具结果时保留 `tool_call_id` 精确配对；
- 保存与恢复会话时校验消息配对关系。

## 边界与常见误区

- 工具业务失败抛成异常会打断循环，模型无法调整；
- 模型失败后不回滚会留下悬挂调用；
- 超轮数回滚与否是产品策略，但至少要保证调用与结果配对；
- 审批暂停不是失败也不是新回合，应恢复同一 run；
- 前端或工具直接修改历史会破坏状态一致性。

## FAQ

1. 为什么工具失败不抛异常，而是返回失败结果？
   预期内失败（文件不存在、参数错误、无匹配）是模型可理解并调整的信息；作为 tool 消息回传可以继续循环，而不是中断整个请求。
2. 为什么模型调用失败要回滚本轮历史？
   失败时本轮可能已写入 user 消息或含 `tool_calls` 的 assistant 消息，不回滚会留下悬挂调用并污染后续请求。
3. 超过最大轮数时要回滚吗？
   关键是保持状态一致：至少保证已写入的调用与结果成对；是否回滚整轮属于产品策略，但必须显式定义并在实现与测试中一致。
4. 为什么审批暂停不是失败也不是新回合？
   审批是主动暂停；保存 state 与待处理项后恢复同一个 run，才能保持轮次、历史和后续工具调用的连续性。
5. 怎样避免历史状态被各处随意修改？
   把历史变更集中到循环内部的状态转换，前端通过 Agent 公开入口交互，工具只接收参数并返回结果。

## 参考来源

- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [Running agents — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/running_agents/)
- [Tools — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/tools/)
- [Guardrails — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/guardrails/)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
