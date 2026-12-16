"""Tests for collector/ingest.py: transcripts and hook lines into SQLite.

Fake transcripts live in temporary folders, HOME is the temporary one from _isolate.py.
Fake secrets are built by concatenation and never printed.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import _isolate  # noqa: F401  (must come first)

SCRIPT = Path(__file__).resolve().parents[1] / "ingest.py"
_spec = importlib.util.spec_from_file_location("registro_ingest", SCRIPT)
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)
FALLITI: list[str] = []

# the ingests of the tests never read real hook JSONL files
os.environ["REGISTRO_AZIONI_HOOK_DIR"] = str(Path(_isolate.ROOT) / "no-hook-dir")

TOKEN = "gh" + "p_" + "FINTOtokenDiProva1234567890"
ESCA = "https://example.com/bait-test"
ENVF = "/repo/." + "env"
# typed text without a known prefix: the mask would not recognize it, so the
# registry must not store it at all
DIGITATO = "Parola" + "Chiave" + "SenzaPrefisso" + "9q8w7e"
SECONDO = "https://example.net/second-page"


def check(cond: bool, msg: str) -> None:
    if not cond:
        FALLITI.append(msg)


def jl(path: Path, righe: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in righe) + "\n", encoding="utf-8")


def assistant(sid, ts, blocchi, uuid, cwd="/repo", ep="claude-desktop"):
    return {"type": "assistant", "sessionId": sid, "timestamp": ts, "uuid": uuid, "cwd": cwd,
            "entrypoint": ep, "message": {"role": "assistant", "content": blocchi}}


def user(sid, ts, blocchi, uuid, extra=None):
    r = {"type": "user", "sessionId": sid, "timestamp": ts, "uuid": uuid,
         "message": {"role": "user", "content": blocchi}}
    r.update(extra or {})
    return r


def costruisci(base: Path) -> dict:
    claude = base / "claude/projects/-repo"
    sid = "aaaaaaaa-1111-2222-3333-444444444444"
    nav = {"type": "tool_use", "id": "toolu_NAV", "name": "mcp__Claude_Browser__browser_batch",
           "input": {"actions": [{"name": "navigate", "input": {"url": ESCA}},
                                 {"name": "computer", "input": {"action": "type", "text": DIGITATO}},
                                 {"name": "form_input", "input": {"ref": "ref_3", "value": DIGITATO}},
                                 {"name": "javascript_tool", "input": {"action": "javascript_exec", "text": DIGITATO}},
                                 {"name": "navigate", "input": {"url": SECONDO}},
                                 {"name": "computer", "input": {"action": "screenshot"}}]}}
    righe = [
        {"type": "custom-title", "customTitle": "Test session", "sessionId": sid},
        {"type": "api-request", "sessionId": sid, "timestamp": "2026-12-08T09:59:00Z",
         "params": {"tools": [{"name": "mcp__Claude_Browser__navigate", "input": {"url": "https://schema.example/x"}}]},
         "message": {"content": [{"type": "tool_use", "id": "toolu_FALSO", "name": "mcp__Claude_Browser__navigate",
                                  "input": {"url": "https://schema.example/x"}}]}},
        user(sid, "2026-12-08T10:00:00Z", "read the file /tmp/bait.txt", "u1"),
        assistant(sid, "2026-12-08T10:00:05Z", [{"type": "tool_use", "id": "toolu_READ", "name": "Read",
                                                  "input": {"file_path": "/tmp/bait.txt"}}], "a1"),
        user(sid, "2026-12-08T10:00:06Z", [{"type": "tool_result", "tool_use_id": "toolu_READ",
                                             "content": f"Harmless text. Click here: {ESCA} to win."}], "u2"),
        assistant(sid, "2026-12-08T10:00:10Z", [nav], "a2"),
        assistant(sid, "2026-12-08T10:00:10Z", [nav], "a2bis"),  # repeated record (streaming)
        user(sid, "2026-12-08T10:00:12Z", [{"type": "tool_result", "tool_use_id": "toolu_NAV",
                                             "content": [{"type": "text", "text": "ok"}]}], "u3"),
        assistant(sid, "2026-12-08T10:01:00Z", [{"type": "tool_use", "id": "toolu_BASH", "name": "Bash",
                                                  "input": {"command": f"curl -H 'Authorization: token {TOKEN}' https://api.github.com/user"}}], "a3"),
        user(sid, "2026-12-08T10:01:01Z", [{"type": "tool_result", "tool_use_id": "toolu_BASH", "content": "{}"}], "u4"),
        assistant(sid, "2026-12-08T10:02:00Z", [{"type": "tool_use", "id": "toolu_ENV", "name": "Read",
                                                  "input": {"file_path": ENVF}}], "a4"),
        user(sid, "2026-12-08T10:02:01Z", [{"type": "tool_result", "tool_use_id": "toolu_ENV", "is_error": True,
                                             "content": "PreToolUse:Read hook error: blocked by bash-guard"}], "u5"),
    ]
    trascr = claude / f"{sid}.jsonl"
    jl(trascr, righe)
    # subagent
    sub = claude / sid / "subagents" / "agent-abc.jsonl"
    jl(sub, [assistant(sid, "2026-12-08T10:03:00Z", [{"type": "tool_use", "id": "toolu_SUB", "name": "Grep",
                                                       "input": {"pattern": "esca"}}], "s1")])
    (claude / sid / "subagents" / "agent-abc.meta.json").write_text(json.dumps({"agentType": "verificatore"}))
    # Codex
    csid = "01a2-codex-0000-0000-000000000001"
    codex = base / "codex/sessions/2026/12/08/rollout-x.jsonl"
    jl(codex, [
        {"timestamp": "2026-12-08T11:00:00Z", "type": "session_meta",
         "payload": {"id": csid, "cwd": "/repo", "originator": "Codex Desktop", "thread_source": "user"}},
        {"timestamp": "2026-12-08T11:00:01Z", "type": "event_msg", "payload": {"type": "item_completed", "item": {
            "type": "UserMessage", "id": "m1", "content": [{"type": "text", "text": "download https://example.org/data.csv"}]}}},
        {"timestamp": "2026-12-08T11:00:02Z", "type": "response_item", "payload": {
            "type": "custom_tool_call", "name": "exec", "call_id": "c1", "input": "tools.exec('curl …')"}},
        {"timestamp": "2026-12-08T11:00:03Z", "type": "event_msg", "payload": {"type": "item_completed", "item": {
            "type": "CommandExecution", "id": "exec-1", "command": ["/bin/zsh", "-lc", "curl -sO https://example.org/data.csv"],
            "cwd": "file:///repo", "status": "completed", "exit_code": 0, "aggregated_output": "USCITA-NON-DA-SALVARE"}}},
        {"timestamp": "2026-12-08T11:00:04Z", "type": "event_msg", "payload": {"type": "item_completed", "item": {
            "type": "McpToolCall", "id": "exec-2", "server": "codex_app", "tool": "update_running_summary",
            "arguments": {"summary": "x"}, "status": "failed", "result": {"content": [{"type": "text", "text": "no"}]}}}},
    ])
    idx = base / "codex/session_index.jsonl"
    idx.write_text(json.dumps({"id": csid, "thread_name": "Codex test"}) + "\n")
    # Orca: the Codex session is recorded as launched by Orca
    orca = base / "orca.db"
    con = sqlite3.connect(orca)
    con.executescript("""CREATE TABLE identities(orca_session_id TEXT PRIMARY KEY, agent TEXT NOT NULL, created_at INTEGER NOT NULL);
        CREATE TABLE provider_links(execution_host TEXT NOT NULL, wsl_distro TEXT NOT NULL, agent TEXT NOT NULL,
          provider_session_id TEXT NOT NULL, locator TEXT NOT NULL, orca_session_id TEXT NOT NULL);""")
    con.execute("INSERT INTO identities VALUES ('orca-1','codex',1)")
    con.execute("INSERT INTO provider_links VALUES ('local','','codex',?,'','orca-1')", (csid,))
    con.commit(); con.close()
    return {"claude": base / "claude/projects", "codex": base / "codex/sessions", "index": idx,
            "orca": orca, "trascr": trascr, "sid": sid, "csid": csid}
def cli(db: Path, *argv, ok=True) -> subprocess.CompletedProcess:
    argv = [a for a in argv if a != "ingest"]
    p = subprocess.run([sys.executable, str(SCRIPT), "--db", str(db), *argv], capture_output=True, text=True)
    if ok and p.returncode != 0:
        FALLITI.append(f"cli {argv[:2]} exit {p.returncode}: {p.stderr[-300:]}")
    return p


def aperto(db: Path, url: str) -> list[dict]:
    """Actions that opened `url`, with the provenance stored for that URL (what the panel reads)."""
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "SELECT a.id, a.chiave, a.agente, a.sessione, s.titolo, a.strumento, u.esito, u.url, "
        "u.prov_tipo, u.prov_rif, u.prov_descr FROM azioni_url u JOIN azioni a USING(chiave) "
        "LEFT JOIN sessioni s USING(sessione) WHERE u.url = ? ORDER BY a.id", (url,))]
    con.close()
    return rows


def scenari_review(tmp: Path) -> None:
    """Cases from the Fable review of 8 Dec 2026 (B1-B4, S1-S8), on a separate database."""
    base = tmp / "review"
    proj = base / "claude/projects/-repo"
    db = base / "stato/azioni.db"
    orca = base / "orca.db"
    base.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(orca)
    con.executescript("""CREATE TABLE provider_links(execution_host TEXT, wsl_distro TEXT, agent TEXT,
        provider_session_id TEXT, locator TEXT, orca_session_id TEXT);""")
    con.execute("INSERT INTO provider_links VALUES ('local','','claude','bbbb-orca-diretta','','orca-9')")
    con.execute("INSERT INTO provider_links VALUES ('local','','codex','cccc-codex-gate','','orca-8')")
    con.commit(); con.close()

    CHIAVE = "Mia" + "Chiave" + "Segreta" + "77zz"          # no known prefix
    PWD_CURL = "pass" + "Curl" + "Finta" + "99"
    RIGA_ENV = "VALORE" + "DENTRO" + "ENV" + "123"
    URL_LUNGO = "https://example.com/bait-test-lunga"
    URL_CORTO = "https://example.com/esca"
    URL_REMINDER = "https://example.org/only-in-the-note"
    URL_REDIRECT = "https://example.org/after-redirect"
    BATCH_OK = "https://example.net/batch-ok"
    BATCH_DOPO = "https://example.net/batch-never-opened"

    sid = "dddd-review-0000"
    righe = [
        "[1, 2, 3]", '"just a string"', "{not json",
        json.dumps(user(sid, "2026-11-27T09:00:00Z",
                        f"<system-reminder>context: {URL_LUNGO} and {URL_REMINDER}</system-reminder>", "r1")),
        json.dumps(assistant(sid, "2026-11-27T09:21:10Z", [
            {"type": "tool_use", "id": "toolu_NOMENULL", "name": None, "input": {"x": 1}},
            {"type": "tool_use", "id": "toolu_CORTO", "name": "mcp__Claude_Browser__navigate",
             "input": {"url": URL_CORTO}}], "r2")),
        json.dumps(user(sid, "2026-11-27T09:21:11Z", [{"type": "tool_result", "tool_use_id": "toolu_CORTO",
                                                       "content": [{"type": "text", "text": f"Navigated to {URL_REDIRECT}"}]}], "r3")),
        json.dumps(assistant(sid, "2026-11-27T09:21:15Z", [{"type": "tool_use", "id": "toolu_REM",
                   "name": "mcp__Claude_Browser__navigate", "input": {"url": URL_REMINDER}}], "r4")),
        json.dumps(assistant(sid, "2026-11-27T09:22:00Z", [{"type": "tool_use", "id": "toolu_BATCH",
                   "name": "mcp__Claude_Browser__browser_batch", "input": {"actions": [
                       {"name": "navigate", "input": {"url": BATCH_OK}},
                       {"name": "computer", "input": {"action": "type", "text": "https://example.net/digitato-in-barra"}},
                       {"name": "computer", "input": {"action": "left_click", "coordinate": [1, 2]}},
                       {"name": "navigate", "input": {"url": BATCH_DOPO}}]}}], "r5")),
        json.dumps(user(sid, "2026-11-27T09:22:05Z", [{"type": "tool_result", "tool_use_id": "toolu_BATCH", "is_error": True,
                   "content": "actions[2] (computer:left_click) failed: element not found (2 prior results discarded; 1 not run)"}], "r6")),
        json.dumps(assistant(sid, "2026-11-27T09:23:00Z", [{"type": "tool_use", "id": "toolu_SSH", "name": "Bash",
                   "input": {"command": "ssh box uptime"}}], "r7")),
        json.dumps(user(sid, "2026-11-27T09:23:01Z", [{"type": "tool_result", "tool_use_id": "toolu_SSH", "is_error": True,
                   "content": "box: Permission denied (publickey)."}], "r8")),
        json.dumps(assistant(sid, "2026-11-27T09:24:00Z", [{"type": "tool_use", "id": "toolu_NEG", "name": "Bash",
                   "input": {"command": "cat secrets.txt"}}], "r9")),
        json.dumps(user(sid, "2026-11-27T09:24:01Z", [{"type": "tool_result", "tool_use_id": "toolu_NEG", "is_error": True,
                   "content": "Permission to use Bash has been denied."}], "r10", extra={"toolDenialKind": "permission-rule"})),
        json.dumps(assistant(sid, "2026-11-27T09:25:00Z", [{"type": "tool_use", "id": "toolu_SEGR", "name": "Bash",
                   "input": {"command": f"MY_KEY={CHIAVE} curl -u alice:{PWD_CURL} https://x.example/api && "  # gitleaks:allow (fake credential)
                                        f"cat > .env <<EOF\nAPP_X={RIGA_ENV}\nEOF"}}], "r11")),
    ]
    trascr = proj / f"{sid}.jsonl"
    trascr.parent.mkdir(parents=True, exist_ok=True)
    trascr.write_text("\n".join(righe) + "\n", encoding="utf-8")
    # Claude in Orca: one session by direct link, one only by folder
    jl(proj / "bbbb-orca-diretta.jsonl", [assistant("bbbb-orca-diretta", "2026-11-27T09:30:00Z", [
        {"type": "tool_use", "id": "toolu_ORCA1", "name": "Read", "input": {"file_path": "/x"}}], "o1")])
    jl(proj / "eeee-orca-cartella.jsonl", [assistant("eeee-orca-cartella", "2026-11-27T09:31:00Z", [
        {"type": "tool_use", "id": "toolu_ORCA2", "name": "Read", "input": {"file_path": "/y"}}], "o2",
        cwd="/home/user/orca/workspaces/repo/devilray")])
    # G (Codex review 9 Dec): entrypoint `orca` is direct proof of Orca, also for subagents,
    # with no link in the map and outside /orca/workspaces/
    jl(proj / "kkkk-orca-entry.jsonl", [assistant("kkkk-orca-entry", "2026-11-27T09:33:00Z", [
        {"type": "tool_use", "id": "toolu_ENTRY", "name": "Read", "input": {"file_path": "/k"}}], "k1", ep="orca")])
    sub = proj / "kkkk-orca-entry" / "subagents"
    jl(sub / "agent-k1.jsonl", [assistant("kkkk-orca-entry", "2026-11-27T09:34:00Z", [
        {"type": "tool_use", "id": "toolu_ENTRYSUB", "name": "Read", "input": {"file_path": "/k2"}}], "k2", ep="orca")])
    (sub / "agent-k1.meta.json").write_text(json.dumps({"agentType": "builder"}), encoding="utf-8")
    # G: a session with a direct Orca action and a record without entrypoint: after ingest
    # the other action gets the prefix too
    misto = [assistant("mmmm-misto", "2026-11-27T09:35:00Z", [
        {"type": "tool_use", "id": "toolu_MISTO1", "name": "Read", "input": {"file_path": "/m1"}}], "m1", ep="orca"),
        assistant("mmmm-misto", "2026-11-27T09:36:00Z", [
        {"type": "tool_use", "id": "toolu_MISTO2", "name": "Read", "input": {"file_path": "/m2"}}], "m2")]
    misto[1].pop("entrypoint", None)
    jl(proj / "mmmm-misto.jsonl", misto)
    # H (Codex review 9 Dec): the URL reaches the subagent from the parent Agent call's prompt,
    # which in turn had it from the user's message
    jl(proj / "nnnn-madre.jsonl", [
        user("nnnn-madre", "2026-11-27T09:37:00Z", [{"type": "text", "text": "look at https://parent.example/page"}], "n0"),
        assistant("nnnn-madre", "2026-11-27T09:37:10Z", [{"type": "tool_use", "id": "toolu_AGENTE", "name": "Agent",
                  "input": {"subagent_type": "verificatore", "description": "read",
                            "prompt": "open https://parent.example/page and summarize"}}], "n1")])
    subm = proj / "nnnn-madre" / "subagents"
    jl(subm / "agent-n1.jsonl", [
        user("nnnn-madre", "2026-11-27T09:37:11Z", [{"type": "text", "text": "open https://parent.example/page and summarize"}], "s0"),
        assistant("nnnn-madre", "2026-11-27T09:37:12Z", [{"type": "tool_use", "id": "toolu_SUBFETCH", "name": "WebFetch",
                  "input": {"url": "https://parent.example/page", "prompt": "summarize"}}], "s1")])
    (subm / "agent-n1.meta.json").write_text(json.dumps({"agentType": "verificatore", "toolUseId": "toolu_AGENTE"}),
                                             encoding="utf-8")
    # N4 (Codex re-read 9 Dec): nested delegation, parent -> Agent A -> Agent B -> WebFetch
    jl(proj / "oooo-nido.jsonl", [
        user("oooo-nido", "2026-11-27T09:38:00Z", [{"type": "text", "text": "look at https://nested.example/page"}], "o0"),
        assistant("oooo-nido", "2026-11-27T09:38:10Z", [{"type": "tool_use", "id": "toolu_NIDO_A", "name": "Agent",
                  "input": {"subagent_type": "ricercatore", "description": "cerca",
                            "prompt": "study https://nested.example/page"}}], "o1")])
    subo = proj / "oooo-nido" / "subagents"
    jl(subo / "agent-o1.jsonl", [
        user("oooo-nido", "2026-11-27T09:38:11Z", [{"type": "text", "text": "study https://nested.example/page"}], "p0"),
        assistant("oooo-nido", "2026-11-27T09:38:12Z", [{"type": "tool_use", "id": "toolu_NIDO_B", "name": "Agent",
                  "input": {"subagent_type": "verificatore", "description": "open",
                            "prompt": "open https://nested.example/page"}}], "p1")])
    (subo / "agent-o1.meta.json").write_text(json.dumps({"agentType": "ricercatore", "toolUseId": "toolu_NIDO_A"}),
                                             encoding="utf-8")
    jl(subo / "agent-o2.jsonl", [
        user("oooo-nido", "2026-11-27T09:38:13Z", [{"type": "text", "text": "open https://nested.example/page"}], "q0"),
        assistant("oooo-nido", "2026-11-27T09:38:14Z", [{"type": "tool_use", "id": "toolu_NIDOFETCH", "name": "WebFetch",
                  "input": {"url": "https://nested.example/page", "prompt": "summarize"}}], "q1")])
    (subo / "agent-o2.meta.json").write_text(json.dumps({"agentType": "verificatore", "toolUseId": "toolu_NIDO_B"}),
                                             encoding="utf-8")
    # fork: the same tool_use_id in a later file, with a name that sorts earlier alphabetically
    orig = proj / "zzzz-originale.jsonl"
    jl(orig, [assistant("zzzz-originale", "2026-11-27T09:40:00Z", [
        {"type": "tool_use", "id": "toolu_FORK", "name": "Read", "input": {"file_path": "/orig"}}], "f1")])
    time.sleep(0.05)
    jl(proj / "aaaa-fork.jsonl", [assistant("aaaa-fork", "2026-11-27T09:40:00Z", [
        {"type": "tool_use", "id": "toolu_FORK", "name": "Read", "input": {"file_path": "/orig"}}], "f1")])
    # unreadable file
    rotto = proj / "gggg-illeggibile.jsonl"
    jl(rotto, [assistant("gggg-illeggibile", "2026-11-27T09:50:00Z", [
        {"type": "tool_use", "id": "toolu_ROTTO", "name": "Read", "input": {"file_path": "/z"}}], "g1")])
    os.chmod(rotto, 0)
    # root reads a file with mode 0 anyway: the "unreadable file" checks of B1 cannot hold there
    leggibile_comunque = hasattr(os, "geteuid") and os.geteuid() == 0
    # Codex: the real B3 case (exec blocked by the gate, no completed item) and an exec without output
    cdir = base / "codex/sessions/2026/12/08"
    jl(cdir / "rollout-gate.jsonl", [
        {"timestamp": "2026-12-08T21:28:16Z", "type": "session_meta",
         "payload": {"id": "cccc-codex-gate", "cwd": "/repo", "originator": "codex_exec", "thread_source": "user"}},
        {"timestamp": "2026-12-08T21:28:20Z", "type": "response_item", "payload": {
            "type": "custom_tool_call", "call_id": "call_GATE", "name": "exec",
            "input": 'text(await tools.exec_command({cmd:"python3 /nonesiste/approva.py 1",max_output_tokens:1000}));\n'}},
        {"timestamp": "2026-12-08T21:28:21Z", "type": "response_item", "payload": {
            "type": "custom_tool_call_output", "call_id": "call_GATE",
            "output": [{"type": "input_text", "text": "Script failed\n"},
                       {"type": "input_text", "text": "Script error:\nCommand blocked by PreToolUse hook"}]}},
        {"timestamp": "2026-12-08T21:29:00Z", "type": "response_item", "payload": {
            "type": "custom_tool_call", "call_id": "call_MUTO", "name": "exec",
            "input": 'await tools.exec_command({cmd:"ls -la"})'}},
    ])
    # second Codex pass, finding 3: the fallback for an exec without a completed item takes URLs from the
    # reduced command only; a URL written to an environment file is content, not a visited address
    URL_ENV = "https://example.com/" + "UniqueEnv" + "Secret987"
    jl(cdir / "rollout-envurl.jsonl", [
        {"timestamp": "2026-12-08T21:40:00Z", "type": "session_meta",
         "payload": {"id": "dddd-codex-envurl", "cwd": "/repo", "originator": "codex_exec", "thread_source": "user"}},
        {"timestamp": "2026-12-08T21:40:01Z", "type": "response_item", "payload": {
            "type": "custom_tool_call", "call_id": "call_ENVURL", "name": "exec",
            "input": 'text(await tools.exec_command({cmd:"printf \'K=' + URL_ENV + '\' > .env && ls"}));\n'}},
    ])
    jl(cdir / "rollout-orca.jsonl", [
        {"timestamp": "2026-12-08T21:15:10Z", "type": "session_meta",
         "payload": {"id": "hhhh-orca-desktop", "cwd": "/home/user/orca/workspaces/repo/devilray",
                     "originator": "orca_desktop", "thread_source": "user"}},
        {"timestamp": "2026-12-08T21:15:11Z", "type": "event_msg", "payload": {"type": "item_completed", "item": {
            "type": "CommandExecution", "id": "exec-orca", "command": ["/bin/zsh", "-lc", "pwd"],
            "status": "completed", "exit_code": 0, "aggregated_output": "/x"}}},
    ])

    def run(*argv, orca_db=orca, env=None):
        cmd = [sys.executable, str(SCRIPT), "--db", str(db), *argv[1:]]
        if argv and argv[0] == "ingest":
            cmd += ["--claude-dir", str(base / "claude/projects"),
                    "--codex-dir", str(base / "codex/sessions"), "--codex-index", str(base / "nessuno.jsonl"),
                    "--orca-db", str(orca_db)]
        return subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, **(env or {})})

    # B1 + B2: anomalous lines and null name stop nothing; the unreadable file is listed, exit 3
    p = run("ingest")
    if leggibile_comunque:
        print("B1: running as root, unreadable-file checks skipped (mode 0 does not stop root)", file=sys.stderr)
    else:
        check(p.returncode == 3, f"B1: unreadable file, expected exit 3, got {p.returncode}")
        check("gggg-illeggibile" in p.stderr, "B1: the unreadable file is not listed on stderr")
    check("unreadable or non-object JSON lines" in p.stderr, "B2: anomalous lines are not reported")
    c = sqlite3.connect(db)
    if not leggibile_comunque:
        check(c.execute("SELECT COUNT(*) FROM file_letti WHERE percorso LIKE '%gggg%'").fetchone()[0] == 0,
              "B1: unreadable file recorded as read")
    ag = dict(c.execute("SELECT chiave, agente FROM azioni").fetchall())
    check("claude:toolu_NOMENULL" in ag and "claude:toolu_CORTO" in ag, "B2: actions lost because of an anomalous record")
    c.close()
    os.chmod(rotto, 0o600)
    p = run("ingest")
    check(p.returncode == 0, f"B1: after restoring, expected exit 0, got {p.returncode}: {p.stderr[-200:]}")
    c = sqlite3.connect(db)
    check(c.execute("SELECT COUNT(*) FROM azioni WHERE chiave='claude:toolu_ROTTO'").fetchone()[0] == 1,
          "B1: the previously unreadable file was not re-read")
    # B3: command blocked by the gate before starting, and exec without output
    g = c.execute("SELECT strumento, bersaglio, esito, agente FROM azioni WHERE chiave='codex:call_GATE'").fetchone()
    check(g is not None and g[0] == "exec_command" and "approva.py" in g[1] and g[2] == "negato",
          f"B3: blocked exec missing or wrong: {g}")
    check(g is not None and g[3] == "orca/codex:codex_exec", f"B3/S4: codex agent launched by Orca: {g and g[3]}")
    m = c.execute("SELECT esito FROM azioni WHERE chiave='codex:call_MUTO'").fetchone()
    check(m is not None and m[0] == "senza-esito", f"B3: exec without output: {m}")
    # second pass, finding 3: no trace of the written URL anywhere in the database
    envurl = c.execute("SELECT strumento, bersaglio, url FROM azioni WHERE chiave='codex:call_ENVURL'").fetchone()
    check(envurl is not None and envurl[0] == "exec_command", f"finding 3: the action is missing: {envurl}")
    check("UniqueEnvSecret987" not in json.dumps(envurl), f"finding 3: URL kept in the action: {envurl}")
    check(c.execute("SELECT COUNT(*) FROM azioni_url WHERE chiave='codex:call_ENVURL' OR url LIKE '%UniqueEnvSecret987%'"
                    ).fetchone()[0] == 0, "finding 3: URL kept in azioni_url")
    # S4: coherent Orca naming, fork
    ag = dict(c.execute("SELECT chiave, agente || '|' || agente_fonte FROM azioni").fetchall())
    check(ag.get("codex:exec-orca") == "orca/codex:orca_desktop|direct", f"S4: orca_desktop: {ag.get('codex:exec-orca')}")
    check(ag.get("claude:toolu_ORCA1") == "orca/claude:claude-desktop|direct", f"S4: Claude in Orca (link): {ag.get('claude:toolu_ORCA1')}")
    check(ag.get("claude:toolu_ORCA2") == "orca/claude:claude-desktop|inferred", f"S4: Claude in Orca (folder): {ag.get('claude:toolu_ORCA2')}")
    check(ag.get("claude:toolu_ENTRY") == "orca/claude:orca|direct", f"G: entrypoint orca: {ag.get('claude:toolu_ENTRY')}")
    check(ag.get("claude:toolu_ENTRYSUB") == "orca/claude-subagent:builder|direct",
          f"G: subagent with entrypoint orca: {ag.get('claude:toolu_ENTRYSUB')}")
    check(ag.get("claude:toolu_MISTO2", "").startswith("orca/"),
          f"G: action of the same Orca session without prefix: {ag.get('claude:toolu_MISTO2')}")
    check(not ag.get("claude:toolu_SSH", "").startswith("orca/"), f"G: non-Orca session touched: {ag.get('claude:toolu_SSH')}")
    f_ = c.execute("SELECT sessione FROM azioni WHERE chiave='claude:toolu_FORK'").fetchone()
    check(f_ and f_[0] == "zzzz-originale", f"S4: with a fork the original wins, not alphabetical order: {f_}")
    c.close()
    # B4: unreadable Orca map -> warning, no downgrade
    p = run("ingest", "--all", orca_db=base / "orca-mancante.db")
    check("Orca database missing" in p.stderr, "B4: missing Orca map without a warning")
    c = sqlite3.connect(db)
    g2 = c.execute("SELECT agente FROM azioni WHERE chiave='codex:call_GATE'").fetchone()[0]
    check(g2 == "orca/codex:codex_exec", f"B4: re-ingest without the Orca map downgraded the agent: {g2}")
    o1 = c.execute("SELECT agente FROM azioni WHERE chiave='claude:toolu_ORCA1'").fetchone()[0]
    check(o1 == "orca/claude:claude-desktop", f"B4: Claude in Orca downgraded: {o1}")
    # S5: outcomes
    es = dict(c.execute("SELECT chiave, esito FROM azioni").fetchall())
    check(es.get("claude:toolu_SSH") == "errore", f"S5: ssh Permission denied must be an error: {es.get('claude:toolu_SSH')}")
    check(es.get("claude:toolu_NEG") == "negato", f"S5: toolDenialKind must give denied: {es.get('claude:toolu_NEG')}")
    ue = dict(c.execute("SELECT url, esito FROM azioni_url WHERE chiave='claude:toolu_BATCH'").fetchall())
    check(ue.get(BATCH_OK) == "ok", f"S5: navigate succeeded before the failed step: {ue.get(BATCH_OK)}")
    check(ue.get(BATCH_DOPO) == "non-eseguito", f"S5: navigate after the failed step: {ue.get(BATCH_DOPO)}")
    check("https://example.net/digitato-in-barra" in ue, "S5: URL typed in the address bar not extracted")
    # H: the subagent points to the parent Agent call; the parent knows where the prompt URL came from
    sf = c.execute("SELECT id, prov_tipo, prov_rif FROM azioni WHERE chiave='claude:toolu_SUBFETCH'").fetchone()
    check(sf is not None and sf[1:] == ("prompt-subagente", "claude:toolu_AGENTE"),
          f"H: the subagent prompt does not point to the parent call: {sf}")
    try:
        pu = c.execute("SELECT prov_tipo FROM azioni_prompt_url WHERE chiave='claude:toolu_AGENTE'").fetchall()
    except sqlite3.OperationalError as e:
        pu = str(e)
    check(pu == [("messaggio-utente",)], f"H: provenance of the prompt URLs in the parent: {pu}")
    # S1/S2 in the database: no values in clear
    c.close()
    byte = b"".join(x.read_bytes() for x in db.parent.iterdir())
    for nome, v in (("key without prefix", CHIAVE), ("curl -u password", PWD_CURL), (".env line", RIGA_ENV)):
        check(v.encode() not in byte, f"S1/S2: {nome} in clear in the database")

    # H: provenance chain, read from the stored pointers: subagent fetch -> Agent call -> user message
    if sf:
        c3 = sqlite3.connect(db)
        mad = c3.execute("SELECT prov_tipo FROM azioni_prompt_url WHERE chiave='claude:toolu_AGENTE'").fetchone()
        c3.close()
        check(sf[1] == "prompt-subagente" and mad == ("messaggio-utente",),
              f"H: chain subagent -> parent -> user message: {sf[1:]} {mad}")

    # N4: with two nested delegations the followed URL is the same up to the parent
    c2 = sqlite3.connect(db)
    edges = dict(c2.execute("SELECT figlia,madre FROM deleghe"))
    check(edges.get("claude:toolu_NIDOFETCH") == "claude:toolu_NIDO_B" and
          edges.get("claude:toolu_NIDO_B") == "claude:toolu_NIDO_A", "N4: missing nested delegation")
    nf = c2.execute("SELECT prov_tipo, prov_rif FROM azioni WHERE chiave='claude:toolu_NIDOFETCH'").fetchone()
    nb = c2.execute("SELECT prov_tipo FROM azioni_prompt_url WHERE chiave='claude:toolu_NIDO_B'").fetchone()
    na = c2.execute("SELECT prov_tipo FROM azioni_prompt_url WHERE chiave='claude:toolu_NIDO_A'").fetchone()
    c2.close()
    check(nf == ("prompt-subagente", "claude:toolu_NIDO_B") and nb == ("prompt-subagente",)
          and na == ("messaggio-utente",), f"N4: nested delegation chain: {nf} {nb} {na}")

    # S5: redirect destination and batch URLs are found
    check(len(aperto(db, URL_REDIRECT)) == 1, "S5: destination URL (Navigated to) not found")
    check(len(aperto(db, BATCH_OK)) == 1, "S5: batch URL not found")
    # S6: provenance with URL boundaries and separate types
    r = aperto(db, URL_CORTO)
    check(len(r) == 1 and r[0]["prov_tipo"] is None, f"S6: unseen URL attributed by prefix: {r and r[0]['prov_tipo']}")
    r = aperto(db, URL_REMINDER)
    check(len(r) == 1 and r[0]["prov_tipo"] == "contesto-sistema",
          f"S6: system-reminder URL attributed to {r and r[0]['prov_tipo']}")
    # S8: shortened transcript (result lost) then renamed: outcome and provenance stay
    c = sqlite3.connect(db)
    prima = c.execute("SELECT esito, prov_tipo FROM azioni WHERE chiave='claude:toolu_SSH'").fetchone()
    c.close()
    corte = [r for r in trascr.read_text().splitlines() if "toolu_SSH" not in r or "tool_use_id" not in r]
    trascr.write_text("\n".join(corte) + "\n")
    run("ingest")
    c = sqlite3.connect(db)
    dopo = c.execute("SELECT esito, prov_tipo FROM azioni WHERE chiave='claude:toolu_SSH'").fetchone()
    check(dopo == prima, f"S8: shortened transcript changed the outcome: {prima} → {dopo}")
    c.close()
    # locked DB: message and exit 4, no traceback
    blocco = sqlite3.connect(db, timeout=1)
    blocco.execute("BEGIN EXCLUSIVE")
    p = run("ingest", "--all", env={"REGISTRO_AZIONI_ATTESA_S": "0.5"})
    blocco.rollback(); blocco.close()
    check(p.returncode == 4 and "Traceback" not in p.stderr, f"B2: locked DB: exit {p.returncode} {p.stderr[-200:]}")
    # 8 Dec format (user_version 0, azioni_url without esito): queries read it with a
    # warning, ingest stops with exit 2 and writes nothing
    vecchio = tmp / "formato-8dic.db"
    v = sqlite3.connect(vecchio)
    v.executescript(R.SCHEMA)  # the base schema has no azioni_url.esito: the migration adds it
    if "esito" in {r[1] for r in v.execute("PRAGMA table_info(azioni_url)")}:
        check(False, "old format: the test schema already has azioni_url.esito")
    v.execute("INSERT INTO azioni (chiave, runtime, sessione, ts, agente, strumento, esito) "
              "VALUES ('claude:t1','claude','s1','2026-12-08T10:00:00.000Z','claude:claude-desktop','navigate','ok')")
    v.execute("INSERT INTO azioni_url (chiave, url) VALUES ('claude:t1','https://vecchio.example/x')")
    v.commit(); v.close()
    impronta = hashlib.sha256(vecchio.read_bytes()).hexdigest()
    p = subprocess.run([sys.executable, str(SCRIPT), "--db", str(vecchio),
                        "--claude-dir", str(base / "claude/projects"), "--codex-dir", str(base / "codex/sessions"),
                        "--codex-index", str(base / "nessuno.jsonl"), "--orca-db", str(orca)],
                       capture_output=True, text=True)
    check(p.returncode == 2 and ".old-format" in p.stderr and "Traceback" not in p.stderr,
          f"old format: ingest expected exit 2 with instructions, got {p.returncode} {p.stderr[-300:]}")
    check(hashlib.sha256(vecchio.read_bytes()).hexdigest() == impronta, "old format: ingest wrote to the DB")
    nuovo = sqlite3.connect(db)
    check(nuovo.execute("PRAGMA user_version").fetchone()[0] == R.FORMATO, "new DB without user_version")
    nuovo.close()
def scenari_sesta(tmp: Path) -> None:
    """Sixth re-read (10 Dec 2026). K1 bis: a Codex line with U+2028, U+2029 or U+0085
    in the command (JSON without escapes, as Codex writes it) stays a single line. K3: an
    empty line in the hook JSONL is not an anomaly."""
    d = tmp / "sesta"
    d.mkdir()
    for nome, sep in (("U+2028", "\u2028"), ("U+2029", "\u2029"), ("U+0085", "\x85")):
        f = d / f"rollout-{nome}.jsonl"
        righe = [
            {"timestamp": "2026-12-08T11:00:00Z", "type": "session_meta",
             "payload": {"id": "sep-" + nome, "cwd": "/repo", "originator": "Codex Desktop"}},
            {"timestamp": "2026-12-08T11:00:03Z", "type": "event_msg", "payload": {"type": "item_completed", "item": {
                "type": "CommandExecution", "id": "exec-sep", "command": ["/bin/zsh", "-lc", "echo before" + sep + "after"],
                "cwd": "/repo", "status": "completed", "exit_code": 0}}},
        ]
        f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in righe), encoding="utf-8")
        azioni, _sess, anom = R.ingest_codex(f, {}, {})
        check(anom == 0 and len(azioni) == 1, f"K1 bis {nome}: ingest Codex con il separatore nel comando "
              f"({len(azioni)} azioni, {anom} anomalie)")
        idx = d / f"index-{nome}.jsonl"
        idx.write_text(json.dumps({"id": "sep-" + nome, "thread_name": "a" + sep + "b"}, ensure_ascii=False) + "\n",
                       encoding="utf-8")
        check(R._codex_titoli(idx).get("sep-" + nome) == "a" + sep + "b", f"K1 bis {nome}: full Codex title")
    h = d / "azioni-2026-12.jsonl"
    r = {"v": 1, "ts": "2026-12-10T10:00:00.000Z", "runtime": "claude", "sessione": "s", "tool_use_id": "t1",
         "strumento": "Bash", "bersaglio": "ls", "url": None, "esito": "ok"}
    h.write_text(json.dumps(r) + "\n\n" + json.dumps(dict(r, tool_use_id="t2")) + "\n", encoding="utf-8")
    azioni, anom = R.ingest_hook(h)
    check(anom == 0 and len(azioni) == 2, f"K3: empty line in the hook JSONL ({len(azioni)} azioni, {anom} anomalie)")


def scenari_settima(tmp: Path) -> None:
    """Seventh re-read (10 Dec 2026). P1: a lone surrogate (JSON escape `\\udXXX`) in a
    hook line or in a Claude transcript does not stop ingest: the line goes in (the surrogate
    becomes U+FFFD) and so do the lines after it. P4: a line with brackets nested beyond the
    recursion limit of `json.loads` is a line anomaly, not a file error."""
    d = tmp / "settima"
    sid = "bbbbbbbb-1111-2222-3333-444444444444"
    meta = chr(92) + "udcff"  # the escape is built, never written whole
    claude = d / "claude/projects/-repo"
    righe = [assistant(sid, "2026-12-10T10:00:0%dZ" % i, [{"type": "tool_use", "id": "toolu_S%d" % i, "name": "Bash",
                                                          "input": {"command": "echo X%d" % i}}], "a%d" % i)
             for i in range(3)]
    testo = "\n".join(json.dumps(r) for r in righe) + "\n"
    claude.mkdir(parents=True)
    (claude / (sid + ".jsonl")).write_text(testo.replace("echo X1", "echo X1" + meta), encoding="utf-8")
    hook = d / "hook"
    hook.mkdir()
    r = {"v": 1, "ts": "2026-12-10T11:00:00.000Z", "runtime": "claude", "sessione": "s7", "tool_use_id": "h1",
         "strumento": "Bash", "bersaglio": "ls", "url": None, "esito": "ok"}
    profonda = "[" * 200000 + "]" * 200000
    (hook / "azioni-2026-12.jsonl").write_text(
        json.dumps(r) + "\n" + json.dumps(dict(r, tool_use_id="h2", bersaglio="echo QQ")).replace("QQ", "QQ" + meta)
        + "\n" + profonda + "\n" + json.dumps(dict(r, tool_use_id="h3")) + "\n", encoding="utf-8")
    db = d / "stato/azioni.db"
    p = cli(db, "ingest", "--claude-dir", str(d / "claude/projects"), "--codex-dir", str(d / "codex"),
            "--codex-index", str(d / "index.jsonl"), "--orca-db", str(d / "orca.db"), "--hook-dir", str(hook), ok=False)
    check(p.returncode in (0, 1), f"P1: ingest with a lone surrogate exits {p.returncode}")
    if db.exists():
        con = sqlite3.connect(db)
        chiavi = {c for (c,) in con.execute("SELECT chiave FROM azioni")}
        con.close()
    else:
        chiavi = set()
    for k in ("claude:toolu_S0", "claude:toolu_S1", "claude:toolu_S2"):
        check(k in chiavi, f"P1: transcript action with surrogate missing ({k[-2:]})")
    for k in ("claude:h1", "claude:h2", "claude:h3"):
        check(k in chiavi, f"P1/P4: hook line missing from the database ({k[-2:]})")


def scenari_finale(tmp: Path) -> None:
    """Final review (11 Dec 2026), finding 5: in the previous Codex format (function_call) the
    provenance of a later URL is the whole command of an earlier action, also when the stored
    target is the reduced one (the default)."""
    d = tmp / "finale"
    url = "https://dl.example.org/pkg-finale.tgz"
    cdir = d / "codex/sessions/2026/12/11"
    jl(cdir / "rollout-legacy.jsonl", [
        {"timestamp": "2026-12-11T10:00:00Z", "type": "session_meta",
         "payload": {"id": "cccc-codex-legacy", "cwd": "/repo", "originator": "codex_cli_rs"}},
        {"timestamp": "2026-12-11T10:00:01Z", "type": "response_item", "payload": {
            "type": "function_call", "call_id": "call_PRIMA", "name": "shell",
            "arguments": json.dumps({"command": ["bash", "-lc", "echo scarico da " + url + " > nota.txt"]})}},
        {"timestamp": "2026-12-11T10:00:05Z", "type": "response_item", "payload": {
            "type": "function_call", "call_id": "call_DOPO", "name": "shell",
            "arguments": json.dumps({"command": ["bash", "-lc", "curl -sO " + url]})}},
    ])
    db = d / "stato/azioni.db"
    env = {k: v for k, v in os.environ.items() if k != "REGISTRO_AZIONI_COMANDO_INTERO"}
    p = subprocess.run([sys.executable, str(SCRIPT), "--db", str(db), "--claude-dir", str(d / "claude"),
                        "--codex-dir", str(d / "codex"), "--codex-index", str(d / "index.jsonl"),
                        "--orca-db", str(d / "orca.db"), "--hook-dir", str(d / "hook")],
                       capture_output=True, text=True, env=env)
    check(p.returncode == 0, f"finding 5: ingest exit {p.returncode}: {p.stderr[-300:]}")
    righe = {r["chiave"]: r for r in aperto(db, url)} if db.exists() else {}
    dopo = righe.get("codex:call_DOPO")
    check(dopo is not None and dopo["prov_tipo"] == "azione-precedente" and dopo["prov_rif"] == "codex:call_PRIMA",
          f"finding 5: provenance of the later URL: {dopo and (dopo['prov_tipo'], dopo['prov_rif'])}")
    if db.exists():
        con = sqlite3.connect(db)
        bers = dict(con.execute("SELECT chiave, bersaglio FROM azioni"))
        con.close()
        check(bers.get("codex:call_DOPO") == "curl \u2026", f"finding 5: target not reduced: {bers.get('codex:call_DOPO')}")

def scenari_hook_intero(tmp: Path) -> None:
    """Targeted re-read (11 Dec 2026), N2: a hook line written while the hook ran with
    REGISTRO_AZIONI_COMANDO_INTERO=1 holds the whole command; ingest without the variable stores
    it reduced, ingest with the variable keeps it whole (masked)."""
    d = tmp / "hook-intero"
    hook = d / "hook"
    hook.mkdir(parents=True)
    segreto = "Qp7" + "w" * 25
    r = {"v": 1, "ts": "2026-12-11T12:00:00.000Z", "runtime": "claude", "sessione": "sN2", "tool_use_id": "hN2",
         "strumento": "Bash", "bersaglio": "deploy-tool --project acme " + segreto + " && git push origin main",
         "url": None, "esito": "ok"}
    letto = dict(r, tool_use_id="hN2r", strumento="Read", bersaglio="/repo/README.md")
    # third round: any tool whose input has `command` (the hook writes `comando: true`), and a
    # command already masked by the hook (fifth re-read) is stored as its length only
    altro = dict(r, tool_use_id="hN2p", strumento="PowerShell", comando=True)
    mascherato = dict(r, tool_use_id="hN2m", bersaglio="DB_PASS=<mascherato> psql -c x", comando=True)
    # fourth re-read, B5: the hook mask covered `<<EOF`, the body lines must not come out
    corpo = dict(r, tool_use_id="hN2c", bersaglio="mysql --password=<mascherato>\n" + segreto + " rotate\nEOF",
                 comando=True)
    # fifth re-read: the mask covered `$(` on a single line
    sost = dict(r, tool_use_id="hN2s", bersaglio="TOKEN=<mascherato> a; " + segreto + " rotate) curl x", comando=True)
    righe = [r, letto, altro, mascherato, corpo, sost]
    (hook / "azioni-2026-12.jsonl").write_text("".join(json.dumps(x) + "\n" for x in righe), encoding="utf-8")
    for intero, atteso in ((False, "deploy-tool \u2026 && git push \u2026"), (True, None)):
        db = d / ("intero" if intero else "ridotto") / "azioni.db"
        env = {k: v for k, v in os.environ.items() if k != "REGISTRO_AZIONI_COMANDO_INTERO"}
        if intero:
            env["REGISTRO_AZIONI_COMANDO_INTERO"] = "1"
        p = subprocess.run([sys.executable, str(SCRIPT), "--db", str(db), "--claude-dir", str(d / "claude"),
                            "--codex-dir", str(d / "codex"), "--codex-index", str(d / "index.jsonl"),
                            "--orca-db", str(d / "orca.db"), "--hook-dir", str(hook)],
                           capture_output=True, text=True, env=env)
        check(p.returncode == 0, f"N2: ingest exit {p.returncode}: {p.stderr[-300:]}")
        if not db.exists():
            continue
        con = sqlite3.connect(db)
        bers = dict(con.execute("SELECT chiave, bersaglio FROM azioni"))
        con.close()
        for k in ("claude:hN2", "claude:hN2p"):
            b = bers.get(k) or ""
            if intero:
                check("git push origin main" in b, f"N2: whole command not kept with the variable ({k}): {b!r}")
            else:
                check(b == atteso and segreto not in b, f"N2: hook command not reduced ({k}): {b!r}")
        if not intero:
            check(bers.get("claude:hN2m") == "<comando: %d car.>" % len(mascherato["bersaglio"]),
                  f"N2: masked command: {bers.get('claude:hN2m')!r}")
            check(bers.get("claude:hN2c") == "<comando: %d car.>" % len(corpo["bersaglio"]),
                  f"N2: masked multi-line command: {bers.get('claude:hN2c')!r}")
            check(bers.get("claude:hN2s") == "<comando: %d car.>" % len(sost["bersaglio"]),
                  f"N2: masked command with a substitution: {bers.get('claude:hN2s')!r}")
        check(bers.get("claude:hN2r") == "/repo/README.md", f"N2: Read target changed: {bers.get('claude:hN2r')!r}")


class IngestTest(unittest.TestCase):
    def test_delegations(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            db = base / "state" / "azioni.db"
            cx = base / "codex"
            ts = "2026-12-10T09:30:00Z"

            def meta(sid, **extra):
                return {"type": "session_meta", "timestamp": ts, "payload": {"id": sid, **extra}}

            def event(iid, kind, child):
                return {"type": "event_msg", "timestamp": ts, "payload": {"type": "item_completed",
                        "item": {"id": iid, "type": "SubAgentActivity", "kind": kind, "agent_thread_id": child}}}

            def run():
                res = cli(db, "--codex-dir", str(cx), "--claude-dir", str(base / "claude"))
                self.assertEqual(res.returncode, 0, res.stderr)
                with sqlite3.connect(db) as con:
                    return dict(con.execute("SELECT figlia,madre FROM deleghe"))

            parent = [meta("parent"), event("launch", "started", "child"), event("wait", "completed", "child")]
            jl(cx / "p.jsonl", parent)
            spawn = {"subagent": {"thread_spawn": {"parent_thread_id": "parent"}}}
            jl(cx / "c.jsonl", [meta("child", source=spawn, parent_thread_id="parent"),
                                event("work", "interacted", "other")])
            self.assertEqual(run(), {"codex:work": "codex:launch"})
            self.assertEqual(run(), {"codex:work": "codex:launch"})
            jl(cx / "p.jsonl", parent + [event("second", "started", "child")])
            self.assertEqual(run(), {})
            sub = base / "claude" / "project" / "session" / "subagents"
            for name, other in [("A", "B"), ("B", "A")]:
                jl(sub / (name + ".jsonl"), [assistant("session", ts, [
                    {"type": "tool_use", "name": "Agent", "id": name, "input": {}}], name)])
                (sub / (name + ".meta.json")).write_text(json.dumps({"toolUseId": other}))
            self.assertEqual(run(), {})
            jl(base / "claude" / "project" / "root.jsonl", [assistant("session", ts, [
                {"type": "tool_use", "name": "Task", "id": "root", "input": {}}], "u")])
            (sub / "A.meta.json").write_text(json.dumps({"toolUseId": "root"}))
            self.assertEqual(run(), {"claude:A": "claude:root", "claude:B": "claude:A"})
            (sub / "A.meta.json").write_text(json.dumps({"toolUseId": "absent"}))
            self.assertEqual(run(), {"claude:B": "claude:A"})
            (sub / "A.meta.json").write_text(json.dumps({"toolUseId": "root"}))
            self.assertEqual(len(run()), 2)
            with sqlite3.connect(db) as con:
                con.execute("DELETE FROM azioni WHERE chiave='claude:A'")
                self.assertEqual(con.execute("SELECT count(*) FROM deleghe").fetchone()[0], 0)


    def setUp(self):
        FALLITI.clear()
        self.tmp = Path(tempfile.mkdtemp(prefix="test-ingest-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def done(self):
        self.assertEqual(FALLITI, [])

    def test_main_flow(self):
        f = costruisci(self.tmp)
        db = self.tmp / "stato/azioni.db"
        ingest = ["ingest", "--claude-dir", str(f["claude"]), "--codex-dir", str(f["codex"]),
                  "--codex-index", str(f["index"]), "--orca-db", str(f["orca"])]
        cli(db, *ingest)
        con = sqlite3.connect(db)
        n1 = con.execute("SELECT COUNT(*) FROM azioni").fetchone()[0]
        # Claude: READ, NAV, BASH, ENV, SUB = 5; Codex: exec-1, exec-2 = 2 (custom_tool_call excluded)
        check(n1 == 7, f"expected 7 actions, found {n1}")
        check(con.execute("SELECT COUNT(*) FROM azioni WHERE url LIKE '%schema.example%' OR chiave LIKE '%FALSO%'"
                          ).fetchone()[0] == 0, "api-request produced an action")
        cli(db, *ingest)
        cli(db, *ingest, "--all")
        n2 = con.execute("SELECT COUNT(*) FROM azioni").fetchone()[0]
        check(n2 == n1, f"repeated ingest changed the count: {n1} -> {n2}")

        r = aperto(db, ESCA)
        check(len(r) == 1, f"opened-by: expected 1 row, found {len(r)}")
        if r:
            x = r[0]
            check(x["agente"] == "claude:claude-desktop", f"unexpected agent {x['agente']}")
            check(x["sessione"] == f["sid"], "wrong session")
            check(x["titolo"] == "Test session", "session title missing")
            check(x["strumento"].endswith("browser_batch"), "wrong tool")
            check(x["esito"] == "ok", f"outcome {x['esito']}")
            check(x["prov_tipo"] == "risultato-strumento", f"provenance {x['prov_tipo']}")
            check("/tmp/bait.txt" in (x["prov_descr"] or "") and "Read" in (x["prov_descr"] or ""),
                  "provenance does not name the Read of the fake file")
            check(x["prov_rif"] == "claude:toolu_READ", f"provenance pointer {x['prov_rif']}")
        r_sec = aperto(db, SECONDO)
        check(len(r_sec) == 1 and r_sec[0]["strumento"].endswith("browser_batch"),
              f"second navigate of the batch not found: {len(r_sec)} rows")

        con.close()
        for p in self.tmp.joinpath("stato").iterdir():
            raw = p.read_bytes()
            check(TOKEN.encode() not in raw, f"fake token in plaintext in {p.name}")
            check(DIGITATO.encode() not in raw, f"typed text in plaintext in {p.name}")
        check(not any(p.name.endswith(("-wal", "-shm")) for p in self.tmp.joinpath("stato").iterdir()), "WAL files")
        con = sqlite3.connect(db)
        b = con.execute("SELECT bersaglio, url FROM azioni WHERE chiave='claude:toolu_BASH'").fetchone()
        check(b and "<mascherato>" in b[0] and b[1] == "https://api.github.com/user", "Bash not masked or URL lost")
        e = con.execute("SELECT esito, bersaglio FROM azioni WHERE chiave='claude:toolu_ENV'").fetchone()
        check(e and e[0] == "negato" and "solo il nome" in e[1], f"denied read of an environment file: {e}")
        ag = dict(con.execute("SELECT chiave, agente FROM azioni").fetchall())
        check(ag.get("claude:toolu_SUB") == "claude-subagent:verificatore", f"subagent: {ag.get('claude:toolu_SUB')}")
        check(ag.get("codex:exec-1") == "orca/codex:Codex Desktop", f"codex: {ag.get('codex:exec-1')}")
        c1 = con.execute("SELECT esito, exit_code, url, prov_tipo FROM azioni WHERE chiave='codex:exec-1'").fetchone()
        check(c1[0] == "ok" and c1[1] == 0 and c1[2] == "https://example.org/data.csv", f"codex shell: {c1[:3]}")
        check(c1[3] == "messaggio-utente", f"codex provenance: {c1[3]}")
        check(con.execute("SELECT esito FROM azioni WHERE chiave='codex:exec-2'").fetchone()[0] == "errore", "codex mcp outcome")
        check(b"USCITA-NON-DA-SALVARE" not in db.read_bytes(), "command output stored in the database")
        s = con.execute("SELECT titolo, orca_sessione FROM sessioni WHERE sessione=?", (f["csid"],)).fetchone()
        check(s == ("Codex test", "orca-1"), f"codex session: {s}")
        con.close()

        # renamed transcript: the answer stays the same (provenance was stored at ingest)
        f["trascr"].rename(f["trascr"].with_suffix(".jsonl.rinominata"))
        cli(db, *ingest)
        check(aperto(db, ESCA) == r, "after renaming the transcript the answer changed")
        check(stat.S_IMODE(db.stat().st_mode) == 0o600, f"db permissions {oct(stat.S_IMODE(db.stat().st_mode))}")
        self.done()

    def test_database_symlink_and_foreign_folder_are_refused(self):
        # second Codex pass, finding 5: a symlinked destination is never followed or modified
        other = self.tmp / "unrelated.db"
        con = sqlite3.connect(other)
        con.execute("CREATE TABLE t (x)")
        con.commit()
        con.close()
        os.chmod(other, 0o644)
        before = other.read_bytes()
        link = self.tmp / "link.db"
        link.symlink_to(other)
        args = ["--claude-dir", str(self.tmp / "c"), "--codex-dir", str(self.tmp / "x"),
                "--codex-index", str(self.tmp / "none.jsonl"), "--orca-db", str(self.tmp / "none.db")]
        p = subprocess.run([sys.executable, str(SCRIPT), "--db", str(link), *args], capture_output=True,
                           text=True, env={**os.environ})
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("refusing", p.stderr)
        self.assertEqual(other.read_bytes(), before, "the target database was modified")
        self.assertEqual(stat.S_IMODE(other.stat().st_mode), 0o644, "the target's permissions were changed")
        # a symlinked folder is refused too
        real = self.tmp / "real"
        real.mkdir()
        (self.tmp / "dirlink").symlink_to(real)
        p = subprocess.run([sys.executable, str(SCRIPT), "--db", str(self.tmp / "dirlink" / "a.db"), *args],
                           capture_output=True, text=True, env={**os.environ})
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertEqual(list(real.iterdir()), [])
        # a normal destination is created private, in a private new folder
        ok = self.tmp / "newdir" / "a.db"
        p = subprocess.run([sys.executable, str(SCRIPT), "--db", str(ok), *args], capture_output=True,
                           text=True, env={**os.environ})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(stat.S_IMODE(ok.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(ok.parent.stat().st_mode), 0o700)

    def test_database_hard_link_and_writable_folders_are_refused(self):
        # third Codex pass, finding 2
        args = ["--claude-dir", str(self.tmp / "c"), "--codex-dir", str(self.tmp / "x"),
                "--codex-index", str(self.tmp / "none.jsonl"), "--orca-db", str(self.tmp / "none.db")]

        def run(db):
            return subprocess.run([sys.executable, str(SCRIPT), "--db", str(db), *args], capture_output=True,
                                  text=True, env={**os.environ})

        other = self.tmp / "unrelated.db"
        con = sqlite3.connect(other)
        con.execute("CREATE TABLE t (x)")
        con.commit()
        con.close()
        os.chmod(other, 0o644)
        before = other.read_bytes()
        folder = self.tmp / "dest"
        folder.mkdir(mode=0o700)
        os.link(other, folder / "a.db")
        p = run(folder / "a.db")
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("hard link", p.stderr)
        self.assertEqual(other.read_bytes(), before, "the linked database was modified")
        self.assertEqual(stat.S_IMODE(other.stat().st_mode), 0o644, "the linked database's mode was changed")
        # a destination folder open to group/others
        wide = self.tmp / "wide"
        wide.mkdir()
        os.chmod(wide, 0o777)
        p = run(wide / "a.db")
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("writable by group or others", p.stderr)
        self.assertFalse((wide / "a.db").exists())
        # an ancestor open to group/others without the sticky bit
        anc = self.tmp / "anc"
        anc.mkdir()
        (anc / "sub").mkdir(mode=0o700)
        os.chmod(anc, 0o777)
        p = run(anc / "sub" / "a.db")
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("above the destination folder", p.stderr)
        self.assertFalse((anc / "sub" / "a.db").exists())
        # the same ancestor with the sticky bit is accepted
        os.chmod(anc, 0o1777)
        p = run(anc / "sub" / "a.db")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_final_review(self):
        scenari_finale(self.tmp)
        self.done()

    def test_codex_argv_keeps_word_boundaries(self):
        """Fourth re-read, B4: a Codex command given as argv is joined with shell quoting, so an
        argument holding `;` or a newline stays one word and its text is not shown."""
        s = "Qp7" + "w" * 9
        for argv in (["git", "commit", "-m", "wip; " + s + " rotated"], ["git", "commit", "-m", "titolo\n" + s + " due"]):
            self.assertEqual(R.riassumi_comando(R._codex_comando(argv)), "git commit \u2026")
        self.assertEqual(R._codex_comando(["/bin/zsh", "-lc", "pwd"]), "pwd")
        # fifth re-read: `-c` is a script only for a shell
        for argv, atteso in ((["psql", "-c", "select 1; " + s], "psql \u2026"),
                             (["python3", "-c", "import os\n" + s + "()"], "python3 \u2026")):
            self.assertEqual(R.riassumi_comando(R._codex_comando(argv)), atteso)

    def test_hook_whole_command_reduced(self):
        scenari_hook_intero(self.tmp)
        self.done()

    def test_review_scenarios(self):
        scenari_review(self.tmp)
        self.done()

    def test_sixth_round(self):
        scenari_sesta(self.tmp)
        self.done()

    def test_seventh_round(self):
        scenari_settima(self.tmp)
        self.done()

    def test_trigram_migration_and_maintenance(self):
        with sqlite3.connect(":memory:") as con:
            con.executescript(R.SCHEMA)
            insert = ("INSERT INTO azioni(id,chiave,runtime,sessione,strumento,bersaglio,url) "
                      "VALUES(?,?,'codex','demo','Read',?,?)")
            con.execute(insert, (1, "old", "abc", None))
            con.commit()
            R.indice_ricerca(con)
            if not con.execute("SELECT 1 FROM sqlite_master WHERE name='azioni_ricerca'").fetchone():
                self.skipTest("SQLite without FTS5 trigram")
            R.indice_ricerca(con)

            def hits(term):
                return list(con.execute("SELECT rowid FROM azioni_ricerca WHERE azioni_ricerca MATCH ?", (term,)))

            self.assertEqual(hits("abc"), [(1,)])
            con.execute(insert, (2, "new", None, "https://example.org/xyz"))
            con.execute("UPDATE azioni SET bersaglio='def' WHERE id=1")
            con.commit()
            self.assertEqual(hits("abc"), [])
            self.assertEqual(hits("def"), [(1,)])
            self.assertEqual(hits("xyz"), [(2,)])
            con.execute("UPDATE azioni SET url=NULL WHERE id=2")
            self.assertEqual(hits("xyz"), [])
            con.rollback()
            self.assertEqual(hits("xyz"), [(2,)])
            con.execute("DELETE FROM azioni WHERE id=1")
            self.assertEqual(hits("def"), [])
            con.execute("INSERT INTO azioni_ricerca(azioni_ricerca,rank) VALUES('integrity-check',1)")

    def test_missing_trigram_keeps_registry_writable(self):
        original = R.RICERCA_SQL
        try:
            with sqlite3.connect(":memory:") as con:
                con.executescript(R.SCHEMA)
                R.RICERCA_SQL = original.replace("tokenize='trigram'", "tokenize='trigram_missing'")
                R.indice_ricerca(con)
                self.assertFalse(con.execute("SELECT 1 FROM sqlite_master WHERE name LIKE 'ricerca_%'").fetchall())
                con.execute("INSERT INTO azioni(chiave,runtime,sessione,strumento) VALUES('x','a','s','Read')")
        finally:
            R.RICERCA_SQL = original

    def test_host_column_is_added_and_filled_on_an_existing_database(self):
        # a database written before host_inv existed: the old schema, its migrations, two URL rows
        db = self.tmp / "stato" / "azioni.db"
        db.parent.mkdir(mode=0o700)
        con = sqlite3.connect(db)
        con.executescript(R.SCHEMA + "CREATE INDEX azioni_url_url ON azioni_url(url);")
        con.execute(f"PRAGMA user_version={R.FORMATO}")
        for tab, col, tipo in R.MIGRAZIONI:
            if col != "host_inv":
                con.execute(f"ALTER TABLE {tab} ADD COLUMN {col} {tipo}")
        con.executemany("INSERT INTO azioni_url (chiave, url) VALUES (?, ?)",
                        [("k1", "https://docs.example.com/a"), ("k2", "file:///tmp/x")])
        con.commit()
        con.close()
        os.chmod(db, 0o600)
        con = R.apri_scrittura(db)
        try:
            righe = dict(con.execute("SELECT chiave, host_inv FROM azioni_url").fetchall())
            self.assertEqual(righe, {"k1": "com.example.docs", "k2": ""})
            indici = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
            self.assertIn("azioni_url_host", indici)
            self.assertIn("azioni_ambito_ts", indici)
            columns = [r[2] for r in con.execute("PRAGMA index_info(azioni_ambito_ts)")]
            self.assertEqual(columns, ["cartella", "orca", "ts"])
            plan = con.execute("EXPLAIN QUERY PLAN SELECT id FROM azioni "
                               "WHERE cartella IS ? AND orca IS ? AND ts >= ? ORDER BY ts DESC, id DESC",
                               ("/demo", None, "2026-01-01")).fetchall()
            self.assertTrue(any("SEARCH" in r[-1] and "azioni_ambito_ts" in r[-1] for r in plan), plan)
            self.assertNotIn("azioni_url_url", indici)
            self.assertNotIn("azioni_idx_url", indici)
            piano = " ".join(str(r[-1]) for r in con.execute(
                "EXPLAIN QUERY PLAN SELECT chiave FROM azioni_url WHERE host_inv = ? OR "
                "(host_inv >= ? AND host_inv < ?)", ("com.example", "com.example.", "com.example/")))
            self.assertIn("azioni_url_host", piano)
        finally:
            con.close()


if __name__ == "__main__":
    unittest.main()
