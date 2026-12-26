# Architecture：定位、原则与决策记录

> **Version:** v2.0 | **Last Updated:** 2026-12-26

## 1. 目的与边界

本文档记录 HelloAgent v1.0 的**架构原理与关键决策（Why）**，回答“为什么这样分层、为什么做这些取舍”。

| 内容 | 权威位置 |
|---|---|
| 跨层契约（WHAT：工具契约、Agent facade） | `specs/interfaces/` |
| 模块契约与依赖方向（HOW） | `specs/modules/` |
| 内置工具行为约定 | `specs/modules/spec_builtin_tools.md` |
| 课程与验收场景 | `docs/01-minimal-agent/`（验收见 `docs/01-minimal-agent/08-assembly-and-testing.md`） |

本文档不重复定义上述内容，只记录其背后的动机与权衡。

## 2. 项目定位

**HelloAgent：按《构建 Agent》课程主题 01 实现的最小可运行 Agent，用 Python 从零实现。**

v1.0 是一个完整、独立、可运行的最小 Agent 程序：

- LLM 通过 Function Calling 请求应用层工具；
- 程序执行纯计算工具并把结果回传给模型，模型继续决策直到给出最终回答；
- CLI 提供最基本的交互输入与输出；
- 状态只保存在当前进程的内存历史中，不依赖持久化。

v1.0 内置工具为纯计算工具 `count_words`；不包含文件读写、权限确认、副作用工具、流式输出、会话持久化等功能。

## 3. 架构原则

1. **应用层完全无感知**：工具是纯 Python 函数 + 元数据，不知道 LLM 的存在，可独立单测、独立调用。
2. **编排层不认识具体工具实现**：只认识工具契约（名字、描述、参数 JSON Schema），新增工具编排层零改动。
3. **契约就是对外接口**：每个工具以统一契约暴露，网关只认契约。
4. **工具结果统一**：执行结果统一用 `ToolResult` 表示，失败也是正常返回值；超长结果由网关统一截断并标记；错误消息交给 LLM 解释，不抛异常打断对话。
5. **单向依赖**：CLI 依赖核心，核心依赖工具网关，网关依赖工具契约；禁止反向依赖。

## 4. 分层与依赖方向

| 层 | 职责 | 实现 | 契约 |
|---|---|---|---|
| 交互层（CLI） | 读取用户输入、调用 Agent、打印回复与错误 | `helloagent/cli/` | `modules/spec_cli.md`、`interfaces/spec_agent_facade.md` |
| 任务编排层 | 配置、消息历史、Agent 循环、LLM 访问、护栏与回滚 | `helloagent/` | `interfaces/spec_agent_facade.md`、`modules/spec_agent_loop.md`、`modules/spec_llm.md`、`modules/spec_config.md` |
| 工具网关层 | 工具注册、Schema 汇总、按名调度、结果截断 | `tools/registry.py`、`tools/__init__.py` | `interfaces/spec_tool_contract.md` |
| 应用层 | 纯函数工具 + 工具元数据 | `tools/count_words.py` | `interfaces/spec_tool_contract.md`、`modules/spec_builtin_tools.md` |

依赖方向单一事实源见 [`modules/index.md`](modules/index.md)：

```text
helloagent/cli/ → helloagent/ → tools/__init__.py（网关）→ 各工具文件
```

关键约束：

- CLI 与 core 分离，核心不依赖任何前端；
- 网关是编排层与应用层之间**唯一的耦合点**；
- 编排层不 import 具体工具文件，工具文件不 import 编排层；
- `tools/` 零框架依赖，不 import `helloagent/`。

## 5. 关键设计决策

| 决策项 | 结论 | 理由 |
|---|---|---|
| 参考行为 | 《构建 Agent》主题 01 最小 Agent | 与课程文档的 5 单元划分、能力边界和验收场景保持一致 |
| LLM 服务商 | DeepSeek | OpenAI 兼容协议，便于用 `openai` SDK 封装 |
| SDK | `openai` SDK | 支持 Function Calling；封装在 `helloagent/llm.py`，换 SDK 只改此模块 |
| LLM 调用方式 | 非流式 | v1.0 一次调用返回完整文本或工具调用，降低循环与 CLI 复杂度 |
| 工具集 | `count_words` | 纯计算、确定、无副作用，适合最小主题 |
| 状态范围 | 进程内消息历史 | v1.0 不持久化会话，重启即清空 |
| 配置方案 | `.env` + 环境变量 | Key 不入库；环境变量优先于 `.env`；配置集中在 `helloagent/config.py` |
| 工具注册方式 | 显式登记：`tools/__init__.py` 导入即注册 | 工具数量少时显式最透明 |
| 文档与契约分层 | `docs/` 课程与验收；`specs/` 契约与决策 | 单一事实源，课程文档与代码契约互不重复定义 |
| 契约变更流程 | SDD：先更新 spec，再实现，最后做一致性核对 | 契约是目标状态，代码向契约看齐 |

## 6. 错误处理原则

- **配置错误**：`load_settings()` 抛出 `ConfigError`，CLI 打印可读提示并退出。
- **模型/网络错误**：`LLMClient` 包装为 `LLMError`；编排层回滚本轮新增历史后上抛，CLI 打印错误并继续。
- **工具业务错误**：工具返回失败 `ToolResult`，由编排层回传给模型解释。
- **参数/未知工具错误**：工具网关统一返回失败 `ToolResult`，不向编排层抛异常。
- **超长工具结果**：工具网关截断并标记 `truncated=True`，编排层序列化时保留截断说明。
- **超轮数护栏**：Agent 循环超过 `max_rounds` 时抛出 `AgentError`，保留已配对的调用与结果历史。
- **非法输入**：消息不是字符串或无法进行 UTF-8 编码时，在修改历史前抛出 `ValueError`。
