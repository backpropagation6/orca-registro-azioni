#!/usr/bin/env python3
"""install.py: register the collector hook in Claude Code settings (and, on macOS, a LaunchAgent).

Usage:
  python3 install.py [--yes] [--dry-run] [--codex] [--launchagent] [--interval SECONDS]
  python3 install.py --uninstall [--yes] [--dry-run]

What it does
  * Adds hook.py as a PostToolUse and PostToolUseFailure hook (matcher "*", async, 5 s timeout)
    to <CLAUDE_CONFIG_DIR or ~/.claude>/settings.json.
  * Before writing: a timestamped backup copy next to the file, the diff on screen, and an
    interactive confirmation (--yes skips the question, nothing else).
  * Idempotent: running it twice leaves one entry. Hooks of other tools are never touched.
  * A settings file that is not valid JSON is never written. A settings.json that is a symlink
    is refused (nothing written): the link would be replaced by a regular file.
  * The write is serialized with a lock file (`settings.json.lock`, removed afterwards) and
    atomic (temporary file, fsync, rename). If the file changed after it was read, it is read
    again and our entry is merged into the fresh content; if it keeps changing, the install
    aborts without writing. RESIDUAL RACE: the lock only coordinates installers. A program that
    writes settings.json in the few microseconds between the last comparison and the rename is
    overwritten (the backup keeps the earlier content). Close Claude Code before installing.
  * `settings.json.registro-azioni-state` records, per install, whether a "hooks" key and our
    event keys existed before; --uninstall gives them back and removes the record.
  * --uninstall removes only the entries whose command has the shape this script writes (two
    words: a Python interpreter, then this hook.py; the interpreter may differ between runs), and gives back event keys that were already there, even empty.

Codex (optional)
  With --codex, the same steps (diff, confirmation, backup, lock, state record) register hook.py as
  a PostToolUse hook in <CODEX_HOME or ~/.codex>/hooks.json (Codex has no PostToolUseFailure
  event). Codex runs a new user hook only after it is trusted: open `/hooks` in Codex and trust it.
  --uninstall also removes our entry from that file, if it is there.

LaunchAgent (macOS only, optional)
  A periodic `ingest.py` run. It is proposed interactively after the settings step and is
  installed only after its own confirmation. --yes does NOT confirm it: pass --launchagent
  to opt in non-interactively. --dry-run prints the plist and the launchctl commands without
  running anything. launchctl ignores $HOME, so it is never run when $HOME differs from the
  account home directory. The agent has a fixed label: it is installed, replaced or removed
  only if its plist points at this copy of ingest.py; the plist of another clone is left alone.

Exit: 0 ok (or nothing to do), 1 refused (invalid settings, missing files), 2 usage / no
terminal for the question (use --yes), 3 declined.
Standard library only.
"""
from __future__ import annotations

import argparse
import contextlib
import difflib
import fcntl
import importlib.util
import json
import os
import plistlib
import pwd
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec_d = importlib.util.spec_from_file_location("destinazione", HERE / "lib" / "destinazione.py")
_destinazione = importlib.util.module_from_spec(_spec_d)
_spec_d.loader.exec_module(_destinazione)
HOOK = HERE / "hook.py"
INGEST = HERE / "ingest.py"
EVENTS = ("PostToolUse", "PostToolUseFailure")
CODEX_EVENTS = ("PostToolUse",)  # Codex hooks.json has no PostToolUseFailure
LABEL = "com.registro-azioni.ingest"


def config_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def codex_dir() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def hook_command() -> str:
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(HOOK))}"


_PYTHON_RE = re.compile(r"python[0-9.]*(\.exe)?")


def is_ours(command) -> bool:
    """True only for the command this script writes: `<python> <this hook.py>`, two words, the
    second one this copy of hook.py. A longer command that merely has it as an argument
    (`python3 /opt/audit.py /path/hook.py`) belongs to someone else."""
    if not isinstance(command, str):
        return False
    try:
        parts = shlex.split(command)
    except ValueError:
        return False
    if len(parts) != 2 or os.path.realpath(parts[1]) != str(HOOK):
        return False
    return (os.path.realpath(parts[0]) == os.path.realpath(sys.executable)
            or _PYTHON_RE.fullmatch(os.path.basename(parts[0])) is not None)


def our_entry() -> dict:
    return {"matcher": "*", "hooks": [{"type": "command", "command": hook_command(), "timeout": 5, "async": True}]}


def has_ours(settings: dict, event: str) -> bool:
    for group in (settings.get("hooks") or {}).get(event) or []:
        for h in (group.get("hooks") or []) if isinstance(group, dict) else []:
            if isinstance(h, dict) and is_ours(h.get("command")):
                return True
    return False


def with_hook(settings: dict, events: tuple = EVENTS) -> dict:
    new = json.loads(json.dumps(settings))
    hooks = new.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError('"hooks" is not an object')
    for ev in events:
        lst = hooks.setdefault(ev, [])
        if not isinstance(lst, list):
            raise ValueError(f'"hooks.{ev}" is not a list')
        if not has_ours(new, ev):
            lst.append(our_entry())
    return new


def without_hook(settings: dict, keep_hooks_key: bool = False, keep_events: frozenset = frozenset(),
                 events: tuple = EVENTS) -> dict:
    """Remove our entries. An event list or the "hooks" key that this leaves empty is dropped,
    unless it was already there before (`keep_hooks_key`, `keep_events`: an event key that existed
    in the original, empty or not, comes back as it was)."""
    new = json.loads(json.dumps(settings))
    hooks = new.get("hooks")
    if not isinstance(hooks, dict):
        return new
    for ev in events:
        lst = hooks.get(ev)
        if not isinstance(lst, list):
            continue
        kept = []
        removed = False
        for group in lst:
            if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                inner = [h for h in group["hooks"] if not (isinstance(h, dict) and is_ours(h.get("command")))]
                if len(inner) != len(group["hooks"]):
                    removed = True
                    if inner:
                        kept.append({**group, "hooks": inner})
                    continue
            kept.append(group)
        if kept:
            hooks[ev] = kept
        elif removed:
            if ev in keep_events:
                hooks[ev] = []
            else:
                del hooks[ev]
    if not hooks and not keep_hooks_key and settings.get("hooks"):  # we emptied it
        del new["hooks"]
    return new


def dump(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


class SettingsError(Exception):
    """The settings file cannot be changed safely; the message says why. Nothing was written."""


def read_raw(path: Path):
    """Bytes of the settings file, None if missing; a symlink is refused (it would be replaced by a
    regular file and the link target left behind)."""
    if path.is_symlink():
        raise SettingsError(f"{path} is a symlink: refusing to replace it with a regular file. Edit the file it "
                            f"points to by hand, or point CLAUDE_CONFIG_DIR at a folder with a regular "
                            f"settings.json; nothing was written")
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as e:
        raise SettingsError(f"{path} is not readable ({e}); nothing was written") from e


def parse_settings(raw, path: Path) -> dict:
    """The settings dict, {} for a missing file; raise SettingsError if unusable."""
    if raw is None:
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError as e:
        raise SettingsError(f"{path} is not readable JSON ({e}); nothing was written") from e
    if not isinstance(data, dict):
        raise SettingsError(f"{path} does not contain a JSON object; nothing was written")
    return data


def load_settings(path: Path):
    """Return the settings dict, {} if the file is missing; raise ValueError if unusable."""
    try:
        return parse_settings(read_raw(path), path)
    except SettingsError as e:
        raise ValueError(str(e)) from e


def show_diff(path: Path, before: dict, after: dict) -> None:
    sys.stdout.writelines(difflib.unified_diff(dump(before).splitlines(True), dump(after).splitlines(True),
                                               f"{path} (current)", f"{path} (new)"))


def confirm(question: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("No terminal to ask for confirmation: nothing written. Re-run with --yes to skip the question.",
              file=sys.stderr)
        raise SystemExit(2)
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def _apri(percorso, flag: int) -> int:
    """Every file the installer creates (lock, state record, backup, LaunchAgent) goes through the shared
    safe-destination helper; a refusal is reported as a SettingsError."""
    try:
        return _destinazione.apri_destinazione(percorso, flag)
    except _destinazione.DestinoNonSicuro as e:
        raise SettingsError(f"{e}; nothing was written") from e


@contextlib.contextmanager
def settings_lock(path: Path, wait: float = 10.0):
    """Exclusive lock for cooperating installers: `<settings>.lock`, removed at the end. After the lock
    is taken the file is checked to be still the one on disk (another process may have removed it)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_name(path.name + ".lock")
    fine = time.monotonic() + wait
    while True:
        fd = _apri(lock, os.O_RDWR | os.O_CREAT)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            st = os.stat(lock)
            same = (st.st_ino, st.st_dev) == (os.fstat(fd).st_ino, os.fstat(fd).st_dev)
        except FileNotFoundError:
            same = False
        except BlockingIOError:
            same = None
        except BaseException:
            os.close(fd)
            raise
        if same:
            break
        os.close(fd)
        if same is None and time.monotonic() > fine:
            raise SettingsError(f"another installer holds {lock} for over {wait:.0f} s; nothing was written")
        if same is None:
            time.sleep(0.05)
    try:
        yield
    finally:
        try:
            os.unlink(lock)
        except OSError:
            pass
        os.close(fd)


def _prima_della_verifica() -> None:
    """Seam for the tests: runs after the new file is written to a temporary name and before the
    last check that the settings did not change."""


def state_path(path: Path) -> Path:
    return path.with_name(path.name + ".registro-azioni-state")


def original_state(path: Path, events: tuple = EVENTS) -> tuple[bool, frozenset]:
    """(had a "hooks" key, event keys of EVENTS present in it) as they were before the CURRENT
    installation: read from the state file the last install wrote next to the settings. Without it
    (file created by this installer, or state removed): (False, empty)."""
    try:
        data = json.loads(state_path(path).read_text(encoding="utf-8"))
        return bool(data["had_hooks_key"]), frozenset(ev for ev in data["events"] if ev in events)
    except (OSError, ValueError, KeyError, TypeError):
        return False, frozenset()


def _write_state(path: Path, data: dict, events: tuple = EVENTS) -> Path:
    hooks = data.get("hooks")
    rec = {"had_hooks_key": "hooks" in data,
           "events": [ev for ev in events if isinstance(hooks, dict) and ev in hooks]}
    sp = state_path(path)
    fd = _apri(sp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(rec))
    return sp


def write_settings(path: Path, snapshot, transform, installing: bool = False, events: tuple = EVENTS):
    """Apply `transform(settings) -> settings` to the CURRENT content of `path` and write it atomically.

    `snapshot` is the raw content the user saw in the diff. Under the lock the file is read again:
    if it differs, `transform` runs on the fresh content (our entry is merged into it, nothing else
    is rewritten from the stale copy). Everything else (temporary file, backup, state record) is
    prepared first, then the file is compared once more and renamed immediately; if it changed in
    the meantime the round is repeated, three times at most, then SettingsError.

    Residual race, by design: the lock only coordinates programs that use it. A program that writes
    `settings.json` in the instant between the last comparison and the rename (a few microseconds) is
    overwritten, and the backup holds the earlier content. Close Claude Code before installing.
    With `installing`, the original shape of the settings (was there a "hooks" key, which of our
    event keys) is recorded for this install cycle, for `--uninstall` to give back.
    Returns (written, backup)."""
    try:
        _destinazione.cartella_protetta(path.parent)  # the temporary file and the rename live here too
    except _destinazione.DestinoNonSicuro as e:
        raise SettingsError(f"{e}; nothing was written") from e
    with settings_lock(path):
        for _ in range(3):
            current = read_raw(path)
            if current != snapshot:
                print(f"Note: {path} changed after it was read; merging into the current content.", file=sys.stderr)
                snapshot = current
            data = parse_settings(current, path)
            new = transform(data)
            if new == data:
                return False, None
            mode = path.stat().st_mode & 0o777 if current is not None else 0o600
            fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
            backup = sp = None
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(dump(new))
                    f.flush()
                    os.fsync(f.fileno())
                os.chmod(tmp, mode)
                if current is not None:
                    backup = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%dT%H%M%S')}")
                    n = 1
                    while backup.exists():
                        backup = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%dT%H%M%S')}-{n}")
                        n += 1
                    bfd = _apri(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
                    with os.fdopen(bfd, "wb") as bf:
                        bf.write(current)
                    os.chmod(backup, mode)
                if installing:
                    sp = _write_state(path, data, events)
                _prima_della_verifica()
                if read_raw(path) != current:
                    snapshot = current  # changed under us: read it again and merge again
                    for junk in (tmp, backup, sp):
                        if junk:
                            try:
                                os.unlink(junk)
                            except OSError:
                                pass
                    continue
                os.replace(tmp, path)
                return True, backup
            except BaseException:
                for junk in (tmp, backup, sp):
                    if junk:
                        try:
                            os.unlink(junk)
                        except OSError:
                            pass
                raise
        raise SettingsError(f"{path} kept changing while it was being written: aborted, nothing was written. "
                            f"Close the other programs that edit it and run again")


# ------------------------------------------------------------------ LaunchAgent (macOS)

def plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def plist_data(interval: int) -> dict:
    log = str(Path.home() / "Library" / "Logs" / "registro-azioni.log")
    return {"Label": LABEL, "ProgramArguments": [sys.executable, str(INGEST)], "StartInterval": interval,
            "RunAtLoad": False, "StandardOutPath": log, "StandardErrorPath": log}


def launchctl_commands(uid: int) -> tuple[list[str], list[str]]:
    load = ["launchctl", "bootstrap", f"gui/{uid}", str(plist_path())]
    unload = ["launchctl", "bootout", f"gui/{uid}/{LABEL}"]
    return load, unload


def home_is_account_home() -> bool:
    try:
        return os.path.realpath(str(Path.home())) == os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        return False


def plist_is_ours(p: Path) -> bool:
    """True if the plist at `p` is the agent of this copy: same label and it runs this ingest.py."""
    try:
        data = plistlib.loads(p.read_bytes())
    except (OSError, ValueError, plistlib.InvalidFileException):
        return False
    args = data.get("ProgramArguments") if isinstance(data, dict) else None
    return (data.get("Label") == LABEL and isinstance(args, list) and len(args) == 2
            and all(isinstance(a, str) for a in args) and os.path.realpath(args[1]) == str(INGEST))


def launchagent_install(interval: int, dry_run: bool, assume_yes: bool, opted_in: bool) -> None:
    if sys.platform != "darwin":
        return
    load, _ = launchctl_commands(os.getuid())
    if dry_run:
        print(f"\n[dry-run] LaunchAgent {plist_path()}:")
        sys.stdout.write(plistlib.dumps(plist_data(interval)).decode())
        print("[dry-run] would run: " + " ".join(shlex.quote(c) for c in load))
        return
    if not opted_in:
        if assume_yes:
            print("\nLaunchAgent skipped (--yes does not confirm it; pass --launchagent to opt in).")
            return
        if not confirm(f"\nAlso install a LaunchAgent that runs ingest.py every {interval} s?", False):
            print("LaunchAgent skipped.")
            return
    if not home_is_account_home():
        print("LaunchAgent not installed: $HOME differs from the account home and launchctl ignores $HOME.",
              file=sys.stderr)
        return
    p = plist_path()
    if p.exists() and not plist_is_ours(p):
        print(f"LaunchAgent not installed: {p} exists and points at another copy of ingest.py (or is not "
              f"readable). Remove it from that copy (`install.py --uninstall`) or by hand, then run again.",
              file=sys.stderr)
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    (Path.home() / "Library" / "Logs").mkdir(parents=True, exist_ok=True)
    try:
        fd = _destinazione.apri_destinazione(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    except _destinazione.DestinoNonSicuro as e:
        print(f"LaunchAgent not installed: {e}", file=sys.stderr)
        return
    with os.fdopen(fd, "wb") as f:
        f.write(plistlib.dumps(plist_data(interval)))
    subprocess.run(load, check=False)
    print(f"LaunchAgent installed: {p}")


def launchagent_remove(dry_run: bool) -> None:
    if sys.platform != "darwin":
        return
    p = plist_path()
    if not p.exists():
        return
    if not plist_is_ours(p):
        print(f"LaunchAgent left in place: {p} does not point at this copy of ingest.py (it belongs to another "
              f"clone, or it is not readable). Remove it from the copy that installed it, or by hand.")
        return
    _, unload = launchctl_commands(os.getuid())
    if dry_run:
        print(f"[dry-run] would run: {' '.join(shlex.quote(c) for c in unload)} and delete {p}")
        return
    if home_is_account_home():
        subprocess.run(unload, check=False)
    p.unlink()
    print(f"LaunchAgent removed: {p}")


def apply_hooks(path: Path, events: tuple, args, app: str) -> int:
    """The settings step for one file (Claude Code settings.json or Codex hooks.json): diff,
    confirmation, backup, lock, atomic write. Returns an exit code, 0 when done or nothing to do."""
    try:
        snapshot = read_raw(path)
        before = parse_settings(snapshot, path)
        if args.uninstall:
            keep_key, keep_events = original_state(path, events)
            transform = lambda cur: without_hook(cur, keep_key, keep_events, events)  # noqa: E731
        else:
            transform = lambda cur: with_hook(cur, events)  # noqa: E731
        after = transform(before)
    except (SettingsError, ValueError) as e:
        print(f"Refusing: {e}", file=sys.stderr)
        return 1

    if after == before:
        print(f"Nothing to change in {path} ({'hook not present' if args.uninstall else 'hook already installed'}).")
        return 0
    show_diff(path, before, after)
    if args.dry_run:
        print(f"\n[dry-run] {path} not written.")
        return 0
    print(f"\nNote: the lock only protects against other installers. Close {app} (and any other program "
          "that edits this file) before confirming: a write that lands in the last instant before the "
          "rename can be overwritten (the backup keeps the earlier content).")
    if not confirm(f"\nWrite these changes to {path}? A backup copy is made first.", args.yes):
        print("Declined: nothing written.")
        return 3
    try:
        written, backup = write_settings(path, snapshot, transform, installing=not args.uninstall, events=events)
    except (SettingsError, ValueError, OSError) as e:
        print(f"Refusing: {e}", file=sys.stderr)
        return 1
    if written and args.uninstall:
        try:
            state_path(path).unlink()
        except OSError:
            pass
    if written:
        print(f"Written {path}" + (f" (backup: {backup})" if backup else ""))
    else:
        print(f"Nothing to change in {path}: it already has the wanted content.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Install or remove the collector hook for Claude Code (and Codex)")
    ap.add_argument("--yes", action="store_true", help="skip the confirmation question for the settings change")
    ap.add_argument("--uninstall", action="store_true", help="remove only the entries of this copy of hook.py")
    ap.add_argument("--dry-run", action="store_true", help="show what would change, write and run nothing")
    ap.add_argument("--codex", action="store_true",
                    help="also register the hook in <CODEX_HOME or ~/.codex>/hooks.json (PostToolUse)")
    ap.add_argument("--launchagent", action="store_true",
                    help="macOS: also install the periodic ingest LaunchAgent (separate opt-in, not covered by --yes)")
    ap.add_argument("--interval", type=int, default=600, help="LaunchAgent period in seconds (default 600)")
    args = ap.parse_args(argv)

    if not HOOK.is_file() or not (HERE / "lib" / "secret-patterns.grep").is_file():
        print(f"hook.py or lib/secret-patterns.grep missing next to {Path(__file__).name}: refusing.", file=sys.stderr)
        return 1
    codex_hooks = codex_dir() / "hooks.json"
    if args.uninstall:
        # each part is removed on its own: one that fails or is declined does not keep the others
        falliti = []
        if apply_hooks(config_dir() / "settings.json", EVENTS, args, "Claude Code") != 0:
            falliti.append("Claude Code settings")
        if codex_hooks.is_file() or codex_hooks.is_symlink():
            if apply_hooks(codex_hooks, CODEX_EVENTS, args, "Codex") != 0:
                falliti.append("Codex hooks.json")
        launchagent_remove(args.dry_run)
        if falliti:
            print("Uninstall incomplete, not changed: " + ", ".join(falliti) + ". The other parts were handled.",
                  file=sys.stderr)
            return 1
        return 0
    rc = apply_hooks(config_dir() / "settings.json", EVENTS, args, "Claude Code")
    if rc != 0:
        return rc
    if args.codex:
        if not codex_dir().is_dir():
            print(f"Codex folder {codex_dir()} not found: Codex hook skipped (set CODEX_HOME if it lives elsewhere).")
        else:
            rc = apply_hooks(codex_hooks, CODEX_EVENTS, args, "Codex")
            if rc != 0:
                return rc
            if not args.dry_run:
                print("Codex runs a new hook only once it is trusted: open /hooks in Codex and trust this one.")
    launchagent_install(args.interval, args.dry_run, args.yes, args.launchagent)
    return 0

if __name__ == "__main__":
    sys.exit(main())
