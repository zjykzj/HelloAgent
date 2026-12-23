# 环境形态与边界

> 一句话：执行环境既有本地工作目录、托管工具、客户端工具，也有容器/沙箱与云环境；先分清工具在哪里执行，才能判断可触达范围与隔离需求。

## 为什么需要

同样是“调用工具”，执行位置不同，风险与能力就不同：

- 应用进程内的函数工具可以直接访问运行时的文件与网络；
- 平台托管工具（如 code interpreter、computer use）在提供方环境中执行；
- 客户端工具（如 Bash、文本编辑器、computer use）由应用在用户环境中执行；
- 容器、沙箱或云环境可以限制文件、网络与资源，但也引入生命周期与运维复杂度。

先明确环境形态，再决定权限、隔离与数据边界。

## 核心概念与工作机制

### 常见环境形态

| 形态 | 说明 | 特点 |
|---|---|---|
| 无独立环境 | 只通过应用函数或远程工具工作 | 最简单；没有本地文件/命令能力 |
| 本地工作目录 / 应用进程 | 工具在当前机器、当前目录或应用进程内执行 | 集成方便、隔离最小 |
| 托管工具 | 由模型平台执行的工具，如 code interpreter、computer use | 使用简单；数据与执行边界在平台侧 |
| 客户端工具 | 由应用实现的工具，如 Bash、文本编辑器、computer use | 应用掌控执行环境；需自行限制权限与资源 |
| 容器 / 沙箱 / 云环境 | 独立文件系统、进程、网络与资源限制的环境 | 隔离与可复现性好；需要生命周期管理 |
| 远程 / MCP 工具 | 通过协议或网络调用的外部服务 | 能力边界清晰；需关注信任与数据外传 |

Anthropic 的工具文档区分服务端工具与客户端工具：服务端工具由平台执行，客户端工具（如 Bash、文本编辑器、computer use、memory）由应用在自身环境中执行。OpenAI 的托管工具（code interpreter、computer use 等）由平台执行，函数工具由应用执行。

### Session、Environment 与 Sandbox

| 资源 | 保存/管理什么 | 生命周期 |
|---|---|---|
| Session / 会话 | 对话历史、运行状态、结果 | 跨多个回合持久 |
| Environment / 环境 | 文件、进程、依赖、产物 | 随任务创建、复用、回收 |
| Sandbox / 沙箱 | 执行隔离边界与资源限制 | 可随环境或会话创建、销毁 |

不要把“会话状态”与“环境文件”混为一谈：恢复会话不代表环境中的文件还在，反之亦然；清理时要分别处理。

### Claude Code 的环境选择

Claude Code 文档提供多种隔离选择，包括内置的沙箱化 Bash 工具、sandbox runtime、dev containers、Docker 与虚拟机；也支持云环境与自托管环境。选择依据是威胁模型与隔离需求，而不是越重越好。

## 设计与实现要点

- 先按任务需求选择最小够用的环境：只读文件任务不必引入完整沙箱；
- 明确每个工具的**执行位置**（应用进程、平台、容器、远程服务），并在契约中保持可替换；
- 环境暴露的资源遵循最小权限：只挂载/允许必要的目录、网络与凭据；
- 会话、环境与沙箱生命周期分开管理，任务结束清理临时资源；
- 托管/远程工具注意数据外传边界，只发送完成动作必需的字段。

## 边界与常见误区

- **把会话恢复当成环境恢复**：会话历史可恢复，不代表文件与进程仍在；
- **以为本地执行就是安全的**：本地工具同样可能读写敏感文件或访问网络；
- **把托管工具当作无风险**：仍需关注数据边界、权限与平台限制；
- **一开始就上重型沙箱**：在明确需求前增加复杂度；先限定路径与只读能力，再按需隔离。

## FAQ

1. 本地工作目录和沙箱环境有什么区别？
   本地工作目录直接在机器上执行，隔离最小；沙箱通过文件系统、网络与资源限制缩小破坏范围。
2. 托管工具在谁的环境中执行？
   在模型平台侧执行，例如 code interpreter 与 computer use；你的应用仍需决定传入什么数据与允许什么动作。
3. 客户端工具和服务端工具有什么区别？
   客户端工具由应用在自身环境中执行（如 Bash、文本编辑器）；服务端工具由平台执行。前者需要应用自行落实权限与隔离。
4. 虚拟工具环境是什么？
   用应用函数模拟文件或命令能力的环境；没有真实沙箱，但可以精确控制暴露的能力面。
5. 如何选择环境形态？
   看任务需要的文件/命令/网络能力、数据敏感度与隔离要求；选择能满足需求的最简单形态。

## 参考来源

- [Tool use with Claude — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- [Bash tool — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/bash-tool)
- [Code execution tool — Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/code-execution-tool)
- [Choose a sandbox environment — Claude Code Docs](https://code.claude.com/docs/en/sandbox-environments)
- [Tools — OpenAI API](https://developers.openai.com/api/docs/guides/tools)
- [Code interpreter — OpenAI](https://developers.openai.com/api/docs/guides/tools-code-interpreter)
