# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Initial HelloAgent project**: a from-scratch conversational agent (DeepSeek FC + tool gateway + CLI REPL) with dual-track layout, SDD contract specs, and a version roadmap.

### Changed

- **Default DeepSeek model is now `deepseek-flash`**: the project's default `DEEPSEEK_MODEL` and Maestro config switched from `deepseek-v4-pro`; override it with the `DEEPSEEK_MODEL` environment variable.
