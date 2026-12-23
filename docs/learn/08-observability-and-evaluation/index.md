# 08 观测与评测

> 一句话：观测让 Agent 可调试、可审计；评测让质量可度量、可回归，并同时关注最终结果与执行轨迹。

## 本章定位

本章对应核心单元 **观测与评测（Observability & Evaluation）**。

Agent 的行为由多步模型调用、工具执行、护栏决策与状态变化组成，只看最终文本无法判断：

- 它是如何得到答案的；
- 是否调用了正确的工具、是否越权；
- 失败发生在哪一步；
- 成本、延迟与稳定性如何。

观测与评测为这些问题提供数据与验证方法，是工程保障的一部分。

## 核心问题

1. 应该记录哪些事件、日志与追踪信息，才能定位 Agent 的失败？
2. 如何统计 Token、成本、延迟、工具调用与错误？
3. 为什么只评测最终答案不够？轨迹评测看什么？
4. 离线评测、在线评测与 LLM-as-Judge 如何配合使用？
5. 如何用确定性测试覆盖 Agent 的契约与失败路径？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [可观测性](observability.md) | 事件、日志、追踪/span、指标；模型与工具调用记录；成本与延迟；脱敏与调试工作流 |
| [评测](evaluation.md) | 结果评测与轨迹评测、指标设计、离线/在线评测、LLM-as-Judge、评测驱动开发 |
| [确定性测试](deterministic-testing.md) | 假模型、假 SDK、临时环境、契约测试、场景回归与测试局限 |

## 与相邻单元的关系

- **与编排与运行时（04）**：运行过程产生事件、步骤与结果，是可观测性的数据来源；
- **与工具与动作（03）**：记录工具调用、参数摘要、结果与错误；
- **与护栏与安全（07）**：记录拦截、审批与安全事件，支持审计；
- **与最小 Agent 工程（09）**：确定性测试与验收清单落地在实现与回归中。

## 最小实现映射

一个最小 Agent 至少需要：

- 记录每次模型调用、工具调用、错误与最终结果；
- 保留步骤/调用记录，支持查看执行轨迹；
- 对错误做统一包装与分类，便于定位问题；
- 使用假模型/假 SDK 做确定性单元测试与场景回归；
- 不把真实 API 测试作为默认回归依赖；
- 对日志中的敏感信息做脱敏。

## FAQ

1. 观测和评测有什么区别？
   观测记录与理解运行过程（发生了什么）；评测判断质量与效果（做得好不好）。
2. 为什么只看最终答案不够？
   最终答案可能掩盖绕路、错误工具调用、越权、高成本或不安全行为；还需要评估执行轨迹。
3. 什么算一条可用的轨迹记录？
   至少包含步骤顺序、模型/工具调用、参数摘要、结果、错误、耗时与 Token 等关键信息。
4. 确定性测试能替代真实模型评测吗？
   不能。它保证契约与回归稳定；真实模型行为仍需评测集与人工验证。

## 参考来源

本章内容为基于 OpenAI / Anthropic 官方资料的整理与改写；如与官方最新文档不一致，以官方为准。

- [OpenAI Agents SDK — Tracing](https://openai.github.io/openai-agents-python/tracing/)
- [OpenAI Agents SDK — Testing](https://openai.github.io/openai-agents-python/testing/)
- [OpenAI Agents SDK — Usage](https://openai.github.io/openai-agents-python/usage/)
- [OpenAI — Evals guide](https://developers.openai.com/api/docs/guides/evals)
- [Anthropic — Define success and build evaluations](https://platform.claude.com/docs/en/test-and-evaluate/develop-tests)
- [Anthropic — Writing effective tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents)
