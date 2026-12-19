# HelloAgent

> 🧭 **用 Python 从零实现的迷你 Claude Code CLI。**
>
> 按 Claude Code 的可观察行为学习基础 Agent 能力 —— 最小循环、工具调用与清晰架构。

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-openai%20compatible-00a67e" alt="OpenAI compatible"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

HelloAgent 是一个学习型 Agent 工程：保留清晰的分层结构与显式契约，同时实现可独立运行的最小 Agent 闭环：

- **最小 Agent 循环**：用户输入 → 模型决策 → 工具执行 → 结果回传 → 最终回答；
- **配置与 LLM 客户端**：`.env` / 环境变量配置，非流式 DeepSeek 客户端与 Function Calling 解析；
- **工具契约与网关**：`ToolSpec` / `ToolResult`、注册、Schema 汇总、统一调度与失败兜底；
- **只读工具**：`Read`、`Glob`、`Grep`；
- **护栏**：最大工具调用轮数，模型调用失败时回滚本轮历史；
- **交互式 CLI**：`python -m helloagent`，输出最终回复并提供可读错误提示。

---

## 📦 安装

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest

cp .env.example .env              # 然后填入 DEEPSEEK_API_KEY=sk-xxxx
```

API Key 必填 —— 缺失时 CLI 打印配置错误；单测不需要 key。

---

## 🚀 快速开始

必须在项目根目录运行（`python -m` 依赖根目录在 sys.path）：

```bash
python -m helloagent
```

示例会话：

```text
你> 看一下 README.md 的前 5 行
你好，README.md 的前 5 行主要内容是……

你> exit
```

Agent 会在内部调用 `Read`、`Glob` 或 `Grep`，然后输出最终回答。
输入 `exit`、`quit` 或按 `Ctrl+D` 退出。

### 🛠️ 内置工具

| 工具 | 用途 |
|---|---|
| `Read` | 带行号读取文件，支持 offset/limit |
| `Glob` | 按 glob 模式查找文件 |
| `Grep` | 按正则搜索文件内容 |

新增工具：在 `tools/` 新建文件（函数 + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`），并在 `tools/__init__.py` 中 import。

### 🗺️ 当前进度

- ✅ v1.0：开发检查点 `v0.1.0`～`v0.7.0` 已完成，等待人工验收后发布 `v1.0.0`

v1.0 范围与检查点见 [ROADMAP v1.0.0](https://github.com/zjykzj/HelloAgent/issues/1)。

---

## 🔧 开发

### 🧪 测试

单测由脚本化假 LLM 驱动 —— 不调用真实 API。

```bash
python -m pytest tests/ -v               # 全量单测（项目根目录执行）
```

### 📚 文档

- 使用文档：[docs/guide/quickstart.md](docs/guide/quickstart.md)、[docs/guide/usage.md](docs/guide/usage.md)
- 学习 Agent：[docs/learn/index.md](docs/learn/index.md)
- 动手 Agent：[docs/practice/index.md](docs/practice/index.md)
- 契约与架构：[specs/architecture.md](specs/architecture.md)
- 验收场景：[docs/practice/v1.0/scenarios.md](docs/practice/v1.0/scenarios.md)
