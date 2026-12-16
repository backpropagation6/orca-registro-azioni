# Delegation history

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

1. Index links using Claude subagent toolUseId and same-session Agent or Task calls. For Codex require the child thread parent metadata and a unique recorded start for that thread. Never infer assignments from time, text, wait events or agent names. Keep prompts and results out of the index.
2. Add read-only parent and child navigation in the action detail with bounded pages, localized labels, safe back navigation and old registry compatibility. Reject self-links and cycles.
3. Exercise real ingestion using synthetic data, check worker and panel tests, TypeScript and Orca renders. Document limits and verify the host collector separately.

## Esito

On 16 December 2026 the full collector suite passed 81 tests. After refining incremental link maintenance, all 11 ingest tests passed again. The plugin passed 44 tests and four Orca rendering scenarios. The live worker traversed parent and child links in both runtimes. Nested chains, ambiguous starts, cycles, pruning and paging were checked on synthetic data. The screenshot uses a sample database.
