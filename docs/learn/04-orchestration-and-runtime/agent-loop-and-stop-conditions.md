# Agent 循环与停止条件

> 一句话：一次 User 请求是一个由模型决策、工具执行与观察结果组成的循环；任何循环都必须有明确的停止条件与预算约束。

## 为什么需要

Agent 与 Workflow 的关键区别在于：控制流由模型在循环中动态决定，步骤数量可能事先无法确定。如果没有明确的停止条件：

- 模型可能反复调用工具或忘记目标；
- 成本与延迟可能持续增长；
- 失败或中断可能留下不一致的状态。

官方资料都强调为 Agent 循环设置停止条件，例如最大迭代次数、最大轮数或显式退出条件。

## 核心概念与工作机制

### 基本循环

```text
接收输入与上下文
  → 调用模型
  → 解析文本与工具调用
  → 无工具调用：返回最终答复并结束
  → 有工具调用：
      校验权限与参数 → 执行工具 → 将结果加入上下文
      → 回到模型调用
```

模型根据环境和工具反馈决定下一步；Runtime 负责装配上下文、执行工具、维护状态与控制停止。

### 常见停止条件

| 停止条件 | 说明 |
|---|---|
| 最终答复 / 无工具调用 | 模型不再请求工具，返回最终输出 |
| 达到最大轮数 | 限制循环次数，防止无限循环 |
| 预算 / 超时 | 限制 token、调用次数、时间或费用 |
| 护栏拦截 | 输入/输出或工具校验触发拦截 |
| 人工审批暂停 | 高风险操作等待批准/拒绝 |
| 不可恢复错误 | 模型/网络/协议级失败 |
| 用户取消 | 用户主动中断运行 |

停止时需区分正常完成、审批暂停、失败与取消；暂停/取消应保留可恢复状态，而不是当成新的用户回合。

### OpenAI 与 Anthropic 的实践

- **OpenAI**：单 Agent 由模型、instructions、工具与循环构成，直到退出条件（如最终输出、无工具调用、错误或最大轮数）；Agents SDK 的 Runner 支持设置最大轮数并处理超限错误。
- **Anthropic**：Agent 在循环中使用工具、获取环境反馈、继续或询问用户；停止条件包括最大迭代次数等；强调保持实现简单、透明，并清晰设计 Agent-Computer Interface。

### 错误与工具失败

- 工具业务失败作为观察结果回传模型，让模型调整；
- 模型/网络等系统级失败向上报告，并按策略回滚本轮状态；
- 达到最大轮数时应保持已写入的调用与结果配对，不留下悬挂调用。

## 设计与实现要点

- 为每次运行设置最大轮数或最大调用次数；
- 增加 token/时间/费用预算并在超限时停止；
- 停止条件在代码中显式实现，不依赖提示词自觉；
- 记录每次模型调用、工具调用与停止原因；
- 失败时回滚或保存可恢复状态；
- 暂停审批后恢复同一运行，而不是新建回合。

## 边界与常见误区

- 没有最大轮数或超时，导致无限循环；
- 把工具失败当致命异常抛出，模型无法调整；
- 只在提示词里要求“不要循环”；
- 失败后不回滚，留下悬挂工具调用；
- 把 Run、Turn、Session 混为一谈。

## FAQ

1. 单 Agent 循环何时停止？
   模型给出无工具调用的最终答复，或达到最大轮数、预算/超时、护栏拦截、审批暂停、错误或用户取消。
2. 为什么需要最大轮数护栏？
   模型可能反复调用工具或绕路而不终止；硬上限可以中止失控请求并返回可读错误。
3. 工具失败应该怎么处理？
   预期内业务失败作为失败结果回传给模型；系统级错误向上报告并按策略回滚。
4. 暂停审批和失败有什么区别？
   暂停是预期路径，保存可恢复状态后恢复同一个 Run；失败是错误路径，需要重试、回滚或上报。

## 参考来源

- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [Building agents with the Claude Agent SDK — Anthropic](https://claude.com/resources/articles/building-agents-with-the-claude-agent-sdk)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Running agents — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/running_agents/)
- [Agents — OpenAI Agents SDK](https://openai.github.io/openai-agents-python/agents/)
