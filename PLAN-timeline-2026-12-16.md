# Timeline ranges

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

1. Extend src/protocol.ts and src/worker.ts with validated rolling windows (24 hours by default, 7 days, 30 days or unbounded). Apply the same window to totals, available agents and results. Keep URL search independent and SQLite read-only.
2. Update src/panel.tsx and src/testi.ts with a persisted range, localized empty states, year-aware dates and navigation beyond 200 matches. Reset pagination on filter changes.
3. Exercise boundary dates, invalid inputs, pagination and persistence in the worker and panel tests. Compare query times with synthetic data, check Orca rendering, then update the manifest, README files, screenshots and changelog. No collector migration.
