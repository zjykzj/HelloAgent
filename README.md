# HelloAgent

> 🧭 **A memory-enabled workspace agent CLI built from scratch in Python, aligned with the Build Agent course.**
>
> Learn foundational agent capabilities through an explicit tool-calling loop, per-call confirmation for file writes, named session persistence, automatic context compaction, and a clean layered architecture.

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-OpenAI%20compatible-00a67e" alt="OpenAI-compatible SDK"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

HelloAgent is a learning-oriented agent project. It keeps a clean layered architecture and explicit contracts while implementing a runnable agent loop with controlled local file access, resumable named sessions, and automatic context management.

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
python -m helloagent --workspace /path/to/workspace --session work
```

- `--workspace` is optional; it defaults to the current directory and can also be set with `HELLOAGENT_WORKSPACE`.
- `--session NAME` enables a named, resumable session; omit it for the previous ephemeral behavior.
- Sessions are stored by default under `~/.helloagent/sessions` (`HELLOAGENT_SESSION_DIR` overrides it).
- Context compaction uses an approximate character budget (`HELLOAGENT_CONTEXT_CHARS`, default `32000`).

Example session:

```text
HelloAgent · deepseek-flash · /path/to/workspace · 会话: work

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

Start again with `--session work` to continue the same conversation. Different session names keep separate histories; a session is bound to one workspace, and a mismatched workspace is rejected at startup.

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

File tools only operate inside the configured workspace root; path escapes (including `..`, absolute outside paths, and symlink targets outside the workspace) are rejected by the program even after confirmation. The workspace boundary is an application-level restriction, not an OS sandbox. v3.0 does not execute shell commands, access the network, or delete files.

### 🧠 Sessions & Context

- **Named sessions**: save conversations after each turn with a versioned JSON file written via temp file + atomic replace; resume later with the same session name.
- **Workspace binding**: each session belongs to one workspace; corrupt, incompatible, or mismatched session files fail with a clear error and are never silently wiped.
- **Context compaction**: when the serialized model context exceeds the character budget, older complete turns are summarized while preserving tool-call/result pairing; if summarization fails, deterministic trimming is used instead.
- **Full history preserved**: compaction only changes the model-facing context view; the complete transcript stays in memory and in the session file.
- **Safety unchanged**: restoring history never restores approvals; new writes still require per-call confirmation, and path boundaries are still enforced.

### 🗺️ Current Status

- v1.0.0: minimal Agent released on 2026-12-26.
- v2.0.0: workspace Agent released on 2026-12-26.
- v3.0.0: memory Agent — development checkpoints through `v3.0.0-alpha.5`; official release pending manual review.

See [ROADMAP v1.0.0](https://github.com/zjykzj/HelloAgent/issues/1), [ROADMAP v2.0.0](https://github.com/zjykzj/HelloAgent/issues/3), and [ROADMAP v3.0.0](https://github.com/zjykzj/HelloAgent/issues/4).

---

## 🔧 Development

### 🧪 Testing

Unit tests are driven by a scripted fake LLM, fake approver, and fake summarizer — no real API calls or terminal interaction.

```bash
python -m pytest tests/ -v               # all tests (run from project root)
```

### 🧩 Adding a Tool

Create `tools/mytool.py` (function + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`) and import it in `tools/__init__.py`. Workspace file tools receive the fixed workspace root at startup via `register_workspace_tools(workspace_root)` and validate paths with `tools/paths.py`.

### 📚 Documentation

- [Build Agent Course](docs/index.md) — capabilities, architecture, unit principles, and testing (Chinese)
- [01 Minimal Agent](docs/01-minimal-agent/index.md) — minimal runnable Agent
- [02 Workspace Agent](docs/02-workspace-agent/index.md) — workspace file tools, confirmation, and path boundaries
- [03 Memory Agent](docs/03-memory-agent/index.md) — sessions, persistence, and context compaction
- [Usage Guide](USAGE.md) — installation, configuration, behavior, and boundaries
- [Architecture and Contracts](specs/architecture.md) — design decisions and specifications
