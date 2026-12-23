# v1.0 最小 Agent 实现

> **本版目标**：实现一个完整、独立、可运行的最小 Agent 命令行程序 ——
> 用户输入进入历史，模型通过 Function Calling 请求只读工具，程序执行并把结果回传，
> 模型继续决策，直到给出最终文本答复。

## 1. 本版目标与验收

| 能力 | 验收方式 |
|---|---|
| 对话闭环 | 用户消息 → 模型回复 → 最终文本返回，历史在进程内保留 |
| 模型调用 | 非流式调用 DeepSeek（OpenAI 兼容协议），解析文本与 `tool_calls` |
| 工具调用 | 工具契约与网关统一调度；支持单步、多步和单响应多调用 |
| 只读工具 | `Read`、`Glob`、`Grep` 可用，错误统一返回失败结果 |
| 护栏 | 单次请求超过最大工具调用轮数（默认 10）抛出 `AgentError` |
| 错误隔离 | 模型调用失败时回滚本轮历史，不留下悬挂 `tool_call` |
| 最小 CLI | `python -m helloagent` 可连续对话，支持 `exit` / `quit` / EOF 退出 |
| 可重复测试 | 脚本化假 LLM 单测覆盖配置、解析、工具、循环、回滚与 CLI，不调真实 API |

完整验收场景见 [v1.0 验收场景](scenarios.md)。

## 2. 功能边界

**本版包含**

- 配置读取与校验：`.env` / 环境变量、默认值、缺失或非法值报错；
- LLM 客户端：非流式请求、文本与工具调用解析、非法参数 JSON 降级、`LLMError`；
- 工具契约与网关：`ToolSpec` / `ToolResult`、注册、Schema 汇总、按名调度、统一失败兜底；
- 只读工具：`Read`、`Glob`、`Grep`，输出截断与参数校验；
- Agent 循环：系统提示词、进程内消息历史、多步工具调用、最大轮数护栏、失败回滚；
- 最小 CLI：提示符、输入循环、`exit` / `quit` / EOF、最终回复输出、错误提示后继续；
- 假 LLM 单元测试。

**本版不包含**

- 流式输出、事件回调、生成期间中断；
- `Bash`、`Write`、`Edit` 等副作用工具与权限确认；
- 斜杠命令体系、非交互 `-p` 模式与命令行参数；
- 会话持久化、恢复、上下文压缩与项目记忆注入；
- 命令历史、行编辑、Markdown 渲染等交互增强。

## 3. 系统结构

```text
helloagent/cli/          交互层：提示符、输入循环、打印回复与错误
        ↓
helloagent/agent.py      编排层：历史、循环、护栏、回滚
helloagent/llm.py        模型访问：请求、解析文本与工具调用
helloagent/config.py     配置读取与校验
        ↓
tools/registry.py        工具网关：注册、Schema、调度
        ↓
tools/spec.py            工具契约
tools/read.py / glob.py / grep.py
```

`helloagent/__main__.py` 是 `python -m helloagent` 的入口。

## 4. 实现步骤

### 步骤 1：配置（`helloagent/config.py`）

- 定义不可变的 `Settings` 数据类，保存 API Key、Base URL、模型名、思考模式开关、采样参数和最大工具轮数；
- `load_settings()` 无参调用时先加载 `.env`，再读取环境变量；也可以直接传入映射用于测试；
- `DEEPSEEK_API_KEY` 缺失时抛出 `ConfigError`；布尔值、浮点数和正整数配置格式非法时同样抛出 `ConfigError`。

### 步骤 2：LLM 客户端（`helloagent/llm.py`）

- 接收 `Settings`，构造 `openai.OpenAI` 客户端；
- `complete(messages, tools)` 发起一次非流式补全：
  - 附加模型名、消息、温度和最大 token 数；
  - 工具列表非空时附加 `tools` 与 `tool_choice="auto"`；
  - 关闭思考模式时附加 `extra_body={"thinking": {"type": "disabled"}}`；
- 解析回复文本与 `tool_calls`，参数 JSON 非法或不是对象时降级为 `{}`；
- 生成可直接追加回消息历史的 assistant 原始消息；
- 请求前校验输入可 UTF-8 编码，失败或 SDK 异常统一包装为 `LLMError`。

### 步骤 3：工具契约与网关（`tools/spec.py`、`tools/registry.py`）

- `ToolSpec` 包含名称、描述和参数 JSON Schema；
- `ToolResult` 用 `ok`、`data`、`error` 表示成功或失败，失败作为正常返回值；
- 网关提供 `register`、`get_schemas`、`get_spec`、`call`：
  - 重名注册抛出 `ValueError`；
  - 未知工具、非 dict 参数、参数不匹配、工具内部异常、错误返回值统一返回失败 `ToolResult`；
- `tools/_util.py` 提供路径解析和输出截断。

### 步骤 4：三个只读工具

- `Read`：按 UTF-8 读取文件，返回带行号内容，支持 `offset` / `limit`，自动截断超长输出；
- `Glob`：按 glob 模式查找文件，返回排序后的相对路径，最多 200 条；
- `Grep`：按正则搜索文件内容，支持 glob 文件过滤，返回 `file` / `line` / `text`，最多 100 条；
- 三个工具在 `tools/__init__.py` 中显式 import，导入即注册。

### 步骤 5：Agent 循环（`helloagent/agent.py`）

`Agent.chat(message)` 的核心流程：

1. 校验消息可编码为 UTF-8，否则抛出 `ValueError` 且不修改历史；
2. 记录本轮起点，追加 user 消息；
3. 循环最多 `max_tool_rounds` 轮：
   - 调用 `llm.complete(history, get_schemas())`；
   - 追加 assistant 原始消息；
   - 若有 `tool_calls`，逐个调用网关，记录 `ToolCallRecord`，把结果序列化为 `role="tool"` 消息追加回历史，继续循环；
   - 没有工具调用时返回 `AgentResponse(text, steps)`；
4. 超过轮数抛出 `AgentError`，已有的调用与结果保持配对；
5. 循环期间模型调用或处理发生异常时，回滚本轮新增的全部历史再上抛。

工具结果序列化规则：成功 → JSON（序列化失败退化为 `str`）；失败 → `"错误: {error}"`。

### 步骤 6：最小 CLI（`helloagent/cli/main.py`）

- `main()` 加载配置、创建 `LLMClient` 与 `Agent`，输出 `HelloAgent · <model> · <cwd>` 启动信息；
- `run_chat()` 显示 `› ` 提示符，并在支持的环境中启用 GNU `readline` 基础行编辑：
  - 方向键、退格等终端行编辑生效，不把转义序列写入消息；
  - TTY 下提示符带 ANSI 样式；空行忽略并清理提示符行，避免堆叠；非 TTY 保持纯文本；
  - `exit` / `quit`（忽略大小写）以及 EOF / Ctrl+C 退出，退出码 0；
  - 调用 `agent.chat()`，输出最终文本，并在回复后追加空行；
  - 捕获 `LLMError`、`AgentError`、`ValueError`，向标准错误输出 `错误: ...` 后继续下一轮输入；
- 配置错误输出 `配置错误: ...` 并返回退出码 1。

### 步骤 7：假 LLM 测试

- `tests/test_config.py`：默认值、环境变量覆盖、合法布尔值、缺失与非法配置；
- `tests/test_llm.py`：请求参数、文本/工具调用解析、非法 JSON 降级、错误包装、编码校验；
- `tests/test_tools.py`：工具契约、网关兜底、截断工具和三个内置工具；
- `tests/test_agent.py`：单轮/多轮历史、单步/多步/多调用、工具错误回传、回滚、最大轮数；
- `tests/test_cli.py`：输入循环、空行、退出、错误恢复、配置错误与真实 Agent 集成。

## 5. 关键设计

- **为什么要有工具契约与网关**：编排层只认识契约，新增工具零改动；
- **为什么错误作为结果返回**：模型可以解释或换方案，而不是整个请求崩溃；
- **为什么失败要回滚**：避免历史里出现没有结果的 `tool_calls`（悬挂调用），让下一次请求还能继续；
- **为什么需要最大轮数**：模型可能反复调用工具，硬上限防止失控；
- **为什么只提供只读工具**：v1.0 在无权限确认的前提下保证工具调用安全，同时保留完整 Agent 闭环；
- **为什么测试用假 LLM**：确定性、快速、无需 API，能精确断言消息历史。

## 6. 对应原理课

- 模型能力边界与上下文：[01 模型](../../learn/01-model/index.md)、[02 指令与上下文](../../learn/02-instructions-and-context/index.md)
- Function Calling、工具设计与消息协议：[03 工具与动作](../../learn/03-tools-and-actions/index.md)
- Agent 循环与控制模式：[04 编排与运行时](../../learn/04-orchestration-and-runtime/index.md)
- 会话历史与状态一致性：[06 状态与记忆](../../learn/06-state-and-memory/index.md)
- 错误处理与循环不变量：[09 最小 Agent 工程 · 循环、状态与不变量](../../learn/09-minimal-agent/agent-loop-and-invariants.md)
- 护栏、权限与安全：[07 护栏与安全](../../learn/07-guardrails-and-safety/index.md)

## 7. 代码与契约位置

| 内容 | 位置 |
|---|---|
| 配置 | [helloagent/config.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/config.py) |
| LLM 客户端 | [helloagent/llm.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/llm.py) |
| 编排循环 | [helloagent/agent.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/agent.py) |
| CLI 入口 | [helloagent/__main__.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/__main__.py)、[helloagent/cli/main.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/cli/main.py) |
| 工具契约 / 网关 | [tools/spec.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/spec.py)、[tools/registry.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/registry.py) |
| 只读工具 | [tools/read.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/read.py)、[tools/glob.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/glob.py)、[tools/grep.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/grep.py) |
| 契约文档 | [spec_agent_facade.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_agent_facade.md)、[spec_tool_contract.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_tool_contract.md)、[spec_agent_loop.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_agent_loop.md)、[spec_llm.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_llm.md)、[spec_config.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_config.md) |
| 测试 | [tests/](https://github.com/zjykzj/HelloAgent/tree/main/tests) |
