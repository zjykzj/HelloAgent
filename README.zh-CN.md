# HelloAgent

> 🧭 **受 Claude Code 启发、用 Python 从零实现的最小 Agent CLI。**
>
> 通过最小的工具调用循环、显式契约与清晰的分层架构，学习基础 Agent 能力。

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-OpenAI%20compatible-00a67e" alt="OpenAI-compatible SDK"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

HelloAgent 是一个学习型 Agent 工程，保留清晰的分层结构与显式契约，同时实现可独立运行的最小 Agent 闭环。

---

## 📦 安装

需要 Python 3.12+。

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest

cp .env.example .env              # 然后填入 DEEPSEEK_API_KEY=sk-xxxx
```

`DEEPSEEK_API_KEY` 必填；缺失时 CLI 会打印配置错误并退出。单测不需要 key。

---

## 🚀 快速开始

必须在仓库根目录运行；`python -m` 依赖这一点：

```bash
python -m helloagent
```

示例会话：

```text
你> 看一下 README.md 的前 5 行
README.md 的前 5 行主要介绍了项目定位、最小 Agent 循环和快速开始方式……

你> exit
```

Agent 会在内部调用 `Read`、`Glob` 或 `Grep`，CLI 只输出最终回答。
输入 `exit`、`quit`，或按 `Ctrl+D` / `Ctrl+C` 退出。

### 🛠️ 内置工具

| 工具 | 用途 |
|---|---|
| `Read` | 带行号读取文件，支持 offset/limit |
| `Glob` | 按 glob 模式查找文件 |
| `Grep` | 按正则搜索文件内容 |

所有内置工具均为只读工具。v1.0 不修改文件、不执行 shell 命令，也不访问网络。

### 🗺️ 当前进度

- v1.0：实现已完成，等待最终验收后发布 `v1.0.0`。

v1.0 范围与检查点见 [ROADMAP v1.0.0](https://github.com/zjykzj/HelloAgent/issues/1)。

---

## 🔧 开发

### 🧪 测试

单测由脚本化假 LLM 驱动 —— 不调用真实 API。

```bash
python -m pytest tests/ -v               # 全量单测（项目根目录执行）
```

### 🧩 新增工具

在 `tools/` 新建文件（函数 + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`），并在 `tools/__init__.py` 中 import。

### 📚 文档

- 使用文档：[快速开始](docs/guide/quickstart.md)、[使用与配置](docs/guide/usage.md)
- 学习 Agent：[docs/learn/index.md](docs/learn/index.md) —— 概念、原理与实现逻辑
- 动手 Agent：[docs/practice/index.md](docs/practice/index.md) —— 按版本记录实现与验收
- 契约与架构：[specs/architecture.md](specs/architecture.md) —— 设计决策与规格
- 验收场景：[v1.0 验收场景](docs/practice/v1.0/scenarios.md)
