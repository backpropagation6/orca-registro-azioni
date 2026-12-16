# Custom timeline range

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

1. Extend the timeline protocol and worker with a validated local date and time range. Use inclusive minutes and indexed UTC comparisons for both the aggregation and the page query.
2. Add Italian and English inputs, explicit apply, validation and persistent selection. Keep the last applied range on refresh, reset paging on change and preserve the other filters.
3. Check boundaries, invalid dates, DST, persistence, type safety and real worker counts. Update both guides and the changelog.

## Esito

On 16 December 2026 all 47 plugin tests and five render checks passed. TypeScript passed without errors. Compared live worker totals to direct read-only SQLite counts for four ranges including midnight and both Europe/Rome clock transitions. A skipped minute was rejected, and an ambiguous minute resolved to the first occurrence. Inspected the panel screenshot with sample data.
