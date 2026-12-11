# Changelog

## 0.1.0, 11 December 2026

First public version.

- Panel: read-only timeline of the last 24 hours (problems first), search of the actions that opened a URL, detail of each action; Italian and English, following Orca's locale.
- Collector: Claude Code hook (`PostToolUse`, `PostToolUseFailure`), `ingest.py` for Claude Code transcripts and Codex sessions, `install.py` with diff, backup, lock and uninstall, optional macOS LaunchAgent.
- Secret masking before anything is written, fail-closed if the masking library or the pattern list does not load; environment files are reduced to their name.
- Hardening from six review passes: see [docs/security-review.md](docs/security-review.md).
