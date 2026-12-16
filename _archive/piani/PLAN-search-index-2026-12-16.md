# Faster literal timeline search

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

Measure a SQLite FTS5 trigram candidate index for stored targets and primary URLs. Keep the existing literal test as the final authority and include secondary URLs without per-action lookups. Preserve short strings, punctuation, ASCII case behavior, scopes, statistics, pages and exports. Keep reads compatible with old registries and SQLite builds without trigram support.

Check backfill, subsequent writes, deletes, rollback and result equivalence. Compare common and rare searches on synthetic history up to one million actions and verify the installed reader. Document storage and compatibility tradeoffs.

## Esito

Implemented the optional external-content trigram index with transactional backfill and maintenance triggers. The worker verifies literal matches, checks secondary URLs separately and retains the time index for narrow windows. For dense results it reads the first page in timestamp order. No new plugin permissions.

All 55 plugin tests, 83 collector tests, five Orca scenarios and TypeScript passed. SQLite quick_check and FTS integrity-check passed. Six live Orca responses matched before and after the migration, excluding generation times.

Apple M5 and Node 26.14.0, one million synthetic actions over 180 days, medians of five warm alternating worker requests against 75cb70f, excluding UI. Full-history git search dropped from 817.3 to 398.3 ms, a single matching path from 1445.6 to 103.6 ms and an absent term from 1432.9 to 18.5 ms. The 24-hour git case measured 6.6 and 6.7 ms. The synthetic index added 63 MiB. Size and timing depend on the data.
