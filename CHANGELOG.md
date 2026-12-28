# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [4.1.0] - 2026-12-28

### Added

- **Claude Code-aligned file tools**: built-in workspace tools are now `Glob`, `Grep`, `Read`, `Write`, and `Edit` with Claude Code input schemas, absolute `file_path` values, line-numbered `Read` output, `Grep` output modes/context/filters, `Edit` `replace_all`, and diff metadata for successful writes/edits.
- **CLI alignment**: add `-v`/`--version`, show the version in `/status`, support `--resume <search>` session filtering by ID or preview, and accept `:q`, `:q!`, `:wq`, and `:wq!` as exit aliases.
- **Bash environment overrides**: honor `BASH_DEFAULT_TIMEOUT_MS`, `BASH_MAX_TIMEOUT_MS`, and `BASH_MAX_OUTPUT_LENGTH` (capped at 150000 characters) when explicit execution policy values are not provided.

### Changed

- **File tool interactions**: existing files must be read with `Read` before `Write`/`Edit`; renderer summaries, approval previews, system prompt guidance, and history replay use the aligned tool names and parameter shapes.
- **v4.1.0 documentation**: update the usage guide, capability map, and README release status for the Claude Code alignment release.

### Fixed

- **Markdown table alignment**: table column widths now use rendered visible text, keeping borders aligned when cells contain bold text, inline code, or ANSI styling.
- **Interactive confirmation input**: the raw line editor now restores the terminal's normal mode while the agent runs, so confirmation answers echo correctly and subsequent tool output starts on a new line.

## [4.0.0] - 2026-12-27

### Added

- **Bash command execution**: add the Claude Code-aligned `Bash` tool with non-interactive shell execution, session cwd persistence/reset, timeout clamping and process-group cleanup, 30000-character output truncation, exit-code interpretations, sanitized command environment, and non-sandbox boundaries.
- **Bash approval and terminal rendering**: approval requests carry the full untruncated command with description-based summaries; interactive terminals render `Bash(...)` headers, output summaries, truncation, failures, and read-only history replay.
- **User shell mode**: `! <command>` executes a local command directly without model approval, shares the session cwd with `Bash`, renders a `!`/`⎿` block, records tagged command/output context, and auto-queries the model; saved history replays it read-only.
- **Interactive shell prompt and transcript folding**: `!` at an empty prompt switches to a magenta `! ` shell-mode prompt with `! shell mode` hint; the latest shell output stays expanded while starting the next `!` folds the previous block above the fold (3 lines or 4 with one overflow, plus `… +N lines (ctrl+o to expand)`), and `Ctrl+O` toggles transcript expansion.
- **Command execution course topic**: added the v4.0 Build Agent topic and Claude Code-aligned specs; the capability map now records v4.0 as implemented and released.

### Changed

- **Agent loop for Bash**: the system prompt includes Bash usage and non-sandbox rules; string tool results are sent to the model as raw text, and command failures, timeouts, and denials remain business results without rolling back side effects.
- **Gateway result limit**: raise the built-in tool result cap from 12000 to 30000 characters to match the Bash inline output limit.
- **Interactive transcript layout**: align interactive output with Claude Code by separating top-level blocks with one blank line, showing a transient working status during requests, rendering per-round `  Thought for <duration> (ctrl+o to expand)` timing summaries and a per-turn `✻ <Verb> for <duration> · done <h:mm AM/PM>` status, and preserving spacing in history replay and transcript redraws.
- **v4.0.0 documentation**: update the handbook usage guide, capability map, and README release status for Bash command execution, user shell mode, and Claude Code-style interactive layout.

## [3.2.0] - 2026-12-27

### Added

- **Agent process events**: `Agent.chat()` accepts an optional read-only event callback with model request start/end, text deltas, and tool call start/end events carrying names, arguments, results, actual durations, and approval status; callback errors are isolated and events never enter history or session files.
- **Streaming model responses**: `LLMClient.stream()` consumes text deltas and assembles streamed tool-call fragments into the same complete reply and history shape as non-streaming calls, with unified error wrapping and whole-turn rollback on failure.
- **Terminal process rendering**: interactive terminals show model waiting/elapsed status, `● Tool(args)` headers, `⎿` result summaries, safe `… +N lines` truncation, and file diffs for successful `write_file` / `edit_file` calls.
- **Streaming Markdown rendering**: a pure-Python renderer handles headings, bold text, inline code, fenced code blocks, lists, and aligned tables (including wide CJK characters) without adding dependencies.
- **Terminal degradation**: non-TTY, redirected, injected, or `TERM=dumb` output prints only plain final text; `NO_COLOR` disables ANSI styles while keeping readable structure; process events, timings, diffs, and colors are never persisted.
- **Tool display metadata**: `ToolResult.metadata` carries diff inputs for successful file writes/edits without being serialized to the model or stored in history.
- **Rendered resumed transcript**: interactive terminals now replay saved history with the same Markdown assistant rendering and read-only tool call/result blocks as live turns; non-TTY output stays plain text and no historical timing or approval data is fabricated.
- **Claude Code-style terminal layout**: interactive sessions show a three-line startup banner with a HelloAgent `HA` icon, a `❯` prompt frame with upper/lower horizontal rules, `●` assistant response bullets, and boxed Markdown tables.
- **Read-only context breakdown**: `/context` reports approximate usage for system prompt, tools, summary, conversation messages, remaining budget, and latest actual prompt tokens without calling the model or triggering compaction.

### Changed

- **Interactive CLI output**: normal interactive sessions stream model text, render process blocks and Markdown, and fall back to the complete response when no deltas were emitted; non-interactive output remains plain final text.
- **Documentation boundaries**: course topics anchor major-version Agent capability scopes (v3.x refinements such as terminal rendering do not rewrite the Build Agent course); detailed contracts live in specs and capability/usage docs record product changes.
- **Quieter context notices**: normal turns no longer print raw `上下文:` usage lines; threshold warnings appear once until usage drops or `/compact` succeeds, while automatic compaction and fallback trimming emit short notices.
- **Status and compact output**: `/status` no longer duplicates context usage or actual input tokens, and `/compact` succeeds with `已压缩上下文。` without an extra usage line.
- **Documentation structure**: split documentation into the Build Agent course and the HelloAgent handbook (capability map and latest-release usage), and restore the book-style documentation site with navigation, favicon, and layout improvements.
- **Reproducible documentation builds**: pin MkDocs, theme, and extension versions and keep theme overrides under `docs/` while excluding them from generated site output.
- **Focused sidebar navigation**: keep only the active documentation branch expanded, allow section titles to toggle individually, and scroll the active item into view after navigation.

## [3.1.0] - 2026-12-27

### Added

- **Approval previews and denial feedback**: confirmation prompts show truncated content or edit previews, and `n <reason>` rejects a write with feedback forwarded to the model.
- **Richer workspace file tools**: `list_files` supports recursive glob-filtered listing, `read_file` returns line-numbered entries, and `search_text` supports regex and path filtering.
- **Read-before-edit file protection**: modifying an existing workspace file requires a prior read in the current process and fails if the file changed afterward.
- **Focused manual compaction**: `/compact <instructions>` passes optional focus guidance into the summary request while keeping checkpoint behavior unchanged.
- **Cancellable requests**: Ctrl+C during an Agent request or `/compact` cancels the operation, rolls back incomplete turn history, and returns to the prompt while keeping the existing checkpoint.
- **Richer session picker**: the `--resume` picker paginates sessions with created/updated metadata and previews, supports p/n page navigation, and accepts unique session-ID prefixes.

### Changed

- **Context usage display**: context usage now formats token counts with thousands separators and rounds percentages, with CLI warning text and documentation aligned.
- **Status actual token usage**: `/status` shows the latest actual prompt-token count when the model response provides it.
- **Atomic workspace writes**: `write_file` and `edit_file` write through a same-directory temp file and atomic replace, preserving existing content on failure.
- **Earlier auto-compaction**: automatic compaction now triggers at 80% of the context budget, stops once usage drops below the threshold, and keeps the original view when summarization fails below the hard budget.

## [3.0.0] - 2026-12-27

### Added

- **Automatic UUID sessions**: each run creates an auto-saved UUID session stored per workspace under `~/.helloagent/sessions` (`HELLOAGENT_SESSION_DIR` overrides the root) as versioned JSON (v2, backward-readable v1) with full messages, an optional compaction checkpoint, message pairing validation, and atomic replace writes.
- **Claude Code-style session resume**: `--continue` resumes the latest workspace session, `--resume [SESSION_ID]` picks or loads a session, `--fork-session` copies into a new ID, `--session-id UUID` names a new session, and `--no-session-persistence` stays ephemeral; resumed sessions replay prior conversation in live conversation format.
- **Context budget and usage display**: approximate token budget via `HELLOAGENT_CONTEXT_TOKENS` (default 32000), optional model usage parsing, per-turn usage against the threshold, an 80% warning, and compaction/fallback labels.
- **Automatic context compaction**: `ContextManager` summarizes older complete turns while preserving tool-call/result pairing, batches long summaries, persists a compaction checkpoint without deleting raw messages, and falls back to deterministic trimming when summarization fails.
- **Manual compaction and slash commands**: `/compact` manually compresses and persists the checkpoint immediately; `/help`, `/status`, `/exit`, and `/quit` are handled locally without being sent to the model.
- **Agent and startup session integration**: `Agent` loads initial history, builds model context through `ContextManager`, exposes history, compaction, and usage snapshots, and keeps rollback, max-rounds, and approval semantics; startup wires the session context manager and summarizer.
- **Course topic 03**: memory Agent course under `docs/03-memory-agent/` covering automatic sessions, resume, context compaction, live-format transcript replay, seven-unit architecture, test matrix, and acceptance checklist.

## [2.0.0] - 2026-12-26

### Added

- **Workspace file tools**: `list_files`, `read_file`, `search_text`, `write_file`, and `edit_file` operate only inside a configured workspace root, with per-call user confirmation before writes and failure results for path escapes.
- **Permission and approval unit**: `ToolSpec.requires_approval`, a default-deny approver interface, and interactive terminal confirmation using `ApprovalRequest` / `ApprovalDecision` contracts.
- **Workspace and confirmation CLI**: `--workspace` and `HELLOAGENT_WORKSPACE` select the workspace root; startup displays it, and confirmation prompts default to deny.
- **Course topic 02**: workspace Agent course under `docs/02-workspace-agent/` with six-unit architecture, glossary, test matrix, and acceptance checklist.

### Changed

- **Agent facade and loop**: `Agent` accepts `workspace_root` and `approver`; write-tool denials become paired failed tool results (`approval="denied"`) without rollback, while existing `count_words` behavior remains compatible.
- **Configuration and startup**: `Settings.workspace_root` is resolved and validated at startup; startup assembly registers workspace tools, creates the model client, and injects the terminal approver.

## [1.0.0] - 2026-12-26

### Added

- **v1.0 minimal agent**: runnable CLI agent with minimal configuration, non-streaming Function Calling, pure-computation `count_words` tool, guarded Agent loop with rollback, and interactive CLI.
- **Build Agent course**: independent course under `docs/` covering minimal Agent architecture, five unit principles, glossary, testing, and the root `USAGE.md` guide.
- **Specs and tests**: v2.0 interface/module specs and 71 fake-LLM unit tests covering config, model client, tool gateway, Agent loop, and CLI.

### Changed

- **Course and code alignment**: aligned HelloAgent with the course's minimal agent topic, replacing file tools with `count_words`, adding gateway-level result truncation, and unifying `ModelReply`, `schemas()`, `max_rounds`, and `ToolCallRecord.call_id`.
- **Repository documentation**: refreshed README files, CLAUDE.md, and USAGE.md, and removed links to retired course paths.

### Removed

- **Former v1–v3 prototype features** (breaking): removed streaming/events, permission prompts, Bash/Write/Edit tools, session persistence, context compaction, and project memory injection.
- **File tools**: removed `Read`, `Glob`, and `Grep` from the minimal v1.0 release.

### Fixed

- **CLI terminal line editing**: load GNU readline in interactive mode and pass the prompt through input so arrow keys move the cursor.
- **CLI terminal input decoding**: recover UTF-8 input decoded with surrogateescape before calling the Agent.
- **Documentation Mermaid rendering**: handle both `<pre class="mermaid">` and `<pre><code class="language-mermaid">` fences.
