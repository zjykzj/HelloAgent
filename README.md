# HelloAgent

> 🧭 **A workspace agent CLI built from scratch in Python, aligned with the Build Agent course.**
>
> Learn foundational agent capabilities through an explicit tool-calling loop, per-call confirmation for file writes, and a clean layered architecture.

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-OpenAI%20compatible-00a67e" alt="OpenAI-compatible SDK"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

HelloAgent is a learning-oriented agent project. It keeps a clean layered architecture and explicit contracts while implementing a runnable agent loop with controlled local file access.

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
python -m helloagent --workspace /path/to/workspace
```

`--workspace` is optional; it defaults to the current directory and can also be set with `HELLOAGENT_WORKSPACE`.

Example session:

```text
HelloAgent · deepseek-flash · /path/to/workspace

› Please summarize notes/todo.md

...

› Change "todo" to "done" in notes/todo.md

将执行: edit_file
操作: 替换文件中的文本
目标: /path/to/workspace/notes/todo.md
允许执行？[y/N] y

...

› exit
```

Read/list/search tools run automatically; create/overwrite/replace tools always ask for confirmation. Only an explicit `y` or `yes` allows a write; anything else, EOF, or Ctrl+C denies it. The CLI prints only the final answer in normal input mode.
Type `exit` or `quit` (or press `Ctrl+D` / `Ctrl+C`) to leave.

### 🛠️ Built-in Tools

| Tool | Purpose | Confirmation |
|---|---|---|
| `list_files` | List entries in a workspace directory | No |
| `read_file` | Read a line range of a workspace file | No |
| `search_text` | Search literal text in workspace files | No |
| `write_file` | Create or overwrite a workspace file | Yes |
| `edit_file` | Replace a unique literal match in a workspace file | Yes |
| `count_words` | Count the words in a given text | No |

File tools only operate inside the configured workspace root; path escapes (including `..`, absolute outside paths, and symlink targets outside the workspace) are rejected by the program even after confirmation. The workspace boundary is an application-level restriction, not an OS sandbox. v2.0 does not execute shell commands, access the network, or delete files.

### 🗺️ Current Status

- v1.0.0: released on 2026-12-26.
- v2.0.0: workspace Agent implementation ready for manual review; not yet released.

See [ROADMAP v1.0.0](https://github.com/zjykzj/HelloAgent/issues/1) and [ROADMAP v2.0.0](https://github.com/zjykzj/HelloAgent/issues/3).

---

## 🔧 Development

### 🧪 Testing

Unit tests are driven by a scripted fake LLM and fake approver — no real API calls or terminal interaction.

```bash
python -m pytest tests/ -v               # all tests (run from project root)
```

### 🧩 Adding a Tool

Create `tools/mytool.py` (function + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`) and import it in `tools/__init__.py`. Workspace file tools receive the fixed workspace root at startup via `register_workspace_tools(workspace_root)` and validate paths with `tools/paths.py`.

### 📚 Documentation

- [Build Agent Course](docs/index.md) — capabilities, architecture, unit principles, and testing (Chinese)
- [01 Minimal Agent](docs/01-minimal-agent/index.md) — minimal runnable Agent
- [02 Workspace Agent](docs/02-workspace-agent/index.md) — workspace file tools, confirmation, and path boundaries
- [Usage Guide](USAGE.md) — installation, configuration, behavior, and boundaries
- [Architecture and Contracts](specs/architecture.md) — design decisions and specifications
