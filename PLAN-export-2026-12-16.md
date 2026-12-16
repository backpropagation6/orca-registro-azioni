# Filtered CSV and JSON export

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

1. Reuse the timeline filter builder and validation in the read-only worker. Prepare all filtered actions in a single SQLite snapshot. Include recorded targets, URL list, project and workspace labels, and parent IDs. Keep raw input and storage paths out of the export.
2. Offer CSV and JSON in the timeline. Require an explicit press to open Orca's save dialog. Protect spreadsheet cells, handle cancellation and size limits without partial downloads, and invalidate prepared data when filters change.
3. Exercise large multi-page results, escaping, filters, errors, cancelled and saved dialogs with the test host. Check rendering, TypeScript and synthetic file round trips. Update both guides and the changelog.
