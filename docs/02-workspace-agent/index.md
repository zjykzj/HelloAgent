# 02 工作区 Agent 实现

> 从零做出一个能在指定工作区里读写文件、执行修改前向你确认的本地 Agent。

## 解决什么问题

普通的对话程序只能根据已有信息回答；上一主题的最小 Agent 已经能调用程序内置的小工具，但还不能查看或修改你的文件。

这一主题再推进一步：你把一个目录交给它作为**工作区**，它就能查看、读取、搜索工作区里的文件，并在你要求时创建或修改文件。由于修改文件会改变实际内容，程序在每次修改前都会说明要做什么，等待你确认；一旦路径超出工作区，或者你拒绝了这次操作，文件都不会被改动。

本主题仍然不做一个完整的产品，只把“让 Agent 真正操作本地文件”所需的核心能力和安全边界讲清楚：它由哪些部分组成、一次请求如何完成、为什么每一步都要留下可验证的边界。

## 学完你能做什么

- 启动时指定一个目录作为工作区，让 Agent 只在这个目录内活动；
- 让 Agent 列出文件、读取内容、搜索文本，并在需要时继续追问；
- 让 Agent 创建、覆盖或修改文件，并在确认提示出现时允许或拒绝；
- 在拒绝执行或路径越界后，确认文件保持原样，程序不会崩溃，对话还能继续；
- 说清工作区 Agent 为什么在修改文件前需要先征得确认，以及 6 个部分如何协作；
- 用自动化测试验证正常操作、拒绝执行、路径越界与出错恢复。

## 本主题怎么读

建议按顺序阅读：

1. [术语表](00-glossary.md)：了解本主题新增与重点使用的中英文术语，阅读时按需查阅；
2. [能力与边界](01-capabilities.md)：先看使用者能获得什么体验、这一版不提供什么；
3. [架构与单元](02-architecture.md)：再看开发者如何把这些体验拆成 6 个部分；
4. 单元原理（共 6 个单元）：逐个理解每个部分为什么存在、怎么工作、如何实现；
5. [组装、测试与边界](09-assembly-and-testing.md)：最后把 6 个部分装起来，用测试验证。

## 内容地图

| 文档 | 主要内容 |
|---|---|
| [术语表](00-glossary.md) | 按后续各文档组织的中英文术语与简称 |
| [能力与边界](01-capabilities.md) | 使用者视角：典型流程、示例、能做什么、使用上的限制 |
| [架构与单元](02-architecture.md) | 开发者视角：6 个单元、职责边界、依赖方向、一次请求的数据流 |
| [单元一：模型客户端](03-model-client.md) | 怎样把消息和文件工具说明发给模型，并解析模型返回的文字或工具调用请求 |
| [单元二：工具契约与网关](04-tools-and-gateway.md) | 怎样描述工具、执行工作区内的文件操作、拒绝越界路径并统一失败结果 |
| [单元三：权限与审批](05-permissions-and-approval.md) | 怎样在修改文件前向使用者确认，以及为什么默认拒绝、怎样避免被绕过 |
| [单元四：Agent 核心](06-agent-core.md) | 怎样在循环中接入确认步骤、维护对话历史、处理拒绝并保持回滚与轮数限制 |
| [单元五：配置与启动装配](07-config-and-startup.md) | 怎样读取工作区设置、检查配置合法性、创建并连接各单元 |
| [单元六：交互入口](08-interactive-entry.md) | 怎样读取输入、展示工作区与确认提示、展示回复与错误、处理退出 |
| [组装、测试与边界](09-assembly-and-testing.md) | 实现顺序、测试场景、验收清单与本主题边界 |

## 你需要的前置知识

- 会基础编程即可；
- 建议先完成主题 01，或至少了解最小 Agent 的基本流程：模型根据对话返回文字或工具调用请求，程序执行工具并把结果交回模型；
- 不需要提前了解本主题新增的 Agent 工程术语；新增术语集中在[术语表](00-glossary.md)，正文首次出现时也会结合上下文简要说明；
- 不需要提前了解更后续主题的内容。

## 本主题的范围

这一主题只实现：

- 一个终端对话程序，在本次运行期间记住对话内容；
- 一个由使用者指定的工作区，程序只在这个目录及其子目录内查看、读取、搜索、创建和修改文件；
- 查看、读取和搜索工作区内容时直接执行；创建、覆盖或替换文件前必须向使用者确认；
- 每次修改都要单独确认，没有“本会话以后都允许”的设置；
- 用户拒绝执行，或请求的路径超出工作区时，不修改任何文件，并给出可继续对话的结果；
- 不执行系统命令、不访问网络、不删除文件；
- 退出后不保留本次对话，下次启动重新开始。

更多能力会在后续主题中逐步加入；那些主题会在引入新能力前先解释所需的概念。

## 参考来源

- [A Practical Guide to Building Agents — OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- [Building Effective Agents — Anthropic](https://www.anthropic.com/research/building-effective-agents)
- [Function calling — OpenAI](https://developers.openai.com/api/docs/guides/function-calling)
- [Tool use with Claude — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- [Writing effective tools for agents — Anthropic](https://www.anthropic.com/engineering/writing-tools-for-agents)
- [Agent SDK overview — Anthropic](https://code.claude.com/docs/en/agent-sdk/overview)
