# Faster literal timeline search

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

Measure a SQLite FTS5 trigram candidate index for stored targets and primary URLs. Keep the existing literal test as the final authority and include secondary URLs without per-action lookups. Preserve short strings, punctuation, ASCII case behavior, scopes, statistics, pages and exports. Keep reads compatible with old registries and SQLite builds without trigram support.

Check backfill, subsequent writes, deletes, rollback and result equivalence. Compare common and rare searches on synthetic history up to one million actions and verify the installed reader. Document storage and compatibility tradeoffs.
