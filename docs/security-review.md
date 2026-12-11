# Security review history

Adversarial reviews of the collector and the panel worker, run after the [acceptance run](acceptance.md) and before version 0.1.0. Each finding was reproduced or read in the code, fixed, and covered by a regression test. Commit hashes in the passes before the review of the pull requests refer to the development history before 0.1.0 and are not in this repository. Function names in those passes are the ones of the time: `riduci_scritture_env`, `riduci_heredoc_env` and `_ENV_DESTINAZIONE_RE` were later replaced by the reduction of whole commands in `collector/lib/bersaglio.py`.

## First pass, 11 December 2026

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

Results after the fixes: `python3 -m unittest discover -s collector/tests` ran twice in a row, 46 tests each time, all passing, none skipped (the review ran 30 Python tests); `orca plugin test .` 30 passing (29 before, 1 added); `orca plugin check .` exit 0; `gitleaks dir . --redact` reports 4 `curl-auth-user` hits, all on fake `curl -u alice:...` strings in the test files.

## Second pass, 11 December 2026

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

Results after the second pass: `python3 -m unittest discover -s collector/tests` twice in a row, 49 tests each time, all passing, none skipped; `orca plugin test .` 32 passing; `orca plugin check .` exit 0; gitleaks: the same 4 `curl-auth-user` hits on fake test strings.

Declared limits left after this round: clusters of curl short flags with the value attached (`-sSuuser:pass`); writes to environment files by `sed -i`, `cp` or a destination in a variable; a shell assignment `PASSWORD=$abc123` is read as a variable reference and stays readable.
## Third pass, 11 December 2026

A third review of commit 5c5975e returned REJECTED with 2 major findings. Both were reproduced here before the fix.

| # | Finding | Fix | Test |
|---|---------|-----|------|
| 1 | A heredoc header continued on the next line, or a terminator that did not match exactly, let the writer through and kept URLs from the body | `riduci_heredoc_env` in `collector/lib/bersaglio.py` is fail-closed: a `<<` plus an environment-file name anywhere replaces the whole command and extracts no URLs. A heredoc unrelated to environment files is left alone | `test_bersaglio.py::test_heredoc_fails_closed` (continued header, body line with a leading space, terminator with trailing space, `<<-` with tabs, body that only mentions the name, unrelated heredoc) |
| 2 | The database could be a hard link to another file, or sit in a folder others can write to | `_prepara_destinazione` in `collector/ingest.py` refuses `st_nlink > 1` before any chmod or write, a direct parent with `mode & 0o022`, and ancestors (to home, or to `/`) that are group/other-writable without the sticky bit or not owned by the user or root. Exit 2 with a message | `test_ingest.py::test_database_hard_link_and_writable_folders_are_refused` (hard link keeps target bytes and mode, 0777 parent, 0777 ancestor refused, same ancestor with sticky bit accepted) |

## Fourth pass, 11 December 2026

A fourth review of commit a2e4853 confirmed the two earlier fixes and returned 2 new major findings of the same classes. This round closes the classes, not the instances.

| # | Finding | Fix | Test |
|---|---------|-----|------|
| A | A redirection continued with backslash-newline (`> \` then `.env`) kept the written content | `riduci_comando_env` in `collector/lib/bersaglio.py` replaces the three narrow detectors (statement splitter, destination regex, heredoc rule). Continuations are joined and quotes dropped; if the command names an environment file and has any write construct (`>`, `>>`, `>\|`, `&>`, `<<`, `tee`, `dd of=`, `cp`, `mv`, `install`, `ln`, `rsync`, `truncate`, `sed -i`, `perl -i`), the whole command becomes the placeholder and no URL is kept. `cp` and `sed -i` move from limits to covered | `test_bersaglio.py::test_class_is_closed` (21 cases: continued redirection, quoted names, `&>`, `>&`, cp, mv, install, sed -i variants, perl -pi, dd, tee, heredoc, ln, rsync), `test_other_commands_untouched`, `test_hook.py::test_environment_files` |
| B | The hook's JSONL writer accepted a hard-linked month file and an open folder | One shared helper, `collector/lib/destinazione.py` (`apri_destinazione`, `cartella_protetta`): real folder owned by us, folder and ancestors (to home, or to `/`) not group/other-writable unless sticky and owned by us or root, O_NOFOLLOW, regular file owned by us, `st_nlink == 1` before any chmod or write, `O_TRUNC` applied only after the checks, mode 0600 through the descriptor. Writers using it: hook JSONL (`hook.py`), database (`ingest.py`), installer lock, state record, backups and LaunchAgent plist (`install.py`); the settings folder is checked with `cartella_protetta`. Not covered by the helper: SQLite's own `-journal`/`-wal`/`-shm` files (same protected folder) and the settings temporary file (`mkstemp`, created exclusively) | `test_hook.py::test_hard_link_and_open_folders_are_refused`, `test_ingest.py::test_database_hard_link_and_writable_folders_are_refused`, `test_install.py::test_installer_files_use_the_safe_destination_rules` |

## Fifth pass, 11 December 2026

A fifth review of commit f910a7b returned REJECTED with 3 major findings.

| # | Finding | Fix | Test |
|---|---------|-----|------|
| 1 | `/usr/bin/tee .env` was not read as a writer | `riduci_comando_env` also reads the command with backslashes and quotes dropped and the directory part of every word cut, so `/usr/bin/tee`, `./tee`, `env tee`, `sudo tee`, `busybox tee`, `command tee`, `exec`, `xargs`, `nice` all read as `tee`; same for cp, mv, install, ln, rsync, truncate, dd, `sed -i`, `perl -i`. A directory that is only called `tee` is not a writer | `test_bersaglio.py::test_path_qualified_and_wrapped_writers` |
| 2 | The placeholder copied a matched substring, which could come from the content (`CUSTOM=Secret.env`) | The placeholder is the constant `SEGNAPOSTO_ENV` (`<scrittura su file di ambiente>`): nothing of the command survives. Audit of other interpolations: the only other place that shows text next to the marker is the Read/Edit/Write `file_path` branch (`bersaglio_e_url`), whose text is the tool's path argument, never written content; no other placeholder embeds matched command text | `test_bersaglio.py::test_placeholder_is_constant`, `test_hook.py::test_environment_files` |
| 3 | `realpath()` removed an unsafe lexical ancestor from validation (`shared/alias/state/azioni.db`, `shared` 0777) | `collector/lib/destinazione.py` walks the lexical path component by component from `/` with `openat`-style descriptors (`O_NOFOLLOW`, `fstat` on the descriptor). Every directory on the way, also behind a symlink, must be owned by us or root and closed to group/others (or sticky); a symlink is followed only if owned by us or root and sitting in an already validated directory; a symlink as the last folder or as the file, and `..` in the path, are refused; the file is opened with `dir_fd`. `ingest.py` gives SQLite the fully resolved path and keeps the inode and device re-check | `test_destinazione.py` (intermediate link in a 0777 folder refused, same link in our own folder accepted and resolved, relative link with `..` validated, hard link and truncate order, ingest run against the review's layout leaves the other database untouched) |

## Sixth pass, 11 December 2026

A sixth review of commit 77ec6f2 confirmed the three earlier fixes and returned 1 major finding.

| # | Finding | Fix | Test |
|---|---------|-----|------|
| 1 | `sed -iBAK` and `perl -piBAK` (attached backup suffix, clustered options) bypassed the env-write rule | Closed by class instead of by option shape: `sed`, `perl`, `ruby`, `awk`, `gawk`, `ed`, `ex`, `vi`, `vim`, `python*` and `node` as a command word count as a writer whatever the options, so a command that names an environment file and uses any of them is replaced by the constant placeholder. Side effect, documented in the README next to `cat .env 2>&1`: read-only uses (`sed -n 1p .env`) are hidden too. `python -c` moves from limits to covered | `test_bersaglio.py::test_editors_and_interpreters_are_writers_whatever_the_options` (sed -iBAK, -i.bak, -E -i, --in-place=, perl -piBAK / -pi.bak, ruby -i.bak, awk -i inplace, python, node, vim, ed, path-qualified and `env`-wrapped, with `.env` and `.env.local`; the same words without an environment file are left alone), `test_hook.py::test_environment_files` (sed -iBAK, perl -piBAK, ruby -i.bak end to end through the hook) |

## Review of the pull requests, 11 December 2026

The pull requests #1 to #7 (#7 is the type fix) were read together, merged in a scratch branch in the order #1, #6, #2, #3, #4, #5, #7. The first round returned NOT APPROVED, the second APPROVED WITH RESERVATIONS, the third NOT APPROVED, the fourth and a fifth targeted reading APPROVED WITH RESERVATIONS (minor findings only); every finding of the five readings was fixed in the branch of its pull request.

First round:

| Finding | Fix | Test |
| --- | --- | --- |
| reduced commands still stored values: `$( )`, `=( )`, `<( )`, `(( ))`, backslash continuations, words shaped like a token in the place of a program, heredoc bodies with an apostrophe | `riassumi_comando` in `collector/lib/bersaglio.py` rewritten: groups hidden whole, continuations joined, heredoc bodies dropped, token-shaped words hidden in every position | `test_bersaglio.py::test_final_review_cases` |
| the README did not say which rows a changed setting rewrites | README (EN, IT): rows are rewritten only when the transcript they came from is read again, or when they came from the hook | none (documentation) |
| rows written with an empty `host_inv` (by another writer) missing from the search by host | `src/worker.ts`: `OR u.host_inv IS NULL` in the host query | `worker.test.ts`, "ricerca per host, anche sulle righe con host_inv NULL" (fails without the fix) |
| provenance lost in the earlier Codex format (`function_call`) once the target is reduced | `collector/ingest.py`: the provenance index takes the whole command, filtered for environment files | `test_ingest.py::test_final_review` |
| the environment-file filter was quadratic on long commands | `_NOME_ENV_RE` and `_DIRECTORY_RE` made linear, `dd ... of=` read by `_dd_scrive` | `test_bersaglio.py::test_hostile_commands_stay_fast` |
| `install.py --uninstall` stopped at the first part that failed | each part is removed on its own, exit 1 if one is left | `test_install.py::test_uninstall_goes_on_when_one_part_fails` |
| timings in the README without a file behind them | removed | none (documentation) |
| a header with a name outside the known list (`X-Tok`) kept its value | every header outside `_HEADER_INNOCUI` is masked (the rule as it is now: third round, finding 5) | `maschera_cases.py`, cases `header ...` |

Second round:

| Finding | Fix | Test |
| --- | --- | --- |
| N1: fixes only in local branches | branches pushed to their pull requests | `git log origin/<branch>` |
| N2: a command written whole by the hook (variable set there) stayed whole in the database, and the hook files keep it | `_bersaglio_hook` in `collector/ingest.py` reduces hook targets of shell tools unless ingest also has the variable; README: delete `azioni-*.jsonl` too when going back | `test_ingest.py::test_hook_whole_command_reduced` |
| N3: header forms left readable (`-sH`, `-H'X: v'`, `-HX:v`, `X:"v"`, dotted names, leading spaces, a value after the closing quote, a value holding `<mascherato>` and more) and a false positive on `grep -H 'TODO: x'` | `_maschera_header` in `collector/lib/maschera.py`: a second reading, once the other rules are at their fixed point, reads the header as one shell word and masks the rest of it; both readings skip commands that start with `grep`, `rg` and similar tools. The comparison made in this round was against the first-round rule, not against `main`: see the third round, finding 5 | `maschera_cases.py`, cases `N3 ...` and the `N3 headers` timing probes |
| N4: `pop(0)` in the heredoc loop | index instead of `pop(0)` | `test_bersaglio.py::test_hostile_commands_stay_fast` (4,000 heredocs) |
| N5: `if`/`then`/`do`, `$((1<<3))`, a comment with an apostrophe and `git -C dir` made the reduced command unreadable | reserved words shown, arithmetic skipped when looking for heredocs, comments dropped, options before the subcommand hidden with their value | `test_bersaglio.py::test_targeted_reread_cases` |
| N6, point 9: a timing in microseconds in a comment, suite durations in the README, this file and the changelog behind the code | removed; this section and the 0.1.0 entries added | none (documentation) |

Third round:

| Finding | Fix | Test |
| --- | --- | --- |
| 1: the value of an option before the subcommand was shown (`vercel --token X deploy`) | `riassumi_comando`: an option before the subcommand hides the rest of the command; after a wrapper (`sudo`, `env`...) so does a long option without `=` | `test_bersaglio.py::test_third_round_cases` |
| 2: the second try without comments and the arithmetic skip ignored quotes, and heredoc bodies came out | comments read by `shlex` with `#` as comment character, so a `#` inside quotes stays text; arithmetic skipped only on a line without quotes; a line with more `<<` than recognized heredocs makes the whole command `<comando: N car.>` | `test_bersaglio.py::test_third_round_cases`, `test_hostile_commands_stay_fast` (4,000 heredocs) |
| 3: a header after a `grep` more than 500 characters earlier stayed readable | `_sotto_grep`: with no command separator in the window the header is masked (the window was replaced in the fourth round, B1) | `maschera_cases.py`, case `N3 grep beyond the window` |
| 4: every `-H` reread its word up to 4,000 characters, so a hostile text took seconds and the hook lost the row | a flag that falls inside a word already read is skipped [own measurement, 11 Dec 2026: `"-H'" * 33000`, 13.5 s with `maschera.py` at commit `8da783c`, under 0.05 s after, N=1; the probes are in `maschera_cases.py`] | `maschera_cases.py`, `N3 headers` timing probes (`-H'`, `-H"`, `--header=`, `-H/`, `-HX\`, `-H$'`) |
| 5: the first header reading consumed `--token`, `api_key=` or `token='` before their own rules saw them, and the comparison of the second round was made against the first-round rule, not against `main` | the first reading is gone: headers are read only once the other rules no longer change the text, so every value `main` masked stays masked. `collector/tests/differenziale_maschera.py` against `main`: 0 values left readable that `main` hid, every output idempotent, convergent and a subsequence of its input, on seeds 1 to 10 with 60,000 random texts each after the fourth round, grep cases excluded [own measurement, 11 Dec 2026]. Run with `maschera.py` at commit `8da783c` (before this fix) in place of the new one, the same generator finds 4 such texts on seed 2 with 200,000 texts | `maschera_cases.py`, case `N3 value shaped like a flag`; `differenziale_maschera.py` |
| 6: heredoc delimiters not recognized | covered by the `<<` count of finding 2 | `test_bersaglio.py::test_third_round_cases` |
| 7: `<mascherato>` read as a redirection when a hook command was reduced | `_bersaglio_hook` replaced the mask with a plain word before reducing; since the fifth reading such a command is stored as `<comando: N car.>` (below) | `test_ingest.py::test_hook_whole_command_reduced` |
| 8: this file named functions that no longer exist and counted the pull requests wrongly | note at the top, count fixed | none (documentation) |
| N2, other shell tools: a whole command written by the hook for a tool other than Bash stayed whole | the hook marks each row with `comando` (true when the tool input carries a command); ingest reduces those rows | `test_hook.py`, `test_ingest.py::test_hook_whole_command_reduced` (PowerShell) |
| N3, residues: escaped quotes inside double quotes, `-H$'X: v'`, a quote never closed | the word reading follows escapes, treats `$'...'` as a quote and runs a never-closed quote to the end of the line | `maschera_cases.py`, cases `N3 escaped quotes in the value`, `N3 ANSI-C quoted header`, `N3 quote never closed` |
| N6: "a few microseconds" for the installer race in `install.py` and the README | now "the instant before the rename" | none (documentation) |

`collector/tests/differenziale_bersaglio.py` compares the command reduction with the copy before the second round (`afde854^` on `privacy/comandi-ridotti`; `main` has no reduction): 0 secrets shown that the copy hid, on seeds 1 to 10 with 60,000 random commands each, after the fourth round [own measurement, 11 Dec 2026].

Fourth round (APPROVED WITH RESERVATIONS, minor findings only):

| Finding | Fix | Test |
| --- | --- | --- |
| B1: the grep exception searched the start of the command backwards without quotes, so `X=$(grep -c x f) curl -H ...`, `curl -d "cmd; grep y" -H ...` and `curl -d 'a|rg b' -H ...` kept the header readable | `_inizi_comando` reads the starts of the commands once, left to right, with the quotes; `(`, `)` and backtick also start a command; a flag inside quotes is masked | `maschera_cases.py`, cases `N3 grep inside ...`, `N3 rg inside single quotes` |
| B2: a quoted heredoc delimiter followed by more text (`<<'EO'F`, `<<"EOF"x`) was read as a shorter delimiter | the end-of-word check applies to every form of delimiter, so the `<<` count fails and the command becomes `<comando: N car.>` | `test_bersaglio.py::test_third_round_cases` |
| B3: on a text that does not reach the fixed point the header rule never ran | it runs once on the last text | `maschera_cases.py`, `N3 header after a text without fixed point` |
| B4: a Codex command given as argv was joined with spaces, so an argument holding `;` or a newline was read as more commands | joined with `shlex.join` | `test_ingest.py::test_codex_argv_keeps_word_boundaries` |
| B5: with the hook writing whole commands and ingest reducing them, a mask that covered `<<EOF` let body lines through | a whole command of several lines already masked by the hook became `<comando: N car.>`; widened in the fifth reading (below) | `test_ingest.py::test_hook_whole_command_reduced` |

Fifth reading, targeted on the fixes of the fourth (APPROVED WITH RESERVATIONS, two minor variants):

| Finding | Fix | Test |
| --- | --- | --- |
| B4 variant: in a Codex argv the text after any `-c` was read as a shell script (`psql -c`, `python3 -c`) | only when the program is a shell (`bash`, `sh`, `zsh`, `dash`, `ksh`, `fish`) | `test_ingest.py::test_codex_argv_keeps_word_boundaries` |
| B5 variant: on one line too, a hook mask could eat `$(` or a backtick and let words through | with the hook writing whole commands and ingest reducing them, a command in which the hook masked something becomes `<comando: N car.>`; README EN and IT | `test_ingest.py::test_hook_whole_command_reduced` |

Results on the scratch branch with every pull request merged, after the fifth reading: `python3 -m unittest discover -s collector/tests` 80 tests passing; `orca plugin test .` 33 passing, 0 failing; `orca plugin check .` exit 0; `tsc --noEmit` 0 errors (9 on `main` before the type fix); `gitleaks dir . --redact` no leaks found.
