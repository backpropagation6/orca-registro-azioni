# Timeline search

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

1. Extend the timeline protocol and read-only worker with a bounded literal substring filter for recorded targets and primary and secondary URLs. Apply it to counts and rows before pagination.
2. Add a localized search field with submit and clear in the timeline. Keep queries in memory only. Preserve period, agent and outcome filters and the separate URL provenance view.
3. Test matching, multiple URLs, pagination, invalid input and UI state. Check TypeScript and Orca renders. Document scope and masking limits in both READMEs and the changelog.

## Esito

39 tests passed on 16 December 2026. TypeScript checked cleanly and four Orca render scenarios passed. The running worker returned matches for a common term and zero for a synthetic absent term. README images use synthetic data.
