# HelloAgent

> 🧭 **A minimal agent CLI built from scratch in Python, inspired by Claude Code.**
>
> Learn foundational agent capabilities through a minimal tool-calling loop, explicit contracts, and a clean layered architecture.

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-OpenAI%20compatible-00a67e" alt="OpenAI-compatible SDK"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

HelloAgent is a learning-oriented agent project. It keeps a clean layered architecture and explicit contracts while implementing the minimal runnable agent loop.

---

## 📦 Installation

Requires Python 3.12+.

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest

cp .env.example .env              # then set DEEPSEEK_API_KEY=sk-xxxx
```

A DeepSeek API key is required. If it is missing, the CLI prints a configuration error and exits. Tests do not need a key.

---

## 🚀 Quick Start

Run from the repository root; `python -m` relies on it:

```bash
python -m helloagent
```

Example session:

```text
你> 看一下 README.md 的前 5 行
README.md 的前 5 行主要介绍了项目定位、最小 Agent 循环和快速开始方式……

你> exit
```

The Agent may call `Read`, `Glob`, or `Grep` internally; the CLI prints only the final answer.
Type `exit` or `quit` (or press `Ctrl+D` / `Ctrl+C`) to leave.

### 🛠️ Built-in Tools

| Tool | Purpose |
|---|---|
| `Read` | Read files with line numbers and offset/limit |
| `Glob` | Find files by glob pattern |
| `Grep` | Search file contents by regex |

All built-in tools are read-only. v1.0 does not modify files, execute shell commands, or access the network.

### 🗺️ Current Status

- v1.0: implementation complete; pending final review before the `v1.0.0` release.

See [ROADMAP v1.0.0](https://github.com/zjykzj/HelloAgent/issues/1) for the v1.0 scope and checkpoints.

---

## 🔧 Development

### 🧪 Testing

Unit tests are driven by a scripted fake LLM — no real API calls.

```bash
python -m pytest tests/ -v               # all tests (run from project root)
```

### 🧩 Adding a Tool

Create `tools/mytool.py` (function + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`) and import it in `tools/__init__.py`.

### 📚 Documentation

- [Quick Start](docs/guide/quickstart.md) and [Usage Guide](docs/guide/usage.md)
- [Learning Agent](docs/learn/index.md) — concepts, principles, and implementation logic (Chinese)
- [Hands-on Agent](docs/practice/index.md) — versioned implementation walkthroughs
- [Architecture and Contracts](specs/architecture.md) — design decisions and specifications
- [v1.0 Acceptance Scenarios](docs/practice/v1.0/scenarios.md)
