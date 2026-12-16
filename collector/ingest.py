#!/usr/bin/env python3
"""ingest.py: build the actions registry (SQLite) from agent transcripts and hook lines.

Independent copy born from the author's private version on 10 Dec 2026; it diverges on purpose.

One row per agent action: who (agent and session), when, what (tool, masked target, URLs),
outcome and where the URL came from (provenance). Sources: Claude Code transcripts, Codex
rollouts and the JSONL lines written by `hook.py`. Provenance is computed here, while the
transcript still exists, and stored as a pointer. File contents and tool results never enter
the database.

Usage:
  python3 ingest.py [--db FILE] [--claude-dir D]... [--codex-dir D] [--codex-index F]
                    [--orca-db F] [--hook-dir D] [--all]

Default database: ~/.local/state/registro-azioni/azioni.db (env REGISTRO_AZIONI_DB).
Exit: 0 ok, 2 usage / secret-pattern list missing (fail-closed) / old database format,
3 at least one file not read (listed on stderr, the others are saved), 4 database locked.
SQLite file with 600 permissions, classic journal (no WAL: readers in read-only mode
must not create files). Standard library only.
"""
from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import os
import stat
import re
import shlex
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

_LIB = Path(__file__).resolve().parent / "lib" / "maschera.py"
_spec = importlib.util.spec_from_file_location("maschera", _LIB)
_maschera_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_maschera_mod)
maschera = _maschera_mod.maschera
e_file_env = _maschera_mod.e_file_env

_BERS = Path(__file__).resolve().parent / "lib" / "bersaglio.py"
_spec_b = importlib.util.spec_from_file_location("bersaglio", _BERS)
_bersaglio_mod = importlib.util.module_from_spec(_spec_b)
_spec_b.loader.exec_module(_bersaglio_mod)
URL_RE = _bersaglio_mod.URL_RE
STRUMENTI_BROWSER = _bersaglio_mod.STRUMENTI_BROWSER
CHIAVI_VISIBILI = _bersaglio_mod.CHIAVI_VISIBILI
MAX_VISIBILE = _bersaglio_mod.MAX_VISIBILE
pulisci_url = _bersaglio_mod.pulisci_url
trova_url = _bersaglio_mod.trova_url
chiave_url = _bersaglio_mod.chiave_url
host_inverso = _bersaglio_mod.host_inverso
testo_di = _bersaglio_mod.testo_di
riassumi_input = _bersaglio_mod.riassumi_input
riduci_comando_env = _bersaglio_mod.riduci_comando_env
comando_da_salvare = _bersaglio_mod.comando_da_salvare
riassumi_comando = _bersaglio_mod.riassumi_comando
comando_intero = _bersaglio_mod.comando_intero
bersaglio_e_url = _bersaglio_mod.bersaglio_e_url

_spec_d = importlib.util.spec_from_file_location("destinazione", Path(__file__).resolve().parent / "lib" / "destinazione.py")
_destinazione_mod = importlib.util.module_from_spec(_spec_d)
_spec_d.loader.exec_module(_destinazione_mod)
DestinoNonSicuro = _destinazione_mod.DestinoNonSicuro

HOME = Path.home()
DB_PREDEFINITO = HOME / ".local/state/registro-azioni/azioni.db"
CLAUDE_DIRS = [Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude") / "projects"]
CODEX_DIR = HOME / ".codex/sessions"
CODEX_INDEX = HOME / ".codex/session_index.jsonl"
# lines written by the PostToolUse hook (hook.py): azioni-YYYY-MM.jsonl
HOOK_DIR = Path(os.environ.get("REGISTRO_AZIONI_HOOK_DIR") or HOME / ".local/state/registro-azioni/hook")
# Orca keeps its data in the app data folder: `~/Library/Application Support/orca` on macOS. Elsewhere
# the usual folder of a desktop app is used (`$XDG_CONFIG_HOME` or `~/.config`, then `orca`): an
# assumption, not checked on an Orca install. `--orca-db` overrides both.
ORCA_DB = (HOME / "Library/Application Support/orca/agent-hooks/agent-identities.db" if sys.platform == "darwin"
           else Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "orca/agent-hooks/agent-identities.db")
MAX_BERSAGLIO = 2000
ATTESA_DB_S = float(os.environ.get("REGISTRO_AZIONI_ATTESA_S") or 30)

SCHEMA = """
CREATE TABLE IF NOT EXISTS azioni (
  id            INTEGER PRIMARY KEY,
  chiave        TEXT NOT NULL UNIQUE,      -- runtime:tool_use_id (Codex: item id or call_id)
  runtime       TEXT NOT NULL,             -- claude | codex
  sessione      TEXT NOT NULL,
  ts            TEXT,                      -- ISO UTC, …Z
  agente        TEXT,                      -- e.g. claude:claude-desktop, claude-subagent:verifier, orca/codex:codex_exec
  agente_fonte  TEXT,                      -- direct (record or file field) | inferred (heuristic)
  cartella      TEXT,
  strumento     TEXT NOT NULL,
  bersaglio     TEXT,                      -- command, file, arguments: masked
  url           TEXT,                      -- masked
  esito         TEXT,                      -- ok | errore | negato | interrotto | senza-esito
  exit_code     INTEGER,
  prov_tipo     TEXT,                      -- see TIPI_PROVENIENZA
  prov_rif      TEXT,                      -- key of the source action or message uuid
  prov_ts       TEXT,
  prov_descr    TEXT,                      -- masked, never the text of the result
  fonte_file    TEXT,                      -- the first file that brought the action
  ingest_ts     TEXT
);
CREATE INDEX IF NOT EXISTS azioni_ts ON azioni(ts);
CREATE INDEX IF NOT EXISTS azioni_sessione ON azioni(sessione);
CREATE TABLE IF NOT EXISTS azioni_url (      -- every URL opened by an action (browser_batch, commands with several URLs)
  chiave     TEXT NOT NULL,                  -- azioni.chiave
  url        TEXT NOT NULL,                  -- masked
  prov_tipo  TEXT,
  prov_rif   TEXT,
  prov_ts    TEXT,
  prov_descr TEXT,
  UNIQUE(chiave, url)
);
CREATE TABLE IF NOT EXISTS azioni_prompt_url ( -- URLs in the prompt of an Agent/Task call and where they came from
  chiave     TEXT NOT NULL,                  -- azioni.chiave of the parent call
  url_chiave TEXT NOT NULL,                  -- chiave_url of the masked URL
  url        TEXT,                           -- masked
  prov_tipo  TEXT,
  prov_rif   TEXT,
  prov_ts    TEXT,
  prov_descr TEXT,
  UNIQUE(chiave, url_chiave)
);
CREATE TABLE IF NOT EXISTS deleghe (
  figlia TEXT PRIMARY KEY NOT NULL,
  madre TEXT NOT NULL CHECK(madre <> figlia)
);
CREATE INDEX IF NOT EXISTS deleghe_madre ON deleghe(madre);
CREATE TRIGGER IF NOT EXISTS deleghe_pota AFTER DELETE ON azioni BEGIN
  DELETE FROM deleghe WHERE figlia=OLD.chiave OR madre=OLD.chiave;
END;
CREATE TABLE IF NOT EXISTS sessioni (
  sessione   TEXT PRIMARY KEY,
  runtime    TEXT,
  titolo     TEXT,
  agente     TEXT,
  orca_sessione TEXT,
  cartella   TEXT,
  fonte_file TEXT
);
CREATE TABLE IF NOT EXISTS file_letti (
  percorso TEXT PRIMARY KEY,
  size     INTEGER,
  mtime    REAL,
  azioni   INTEGER,
  ingest_ts TEXT
);
"""
# Columns added after the first version: they are added to existing databases.
MIGRAZIONI = [("azioni_url", "esito", "TEXT"), ("azioni", "orca", "TEXT"),  # orca: pane, tab, worktree
              ("azioni_url", "host_inv", "TEXT")]  # host_inv: lib/bersaglio.py host_inverso
# Indexes on migrated columns, created after the migrations. The old indexes on the full URL
# are dropped: no query used them (the panel searches by host, and `LIKE '%...%'` cannot use them).
INDICI = """
CREATE INDEX IF NOT EXISTS azioni_ambito_ts ON azioni(cartella, orca, ts);
CREATE INDEX IF NOT EXISTS azioni_url_host ON azioni_url(host_inv);
DROP INDEX IF EXISTS azioni_idx_url;
DROP INDEX IF EXISTS azioni_url_url;
"""
# Format version (PRAGMA user_version). 0 = database of the first steps: agent names without
# `orca/`, blocked execs missing, URLs without outcome. Files already read are not re-read,
# so an ingest on top of that format would give a mixed registry: ingest stops and asks for
# a new database.
FORMATO = 2

# A lone surrogate (`\\udXXX` in a JSON, half an emoji cut) cannot be encoded in UTF-8 and SQLite
# rejects it, stopping the whole file; it becomes U+FFFD (half a character is lost, the line
# enters). Brackets nested beyond the recursion limit are an unreadable line like the others
# (ValueError), not an error of the file.
_SURROGATO_RE = re.compile("[\ud800-\udfff]")


def senza_surrogati(o):
    if isinstance(o, str):
        return _SURROGATO_RE.sub("\ufffd", o)
    if isinstance(o, list):
        return [senza_surrogati(x) for x in o]
    if isinstance(o, dict):
        return {senza_surrogati(k): senza_surrogati(v) for k, v in o.items()}
    return o


def intero_sqlite(x):
    """An integer outside SQLite's range (signed 64 bit) raises OverflowError at bind time and used
    to cancel the whole file; it becomes None, like a non-integer."""
    if isinstance(x, int) and not isinstance(x, bool) and -(2 ** 63) <= x < 2 ** 63:
        return x
    return None


def _testo(x):
    """A text field of another type (list, object) raises InterfaceError at bind time."""
    return x if isinstance(x, str) else None


def _ts_hook(x):
    """A numeric `ts` (epoch in seconds, fractional, or milliseconds) is converted with `norm_ts`;
    a number that is not a date (out of range, NaN) and any type that is neither text nor number
    give None, without stopping the file."""
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        try:
            return norm_ts(x)
        except (OverflowError, ValueError, OSError):
            return None
    return norm_ts(_testo(x))


def carica_json(testo: str):
    try:
        return senza_surrogati(json.loads(testo))
    except RecursionError as e:
        raise ValueError("JSON annidato oltre il limite di ricorsione") from e



class FormatoVecchio(Exception):
    pass

# Provenance types. messaggio-utente only holds for a message written by a person: system
# reminders, summaries, notifications, messages from other sessions and subagent prompts
# have their own type.
TIPI_PROVENIENZA = ("messaggio-utente", "contesto-sistema", "messaggio-sessione", "notifica-task",
                    "prompt-subagente", "risultato-strumento", "allegato", "testo-agente", "azione-precedente")

NAVIGATO_RE = re.compile(r"Navigated to\s+(\S+)")
PASSO_FALLITO_RE = re.compile(r"actions\[(\d+)\]\s*\([^)]*\)\s*failed")
GATE_RE = re.compile(
    r"blocked by|blocking as a precaution|hook error|pretooluse|doesn't want to proceed|user rejected|"
    r"was rejected|rejected by|not allowed by|denied by|permission to use [^\n]{0,80}(?:was|has been) denied|"
    r"automode|auto mode|command blocked|requires approval")
NEGAZIONI = {"permission-rule": "negato", "automode-blocked": "negato", "user-rejected": "negato",
             "interrupted": "interrotto"}


# --------------------------------------------------------------------------- utilities

def avvisa(msg: str) -> None:
    print(f"registro-azioni: {msg}", file=sys.stderr)


def ora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _parse_iso(s: str) -> datetime | None:
    s = s.strip()
    if not s:
        return None
    s = re.sub(r"[Zz]$", "+00:00", s)
    s = re.sub(r"(\.\d{6})\d+", r"\1", s)          # nanoseconds -> microseconds
    s = re.sub(r"(\.\d{1,5})(?=[+-]|$)", lambda m: m.group(1).ljust(7, "0"), s)
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def norm_ts(ts) -> str | None:
    """Time of a record -> ISO UTC `YYYY-MM-DDTHH:MM:SS.mmmZ` (left as is if it cannot be read)."""
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        d = datetime.fromtimestamp(ts / 1000 if ts > 1e11 else ts, timezone.utc)
    else:
        d = _parse_iso(str(ts))
        if d is None:
            return str(ts)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def tronca(s: str, n: int = MAX_BERSAGLIO) -> str:
    """Already masked text cut to `n` characters plus an ellipsis, stable: the cut never splits a
    `<mascherato>`, the cut tail is masked again (a trailing `--token=` covers the ellipsis) and
    text that was already cut is not cut again (margin of two masks). So
    `maschera(tronca(x)) == tronca(x)`. The hook has the same rule (`_tronca`)."""
    m = _maschera_mod.MASK
    if len(s) <= n + 2 * len(m) + 1:
        return s
    c = s[:n]
    i = s.find(m, max(0, n - len(m) + 1))
    if 0 <= i < n < i + len(m):
        c = s[:i + len(m)]
    return maschera(c + "…")


def db_path(args) -> Path:
    return Path(getattr(args, "db", None) or os.environ.get("REGISTRO_AZIONI_DB") or DB_PREDEFINITO).expanduser()


def _prepara_destinazione(p: Path):
    """Opens the database through the shared safe-destination helper (`lib/destinazione.py`): every
    component walked with descriptors, no open folder or replaceable link on the way, O_NOFOLLOW,
    regular file owned by us with a single hard link, mode 0600 by descriptor (the default folder is
    tightened to 0700). Returns (descriptor, fully resolved path)."""
    return _destinazione_mod.apri_destinazione(p, os.O_RDWR | os.O_CREAT, con_percorso=True,
                                               stringi_cartella=(p.parent == DB_PREDEFINITO.parent))


# The index stores trigram postings only. External content stays in azioni.
# Rebuild and install the triggers atomically so a reader never sees a partial index.
RICERCA_SQL = """
CREATE VIRTUAL TABLE azioni_ricerca USING fts5(
  bersaglio, url, content='azioni', content_rowid='id',
  tokenize='trigram', detail=none, columnsize=0
);
INSERT INTO azioni_ricerca(azioni_ricerca) VALUES('rebuild');
CREATE TRIGGER ricerca_insert AFTER INSERT ON azioni BEGIN
  INSERT INTO azioni_ricerca(rowid,bersaglio,url) VALUES(new.id,new.bersaglio,new.url);
END;
CREATE TRIGGER ricerca_delete AFTER DELETE ON azioni BEGIN
  INSERT INTO azioni_ricerca(azioni_ricerca,rowid,bersaglio,url)
    VALUES('delete',old.id,old.bersaglio,old.url);
END;
CREATE TRIGGER ricerca_update AFTER UPDATE OF id,bersaglio,url ON azioni
WHEN old.id IS NOT new.id OR old.bersaglio IS NOT new.bersaglio OR old.url IS NOT new.url BEGIN
  INSERT INTO azioni_ricerca(azioni_ricerca,rowid,bersaglio,url)
    VALUES('delete',old.id,old.bersaglio,old.url);
  INSERT INTO azioni_ricerca(rowid,bersaglio,url) VALUES(new.id,new.bersaglio,new.url);
END;
"""


def indice_ricerca(con: sqlite3.Connection) -> None:
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='azioni_ricerca'").fetchone():
        return
    try:
        con.executescript("BEGIN IMMEDIATE;\n" + RICERCA_SQL + "COMMIT;")
    except sqlite3.Error as exc:
        con.rollback()
        # Some system builds lack FTS5 or the trigram tokenizer.
        if not isinstance(exc, sqlite3.OperationalError) or not any(
                msg in str(exc) for msg in ("no such module: fts5", "no such tokenizer: trigram")):
            raise


def apri_scrittura(p: Path) -> sqlite3.Connection:
    fd, p = _prepara_destinazione(p)  # from here on `p` is the resolved path: no symlink in it
    try:
        con = sqlite3.connect(p, timeout=ATTESA_DB_S)
        # SQLite opens the path by itself: check it is still the file we validated
        try:
            now, mine = os.lstat(p), os.fstat(fd)
            if stat.S_ISLNK(now.st_mode) or (now.st_dev, now.st_ino) != (mine.st_dev, mine.st_ino):
                con.close()
                raise DestinoNonSicuro(f"{p} changed while it was being opened")
        except FileNotFoundError:
            con.close()
            raise DestinoNonSicuro(f"{p} disappeared while it was being opened")
    finally:
        os.close(fd)
    esisteva = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='azioni'").fetchone()
    if esisteva and con.execute("PRAGMA user_version").fetchone()[0] < FORMATO:
        con.close()
        raise FormatoVecchio(str(p))
    con.execute("PRAGMA journal_mode=DELETE")
    con.executescript(SCHEMA)
    if not esisteva:
        con.execute(f"PRAGMA user_version={FORMATO}")
    for tab, col, tipo in MIGRAZIONI:
        if col not in {r[1] for r in con.execute(f"PRAGMA table_info({tab})")}:
            con.execute(f"ALTER TABLE {tab} ADD COLUMN {col} {tipo}")
    con.executescript(INDICI)
    indice_ricerca(con)
    righe = con.execute("SELECT rowid, url FROM azioni_url WHERE host_inv IS NULL").fetchall()
    con.executemany("UPDATE azioni_url SET host_inv=? WHERE rowid=?", [(host_inverso(u), r) for r, u in righe])
    con.commit()
    return con


# --------------------------------------------------------------------------- extraction

# Keys whose value (short, scalar) enters the target. Everything else (typed text, a form
# `value`, JavaScript code, a message body, prompts) enters only as `<key: N car.>`: the
# registry says what was done, not what was written. From the browser tools the URLs inside
# free texts are extracted anyway (a URL typed in the address bar, `location.href = ...`),
# on their own.
def esito_da_risultato(blocco: dict, record: dict | None = None) -> str:
    record = record or {}
    kind = record.get("toolDenialKind")
    if isinstance(kind, str) and kind in NEGAZIONI:
        return NEGAZIONI[kind]
    pd = record.get("permissionDecision")
    if isinstance(pd, dict) and str(pd.get("decision", "")).lower() in ("deny", "reject", "denied", "rejected"):
        return "negato"
    if blocco.get("is_error"):
        testo = testo_di(blocco.get("content"))[:600].lower()
        return "negato" if GATE_RE.search(testo) else "errore"
    return "ok"


class Fonte:
    """Texts seen in the session before each action, to compute provenance.

            Lives only in memory while one session is ingested: the database gets the pointer,
            never the text. The URLs of each text go in an index (form without scheme and
            trailing `/` -> first event that contains it): the search is by whole URL, not by
            substring, and costs O(1) per URL.
            """

    def __init__(self):
        self.eventi: list[tuple[str, str, str, str]] = []  # (ts, tipo, rif, descr)
        self.indice: dict[str, int] = {}

    def aggiungi(self, ts, tipo, rif, descr, testo):
        if not testo:
            return
        i = len(self.eventi)
        self.eventi.append((norm_ts(ts) or "", tipo, rif or "", descr or ""))
        for u in trova_url(testo):
            self.indice.setdefault(chiave_url(u), i)

    def n(self) -> int:
        return len(self.eventi)

    def cerca(self, url: str, prima_di_idx: int):
        if not url:
            return None
        i = self.indice.get(chiave_url(url))
        return self.eventi[i] if i is not None and i < prima_di_idx else None


_REMINDER_RE = re.compile(r"<system-reminder>.*?(?:</system-reminder>|\Z)", re.S)


def parti_messaggio(testo: str, tipo_base: str) -> list[tuple[str, str]]:
    """Split a message into (type, text): system reminders are not the user's."""
    if not testo:
        return []
    out = [("contesto-sistema", m.group(0)) for m in _REMINDER_RE.finditer(testo)]
    resto = _REMINDER_RE.sub("", testo).strip()
    if resto:
        tipo = tipo_base
        if tipo_base == "messaggio-utente":
            if resto.startswith(("This session is being continued", "<environment_context>", "# AGENTS.md",
                                 "<user_instructions>", "Caveat:")):
                tipo = "contesto-sistema"
            elif resto.startswith("<task-notification>"):
                tipo = "notifica-task"
            elif resto.startswith(("Another Claude session", "<cross-session-message")):
                tipo = "messaggio-sessione"
        out.append((tipo, resto))
    return out


def _orca_mappa(orca_db: Path | None, esplicito: bool) -> dict[str, tuple[str, str]]:
    """provider_session_id -> (agent, orca_session_id), read-only.

            If the file exists but cannot be read (or was asked for and is missing) say so on
            stderr: a silently empty map would make the `orca/` prefix disappear.
            """
    if not orca_db or not Path(orca_db).exists():
        if esplicito:
            avvisa(f"Orca database missing: {orca_db} (Orca link not computed)")
        return {}
    try:
        con = sqlite3.connect(Path(orca_db).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        righe = con.execute(
            "SELECT l.provider_session_id, l.agent, l.orca_session_id FROM provider_links l").fetchall()
        con.close()
        return {str(r[0]): (r[1], r[2]) for r in righe}
    except sqlite3.Error as e:
        avvisa(f"Orca database not readable ({orca_db}: {e}): Orca link from folder and originator only")
        return {}


def _in_orca(cwd) -> bool:
    return "/orca/workspaces/" in str(cwd or "")


# --------------------------------------------------------------------------- Claude

def _claude_agente(path: Path, record: dict, orca: dict, sid: str) -> tuple[str, str]:
    if path.parent.name == "subagents":
        base, af = "claude-subagent", "inferred"
        try:
            t = carica_json(path.with_suffix(".meta.json").read_text()).get("agentType")
            if isinstance(t, str) and t:
                base, af = f"claude-subagent:{t}", "direct"
        except (OSError, ValueError, AttributeError):
            pass
    else:
        ep = record.get("entrypoint")
        base, af = (f"claude:{ep}", "direct") if isinstance(ep, str) and ep else ("claude", "inferred")
    # an `orca` entrypoint (also in subagents) is direct proof, like the link in the map:
    # without it, an Orca session outside /orca/workspaces/ would get two names
    if sid in orca or record.get("entrypoint") == "orca":
        return f"orca/{base}", "direct"
    if _in_orca(record.get("cwd")):
        return f"orca/{base}", "inferred"
    return base, af


def _nuova_azione(runtime, chiave, sid, ts, agente, af, cartella, strumento, bers, passi, path, idx):
    bm = maschera(bers)
    return {"chiave": chiave, "runtime": runtime, "sessione": sid, "ts": norm_ts(ts), "agente": agente,
            "agente_fonte": af, "cartella": cartella, "strumento": strumento, "_bers_m": bm, "_passi": list(passi),
            "esito": "senza-esito", "exit_code": None, "fonte_file": str(path), "_idx": idx, "_passo_fallito": None}


def ingest_claude(path: Path, orca: dict) -> tuple[list[dict], dict, int]:
    """Actions of one Claude transcript. A file that cannot be opened raises OSError."""
    azioni: list[dict] = []
    per_id: dict[str, dict] = {}
    fonte = Fonte()
    sess = {"titolo": None, "sessione": None, "cartella": None, "agente": None}
    anomalie = 0
    subagent = path.parent.name == "subagents"
    primo_utente = True
    # a subagent prompt points to the parent Agent call (toolUseId of meta.json), so
    # provenance can climb from there. Without the meta file the message uuid stays.
    rif_madre = None
    if subagent:
        try:
            tu = carica_json(path.with_suffix(".meta.json").read_text()).get("toolUseId")
            rif_madre = f"claude:{tu}" if isinstance(tu, str) and tu else None
        except (OSError, ValueError, AttributeError):
            pass
    with open(path, encoding="utf-8", errors="replace") as fh:
        for riga in fh:
            try:
                o = carica_json(riga)
            except ValueError:
                anomalie += 1
                continue
            if not isinstance(o, dict):
                anomalie += 1
                continue
            t = o.get("type")
            if t in ("custom-title", "ai-title") and not sess["titolo"]:
                tit = o.get("customTitle") or o.get("aiTitle")
                sess["titolo"] = tit if isinstance(tit, str) else None
            if t == "attachment":
                att = o.get("attachment")
                fonte.aggiungi(o.get("timestamp"), "allegato", o.get("uuid"), "allegato della sessione",
                               json.dumps(att, ensure_ascii=False) if att is not None else "")
                continue
            if t not in ("assistant", "user"):
                continue  # api-request* holds tool schemas: false positives
            msg = o.get("message") if isinstance(o.get("message"), dict) else {}
            sid = str(o.get("sessionId") or path.stem)
            sess["sessione"] = sess["sessione"] or sid
            sess["cartella"] = sess["cartella"] or (o.get("cwd") if isinstance(o.get("cwd"), str) else None)
            ts = o.get("timestamp")
            c = msg.get("content")
            if t == "user":
                origin = o.get("origin") if isinstance(o.get("origin"), dict) else {}
                kind = origin.get("kind")
                if subagent and primo_utente:
                    base = "prompt-subagente"
                elif o.get("isMeta") or o.get("isCompactSummary"):
                    base = "contesto-sistema"
                elif kind == "peer":
                    base = "messaggio-sessione"
                elif kind == "task-notification":
                    base = "notifica-task"
                else:
                    base = "messaggio-utente"
                testi = [c] if isinstance(c, str) else [
                    b.get("text") for b in (c if isinstance(c, list) else [])
                    if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)]
                for tx in testi:
                    for tipo, parte in parti_messaggio(tx, base):
                        rif = rif_madre if tipo == "prompt-subagente" and rif_madre else o.get("uuid")
                        fonte.aggiungi(ts, tipo, rif, "messaggio nella sessione" if tipo == "messaggio-utente"
                                       else tipo.replace("-", " "), parte)
                if testi:
                    primo_utente = False
            if not isinstance(c, list):
                continue
            for b in c:
                if not isinstance(b, dict):
                    continue
                bt = b.get("type")
                if t == "assistant" and bt == "text":
                    fonte.aggiungi(ts, "testo-agente", o.get("uuid"), "testo scritto dall'agente", b.get("text"))
                elif t == "assistant" and bt == "tool_use":
                    tid = b.get("id")
                    if not isinstance(tid, str) or not tid or tid in per_id:
                        continue
                    nome = b.get("name")
                    nome = nome if isinstance(nome, str) and nome else "?"
                    agente, af = _claude_agente(path, o, orca, sid)
                    bers, passi = bersaglio_e_url(nome, b.get("input"))
                    a = _nuova_azione("claude", f"claude:{tid}", sid, ts, agente, af,
                                      o.get("cwd") if isinstance(o.get("cwd"), str) else None,
                                      nome, bers, passi, path, fonte.n())
                    per_id[tid] = a
                    azioni.append(a)
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    if nome in ("Agent", "Task") and isinstance(inp.get("prompt"), str):
                        a["_prompt_url"] = trova_url(inp["prompt"])
                    sess["agente"] = sess["agente"] or agente
                    fonte.aggiungi(ts, "azione-precedente", f"claude:{tid}", f"{nome} {a['_bers_m'][:200]}",
                                   json.dumps(b.get("input"), ensure_ascii=False))
                elif t == "user" and bt == "tool_result":
                    tid = b.get("tool_use_id")
                    a = per_id.get(tid) if isinstance(tid, str) else None
                    testo_ris = testo_di(b.get("content"))
                    if a:
                        a["esito"] = esito_da_risultato(b, o)
                        if b.get("is_error"):
                            m = PASSO_FALLITO_RE.search(testo_ris)
                            a["_passo_fallito"] = int(m.group(1)) if m else None
                        nome_b = a["strumento"].split("__")[-1]
                        if nome_b in STRUMENTI_BROWSER or "browser" in a["strumento"].lower():
                            for u in NAVIGATO_RE.findall(testo_ris):  # real destination (redirect, click)
                                u = pulisci_url(u)
                                if u not in [x for x, _ in a["_passi"]]:
                                    a["_passi"].append((u, None))
                    descr = f"risultato di {a['strumento']} {a['_bers_m'][:200]}" if a else "risultato di strumento"
                    fonte.aggiungi(ts, "risultato-strumento", f"claude:{tid}", descr, testo_ris)
    for a in azioni:
        _finalizza(a, fonte)
    return azioni, sess, anomalie


def _finalizza(a: dict, fonte: Fonte) -> None:
    passi = a.pop("_passi")
    bm = a.pop("_bers_m")
    idx = a.pop("_idx")
    k = a.pop("_passo_fallito")
    a["_prompt_righe"] = []
    for u in a.pop("_prompt_url", []):
        um = maschera(u)
        riga = {"url_chiave": chiave_url(um), "url": um, "prov_tipo": None, "prov_rif": None, "prov_ts": None,
                "prov_descr": None}
        ev = fonte.cerca(u, idx)
        if ev:
            riga["prov_ts"], riga["prov_tipo"], riga["prov_rif"], descr = ev
            riga["prov_descr"] = tronca(maschera(descr), 400)
        if riga["url_chiave"] and riga["url_chiave"] not in [x["url_chiave"] for x in a["_prompt_righe"]]:
            a["_prompt_righe"].append(riga)
    a["bersaglio"] = tronca(bm)
    a["prov_tipo"] = a["prov_rif"] = a["prov_ts"] = a["prov_descr"] = None
    a["_url_righe"] = []
    visti = set()
    for u, passo in passi:
        um = maschera(u)
        if um in visti:
            continue
        visti.add(um)
        esito = a["esito"]
        if k is not None and passo is not None:
            esito = "ok" if passo < k else (a["esito"] if passo == k else "non-eseguito")
        riga = {"url": um, "esito": esito, "prov_tipo": None, "prov_rif": None, "prov_ts": None, "prov_descr": None}
        ev = fonte.cerca(u, idx)
        if ev:
            riga["prov_ts"], riga["prov_tipo"], riga["prov_rif"], descr = ev
            riga["prov_descr"] = tronca(maschera(descr), 400)
        a["_url_righe"].append(riga)
    aperti = [r for r in a["_url_righe"] if r["esito"] != "non-eseguito"] or a["_url_righe"]
    a["url"] = aperti[0]["url"] if aperti else None
    if aperti:  # the action row carries the provenance of the first URL opened
        for c in ("prov_tipo", "prov_rif", "prov_ts", "prov_descr"):
            a[c] = aperti[0][c]


# --------------------------------------------------------------------------- Codex

def _codex_titoli(index: Path) -> dict[str, str]:
    out = {}
    try:
        testo = index.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for r in testo.split("\n"):  # U+2028 and the like appear unescaped in Codex JSON
        if not r.strip():
            continue
        try:
            o = carica_json(r)
        except ValueError:
            continue
        if isinstance(o, dict) and isinstance(o.get("id"), str):
            out[o["id"]] = o.get("thread_name") if isinstance(o.get("thread_name"), str) else None
    return out


_SHELL_ARGV = frozenset(("bash", "sh", "zsh", "dash", "ksh", "fish"))


def _codex_comando(cmd) -> str:
    if isinstance(cmd, list):
        if len(cmd) >= 3 and cmd[1] in ("-lc", "-c") and str(cmd[0]).rsplit("/", 1)[-1] in _SHELL_ARGV:
            return str(cmd[2])  # only a shell takes a script after -c (`psql -c`, `python3 -c` do not)
        return shlex.join(map(str, cmd))  # quoted: an argument with `;` or a newline stays one word
    return str(cmd or "")


_CMD_IN_SCRIPT_RE = re.compile(r"""\bcmd\s*:\s*"((?:[^"\\]|\\.){0,20000})\"""")


def _comandi_da_script(script: str) -> list[str]:
    """The `cmd:"..."` values of a Codex `exec` script (wrapper of exec_command)."""
    out = []
    for m in _CMD_IN_SCRIPT_RE.finditer(script or ""):
        try:
            out.append(carica_json('"' + m.group(1) + '"'))
        except ValueError:
            out.append(m.group(1))
    return out


def _esito_codex(status, exit_code=None) -> str:
    s = str(status or "")
    if s in ("declined", "denied", "rejected", "blocked"):
        return "negato"
    if s == "completed" and exit_code in (0, None):
        return "ok"
    return "errore" if s else "senza-esito"


def ingest_codex(path: Path, orca: dict, titoli: dict) -> tuple[list[dict], dict, int]:
    """Actions of one Codex transcript. A file that cannot be opened raises OSError.

        Primary source: the `item_completed` lines (CommandExecution, McpToolCall ...).
        A `custom_tool_call exec` is a wrapper of the same actions and is not counted,
        **except** when no completed item arrived between the call and its output: that is
        the case of a command blocked by a gate before it started. Then it enters as an
        action of its own (`exec_command`), with the outcome from the output or
        `senza-esito` if the output is missing.
        """
    azioni: list[dict] = []
    visti: set[str] = set()
    fonte = Fonte()
    sess = {"titolo": None, "sessione": None, "cartella": None, "agente": None}
    legacy: dict[str, dict] = {}
    ctc: dict[str, dict] = {}           # call_id -> {"a": action, "n": items seen, "chiuso": bool}
    ha_item = False
    anomalie = 0
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        # only "\n": splitlines() would split on U+2028, U+2029 and U+0085,
        # which Codex JSON does not escape
        righe = [r.rstrip("\r") for r in fh.read().split("\n") if r.strip()]
    agente, af = "codex", "inferred"
    for riga in righe:
        try:
            o = carica_json(riga)
        except ValueError:
            anomalie += 1
            continue
        if not isinstance(o, dict):
            anomalie += 1
            continue
        t = o.get("type")
        p = o.get("payload") if isinstance(o.get("payload"), dict) else {}
        ts = o.get("timestamp")
        sid_corr = sess["sessione"] or path.stem
        if t == "session_meta":
            sid = p.get("id") or p.get("session_id")
            sid = str(sid) if sid else None
            sess["sessione"] = sid
            sess["cartella"] = p.get("cwd") if isinstance(p.get("cwd"), str) else None
            src = p.get("thread_source")
            orig = p.get("originator")
            agente = f"codex:{orig or '?'}"
            if src and src != "user":
                agente += f":{src}"
            af = "direct" if orig else "inferred"
            if sid in orca or str(orig or "").lower().startswith("orca"):
                agente, af = f"orca/{agente}", "direct"
            elif _in_orca(sess["cartella"]):
                agente, af = f"orca/{agente}", "inferred"
            sess["agente"] = agente
            sess["titolo"] = titoli.get(sid)
            continue
        if t == "event_msg" and p.get("type") == "item_completed":
            it = p.get("item") if isinstance(p.get("item"), dict) else {}
            ity = it.get("type")
            iid = it.get("id")
            if ity == "UserMessage":
                for tipo, parte in parti_messaggio(testo_di(it.get("content")), "messaggio-utente"):
                    fonte.aggiungi(ts, tipo, iid, "messaggio nella sessione" if tipo == "messaggio-utente"
                                   else tipo.replace("-", " "), parte)
                continue
            if ity == "AgentMessage":
                fonte.aggiungi(ts, "testo-agente", iid, "testo scritto dall'agente",
                               testo_di(it.get("content")) or str(it.get("text") or ""))
                continue
            if ity in ("Reasoning",) or not isinstance(iid, str) or not iid or iid in visti:
                continue
            ha_item = True
            visti.add(iid)
            for v in ctc.values():
                if not v["chiuso"]:
                    v["n"] += 1
            exit_code = None
            if ity == "CommandExecution":
                strumento = "shell"
                grezzo = _codex_comando(it.get("command"))
                testo_fonte = riduci_comando_env(grezzo)  # URLs and provenance: the whole command
                bers = comando_da_salvare(grezzo)          # stored: reduced unless COMANDO_INTERO
                passi = [(u, None) for u in trova_url(testo_fonte)]
                exit_code = it.get("exit_code")
                uscita = str(it.get("aggregated_output") or "")
                esito = _esito_codex(it.get("status"), exit_code)
                cartella = str(it.get("cwd") or "").replace("file://", "") or sess["cartella"]
            elif ity == "McpToolCall":
                strumento = f"mcp:{it.get('server')}.{it.get('tool')}"
                bers, passi = bersaglio_e_url(str(it.get("tool")), it.get("arguments") or {})
                testo_fonte = bers
                esito = _esito_codex(it.get("status"))
                uscita = testo_di((it.get("result") or {}).get("content")) if isinstance(it.get("result"), dict) else ""
                cartella = sess["cartella"]
            else:
                strumento = str(ity or "?")
                ridotto = {k: v for k, v in it.items() if k not in ("aggregated_output", "result", "output", "id")}
                bers, passi = bersaglio_e_url(strumento, ridotto)
                testo_fonte = bers
                esito = "ok" if it.get("status") in ("completed", None) else _esito_codex(it.get("status"))
                uscita = testo_di(it.get("result") or it.get("output"))
                cartella = sess["cartella"]
            a = _nuova_azione("codex", f"codex:{iid}", sid_corr, ts, agente, af, cartella, strumento, bers,
                              passi, path, fonte.n())
            a["esito"] = esito
            a["exit_code"] = intero_sqlite(exit_code)
            azioni.append(a)
            fonte.aggiungi(ts, "azione-precedente", a["chiave"], f"{strumento} {a['_bers_m'][:200]}", testo_fonte)
            fonte.aggiungi(ts, "risultato-strumento", a["chiave"], f"risultato di {strumento} {a['_bers_m'][:200]}",
                           uscita)
            continue
        pt = p.get("type")
        if t == "response_item" and pt == "custom_tool_call":
            cid = p.get("call_id") or p.get("id")
            if not isinstance(cid, str) or cid in ctc:
                continue
            script = p.get("input") if isinstance(p.get("input"), str) else json.dumps(p.get("input"), ensure_ascii=False)
            cmds = _comandi_da_script(script)
            if cmds:
                ridotti = [riduci_comando_env(c) for c in cmds]
                bers = " ; ".join(comando_da_salvare(c) for c in cmds)
                strumento = "exec_command"
            else:
                ridotti = [riduci_comando_env(script)]
                bers = f"<script: {len(script)} car.>"
                strumento = str(p.get("name") or "custom_tool_call")
            # URLs only from the reduced text: what is written to an environment file is content
            passi = [(u, None) for u in trova_url(" ".join(ridotti))]
            a = _nuova_azione("codex", f"codex:{cid}", sid_corr, ts, agente, af, sess["cartella"], strumento,
                              bers, passi, path, fonte.n())
            ctc[cid] = {"a": a, "n": 0, "chiuso": False}
            fonte.aggiungi(ts, "azione-precedente", a["chiave"], f"{strumento} {a['_bers_m'][:200]}", script)
            continue
        if t == "response_item" and pt == "custom_tool_call_output":
            cid = p.get("call_id")
            v = ctc.get(cid) if isinstance(cid, str) else None
            out = p.get("output")
            txt = out if isinstance(out, str) else testo_di(out)
            if v and not v["chiuso"]:
                v["chiuso"] = True
                low = txt[:2000].lower()
                if GATE_RE.search(low):
                    v["a"]["esito"] = "negato"
                elif "script failed" in low or "script error" in low:
                    v["a"]["esito"] = "errore"
                elif "script completed" in low:
                    v["a"]["esito"] = "ok"
            fonte.aggiungi(ts, "risultato-strumento", f"codex:{cid}", "risultato di exec", txt)
            continue
        # Previous format (function_call / local_shell_call): used only if the file has no
        # item_completed, so the same action is not counted twice.
        if t == "response_item" and pt in ("function_call", "local_shell_call"):
            cid = p.get("call_id") or p.get("id")
            if not isinstance(cid, str) or not cid:
                continue
            args = p.get("arguments")
            try:
                args = carica_json(args) if isinstance(args, str) else (args or p.get("action") or {})
            except ValueError:
                args = {"raw": args}
            if isinstance(args, dict) and "command" in args:
                args = {**args, "command": _codex_comando(args["command"])}
            nome = str(p.get("name") or "shell")
            bers, passi = bersaglio_e_url(nome, args)
            legacy[cid] = _nuova_azione("codex", f"codex:{cid}", sid_corr, ts, agente, af, sess["cartella"],
                                        str(p.get("name") or pt), bers, passi, path, fonte.n())
            # provenance reads the whole command, like the CommandExecution and exec branches
            testo_fonte = (riduci_comando_env(args["command"]) if isinstance(args, dict)
                           and isinstance(args.get("command"), str) else bers)
            fonte.aggiungi(ts, "azione-precedente", f"codex:{cid}", f"{nome} {legacy[cid]['_bers_m'][:200]}",
                           testo_fonte)
        elif t == "response_item" and pt == "function_call_output":
            cid = p.get("call_id")
            out = p.get("output")
            txt = testo_di(out) if not isinstance(out, str) else out
            if isinstance(cid, str) and cid in legacy:
                legacy[cid]["esito"] = "negato" if GATE_RE.search(txt[:2000].lower()) else "ok"
            fonte.aggiungi(ts, "risultato-strumento", f"codex:{cid}", "risultato di strumento", txt)
        elif t == "response_item" and pt == "message" and p.get("role") == "user" and not ha_item:
            for tipo, parte in parti_messaggio(testo_di(p.get("content")), "messaggio-utente"):
                fonte.aggiungi(ts, tipo, None, "messaggio nella sessione" if tipo == "messaggio-utente"
                               else tipo.replace("-", " "), parte)
    if not ha_item:
        azioni.extend(legacy.values())
    # custom_tool_call with no completed items: command never started (gate) or output missing
    azioni.extend(v["a"] for v in ctc.values() if v["n"] == 0)
    for a in azioni:
        a["sessione"] = sess["sessione"] or a["sessione"]
        _finalizza(a, fonte)
    return azioni, sess, anomalie


# --------------------------------------------------------------------------- ingest

def _avvii_codex(path: Path) -> dict[str, set[str]]:
    """Only recorded start events. Inherited history, waits and follow-ups are not starts."""
    avvii: dict[str, set[str]] = {}
    try:
        with path.open("rb") as f:
            for line in f:
                if b"SubAgentActivity" not in line:
                    continue
                try:
                    record = carica_json(line.decode("utf-8"))
                except ValueError:
                    continue
                if not isinstance(record, dict) or record.get("type") != "event_msg":
                    continue
                p = record.get("payload")
                if not isinstance(p, dict) or p.get("type") != "item_completed":
                    continue
                item = p.get("item")
                if not isinstance(item, dict) or item.get("type") != "SubAgentActivity" or item.get("kind") != "started":
                    continue
                child, iid = item.get("agent_thread_id"), item.get("id")
                if isinstance(child, str) and child and isinstance(iid, str) and iid:
                    avvii.setdefault(child, set()).add("codex:" + iid)
    except OSError:
        return {}
    return avvii


def _deleghe(con: sqlite3.Connection, lavori: list[tuple[str, Path]]) -> int:
    """Rebuild from the collector's own file list. Never open a path taken from SQLite."""
    fonti = {(runtime, str(path)): path for runtime, path in lavori
             if not path.is_symlink() and path.is_file()}
    gruppi: dict[tuple[str, str, str], list[str]] = {}
    madri: dict[tuple[str, str, str], str] = {}
    for runtime, sid, file, key, tool in con.execute(
            "SELECT runtime,sessione,fonte_file,chiave,strumento FROM azioni"):
        if (runtime, file) not in fonti:
            continue
        if runtime == "codex" or fonti[runtime, file].parent.name == "subagents":
            gruppi.setdefault((runtime, sid, file), []).append(key)
        if ((runtime == "claude" and tool in ("Agent", "Task")) or
                (runtime == "codex" and tool == "SubAgentActivity")):
            madri[(runtime, sid, key)] = file

    # An import can cover a subset of roots. Do not lose earlier links outside it.
    precedenti = dict(con.execute("SELECT figlia,madre FROM deleghe"))
    legami = precedenti.copy()
    figli_codex: dict[str, dict[str, list[str]]] = {}
    for (runtime, sid, file), keys in gruppi.items():
        path = fonti[runtime, file]
        # An available source must still prove the link on this import.
        for key in keys:
            legami.pop(key, None)
        try:
            if runtime == "claude" and path.parent.name == "subagents" and path.parent.parent.name == sid:
                meta = path.with_suffix(".meta.json")
                if meta.is_symlink() or not meta.is_file():
                    continue
                with meta.open("rb") as f:
                    tu = carica_json(f.read(1048576).decode("utf-8")).get("toolUseId")
                if not isinstance(tu, str) or not tu:
                    continue
                parent = "claude:" + tu
                origin = madri.get((runtime, sid, parent))
                if origin and origin != file:
                    legami.update((key, parent) for key in keys)
            elif runtime == "codex":
                with path.open("rb") as f:
                    raw = f.readline(2097152)
                if b"thread_spawn" not in raw:
                    continue
                header = carica_json(raw.decode("utf-8"))
                if header.get("type") != "session_meta":
                    continue
                p = header.get("payload")
                if (p.get("id") or p.get("session_id")) != sid:
                    continue
                spawn = p.get("source", {}).get("subagent", {}).get("thread_spawn", {})
                parent = spawn.get("parent_thread_id")
                if isinstance(parent, str) and parent and parent != sid and p.get("parent_thread_id", parent) == parent:
                    figli_codex.setdefault(parent, {}).setdefault(sid, []).extend(keys)
        except (OSError, ValueError, AttributeError):
            continue

    for sid, children in figli_codex.items():
        starts: dict[str, set[str]] = {}
        for file in {f for (rt, s, _), f in madri.items() if rt == "codex" and s == sid}:
            for child, candidates in _avvii_codex(fonti["codex", file]).items():
                for key in candidates:
                    if madri.get(("codex", sid, key)) == file:
                        starts.setdefault(child, set()).add(key)
        for child, keys in children.items():
            matches = starts.get(child, set())
            if len(matches) == 1:
                legami.update((key, next(iter(matches))) for key in keys)

    # Discard the whole path on cycles or an unreasonable nesting depth.
    valide = []
    for key, parent in legami.items():
        seen = {key}
        cur = parent
        while cur in legami and cur not in seen and len(seen) < 64:
            seen.add(cur)
            cur = legami[cur]
        if cur not in legami:
            valide.append((key, parent))
    if dict(valide) == precedenti:
        return len(valide)
    with con:
        aggiornate = dict(valide)
        con.executemany("DELETE FROM deleghe WHERE figlia=?",
                        [(k,) for k in precedenti if k not in aggiornate])
        con.executemany("INSERT INTO deleghe(figlia,madre) VALUES (?,?) "
                        "ON CONFLICT(figlia) DO UPDATE SET madre=excluded.madre",
                        [(k, v) for k, v in valide if precedenti.get(k) != v])
    return len(valide)


def _orca_sessioni(con: sqlite3.Connection) -> int:
    """One name per session: the Claude actions of a session that already has an `orca/` action
            with source `direct` get the prefix too (records without entrypoint, files read before
            the Orca map had the link)."""
    n = con.execute(
        "UPDATE azioni SET agente = 'orca/' || agente WHERE runtime = 'claude' AND agente IS NOT NULL "
        "AND agente NOT LIKE 'orca/%' AND sessione IN (SELECT sessione FROM azioni WHERE runtime = 'claude' "
        "AND agente LIKE 'orca/%' AND agente_fonte = 'direct')").rowcount
    con.commit()
    return n


COLONNE = ("chiave", "runtime", "sessione", "ts", "agente", "agente_fonte", "cartella", "strumento",
           "bersaglio", "url", "esito", "exit_code", "prov_tipo", "prov_rif", "prov_ts", "prov_descr",
           "fonte_file", "ingest_ts", "orca")

# Update rules (same tool_use_id already in the registry):
#  - from ANOTHER file (fork, copy, moved file): session, agent, time, tool, target and URL
#    stay those of the first file (the first wins, not the alphabetical order);
#  - a `direct` agent does not drop to `inferred`, and the `orca/` prefix is not lost
#    (an unreadable Orca map does not rewrite the past);
#  - a known outcome does not go back to `senza-esito` (shortened transcript) and a known
#    provenance does not become empty.
# A row that so far comes only from the hook (`fonte_file` = `hook:<file>`) gives way to the
# transcript, which has the full outcome and provenance: it counts as "same file".
_STESSO = "(azioni.fonte_file IS excluded.fonte_file OR azioni.fonte_file LIKE 'hook:%')"
_TIENI_AGENTE = (f"NOT ({_STESSO}) OR (azioni.agente LIKE 'orca/%' AND excluded.agente NOT LIKE 'orca/%') "
                 "OR (azioni.agente_fonte = 'direct' AND excluded.agente_fonte IS NOT 'direct')")
_TIENI_PROV = f"azioni.prov_tipo IS NOT NULL AND (excluded.prov_tipo IS NULL OR NOT ({_STESSO}))"
SQL_UPSERT = (
    f"INSERT INTO azioni ({','.join(COLONNE)}) VALUES ({','.join('?' * len(COLONNE))}) "
    "ON CONFLICT(chiave) DO UPDATE SET "
    f"sessione = CASE WHEN {_STESSO} THEN excluded.sessione ELSE azioni.sessione END, "
    f"agente = CASE WHEN {_TIENI_AGENTE} THEN azioni.agente ELSE excluded.agente END, "
    f"agente_fonte = CASE WHEN {_TIENI_AGENTE} THEN azioni.agente_fonte ELSE excluded.agente_fonte END, "
    + ", ".join(f"{c} = CASE WHEN {_STESSO} THEN COALESCE(excluded.{c}, azioni.{c}) ELSE azioni.{c} END"
                for c in ("ts", "cartella", "strumento", "bersaglio", "url", "runtime")) + ", "
    "esito = CASE WHEN excluded.esito = 'senza-esito' AND azioni.esito IS NOT NULL THEN azioni.esito "
    "ELSE excluded.esito END, "
    "exit_code = COALESCE(excluded.exit_code, azioni.exit_code), "
    + ", ".join(f"{c} = CASE WHEN {_TIENI_PROV} THEN azioni.{c} ELSE excluded.{c} END"
                for c in ("prov_tipo", "prov_rif", "prov_ts", "prov_descr")) + ", "
    "ingest_ts = excluded.ingest_ts, "
    "orca = COALESCE(azioni.orca, excluded.orca), "
    "fonte_file = CASE WHEN azioni.fonte_file LIKE 'hook:%' THEN excluded.fonte_file ELSE azioni.fonte_file END"
)
SQL_UPSERT_URL = (
    "INSERT INTO azioni_url (chiave, url, esito, prov_tipo, prov_rif, prov_ts, prov_descr, host_inv) "
    "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(chiave, url) DO UPDATE SET host_inv = excluded.host_inv, "
    "esito = CASE WHEN excluded.esito = 'senza-esito' AND azioni_url.esito IS NOT NULL THEN azioni_url.esito "
    "ELSE excluded.esito END, "
    + ", ".join(f"{c} = COALESCE(excluded.{c}, azioni_url.{c})" for c in ("prov_tipo", "prov_rif", "prov_ts", "prov_descr"))
)


def salva(con: sqlite3.Connection, azioni: list[dict], sess: dict, runtime: str, path: Path) -> None:
    adesso = ora_utc()
    for a in azioni:
        a["ingest_ts"] = adesso
        prima = con.execute("SELECT fonte_file FROM azioni WHERE chiave=?", (a["chiave"],)).fetchone()
        con.execute(SQL_UPSERT, [a.get(c) for c in COLONNE])
        stesso_file = prima is None or prima[0] == str(path) or str(prima[0] or "").startswith("hook:")
        if not stesso_file:
            continue  # the first file wins for URLs too
        righe = a.get("_url_righe", [])
        if righe and prima is not None:
            # same file re-read: URLs the current version no longer extracts (masking changed) leave
            con.execute(f"DELETE FROM azioni_url WHERE chiave=? AND url NOT IN ({','.join('?' * len(righe))})",
                        [a["chiave"]] + [u["url"] for u in righe])
        for u in righe:
            con.execute(SQL_UPSERT_URL, (a["chiave"], u["url"], u["esito"], u["prov_tipo"], u["prov_rif"],
                                         u["prov_ts"], u["prov_descr"], host_inverso(u["url"])))
        for u in a.get("_prompt_righe", []):
            con.execute("INSERT INTO azioni_prompt_url (chiave, url_chiave, url, prov_tipo, prov_rif, prov_ts, "
                        "prov_descr) VALUES (?,?,?,?,?,?,?) ON CONFLICT(chiave, url_chiave) DO UPDATE SET "
                        "url=excluded.url, " + ", ".join(f"{c} = COALESCE(excluded.{c}, azioni_prompt_url.{c})"
                                                         for c in ("prov_tipo", "prov_rif", "prov_ts", "prov_descr")),
                        (a["chiave"], u["url_chiave"], u["url"], u["prov_tipo"], u["prov_rif"], u["prov_ts"],
                         u["prov_descr"]))
    if sess.get("sessione"):
        con.execute(
            "INSERT INTO sessioni (sessione, runtime, titolo, agente, cartella, fonte_file) VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(sessione) DO UPDATE SET titolo=COALESCE(excluded.titolo, titolo), "
            "runtime=COALESCE(runtime, excluded.runtime), fonte_file=COALESCE(fonte_file, excluded.fonte_file), "
            "agente=COALESCE(agente, excluded.agente), cartella=COALESCE(cartella, excluded.cartella)",
            (sess["sessione"], runtime, maschera(sess.get("titolo")) or None, sess.get("agente"),
             sess.get("cartella"), str(path)))


# --------------------------------------------------------------------------- hook

# tools whose hook target is a shell command, for lines written before the `comando` field
STRUMENTI_SHELL = frozenset(("Bash", "shell", "exec_command", "local_shell", "container.exec"))


def _bersaglio_hook(r: dict, testo: str) -> str:
    """Target of a hook line. A shell command the hook wrote whole (it ran with
    REGISTRO_AZIONI_COMANDO_INTERO=1) is reduced here as well, unless ingest runs with the
    variable too: the database follows the setting of ingest, not the one of the hook. A
    command is a line with `comando: true` (any tool whose input has `command`) or, in lines
    written before that field, a line of a shell tool."""
    comando = r.get("comando") is True or (r.get("comando") is None and r["strumento"] in STRUMENTI_SHELL)
    if comando and not comando_intero() and not testo.startswith("<comando:") and testo != _bersaglio_mod.SEGNAPOSTO_ENV:
        if _maschera_mod.MASK in testo:
            # the hook already masked the text, and a mask may have eaten any sign of the shell (a
            # quote, `<<`, `$(`, a backtick): what follows could be read as commands, so the whole
            # command goes
            return f"<comando: {len(testo)} car.>"
        return riassumi_comando(testo)
    return testo


def _azione_hook(r, path: Path) -> dict | None:
    """A hook line already read -> action in the shape `salva` expects, or None if it is not an action."""
    if not isinstance(r, dict) or not isinstance(r.get("strumento"), str):
        return None
    rt = r.get("runtime") if r.get("runtime") in ("claude", "codex") else "claude"
    tuid = r.get("tool_use_id")
    if not isinstance(tuid, str) or not tuid:
        return None
    a = {"chiave": f"{rt}:{tuid}", "runtime": rt, "sessione": _testo(r.get("sessione")) or "?",
         "ts": _ts_hook(r.get("ts")), "agente": _testo(r.get("agente")),
         "agente_fonte": _testo(r.get("agente_fonte")), "cartella": _testo(r.get("cartella")),
         "strumento": r["strumento"],
         "bersaglio": tronca(maschera(_bersaglio_hook(r, _testo(r.get("bersaglio")) or ""))), "url": None,
         "esito": _testo(r.get("esito")) or "senza-esito", "exit_code": intero_sqlite(r.get("exit_code")),
         "prov_tipo": None, "prov_rif": None, "prov_ts": None, "prov_descr": None,
         "fonte_file": f"hook:{path}", "orca": json.dumps(r["orca"], sort_keys=True)
         if isinstance(r.get("orca"), dict) else None, "_url_righe": []}
    for u in r.get("url") or []:
        if isinstance(u, dict) and isinstance(u.get("url"), str):
            a["_url_righe"].append({"url": maschera(u["url"]), "esito": a["esito"], "prov_tipo": None,
                                    "prov_rif": None, "prov_ts": None, "prov_descr": None})
    a["url"] = a["_url_righe"][0]["url"] if a["_url_righe"] else None
    return a


def ingest_hook(path: Path) -> tuple[list[dict], int]:
    """Hook JSONL lines -> actions in the shape `salva` expects. Target and URLs arrive already
        masked by the hook; they are masked again (idempotent) in case a rule changed later."""
    azioni, anom = [], 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for riga in fh:
            if not riga.strip():  # two hooks on the same broken tail
                continue
            try:
                r = carica_json(riga)
            except ValueError:
                anom += 1
                continue
            try:
                a = _azione_hook(r, path)
            except Exception:  # noqa: BLE001  one line, not the file
                a = None
            if a is None:
                anom += 1
                continue
            azioni.append(a)
    return azioni, anom


def salva_hook(con: sqlite3.Connection, azioni: list[dict]) -> tuple[int, int, int, int]:
    """Action already in the registry (from transcripts): the hook only adds what it knows
        best, namely the agent name seen from the environment (Orca, subagent), the Orca pane data
        and the outcome if it was missing. Action absent: it enters as `hook:<file>` and gives way
        to the transcript when that arrives. Returns (already present, new, codex unmatched, discarded).

        Each action sits in a SAVEPOINT; a SQLite error that is not a lock discards that line
        (counted in `scartate`), not the file.

        Codex: the transcript key is the item id (`exec-N`) for commands and the `call_id` for
        other tools; which of the two reaches the hook as `tool_use_id` is not yet observed.
        Until it is, a Codex hook line with no matching action does not enter: it stays in the
        JSONL and is counted, so there are no duplicates."""
    gia = nuove = cx_sole = scartate = 0
    adesso = ora_utc()
    if azioni and not con.in_transaction:
        con.execute("BEGIN")  # the outermost SAVEPOINT, once released, would commit line by line
    for a in azioni:
        con.execute("SAVEPOINT riga_hook")
        try:
            g, nu, cx = _salva_una_hook(con, a, adesso)
        except (sqlite3.Error, OverflowError, ValueError, TypeError) as e:
            if isinstance(e, sqlite3.OperationalError) and _bloccato(e):
                raise
            con.execute("ROLLBACK TO riga_hook")
            con.execute("RELEASE riga_hook")
            scartate += 1
            continue
        con.execute("RELEASE riga_hook")
        gia, nuove, cx_sole = gia + g, nuove + nu, cx_sole + cx
    return gia, nuove, cx_sole, scartate


def _salva_una_hook(con: sqlite3.Connection, a: dict, adesso: str) -> tuple[int, int, int]:
    """One line of `salva_hook`: (already present, new, codex unmatched), each 0 or 1."""
    c = con.execute("SELECT agente, agente_fonte, fonte_file FROM azioni WHERE chiave=?", (a["chiave"],)).fetchone()
    if c is None and a["runtime"] == "codex":
        return 0, 0, 1
    if c is None or str(c[2] or "").startswith("hook:"):
        a["ingest_ts"] = adesso
        con.execute(SQL_UPSERT, [a.get(k) for k in COLONNE])
        for u in a["_url_righe"]:
            con.execute(SQL_UPSERT_URL, (a["chiave"], u["url"], u["esito"], None, None, None, None,
                                         host_inverso(u["url"])))
        return int(c is not None), int(c is None), 0
    ag, af = c[0] or "", c[1] or ""
    nuovo_ag = a.get("agente") or ""
    meglio = a.get("agente_fonte") == "direct" and nuovo_ag and (
        af != "direct" or (nuovo_ag.startswith("orca/") and not ag.startswith("orca/")))
    if meglio:
        con.execute("UPDATE azioni SET agente=?, agente_fonte='direct' WHERE chiave=?", (nuovo_ag, a["chiave"]))
    con.execute("UPDATE azioni SET orca=COALESCE(orca, ?), "
                "esito=CASE WHEN esito IS NULL OR esito='senza-esito' THEN ? ELSE esito END WHERE chiave=?",
                (a.get("orca"), a["esito"], a["chiave"]))
    return 1, 0, 0


def _nascita(f: Path) -> float:
    try:
        st = f.stat()
    except OSError:
        return float("inf")
    return getattr(st, "st_birthtime", None) or st.st_ctime


class DatabaseBloccato(Exception):
    pass


def cmd_ingest(args) -> int:
    if not _maschera_mod.PATTERN_CONDIVISI_OK:
        avvisa("secret-pattern list missing: ingest does not start (fail-closed). Restore "
               "collector/lib/secret-patterns.grep")
        return 2
    try:
        return _ingest(args)
    except DestinoNonSicuro as e:
        avvisa(f"refusing to write the database: {e}. Nothing was written.")
        return 2
    except FormatoVecchio as e:
        p = Path(str(e))
        avvisa(f"database in the old format ({p}): ingesting on top of it would leave a mixed registry, "
               f"nothing written. Move it aside (no need to delete it) and run again: "
               f"mv \"{p}\" \"{p}.old-format\" && python3 ingest.py --db \"{p}\"")
        return 2
    except DatabaseBloccato as e:
        avvisa(f"database locked by another process for over {ATTESA_DB_S} s ({e}); nothing written after "
               "the last completed file. Try again when the other ingest finishes.")
        return 4


def _bloccato(e: Exception) -> bool:
    return isinstance(e, sqlite3.OperationalError) and "locked" in str(e).lower()


def _ingest(args) -> int:
    try:
        con = apri_scrittura(db_path(args))
    except sqlite3.OperationalError as e:
        if _bloccato(e):
            raise DatabaseBloccato(str(e))
        raise
    orca = _orca_mappa(Path(args.orca_db).expanduser() if args.orca_db else ORCA_DB, bool(args.orca_db))
    try:
        for sid, (_ag, osid) in orca.items():
            con.execute("INSERT INTO sessioni (sessione, orca_sessione) VALUES (?,?) "
                        "ON CONFLICT(sessione) DO UPDATE SET orca_sessione=excluded.orca_sessione", (sid, osid))
        con.commit()
    except sqlite3.OperationalError as e:
        if _bloccato(e):
            raise DatabaseBloccato(str(e))
        raise
    claude_dirs = [Path(d).expanduser() for d in (args.claude_dir or CLAUDE_DIRS)]
    codex_dir = Path(args.codex_dir).expanduser() if args.codex_dir else CODEX_DIR
    titoli = _codex_titoli(Path(args.codex_index).expanduser() if args.codex_index else CODEX_INDEX)

    # Order of birth of the files, not alphabetical: with the same tool_use_id in two
    # files (a forked session) the first one read, the original, wins.
    lavori: list[tuple[str, Path]] = []
    for d in claude_dirs:
        for f in glob.glob(str(d / "*" / "*.jsonl")) + glob.glob(str(d / "*" / "*" / "subagents" / "*.jsonl")):
            lavori.append(("claude", Path(f)))
    for f in glob.glob(str(codex_dir / "**" / "*.jsonl"), recursive=True):
        lavori.append(("codex", Path(f)))
    lavori.sort(key=lambda x: (_nascita(x[1]), str(x[1])))

    tot_file = tot_az = saltati = tot_anom = 0
    falliti: list[tuple[Path, str]] = []
    for runtime, f in lavori:
        try:
            st = f.stat()
        except OSError as e:
            falliti.append((f, f"stat: {e.strerror or e}"))
            continue
        prima = con.execute("SELECT size, mtime FROM file_letti WHERE percorso=?", (str(f),)).fetchone()
        if prima and not args.tutto and prima[0] == st.st_size and abs(prima[1] - st.st_mtime) < 1e-6:
            saltati += 1
            continue
        try:
            if runtime == "claude":
                az, sess, anom = ingest_claude(f, orca)
            else:
                az, sess, anom = ingest_codex(f, orca, titoli)
            salva(con, az, sess, runtime, f)
            con.execute("INSERT INTO file_letti VALUES (?,?,?,?,?) ON CONFLICT(percorso) DO UPDATE SET "
                        "size=excluded.size, mtime=excluded.mtime, azioni=excluded.azioni, ingest_ts=excluded.ingest_ts",
                        (str(f), st.st_size, st.st_mtime, len(az), ora_utc()))
            con.commit()  # one commit per file: a broken file does not throw away the work of the others
        except Exception as e:  # noqa: BLE001 - an odd file does not stop ingest; it ends up in the list
            con.rollback()
            if _bloccato(e):
                raise DatabaseBloccato(str(e))
            motivo = e.strerror if isinstance(e, OSError) and e.strerror else f"{type(e).__name__}: {e}"
            falliti.append((f, str(motivo)[:300]))
            continue
        tot_file += 1
        tot_az += len(az)
        tot_anom += anom
    hook_dir = Path(args.hook_dir).expanduser() if args.hook_dir else HOOK_DIR
    h_righe = h_gia = h_nuove = h_cx = 0
    for f in sorted(Path(x) for x in glob.glob(str(hook_dir / "azioni-*.jsonl"))):
        try:
            st = f.stat()
            prima = con.execute("SELECT size, mtime FROM file_letti WHERE percorso=?", (f"hook:{f}",)).fetchone()
            if prima and not args.tutto and prima[0] == st.st_size and abs(prima[1] - st.st_mtime) < 1e-6:
                saltati += 1
                continue
            az, anom = ingest_hook(f)
            g, nu, cx, sc = salva_hook(con, az)
            con.execute("INSERT INTO file_letti VALUES (?,?,?,?,?) ON CONFLICT(percorso) DO UPDATE SET "
                        "size=excluded.size, mtime=excluded.mtime, azioni=excluded.azioni, ingest_ts=excluded.ingest_ts",
                        (f"hook:{f}", st.st_size, st.st_mtime, len(az), ora_utc()))
            con.commit()
        except Exception as e:  # noqa: BLE001
            con.rollback()
            if _bloccato(e):
                raise DatabaseBloccato(str(e))
            motivo = e.strerror if isinstance(e, OSError) and e.strerror else f"{type(e).__name__}: {e}"
            falliti.append((f, str(motivo)[:300]))
            continue
        tot_file += 1
        tot_anom += anom + sc
        h_righe += len(az) - sc
        h_gia += g
        h_nuove += nu
        h_cx += cx
    # after transcripts and hook: the direct `orca/` row of a session can only come from the hook
    try:
        _orca_sessioni(con)
        _deleghe(con, lavori)
    except sqlite3.OperationalError as e:
        con.rollback()
        if _bloccato(e):
            raise DatabaseBloccato(str(e))
        raise
    n = con.execute("SELECT COUNT(*) FROM azioni").fetchone()[0]
    solo_hook = con.execute("SELECT runtime, COUNT(*) FROM azioni WHERE fonte_file LIKE 'hook:%' "
                            "GROUP BY runtime").fetchall()
    con.close()
    print(f"ingest: {tot_file} files read, {saltati} unchanged, {tot_az} actions read; "
          f"registry holds {n} actions ({db_path(args)})")
    if h_righe:
        print(f"hook: {h_righe} lines read, {h_gia} already known, {h_nuove} new"
              + (f", {h_cx} Codex without a matching action (not inserted)" if h_cx else ""))
    if solo_hook:
        # An action that stays only in the hook means the transcript is gone or not yet
        # written, or (Codex) a tool_use_id different from the item id: worth a look.
        print("hook only, no transcript: " + ", ".join(f"{r} {k}" for r, k in solo_hook))
    if tot_anom:
        avvisa(f"{tot_anom} unreadable or non-object JSON lines skipped (the files were read)")
    if falliti:
        avvisa(f"{len(falliti)} files NOT read (they will be retried at the next ingest):")
        for f, motivo in falliti:
            print(f"  {f}: {motivo}", file=sys.stderr)
        return 3
    return 0



def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the agent actions registry (SQLite)")
    ap.add_argument("--db", help="database path (env REGISTRO_AZIONI_DB)")
    ap.add_argument("--claude-dir", action="append", help="Claude Code projects folder (repeatable)")
    ap.add_argument("--codex-dir")
    ap.add_argument("--codex-index")
    ap.add_argument("--orca-db")
    ap.add_argument("--hook-dir", help="folder of the hook JSONL files (env REGISTRO_AZIONI_HOOK_DIR)")
    ap.add_argument("--all", dest="tutto", action="store_true", help="re-read unchanged files too")
    return cmd_ingest(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
