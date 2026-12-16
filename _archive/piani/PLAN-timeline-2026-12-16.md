# Timeline ranges

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

1. Extend src/protocol.ts and src/worker.ts with validated rolling windows (24 hours by default, 7 days, 30 days or unbounded). Apply the same window to totals, available agents and results. Keep URL search independent and SQLite read-only.
2. Update src/panel.tsx and src/testi.ts with a persisted range, localized empty states, year-aware dates and navigation beyond 200 matches. Reset pagination on filter changes.
3. Exercise boundary dates, invalid inputs, pagination and persistence in the worker and panel tests. Compare query times with synthetic data, check Orca rendering, then update the manifest, README files, screenshots and changelog. No collector migration.

## Esito

All four ranges verified through the running Orca worker on 16 December 2026. All 37 tests passed. Four Orca check scenarios rendered without warnings or errors. The test database covers cutoff timestamps, previous years and a second page.

Local performance sample, 16 December 2026. Node 26.14.0, SQLite in memory, 100,000 synthetic actions one minute apart, 17 agents, every 29th action an error, timestamp index. Median of seven measured calls after a warm-up, first Problems page, excluding UI and database setup. The previous worker with the cutoff expanded to include the same rows took 140 ms. The new all-time query took 40 ms. These timings do not predict disk or UI latency.
