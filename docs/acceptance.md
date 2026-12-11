# Acceptance run, 10 December 2026

From-scratch run of the whole chain (hook, ingest, panel) in a temporary home. It records what was run, what happened, and what was simulated rather than run for real. No personal data is recorded here; the only secret used is a fake token built from pieces, and the results below give counts, never values.

Setup: Python 3.9.6, macOS, Orca CLI 1.4.304, repository at commit `d443540` plus the changes of this commit. Every collector command ran with `HOME` and `CLAUDE_CONFIG_DIR` pointing at a fresh temporary folder, no `ORCA_*` variables, and a stub `launchctl` first in `PATH` that only writes a marker file.

## Results

| # | Step | How | Result |
| --- | --- | --- | --- |
| 1 | Install the plugin in Orca | not run | see "Not run" below |
| 2a | `python3 collector/install.py --dry-run` | run | exit 0, settings file unchanged, no backup |
| 2b | `python3 collector/install.py` with `y` on stdin | run | exit 2 ("No terminal to ask for confirmation"), nothing written: the question needs a terminal |
| 2c | `python3 collector/install.py --yes` (confirmation simulated by the flag) | run | exit 0, hook registered for `PostToolUse` and `PostToolUseFailure` (matcher `*`, async, timeout 5), 1 backup, unrelated setting kept |
| 2d | the same command again | run | exit 0, still 1 entry (idempotent) |
| 2e | `python3 collector/install.py --dry-run --launchagent` | run | exit 0, plist and `launchctl` commands printed, stub `launchctl` not called |
| 2f | Four tool calls: `Bash` with the fake secret, `WebFetch`, a failing `Bash` (`PostToolUseFailure`), `Read` of a `.env` file | **simulated**: the hook command from the generated settings was run with the JSON payload Claude Code sends, not by a real `claude -p` | 4 of 4 exit 0 with empty stdout; 4 lines in the hook JSONL, file mode 600 |
| 3a | Fake secret in the command, in the JSONL | run | 0 occurrences of the secret, 1 mask (`<mascherato>`) |
| 3b | `python3 collector/ingest.py` | run | exit 0, "registry holds 4 actions", database in the temporary home, mode 600 |
| 3c | Fake secret in the database and in every file of the state folder | run | 0 occurrences |
| 3d | Rows by outcome | run | `ok` 3, `errore` 1; 1 agent; 1 row with a masked target; 2 rows of URLs; the `.env` row stores the file name only |
| 4 | Panel queries on the produced database (timeline window, agents, who opened `api.example.com`, one detail), `sqlite3 -readonly` | run | all exit 0; 4 actions in the window, 1 agent, 1 opener, 1 detail row |
| 5 | `orca plugin check .` with `REGISTRO_CHECK_DB` set to that database | run | ok; scenario "db from the collector" renders 4 list items on the real worker, view "All 4", the masked marker appears in a row title, 0 occurrences of the secret; 0 issues and 0 warnings in all 4 scenarios |
| 6 | Panel language | run | `orca plugin test .`: 29 tests, 29 pass, including the same screen with locale `en-US` (English texts, `lingua: en` sent to the worker) and `it-IT` (Italian texts, `lingua: it`) |
| 7 | `python3 collector/install.py --uninstall --yes` | run | exit 0, settings equal to the original, stub `launchctl` not called |
| 8 | Hook cost | run | see below |

## Hook cost

The hook command was run as Claude Code runs it (`sh -c`, payload on stdin), alternating with an empty Python start-up as a baseline, 20 pairs. The session only waits for Python start-up and reading the payload; masking and writing are done by a detached child.

- Hook: mean 60.6 ms, median 59.6 ms, max 68.3 ms.
- Empty Python: mean 56.7 ms, median 55.4 ms.
- Median overhead over an empty interpreter: 4.2 ms.

[own measurement, N=20 pairs, one run on a laptop under light load; an earlier run of the same script gave a median overhead of 2.9 ms]

## Not run, and why

- **Installing or loading the plugin inside Orca.** `orca plugin install` and `orca plugin dev load` act on the running Orca host, which is not selected by `HOME`. No environment variable that isolates it was found, so nothing was installed or loaded, to leave the host's plugins untouched. The panel was exercised instead with `orca plugin test` and `orca plugin check`, which run the real worker and panel code against a database file. What remains to do by hand, in Orca: install the plugin, approve it, open the panel from the right sidebar, check it shows the rows after `ingest.py`, and check it follows Orca's language setting.
- **A real `claude -p` session.** It needs authentication that a temporary config folder does not have. The hook payload was simulated; its shape follows the documented `PostToolUse` input (session id, transcript path, tool name, tool input, tool use id).
- **Codex.** `ingest.py` reads Codex rollouts and the tests cover it with synthetic files; no real Codex session was used.
- **A real LaunchAgent.** `launchctl` ignores `HOME`, so only dry-runs and a stub were used.

The security reviews that followed this run, with each finding, its fix and its regression test, are in [security-review.md](security-review.md).
