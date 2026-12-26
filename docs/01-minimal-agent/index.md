# 01 最小 Agent 实现

> 一句话：从零做出一个能在终端里连续提问、需要时使用简单工具给出回答的最小 Agent。

## 解决什么问题

普通的对话程序通常只做一件事：把问题发给模型，把模型的一句话返回给你。Agent 多了一步：模型可以在回答前请求执行一个预先提供的小工具，程序执行后把结果交回模型，模型再继续思考并给出最终回答。

本主题不做一个完整的产品，只把这一步最核心的差别做出来，并让你看清楚它由哪些部分组成、一次提问是怎样完成的。

## 学完你能做什么

- 在终端里启动一个小 Agent，连续提问；
- 看到它直接回答，或在需要时使用一个小工具完成计算后回答；
- 在工具出错或模型请求失败时看到提示，并继续对话；
- 说清这个最小 Agent 由哪 5 个部分组成，以及它们如何协作；
- 用自动化测试验证它的主要行为与出错情况。

## 本主题怎么读

建议按顺序阅读：

1. [术语表](00-glossary.md)：了解本主题涉及的中英文术语，阅读时按需查阅；
2. [能力与边界](01-capabilities.md)：先看使用者能获得什么体验、这一版不提供什么；
3. [架构与单元](02-architecture.md)：再看开发者如何把这些体验拆成 5 个部分；
4. 单元原理（共 5 篇）：逐个理解每个部分为什么存在、怎么工作、如何实现；
5. [组装、测试与边界](08-assembly-and-testing.md)：最后把 5 个部分装起来，用测试验证。

## 内容地图

| 篇章 | 文档 | 这一篇讲什么 |
|---|---|---|
| 导读 | [术语表](00-glossary.md) | 按后续各篇组织的中英文术语与简称 |
| 第一篇 | [能力与边界](01-capabilities.md) | 使用者视角：典型流程、示例、能做什么、使用上的限制 |
| 第一篇 | [架构与单元](02-architecture.md) | 开发者视角：5 个单元、职责边界、依赖方向、一次请求的数据流 |
| 第二篇 | [单元一：模型客户端](03-model-client.md) | 怎样把消息发给模型，并解析模型返回的文字或工具调用请求 |
| 第二篇 | [单元二：工具契约与网关](04-tools-and-gateway.md) | 怎样描述工具、登记工具、按名称执行工具并统一失败结果 |
| 第二篇 | [单元三：Agent 核心](05-agent-core.md) | 怎样维护对话历史，反复调用模型与工具，直到可以回答 |
| 第二篇 | [单元四：配置与启动装配](06-config-and-startup.md) | 怎样读取配置、检查必填项、创建并连接各单元 |
| 第二篇 | [单元五：交互入口](07-interactive-entry.md) | 怎样读取输入、展示回复与错误、处理退出 |
| 第三篇 | [组装、测试与边界](08-assembly-and-testing.md) | 实现顺序、测试场景、验收清单与本主题边界 |

## 你需要的前置知识

- 会基础编程即可；
- 不需要提前了解 Agent 工程术语，也不需要知道后续主题会讲哪些概念；
- 本主题用到的名词集中在[术语表](00-glossary.md)，正文首次出现时也会结合上下文简要说明。

## 本主题的范围

这一主题只实现：

- 一个终端对话程序，在本次运行期间记住对话内容；
- 一个简单的文字统计工具，不读写文件、不执行系统命令、不访问网络；
- 出错时给出提示并允许继续，不会在同一个问题上无限尝试；
- 退出后不保留本次对话，下次启动重新开始。

更多能力会在后续主题中逐步加入；那些主题会在引入新能力前先解释所需的概念。

## 参考来源

- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [OpenAI Agents SDK — Quickstart](https://openai.github.io/openai-agents-python/quickstart/)
- [Agent SDK overview — Anthropic](https://code.claude.com/docs/en/agent-sdk/overview)
