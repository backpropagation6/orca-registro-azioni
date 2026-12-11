#!/usr/bin/env python3
"""hook.py: PostToolUse hook for Claude Code (and Codex): one line per action.

Independent copy born from the author's private version on 10 Dec 2026; it diverges on purpose.

Records in real time what transcript ingestion rebuilds later, plus what transcripts lack:
the agent name seen from the environment (Orca, subagent) and the action even when the
transcript disappears.

CONTRACT
    stdin  : hook JSON (session_id, transcript_path, cwd, tool_name, tool_input,
             tool_response, tool_use_id; agent_id/agent_type for Claude subagents;
             hook_event_name PostToolUse or PostToolUseFailure).
    stdout : NEVER anything (a PostToolUse that prints may end up in the model context).
    exit   : ALWAYS 0. Never blocks, never asks: every error is swallowed.
    output : ${REGISTRO_AZIONI_HOOK_DIR:-~/.local/state/registro-azioni/hook}/azioni-YYYY-MM.jsonl
             (UTC month, file mode 600). One JSON line per action, appended with a single write.
             A symlink in place of the directory or the file, or a file that is not ours, is
             refused (no line); an existing file with a looser mode is set to 600 before writing.
    fields : v, ts (UTC), evento, runtime, sessione (whole), tool_use_id, agente,
             agente_fonte, orca (pane, tab, worktree, workspace: identifiers, never tokens),
             cartella, strumento, bersaglio, comando (true when the target is a shell command,
             from the `command` field of the input, whatever the tool), url, esito, exit_code.
             Target and URLs go through `lib/maschera.py`; of environment files only the
             name is kept; the text of tool results is never stored.
    timing : the session only waits for Python start-up and reading the payload; masking
             and writing are done by a detached child process, with a 5 s alarm.

AGENT
    Claude : `claude-subagent:<agent_type>` if the payload has agent_id; otherwise
             `claude:<CLAUDE_CODE_ENTRYPOINT>`.
    Codex  : `codex:<originator>` from the first line of the transcript (session_meta).
    Orca   : `orca/` prefix if ORCA_APP_VERSION or ORCA_PANE_KEY is set.

FAIL-CLOSED ON SECRETS
    If `maschera.py` does not load, or the shared pattern list is missing, the line is
    NOT written: a hole in the registry is better than a plaintext secret. The hole shows
    up when comparing with transcripts (`ingest.py`).

ERROR HANDLING
    Errors     : payload not JSON, missing fields, full disk, permissions, a FIFO instead
                 of the month file, missing libraries.
    Detection  : none inside the hook (stdout and stderr are not channels of this hook).
    Response   : exception swallowed, exit 0, no line.
    Fallback   : transcript ingestion, which does not depend on the hook.

Standard library only, Python 3.9.
"""
import json
import os
import signal
import stat
import sys
import time

VERSIONE = 1
MAX_RIGA = 16000
MAX_BERSAGLIO = 2000
ORCA_CAMPI = ("ORCA_PANE_KEY", "ORCA_AGENT_PANE", "ORCA_TAB_ID", "ORCA_TERMINAL_HANDLE",
              "ORCA_WORKTREE_ID", "ORCA_WORKSPACE_ID", "ORCA_APP_VERSION")
_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib")


def cartella_stato():
    d = os.environ.get("REGISTRO_AZIONI_HOOK_DIR") or os.path.join(
        os.path.expanduser("~"), ".local", "state", "registro-azioni", "hook")
    return d if os.path.isabs(d) else None


def _carica(nome):
    import importlib.util
    spec = importlib.util.spec_from_file_location(nome, os.path.join(_LIB, nome + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def runtime_di(payload):
    tp = payload.get("transcript_path")
    parti = str(tp or "").replace("\\", "/").split("/")
    if ".codex" in parti and ".claude" not in parti:
        return "codex"
    if ".claude" in parti:
        return "claude"
    if payload.get("turn_id") is not None:
        return "codex"
    return "claude"


def _originator_codex(tp):
    """`originator` from the first rollout line (session_meta), read up to 64 KB."""
    try:
        with open(tp, "rb") as f:
            riga = f.readline(65536)
        p = json.loads(riga.decode("utf-8", "replace")).get("payload") or {}
        o = p.get("originator")
        return o if isinstance(o, str) and o else None
    except Exception:
        return None


def agente_di(payload, runtime, env):
    tp = str(payload.get("transcript_path") or "")
    if runtime == "codex":
        o = _originator_codex(tp) if tp else None
        base, fonte = (f"codex:{o}", "direct") if o else ("codex", "inferred")
    elif payload.get("agent_id"):
        t = payload.get("agent_type")
        base, fonte = (f"claude-subagent:{t}", "direct") if isinstance(t, str) and t else ("claude-subagent", "inferred")
    else:
        ep = env.get("CLAUDE_CODE_ENTRYPOINT")
        base, fonte = (f"claude:{ep}", "direct") if ep else ("claude", "inferred")
    if env.get("ORCA_APP_VERSION") or env.get("ORCA_PANE_KEY"):
        if not base.startswith("orca/"):
            base = "orca/" + base
        fonte = "direct"
    elif "/orca/workspaces/" in str(payload.get("cwd") or ""):
        base, fonte = "orca/" + base, "inferred"
    return base, fonte


def esito_di(payload):
    """ok | errore | interrotto, with the exit code when present. No text leaves here."""
    ev = payload.get("hook_event_name")
    r = payload.get("tool_response")
    codice = None
    if isinstance(r, dict):
        for k in ("exit_code", "exitCode", "returnCode", "return_code"):
            # an integer outside SQLite's range would stop the whole monthly file at ingest
            if isinstance(r.get(k), int) and not isinstance(r.get(k), bool) and -(2 ** 63) <= r[k] < 2 ** 63:
                codice = r[k]
                break
        if r.get("interrupted") is True:
            return "interrotto", codice
        if r.get("is_error") is True or r.get("success") is False:
            return "errore", codice
    if ev == "PostToolUseFailure":
        if payload.get("is_interrupt") is True:
            return "interrotto", codice
        return "errore", codice
    if codice not in (None, 0):
        return "errore", codice
    return "ok", codice


def costruisci(payload, env, maschera, bersaglio_e_url, ora=None):
    strumento = payload.get("tool_name")
    if not isinstance(strumento, str) or not strumento:
        return None
    runtime = runtime_di(payload)
    agente, fonte = agente_di(payload, runtime, env)
    inp = payload.get("tool_input")
    bers, passi = bersaglio_e_url(strumento, inp)
    comando = isinstance(inp, dict) and isinstance(inp.get("command"), (str, list))
    bm = _tronca(maschera(bers or ""), maschera)
    urls = []
    for u, passo in passi:
        um = maschera(u)
        if um and um not in [x[0] for x in urls]:
            urls.append((_tronca(um, maschera), passo))
    esito, codice = esito_di(payload)
    orca = {k[5:].lower(): str(env[k])[:120] for k in ORCA_CAMPI if env.get(k)}
    tuid = payload.get("tool_use_id")
    sid = payload.get("session_id")
    return {
        "v": VERSIONE,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ora)) + ".%03dZ" % (int((ora or time.time()) * 1000) % 1000),
        "evento": payload.get("hook_event_name") if isinstance(payload.get("hook_event_name"), str) else None,
        "runtime": runtime,
        "sessione": sid[:200] if isinstance(sid, str) else None,
        "tool_use_id": tuid[:200] if isinstance(tuid, str) else None,
        "agente": agente,
        "agente_fonte": fonte,
        "orca": orca or None,
        "cartella": str(payload.get("cwd"))[:500] if payload.get("cwd") else None,
        "strumento": strumento[:200],
        "bersaglio": bm,
        "comando": comando,
        "url": [{"url": u, "passo": p} for u, p in urls] or None,
        "esito": esito,
        "exit_code": codice,
    }


def _tronca(s, maschera):
    """Same as `tronca` in ingest.py: a cut that never splits `<mascherato>`, the cut tail is
    masked again, text that was already cut is left as is."""
    m = "<mascherato>"
    if len(s) <= MAX_BERSAGLIO + 2 * len(m) + 1:
        return s
    c = s[:MAX_BERSAGLIO]
    i = s.find(m, max(0, MAX_BERSAGLIO - len(m) + 1))
    if 0 <= i < MAX_BERSAGLIO < i + len(m):
        c = s[:i + len(m)]
    return maschera(c + "…")


def _senza_surrogati(o):
    import re  # only here: the hook parent does not pay for the import

    if isinstance(o, str):
        return re.sub("[\ud800-\udfff]", "\ufffd", o)
    if isinstance(o, list):
        return [_senza_surrogati(x) for x in o]
    if isinstance(o, dict):
        return {_senza_surrogati(k): _senza_surrogati(v) for k, v in o.items()}
    return o


def scrivi(riga):
    d = cartella_stato()
    if not d:
        return False
    try:
        dati = (json.dumps(riga, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    except UnicodeEncodeError:
        # a lone surrogate (half an emoji) becomes U+FFFD and the line is written; as a
        # `\\udXXX` escape it would stop ingestion of the whole file
        dati = (json.dumps(_senza_surrogati(riga), ensure_ascii=False, separators=(",", ":"))
                + "\n").encode("utf-8")
    if len(dati) > MAX_RIGA:
        return False
    percorso = os.path.join(d, "azioni-" + riga["ts"][:7] + ".jsonl")
    try:
        dest = _carica("destinazione")  # the shared safe-destination helper (lib/destinazione.py)
    except Exception:
        return False
    # O_RDWR and not O_WRONLY: `pread` is needed to look at the last byte.
    # The helper adds O_NOFOLLOW: a symlink in place of the month file is refused, never followed.
    flag = os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NONBLOCK
    predefinita = not os.environ.get("REGISTRO_AZIONI_HOOK_DIR")
    # A tool that rewrites the file replaces it with a rename under LOCK_EX. Write under
    # LOCK_SH and only if the descriptor is still the file the name points to; otherwise
    # reopen. On the last round, or with no lock within 2 s, write anyway: a lost line
    # cannot be recovered.
    for giro in range(5):
        try:
            # every check (folder, ancestors, regular, ours, one hard link) and the 0600 by descriptor
            fd = dest.apri_destinazione(percorso, flag, stringi_cartella=predefinita)
        except (dest.DestinoNonSicuro, OSError):
            return False  # symlink, hard link, open folder, foreign owner, EACCES...: no line
        try:
            st = os.fstat(fd)
            if _blocca(fd) and giro < 4:
                try:
                    ora = os.stat(percorso)
                except FileNotFoundError:
                    continue
                if (ora.st_dev, ora.st_ino) != (st.st_dev, st.st_ino):
                    continue
            os.write(fd, _dopo_coda(fd, dati))
            return True
        finally:
            os.close(fd)
    return False


def _dopo_coda(fd, dati):
    """If the file ends without a newline (an interrupted write), the new line starts with a
    newline and does not merge with the broken piece. Two hooks on the same tail may leave an
    empty line, which readers skip. Any error here: write as is."""
    try:
        n = os.fstat(fd).st_size
        if n and os.pread(fd, 1, n - 1) != b"\n":
            return b"\n" + dati
    except OSError:
        pass
    return dati


def _blocca(fd):
    """LOCK_SH on the file, up to 2 s. False if the lock does not arrive (write anyway)."""
    try:
        import fcntl
    except ImportError:
        return False
    fine = time.monotonic() + 2
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            if time.monotonic() > fine:
                return False
            time.sleep(0.01)
        except OSError:
            return False


def lavora(payload, ora):
    """Mask and write. Runs in the child process: time spent here does not slow the session."""
    m = _carica("maschera")
    if not getattr(m, "PATTERN_CONDIVISI_OK", False):
        return  # fail-closed on secrets: no line
    b = _carica("bersaglio")
    riga = costruisci(payload, os.environ, m.maschera, b.bersaglio_e_url, ora)
    if riga:
        scrivi(riga)


def main():
    """The hook process reads stdin, hands the work to a detached child and exits.

    The session only waits for Python start-up and reading the payload; loading the
    `maschera.py` regexes (tens of ms) is done by the child, with stdio on /dev/null, in
    its own session (setsid) and with a 5 s alarm. Without fork (error) nothing is
    written: the hook stays fail-open. REGISTRO_AZIONI_HOOK_SINCRONO=1 (tests only)
    does the work in the same process."""
    try:
        ora = time.time()
        # Read bytes, not through the locale encoding (an invalid byte would lose the line
        # silently); a broken byte becomes U+FFFD. The cap is 16 million bytes: 4 million
        # characters even at 4 bytes each, so a multibyte payload is not truncated
        payload = json.loads(sys.stdin.buffer.read(16_000_000).decode("utf-8", "replace") or "null")
        if not isinstance(payload, dict):
            return
        if os.environ.get("REGISTRO_AZIONI_HOOK_SINCRONO") == "1":
            signal.signal(signal.SIGALRM, lambda *_: os._exit(0))
            signal.alarm(5)
            lavora(payload, ora)
            return
        if os.fork() != 0:
            return  # the parent exits at once
        try:
            os.setsid()
            null = os.open(os.devnull, os.O_RDWR)
            for std in (0, 1, 2):
                os.dup2(null, std)
            signal.signal(signal.SIGALRM, signal.SIG_DFL)
            signal.alarm(5)
            lavora(payload, ora)
        except BaseException:
            pass
        finally:
            os._exit(0)
    except BaseException:
        pass


if __name__ == "__main__":
    # maschera.py warns on stderr if the list is missing: nobody reads stderr here
    try:
        sys.stderr = open(os.devnull, "w")
    except Exception:
        pass
    main()
    os._exit(0)
