# HelloAgent

> 🧭 **A mini Claude Code CLI built from scratch in Python.**
>
> Recreate foundational agent capabilities by following Claude Code's observable behavior — minimal loops, tool calling, and clear architecture.

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-openai%20compatible-00a67e" alt="OpenAI compatible"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

HelloAgent is a learning-oriented agent project: it keeps a clean layered architecture and explicit contracts while implementing the minimal runnable agent loop:

- **Minimal agent loop**: user input → model decision → tool execution → result returned → final answer;
- **Configuration & LLM client**: `.env` / environment configuration, non-streaming DeepSeek client with Function Calling parsing;
- **Tool contract & gateway**: `ToolSpec` / `ToolResult`, registration, schema aggregation, dispatch and uniform failure results;
- **Read-only tools**: `Read`, `Glob`, `Grep`;
- **Guardrails**: maximum tool rounds and rollback of the current turn on model failure;
- **Interactive CLI**: `python -m helloagent` with final reply output and readable error recovery.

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
python -m helloagent
```

Example session:

```text
你> 看一下 README.md 的前 5 行
你好，README.md 的前 5 行主要内容是……

你> exit
```

The agent may call `Read`, `Glob`, or `Grep` internally, then prints the final answer.
Type `exit` or `quit` (or press `Ctrl+D`) to leave.

### 🛠️ Built-in Tools

| Tool | Purpose |
|---|---|
| `Read` | Read files with line numbers and offset/limit |
| `Glob` | Find files by glob pattern |
| `Grep` | Search file contents by regex |

To add a tool, create `tools/mytool.py` (function + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`) and import it in `tools/__init__.py`.

### 🗺️ Current Status

- ✅ v1.0: development checkpoints `v0.1.0`–`v0.7.0` complete; awaiting manual review before `v1.0.0` release

See [ROADMAP v1.0.0](https://github.com/zjykzj/HelloAgent/issues/1) for the v1.0 scope and checkpoints.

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
- Acceptance scenarios: [docs/practice/v1.0/scenarios.md](docs/practice/v1.0/scenarios.md)
