# Architecture:定位、原则与决策记录

> **Version:** v2.0 | **Last Updated:** 2026-12-19

## 1. 目的与边界

本文档记录 HelloAgent 的**架构原理与关键决策(Why)**,回答"为什么这样分层、为什么做这些取舍"。

| 内容 | 权威位置 |
|---|---|
| 跨层契约(WHAT:工具契约、Agent facade) | `specs/interfaces/` |
| 模块契约与依赖方向(HOW) | `specs/modules/` |
| 内置工具行为约定 | `specs/modules/spec_builtin_tools.md` |
| 验收场景 | `contracts/scenarios.md` |
| 版本规划与当前进度 | `docs/project/roadmap.md` |
| 学习与使用文档 | `docs/` |

本文档不重复定义上述内容,只记录其背后的动机与权衡。

## 2. 项目定位

**HelloAgent:用 Python 从零实现一个迷你 Claude Code CLI,按 Claude Code 的可观察行为逐个复刻基础 Agent 能力。**

核心机制:

- LLM 作为编排层,通过 Function Calling 调用应用层工具;
- 工具从基础 coding 能力出发(文件读取、写入、编辑、命令执行、搜索);
- CLI 提供接近 Claude Code 的基础交互:本地斜杠命令、流式输出、中断、权限确认、会话恢复、上下文压缩。

**不做的事项(入门范围外)**:子代理、hooks、MCP、技能系统、IDE 集成、高级沙箱、plan mode、多 provider 等。
等功能开发完善后,再考虑与其他 Agent 框架的集成,当前不为未实现阶段预留目录或空壳。

## 3. 五条架构原则

1. **应用层完全无感知**:工具是纯 Python 函数 + 元数据,不知道 LLM 的存在;
   可独立单测、独立调用。
2. **编排层不认识具体算法**:只认识工具契约(名字、描述、参数 JSON Schema 与只读标记),不认识实现;
   新增工具编排层零改动。
3. **契约就是对外接口**:每个工具以统一契约暴露,网关只认契约。
4. **工具结果统一**:执行结果统一用 `ToolResult` 表示,失败也是正常返回值;
   错误消息交给 LLM 组织解释,而不是抛异常打断对话。
5. **权限与副作用在编排层把关**:工具声明自己是否只读;是否执行有副作用的工具由编排层/交互层
   根据权限策略决定。权限判断不写进工具内部,保持工具可独立测试。

## 4. 分层与依赖方向

| 层 | 职责 | 当前实现 | 契约 |
|---|---|---|---|
| 交互层(CLI) | 解析参数与斜杠命令、流式渲染、权限确认、会话选择 | `helloagent/cli/` | `modules/spec_cli.md`、`interfaces/spec_agent_facade.md` |
| 任务编排层 | 维护会话历史、驱动 Agent 循环、封装 LLM 访问、权限策略、上下文压缩 | `helloagent/` | `interfaces/spec_agent_facade.md`、`modules/spec_agent_loop.md`、`modules/spec_llm.md` |
| 工具网关层 | 工具注册、schema 汇总、按名调度、只读元数据查询 | `tools/registry.py`、`tools/__init__.py` | `interfaces/spec_tool_contract.md` |
| 应用层 | 纯函数工具 + 工具元数据 | `tools/bash.py`、`read.py`、`write.py`、`edit.py`、`glob.py`、`grep.py` | `interfaces/spec_tool_contract.md`、`modules/spec_builtin_tools.md` |

依赖方向单一事实源见 [`modules/index.md`](modules/index.md):
`helloagent/cli/ → helloagent/ → tools/__init__.py(网关) → 各工具文件`。

关键约束:

- CLI 与 core 彻底分离,核心不依赖任何前端;
- 网关是编排层与应用层之间**唯一的耦合点**;
- 编排层不 import 具体工具文件,工具文件不 import 编排层;
- `tools/` 零框架依赖,不 import `helloagent/`。

## 5. 关键设计决策

| 决策项 | 结论 | 理由 |
|---|---|---|
| 参考实现 | Claude Code CLI | 以可观察行为(命令、工具、权限、会话、流式)为学习与复刻基准;只复刻基础能力 |
| LLM 服务商 | DeepSeek | API 走 OpenAI 兼容协议,便于用 openai SDK 封装 |
| SDK | `openai` SDK | 支持流式与函数调用;封装在 `helloagent/llm.py`,换 SDK 只改此模块 |
| 流式输出 | 默认流式 | 对齐 Claude Code 的逐段输出与中断体验;`LLMClient.complete` 内部消费流 |
| 工具集 | Bash / Read / Write / Edit / Glob / Grep | Claude Code 的基础 coding 工具子集;覆盖读写、命令执行与搜索 |
| 权限模型 | 只读工具自动允许;副作用工具执行前确认 | 简化自 Claude Code 的权限确认,支持"允许一次 / 总是允许 / 拒绝" |
| 会话持久化 | 本地 JSONL(`.helloagent/sessions/<id>.jsonl`) | 便于查看与调试;支持 `--continue` / `--resume` |
| 上下文管理 | token 估算 + `/compact` 摘要压缩 | 复刻基础上下文管理,不做自动复杂策略 |
| 项目记忆 | 读取工作目录的 `CLAUDE.md` 注入系统提示词 | 对齐 Claude Code 的项目约定注入行为,可经环境变量修改文件名 |
| 配置方案 | `.env` + 环境变量 | Key 不入库;所有参数可经环境变量覆盖 |
| 工具注册方式 | 显式登记:`tools/__init__.py` 导入即注册 | 工具数量少时显式最透明 |
| 文档与契约分层 | `docs/` 学习与使用;`specs/` 契约与决策;`contracts/` 验收 | 单一事实源,避免教学文档随实现细节过时 |
| 契约变更流程 | SDD:先更新 spec,再实现,最后做一致性核对 | 契约是目标状态,代码向契约看齐 |

## 6. 错误处理原则

- **模型/网络/配置错误**:LLM 客户端包装为 `LLMError`(带友好的用户提示与调试细节);
  编排层回滚本轮历史后上抛,CLI 展示友好提示。
- **工具业务错误**:工具返回失败 `ToolResult`,由编排层回传模型解释。
- **权限拒绝**:返回失败 `ToolResult` 给模型,不中断会话。
- **用户中断**:`Ctrl+C` 触发 `ChatAborted`,回滚本轮未完成状态,保证历史中没有悬挂 `tool_call`。
- **调试信息**:原始异常详情只在 `--verbose` 下展示。

## 7. 扩展方向(非当前范围)

| 扩展 | 说明 |
|---|---|
| 上下文管理增强 | 自动压缩、精确 token 计数 |
| 更多工具 | 搜索增强、网络请求、代码执行沙箱等 |
| Web / HTTP API | 交互层替换,编排层不动 |
| 其他框架集成 | 等功能成熟后再评估,当前不预留目录或空壳 |
