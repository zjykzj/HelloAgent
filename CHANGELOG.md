# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Session persistence foundation**: versioned JSON session files with session name validation, workspace binding, message validation, and atomic save/load (`SessionError`); CLI wiring follows in later checkpoints.
- **Session and context configuration**: `HELLOAGENT_SESSION_DIR` and `HELLOAGENT_CONTEXT_CHARS` settings with validation and defaults.
- **Context compression unit**: `ContextManager` estimates character budgets, summarizes older complete turns while preserving tool-call pairing, batches long summary inputs, caches summaries, and falls back to deterministic trimming when summary generation fails.
- **Agent and startup session integration**: `Agent` loads initial history, builds model context through `ContextManager`, and exposes a conversation snapshot; startup wires session loading, budgeted context management, and model-backed summarization while preserving rollback and max-rounds behavior.
- **CLI session interaction**: `--session NAME` loads and resumes sessions, displays a session label, saves the conversation after each turn, and reports session load/save errors without corrupting stored files.
- **Course topic 03**: memory Agent course under `docs/03-memory-agent/` with session persistence, context compaction, seven-unit architecture, test matrix, and acceptance checklist.
- **Claude Code-style session management**: default auto-saved UUID sessions in workspace-scoped directories, `--continue`, `--resume` picker or ID, `--fork-session`, `--session-id`, and `--no-session-persistence`; removes custom `--session NAME`.
- **Token accounting and context usage display**: approximate token budget (`HELLOAGENT_CONTEXT_TOKENS`), model usage parsing, per-turn usage vs threshold line, 80% warning, and compaction/fallback labels.
- **Persistent compaction and slash commands**: session format v2 stores a compaction checkpoint (covered count + summary) without deleting raw messages; `/compact` manually compacts and saves immediately; CLI handles `/help`, `/status`, `/compact`, `/exit`, `/quit` locally.
- **Live-format resumed transcript**: resuming, continuing, or forking an existing session replays prior conversation before the prompt in the same format as an uninterrupted session — prompt-prefixed user messages and final assistant replies only, without titles, role labels, tool-call/result lines, or compaction summaries; display stays read-only and never re-executes tools.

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
