# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **Two-book documentation structure**: split documentation into the Build Agent course and the HelloAgent handbook (capability map and latest-release usage), and restore the book-style documentation site with navigation, favicon, and layout improvements.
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
