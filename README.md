![Sample activity in Registro azioni for Orca](docs/registro.svg)

# Action registry for Orca

[Italiano](README.it.md) · [Screenshots](#inside-orca) · [Quick start](#quick-start) · [Privacy](#privacy) · [Tests](#development-and-tests) · [Changelog](CHANGELOG.md) · [MIT](LICENSE)

**Which agent tried to push? Did it succeed?** Open the action in Orca to see the tool, target, session and outcome. In the example above, Codex tried to run `git push`. The request was denied (`negato`).

The timeline opens on **Problems** from the last 24 hours. Choose **Last 24 hours**, **Last 7 days**, **Last 30 days**, **All time** or **Custom**. Orca remembers your choice. Each rolling window ends at the latest refresh.

**[Custom range](docs/custom-range.png)** uses local time. Pick both dates and times, then press **Apply** or Enter. Both minutes are included. For a full day, use `00:00` through `23:59`. Refresh uses the last applied values. A nonexistent local minute is rejected. A repeated minute during the autumn clock change refers to its first occurrence.

Switch to **All** to include successful actions. Use **Older** and **Newer** to browse filtered results in pages of 200. The range only applies to the timeline. URL search is independent and the panel reads the registry without changing it.

**Search the timeline** for part of a command, path or URL, such as `git push`, `app.ts` or `example.org`. Press Enter or click the magnifying glass. Time range, agent and outcome filters stay active. Choose **All** to include successes. Delete the search text to clear it.

Search matches literal text in recorded targets and all associated URLs, including secondary URLs. It ignores case for ASCII letters. Removed arguments and masked values cannot be recovered. The plugin does not save searches to disk.

Run the updated `python3 collector/ingest.py` once to build a local FTS5 trigram index when SQLite supports it. For searches covering the full history, the index narrows down targets and primary URLs. Secondary URLs are checked separately. Short terms (one or two characters), narrower date ranges and registries without the index still use literal matching.

The index uses extra disk space and contains fragments of recorded text. Keep it private with the database. SQLite triggers maintain it on inserts, edits and deletes. Once indexed, use a SQLite build with FTS5 trigram support for all writers.

### Project and workspace

Open **Filters**. Select a project to narrow the workspace list, or pick a workspace directly. Switching projects clears the workspace. Both filters return to the first page and keep the range, search, agent and outcome. Selections last until the panel unmounts.

The panel prefers an Orca workspace or worktree path and falls back to the action’s working directory. For example, `~/code/demo` and `~/orca/workspaces/demo/fix` are separate workspaces under the same project, `demo`. An opaque Orca ID can distinguish a workspace when no Orca path is available. Outside these layouts each folder stands alone, so subfolders may appear as separate projects. Missing context is selectable as unknown. The filters describe where the agent worked, even if it edited a file elsewhere.

Run the updated `python3 collector/ingest.py` once to index the working directory, Orca metadata and timestamp of existing actions. SQLite keeps the index up to date as actions change. It uses additional disk space. The panel remains read-only and uses the original query when the time window contains fewer than 20,000 actions, the index is missing, or the database contains more than 400 distinct folder and metadata pairs. Both paths show the same results.

## Inside Orca

These screenshots show the HTML panel in 0.3.0 with synthetic data. The chart compares all actions with problems across the selected period, before pagination and outcome filtering.

| All actions | Problems only |
| --- | --- |
| ![All actions](docs/timeline.png) | ![Problems only](docs/problems.png) |

### Follow a delegation

Look for **via** or **Delegated work** in the timeline. Open an action to trace its callers, earliest first. Open a parent call to browse the subagent’s direct actions, ten at a time. **Back** returns to the previous page. Links follow the available history even outside the timeline filters.

Here Claude delegated a task to Builder. The test command failed. Select **Claude · Agent** to inspect the parent call.

<img src="docs/delegation.png" width="370" alt="Sample data showing the coordinator's call and the test subagent's actions">

Update the collector too and run `python3 collector/ingest.py`. This also indexes available transcripts that were already imported. Claude Code needs the subagent metadata’s `toolUseId` and an `Agent` or `Task` call in the same session. Codex needs a parent thread reference in `thread_spawn` and a unique `SubAgentActivity` start event (`started`) for the child thread. Waits and follow-up messages cannot establish who launched the work.

The local `deleghe` table stores only pairs of action keys. Older registries remain readable. Missing sources, other formats or ambiguous evidence can leave actions unlinked. The chain identifies the launch of the subagent without reconstructing the original prompt.

### Compare agents

Open **Agents** to see totals and outcomes across every page in the selected period, search, project and workspace. The comparison includes all agents and outcomes even when the timeline shows a single agent or only problems. Agents with the most problems appear first. Problems include denied actions and missing outcomes as well as errors. Select a row to inspect one agent while keeping the same scope.

<img src="docs/agents.png" width="370" alt="Agent comparison with sample data">

### Export filtered actions

Open **Export results** and select **CSV** or **JSON**. Check the action count, then choose **Save CSV** or **Save JSON** and pick a destination in Orca. The export includes all pages matching the applied filters, newest first. Switch from **Problems** to **All** to include successful actions. Narrow the filters if the file exceeds 64 MiB.

Each action includes its UTC timestamp, session, agent, project, workspace, tool, recorded target, URLs, outcome and parent action ID when known. JSON preserves the values after path shortening. UTF-8 CSV stores URLs as a JSON array and prefixes potential spreadsheet formulas with an apostrophe. **Review the file before sharing it.** Commands, paths and URLs may contain sensitive information.

## Quick start

You'll need Orca 1.4.248+ and Python 3.9+. The collector uses only the Python standard library. You can try it with existing Claude Code or Codex sessions before installing any hooks.

**Upgrading from 0.2.1?** Run `orca plugin update backpropagation6.registro-azioni` and review the approval prompt. Your collector and database stay in place. The panel starts with default filters.

**Upgrading from 0.1.0 or 0.2.0?** Install the panel using the command below. Orca treats `registro-azioni` as a new plugin. Reapply any custom database path and hidden path prefixes. Disable the old panel if both appear. Your registry stays in place. If you still use the 0.1.0 collector, update it to [v0.3.0](https://github.com/backpropagation6/orca-registro-azioni/releases/tag/v0.3.0) and run `python3 collector/ingest.py` from its root.

### 1. Install the panel

```sh
orca plugin install backpropagation6/orca-registro-azioni
```

Check the permissions before running the approval command Orca prints. Expect a panel, the `trusted-worker` profile and `settings:own`. The worker runs with your user permissions. It reads a local SQLite database and starts no processes.

### 2. Import your sessions

This creates a local history across projects. Commands are shortened by default, but paths and URLs may still contain sensitive information. [Review what gets stored](#privacy) before importing.

```sh
git clone --branch v0.3.0 https://github.com/backpropagation6/orca-registro-azioni.git
cd orca-registro-azioni
python3 collector/ingest.py
```

### 3. Open Action registry

In Orca’s right sidebar, open **Action registry** and select **All**. If the timeline is empty, run a tool in Claude Code or Codex, then run `python3 collector/ingest.py` again from the clone.

## Optional setup

Hooks record calls as they happen. The panel sees them after the next import. Keep the clone in place if you install hooks or automated imports.

| Goal | Command from the repository root |
| --- | --- |
| Preview changes to Claude Code settings | `python3 collector/install.py --dry-run` |
| Install Claude Code hooks | `python3 collector/install.py` |
| Include the Codex hook | `python3 collector/install.py --codex`, then trust it in Codex via `/hooks` |
| Refresh manually | `python3 collector/ingest.py` |

Close Claude Code before installing. On macOS, the installer asks separately about importing every 10 minutes. Codex sessions work without a hook. The optional Codex hook still needs a matching session entry and has yet to be verified in a live session.

<details>
<summary>Requirements and platform support</summary>

- Orca 1.4.248 or later (the manifest `engines` value). The panel was last run against 1.4.311.
- Python 3.9 or later for the collector. The tests were run on Python 3.9.6 on macOS, and the collector test suite also on Python 3.13 on Linux.
- Claude Code, if you want the live hook. Codex sessions are read from `~/.codex/sessions` by `ingest.py`; `install.py --codex` also registers the live hook in Codex (a Codex version with `hooks.json` support).
- Developed and tested on macOS. The collector uses only the standard library and may run elsewhere. On Linux only the collector test suite has been run; the hook with a real Claude Code session is untested there. The optional LaunchAgent is macOS only; on Linux see "Periodic ingest on Linux" below. The Orca agent-identity database (used to tell Orca-launched agents apart) is read from `~/Library/Application Support/orca/agent-hooks/agent-identities.db` on macOS and from `$XDG_CONFIG_HOME/orca/agent-hooks/agent-identities.db` (default `~/.config/orca/...`) elsewhere; the second path follows the usual layout of desktop apps and has not been checked on a Linux Orca install. `ingest.py --orca-db PATH` overrides it. Without that file, agents are simply not marked as launched by Orca.

</details>

<details>
<summary>Hooks, backups and scheduled imports</summary>

**The collector.** From a clone of this repository: `python3 collector/install.py`. It shows the change it wants to make to the `settings.json` of Claude Code (in `$CLAUDE_CONFIG_DIR` if set, otherwise in Claude Code's default config folder in your home) as a diff, asks for confirmation, makes a timestamped backup copy next to the file and then writes. It adds `collector/hook.py` as a `PostToolUse` and `PostToolUseFailure` hook (matcher `*`, async, 5 second timeout). Running it twice leaves one entry. The write is atomic and serialized with a lock file; if `settings.json` changed after you saw the diff, the entry is merged into the fresh content, and if it keeps changing nothing is written. A `settings.json` that is a symlink is refused (it would be replaced by a regular file): edit the target by hand or point `CLAUDE_CONFIG_DIR` at a folder with a regular file. `--yes` skips the question, `--dry-run` only prints.

**Optional Codex hook.** With `--codex`, `install.py` does the same for Codex: the same diff, confirmation, backup and lock, on `hooks.json` in `$CODEX_HOME` (default `~/.codex`), with `hook.py` as a `PostToolUse` hook (Codex has no `PostToolUseFailure` event). Codex runs a new hook only after you trust it: open `/hooks` in Codex and trust it. If the Codex folder does not exist, the step is skipped with a message. A Codex hook line only adds to an action that `ingest.py` also finds in the session file, matched by the call id; the hook passes the same id the session file stores (checked against the Codex sources, December 2026, not yet on a live Codex session). A line with no match is not inserted, and `ingest.py` counts it in its summary as `Codex without a matching action`.

**Optional LaunchAgent (macOS).** After the settings step, `install.py` asks whether to also install a LaunchAgent that runs `ingest.py` every 600 seconds. The answer is separate from the settings confirmation; `--yes` does not imply it, and `--launchagent` opts in without a prompt. With `--dry-run` it prints the plist and the `launchctl` commands instead of running them. Without a LaunchAgent, run `python3 collector/ingest.py` yourself whenever you want the registry refreshed.

### Periodic ingest on Linux

`install.py` sets up no scheduler on Linux. A user crontab line does the same job as the LaunchAgent (replace the path with your clone): `*/10 * * * * python3 /path/to/orca-registro-azioni/collector/ingest.py >/dev/null 2>&1`. Not tested here.

</details>

<details>
<summary>Uninstall and retained data</summary>

`python3 collector/install.py --uninstall` removes, from the Claude Code settings and from Codex `hooks.json` if present, only the entries whose command has the shape the installer writes (exactly two words: a Python interpreter, then this copy of `hook.py`; a longer command that only mentions the path is not touched), and the LaunchAgent only if its plist points at this copy of `ingest.py` (another clone's agent is left in place, with a message). Hooks of other tools, a `hooks` key and event keys you already had (even empty) are left alone; what existed before is recorded at install time in `settings.json.registro-azioni-state` next to the settings, and that file is removed by the uninstall. Your data is not deleted; remove `~/.local/state/registro-azioni/` yourself if you want that. Each part is removed on its own: if one cannot be changed (unreadable settings, a declined confirmation), the others are still removed and the exit code is 1. To remove the panel: `orca plugin uninstall <plugin-key>`.

</details>

## Privacy

The collector stores action metadata in `~/.local/state/registro-azioni/azioni.db`. It keeps URLs separately even when it shortens a command. It omits file contents and tool results.

**Review the database and hook logs before sharing them.** Masking can miss sensitive values. Uninstalling leaves the data in place.

<details>
<summary>Where the data lives</summary>

- `~/.local/state/registro-azioni/azioni.db`: the registry (SQLite, file mode 600; `ingest.py` refuses a symlink in place of the file or of its folder, a file or folder owned by someone else, a file with more than one hard link, a folder writable by group or others, and any ancestor folder (up to your home, or up to `/` outside it) that is writable by group or others without the sticky bit or not owned by you or root). The path is walked one component at a time with directory descriptors and nothing is decided by `realpath`: every directory on the way, also behind a symlink, must be ours or root's and closed to group and others (or sticky), a symlink as the last folder or as the file is refused, and `..` in the path is refused. The same rules apply to every file the collector writes (`collector/lib/destinazione.py`: the hook's JSONL, the database, and the installer's lock, state record, backups and LaunchAgent plist). Override with `REGISTRO_AZIONI_DB` for the collector, or the `dbPath` setting for the panel.
- `~/.local/state/registro-azioni/hook/azioni-YYYY-MM.jsonl`: one line per tool call written by the hook (mode 600, set again on every write; a symlink, a hard-linked file, a file or folder owned by someone else, or a folder or ancestor open to group or others is refused and nothing is written). Override with `REGISTRO_AZIONI_HOOK_DIR`.

Table and column names are in Italian (`azioni`, `esito`, `sessione`, ...) because the panel and the collector share them as a fixed contract. Outcome values (`ok`, `errore`, `negato`, `interrotto`, `senza-esito`, `non-eseguito`) are shown as stored, in both languages of the panel.

</details>

<details>
<summary>Privacy and secret masking</summary>

The registry stores, per action: time, agent and session, tool name, the target (a command, a path or a URL, cut at 2,000 characters), the URLs involved with where each came from, and the outcome. It does not store file contents or tool results. Of an environment file (`.env`, `.env.*`, `*.env`) only the name is kept: a Read, Edit or Write path is shown with the name only, and a shell command that names one and contains any write construct (`>`, `>>`, `&>`, `tee`, a heredoc, `cp`, `mv`, or an editor or interpreter such as `sed`, `perl`, `python`, ...) is replaced whole by a constant placeholder (no file name, no URL, nothing of the command is kept). Other ways of touching such a file (a destination held in a variable, a name built at run time) are not recognized: what they contain goes through the secret masking like any other command.

**Shell commands are reduced by default.** Of a shell command the registry keeps only the program names, the subcommand of well-known tools (`git push`, `npm install`, `docker run`, list in `_CON_SOTTOCOMANDO` in `collector/lib/bersaglio.py`) the shell's reserved words (`if`, `then`, `do`, `done`…) and the operators between commands; every other word becomes `…`. An option written before the subcommand may take a value, so it hides the rest of the command (`git -C /repo status` is stored as `git …`), and so do the patterns of a `case` item. So `DB_PASS=x psql -c '...' && curl -d x https://api.example.com/v1` is stored as `psql … && curl …`. Values, file names, quoted text, heredoc bodies and whatever sits inside `$( )`, `<( )`, `>( )`, `(( ))` or an array assignment `=( )` are not stored, so a secret in a form the mask does not know is not stored either. One exception: a word in the place of a program name or of a subcommand is shown unless it looks like a token (more than 32 characters, or 16 or more with a digit), so a short secret typed where a program goes (`sudo abc123`) is stored, after the mask. URLs are still taken from the whole command, masked, and appear in the URL list and in the search. A command that does not parse (an open quote outside a heredoc body, or a `<<` that is not a heredoc of a known form, such as `<<$'EOF'` or `"a<<b"`), or that is longer than 20,000 characters once heredoc bodies are dropped, is stored as `<comando: N car.>`. To store whole commands (masked, as below), set `REGISTRO_AZIONI_COMANDO_INTERO=1` both where `ingest.py` runs and in the environment of Claude Code, where the hook runs. The database follows the setting of `ingest.py`: a command the hook wrote whole is reduced at ingest when the variable is not set there.

Changing that setting does not rewrite the registry by itself. `ingest.py` writes the target of an action again only when it reads again the transcript the action was first recorded from (the `fonte_file` column): a transcript that changed since the last run, or every transcript with `--all`. An action first seen by the hook takes the target of its transcript as soon as that transcript is read; an action seen only by the hook keeps the target of its hook line (reduced by `ingest.py` unless the variable is set there; a whole command in which the hook already masked something becomes `<comando: N car.>`, because a mask may have covered a quote, a `<<`, `$(` or a backtick). The same transcript reached through another path (for example `CLAUDE_CONFIG_DIR` pointing elsewhere) counts as another file, and its actions keep their old target. To apply the change to every action, remove the database and run `ingest.py` again. When going back to reduced commands, also delete the hook files `azioni-*.jsonl` (in `REGISTRO_AZIONI_HOOK_DIR`): they keep each command as the hook wrote it, whole if the hook ran with the variable.

Before anything is written, the target (with whole commands, or a reduced one) and every URL go through `collector/lib/maschera.py`, which replaces with `<mascherato>`:

- tokens with known prefixes (GitHub, Anthropic, OpenAI-style `sk-`, AWS, Slack, Stripe and others, listed in `collector/lib/secret-patterns.grep`), JWTs, `Bearer` values and private key blocks;
- values of flags and assignments with a sensitive name (`--token`, `--password`, `API_KEY=`, `"password": "..."`), `curl -u` and cookies, and credentials inside URLs;
- the value of any header passed with `-H` or `--header` unless its name is in a short list of harmless ones (`Content-Type`, `Accept`, `User-Agent`, ..., `_HEADER_INNOCUI` in `maschera.py`). The header is read as the shell reads one word, so `-sH 'X: v'`, `-H'X: v'`, `-HX:v`, `-H X:"v"`, `-H$'X: v'` and a value attached after the closing quote are covered too, and the whole rest of the word is masked (a quote never closed runs to the end of the line). This rule runs last, once the other rules no longer change the text, so it never hides a name such as `--token` before the rule for that name has seen it. The value stays only when it is empty, already `<mascherato>` (also after `Bearer`, `Basic`, `Token`), or only a variable reference outside single quotes (`-H "X-Token: $T"`). The rule does not apply in a command that starts with `grep`, `rg` or a similar search tool, where `-H` prints the file name and the next word is a pattern;
- sensitive query-string parameters;
- email addresses (the domain stays).

This is pattern matching, not a guarantee. A secret in a shape the patterns do not know, or in an unusual quoting, can be stored in clear. The known limits are written at the top of `maschera.py`. If that file or the pattern list cannot be loaded, the hook and `ingest.py` write nothing (they fail closed). Treat the registry as sensitive: it is readable only by your user, and you should not share it unreviewed.

The collector is an independent copy of a private tool and may diverge from it.

</details>

## Limits

<details>
<summary>Masking is pattern matching</summary>

Known gaps: clusters of curl short flags with the value attached (`-sSuuser:pass`); a shell assignment such as `PASSWORD=$abc123` is read as a variable reference and stays readable; `--cookie=` also masks the rest of the line; a header written without `-H` or `--header` (`http GET url X-Token:abc` in HTTPie) is not recognized by the header rule.

</details>

<details>
<summary>Environment files</summary>

One fail-closed rule: if a shell command names an environment file (`.env`, `.env.*`, `*.env`, quotes and backslash-newline continuations are ignored) and contains any write construct (`>`, `>>`, `>|`, `&>`, a heredoc `<<`, `tee`, `dd of=`, `cp`, `mv`, `install`, `ln`, `rsync`, `truncate`) or merely uses an editor or interpreter (`sed`, `perl`, `ruby`, `awk`, `gawk`, `ed`, `ex`, `vi`, `vim`, `python`, `node`) with any options, the whole command is replaced by a constant placeholder: no file name and no URL is kept. Path-qualified and wrapped writers (`/usr/bin/tee`, `env tee`, `sudo tee`) count as writers. It also hides harmless commands that only read such a file: `cat .env 2>&1`, `sed -n 1p .env`, `python3 check.py .env`. Not recognized: a name or writer built at run time (`$(which tee)`, globs), a destination held in a variable, another language runtime that is not listed.

</details>

<details>
<summary>Installer race</summary>

`install.py` serializes with other installers through a lock file, but a program that writes `settings.json` in the instant before the rename is overwritten (the backup keeps the earlier content). Close Claude Code before installing.

</details>

<details>
<summary>URL search limits</summary>

The search first reads the 2,000 most recent actions; if that is not enough, it uses an index on the host of each URL and examines only the actions that opened that host or one of its subdomains, newest first, up to 50,000 of them. It shows at most 50 results. If it stops at the 50,000 limit the panel says so; older actions of that host were not examined. A registry written by an older collector gets the host column on the next `ingest.py` run; until then the search reads the 50,000 most recent actions of any host. A URL whose host column is empty (stored before that run, or by another program that does not know the column) is always examined too, and counts toward the same 50,000.

</details>


## Settings

In Orca, open Settings → Plugins → Action registry.

- `dbPath`: the SQLite file to read. Default `~/.local/state/registro-azioni/azioni.db`.
- `stripPrefixes`: folders to cut off the start of paths shown in the panel, one per line or comma separated, for example a project folder. Your home folder is always shortened to `~`.
- `viewPreferences` stores the tab, period, outcome filter and agent. The new panel starts with default filters on first use.

**Language.** The panel follows Orca's interface language (`orca.locale`): Italian for `it` and `it-*`, English otherwise. There is no language setting.

## Development and tests

- Collector: `python3 -m unittest discover -s collector/tests -v`. Every test runs in a temporary home and never touches your settings or registry; the LaunchAgent is only ever dry-run, and a stub stands in for `launchctl`. Timing checks keep the best of several runs and are skipped, with the reason, when the machine is busy. Run as root, the checks on an unreadable file are skipped, because mode 0 does not stop root.
- Run `orca plugin check .` for manifest validation and `orca plugin test .` for the worker and legacy component tests.
- For the HTML panel, use Node 26 and Chrome. Run `npm install --prefix ~/.cache/orca-registro-azioni-devtools --no-save playwright-core@1.63.0`, then `node tests/frame.mjs`. The test uses synthetic SQLite data and simulates the Orca save dialog.
- [docs/acceptance.md](docs/acceptance.md) records a from-scratch run of the whole chain in a temporary home; [docs/security-review.md](docs/security-review.md) lists the review findings fixed before 0.1.0, each with its regression test.

## License

MIT, see [LICENSE](LICENSE).

Funnel Display & Funnel Sans · [SIL Open Font License](assets/funnel/OFL-Funnel.txt)
