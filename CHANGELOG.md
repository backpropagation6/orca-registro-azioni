# Changelog

## Unreleased

## 0.3.0, 16 December 2026

- Redesign the panel with a collapsible timeline, an activity chart, direct caller labels, project and workspace details, and an Agents tab. Fonts are bundled locally. Existing databases and collector installations keep working.
- The HTML panel starts with default filters and saves subsequent view preferences in Orca. Search terms and workspace paths stay out of those preferences.

## 0.2.1, 16 December 2026

- Fix installation from GitHub by changing the plugin and panel ID to `registro-azioni`. Orca reserves the `orca-` prefix for official plugins.
- Install the panel with `orca plugin install backpropagation6/orca-registro-azioni`. Orca treats it as a new plugin. Review the requested access and reapply any custom database path and hidden path prefixes. The existing database stays in place. Disable the previous panel if you see both.
- Includes all features from 0.2.0. The collector is unchanged from 0.2.0.

## 0.2.0, 16 December 2026

### Explore the action history

- Browse the last 24 hours, 7 days, 30 days, all recorded history or a custom local time range. Orca remembers the range. Move through results in pages of 200.
- Search commands, file paths and primary or secondary URLs. Filter by project, workspace, agent and outcome.
- Follow verified Claude Code and Codex delegations from a child action to its callers and back. Links depend on evidence in the recorded sessions.
- Compare totals and outcomes by agent across all matching pages. Open an agent’s timeline from the comparison.
- Export all filtered pages to CSV or JSON through Orca’s save dialog. Review commands, paths and URLs before sharing.

### Performance and compatibility

- Speed up project and workspace filters with a composite SQLite index and full-history text searches with FTS5 trigrams where available.
- Existing registries remain readable without migration. The panel requests no additional permissions.

### Upgrade from 0.1.0

Update the panel in Orca. Update your separate collector checkout to the same release and run `python3 collector/ingest.py` once from its root to index available delegation history and create the search indexes. If SQLite creates the FTS5 index, all programs writing to that registry need SQLite with FTS5 trigram support. The indexes take additional local disk space.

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
