# 05 执行环境

> 一句话：执行环境是 Agent 执行命令、读写文件、访问网络和运行代码的地方；它决定动作在何处发生、能触达什么资源，以及隔离与生命周期的边界。

## 本章定位

本章对应核心单元 **执行环境（Execution Environment）**。

工具与动作定义了“能调用什么”（[03 工具与动作](../03-tools-and-actions/index.md)），执行环境则决定“动作实际在哪里发生”：

- 工具在应用进程内执行，还是在本地环境、容器/沙箱或远程环境中执行；
- 环境暴露哪些文件系统、网络、进程与资源；
- 会话、环境与沙箱如何区分，何时创建、复用与清理；
- 沙箱提供何种隔离边界，以及它和权限、审批、预算如何配合。

本章内容为基于 OpenAI / Anthropic 官方资料的整理与改写；如与官方最新文档不一致，以官方为准。

## 核心问题

1. Agent 什么时候需要独立执行环境？常见形态有哪些？
2. 代码执行、computer use、Bash、文本编辑器等工具分别在何处执行？
3. 沙箱通过哪些边界缩小破坏范围？为什么沙箱不等于自动安全？
4. Session、Environment 与 Sandbox 的生命周期有什么区别？
5. 权限策略、预算与执行环境如何配合？

## 内容地图

| 文档 | 关注点 |
|---|---|
| [环境形态与边界](environment-forms.md) | 本地工作目录、托管工具、客户端工具、容器/沙箱与云环境；Session / Environment / Sandbox 的区别 |
| [沙箱与隔离](sandboxing-and-isolation.md) | 文件系统与网络隔离、资源限制、权限与审批配合、生命周期与清理 |
| [工具执行与环境](tool-execution-and-environment.md) | 工具在应用进程、托管平台还是隔离环境中执行；远程/MCP 工具；数据最小化与失败处理 |

## 与相邻单元的关系

- **03 工具与动作**：定义工具契约与调用协议；执行环境提供动作实际发生的场所。
- **04 编排与运行时**：运行时决定何时、以什么参数调用工具；执行环境负责承载执行并返回结果。
- **07 护栏与安全**：执行环境提供隔离机制；安全策略决定权限、审批与禁止行为，二者互补。
- **06 状态与记忆**：会话状态与环境中的文件、进程是不同资源，生命周期独立管理。

## 最小实现映射

最小 Agent 通常不需要完整沙箱，但需要明确：

- 工具在当前工作目录还是应用进程内执行，可触达范围是什么；
- 文件读写与搜索限制在允许的路径内，避免越界；
- 工具错误与失败结果可回传，而不是让进程崩溃；
- 为后续接入沙箱或远程环境保留清晰边界：工具契约不绑定具体执行位置。

## FAQ

1. 为什么执行环境单独成为一个核心单元？
   因为模型与工具契约只说明“能做什么”，真正可触达的文件、进程、网络与隔离边界由执行环境决定。
2. Session、Environment、Sandbox 有什么区别？
   会话保存对话与状态；环境保存文件、进程与产物；沙箱是隔离与资源限制边界。三者生命周期相互独立。
3. 沙箱能替代权限审批吗？
   不能。沙箱限制破坏范围，但权限策略、人工审批、数据边界仍需单独设计。
4. 最小 Agent 需要沙箱吗？
   若工具只读且限制在工作目录内，可以先不做完整沙箱；一旦引入副作用工具或代码执行，就应评估隔离与权限边界。
5. 托管工具和本地工具有什么区别？
   托管工具由模型平台执行，本地/客户端工具由应用或运行环境执行；数据边界、权限与失败处理方式不同。

## 参考来源

- [Code execution tool — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/code-execution-tool)
- [Computer use tool — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool)
- [Making Claude Code safer with sandboxing — Anthropic](https://www.anthropic.com/research/claude-code-sandboxing)
- [Sandboxing overview — Claude Code Docs](https://code.claude.com/docs/en/sandboxing)
- [Code interpreter — OpenAI](https://developers.openai.com/api/docs/guides/tools-code-interpreter)
- [Computer use — OpenAI](https://developers.openai.com/api/docs/guides/tools-computer-use)
