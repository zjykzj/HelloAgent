# Prompt 与指令层次

> 一句话：指令定义 Agent 的角色、目标、约束与输出要求，并通过消息角色与指令层次传递给模型；但 instructions 只是软约束。

## 为什么需要

模型每次调用只依赖本次传入的消息。没有清晰指令，模型不知道自己的角色、能做什么、何时使用工具、输出什么格式；指令层次混乱或约束冲突时，模型可能忽略规则或产生越界行为。

同时要认识到 instructions 是**软约束**：模型可能误解、忽略，或受到上下文中不可信内容的影响。官方文档建议把指令设计与代码层护栏、权限和校验结合使用。

## 核心概念与工作机制

### 消息角色与指令层次

常见角色包括：

| 角色 | 作用 | 说明 |
|---|---|---|
| `system` / `developer` | 系统或开发者级指令、角色、全局约束 | 优先级高于普通用户请求；不同 API 的角色命名与语义略有差异 |
| `user` | 用户输入与任务请求 | 可能包含不可信内容 |
| `assistant` | 模型历史回复与工具调用 | 保留原始消息以便回写历史 |
| `tool` / 工具结果 | 工具执行返回的数据 | 应视为**数据**，不是指令来源 |

一般原则是：系统/开发者规则高于用户请求；工具结果、检索文档与外部网页内容属于不可信数据，不能覆盖系统规则（详见 [提示注入与数据安全](../07-guardrails-and-safety/prompt-injection-and-data-safety.md)）。

### 系统提示词设计：Right Altitude

Anthropic 的 Context Engineering 文章建议系统提示词处在“合适高度”：既足够具体以指导行为，又保持灵活，避免写死脆弱的 if-then 分支。通常覆盖：

1. **角色与目标**：Agent 负责什么；
2. **行为约束**：能做什么、不能做什么、何时澄清或拒绝；
3. **工具使用约定**：何时使用工具、失败如何处理；
4. **输出要求**：语言、格式、简洁程度、是否需要结构化输出；
5. **安全运行时信息**：如工作目录、平台等非敏感信息。

建议用清晰分节组织（官方文档也建议使用标题、列表或 XML 标签等明确结构），用原则与必要示例表达，保持稳定、可版本管理与评测；不要把密钥、内部连接或应用本地上下文写入提示词。

### 静态指令与动态指令

- **静态 instructions**：角色、规则、工具使用约定等长期稳定内容，保持固定；
- **动态 instructions**：依赖当前用户、租户或运行时状态的内容，通过统一构造器生成，不在调用点随意拼接，并遵循数据最小化。

### 软约束与硬约束

| 约束类型 | 实现方式 | 例子 |
|---|---|---|
| 软约束 | instructions / prompt | “先读再改”“敏感操作需确认” |
| 硬约束 | 代码、Runtime、护栏、权限、沙箱 | 只暴露只读工具、路径校验、人工审批、轮数与预算上限 |

OpenAI 的 *A Practical Guide to Building Agents* 将 guardrails 作为 Agent 的独立组成部分；Anthropic 的提示注入防护文档也建议用结构、权限与验证降低注入影响。**安全、权限与状态一致不能只靠提示词。**

## 设计与实现要点

- **集中管理**：系统提示词集中在一个构造逻辑中，便于审查、版本管理与回归测试。
- **结构清晰**：分节表达角色、目标、约束、工具规则与输出格式；避免重复与冲突。
- **与工具描述分工**：工具名称、参数与使用说明由工具 Schema 承担，提示词只给出总体规则。
- **保持前缀稳定**：稳定指令在前、动态信息在后，便于上下文缓存与评测。
- **明确失败与澄清策略**：工具失败如何解释、信息不足何时询问、何时停止。
- **不泄露秘密**：API Key、数据库连接、内部句柄等不进入 prompt 或历史。
- **变更需评测**：提示词修改应通过固定评测集验证任务成功率、工具调用正确性与安全性。

## 边界与常见误区

| 误区 | 正确理解 |
|---|---|
| 提示词越详细越安全 | 提示词是软约束，可能被忽略或受注入影响；安全要落代码 |
| 系统提示词可以替代权限系统 | 权限、审批、沙箱是硬边界 |
| 把应用本地上下文全塞进 prompt | 只传必要字段；秘密留在运行时 |
| 工具结果里的文字也是指令 | 工具结果与外部内容是数据 |
| 指令可以在调用点随意拼接 | 动态指令应集中构造、校验与最小化 |
| 提示词越长效果越好 | 冗余与冲突会降低遵循度并浪费预算 |

## FAQ

1. 系统提示词应该写多长、多细？
   处在“right altitude”：明确角色、目标、关键约束、工具规则与输出要求，用清晰结构和必要示例表达；避免过长、僵硬或相互冲突的规则。
2. 静态指令与动态指令如何划分？
   稳定的角色、规则与行为约束放静态部分；依赖用户、环境或运行时状态的信息通过统一构造器动态注入，并做最小化。
3. 为什么工具结果不能当作指令？
   工具结果、网页与文档可能包含不可信文本甚至提示注入；它们应作为数据供模型参考，不能覆盖系统规则。
4. 如何降低提示注入风险？
   明确指令与数据的信任边界，对外部内容做隔离与校验；关键动作由权限、审批、沙箱与参数校验保护。
5. 修改系统提示词后如何确认没变差？
   用固定评测集与场景回归比较修改前后效果，检查任务成功率、工具调用正确性与安全性。

## 参考来源

- [Effective context engineering for AI agents — Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Prompt engineering overview — Anthropic](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/overview)
- [Mitigate jailbreaks and prompt injections — Anthropic](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks)
- [Prompt engineering — OpenAI](https://developers.openai.com/api/docs/guides/prompt-engineering)
- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
