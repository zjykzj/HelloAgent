# HelloAgent

> 🧭 **用 Python 从零实现的迷你 Claude Code CLI。**
>
> 按 Claude Code 的可观察行为,逐个复刻基础 Agent 能力 —— 流式输出、工具、权限、会话与上下文管理。

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-openai%20compatible-00a67e" alt="OpenAI compatible"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

HelloAgent 是一个学习型 Agent 工程:保留清晰的分层结构与显式契约,同时复刻 Claude Code 的基础行为:

- **Claude Code 风格 CLI**:本地斜杠命令、流式输出、中断、权限确认;
- **基础 coding 工具**:`Bash`、`Read`、`Write`、`Edit`、`Glob`、`Grep`;
- **权限系统**:只读工具自动允许;副作用工具执行前确认(允许一次 / 总是允许 / 拒绝);
- **会话与上下文**:JSONL 会话持久化、`--continue` / `--resume`、`/compact` 摘要压缩、`CLAUDE.md` 项目记忆。

---

## 📦 安装

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest

cp .env.example .env              # 然后填入 DEEPSEEK_API_KEY=sk-xxxx
```

API Key 必填 —— 缺失时 CLI 打印配置错误;单测不需要 key。

---

## 🚀 快速开始

必须在项目根目录运行(`python -m` 依赖根目录在 sys.path):

```bash
python -m helloagent              # 交互式 REPL
python -m helloagent --verbose    # 显示完整工具参数/结果/耗时
python -m helloagent -p "总结 README.md"  # 非交互模式
```

示例会话:

```text
你> 看一下 README.md 的前 5 行
⏺ Read(file_path="README.md", offset=1, limit=5)
  ⎿ ✓ {"file_path": "...", "total_lines": ..., ...}
...

你> 在 notes.txt 写入 hello
需要执行工具: Write
参数: {"file_path": "notes.txt", "content": "hello"}
允许执行? [y] 一次 / [a] 总是 / [n] 拒绝 (默认 n): y
⏺ Write(file_path="notes.txt", content="hello")
  ⎿ ✓ {"file_path": "...", "bytes_written": 5}
```

本地斜杠命令(由 CLI 直接处理,不发送给模型):

| 命令 | 作用 |
|---|---|
| `/help` | 显示命令与快捷键 |
| `/clear` | 清空当前会话历史 |
| `/status` | 显示模型、工作目录、会话 ID、历史消息数与估算 token |
| `/compact` | 压缩当前上下文为摘要 |
| `/exit` / `/quit` | 退出 |

更多参数:`--continue`(恢复最近会话)、`--resume <id>`、`--yes`(自动允许副作用工具)、`--version`。

### 🛠️ 内置工具

| 工具 | 只读 | 用途 |
|---|---|---|
| `Bash` | 否 | 在当前工作目录执行 shell 命令 |
| `Read` | 是 | 带行号读取文件,支持 offset/limit |
| `Write` | 否 | 创建或覆盖文件 |
| `Edit` | 否 | 精确字符串替换修改文件 |
| `Glob` | 是 | 按 glob 模式查找文件 |
| `Grep` | 是 | 按正则搜索文件内容 |

新增工具:在 `tools/` 新建文件(函数 + `TOOL = ToolSpec(..., read_only=...)` + `register(TOOL, fn)`),并在 `tools/__init__.py` 中 import。

### 🗺️ 当前进度

- ✅ v1.0～v3.0:最小 Agent 闭环、流式 CLI 与权限、基础工具、会话与上下文管理

版本规划见 [docs/project/roadmap.md](docs/project/roadmap.md)。

---

## 🔧 开发

### 🧪 测试

单测由脚本化假 LLM 驱动 —— 不调用真实 API。

```bash
python -m pytest tests/ -v               # 全量单测(项目根目录执行)
```

### 📚 文档

- 使用文档:[docs/guide/quickstart.md](docs/guide/quickstart.md)、[docs/guide/usage.md](docs/guide/usage.md)
- 学习 Agent:[docs/learn/index.md](docs/learn/index.md)
- 动手 Agent:[docs/practice/index.md](docs/practice/index.md)
- 契约与架构:[specs/architecture.md](specs/architecture.md)
- 验收场景:[contracts/scenarios.md](contracts/scenarios.md)
