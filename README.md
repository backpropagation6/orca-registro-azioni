# Action registry for Orca

[Italiano](README.it.md)

A read-only panel for Orca that shows what your coding agents did, plus a small standalone collector that fills the registry. You get a timeline of the last 24 hours (problems first), a lookup of which actions opened a given URL, and a detail view for each action.

It has two parts:

- **The panel** (`orca-plugin.json`, `src/`): an Orca plugin. It reads one SQLite file in read-only mode and never writes.
- **The collector** (`collector/`): Python 3, standard library only. A hook for Claude Code records each tool call as it happens, and `ingest.py` builds the SQLite registry from those hook lines, Claude Code transcripts and Codex session files.

## Requirements

- Orca 1.4.248 or later (the manifest `engines` value). The panel was last run against 1.4.304.
- Python 3.9 or later for the collector. The tests were run on Python 3.9.6 on macOS, and the collector test suite also on Python 3.13 on Linux.
- Claude Code, if you want the live hook. Codex sessions are read from `~/.codex/sessions` by `ingest.py`; `install.py --codex` also registers the live hook in Codex (a Codex version with `hooks.json` support).
- Developed and tested on macOS. The collector uses only the standard library and may run elsewhere. On Linux only the collector test suite has been run; the hook with a real Claude Code session is untested there. The optional LaunchAgent is macOS only; on Linux see "Periodic ingest on Linux" below. The Orca agent-identity database (used to tell Orca-launched agents apart) is read from `~/Library/Application Support/orca/agent-hooks/agent-identities.db` on macOS and from `$XDG_CONFIG_HOME/orca/agent-hooks/agent-identities.db` (default `~/.config/orca/...`) elsewhere; the second path follows the usual layout of desktop apps and has not been checked on a Linux Orca install. `ingest.py --orca-db PATH` overrides it. Without that file, agents are simply not marked as launched by Orca.

## Install

1. **The plugin.** In a terminal: `orca plugin install backpropagation6/orca-registro-azioni`. Orca lists what the plugin asks for and prints an approval command. Check that it is only the `trusted-worker` profile, the panel and the `settings:own` capability, then re-run the command with the fingerprint it printed. The worker runs with your user's access (that is what `trusted-worker` means), opens one file read-only and starts no process.
2. **The collector.** From a clone of this repository: `python3 collector/install.py`. It shows the change it wants to make to the `settings.json` of Claude Code (in `$CLAUDE_CONFIG_DIR` if set, otherwise in Claude Code's default config folder in your home) as a diff, asks for confirmation, makes a timestamped backup copy next to the file and then writes. It adds `collector/hook.py` as a `PostToolUse` and `PostToolUseFailure` hook (matcher `*`, async, 5 second timeout). Running it twice leaves one entry. The write is atomic and serialized with a lock file; if `settings.json` changed after you saw the diff, the entry is merged into the fresh content, and if it keeps changing nothing is written. A `settings.json` that is a symlink is refused (it would be replaced by a regular file): edit the target by hand or point `CLAUDE_CONFIG_DIR` at a folder with a regular file. `--yes` skips the question, `--dry-run` only prints.
3. **Optional Codex hook.** With `--codex`, `install.py` does the same for Codex: the same diff, confirmation, backup and lock, on `hooks.json` in `$CODEX_HOME` (default `~/.codex`), with `hook.py` as a `PostToolUse` hook (Codex has no `PostToolUseFailure` event). Codex runs a new hook only after you trust it: open `/hooks` in Codex and trust it. If the Codex folder does not exist, the step is skipped with a message. A Codex hook line only adds to an action that `ingest.py` also finds in the session file, matched by the call id; the hook passes the same id the session file stores (checked against the Codex sources, December 2026, not yet on a live Codex session). A line with no match is not inserted, and `ingest.py` counts it in its summary as `Codex without a matching action`.
4. **Optional LaunchAgent (macOS).** After the settings step, `install.py` asks whether to also install a LaunchAgent that runs `ingest.py` every 600 seconds. The answer is separate from the settings confirmation; `--yes` does not imply it, and `--launchagent` opts in without a prompt. With `--dry-run` it prints the plist and the `launchctl` commands instead of running them. Without a LaunchAgent, run `python3 collector/ingest.py` yourself whenever you want the registry refreshed.
5. Use Claude Code (or Codex) as usual, run `python3 collector/ingest.py`, and open the panel from the right sidebar of Orca.

### Periodic ingest on Linux

`install.py` sets up no scheduler on Linux. A user crontab line does the same job as the LaunchAgent (replace the path with your clone): `*/10 * * * * python3 /path/to/orca-registro-azioni/collector/ingest.py >/dev/null 2>&1`. Not tested here.

### Uninstall

`python3 collector/install.py --uninstall` removes, from the Claude Code settings and from Codex `hooks.json` if present, only the entries whose command has the shape the installer writes (exactly two words: a Python interpreter, then this copy of `hook.py`; a longer command that only mentions the path is not touched), and the LaunchAgent only if its plist points at this copy of `ingest.py` (another clone's agent is left in place, with a message). Hooks of other tools, a `hooks` key and event keys you already had (even empty) are left alone; what existed before is recorded at install time in `settings.json.registro-azioni-state` next to the settings, and that file is removed by the uninstall. Your data is not deleted; remove `~/.local/state/registro-azioni/` yourself if you want that. Each part is removed on its own: if one cannot be changed (unreadable settings, a declined confirmation), the others are still removed and the exit code is 1. To remove the panel: `orca plugin uninstall`.

## Where the data lives

- `~/.local/state/registro-azioni/azioni.db`: the registry (SQLite, file mode 600; `ingest.py` refuses a symlink in place of the file or of its folder, a file or folder owned by someone else, a file with more than one hard link, a folder writable by group or others, and any ancestor folder (up to your home, or up to `/` outside it) that is writable by group or others without the sticky bit or not owned by you or root). The path is walked one component at a time with directory descriptors and nothing is decided by `realpath`: every directory on the way, also behind a symlink, must be ours or root's and closed to group and others (or sticky), a symlink as the last folder or as the file is refused, and `..` in the path is refused. The same rules apply to every file the collector writes (`collector/lib/destinazione.py`: the hook's JSONL, the database, and the installer's lock, state record, backups and LaunchAgent plist). Override with `REGISTRO_AZIONI_DB` for the collector, or the `dbPath` setting for the panel.
- `~/.local/state/registro-azioni/hook/azioni-YYYY-MM.jsonl`: one line per tool call written by the hook (mode 600, set again on every write; a symlink, a hard-linked file, a file or folder owned by someone else, or a folder or ancestor open to group or others is refused and nothing is written). Override with `REGISTRO_AZIONI_HOOK_DIR`.

Table and column names are in Italian (`azioni`, `esito`, `sessione`, ...) because the panel and the collector share them as a fixed contract. Outcome values (`ok`, `errore`, `negato`, `interrotto`, `senza-esito`, `non-eseguito`) are shown as stored, in both languages of the panel.

## Privacy and secret masking

The registry stores, per action: time, agent and session, tool name, the target (a command, a path or a URL, cut at 2,000 characters), the URLs involved with where each came from, and the outcome. It does not store file contents or tool results. Of an environment file (`.env`, `.env.*`, `*.env`) only the name is kept: a Read, Edit or Write path is shown with the name only, and a shell command that names one and contains any write construct (`>`, `>>`, `&>`, `tee`, a heredoc, `cp`, `mv`, or an editor or interpreter such as `sed`, `perl`, `python`, ...) is replaced whole by a constant placeholder (no file name, no URL, nothing of the command is kept). Other ways of touching such a file (a destination held in a variable, a name built at run time) are not recognized: what they contain goes through the secret masking like any other command.

Before anything is written, the target goes through `collector/lib/maschera.py`, which replaces with `<mascherato>`:

- tokens with known prefixes (GitHub, Anthropic, OpenAI-style `sk-`, AWS, Slack, Stripe and others, listed in `collector/lib/secret-patterns.grep`), JWTs, `Bearer` values and private key blocks;
- values of flags and assignments with a sensitive name (`--token`, `--password`, `API_KEY=`, `"password": "..."`), `curl -u` and cookies, and credentials inside URLs;
- sensitive query-string parameters;
- email addresses (the domain stays).

This is pattern matching, not a guarantee. A secret in a shape the patterns do not know, or in an unusual quoting, can be stored in clear. The known limits are written at the top of `maschera.py`. If that file or the pattern list cannot be loaded, the hook and `ingest.py` write nothing (they fail closed). Treat the registry as sensitive: it is readable only by your user, and you should not share it unreviewed.

The collector is an independent copy of a private tool and may diverge from it.

## Limits

- **Masking is pattern matching.** Known gaps: clusters of curl short flags with the value attached (`-sSuuser:pass`); a shell assignment such as `PASSWORD=$abc123` is read as a variable reference and stays readable; `--cookie=` also masks the rest of the line.
- **Environment files.** One fail-closed rule: if a shell command names an environment file (`.env`, `.env.*`, `*.env`, quotes and backslash-newline continuations are ignored) and contains any write construct (`>`, `>>`, `>|`, `&>`, a heredoc `<<`, `tee`, `dd of=`, `cp`, `mv`, `install`, `ln`, `rsync`, `truncate`) or merely uses an editor or interpreter (`sed`, `perl`, `ruby`, `awk`, `gawk`, `ed`, `ex`, `vi`, `vim`, `python`, `node`) with any options, the whole command is replaced by a constant placeholder: no file name and no URL is kept. Path-qualified and wrapped writers (`/usr/bin/tee`, `env tee`, `sudo tee`) count as writers. It also hides harmless commands that only read such a file: `cat .env 2>&1`, `sed -n 1p .env`, `python3 check.py .env`. Not recognized: a name or writer built at run time (`$(which tee)`, globs), a destination held in a variable, another language runtime that is not listed.
- **Installer race.** `install.py` serializes with other installers through a lock file, but a program that writes `settings.json` in the last few microseconds before the rename is overwritten (the backup keeps the earlier content). Close Claude Code before installing.
- **"Who opened this URL" is bounded.** The search looks at the most recent 50,000 actions (25 pages of 2,000, each found through the time index) and shows at most 50 results. If it stops at that limit the panel says so; older actions were not examined. Searching a URL that occurs rarely in a very large registry costs up to that much work.

## Settings

Both are in Orca, Settings, Plugins, Action registry.

- `dbPath`: the SQLite file to read. Default `~/.local/state/registro-azioni/azioni.db`.
- `stripPrefixes`: folders to cut off the start of paths shown in the panel, one per line or comma separated, for example a project folder. Your home folder is always shortened to `~`.

**Language.** The panel follows Orca's interface language (`env.locale`): Italian for `it` and `it-*`, English otherwise. There is no language setting.

## Development and tests

- Collector: `python3 -m unittest discover -s collector/tests -v`. Every test runs in a temporary home and never touches your settings or registry; the LaunchAgent is only ever dry-run, and a stub stands in for `launchctl`. Timing checks keep the best of several runs and are skipped, with the reason, when the machine is busy. Wall time ranged, when the suite had 30 tests, from 41 to 178 seconds [own measurement, 5 full runs on one laptop, load average 1 to 3]; with 62 tests it took 134 seconds on Linux [own measurement, N=1, Python 3.13 in a container]. Run as root, the checks on an unreadable file are skipped, because mode 0 does not stop root.
- Panel: `orca plugin test .` (worker against a fake database, panel with mock data, Italian and English) and `orca plugin check .` (renders the panel on the real worker for each scenario in `src/panel.check.ts`). Setting `REGISTRO_CHECK_DB` to a database file adds a scenario that renders the panel on it.
- `docs/acceptance.md` records a from-scratch run of the whole chain in a temporary home.

## License

MIT, see [LICENSE](LICENSE).
