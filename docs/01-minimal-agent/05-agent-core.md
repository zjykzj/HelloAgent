# 单元三：Agent 核心

> Agent 核心负责一次提问从开始到结束的全过程：准备发给模型的内容、维护对话历史、反复请求模型与工具直到可以回答，并在出错时撤销本轮新增的记录。

## 职责边界

先明确 Agent 核心负责什么、不负责什么，才能理解为什么循环、历史与失败处理都集中在这里。

**负责**：

- 构造系统指令：角色、任务、工具使用约定与回答要求；
- 维护本次运行期间的对话历史；
- 每轮组装系统指令、对话历史与工具说明，调用模型客户端；
- 根据模型回复中的工具调用请求，通过网关执行工具并写回结果；
- 控制何时停止、最多重复多少轮；失败时撤销本轮新增的消息（回滚）；
- 产出最终回复与步骤记录。

**不负责**：

- 不依赖具体交互方式；
- 不直接引用具体工具实现；
- 不实现模型协议细节；
- 不负责安全控制或把对话保存到下次启动（属于后续主题）。

## 为什么需要

- **重复请求是 Agent 的核心**：模型负责单步决策，程序反复执行工具并把结果反馈给模型，直到满足停止条件；
- **对话历史与工具调用必须集中管理**：模型请求工具后、结果回传前若发生异常，历史中会留下没有结果的工具调用，下一次请求模型会失败；
- **停止条件与轮数限制必须有归属**：否则模型反复请求工具时可能无限循环。

## 核心概念与工作机制

理解 Agent 核心，需要依次看清发给模型的内容、对话历史的结构、重复过程与停止条件、必须保持的规则和错误分层。

### 指令与上下文

- **系统指令**：写清角色、任务边界、工具使用约定与回答要求；只包含稳定说明与安全的运行信息（如工作目录、平台），不包含密钥与无关内部状态；
- **上下文**：本节所说的上下文，指每次发给模型的全部内容，包括系统指令、对话历史与工具说明。模型每次调用只能看到本次传入的内容，因此每轮都要重新组装；
- **文字要求与强制限制**：系统指令是文字要求，模型可能不遵守；参数检查、轮数限制与错误处理必须由代码实现；
- **本主题的边界**：模型一次能处理的文本长度有限；本主题不做自动删减或总结，对话过长时由模型客户端报错，并撤销本轮新增消息。

### 对话历史与角色

历史是一个有序消息列表，最小实现包含三类消息：

| 角色（role） | 内容 | 说明 |
|---|---|---|
| `user`（用户） | 用户输入 | 一次请求开始时追加 |
| `assistant`（模型） | 模型返回的原始消息 | 可能包含文字与工具调用请求；必须原样保留 |
| `tool`（工具结果） | 工具结果 | 必须带对应调用 ID（`tool_call_id`），每个工具调用一条 |

### 重复过程与停止条件

一次请求的流程伪代码：

```text
function chat(user_input):
    validate(user_input)                 # 校验失败不修改历史
    start = len(history)
    append(history, user_message(user_input))

    try:
        for round in 1..max_rounds:
            reply = model.complete(history, gateway.schemas())
            append(history, reply.raw)   # 模型返回的原始消息

            if reply.tool_calls is empty:
                return AgentResponse(reply.text, steps)

            for call in reply.tool_calls:
                result = gateway.call(call.name, parse_arguments(call.arguments))
                record_step(steps, call, result)
                append(history, tool_message(call.id, serialize(result)))
    except Exception as error:
        rollback(history, start)         # 撤销本轮新增的消息
        raise wrap_error(error)

    # 循环结束但模型仍请求工具：超过轮数上限
    raise AgentError("超过最大轮数")
```

停止条件：

1. 模型回复中没有工具调用请求 → 返回最终文字；
2. 达到最大轮数仍有工具调用请求 → 抛出 Agent 错误；
3. 过程中出现异常 → 撤销本轮新增消息后上抛；
4. 非法输入 → 在修改历史前拒绝。

**超过轮数错误与异常回滚的区别**：

- 异常可能留下没有结果的工具调用，所以必须撤销本轮新增消息；
- 超过轮数错误发生前，每轮的调用与结果都已配对写入；此时保留历史，会话仍可继续。

### 必须保持的规则

无论成功还是失败，下面这些规则都必须成立：

1. 每个模型工具调用在下次请求模型前，都必须有对应调用 ID 的工具结果；
2. 历史中不能出现没有对应调用的工具结果消息；
3. 输入校验通过前不改动历史；
4. 过程中任何异常都撤销本轮新增消息；
5. 工具业务失败以结果形式回传，不触发撤销；系统级错误才撤销；
6. 只有 Agent 核心修改历史，交互入口与工具不直接操作历史。

### 错误分层

| 错误 | 产生位置 | 处理方式 |
|---|---|---|
| 配置错误 | 启动装配 | 启动即失败，交互入口展示后退出 |
| 模型错误 | 模型客户端 | 核心撤销本轮新增消息，上抛给交互入口 |
| 工具业务失败 | 网关/工具 | 作为失败结果回传模型，继续循环 |
| Agent 错误 | 核心（如超过轮数） | 上抛给交互入口，保留已配对的历史 |
| 非法输入错误 | 核心入口 | 修改历史前拒绝，上抛给交互入口 |

## 最小实现要点

把上述机制落成最小实现，需要满足以下接口与行为约束。

1. 公开入口：`chat(user_input) -> AgentResponse`；内部历史不对外暴露；
2. 系统指令构造集中在核心，不读取额外文件，不包含密钥；
3. 先把模型返回的原始消息写入历史，再根据工具调用请求追加工具结果消息；
4. 工具结果转成文本：成功转为 JSON（转换失败退化为字符串），失败转为可读错误文本；若网关标明结果已截断，序列化时保留截断说明；
5. 每个工具调用记录一条步骤，至少包含调用 ID、工具名、成功与否与结果摘要；
6. 支持一次模型回复中的多个工具调用：逐个执行并按顺序追加结果；
7. `max_rounds` 由配置传入，默认值有明确语义（单次用户请求内最多几轮模型调用）；
8. 过程中出现异常时撤销到本轮起点；超过轮数错误在循环外抛出，不撤销已配对的调用与结果。

## 常见错误

以下是实现 Agent 核心时常见的错误与修正方式。

| 错误做法 | 后果 | 正确做法 |
|---|---|---|
| 只追加工具结果，不先追加模型原始消息 | 历史结构不合法，无法配对 | 先写入模型返回的原始消息 |
| 异常时不撤销本轮历史 | 留下没有结果的工具调用，下次请求失败 | 记录起点，异常时撤销 |
| 超过轮数也撤销本轮 | 丢失已配对上下文，行为难以解释 | 在循环外抛错，保留已配对历史 |
| 把工具失败当异常抛出 | 对话中断，模型无法解释 | 失败结果回传模型 |
| 交互入口直接修改历史 | 状态规则分散，撤销不可靠 | 只通过核心公开入口 |
| 输入校验放在修改历史之后 | 校验失败留下脏历史 | 先校验，后修改历史 |
| 在核心中直接引用具体工具 | 新增工具需改核心，依赖反向 | 只使用网关接口 |

> 说明：本篇的接口名称与调用形状是教学参考实现；官方资料规定了工具调用与循环原则，但不规定唯一的接口命名。

## 参考来源

- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [OpenAI Agents SDK — Running agents](https://openai.github.io/openai-agents-python/running_agents/)
- [Function calling — OpenAI](https://developers.openai.com/api/docs/guides/function-calling)
- [Tool use with Claude — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- [Effective context engineering for AI agents — Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
