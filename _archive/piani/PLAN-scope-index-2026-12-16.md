# Indexed project and workspace filters

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

Create a SQLite index on the folder, Orca metadata and time during normal collector schema setup. Keep the existing scope resolver and hashed filter IDs in the read-only worker. Discover indexed contexts with bounded seeks and check the active time and search window before populating both menus. Restrict aggregation and page/export reads to selected contexts. Fall back to the existing query for older databases and high cardinality.

Compare results and menus with the legacy path, check migration and query plans, then repeat the synthetic filtered benchmarks. Verify the local installation and document the update.

## Esito

Added a composite SQLite index and bounded context lookups. Small time windows below 20,000 actions use the existing aggregation because enumerating contexts cost more on the local registry. More than 400 raw context pairs also trigger the original query. The index is maintained by SQLite.

All 54 plugin tests, 81 collector tests, five Orca check scenarios and TypeScript passed. The migration test confirmed indexed lookup. The live registry passed SQLite quick_check and produced identical menu and action results.

Synthetic Apple M5 measurements on Node 26.14.0, five warm worker requests per case, excluding UI. One million actions spread across 180 days, ten projects, four workspaces each. Median full-history project filtering went from 1,399.5 to 283.5 ms, and a workspace within that project from 1,403.5 to 40.7 ms. Database size increased from 428 to 560 MiB. Timing and storage depend on the distribution and length of metadata.
