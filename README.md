# HelloAgent

> 🧭 **A minimal agent CLI built from scratch in Python, aligned with the Build Agent course.**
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
› How many words are in "the quick brown fox"?
The sentence has 4 words.

› exit
```

The Agent may call `count_words` internally; the CLI prints only the final answer.
Type `exit` or `quit` (or press `Ctrl+D` / `Ctrl+C`) to leave.

### 🛠️ Built-in Tools

| Tool | Purpose |
|---|---|
| `count_words` | Count the words in a given text |

The built-in tool is pure computation: v1.0 does not read or modify files, execute shell commands, or access external services.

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

- [Build Agent Course](docs/index.md) — capabilities, architecture, unit principles, and testing (Chinese)
- [01 Minimal Agent](docs/01-minimal-agent/index.md) — current topic: minimal runnable Agent
- [Acceptance Scenarios](docs/01-minimal-agent/08-assembly-and-testing.md) — test matrix and checklist
- [Architecture and Contracts](specs/architecture.md) — design decisions and specifications
