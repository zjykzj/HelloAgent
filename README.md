# HelloAgent

> 🧭 **A mini Claude Code CLI built from scratch in Python.**
>
> Recreate foundational agent capabilities by following Claude Code's observable behavior — streaming, tools, permissions, sessions, and context management.

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-openai%20compatible-00a67e" alt="OpenAI compatible"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

HelloAgent is a learning-oriented agent project: it keeps a clean layered architecture and explicit contracts while replicating the basic behavior of Claude Code:

- **Claude Code-style CLI**: local slash commands, streaming output, interrupt, permission prompts;
- **Basic coding tools**: `Bash`, `Read`, `Write`, `Edit`, `Glob`, `Grep`;
- **Permissions**: read-only tools run automatically; side-effect tools require confirmation (allow once / always / deny);
- **Sessions & context**: JSONL session persistence, `--continue` / `--resume`, `/compact` summarization, `CLAUDE.md` project memory.

---

## 📦 Installation

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest

cp .env.example .env              # then set DEEPSEEK_API_KEY=sk-xxxx
```

The API key is required — the CLI reports a configuration error if it is missing. Tests do not need a key.

---

## 🚀 Quick Start

Run from the project root (`python -m` relies on it):

```bash
python -m helloagent              # interactive REPL
python -m helloagent --verbose    # show full tool arguments/results/timing
python -m helloagent -p "summarize README.md"  # non-interactive mode
```

Example session:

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

Local slash commands (handled by the CLI, never sent to the model):

| Command | Description |
|---|---|
| `/help` | Show commands and shortcuts |
| `/clear` | Clear current conversation history |
| `/status` | Show model, cwd, session ID, message count, estimated tokens |
| `/compact` | Summarize current context |
| `/exit` / `/quit` | Exit |

More options: `--continue` (resume latest session), `--resume <id>`, `--yes` (auto-allow side-effect tools), `--version`.

### 🛠️ Built-in Tools

| Tool | Read-only | Purpose |
|---|---|---|
| `Bash` | No | Execute shell commands in the current working directory |
| `Read` | Yes | Read files with line numbers and offset/limit |
| `Write` | No | Create or overwrite files |
| `Edit` | No | Replace exact strings in a file |
| `Glob` | Yes | Find files by glob pattern |
| `Grep` | Yes | Search file contents by regex |

To add a tool, create `tools/mytool.py` (function + `TOOL = ToolSpec(..., read_only=...)` + `register(TOOL, fn)`) and import it in `tools/__init__.py`.

### 🗺️ Current Status

- ✅ v1.0–v3.0: minimal agent loop, streaming CLI with tools & permissions, sessions and context management

See [docs/project/roadmap.md](docs/project/roadmap.md) for the roadmap and future versions.

---

## 🔧 Development

### 🧪 Testing

Unit tests are driven by a scripted fake LLM — no real API calls.

```bash
python -m pytest tests/ -v               # all tests (run from project root)
```

### 📚 Documentation

- Usage guide: [docs/guide/quickstart.md](docs/guide/quickstart.md), [docs/guide/usage.md](docs/guide/usage.md)
- Learning Agent (Chinese): [docs/learn/index.md](docs/learn/index.md)
- Hands-on Agent: [docs/practice/index.md](docs/practice/index.md)
- Contracts and architecture: [specs/architecture.md](specs/architecture.md)
- Acceptance scenarios: [contracts/scenarios.md](contracts/scenarios.md)
