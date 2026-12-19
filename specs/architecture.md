# Architecture:定位、原则与决策记录

> **Version:** v1.0 | **Last Updated:** 2026-12-19

## 1. 目的与边界

本文档记录 HelloAgent 的**架构原理与关键决策（Why）**,回答"为什么这样分层、为什么做这些取舍"。

| 内容 | 权威位置 |
|---|---|
| 跨层契约（WHAT：工具契约、Agent facade） | `specs/interfaces/` |
| 模块契约与依赖方向（HOW） | `specs/modules/` |
| 验收场景 | `contracts/scenarios.md` |
| 版本规划与当前进度 | `docs/project/roadmap.md` |
| 学习与使用文档 | `docs/` |

本文档不重复定义上述内容,只记录其背后的动机与权衡。

## 2. 项目定位

**定位**:Agent 作为**任务编排层**,通过 Function Calling 调用**应用层**的算法实现,
用户以自然语言多轮对话的方式驱动算法解决问题。

**当前阶段**:应用层以加减乘除四个函数作为契约教学样例,用于演示与学习 Agent 的工具调用机制。

**双轨路线**:

- 阶段一(`scratch/`):从零手写,零框架依赖,理解 Agent 的每个组成部分;
- 阶段二(`framework/`):用 Pi Agent 替换编排层,通过同一批验收契约,验证"架构对了,框架可换"。

## 3. 五条架构原则

1. **应用层完全无感知**:算法是纯 Python 函数 + 元数据,不知道 LLM 的存在;
   可独立单测、独立发布、被非 Agent 程序直接调用。
2. **编排层不认识具体算法**:只认识工具契约(名字、描述、参数 JSON Schema),不认识实现;
   新增算法编排层零改动。
3. **契约就是对外接口**:每个工具以统一契约暴露,网关只认契约。
4. **工具结果统一**:执行结果统一用 `ToolResult` 表示,失败也是正常返回值;
   错误消息交给 LLM 组织解释,而不是抛异常打断对话。
5. **框架是可替换件**:换框架 = 整层替换编排层 + 一条网关适配桥;
   适配只做在网关级(一次),不做在工具级(N 次)。验收标准见 §6。

## 4. 分层与依赖方向

| 层 | 职责 | 当前实现 | 契约 |
|---|---|---|---|
| 交互层 | 接收用户输入、展示回复,不含业务逻辑 | `scratch/cli/` | `interfaces/spec_agent_facade.md` |
| 任务编排层 | 维护会话历史、驱动 Agent 循环、封装 LLM 访问 | `scratch/core/` | `interfaces/spec_agent_facade.md`、`modules/spec_agent_loop.md`、`modules/spec_llm.md` |
| 工具网关层 | 工具注册、schema 汇总、按名调度 | `tools/registry.py`、`tools/__init__.py` | `interfaces/spec_tool_contract.md` |
| 应用层 | 纯函数算法 + 工具元数据 | `tools/*.py`(加减乘除) | `interfaces/spec_tool_contract.md` |

依赖方向单一事实源见 [`modules/index.md`](modules/index.md):
`scratch/cli/ → scratch/core/ → tools/__init__.py(网关) → 各工具文件`。

关键约束:

- CLI 与 core 彻底分离,Web 阶段打开时核心零改动;
- 网关是编排层与应用层之间**唯一的耦合点**;
- 编排层不 import 具体算法文件,算法文件不 import 编排层。

## 5. 关键设计决策

### 5.1 基础选型(2026-12-16)

| 决策项 | 结论 | 理由 |
|---|---|---|
| LLM 服务商 | DeepSeek | API 走 OpenAI 兼容协议,生态成熟 |
| SDK | `openai` SDK | 官方推荐方式,内建重试;封装在 `scratch/core/llm.py`,换 SDK 只改此文件 |
| 模型与端点 | `deepseek-flash` / `https://api.deepseek.com` | 新项目使用 v4 系列模型名;可经环境变量覆盖 |
| 思考模式 | 默认关闭 | 保证工具调用以结构化形式输出;可设 `DEEPSEEK_DISABLE_THINKING=0` 打开 |
| 运行环境与依赖管理 | Python 3.12 + pip + `requirements.txt` | 当前环境已就绪,不引入额外工具 |
| 配置方案 | `.env` + `python-dotenv` + 环境变量 | Key 不入库;所有参数可经环境变量覆盖 |
| 工具注册方式 | 显式登记:`tools/__init__.py` 导入即注册 | 工具数量少时显式最透明;增多后再考虑自动发现 |
| 采样参数 | `temperature=0.7`、`max_tokens=2048` | 可经环境变量覆盖 |
| 失败重试 | SDK `max_retries=2`;非瞬时错误回滚本轮历史并返回错误文本 | 重试瞬时错误,不向用户抛异常 |

### 5.2 工程结构(2026-12-17)

| 决策项 | 结论 | 理由 |
|---|---|---|
| 交互层与编排层分离 | `scratch/core/` 前端无关,`scratch/cli/` 仅消费 facade | 决定 Web 阶段能否做到"core 零改动" |
| 双轨目录 | `scratch/` 与 `framework/` 并列,共享 `tools/` 与 `contracts/` | 为"换框架只改编排层"命题提供客观对照 |
| 文档分层 | `docs/` 只负责学习与使用;`specs/` 负责契约、架构与决策;`contracts/` 负责验收 | 单一事实源,避免教学文档随实现细节过时 |
| 契约变更流程 | SDD:先更新 spec,再实现,最后做一致性核对 | 契约是目标状态,代码向契约看齐 |

## 6. 可替换性承诺

"换框架只改编排层"的精确含义:

- 编排层是**整层替换**(框架即编排层),不是小修小补;
- 工具适配做在网关级一次,不做在工具级;
- 框架若要求工具 async / 有状态,回 `tools/` 扩展一次契约,不逐工具改。

客观验收标准(三条同时成立):

1. `tools/` 零改动;
2. `scratch/cli/` 零改动;
3. `contracts/` 同批场景双跑全绿。

契约稳定性承诺见 [`interfaces/spec_agent_facade.md`](interfaces/spec_agent_facade.md) §4 与
[`interfaces/spec_tool_contract.md`](interfaces/spec_tool_contract.md) §6。

## 7. 扩展点(非当前范围)

| 扩展 | 说明 |
|---|---|
| MCP 后端 | 网关增加 MCP 后端适配器,工具服务化;调用语义与本地函数一致 |
| 结构化任务单 | 用户提交 JSON 任务单,Agent 编排执行、进度汇报、结果汇总 |
| 上下文管理 | 历史超长时的裁剪 / 摘要策略(当前全量保留在内存) |
| Web / HTTP API | 交互层替换为 Web 后端 + 浏览器前端,编排层不动 |
| 流式输出 | LLM 回复逐 token 输出;工具调用增量解析 |

版本排期见 [`docs/project/roadmap.md`](../docs/project/roadmap.md)。
