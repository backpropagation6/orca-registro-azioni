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
| 9 | Private names, grep on the whole tree (README files, docs and sources included) | run | 0 files |
| 10 | Private names in history, `git log -p --all`, count only | run | 37 matching lines in 21 commits, counted after the README rewrite (32 lines in 20 commits before it; the removed README lines count too). History is not rewritten here (it is replaced before the repository is made public) |

## Hook cost

The hook command was run as Claude Code runs it (`sh -c`, payload on stdin), alternating with an empty Python start-up as a baseline, 20 pairs. The session only waits for Python start-up and reading the payload; masking and writing are done by a detached child.

- Hook: mean 60.6 ms, median 59.6 ms, max 68.3 ms.
- Empty Python: mean 56.7 ms, median 55.4 ms.
- Median overhead over an empty interpreter: 4.2 ms.

[own measurement, N=20 pairs, one run on a laptop under light load; an earlier run of the same script gave a median overhead of 2.9 ms]

## Codex review, 11 Dec 2026

An adversarial review of the collector and the worker returned REJECTED with 11 findings (7 major, 4 minor). Each one was reproduced or read in the code, fixed, and covered by a regression test. All tests ran with a temporary `HOME`; `launchctl` was never run (a stub in `PATH` plus `subprocess` mocks), and no real settings file, state folder or Orca data was touched.

| # | Finding | Fix | Test |
| --- | --- | --- | --- |
| 1 | curl credentials survive when attached (`-ualice:X`, `--user=alice:X`, `-bSESSION=X`) | `_CURL_PRE` in `collector/lib/maschera.py` accepts attached short values, `--user=`, and clusters ending in `u`/`b` (`-sSu user:pass`) | `maschera_cases.py`, cases `C1 ...` |
| 2 | `PGPASSWORD='$X'` left readable | a `$` keeps a value only if it is a real reference (`$NAME`, `${`, `$(`) outside single quotes and outside JSON members (`_RIF_VAR`, `_e_variabile`, `lett` in `_sostituisci`) | cases `C2 ...`; the old M6b expectation (a JSON value `$CHIAVE` stays) was reversed on purpose |
| 3 | `ghs_`, `ghu_`, `ghr_` tokens not covered | `gh[pousr]_` in `collector/lib/secret-patterns.grep` and in the fallback list | cases `C3 ghp/gho/ghu/ghs/ghr` through `printf | gh auth login` |
| 4 | content written to `.env` through shell commands kept | `riduci_scritture_env` in `collector/lib/bersaglio.py`: the statement (or the whole command for groups and loops) becomes `<scrittura su file di ambiente: NAME>`; URLs are taken from the reduced text (hook and Codex ingest); README lines narrowed to what is recognized | `collector/tests/test_bersaglio.py`, `test_hook.py::test_environment_files` |
| 5 | existing log file keeps mode 0644, symlinks followed | `collector/hook.py`: `O_NOFOLLOW`, directory must be a real directory owned by us, `fchmod` 0600 on the opened descriptor, file must be ours | `test_hook.py::test_existing_file_is_tightened_to_0600`, `test_symlinks_are_refused` |
| 6 | concurrent edit of `settings.json` overwritten | `collector/install.py`: lock file, re-read under the lock, merge into the fresh content, compare again before the atomic rename (fsync), abort after 3 rounds; backup holds the replaced content | `test_install.py::CodexReviewTest::test_concurrent_change_is_merged_not_overwritten`, `test_change_right_before_the_rename...` |
| 7 | uninstall removed a foreign hook that mentions our path | `is_ours`: exactly two words, a Python interpreter then this `hook.py`. Deviation from "the exact command": the interpreter may differ between install and uninstall, so any `python*` basename is accepted | `test_foreign_command_with_our_path_as_argument_is_not_ours` |
| 8 | symlinked `settings.json` replaced by a regular file | chosen option: refuse (exit 1, message, nothing written) for install, uninstall and dry-run | `test_symlinked_settings_is_refused` |
| 9 | LaunchAgent of another clone removed | `plist_is_ours`: label and `ingest.py` path must match this copy, otherwise the plist is left in place with a message; install does not overwrite another clone's plist either | `test_launchagent_removal_checks_ownership`, `test_launchagent_install_does_not_replace_another_clones_agent` (subprocess mocked) |
| 10 | empty event key lost on uninstall | `original_state` reads the event keys of the oldest backup; `without_hook` gives back an emptied key as `[]` | `test_uninstall_restores_a_preexisting_empty_hook_event` |
| 11 | `chiHaAperto` loaded and sorted every match | `src/worker.ts`: pages of 200 actions walked newest first with a keyset on `(ts, id)`, stops at the 51st valid row | `src/worker.test.ts`, "la ricerca pagina i candidati..." (450 look-alike rows, then 460 real ones) |

Query plan for finding 11, on a database built from the collector's schema (200,000 actions, half of them with a matching URL; SQLite 3.54.0; own measurement, N=1): the three page queries use `SCAN a USING INDEX azioni_ts` (or a `SEARCH` on it) and `SEARCH u ... USING COVERING INDEX sqlite_autoindex_azioni_url_1`, with no `USE TEMP B-TREE FOR ORDER BY`, so nothing is sorted in full. A page of 200 matches took 70 ms for the first page and 32 ms for a later one. The rare-URL case is still a linear scan: a pattern with no match took 766 ms at that size, because `LIKE '%...%'` cannot use an index; memory stays bounded by the page size. Later pages re-walk the index from the start (the `OR` in the keyset condition prevents a range seek), which is cheap per row but not constant.

Results after the fixes: `python3 -m unittest discover -s collector/tests` ran twice in a row, 46 tests each time, all passing, none skipped (the review ran 30 Python tests); `orca plugin test .` 30 passing (29 before, 1 added); `orca plugin check .` exit 0; `gitleaks dir . --redact` reports 4 `curl-auth-user` hits, all on fake `curl -u alice:...` strings in the test files; 0 private names in the tree.

### Second pass (same day)

A second review of commit 750c6fa returned REJECTED with 5 major and 2 minor findings. The three that concerned environment files were source-based in the review (its sandbox blocked the probes); they were reproduced here through `bersaglio_e_url` and the ingest test.

| # | Finding | Fix | Test |
| --- | --- | --- | --- |
| 1 | `--proxy-user`, `-U` credentials | `_CURL_PRE` in `collector/lib/maschera.py` adds `--proxy-user[=]` and `-U` (separated, attached, clustered) | `maschera_cases.py`, `C1 --proxy-user ...`, `C1 -U ...` |
| 2 | `tee -- file`, quoted or hyphenated heredoc delimiters | `_ENV_DESTINAZIONE_RE` allows any options, `--` and earlier files after `tee`; `_HEREDOC_RE` accepts `'ENV-END'`, `"EOF"`, `<<-`, dots and hyphens (`collector/lib/bersaglio.py`) | `test_bersaglio.py::test_tee_options_and_quoted_heredoc_delimiters` |
| 3 | Codex `exec` fallback took URLs from the raw commands | `collector/ingest.py` (custom tool call branch): URLs come from the reduced commands, also when the script has no parsable command | `test_ingest.py` main flow, rollout `rollout-envurl.jsonl` (fails without the fix) |
| 4 | change between the last comparison and `os.replace` | cannot be closed against programs that ignore the lock. The window is now only the comparison followed by the rename (temporary file, backup and state record are prepared before it); the residual race is stated in the installer output, the docstring and README (EN, IT); no preservation is promised | `test_change_right_before_the_rename_is_merged_once_and_aborts_if_it_keeps_changing` (unchanged), output text |
| 5 | database symlink followed, shared folder | `collector/ingest.py` `_prepara_destinazione`: folder must be a real directory owned by us (created 0700), file opened with `O_NOFOLLOW`, regular and ours, `fchmod` through the descriptor, inode re-checked after SQLite opens it; exit 2 with a message | `test_ingest.py::test_database_symlink_and_foreign_folder_are_refused` (symlinked file to another database, symlinked folder, normal creation 0600/0700) |
| 6 | uninstall inferred state from the oldest backup | the install writes `settings.json.registro-azioni-state` (hooks key present, event keys present) for that cycle; uninstall reads it and removes it | `test_install.py::test_original_shape_is_recorded_per_install_cycle` (install, uninstall, add empty event, install, uninstall, and the reverse) |
| 7 | pagination rescanned history, no work budget | `src/worker.ts` `chiHaAperto`: windows of 2,000 actions found by an index range on `(ts, id)` (never rereading earlier rows), at most 25 windows (50,000 actions), then `parziale: true`, shown by the panel (`chiParziale`); README "Limits" | `worker.test.ts` "budget di lavoro", `panel.test.tsx` "ricerca ferma al limite" |

Query plan for finding 7 (same 200,000-action database as above; SQLite 3.54.0; own measurement, N=1): `SEARCH a USING INDEX azioni_ts (ts<?)` plus the covering-index probe on `azioni_url`, no temporary b-tree; a window of 2,000 actions with no match took 27 ms warm, 25 windows 119 ms.

Results after the second pass: `python3 -m unittest discover -s collector/tests` twice in a row, 49 tests each time, all passing, none skipped; `orca plugin test .` 32 passing; `orca plugin check .` exit 0; gitleaks: the same 4 `curl-auth-user` hits on fake test strings; 0 private names in the tree.

Declared limits left after this round: clusters of curl short flags with the value attached (`-sSuuser:pass`); writes to environment files by `sed -i`, `cp` or a destination in a variable; a shell assignment `PASSWORD=$abc123` is read as a variable reference and stays readable.

## Not run, and why

- **Installing or loading the plugin inside Orca.** `orca plugin install` and `orca plugin dev load` act on the running Orca host, which is not selected by `HOME`. No environment variable that isolates it was found, so nothing was installed or loaded, to leave the host's plugins untouched. The panel was exercised instead with `orca plugin test` and `orca plugin check`, which run the real worker and panel code against a database file. What remains to do by hand, in Orca: install the plugin, approve it, open the panel from the right sidebar, check it shows the rows after `ingest.py`, and check it follows Orca's language setting.
- **A real `claude -p` session.** It needs authentication that a temporary config folder does not have. The hook payload was simulated; its shape follows the documented `PostToolUse` input (session id, transcript path, tool name, tool input, tool use id).
- **Codex.** `ingest.py` reads Codex rollouts and the tests cover it with synthetic files; no real Codex session was used.
- **A real LaunchAgent.** `launchctl` ignores `HOME`, so only dry-runs and a stub were used.

### Third pass (same day)

A third review of commit 5c5975e returned REJECTED with 2 major findings. Both were reproduced here before the fix.

| # | Finding | Fix | Test |
|---|---------|-----|------|
| 1 | A heredoc header continued on the next line, or a terminator that did not match exactly, let the writer through and kept URLs from the body | `riduci_heredoc_env` in `collector/lib/bersaglio.py` is fail-closed: a `<<` plus an environment-file name anywhere replaces the whole command and extracts no URLs. A heredoc unrelated to environment files is left alone | `test_bersaglio.py::test_heredoc_fails_closed` (continued header, body line with a leading space, terminator with trailing space, `<<-` with tabs, body that only mentions the name, unrelated heredoc) |
| 2 | The database could be a hard link to another file, or sit in a folder others can write to | `_prepara_destinazione` in `collector/ingest.py` refuses `st_nlink > 1` before any chmod or write, a direct parent with `mode & 0o022`, and ancestors (to home, or to `/`) that are group/other-writable without the sticky bit or not owned by the user or root. Exit 2 with a message | `test_ingest.py::test_database_hard_link_and_writable_folders_are_refused` (hard link keeps target bytes and mode, 0777 parent, 0777 ancestor refused, same ancestor with sticky bit accepted) |

### Fourth pass (same day)

A fourth review of commit a2e4853 confirmed the two earlier fixes and returned 2 new major findings of the same classes. This round closes the classes, not the instances.

| # | Finding | Fix | Test |
|---|---------|-----|------|
| A | A redirection continued with backslash-newline (`> \` then `.env`) kept the written content | `riduci_comando_env` in `collector/lib/bersaglio.py` replaces the three narrow detectors (statement splitter, destination regex, heredoc rule). Continuations are joined and quotes dropped; if the command names an environment file and has any write construct (`>`, `>>`, `>\|`, `&>`, `<<`, `tee`, `dd of=`, `cp`, `mv`, `install`, `ln`, `rsync`, `truncate`, `sed -i`, `perl -i`), the whole command becomes the placeholder and no URL is kept. `cp` and `sed -i` move from limits to covered | `test_bersaglio.py::test_class_is_closed` (21 cases: continued redirection, quoted names, `&>`, `>&`, cp, mv, install, sed -i variants, perl -pi, dd, tee, heredoc, ln, rsync), `test_other_commands_untouched`, `test_hook.py::test_environment_files` |
| B | The hook's JSONL writer accepted a hard-linked month file and an open folder | One shared helper, `collector/lib/destinazione.py` (`apri_destinazione`, `cartella_protetta`): real folder owned by us, folder and ancestors (to home, or to `/`) not group/other-writable unless sticky and owned by us or root, O_NOFOLLOW, regular file owned by us, `st_nlink == 1` before any chmod or write, `O_TRUNC` applied only after the checks, mode 0600 through the descriptor. Writers using it: hook JSONL (`hook.py`), database (`ingest.py`), installer lock, state record, backups and LaunchAgent plist (`install.py`); the settings folder is checked with `cartella_protetta`. Not covered by the helper: SQLite's own `-journal`/`-wal`/`-shm` files (same protected folder) and the settings temporary file (`mkstemp`, created exclusively) | `test_hook.py::test_hard_link_and_open_folders_are_refused`, `test_ingest.py::test_database_hard_link_and_writable_folders_are_refused`, `test_install.py::test_installer_files_use_the_safe_destination_rules` |

### Fifth pass (same day)

A fifth review of commit f910a7b returned REJECTED with 3 major findings.

| # | Finding | Fix | Test |
|---|---------|-----|------|
| 1 | `/usr/bin/tee .env` was not read as a writer | `riduci_comando_env` also reads the command with backslashes and quotes dropped and the directory part of every word cut, so `/usr/bin/tee`, `./tee`, `env tee`, `sudo tee`, `busybox tee`, `command tee`, `exec`, `xargs`, `nice` all read as `tee`; same for cp, mv, install, ln, rsync, truncate, dd, `sed -i`, `perl -i`. A directory that is only called `tee` is not a writer | `test_bersaglio.py::test_path_qualified_and_wrapped_writers` |
| 2 | The placeholder copied a matched substring, which could come from the content (`CUSTOM=Secret.env`) | The placeholder is the constant `SEGNAPOSTO_ENV` (`<scrittura su file di ambiente>`): nothing of the command survives. Audit of other interpolations: the only other place that shows text next to the marker is the Read/Edit/Write `file_path` branch (`bersaglio_e_url`), whose text is the tool's path argument, never written content; no other placeholder embeds matched command text | `test_bersaglio.py::test_placeholder_is_constant`, `test_hook.py::test_environment_files` |
| 3 | `realpath()` removed an unsafe lexical ancestor from validation (`shared/alias/state/azioni.db`, `shared` 0777) | `collector/lib/destinazione.py` walks the lexical path component by component from `/` with `openat`-style descriptors (`O_NOFOLLOW`, `fstat` on the descriptor). Every directory on the way, also behind a symlink, must be owned by us or root and closed to group/others (or sticky); a symlink is followed only if owned by us or root and sitting in an already validated directory; a symlink as the last folder or as the file, and `..` in the path, are refused; the file is opened with `dir_fd`. `ingest.py` gives SQLite the fully resolved path and keeps the inode and device re-check | `test_destinazione.py` (intermediate link in a 0777 folder refused, same link in our own folder accepted and resolved, relative link with `..` validated, hard link and truncate order, ingest run against the review's layout leaves the other database untouched) |

### Sixth pass (same day)

A sixth review of commit 77ec6f2 confirmed the three earlier fixes and returned 1 major finding.

| # | Finding | Fix | Test |
|---|---------|-----|------|
| 1 | `sed -iBAK` and `perl -piBAK` (attached backup suffix, clustered options) bypassed the env-write rule | Closed by class instead of by option shape: `sed`, `perl`, `ruby`, `awk`, `gawk`, `ed`, `ex`, `vi`, `vim`, `python*` and `node` as a command word count as a writer whatever the options, so a command that names an environment file and uses any of them is replaced by the constant placeholder. Side effect, documented in the README next to `cat .env 2>&1`: read-only uses (`sed -n 1p .env`) are hidden too. `python -c` moves from limits to covered | `test_bersaglio.py::test_editors_and_interpreters_are_writers_whatever_the_options` (sed -iBAK, -i.bak, -E -i, --in-place=, perl -piBAK / -pi.bak, ruby -i.bak, awk -i inplace, python, node, vim, ed, path-qualified and `env`-wrapped, with `.env` and `.env.local`; the same words without an environment file are left alone), `test_hook.py::test_environment_files` (sed -iBAK, perl -piBAK, ruby -i.bak end to end through the hook) |
