"""Tests for collector/hook.py (PostToolUse hook) and its hand-off to ingest.py.

Everything runs under the temporary HOME set by _isolate.py; hook output goes to
temporary folders and never to the real state folder.
"""
import json
import os
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import _isolate  # noqa: F401  (must come first)

COLLECTOR = Path(__file__).resolve().parents[1]
HOOK = COLLECTOR / "hook.py"
INGEST = COLLECTOR / "ingest.py"
PY = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
TOKEN = "gh" + "p_" + "FAKEtokenForTests1234567890"
ORCA_TOKEN = "orca" + "HookTokenFake" + "77aa"


def env_base(d, **extra):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ORCA_")}
    e.update({"REGISTRO_AZIONI_HOOK_DIR": str(d), "CLAUDE_CODE_ENTRYPOINT": "claude-desktop"})
    e.update(extra)
    return e


def run_hook(payload, env, sync=True, hook_path=HOOK, text=None):
    if sync:
        env = {**env, "REGISTRO_AZIONI_HOOK_SINCRONO": "1"}
    return subprocess.run([PY, str(hook_path)], input=text if text is not None else json.dumps(payload),
                          text=True, capture_output=True, env=env)


def lines(d):
    out = []
    for f in sorted(Path(d).glob("azioni-*.jsonl")):
        out += [json.loads(r) for r in f.read_text().splitlines() if r.strip()]
    return out


def payload(tuid, tool="Bash", inp=None, **extra):
    p = {"session_id": "sess-hook-1", "transcript_path": "/home/user/.claude/projects/-repo/sess-hook-1.jsonl",
         "cwd": "/repo", "hook_event_name": "PostToolUse", "tool_name": tool, "tool_use_id": tuid,
         "tool_input": inp if inp is not None else {"command": "ls"},
         "tool_response": {"stdout": "", "interrupted": False}}
    p.update(extra)
    return p


class HookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-hook-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_masked_line_and_orca_without_token(self):
        d = self.tmp / "state"
        env = env_base(d, ORCA_APP_VERSION="1.4.0", ORCA_PANE_KEY="pane-7", ORCA_TAB_ID="tab-2",
                       ORCA_WORKTREE_ID="wt-9", ORCA_AGENT_HOOK_TOKEN=ORCA_TOKEN)
        p = run_hook(payload("toolu_H1", inp={
            "command": f"curl -H 'Authorization: token {TOKEN}' https://api.github.com/user?token=abc123"}), env)
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        rr = lines(d)
        self.assertEqual(len(rr), 1)
        raw = "".join(f.read_text() for f in d.glob("azioni-*.jsonl"))
        self.assertNotIn(TOKEN, raw)
        self.assertNotIn("abc123", raw)
        self.assertNotIn(ORCA_TOKEN, raw)
        r = rr[0]
        self.assertEqual((r["agente"], r["agente_fonte"]), ("orca/claude:claude-desktop", "direct"))
        self.assertEqual(r["orca"], {"app_version": "1.4.0", "pane_key": "pane-7", "tab_id": "tab-2",
                                     "worktree_id": "wt-9"})
        self.assertEqual((r["tool_use_id"], r["sessione"], r["runtime"]), ("toolu_H1", "sess-hook-1", "claude"))
        self.assertEqual(r["esito"], "ok")
        self.assertTrue(r["url"][0]["url"].startswith("https://api.github.com/user"))
        self.assertEqual((d / f"azioni-{r['ts'][:7]}.jsonl").stat().st_mode & 0o777, 0o600)

    def test_reduced_command_by_default(self):
        d = self.tmp / "state"
        env = env_base(d)
        env.pop("REGISTRO_AZIONI_COMANDO_INTERO", None)
        segreto = "Parola" + "Senza" + "Prefisso" + "77"
        p = run_hook(payload("toolu_R1", inp={
            "command": f"DB_PASS={segreto} psql -c 'select 1' && curl -d {segreto} https://api.example.com/v1?k=1"}),
            env)
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        r = lines(d)[0]
        self.assertEqual(r["bersaglio"], "psql \u2026 && curl \u2026")
        self.assertIs(r["comando"], True)  # ingest reduces a line with this field again (N2)
        self.assertNotIn(segreto, "".join(f.read_text() for f in d.glob("azioni-*.jsonl")))
        self.assertTrue(r["url"][0]["url"].startswith("https://api.example.com/v1"))

    def test_never_fails_never_prints(self):
        d2 = self.tmp / "state2"
        for text in ("not json", "[]", json.dumps({"session_id": "x"}), ""):
            p = run_hook(None, env_base(d2), text=text)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""), text)
        self.assertFalse(list(d2.glob("azioni-*.jsonl")))
        locked = self.tmp / "locked"
        locked.mkdir()
        os.chmod(locked, 0o500)
        try:
            p = run_hook(payload("toolu_RO"), env_base(locked))
            self.assertEqual((p.returncode, p.stdout), (0, ""))
        finally:
            os.chmod(locked, 0o700)
        rel = self.tmp / "cwd"
        rel.mkdir()
        p = subprocess.run([PY, str(HOOK)], input=json.dumps(payload("toolu_REL")), text=True, capture_output=True,
                           env={**env_base("relative-dir"), "REGISTRO_AZIONI_HOOK_SINCRONO": "1"}, cwd=str(rel))
        self.assertEqual(p.returncode, 0)
        self.assertFalse((rel / "relative-dir").exists(), "relative folder was used")

    def test_latency_with_detached_child(self):
        # Measured in pairs, alternating the hook and an empty Python: interpreter start-up
        # depends on machine load, the cost of the hook is the difference. Up to 3 rounds of 11
        # pairs, stopping at the first round within the limits: a hook that is really slow
        # fails every round, a load spike spoils at most one. Under load the check is skipped
        # (with the numbers) instead of failing; the output check below is never skipped.
        d3 = self.tmp / "state3"
        rounds = []
        n_written = 0
        for r in range(3):
            times, empty = [], []
            for i in range(11):
                t0 = time.perf_counter()
                subprocess.run([PY, "-c", "import json,os,signal,sys,time"], input="{}", text=True, capture_output=True)
                empty.append((time.perf_counter() - t0) * 1000)
                t0 = time.perf_counter()
                p = run_hook(payload(f"toolu_T{r}_{i}"), env_base(d3), sync=False)
                times.append((time.perf_counter() - t0) * 1000)
                self.assertEqual((p.returncode, p.stdout), (0, ""))
            n_written += 11
            rounds.append((statistics.median(times), statistics.median(empty)))
            if rounds[-1][0] - rounds[-1][1] < 15 and rounds[-1][0] < 100:
                break
        end = time.time() + 30
        while time.time() < end and len(lines(d3)) < n_written:
            time.sleep(0.05)
        self.assertEqual(len(lines(d3)), n_written, "lines written by the detached child")
        med, med0 = min(rounds, key=lambda m: m[0] - m[1])
        print(f"\nhook latency: median {med:.1f} ms (empty Python {med0:.1f} ms) [N=11 pairs, {len(rounds)} round(s)]")
        if med - med0 >= 15 or med >= 100:
            load = os.getloadavg()[0] / (os.cpu_count() or 1)
            msg = f"hook cost over Python start-up {med - med0:.1f} ms, median {med:.1f} ms (load per core {load:.2f})"
            if load > 0.25:
                self.skipTest("machine busy; latency inconclusive: " + msg)
            self.fail(msg)

    def test_outcomes(self):
        d4 = self.tmp / "state4"
        e4 = env_base(d4)
        run_hook(payload("toolu_F1", hook_event_name="PostToolUseFailure", error="boom", tool_response=None), e4)
        run_hook(payload("toolu_F2", hook_event_name="PostToolUseFailure", error="x", is_interrupt=True,
                         tool_response=None), e4)
        run_hook(payload("toolu_F3", tool_response={"stdout": "", "interrupted": True}), e4)
        run_hook(payload("toolu_F4", tool_response={"exit_code": 2}), e4)
        es = {r["tool_use_id"]: (r["esito"], r["exit_code"]) for r in lines(d4)}
        self.assertEqual(es.get("toolu_F1"), ("errore", None))
        self.assertEqual(es.get("toolu_F2"), ("interrotto", None))
        self.assertEqual(es.get("toolu_F3"), ("interrotto", None))
        self.assertEqual(es.get("toolu_F4"), ("errore", 2))

    def test_agents(self):
        d5 = self.tmp / "state5"
        run_hook(payload("toolu_A1", agent_id="a123", agent_type="verifier"), env_base(d5))
        rollout = self.tmp / ".codex/sessions/2026/12/09/rollout-1.jsonl"
        rollout.parent.mkdir(parents=True)
        rollout.write_text(json.dumps({"type": "session_meta",
                                       "payload": {"id": "c-1", "originator": "orca_desktop"}}) + "\n")
        run_hook(payload("call_A3", transcript_path=str(rollout), turn_id="t1"), env_base(d5, ORCA_PANE_KEY="p1"))
        run_hook(payload("toolu_A4", cwd="/home/user/orca/workspaces/repo/w1"), env_base(d5))
        ag = {r["tool_use_id"]: (r["agente"], r["agente_fonte"], r["runtime"]) for r in lines(d5)}
        self.assertEqual(ag.get("toolu_A1"), ("claude-subagent:verifier", "direct", "claude"))
        self.assertEqual(ag.get("call_A3"), ("orca/codex:orca_desktop", "direct", "codex"))
        self.assertEqual(ag.get("toolu_A4"), ("orca/claude:claude-desktop", "inferred", "claude"))

    def test_missing_pattern_list_writes_nothing(self):
        copy = self.tmp / "copy"
        (copy / "lib").mkdir(parents=True)
        shutil.copy(HOOK, copy / "hook.py")
        for n in ("maschera.py", "bersaglio.py", "destinazione.py"):
            shutil.copy(COLLECTOR / "lib" / n, copy / "lib" / n)  # no secret-patterns.grep
        d6 = self.tmp / "state6"
        p = run_hook(payload("toolu_P1"), env_base(d6), hook_path=copy / "hook.py")
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertFalse(list(d6.glob("azioni-*.jsonl")), "the hook wrote without the pattern list")
        # sanity: with the list present the same copy writes
        shutil.copy(COLLECTOR / "lib" / "secret-patterns.grep", copy / "lib" / "secret-patterns.grep")
        run_hook(payload("toolu_P2"), env_base(d6), hook_path=copy / "hook.py")
        self.assertEqual(len(lines(d6)), 1)

    def test_environment_files(self):
        d7 = self.tmp / "state7"
        envf = "/repo/." + "env"
        run_hook(payload("toolu_E1", tool="Read", inp={"file_path": envf}), env_base(d7))
        body = "SECRET_" + "WITHOUT_NAME" + "=anyValue" + "123"
        run_hook(payload("toolu_E2", inp={"command": f"cat > {envf} <<'EOF'\n{body}\nEOF"}), env_base(d7))
        VAL3 = "other" + "Value" + "456"
        run_hook(payload("toolu_E3", inp={"command": f"printf 'CUSTOM={VAL3}\\n' > {envf} && ls"}), env_base(d7))
        VAL4 = "cont" + "Value" + "789"
        run_hook(payload("toolu_E4", inp={"command": f"printf 'C={VAL4}' > \\\n{envf}"}), env_base(d7))
        run_hook(payload("toolu_E5", inp={"command": f"sed -i 's/A/{VAL4}/' {envf}"}), env_base(d7))
        run_hook(payload("toolu_E6", inp={"command": f"sed -iBAK 's/A/{VAL4}/' {envf}"}), env_base(d7))
        run_hook(payload("toolu_E7", inp={"command": f"perl -piBAK -e 's/A/{VAL4}/' {envf}"}), env_base(d7))
        run_hook(payload("toolu_E8", inp={"command": f"ruby -i.bak -pe '$_=\"{VAL4}\"' {envf}"}), env_base(d7))
        b7 = {r["tool_use_id"]: r["bersaglio"] for r in lines(d7)}
        self.assertIn("<scrittura su file di ambiente>", b7.get("toolu_E3", ""), b7.get("toolu_E3"))
        self.assertNotIn(VAL3, b7.get("toolu_E3", ""))
        for k in ("toolu_E4", "toolu_E5", "toolu_E6", "toolu_E7", "toolu_E8"):
            self.assertEqual(b7.get(k), "<scrittura su file di ambiente>", k)
        self.assertTrue(b7.get("toolu_E1", "").endswith("[file di ambiente: solo il nome]"), b7.get("toolu_E1"))
        self.assertNotIn("anyValue123", "".join(b7.values()))
        self.assertNotIn(VAL4, "".join(b7.values()))

    def test_existing_file_is_tightened_to_0600(self):
        d = self.tmp / "state-perm"
        d.mkdir(mode=0o700)
        run_hook(payload("toolu_M1"), env_base(d))
        f = next(d.glob("azioni-*.jsonl"))
        os.chmod(f, 0o644)
        run_hook(payload("toolu_M2"), env_base(d))
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        self.assertEqual([r["tool_use_id"] for r in lines(d)], ["toolu_M1", "toolu_M2"])

    def test_symlinks_are_refused(self):
        # month file replaced by a symlink: nothing is written through it
        d = self.tmp / "state-link"
        d.mkdir(mode=0o700)
        run_hook(payload("toolu_L0"), env_base(d))
        f = next(d.glob("azioni-*.jsonl"))
        target = self.tmp / "elsewhere.jsonl"
        target.write_text("")
        f.unlink()
        f.symlink_to(target)
        p = run_hook(payload("toolu_L1"), env_base(d))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        self.assertEqual(target.read_text(), "", "the hook wrote through a symlink")
        # directory replaced by a symlink
        real = self.tmp / "real-dir"
        real.mkdir(mode=0o700)
        link = self.tmp / "link-dir"
        link.symlink_to(real)
        p = run_hook(payload("toolu_L2"), env_base(link))
        self.assertEqual(p.returncode, 0)
        self.assertEqual(list(real.iterdir()), [], "the hook wrote through a symlinked directory")

    def test_hard_link_and_open_folders_are_refused(self):
        # fourth Codex pass, finding B: the shared safe-destination helper protects the JSONL too
        d = self.tmp / "state-hl"
        d.mkdir(mode=0o700)
        run_hook(payload("toolu_H0"), env_base(d))
        f = next(d.glob("azioni-*.jsonl"))
        other = self.tmp / "unrelated.json"
        other.write_text('{"a": 1}\n')
        os.chmod(other, 0o644)
        f.unlink()
        os.link(other, f)
        p = run_hook(payload("toolu_H1"), env_base(d))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        self.assertEqual(other.read_text(), '{"a": 1}\n', "the hook wrote into a hard-linked file")
        self.assertEqual(other.stat().st_mode & 0o777, 0o644, "the hook changed the mode of a linked file")
        # a folder open to group/others
        wide = self.tmp / "state-wide"
        wide.mkdir()
        os.chmod(wide, 0o777)
        run_hook(payload("toolu_H2"), env_base(wide))
        self.assertEqual(list(wide.iterdir()), [], "the hook wrote in a 0777 folder")
        # an ancestor open to group/others without the sticky bit
        anc = self.tmp / "anc"
        anc.mkdir()
        (anc / "s").mkdir(mode=0o700)
        os.chmod(anc, 0o777)
        run_hook(payload("toolu_H3"), env_base(anc / "s"))
        self.assertEqual(list((anc / "s").iterdir()), [], "the hook wrote under a 0777 ancestor")
        os.chmod(anc, 0o1777)  # sticky: accepted
        run_hook(payload("toolu_H4"), env_base(anc / "s"))
        self.assertEqual([r["tool_use_id"] for r in lines(anc / "s")], ["toolu_H4"])

    def test_ingest_handoff(self):
        base = self.tmp / "ingest"
        sid = "bbbbbbbb-1111-2222-3333-444444444444"
        transcript = base / "claude/projects/-repo" / f"{sid}.jsonl"
        transcript.parent.mkdir(parents=True)

        def write_transcript(with_solo):
            rr = [
                {"type": "user", "sessionId": sid, "timestamp": "2026-12-09T08:00:00Z", "uuid": "u1",
                 "message": {"role": "user", "content": "open https://example.com/from-hook"}},
                {"type": "assistant", "sessionId": sid, "timestamp": "2026-12-09T08:00:01Z", "uuid": "a1",
                 "cwd": "/repo", "entrypoint": "claude-desktop", "message": {"role": "assistant", "content": [
                     {"type": "tool_use", "id": "toolu_NOTA", "name": "Bash", "input": {"command": "ls"}}]}},
                {"type": "user", "sessionId": sid, "timestamp": "2026-12-09T08:00:02Z", "uuid": "u2",
                 "message": {"role": "user", "content": [
                     {"type": "tool_result", "tool_use_id": "toolu_NOTA", "content": "x"}]}},
            ]
            if with_solo:
                rr.append({"type": "assistant", "sessionId": sid, "timestamp": "2026-12-09T08:00:03Z", "uuid": "a2",
                           "cwd": "/repo", "entrypoint": "claude-desktop",
                           "message": {"role": "assistant", "content": [
                               {"type": "tool_use", "id": "toolu_SOLO", "name": "mcp__Browser__navigate",
                                "input": {"url": "https://example.com/from-hook"}}]}})
                rr.append({"type": "user", "sessionId": sid, "timestamp": "2026-12-09T08:00:04Z", "uuid": "u3",
                           "message": {"role": "user", "content": [
                               {"type": "tool_result", "tool_use_id": "toolu_SOLO",
                                "content": "Navigated to https://example.com/from-hook"}]}})
            transcript.write_text("\n".join(json.dumps(r) for r in rr) + "\n")

        write_transcript(False)
        d8 = base / "hook"
        e8 = env_base(d8, ORCA_APP_VERSION="1.4.0", ORCA_PANE_KEY="pane-8")
        run_hook(payload("toolu_NOTA", session_id=sid, transcript_path=str(transcript)), e8)
        run_hook(payload("toolu_SOLO", tool="mcp__Browser__navigate", inp={"url": "https://example.com/from-hook"},
                         session_id=sid, transcript_path=str(transcript)), e8)
        db = base / "azioni.db"

        def ingest():
            return subprocess.run([sys.executable, str(INGEST), "--db", str(db),
                                   "--claude-dir", str(base / "claude/projects"), "--codex-dir", str(base / "codex"),
                                   "--codex-index", str(base / "none.jsonl"), "--orca-db", str(base / "none.db"),
                                   "--hook-dir", str(d8)], capture_output=True, text=True)

        p = ingest()
        self.assertEqual(p.returncode, 0, p.stderr[-300:])
        self.assertIn("hook: 2 lines read, 1 already known, 1 new", p.stdout)
        self.assertIn("hook only, no transcript: claude 1", p.stdout)
        c = sqlite3.connect(db)
        nota = c.execute("SELECT agente, agente_fonte, orca, fonte_file FROM azioni "
                         "WHERE chiave='claude:toolu_NOTA'").fetchone()
        self.assertTrue(nota[0] == "orca/claude:claude-desktop" and nota[1] == "direct" and "pane-8" in (nota[2] or "")
                        and not nota[3].startswith("hook:"), nota)
        solo = c.execute("SELECT fonte_file, esito FROM azioni WHERE chiave='claude:toolu_SOLO'").fetchone()
        self.assertTrue(solo[0].startswith("hook:") and solo[1] == "ok", solo)
        c.close()
        write_transcript(True)
        time.sleep(0.01)
        p = ingest()
        c = sqlite3.connect(db)
        solo = c.execute("SELECT fonte_file, prov_tipo, agente FROM azioni WHERE chiave='claude:toolu_SOLO'").fetchone()
        self.assertEqual(solo, (str(transcript), "messaggio-utente", "orca/claude:claude-desktop"))
        self.assertEqual(c.execute("SELECT COUNT(*) FROM azioni").fetchone()[0], 2, "duplicates")
        self.assertEqual(c.execute("SELECT COUNT(*) FROM azioni_url WHERE chiave='claude:toolu_SOLO'").fetchone()[0], 1)
        self.assertNotIn("hook only", p.stdout)
        nota = c.execute("SELECT agente, orca FROM azioni WHERE chiave='claude:toolu_NOTA'").fetchone()
        c.close()
        self.assertTrue(nota[0] == "orca/claude:claude-desktop" and "pane-8" in (nota[1] or ""), nota)
        # Codex: a hook line with no matching action does not enter (id not yet observed)
        run_hook(payload("call_UNKNOWN", transcript_path=str(base / ".codex/sessions/r.jsonl"), turn_id="t"), e8)
        p = ingest()
        self.assertIn("1 Codex without a matching action (not inserted)", p.stdout)
        c = sqlite3.connect(db)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM azioni WHERE runtime='codex'").fetchone()[0], 0)
        c.close()

    def test_long_commands_stay_bounded(self):
        # a 100,000-character command with many names after a quoted value writes its line in time
        d9 = self.tmp / "state9"
        t0 = time.time()
        p = run_hook(payload("toolu_LONG", inp={"command": "echo ' --token=a'" + "--token=" * 12500}), env_base(d9))
        self.assertEqual((p.returncode, len(lines(d9))), (0, 1))
        self.assertLess(time.time() - t0, 10)
        forms = ['"' + ("KEY=$a." * 14300)[:99998] + '"', ("KEY=$a." * 14300)[:100000],
                 "'" + ("KEY=" + "<mascherato>" + ".") * 5900 + "'", ("--token=$a" * 10000)[:100000]]
        for i, long_cmd in enumerate(forms):
            d10 = self.tmp / f"state10-{i}"
            t0 = time.time()
            p = run_hook(payload(f"toolu_T2_{i}", inp={"command": long_cmd}), env_base(d10))
            self.assertEqual((p.returncode, len(lines(d10))), (0, 1), f"form {i}")
            self.assertLess(time.time() - t0, 10, f"form {i}")

    def test_non_utf8_stdin_any_locale(self):
        for loc in ("en_US.UTF-8", "it_IT.UTF-8", "C.UTF-8", "C"):
            d11 = self.tmp / f"state11-{loc}"
            raw = json.dumps(payload(f"toolu_Q5_{loc}", inp={"command": "echo QQ"})).encode().replace(b"QQ", b"a\xff")
            p = subprocess.run([PY, str(HOOK)], input=raw, capture_output=True,
                               env={**env_base(d11), "REGISTRO_AZIONI_HOOK_SINCRONO": "1", "LANG": loc, "LC_ALL": loc})
            self.assertEqual((p.returncode, len(lines(d11))), (0, 1), loc)

    def test_large_multibyte_payload(self):
        d12 = self.tmp / "state12"
        big = payload("toolu_R9_1", tool_response={"stdout": "é" * 2_100_000, "interrupted": False})
        raw = json.dumps(big, ensure_ascii=False).encode()
        p = subprocess.run([PY, str(HOOK)], input=raw, capture_output=True,
                           env={**env_base(d12), "REGISTRO_AZIONI_HOOK_SINCRONO": "1"})
        self.assertGreater(len(raw), 4_000_000)
        self.assertEqual((p.returncode, len(lines(d12))), (0, 1))


if __name__ == "__main__":
    unittest.main()
