# 07 护栏与安全

> 一句话：护栏与安全用代码和 Runtime 的硬边界约束模型、工具与数据行为，降低越权、泄密和失控副作用的风险。

## 本章定位

本章对应核心单元 **护栏与安全（Guardrails & Safety）**。

模型只负责提出动作建议，提示词只是软约束；真正决定“什么可以做、什么必须拒绝、什么需要人工确认”的，是 Runtime 中的护栏、权限、审批、预算限制与隔离边界。

本章覆盖三类问题：

- 护栏与策略：输入/输出校验、工具风险分级、轮数/预算/超时限制；
- 权限、审批与人工介入（HITL）：谁能做什么、何时需要确认、如何暂停与恢复；
- 提示注入与数据安全：不可信内容如何影响模型，以及如何隔离秘密与敏感数据。

## 核心问题

1. 为什么提示词不足以构成安全边界？哪些约束必须落到代码里？
2. 护栏（Guardrails）有哪些类型？分别在什么位置拦截风险？
3. 工具如何按风险分级？权限、审批与沙箱各自解决什么问题？
4. 人工审批为什么是暂停而不是新回合？审批状态如何保存与恢复？
5. 直接/间接提示注入如何发生，如何用分层防御降低风险？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [护栏、策略与风险分级](guardrails-and-policies.md) | 输入/输出/工具护栏、tripwire、工具风险分级、轮数/预算/超时限制、fail-safe |
| [权限、审批与人工介入](permissions-approvals-hitl.md) | 权限模式与最小权限、人工审批生命周期、暂停与恢复同一运行、HITL、hooks 与审计 |
| [提示注入与数据安全](prompt-injection-and-data-safety.md) | 直接/间接提示注入、不可信内容、指令与数据分离、数据外泄与秘密隔离、数据最小化 |

## 与相邻单元的关系

- **与工具与动作（03）**：工具提供动作能力；本章决定动作是否允许、是否需要审批、参数与结果是否合法；
- **与执行环境（05）**：沙箱提供隔离与资源限制，但不能替代权限与审批策略；
- **与编排与运行时（04）**：轮数、预算、超时与停止条件在循环中执行；
- **与观测与评测（08）**：拦截、审批与失败事件需要记录、审计与评测。

## 最小实现映射

一个最小 Agent 至少需要：

- 明确工具是只读还是副作用，并对高风险操作设置限制或审批；
- 在工具网关统一做参数校验、未知工具兜底与失败返回；
- 设置最大轮数、预算或超时护栏，防止循环失控；
- 不把密钥、内部连接信息放入系统提示词或消息历史；
- 对输入与输出做基础校验，并记录关键决策与错误。

## FAQ

1. 提示词能保证 Agent 安全吗？
   不能。模型可能误解指令、产生幻觉或被提示注入影响；权限、参数校验、审批、预算与沙箱必须由代码强制执行。
2. 护栏和权限有什么区别？
   护栏自动校验输入、输出或工具行为并拦截风险；权限决定某个动作是否被允许，以及是否需要人工审批。
3. 沙箱能替代人工审批吗？
   不能。沙箱限制执行范围和资源，但高风险操作、数据共享与不可逆动作仍需要权限策略或人工确认。
4. 为什么审批暂停不是新回合？
   审批是对同一运行的主动暂停；保存可恢复状态并在决策后恢复同一运行，才能保持轮次与历史连续。

## 参考来源

本章内容为基于 OpenAI / Anthropic 官方资料的整理与改写；如与官方最新文档不一致，以官方为准。

- [OpenAI — A Practical Guide to Building Agents (PDF)](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [OpenAI Agents SDK — Guardrails](https://openai.github.io/openai-agents-python/guardrails/)
- [OpenAI — Safety best practices](https://developers.openai.com/api/docs/guides/safety-best-practices)
- [Anthropic — Mitigate jailbreaks and prompt injections](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks)
- [Anthropic — Claude Code sandboxing](https://www.anthropic.com/research/claude-code-sandboxing)
- [Anthropic — Claude Code permissions](https://code.claude.com/docs/en/permissions)
