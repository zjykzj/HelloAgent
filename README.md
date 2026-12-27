# HelloAgent

> 🧭 **A memory-enabled workspace agent CLI built from scratch in Python, aligned with the Build Agent course.**
>
> Learn foundational agent capabilities through an explicit tool-calling loop, per-call confirmation for file writes, Claude Code-style auto-saved sessions, automatic context compaction, streamed terminal rendering, and a clean layered architecture.

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-OpenAI%20compatible-00a67e" alt="OpenAI-compatible SDK"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

HelloAgent is a learning-oriented agent project. It keeps a clean layered architecture and explicit contracts while implementing a runnable agent loop with controlled local file access, auto-saved resumable sessions, and automatic context management.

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

By default each run creates a new UUID session, prints its session ID, and saves the conversation after every turn. Sessions are stored per workspace under `~/.helloagent/sessions/` (`HELLOAGENT_SESSION_DIR` overrides the root).

Resume and session options:

```bash
python -m helloagent --continue                    # continue the most recent session in this workspace
python -m helloagent --resume                      # pick a session interactively
python -m helloagent --resume <SESSION_ID>         # resume a specific session
python -m helloagent --resume <SESSION_ID> --fork-session  # copy into a new session ID
python -m helloagent --session-id <UUID>           # create a session with a specific UUID
python -m helloagent --no-session-persistence      # temporary session, no files read or written
```

Context compaction uses an approximate token budget (`HELLOAGENT_CONTEXT_TOKENS`, default `32000`). Normal turns do not print usage lines; use `/context` for a read-only breakdown, and reaching 80% warns once and triggers automatic compaction of older complete turns.

Example session:

```text
HelloAgent · deepseek-flash · /path/to/workspace · 会话: 7b0c1a8e-4c8e-4d1b-9b0a-1f2e3d4c5b6a

› Please summarize notes/todo.md

...

› Change "todo" to "done" in notes/todo.md

将执行: edit_file
操作: 替换文件中的文本
目标: /path/to/workspace/notes/todo.md
预览:
  替换前: 待办
  替换后: 已完成
允许执行？[y/N]（拒绝可输入 n <原因>） y

...

› exit
```

Run `python -m helloagent --continue` to continue this conversation. In interactive terminals, resuming, continuing, or forking replays the prior conversation in the same rendered format as a live session — user prompts, Markdown assistant replies, and read-only tool-call/result blocks (without persisted timings or approval data, which are not fabricated); non-TTY output stays plain text. Different workspaces keep separate session directories; a session file is bound to its workspace, and a mismatched or corrupt file is rejected with a clear error.

Read/list/search tools run automatically; create/overwrite/replace tools always ask for confirmation, show a short content or edit preview, and default to deny. Only an explicit `y` or `yes` allows a write; answering `n <reason>` denies with a short explanation forwarded to the model, while anything else, EOF, or Ctrl+C denies it. In an interactive terminal the CLI streams text, shows process status and tool/diff blocks, and renders the final answer as Markdown; redirected/non-interactive output stays plain text with only the final answer.
Interactive commands: `/help`, `/status`, `/context` (read-only context breakdown), `/compact [instructions]` (manual context compaction), `/exit`, `/quit`; unknown slash commands are handled locally without calling the model. Type `exit` or `quit` (or press `Ctrl+D` / `Ctrl+C` at the prompt) to leave; pressing `Ctrl+C` while an Agent request or `/compact` is running cancels it and returns to the prompt.

### 🖥️ Streaming & Terminal Rendering

- **Agent events & streaming**: `LLMClient.stream()` consumes model text deltas and assembles streamed tool-call fragments into the same complete reply/history shape as non-streaming calls; failures still roll back the whole turn.
- **Process display**: interactive terminals show a Claude Code-style startup banner and prompt frame, a waiting line with real model/tool elapsed times, `● Tool(args)` headers, `⎿` result summaries, safe truncation with `… +N lines`, and file diffs for successful `write_file` / `edit_file` calls.
- **Markdown**: headings, bold, inline code, fenced code blocks, lists, and aligned boxed tables render in interactive terminals using a pure-Python streaming renderer; assistant replies start with `● ` and resumed transcripts use the same rendering read-only.
- **Degradation**: non-TTY, redirected, injected, or `TERM=dumb` output prints only plain final text; `NO_COLOR` disables ANSI styles while keeping readable structure; no model internal reasoning is shown or fabricated.
- **Not persisted**: events, timings, diffs, and colors never enter history or session files; resumed transcripts still replay only user messages and final assistant replies.

### 🛠️ Built-in Tools

| Tool | Purpose | Confirmation |
|---|---|---|
| `list_files` | List workspace entries (optionally recursive and glob-filtered) | No |
| `read_file` | Read a line range with line-numbered results | No |
| `search_text` | Search workspace files by literal or regex, with path glob filtering | No |
| `write_file` | Create or overwrite a workspace file | Yes |
| `edit_file` | Replace a unique literal match in a workspace file | Yes |
| `count_words` | Count the words in a given text | No |

File tools only operate inside the configured workspace root; path escapes (including `..`, absolute outside paths, and symlink targets outside the workspace) are rejected by the program even after confirmation. The workspace boundary is an application-level restriction, not an OS sandbox. v3.2 does not execute shell commands, access the network, or delete files. Modifying an existing file requires reading it first in the current process; if the file changes after it was read, writes are rejected until it is read again (new files do not require a prior read).

### 🧠 Sessions & Context

- **Auto-saved UUID sessions**: each run creates a UUID session by default and saves after every turn with a versioned JSON file written via temp file + atomic replace.
- **Resume like Claude Code**: `--continue` resumes the latest session in the current workspace; `--resume` opens a paginated picker (number, full ID, unique ID prefix, or p/n paging) or accepts a session ID; `--fork-session` copies into a new ID; `--session-id` creates a specific UUID.
- **Live-format resumed transcript**: resuming/continuing/forking replays prior user prompts, Markdown assistant replies, and read-only tool-call/result blocks in interactive terminals, matching a live session; non-TTY output stays plain text. History display is read-only and never re-executes tools, restores approvals, or modifies session files.
- **Workspace isolation**: session files live in a per-workspace project directory; a session belongs to one workspace, and corrupt, incompatible, or mismatched session files fail with a clear error and are never silently wiped.
- **Context usage & compaction**: normal turns do not print raw usage lines; `/context` shows a read-only approximate breakdown of system prompt, tools, summary, conversation messages, remaining budget, and latest actual prompt tokens. Reaching 80% warns once until usage drops or `/compact` succeeds; automatic compaction summarizes older complete turns while preserving tool-call/result pairing, emits short compaction/fallback notices, and `/compact [instructions]` compacts on demand and immediately saves a compaction checkpoint.
- **Full transcript preserved**: compaction updates a versioned checkpoint (covered count + summary) without deleting raw messages; resume reuses the checkpoint directly, and session files remain backward-readable from v1.
- **Safety unchanged**: restoring history never restores approvals; new writes still require per-call confirmation, and path boundaries are still enforced.

### 🗺️ Current Status

- v1.0.0: minimal Agent released on 2026-12-26.
- v2.0.0: workspace Agent released on 2026-12-26.
- v3.0.0: memory Agent released on 2026-12-27.
- v3.1.0: file-tool, approval, CLI, and context-compaction refinements released on 2026-12-27.
- v3.2.0: terminal process rendering, Markdown, streaming events, and degradation released on 2026-12-27 (same Agent capability boundary as v3.x).

See [ROADMAP v1.0.0](https://github.com/zjykzj/HelloAgent/issues/1), [ROADMAP v2.0.0](https://github.com/zjykzj/HelloAgent/issues/3), and [ROADMAP v3.0.0](https://github.com/zjykzj/HelloAgent/issues/4).

---

## 🔧 Development

### 🧪 Testing

Unit tests are driven by scripted fake models (including streaming chunks), fake approvers, fake summarizers, and controlled output streams — no real API calls or real terminal interaction.

```bash
python -m pytest tests/ -v               # all tests (run from project root)
```

### 🧩 Adding a Tool

Create `tools/mytool.py` (function + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`) and import it in `tools/__init__.py`. Workspace file tools receive the fixed workspace root at startup via `register_workspace_tools(workspace_root)` and validate paths with `tools/paths.py`.

### 📚 Documentation

- [Documentation Home](docs/index.md) — two documentation sets (Chinese)
- **Build Agent Course**
  - [Course Overview](docs/build-agent/index.md) — capabilities, architecture, unit principles, and testing
  - [01 Minimal Agent](docs/build-agent/01-minimal-agent/index.md) — minimal runnable Agent
  - [02 Workspace Agent](docs/build-agent/02-workspace-agent/index.md) — workspace file tools, confirmation, and path boundaries
  - [03 Memory Agent](docs/build-agent/03-memory-agent/index.md) — sessions, persistence, and context compaction
- **HelloAgent Handbook**
  - [Handbook Overview](docs/handbook/index.md) — capability map and latest-release usage
  - [Capability Map](docs/handbook/capabilities.md) — capability landscape and version roadmap
  - [Usage Guide](docs/handbook/usage.md) — latest release installation, configuration, behavior, and boundaries
- [Architecture and Contracts](specs/architecture.md) — design decisions and specifications
