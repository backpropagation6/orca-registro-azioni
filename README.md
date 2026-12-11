# Action registry for Orca

[Italiano](README.it.md)

A read-only panel for Orca that shows what your coding agents did, plus a small standalone collector that fills the registry. You get a timeline of the last 24 hours (problems first), a lookup of which actions opened a given URL, and a detail view for each action.

It has two parts:

- **The panel** (`orca-plugin.json`, `src/`): an Orca plugin. It reads one SQLite file in read-only mode and never writes.
- **The collector** (`collector/`): Python 3, standard library only. A hook for Claude Code records each tool call as it happens, and `ingest.py` builds the SQLite registry from those hook lines, Claude Code transcripts and Codex session files.

## Requirements

- Orca 1.4.248 or later (the manifest `engines` value). The panel was last run against 1.4.304.
- Python 3.9 or later for the collector. The tests were run on Python 3.9.6 on macOS, and the collector test suite also on Python 3.13 on Linux.
- Claude Code, if you want the live hook. Codex sessions are read from `~/.codex/sessions` by `ingest.py`; `install.py` does not register a Codex hook.
- Developed and tested on macOS. The collector uses only the standard library and may run elsewhere. On Linux only the collector test suite has been run; the hook with a real Claude Code session is untested there. The optional LaunchAgent is macOS only. The default path of the Orca agent-identity database (used to tell Orca-launched agents apart) is the macOS one; without it, agents are simply not marked as launched by Orca.

## Install

1. **The plugin.** In a terminal: `orca plugin install backpropagation6/orca-registro-azioni`. Orca lists what the plugin asks for and prints an approval command. Check that it is only the `trusted-worker` profile, the panel and the `settings:own` capability, then re-run the command with the fingerprint it printed. The worker runs with your user's access (that is what `trusted-worker` means), opens one file read-only and starts no process.
2. **The collector.** From a clone of this repository: `python3 collector/install.py`. It shows the change it wants to make to the `settings.json` of Claude Code (in `$CLAUDE_CONFIG_DIR` if set, otherwise in Claude Code's default config folder in your home) as a diff, asks for confirmation, makes a timestamped backup copy next to the file and then writes. It adds `collector/hook.py` as a `PostToolUse` and `PostToolUseFailure` hook (matcher `*`, async, 5 second timeout). Running it twice leaves one entry. The write is atomic and serialized with a lock file; if `settings.json` changed after you saw the diff, the entry is merged into the fresh content, and if it keeps changing nothing is written. A `settings.json` that is a symlink is refused (it would be replaced by a regular file): edit the target by hand or point `CLAUDE_CONFIG_DIR` at a folder with a regular file. `--yes` skips the question, `--dry-run` only prints.
3. **Optional LaunchAgent (macOS).** After the settings step, `install.py` asks whether to also install a LaunchAgent that runs `ingest.py` every 600 seconds. The answer is separate from the settings confirmation; `--yes` does not imply it, and `--launchagent` opts in without a prompt. With `--dry-run` it prints the plist and the `launchctl` commands instead of running them. Without a LaunchAgent, run `python3 collector/ingest.py` yourself whenever you want the registry refreshed.
4. Use Claude Code as usual, run `python3 collector/ingest.py`, and open the panel from the right sidebar of Orca.

### Uninstall

`python3 collector/install.py --uninstall` removes only the entries whose command has the shape the installer writes (exactly two words: a Python interpreter, then this copy of `hook.py`; a longer command that only mentions the path is not touched), and the LaunchAgent only if its plist points at this copy of `ingest.py` (another clone's agent is left in place, with a message). Hooks of other tools, a `hooks` key and event keys you already had (even empty) are left alone; what existed before is recorded at install time in `settings.json.registro-azioni-state` next to the settings, and that file is removed by the uninstall. Your data is not deleted; remove `~/.local/state/registro-azioni/` yourself if you want that. To remove the panel: `orca plugin uninstall`.

## Where the data lives

- `~/.local/state/registro-azioni/azioni.db`: the registry (SQLite, file mode 600; `ingest.py` refuses a symlink in place of the file or of its folder, a file or folder owned by someone else, a file with more than one hard link, a folder writable by group or others, and any ancestor folder (up to your home, or up to `/` outside it) that is writable by group or others without the sticky bit or not owned by you or root). The path is walked one component at a time with directory descriptors and nothing is decided by `realpath`: every directory on the way, also behind a symlink, must be ours or root's and closed to group and others (or sticky), a symlink as the last folder or as the file is refused, and `..` in the path is refused. The same rules apply to every file the collector writes (`collector/lib/destinazione.py`: the hook's JSONL, the database, and the installer's lock, state record, backups and LaunchAgent plist). Override with `REGISTRO_AZIONI_DB` for the collector, or the `dbPath` setting for the panel.
- `~/.local/state/registro-azioni/hook/azioni-YYYY-MM.jsonl`: one line per tool call written by the hook (mode 600, set again on every write; a symlink, a hard-linked file, a file or folder owned by someone else, or a folder or ancestor open to group or others is refused and nothing is written). Override with `REGISTRO_AZIONI_HOOK_DIR`.

Table and column names are in Italian (`azioni`, `esito`, `sessione`, ...) because the panel and the collector share them as a fixed contract. Outcome values (`ok`, `errore`, `negato`, `interrotto`, `senza-esito`, `non-eseguito`) are shown as stored, in both languages of the panel.

## Privacy and secret masking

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

## Limits

- **Masking is pattern matching.** Known gaps: clusters of curl short flags with the value attached (`-sSuuser:pass`); a shell assignment such as `PASSWORD=$abc123` is read as a variable reference and stays readable; `--cookie=` also masks the rest of the line; a header written without `-H` or `--header` (`http GET url X-Token:abc` in HTTPie) is not recognized by the header rule.
- **Environment files.** One fail-closed rule: if a shell command names an environment file (`.env`, `.env.*`, `*.env`, quotes and backslash-newline continuations are ignored) and contains any write construct (`>`, `>>`, `>|`, `&>`, a heredoc `<<`, `tee`, `dd of=`, `cp`, `mv`, `install`, `ln`, `rsync`, `truncate`) or merely uses an editor or interpreter (`sed`, `perl`, `ruby`, `awk`, `gawk`, `ed`, `ex`, `vi`, `vim`, `python`, `node`) with any options, the whole command is replaced by a constant placeholder: no file name and no URL is kept. Path-qualified and wrapped writers (`/usr/bin/tee`, `env tee`, `sudo tee`) count as writers. It also hides harmless commands that only read such a file: `cat .env 2>&1`, `sed -n 1p .env`, `python3 check.py .env`. Not recognized: a name or writer built at run time (`$(which tee)`, globs), a destination held in a variable, another language runtime that is not listed.
- **Installer race.** `install.py` serializes with other installers through a lock file, but a program that writes `settings.json` in the instant before the rename is overwritten (the backup keeps the earlier content). Close Claude Code before installing.
- **"Who opened this URL" is bounded.** The search first reads the 2,000 most recent actions; if that is not enough, it uses an index on the host of each URL and examines only the actions that opened that host or one of its subdomains, newest first, up to 50,000 of them. It shows at most 50 results. If it stops at the 50,000 limit the panel says so; older actions of that host were not examined. A registry written by an older collector gets the host column on the next `ingest.py` run; until then the search reads the 50,000 most recent actions of any host. A URL whose host column is empty (stored before that run, or by another program that does not know the column) is always examined too, and counts toward the same 50,000.

## Settings

Both are in Orca, Settings, Plugins, Action registry.

- `dbPath`: the SQLite file to read. Default `~/.local/state/registro-azioni/azioni.db`.
- `stripPrefixes`: folders to cut off the start of paths shown in the panel, one per line or comma separated, for example a project folder. Your home folder is always shortened to `~`.

**Language.** The panel follows Orca's interface language (`env.locale`): Italian for `it` and `it-*`, English otherwise. There is no language setting.

## Development and tests

- Collector: `python3 -m unittest discover -s collector/tests -v`. Every test runs in a temporary home and never touches your settings or registry; the LaunchAgent is only ever dry-run, and a stub stands in for `launchctl`. Timing checks keep the best of several runs and are skipped, with the reason, when the machine is busy. The suite has 62 tests. When an earlier version had 30, wall time ranged from 41 to 178 seconds [own measurement, 5 full runs on one laptop, load average 1 to 3]; the 62 tests took 134 seconds on Linux [own measurement, N=1, Python 3.13 in a container]. Run as root, the checks on an unreadable file are skipped, because mode 0 does not stop root.
- Panel: `orca plugin test .` (worker against a fake database, panel with mock data, Italian and English) and `orca plugin check .` (renders the panel on the real worker for each scenario in `src/panel.check.ts`). Setting `REGISTRO_CHECK_DB` to a database file adds a scenario that renders the panel on it.
- `docs/acceptance.md` records a from-scratch run of the whole chain in a temporary home; `docs/security-review.md` lists the review findings fixed before 0.1.0, each with its regression test.

## License

MIT, see [LICENSE](LICENSE).
