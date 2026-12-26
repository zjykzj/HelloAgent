# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Workspace root configuration**: `Settings.workspace_root` accepts `HELLOAGENT_WORKSPACE` or an explicit workspace path, validated as an existing directory and resolved to a fixed absolute path.
- **Read-only workspace file tools**: `list_files`, `read_file`, and `search_text` operate only inside a configured workspace root, with bounded results and path-escape rejection.
- **Write tools and approval layer**: `write_file` and `edit_file` require per-call confirmation via `ToolSpec.requires_approval`, `ApprovalRequest` / `ApprovalDecision`, and a default-deny approver policy; denials become paired failed tool results.
- **Workspace CLI and terminal confirmation**: `--workspace` selects the workspace root, startup displays it, and the terminal approver prompts per call with default-deny semantics.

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
