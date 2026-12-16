# Changelog

## Unreleased

- Accelerate literal timeline searches across full history with an optional SQLite FTS5 trigram index. Re-run the collector to build it.
- Speed up project and workspace filters with a composite SQLite index. Run the updated collector once to index existing actions.
- Compare action totals and outcomes by agent across all matching pages, then open an agent’s full timeline.
- Export all filtered timeline pages to local CSV or JSON files through Orca’s save dialog.

- Filter the timeline by a saved custom local date and time range, including the final minute.
- Trace verified Claude Code and Codex delegations from a child action to its callers and back. Run the updated collector to index available history.
- Filter actions by project and workspace using recorded Orca metadata and working directories. Older registries remain readable without migration.
- Search stored commands, file paths and URLs within the timeline. Counts and pages reflect matches. Clearing the search keeps other filters.

- Choose a rolling 24-hour, 7-day or 30-day timeline, or browse all recorded history. Orca remembers the range. URL search remains independent.
- Browse older and newer matches in pages of 200. Previous years appear in dates. The worker now calculates timeline counts in one grouped query.

## 0.1.0, 11 December 2026

First public version.

- Panel: read-only timeline of the last 24 hours (problems first), search of the actions that opened a URL, detail of each action; Italian and English, following Orca's locale.
- Collector: Claude Code hook (`PostToolUse`, `PostToolUseFailure`), `ingest.py` for Claude Code transcripts and Codex sessions, `install.py` with diff, backup, lock and uninstall, optional macOS LaunchAgent.
- Secret masking before anything is written, fail-closed if the masking library or the pattern list does not load; environment files are reduced to their name.
- Shell commands stored in a reduced form by default (program names, subcommands of well-known tools, reserved words and operators); `REGISTRO_AZIONI_COMANDO_INTERO=1` keeps them whole, masked. The hook marks each row with `comando` when the tool input carries a command, so commands of any shell tool are reduced.
- Headers passed with `-H` or `--header` masked unless their name is in a short list of harmless ones, read as the shell reads one word.
- `install.py --codex` adds the hook to Codex as well; on Linux the Orca database path, and a crontab line in the README for the periodic ingest (no scheduler is installed there).
- URL search by host through an index on the reversed host, also on rows written without it.
- Hardening from six review passes and four rounds of review of the pull requests and a targeted fifth reading: see [docs/security-review.md](docs/security-review.md).
