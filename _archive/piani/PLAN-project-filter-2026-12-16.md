# Project and workspace filters

> **Ultimo aggiornamento:** 16 dicembre 2026 · **da:** Codex (su mandato Giovanni)

1. Use only recorded action metadata in src/worker.ts. Prefer an Orca workspace or worktree path, fall back to the working directory. Group sibling checkouts in the conventional code and Orca workspace directories. Keep other directories separate. Support missing metadata and old schemas without database changes.
2. Extend src/protocol.ts, src/panel.tsx and src/testi.ts with linked selectors in English and Italian. Reset the workspace on project change and pagination on either change. Keep location filters in memory. Apply filters before counting and paging.
3. Test ambiguous names, missing data, old databases, query combinations and page boundaries. Verify the running worker through counts, render the panel on synthetic data and update both READMEs and the changelog.

## Esito

On 16 December 2026 all 42 plugin tests passed, TypeScript reported no errors and four Orca check scenarios rendered cleanly. In one local all-time sample the sum of workspace counts matched the project count. Both README screenshots show synthetic actions. No changes were made to the database or collector.
