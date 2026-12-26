# Architecture：定位、原则与决策记录

> **Version:** v3.0 | **Last Updated:** 2026-12-26

## 1. 目的与边界

本文档记录 HelloAgent v2.0 的**架构原理与关键决策（Why）**，回答“为什么这样分层、为什么做这些取舍”。

| 内容 | 权威位置 |
|---|---|
| 跨层契约（WHAT：工具契约、审批契约、Agent facade） | `specs/interfaces/` |
| 模块契约与依赖方向（HOW） | `specs/modules/` |
| 内置工具行为约定 | `specs/modules/spec_builtin_tools.md` |
| 课程与验收场景 | `docs/02-workspace-agent/`（验收见 `docs/02-workspace-agent/09-assembly-and-testing.md`） |

本文档不重复定义上述内容，只记录其背后的动机与权衡。

## 2. 项目定位

**HelloAgent：按《构建 Agent》课程主题 02 实现的工作区 Agent，用 Python 从零实现。**

v2.0 在 v1.0 最小 Agent 的循环之上增加受控的本地文件操作：

- LLM 通过 Function Calling 请求应用层工具；
- 程序在固定工作区内提供只读文件工具与写入文件工具，读取类操作直接执行，写入类操作执行前必须由使用者逐次确认；
- 工作区路径边界由文件工具强制校验，确认不能绕过边界；拒绝执行作为失败工具结果回传模型；
- CLI 提供终端交互、工作区启动信息与确认提示；
- 状态只保存在当前进程的内存历史中，不依赖持久化。

v2.0 保留纯计算工具 `count_words`；不包含系统命令执行（`run_command`）、网络访问、文件删除、权限确认之外的复杂授权策略、流式输出、会话持久化与多 Agent。

## 3. 架构原则

1. **应用层完全无感知**：工具是 Python 函数 + 元数据，不知道 LLM 的存在；文件工具接收启动时注入的工作区根目录，可独立单测、独立调用。
2. **编排层不认识具体工具实现**：只认识工具契约（名字、描述、参数 JSON Schema、确认要求标记），新增工具编排层零改动。
3. **契约就是对外接口**：每个工具以统一契约暴露，网关只认契约。
4. **工具结果统一**：执行结果统一用 `ToolResult` 表示，失败也是正常返回值；超长结果由网关统一截断并标记；错误消息交给 LLM 解释，不抛异常打断对话。
5. **安全边界由代码强制**：路径边界、确认要求与默认拒绝都由程序执行，不依赖系统指令中给模型的文字要求。
6. **确认可替换、可测试**：确认器通过接口注入，终端提示只是其中一种实现，测试可替换为假确认器。
7. **单向依赖**：CLI 依赖核心与审批接口，核心依赖工具网关与审批接口，网关依赖工具契约；禁止反向依赖。

## 4. 分层与依赖方向

| 层 | 职责 | 实现 | 契约 |
|---|---|---|---|
| 交互层（CLI） | 解析工作区参数、读取输入、展示确认提示、调用 Agent、打印回复与错误 | `helloagent/cli/` | `modules/spec_cli.md`、`interfaces/spec_agent_facade.md`、`interfaces/spec_approval_contract.md` |
| 任务编排层 | 配置、消息历史、Agent 循环、确认步骤、LLM 访问、护栏与回滚、启动装配 | `helloagent/` | `interfaces/spec_agent_facade.md`、`modules/spec_agent_loop.md`、`modules/spec_approval.md`、`modules/spec_startup.md`、`modules/spec_llm.md`、`modules/spec_config.md` |
| 权限与审批 | 确认请求、确认结果、确认器接口、默认拒绝 | `helloagent/approval.py` | `interfaces/spec_approval_contract.md`、`modules/spec_approval.md` |
| 工具网关层 | 工具注册、Schema 汇总、确认要求查询、按名调度、结果截断 | `tools/registry.py`、`tools/__init__.py` | `interfaces/spec_tool_contract.md` |
| 应用层 | 工作区文件工具、路径边界校验、纯计算工具 | `tools/workspace_tools.py`、`tools/paths.py`、`tools/count_words.py` | `interfaces/spec_tool_contract.md`、`modules/spec_builtin_tools.md` |

依赖方向单一事实源见 [`modules/index.md`](modules/index.md)：

```text
helloagent/cli/ → helloagent/（含 approval / startup）→ tools/__init__.py（网关）→ 各工具文件
```

关键约束：

- CLI 与 core 分离，核心不依赖任何前端；
- 网关是编排层与应用层之间**唯一的耦合点**；
- 编排层不 import 具体工具文件（启动装配通过 `tools` 包公开的注册接口注册工作区工具）；
- 工具文件不 import 编排层，`tools/` 零框架依赖；
- 权限与审批不依赖终端、模型客户端或工具实现；
- 文件工具不接受模型传入的工作区根目录。

## 5. 关键设计决策

| 决策项 | 结论 | 理由 |
|---|---|---|
| 参考行为 | 《构建 Agent》主题 02 工作区 Agent | 与课程文档的 6 单元划分、能力边界和验收场景保持一致 |
| LLM 服务商 | DeepSeek | OpenAI 兼容协议，便于用 `openai` SDK 封装 |
| SDK | `openai` SDK | 支持 Function Calling；封装在 `helloagent/llm.py`，换 SDK 只改此模块 |
| LLM 调用方式 | 非流式 | v2.0 一次调用返回完整文本或工具调用，降低循环与 CLI 复杂度 |
| 工具集 | 工作区文件工具 + `count_words` | 真实文件操作需要受控边界；保留纯计算工具保证 v1.0 行为兼容 |
| 工作区边界 | 固定工作区根目录 + 应用层路径校验 | 每次访问前解析真实路径并检查包含关系；不是操作系统级沙箱 |
| 确认策略 | 写入工具逐次确认，默认拒绝 | 无确认器、EOF、中断、异常或回答不明确时拒绝；不做会话级授权 |
| 状态范围 | 进程内消息历史 | v2.0 不持久化会话，重启即清空 |
| 配置方案 | `.env` + 环境变量 + 可选 `--workspace` | Key 不入库；显式工作区 > 环境变量 > 默认当前目录；配置集中在 `helloagent/config.py` |
| 工具注册方式 | 纯计算工具导入即注册；工作区文件工具启动时按根目录注册 | 文件工具需要绑定工作区根目录，不能无条件全局注册 |
| 文档与契约分层 | `docs/` 课程与验收；`specs/` 契约与决策 | 单一事实源，课程文档与代码契约互不重复定义 |
| 契约变更流程 | SDD：先更新 spec，再实现，最后做一致性核对 | 契约是目标状态，代码向契约看齐 |

## 6. 错误处理原则

- **配置错误**：`load_settings()` 抛出 `ConfigError`，CLI 打印可读提示并退出（退出码 1）。
- **模型/网络错误**：`LLMClient` 包装为 `LLMError`；编排层回滚本轮新增历史后上抛，CLI 打印错误并继续。
- **工具业务错误**：工具返回失败 `ToolResult`，由编排层回传给模型解释；路径越界、文件不存在、替换失败均属此类。
- **使用者拒绝执行**：不执行工具，由 Agent 核心生成 `ToolResult.failure("用户拒绝执行")`，使用原调用 ID 写回历史，循环继续，不回滚。
- **参数/未知工具错误**：工具网关统一返回失败 `ToolResult`，不向编排层抛异常。
- **超长工具结果**：工具网关截断并标记 `truncated=True`，编排层序列化时保留截断说明。
- **超轮数护栏**：Agent 循环超过 `max_rounds` 时抛出 `AgentError`，保留已配对的调用与结果历史。
- **非法输入**：消息不是字符串或无法进行 UTF-8 编码时，在修改历史前抛出 `ValueError`。
- **确认失败**：无确认器、输入结束、中断、确认器异常或无效决定均按拒绝处理（默认拒绝），不触发系统级异常。
