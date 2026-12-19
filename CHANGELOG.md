# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Claude Code-style CLI foundation**: local slash commands (`/help`, `/clear`, `/status`, `/compact`, `/exit`), streaming output, Ctrl+C interrupt, `-p/--print` mode, `--verbose`, `--yes`, `--continue`, and `--resume`.
- **Basic coding tools with permissions**: `Bash`, `Read`, `Write`, `Edit`, `Glob`, and `Grep`; read-only tools run automatically while side-effect tools prompt for allow once / always / deny.
- **Session persistence and context management**: JSONL sessions, `CLAUDE.md` project memory injection, and `/compact` summarization.

### Changed

- **Docs split into Learning Agent and Hands-on Agent**: the theory book covers five concept layers with self-test answers, the practice book only documents completed v1.0–v3.0 milestones, and the CLI version is now 3.0.0.
- **Documentation site theme**: replaced MkDocs Material with the book-style `mkdocs-smzhbook-theme`, adding warm paper styling, per-book navigation, a cover-style homepage, search, dark mode, and Mermaid support.
- **Project structure and positioning** (breaking): reframed as a mini Claude Code CLI learning project; moved core code to the `helloagent/` package, tests to `tests/`, and consolidated architecture/decisions in `specs/architecture.md`.
- **LLM client**: switched to streaming responses and unified `LLMError` classification with friendly messages.

### Removed

- **Arithmetic placeholder tools and dual-track scaffolding** (breaking): removed add/subtract/multiply/divide tools, the `scratch/` package, and the empty `framework/` and `web/` placeholder directories.
