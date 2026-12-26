# HelloAgent

> 🧭 **按《构建 Agent》课程实现、用 Python 从零编写的工作区 Agent CLI。**
>
> 通过显式的工具调用循环、逐次确认的文件修改与清晰的分层架构，学习基础 Agent 能力。

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-OpenAI%20compatible-00a67e" alt="OpenAI-compatible SDK"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

HelloAgent 是一个学习型 Agent 工程，保留清晰的分层结构与显式契约，实现可独立运行的最小 Agent 闭环，并支持在工作区内受控地读写文件。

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
python -m helloagent --workspace /path/to/workspace
```

`--workspace` 可省略，默认使用当前目录；也可以通过环境变量 `HELLOAGENT_WORKSPACE` 指定。

示例会话：

```text
HelloAgent · deepseek-flash · /path/to/workspace

› 请帮我总结 notes/todo.md 的内容

...

› 把 notes/todo.md 里的“待办”改成“已完成”

将执行: edit_file
操作: 替换文件中的文本
目标: /path/to/workspace/notes/todo.md
允许执行？[y/N] y

...

› exit
```

查看、读取和搜索工作区的工具会自动执行；创建、覆盖或替换文件的工具在执行前一定会询问确认。只有明确输入 `y` 或 `yes` 才会允许，其他输入、空输入、EOF 或 Ctrl+C 都按拒绝处理。正常输入模式下 CLI 只输出最终回答。
输入 `exit`、`quit`，或按 `Ctrl+D` / `Ctrl+C` 退出。

### 🛠️ 内置工具

| 工具 | 用途 | 需要确认 |
|---|---|---|
| `list_files` | 列出工作区内某个目录的内容 | 否 |
| `read_file` | 按行范围读取工作区文件 | 否 |
| `search_text` | 在工作区文件中按字面搜索文本 | 否 |
| `write_file` | 在工作区内创建或覆盖文件 | 是 |
| `edit_file` | 按唯一原文匹配替换工作区文件内容 | 是 |
| `count_words` | 统计给定文本中的单词数量 | 否 |

文件工具只在配置的工作区根目录内操作；路径越界（包括 `..`、工作区外的绝对路径以及指向工作区外的符号链接）由程序强制拒绝，即使已经确认也会被工具拒绝。工作区边界是应用层面的访问限制，不是操作系统级沙箱。v2.0 不执行系统命令、不访问网络，也不删除文件。

### 🗺️ 当前进度

- v1.0.0：已于 2026-12-26 发布。
- v2.0.0：工作区 Agent 实现已完成，等待人工检查确认后再发布。

检查点见 [ROADMAP v1.0.0](https://github.com/zjykzj/HelloAgent/issues/1) 与 [ROADMAP v2.0.0](https://github.com/zjykzj/HelloAgent/issues/3)。

---

## 🔧 开发

### 🧪 测试

单测由脚本化假 LLM 与假确认器驱动，不调用真实 API，也不依赖真实终端。

```bash
python -m pytest tests/ -v               # 全量单测（项目根目录执行）
```

### 🧩 新增工具

在 `tools/` 新建文件（函数 + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`），并在 `tools/__init__.py` 中 import。工作区文件工具通过 `register_workspace_tools(workspace_root)` 在启动时绑定固定根目录，并使用 `tools/paths.py` 校验路径。

### 📚 文档

- 构建 Agent 课程：[docs/index.md](docs/index.md) —— 能力、架构、单元原理与测试
- 01 最小 Agent 实现：[docs/01-minimal-agent/index.md](docs/01-minimal-agent/index.md)
- 02 工作区 Agent 实现：[docs/02-workspace-agent/index.md](docs/02-workspace-agent/index.md)
- 使用说明：[USAGE.md](USAGE.md)
- 契约与架构：[specs/architecture.md](specs/architecture.md) —— 设计决策与规格
