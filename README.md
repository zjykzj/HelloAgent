# HelloAgent

> 🧭 **From first principles, build a complete, transparent, extensible AI Agent by hand** — HelloAgent is a learning-oriented Python implementation that follows mainstream Agent principles.
>
> Its core mechanisms — tool calling, context management, session persistence, safety boundaries, and command execution — stay clear, readable, and verifiable, while its in-scope operations and interaction details align with Claude Code (see usage and specs for explicit differences).

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://github.com/zjykzj/HelloAgent/releases"><img src="https://img.shields.io/github/v/release/zjykzj/HelloAgent?display_name=tag&sort=semver&label=release&color=2f9e44" alt="Latest release"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="specs/architecture.md"><img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD"></a>
  <br>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-OpenAI%20compatible-00a67e" alt="OpenAI-compatible SDK"></a>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <a href="docs/index.md"><img src="https://img.shields.io/badge/docs-Course%20%26%20Handbook-0b7285" alt="Documentation"></a>
  <a href="specs/architecture.md"><img src="https://img.shields.io/badge/alignment-Claude%20Code-7c3aed" alt="Claude Code aligned"></a>
</p>

HelloAgent is an Agent engineering project implemented from scratch in Python and the reference implementation for the *Build Agent* course. Around the core mechanisms of mainstream Agents — tool calling, context management, session persistence, permission approval, and command execution — it builds clear module boundaries and verifiable engineering structure step by step, while aligning its in-scope operations and interaction details with Claude Code (see usage and specs for explicit differences), turning abstract Agent principles into a system you can run, read, test, and extend.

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

将执行: Edit
操作: 替换文件中的文本
目标: /path/to/workspace/notes/todo.md
预览:
  替换前: 待办
  替换后: 已完成
允许执行？[y/N]（拒绝可输入 n <原因>） y

› Run the test suite and summarize failures

将执行: Bash
操作: Run the project test suite
命令:
  pytest -q
允许执行？[y/N]（拒绝可输入 n <原因>） y

...

› exit
```

Run `python -m helloagent --continue` to continue this conversation. In interactive terminals, resuming, continuing, or forking replays the prior conversation in the same rendered format as a live session — user prompts, Markdown assistant replies, and read-only tool-call/result blocks (without persisted timings or approval data, which are not fabricated); non-TTY output stays plain text. Different workspaces keep separate session directories; a session file is bound to its workspace, and a mismatched or corrupt file is rejected with a clear error.

Read/list/search tools run automatically; create/overwrite/replace and `Bash` tools always ask for confirmation and default to deny. File writes show a short content or edit preview; `Bash` shows the operation summary and the full command text without truncation. Only an explicit `y` or `yes` allows execution; answering `n <reason>` denies with a short explanation forwarded to the model, while anything else, EOF, or Ctrl+C denies it. In an interactive terminal the CLI streams text, shows process status, tool/command/diff blocks, and renders the final answer as Markdown; redirected/non-interactive output stays plain text with only the final answer.
Interactive commands: `/help`, `/status` (includes version), `/context` (read-only context breakdown), `/compact [instructions]` (manual context compaction), `/exit`, `/quit`; unknown slash commands are handled locally without calling the model. Run `python -m helloagent --version` to print the version. Type `exit`, `quit`, `:q`, `:q!`, `:wq`, or `:wq!` (or press `Ctrl+D` / `Ctrl+C` at the prompt) to leave; pressing `Ctrl+C` while an Agent request or `/compact` is running cancels it and returns to the prompt.

### 🖥️ Streaming & Terminal Rendering

- **Agent events & streaming**: `LLMClient.stream()` consumes model text deltas and assembles streamed tool-call fragments into the same complete reply/history shape as non-streaming calls; failures still roll back the whole turn.
- **Process display**: interactive terminals show a Claude Code-style startup banner and prompt frame, one blank line between top-level transcript blocks, a transient working status while a model request runs, a `  Thought for <duration> (ctrl+o to expand)` timing summary per model round, a per-turn `✻ <Verb> for <duration> · done <h:mm AM/PM>` status, `● Tool(args)` headers, `⎿` result summaries, safe truncation with `… +N lines`, and file diffs for successful `Write` / `Edit` calls. The `Thought` line is a timing placeholder; no model internal reasoning is shown.
- **Markdown**: headings, bold, inline code, fenced code blocks, lists, and aligned boxed tables render in interactive terminals using a pure-Python streaming renderer; assistant replies start with `● ` and resumed transcripts use the same rendering read-only.
- **Degradation**: non-TTY, redirected, injected, or `TERM=dumb` output prints only plain final text; `NO_COLOR` disables ANSI styles while keeping readable structure; no model internal reasoning is shown or fabricated.
- **Not persisted**: events, timings, diffs, and colors never enter history or session files; resumed transcripts replay history read-only in the same rendered format in interactive terminals (plain text for non-TTY), without re-executing tools or restoring approvals.

### 🛠️ Built-in Tools

| Tool | Purpose | Confirmation |
|---|---|---|
| `Glob` | Find workspace files by glob pattern (up to 100, newest first) | No |
| `Grep` | Search workspace file contents by regex with path/type filters, output modes, and context | No |
| `Read` | Read a workspace UTF-8 file by line range with numbered lines (2000-line default) | No |
| `Write` | Create or overwrite a workspace file | Yes |
| `Edit` | Replace exact text in a workspace file (optional `replace_all`) | Yes |
| `Bash` | Run local commands through a non-interactive system shell | Yes |
| `count_words` | Count the words in a given text | No |

File tools only operate inside the configured workspace root; path escapes (including `..`, absolute outside paths, and symlink targets outside the workspace) are rejected by the program even after confirmation. The workspace boundary is an application-level restriction, not an OS sandbox. `Bash` runs with the current user's permissions and is not sandboxed: it can access paths outside the workspace, the network, or other system resources, and command side effects are not rolled back. v4.x adds no background tasks, container/OS sandbox, command allowlists or permission rules, or built-in file-deletion/network tools. Modifying an existing file requires reading it first in the current process; if the file changes after it was read, writes are rejected until it is read again (new files do not require a prior read).

### ⚡ Command Execution

- **Claude Code-aligned `Bash` tool**: parameters `command` (required), `timeout` (optional milliseconds; default `120000`, max `600000`, values above max are clamped), and `description` (optional display summary). No working-directory parameter. Defaults can be overridden via `BASH_DEFAULT_TIMEOUT_MS`, `BASH_MAX_TIMEOUT_MS`, and `BASH_MAX_OUTPUT_LENGTH` (capped at `150000`).
- **Session cwd**: starts at the fixed workspace root and persists across successful commands while the directory remains inside the workspace; leaving/invalid cwd resets to the workspace root with `Shell cwd was reset to <root>`. Failed/timed-out commands do not update cwd; shell variables, aliases, and functions do not persist; cwd is runtime state and is not saved in sessions.
- **Non-interactive execution**: stdout/stderr are captured separately, cleaned, merged as plain text for the model, and capped at `30000` characters with `... [N lines truncated] ...`; empty successful output becomes `(Bash completed with no output)`.
- **Timeouts and exit codes**: timeouts terminate the process group (`SIGTERM`, grace, then `SIGKILL`) and return `Command timed out after <seconds>s` with partial output; non-zero exits return `Exit code <N>` plus output, except documented exit-1 interpretations for search/diff/test commands (`No matches found`, `Files differ`, `Condition is false`, etc.).
- **Per-call approval**: prompts show the summary (`description` or default) and full command without truncation; default deny, optional denial feedback, no “don't ask again” or session-level authorization. Command output and metadata are not added to session files.
- **User shell mode (`!`)**: pressing `!` at an empty prompt switches to Claude Code-style shell mode (`! ` prompt in magenta, colored rules, `! shell mode` hint; `Backspace`/`Esc`/`Ctrl+U` exits on empty input); commands execute directly without model approval, share the same session cwd and execution policy as `Bash`, render `! <command>` with a `⎿` result block, record tagged context in history, and auto-query the model. The latest shell output is expanded; starting the next `!` folds the previous block above the fold (3 lines, or 4 when one line overflows, plus `… +N lines (ctrl+o to expand)`), and `Ctrl+O` toggles transcript expansion. Shell context is saved and replayed read-only.

### 🧠 Sessions & Context

- **Auto-saved UUID sessions**: each run creates a UUID session by default and saves after every turn with a versioned JSON file written via temp file + atomic replace.
- **Resume like Claude Code**: `--continue` resumes the latest session in the current workspace; `--resume` opens a paginated picker (number, full ID, unique ID prefix, or p/n paging) or accepts a session ID; `--resume <search>` filters sessions by ID/preview; `--fork-session` copies into a new ID; `--session-id` creates a specific UUID.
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
- v4.0.0: executable command Agent with Claude Code-aligned `Bash`, session cwd persistence, user shell mode, and Claude Code-style interactive transcript layout released on 2026-12-27.
- v4.1.0: Claude Code alignment for workspace file tools and CLI, including `Glob`/`Grep`/`Read`/`Write`/`Edit`, `--version`, `/status` version, `--resume` search, exit aliases, Bash environment overrides, and table/confirmation input fixes released on 2026-12-28.

See [ROADMAP v1.0.0](https://github.com/zjykzj/HelloAgent/issues/1), [ROADMAP v2.0.0](https://github.com/zjykzj/HelloAgent/issues/3), [ROADMAP v3.0.0](https://github.com/zjykzj/HelloAgent/issues/4), and [ROADMAP v4.0.0](https://github.com/zjykzj/HelloAgent/issues/5).

---

## 🔧 Development

### 🧪 Testing

Unit tests are driven by scripted fake models (including streaming chunks), fake approvers, fake summarizers, and controlled output streams — no real API calls or real terminal interaction.

```bash
python -m pytest tests/ -v               # all tests (run from project root)
```

### 🧩 Adding a Tool

Create `tools/mytool.py` (function + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`) and import it in `tools/__init__.py`. Workspace file tools receive the fixed workspace root at startup via `register_workspace_tools(workspace_root)` and validate paths with `tools/paths.py`; the `Bash` command tool is registered at startup via `register_command_tools(workspace_root, env=...)` with a sanitized command environment.

### 📚 Documentation

- [Documentation Home](docs/index.md) — two documentation sets (Chinese)
- **Build Agent Course**
  - [Course Overview](docs/build-agent/index.md) — capabilities, architecture, unit principles, and testing
  - [01 Minimal Agent](docs/build-agent/01-minimal-agent/index.md) — minimal runnable Agent
  - [02 Workspace Agent](docs/build-agent/02-workspace-agent/index.md) — workspace file tools, confirmation, and path boundaries
  - [03 Memory Agent](docs/build-agent/03-memory-agent/index.md) — sessions, persistence, and context compaction
  - [04 Command Agent](docs/build-agent/04-command-agent/index.md) — command execution, cwd persistence, timeout/output limits, and approval
- **HelloAgent Handbook**
  - [Handbook Overview](docs/handbook/index.md) — capability map and latest-release usage
  - [Capability Map](docs/handbook/capabilities.md) — capability landscape and version roadmap
  - [Usage Guide](docs/handbook/usage.md) — latest release installation, configuration, behavior, and boundaries
- [Architecture and Contracts](specs/architecture.md) — design decisions and specifications
