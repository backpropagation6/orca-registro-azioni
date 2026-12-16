# Agent statistics

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

Reuse the existing grouped query to compare all agents and outcomes within the applied period, search, project and workspace. Count every matching action before pagination, including missing agents and outcomes. Sort by non-OK count, then volume and agent name. Add a collapsed, bilingual overview with progressive disclosure and a shortcut to each named agent’s full timeline. Verify the scope, totals, navigation and existing Orca scenarios. Document the distinction between non-OK actions and errors.

## Esito

Implemented the bilingual comparison and timeline shortcut. All 52 tests passed. TypeScript and five Orca scenarios passed. A live read-only worker request confirmed that per-agent totals and non-OK counts matched the timeline, and each outcome breakdown summed to its agent total.
