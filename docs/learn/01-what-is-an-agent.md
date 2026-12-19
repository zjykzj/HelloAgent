# 01 什么是 Agent

> **你将学到**:Agent 的基本组成、ReAct 与 Function Calling 的关系,以及多轮与多步的区别。
> **前置知识**:会写基本 Python 即可。**预计阅读**:10 分钟。

## 只有 LLM 还不够

大语言模型擅长理解问题、组织语言、做决策。但它有两个天然限制:

1. **只会"说",不会"做"**:模型不能直接执行代码、查数据库、调用接口;
2. **单次调用能力有限**:一次回复里没法真的执行中间步骤、看到结果后再调整。

把模型放进一个能"执行动作、观察结果、继续决策"的程序里,这个程序就是 **Agent**。

## 一句话模型

**Agent(智能体)= 大语言模型 + 工具 + 循环。**

| 组成部分 | 作用 | 在本工程里 |
|---|---|---|
| 大语言模型 | 理解问题、决定下一步 | DeepSeek |
| 工具 | 真正干活的能力 | 加、减、乘、除四个函数 |
| 循环 | 让模型看到工具结果后继续决策 | Agent 编排循环 |

缺了工具,模型只能凭记忆回答;缺了循环,一次工具调用的结果就没人继续处理。
三者合在一起,才可能完成"先算 `3+5`,再把结果乘以 `2`"这样的多步任务。

## ReAct 与 Function Calling

**ReAct**(Reasoning + Acting)描述了 Agent 的经典行为模式:模型交替进行

| 步骤 | 含义 |
|---|---|
| Thought(思考) | 分析当前情况,决定下一步 |
| Action(行动) | 调用某个工具 |
| Observation(观察) | 读取工具返回的结果 |

早期实现让模型把这三步写成文本,程序再用正则或规则解析。这种方式不稳定:模型可能格式写错,解析器可能误判。

现代做法是 **Function Calling(FC)**:

1. 程序把每个工具的名字、描述、参数 Schema 一起发给模型;
2. 模型需要工具时,返回结构化的工具调用请求(工具名 + 参数 JSON);
3. 程序执行工具,把结果按协议回传;
4. 模型看到结果后,决定继续调工具还是给出最终答复。

FC 把 Action 和 Observation 变成了协议字段,而不是自由文本。ReAct 的"思考"在 FC 中可以隐式完成,
也可以打开模型的思考模式显式输出(见第 06 课)。

## 一个具体例子

用户说:"算一下 (3+5)×2"。

模型并不知道答案,但这个循环可以完成:

1. 模型请求调用 `add(3, 5)` → 程序执行,拿到 `8`;
2. 模型看到 `8`,请求调用 `multiply(8, 2)` → 程序执行,拿到 `16`;
3. 模型不再请求工具,用自然语言总结:"(3 + 5) × 2 = 16"。

中间没有任何"专门处理括号和优先级"的代码。多步执行是循环的自然结果:
每一步模型都能看到上一步的结果,再决定下一步做什么。

## 两个容易混淆的概念

| 概念 | 含义 | 例子 |
|---|---|---|
| 多轮 | 会话跨多次请求保留历史,后续消息能指代前文 | 先问"3+5",下一句说"再乘以 2 呢" |
| 多步 | 单次请求内连续调用多次工具 | 一句"算一下 (3+5)×2"里先 add 后 multiply |

另外,Agent 面对错误时的典型做法不是抛异常,而是把错误作为工具结果交回给模型,
让模型用自然语言向用户解释。第 05 课会详细讲这个设计。

## 在本工程中的对应

| 概念 | 契约与说明 | 实现 |
|---|---|---|
| 整体架构与设计原则 | [specs/architecture.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/architecture.md) | — |
| 编排层与循环 | [specs/modules/spec_agent_loop.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_agent_loop.md) | [scratch/core/agent.py](https://github.com/zjykzj/HelloAgent/blob/main/scratch/core/agent.py) |
| 工具契约与网关 | [specs/interfaces/spec_tool_contract.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_tool_contract.md) | [tools/](https://github.com/zjykzj/HelloAgent/tree/main/tools) |
| LLM 访问通道 | [specs/modules/spec_llm.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_llm.md) | [scratch/core/llm.py](https://github.com/zjykzj/HelloAgent/blob/main/scratch/core/llm.py) |
| 交互层 | [specs/interfaces/spec_agent_facade.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_agent_facade.md) | [scratch/cli/__main__.py](https://github.com/zjykzj/HelloAgent/blob/main/scratch/cli/__main__.py) |

试着运行一次 `python -m scratch.cli --verbose`,观察 `(3+5)×2` 背后的每一步。

## 自测与练习

1. 用一句话说明 Agent 由哪三部分组成。
2. ReAct 中的 Action 和 Observation 在 Function Calling 里分别对应什么?
3. 下面哪句话体现"多步",哪句体现"多轮"?
   - "算一下 (3+5)×2"
   - 先问"3 加 5 等于多少",再问"再减 2 呢"
4. **练习**:运行 CLI 完成一次多步计算,数一数 `--verbose` 打印了几次工具调用。

下一课:[02 Function Calling](02-function-calling.md)
