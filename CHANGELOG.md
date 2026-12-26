# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **v1.0 minimal agent**: configuration loading, non-streaming Function Calling client, tool contract and gateway, pure-computation `count_words` tool, guarded Agent loop with rollback, and interactive CLI.
- **v1.0 development checkpoints**: `v0.1.0`–`v0.7.0` tags document the staged build-up to the first standalone release.

### Changed

- **Minimal agent alignment**: aligned v1.0 with the course's minimal agent topic by replacing file tools with `count_words`, simplifying settings and contracts, and adding gateway-level truncation.
- **CLI presentation polish**: show a startup header with model and working directory, use a concise `› ` prompt, add spacing between replies and prompts, style the prompt on color-capable TTYs, and clear redundant prompt lines on empty input.
- **README refresh**: clarified the Claude Code-inspired minimal agent CLI positioning, refreshed badges and v1.0 tool boundaries, and expanded setup, status, and documentation guidance in both English and Chinese READMEs.
- **Learning guide module restructure**: reorganized the course around eight core Agent units—model, instructions and context, tools and actions, orchestration and runtime, execution environment, state and memory, guardrails and safety, observability and evaluation—with unified templates, refreshed overview and navigation, and OpenAI/Anthropic source references.
- **Clean v1.0 rebuild** (breaking): rebuilt as an independently runnable minimal Agent program with in-memory history and explicit v1.0 specs/contracts.

### Removed

- **Former v1–v3 prototype features** (breaking): removed streaming/events, permission prompts, Bash/Write/Edit tools, session persistence, context compaction, and project memory injection.

### Fixed

- **CLI terminal line editing**: load GNU readline in interactive mode and pass the prompt through input so arrow keys move the cursor instead of inserting raw escape sequences into messages.
- **CLI terminal input decoding**: recover UTF-8 input decoded with surrogateescape (and replace unrecoverable bytes) before calling the Agent instead of rejecting it with an encoding error.
- **Documentation Mermaid rendering**: handle both `<pre class="mermaid">` and `<pre><code class="language-mermaid">` fences in the book theme override so flowchart and sequence diagrams render.
