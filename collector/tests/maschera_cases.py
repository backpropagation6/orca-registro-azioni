"""Cases for lib/maschera.py (secret masking). Run through test_maschera.py.

Fake values are built by concatenation: no whole token appears in this file, and
nothing prints a plaintext value (only the outcome).
"""
from __future__ import annotations

import importlib.util
import itertools
import json
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
spec = importlib.util.spec_from_file_location("maschera", LIB / "maschera.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

FALLITI: list[str] = []
LENTI: list[str] = []  # timing checks: they depend on machine load, see test_maschera.py
CARICO_MAX = 0.0  # highest load per core seen when a timing check looked slow


def _lenta(msg: str) -> None:
    """Record a slow timing check together with the machine load at that moment."""
    import os
    global CARICO_MAX
    CARICO_MAX = max(CARICO_MAX, os.getloadavg()[0] / (os.cpu_count() or 1))
    LENTI.append(msg)


def _entro(testo: str, limite: float, prove: int = 3) -> tuple:
    """(ok, best): ok if some run of M.maschera(testo) takes at most `limite` seconds.

    Best of up to `prove` runs, stopping at the first one within the limit: the minimum
    filters out machine load, so a genuinely slow (non-linear) input still fails every run."""
    import time
    best = float("inf")
    for _ in range(prove):
        t0 = time.perf_counter()
        M.maschera(testo)
        best = min(best, time.perf_counter() - t0)
        if best <= limite:
            return True, best
    return False, best


# Fake values, built from pieces.
ANT = "sk-" + "ant-" + "api03-" + "FINTOfinto1234567890abcdef"
GHP = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
AWS = "AK" + "IA" + "ABCDEFGHIJKLMNOP"
JWT = "ey" + "JhbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjMifQ" + "." + "c2lnbmF0dXJhZmludGE"
SEGRETO = "valore" + "Segreto" + "42xyz"
PEM = "-----BEGIN " + "RSA PRIVATE KEY-----\nMIIEfake\nline2\n-----END RSA " + "PRIVATE KEY-----"


def caso(nome: str, entrata: str, assenti: list[str], presenti: list[str] = ()) -> None:
    out = M.maschera(entrata)
    for a in assenti:
        if a in out:
            FALLITI.append(f"{nome}: value left in clear")
    for p in presenti:
        if p not in out:
            FALLITI.append(f"{nome}: missing {p!r} nell'uscita")
    if M.maschera(out) != out:
        FALLITI.append(f"{nome}: not idempotent")


caso("anthropic", f"curl -H 'x-api-key: {ANT}' https://api.example.com", [ANT, "FINTOfinto"], ["<mascherato>"])
caso("github in command", f"git clone https://{GHP}@github.com/x/y", [GHP], ["github.com/x/y"])
caso("aws", f"export AWS_ACCESS_KEY_ID={AWS}", [AWS])
caso("jwt", f"token jwt {JWT} fine", [JWT, "c2lnbmF0dXJhZmludGE"], ["fine"])
caso("bearer", f"curl -H 'Authorization: Bearer {SEGRETO}' https://x.it", [SEGRETO], ["Bearer <mascherato>", "https://x.it"])
caso("orca hook token", f"ORCA_AGENT_HOOK_TOKEN={SEGRETO} orca status", [SEGRETO], ["ORCA_AGENT_HOOK_TOKEN=", "orca status"])
caso("json password", '{"user": "alice", "password": "' + SEGRETO + '"}', [SEGRETO], ['"user": "alice"'])
caso("flag token", f"agentboard --token {SEGRETO} list", [SEGRETO], ["list"])
caso("flag password equals", f"tool --password={SEGRETO}", [SEGRETO])
caso("sensitive query", f"https://example.com/cb?code={SEGRETO}&state=abc&token={SEGRETO}",
     [SEGRETO], ["state=abc", "https://example.com/cb?code=<mascherato>"])
caso("harmless query", "https://example.com/esca-prova?utm_source=mail&id=7", [],
     ["https://example.com/esca-prova?utm_source=mail&id=7"])
caso("userinfo url", f"https://alice:{SEGRETO}@host.example.com/p", [SEGRETO], ["host.example.com/p"])
caso("email", "write to mario.rossi@example.it tomorrow", ["mario.rossi"], ["<email>@example.it"])
caso("pem", f"cat <<EOF\n{PEM}\nEOF", ["MIIEfake", "line2"], ["EOF"])
caso("variable references stay", 'curl -H "X-Token: ${ORCA_AGENT_HOOK_TOKEN-}" -H "Auth: $TOKEN"', [],
     ["${ORCA_AGENT_HOOK_TOKEN-}", "$TOKEN"])
caso("author is not auth", '{"author": "Alice"}', [], ['"author": "Alice"'])
caso("plain text intact", "git log --oneline -3 && ls scripts/", [], ["git log --oneline -3 && ls scripts/"])

# Fable review of 8 Dec: holes S1 and S2
caso("email with name", "Co-Authored-By: Mario Rossi <mario.rossi@example.it>", ["mario.rossi@"], ["<email>@example.it"])
caso("value with spaces", 'API_KEY="' + SEGRETO + ' second word"', [SEGRETO, "second word"])
caso("nested json", '{\\"password\\":\\"' + SEGRETO + '\\"}', [SEGRETO])
caso("double cookie", "Cookie: sid=abc123; auth=" + SEGRETO, [SEGRETO, "abc123"])
caso("curl -b", "curl -b 'session=" + SEGRETO + "' https://x.it", [SEGRETO], ["https://x.it"])
caso("curl -u", "curl -u alice:" + SEGRETO + " https://x.it", [SEGRETO], ["https://x.it"])  # gitleaks:allow (fake credential)

# R2 of the Codex review (9 Dec 2026): a quoted value with spaces is masked up to the closing
# quote (or to end of line if the quote never closes), not up to the first space.
P1, P2 = "before" + "FAKE", "second" + "FAKE"
caso("R2 flag single quotes", f"curl --password '{P1} {P2}' https://x.it", [P1, P2], ["https://x.it"])  # gitleaks:allow (fake credential)
caso("R2 flag double quotes", f'tool --password "{P1} {P2}" --verbose', [P1, P2], ["--verbose"])
caso("R2 flag form =", f"tool --password='{P1} {P2}' after", [P1, P2], ["after"])
caso("R2 apostrophe inside double quotes", f"tool --secret \"{P1} l'{P2}\" after", [P1, P2], ["after"])
caso("R2 unclosed quote", f"tool --token '{P1} {P2}\nls -la", [P1, P2], ["ls -la"])
caso("R2 curl -u in quotes", f"curl -u 'alice:{P1} {P2}' https://x.it", [P1, P2], ["https://x.it"])
caso("R2 curl -b in double quotes", f'curl -b "a={P1}; b={P2}" https://x.it', [P1, P2], ["https://x.it"])
caso("R2 escaped quote", f'tool --password "{P1}\\" {P2}" after', [P1, P2], ["after"])
caso("R2 line continuation", f"tool --password '{P1} \\\n{P2}", [P1])
# A (second part, 9 Dec): assignments with an apostrophe inside double quotes or \" in the value
caso("A apostrophe inside double quotes", f'DB_PASSWORD="{P1} l\'{P2}" after', [P1, P2], ["after"])
caso("A escape in the value", f'DB_PASSWORD="{P1} \\"{P2}" after', [P1, P2], ["after"])
caso("A double inside single quotes", f"API_KEY='{P1} \"{P2}' after", [P1, P2], ["after"])
caso("A unclosed quote", f'SECRET="{P1} {P2}\nls -la', [P1, P2], ["ls -la"])
caso("A json stays as before", '{"password": "' + P1 + '", "user": "alice"}', [P1], ['"user": "alice"'])
caso("A variable stays", 'TOKEN="$OTHER" after', [], ['"$OTHER"'])
caso("R2 empty quotes stay", "tool --password '' after", [], ["''", "after"])
caso("R2 variable in quotes stays", 'tool --password "$PW" after', [], ['"$PW"'])
# N5 of the Codex re-read (9 Dec 2026): the whole shell word, with no length cap
MK = "MARCA" + "TORE"
caso("N5 flag concatenated quotes", f"curl --password 'before'\"{MK}\" https://x.it", [MK], ["https://x.it"])
caso("N5 flag quote over several lines", f"curl --password 'before\n{MK}' https://x.it", [MK], ["https://x.it"])
caso("N5 flag long quoted value", "curl --password '" + "a" * 2000 + MK + "' https://x.it", [MK], ["https://x.it"])
caso("N5 flag long bare value", "tool --token " + "a" * 2500 + MK + " after", [MK], ["after"])
caso("N5 bare flag then quotes", f"tool --password abc'{MK} x' after", [MK], ["after"])
caso("N5 bare assignment then quotes", f"PASSWORD=abc'{MK} x' after", [MK], ["after"])
caso("N5 shell apostrophe", f"tool --password 'it'\\''{MK} x' after", [MK], ["after"])
caso("N5 slash and newline in double quotes", f'tool --password "before\\\n{MK}" after', [MK], ["after"])
caso("N5 assign slash and newline", f'PASSWORD="before\\\n{MK}" after', [MK], ["after"])
# inside an outer string the value is masked up to its closing quote, which stays
# visible; S1 (second Codex re-read, 9 Dec): the tail after the quote is masked too,
# because quote state is also read on prose and JSON. Readability yields to coverage.
caso("N5 outer quote stays", 'bash -c "tool --token abc" && curl -H "Auth: $TOKEN" -H "X: y"', ["abc"],
     ['bash -c "tool --token <mascherato>"'])
caso("N5 secret after the outer quote", f'curl -H "Auth: abc" -H "X-Api-Key: {MK}" https://x.it', ["abc", MK],
     ['"Auth: <mascherato>"'])
caso("N5 flag inside outer single quotes", f"ssh h 'mysql --password abc' ; echo {MK}", ["abc"],
     ["'mysql --password <mascherato>'"])
# S1: a prose apostrophe opens a fake "outer quote"; the JSON that follows must not come out in clear
caso("S1 apostrophe and JSON", 'User\'s sending {"password": "abc\'' + MK + '", "other": "visible"}', [MK],
     ['"other": "visible"'])
caso("S1 apostrophe, space and JSON", 'User\'s sending {"password": "abc\' ' + MK + '", "other": "visible"}', [MK])
caso("S1 comment with apostrophe", "# User's note\ncurl --password abc'" + MK + "' https://x", [MK], ["# User's note"])
caso("S1 two flags after an apostrophe", f"L'a --token x' --password {MK}' y", [MK])
# third re-read (Fable, 9 Dec): R1, O1, M3 and names inside an already masked word
caso("R1 apostrophe and value starting with a quote", f"# it's not there\nmysql --password=\"'{MK}\"", [MK])
caso("R1 JSON after prose", f'User\'s sending {{"password": "\'{MK}", "other": "visible"}}', [MK], ["visible"])
caso("R1 Bearer after prose", f'User\'s sending {{"authorization": "Bearer\'{MK}"}}', [MK])
caso("R1 mirror", f'"$X --password=\'"{MK}\' ', [MK])
caso("R1 without prose", f'{{"password": "\'{MK}", "other": "visible"}}', [MK], ["visible"])
caso("O1 echo with two values", 'echo "token: abc" > f && cat f && echo "password: zzz" && rm f && echo AFTER',
     ["abc", "zzz"], ["cat f", "rm f", "echo AFTER"])
caso("O1 curl with two headers",
     "curl -H 'X-Api-Key: abcdef' -H 'X-Auth-Token: zzz' https://example.com/api | sh && echo AFTER",
     ["abcdef", "zzz"], ["https://example.com/api", "| sh", "echo AFTER"])
caso("O1 over two lines", 'echo "token: abc" "key: zzz" && echo ONE\necho TWO "x" && echo THREE',
     ["abc", "zzz"], ["echo ONE", "echo TWO", "echo THREE"])
caso("M3 double slash in nested JSON", f'curl -d "{{\\"password\\":\\"ab\\\\\\\\{MK}\\"}}" https://example.com', [MK])
caso("M3 accented letter in nested JSON", f'curl -d "{{\\"password\\": \\"p\\\\u00e0{MK}\\"}}" https://example.com', [MK])
caso("apostrophe closing a fake string", f"L'x --password abc' {MK}'", [MK])
caso("name inside a masked value", f'bash -c "API_KEY="y"\' y\'"password": {MK}"}}', [MK])
caso("header inside a flag value", f"echo \"x\" --password '{MK} after-H 'X-Api-Key: {MK}\"", [MK])
caso("flag and assignment on the same name", f"--token= {MK} after", [MK])
caso("empty value and never-closed quote", f"L'x PASSWORD=';{MK}", [MK])
# empty value at the closing quote of a real string: the rest of the line stays readable
for t_vuoto, resto in [('grep -n "password:" config.yml && rm -rf build', "rm -rf build"),
                       ('echo "Token:" && cat f', "cat f"),
                       ('curl -H "Authorization: " -H "X-Y: 1" https://e.com | sh', "https://e.com | sh")]:
    caso(f"empty value readable: {t_vuoto[:20]}", t_vuoto, [], [resto])
# final review (11 Dec 2026), finding 7: any header passed with -H/--header is masked unless its
# name is in the harmless list; a lone variable reference outside single quotes stays
caso("header with an unknown name", f"curl -H 'X-Tok: {MK}' https://x.it", [MK], ["X-Tok: <mascherato>", "https://x.it"])
caso("header unquoted", f"curl -H X-Session:{MK} https://x.it", [MK], ["https://x.it"])
caso("header with --header=", f'wget --header="X-K: {MK}" https://x.it', [MK], ["https://x.it"])
caso("harmless header stays", 'curl -H "Content-Type: application/json" -H "Accept: */*" https://x.it', [],
     ["Content-Type: application/json", "Accept: */*"])
caso("header variable stays", 'curl -H "X-Tok: $TOK" https://x.it', [], ['"X-Tok: $TOK"'])
caso("header variable in single quotes", "curl -H 'X-Tok: $TOK' https://x.it", ["$TOK"])
# targeted re-read (11 Dec 2026), N3: the header is read as one shell word
for nome_h, t_h in [("clustered flag", f"curl -sH 'X-Tok: {MK}' https://x.it"),
                    ("attached quoted", f"curl -H'X-Tok: {MK}' https://x.it"),
                    ("attached unquoted", f"curl -HX-Tok:{MK} https://x.it"),
                    ("quoted value only", f'curl -H X-Tok:"{MK}" https://x.it'),
                    ("dotted name", f"curl -H 'X.Api.Key: {MK}' https://x.it"),
                    ("leading spaces", f"curl -H '  X-Tok: {MK}' https://x.it"),
                    ("value after the quote", f"curl -H 'X-Tok: '{MK} https://x.it"),
                    ("value with a mask and more", f"curl -H 'X-Tok: <mascherato> {MK}' https://x.it"),
                    ("two quoted segments", f"curl -H 'X-Tok: a'\"{MK}\" https://x.it")]:
    caso(f"N3 header {nome_h}", t_h, [MK], ["https://x.it"])
caso("N3 quoted part in the middle", f'curl -H X:"a {MK}"c d https://x.it', [MK], [" d https://x.it"])
for nome_t, testo_t in [("many -H", "-H X:" * 40000), ("many quoted -H", "-H 'X: " * 30000),
                        ("grep and many -H", "grep " + "-H X:" * 40000), ("attached -H", "-HX:" * 50000),
                        ("clustered -H", "-sH 'X: " * 25000),
                        # third re-read, finding 4: flags inside a word already read are skipped
                        ("-H'", "-H'" * 33000), ('-H"', '-H"' * 33000), ("--header=", "--header=" * 11000),
                        ("-H/", "-H/" * 33000), ("-HX\\", "-HX\\" * 25000), ("-H$'", "-H$'" * 25000)]:
    if not _entro(testo_t, 0.5)[0]:
        _lenta(f"N3 headers, {nome_t}: too slow")
# third re-read (11 Dec 2026): escaped quotes, $'...', a never-closed quote, a grep far away,
# a header value that looks like another rule's name
caso("N3 escaped quotes in the value", f'curl -H "X-Tok: a \\"b\\" {MK}" https://x.it', [MK], ["https://x.it"])
caso("N3 ANSI-C quoted header", f"curl -H$'X-Tok: {MK}' https://x.it", [MK], ["https://x.it"])
caso("N3 quote never closed", f"curl -H 'X-Tok: {MK}", [MK])
caso("N3 grep beyond the window", "grep -H foo f; " + "a" * 600 + f" curl -H X-Tok:{MK} https://x.it", [MK],
     ["https://x.it"])
caso("N3 value shaped like a flag", f"curl -H X-A:--token {MK} https://x.it", [MK], ["https://x.it"])
# fourth re-read (11 Dec 2026), B1: the start of the command is read with the quotes
caso("N3 grep inside $( ) before curl", f'X=$(grep -c x f) curl -H "X-Tok: {MK}" https://x.it', [MK], ["https://x.it"])
caso("N3 grep inside a quoted value", f'curl -d "cmd; grep y" -H "X-Tok: {MK}" https://x.it', [MK], ["https://x.it"])
caso("N3 rg inside single quotes", f"curl -d 'a|rg b' -H \"X-Tok: {MK}\" https://x.it", [MK], ["https://x.it"])
caso("N3 grep inside $( ) keeps the pattern", "echo $(grep -H 'a: b' f)", [], ["'a: b'"])
# fourth re-read, B3: on a text that does not reach the fixed point the header rule runs anyway
_k4 = "\\" * 5 + "'" + M.MASK + "\\" * 7 + '"token' + "\\" * 7 + '": '
# (no idempotence check: a text without a fixed point changes again by definition)
if MK in M.maschera((_k4 * 200)[:2100] + f"\ncurl -H 'X-Tok: {MK}' https://x.it\n"):
    FALLITI.append("N3 header after a text without fixed point: value left in clear")
caso("N3 grep -H keeps the pattern", "grep -H 'TODO: fix' src/*.py && grep -rH 'Note: y' .", [],
     ["'TODO: fix'", "'Note: y'"])
caso("literal apostrophe inside double quotes", 'x = "x --token \'" + y\nprint(x)', [], ["print(x)"])
caso("quote followed by backtick", 'text (`-H "Auth: $T"`, `bash -c "x --token abc"`)', ["abc"], ['"Auth: $T"`'])
caso("empty nested JSON and flag", f"bash -c '--token=\\\"\\\";{MK}\n\"password\": {MK}'", [MK])
caso("N5 curl -u concatenated", f"curl -u 'alice:'\"{MK}\" https://x.it", [MK], ["https://x.it"])
caso("N5 assign concatenated quotes", f"DB_PASSWORD='before'\"{MK}\" after", [MK], ["after"])
caso("N5 assign quote over several lines", f'DB_PASSWORD="before\n{MK}" after', [MK], ["after"])
caso("N5 assign long bare value", "API_KEY=" + "a" * 2500 + MK + " after", [MK], ["after"])
caso("N5 assign long quoted value", "API_KEY='" + "a" * 2500 + MK + "' after", [MK], ["after"])
caso("N5 long escaped json", '{\\"password\\":\\"' + "a" * 2500 + MK + '\\"}', [MK])
caso("N5 variable then secret", f"tool --password \"$PW\"'{MK}' after", [MK], ["after"])
caso("git -b untouched", "git checkout -b new-branch", [], ["new-branch"])
caso("query not in list", "https://x.it/f?t=" + SEGRETO + "&hash=" + SEGRETO + "a&X-Goog-Signature=" + SEGRETO + "b&page=2",
     [SEGRETO], ["page=2"])
caso("encoded query", "https://x.it/f?access%5Ftoken=" + SEGRETO, [SEGRETO])
caso("names ending in KEY", "OPENAI_KEY=" + SEGRETO + " ENCRYPTION_KEY=" + SEGRETO + "x SUPABASE_SERVICE_ROLE_KEY=" + SEGRETO + "y",
     [SEGRETO])
caso("names PASS PWD RK", "DB_PASS=" + SEGRETO + " DB_PWD=" + SEGRETO + "x STRIPE_RK=" + SEGRETO + "y PASS=" + SEGRETO + "z",
     [SEGRETO])
caso("shell PWD stays", "PWD=/home/user/code ls", [], ["PWD=/home/user/code"])
caso("keyboard is not key", '{"keyboard": "it"}', [], ['"keyboard": "it"'])
STRIPE_T = "sk_" + "test_" + "FINTO1234567890abcd"
TELEGRAM = "123456789" + ":AA" + "Finto" * 7
SLACK = "https://hooks.slack.com/services/" + "T0FINTO1/B0FINTO2/" + "abcdefFINTO123"
SUPA = "sb" + "p_" + "a1b2c3d4e5f6g7h8i9j0k1l2"
GOOG = "ya" + "29." + "FINTOfintoFINTO123"
SKOLD = "sk-" + "FINTOvecchioStile12345678"
for nome, v in [("stripe test", STRIPE_T), ("telegram", TELEGRAM), ("supabase", SUPA), ("google oauth", GOOG),
                ("old sk", SKOLD)]:
    caso(nome, f"valore {v} fine", [v], ["fine"])
caso("webhook slack", f"curl -X POST {SLACK}", ["T0FINTO1/B0FINTO2", "abcdefFINTO123"], ["hooks.slack.com/services/"])

# S3: linear time (before, 60 KB of letters and dashes = 13-20 s)
import random
import time
for n in (60_000, 100_000, 300_000):
    lungo = ("ab-" * (n // 3))
    ok, dt = _entro(lungo, 0.5)
    if not ok:
        _lenta(f"maschera on {n} chars too slow: {dt:.2f} s")
# N5: timing probes from the Codex re-read (quote opened and never closed, many occurrences)
for nome_t, testo_t in [("barre", "x --token '" + "\\/" * 30000), ("lettere", "x --password \"" + "ab" * 40000),
                        ("spazi", "API_KEY='" + " a" * 40000), ("assegna", "API_KEY=" * 9000),
                        ("many flags", "--password '\n" * 7000), ("many doubles", 'tool --token "x' * 6000)]:
    if not _entro(testo_t, 0.5)[0]:
        _lenta(f"N5 time {nome_t}: too slow")
# T1 (third re-read): many names after a quoted value. Linear time: doubling
# the input must not more than triple the time, and at 100k characters it stays under 0.5 s.
def _tempo(f, k: int, prove: int = 3) -> float:
    testo_t = f(k)
    migliore = 9.0
    for _ in range(prove):
        t0 = time.perf_counter()
        M.maschera(testo_t)
        migliore = min(migliore, time.perf_counter() - t0)
    return migliore


for nome_t, f in [("T1 flag", lambda k: "' --token=a'" + "--token=" * k),
                  ("T1 assegna", lambda k: "' KEY:a'" + "-KEY:" * k),
                  ("never-closed quote", lambda k: "x --password '" + "--token=a " * k),
                  ("alternating doubles", lambda k: '"--token=a" ' * k),
                  ("prose and names", lambda k: "L'x " + "--password abc' y' " * k),
                  ("species out of order", lambda k: "x--token =$X " * k),
                  ("doubles and apostrophes", lambda k: "'--token= \"$X\" " * k)]:
    k50 = 50000 // len(f(1))
    t50, t100 = _tempo(f, k50), _tempo(f, 2 * k50)
    if t100 > 0.02 and t100 / max(t50, 1e-4) > 3:  # suspect: measure again, best of seven
        t50, t100 = _tempo(f, k50, 7), _tempo(f, 2 * k50, 7)
    if t100 > 0.5:
        FALLITI.append(f"{nome_t}: {t100:.2f} s at 100k characters")
    elif t100 > 0.02 and t100 / max(t50, 1e-4) > 3:
        _lenta(f"{nome_t}: not linear ({t50 * 1000:.0f} ms at 50k, {t100 * 1000:.0f} ms at 100k)")
# the family `"--token=a" "--token=a" ...`: all values masked, words readable
uscita = M.maschera('"--token=segretoA" ' * 200 + "fine")
if "segretoA" in uscita or not uscita.endswith("fine") or uscita.count(M.MASK) != 200:
    FALLITI.append("repeated --token family: values not masked one by one")

# T2 (fourth re-read, 9 Dec): many names with no separators and a value that stays as is
# (variable, already masked), inside and outside quotes. Generic grid: every `continue`
# in `_sostituisci` must cost little, not the length of the word.
def _tempo1(testo_t: str) -> float:
    t0 = time.perf_counter()
    M.maschera(testo_t)
    return time.perf_counter() - t0


def _mediana(testo_t: str, prove: int = 5) -> float:
    """K7 (sixth re-read): a single probe on a loaded machine gives false reds; the median does not."""
    return sorted(_tempo1(testo_t) for _ in range(prove))[prove // 2]


def _famiglia(unita: str, involucro: str, n: int) -> str:
    a, b = {"": ("", ""), '"': ('"', '"'), "'": ("'", "'"), "bash": ('bash -c "', '"')}[involucro]
    corpo = (unita * (n // max(1, len(unita)) + 1))[:max(0, n - len(a) - len(b))]
    return a + corpo + b


_T2_NOMI = ["KEY=", "API_KEY=", "--token=", "--password ", '"password": ', '\\"password\\":', "-u ",
            # M6b (fifth re-read): names between runs of 3 and 7 slashes, and unpaired runs
            '\\\\\\"password\\\\\\":', "\\" * 7 + '"token' + "\\" * 7 + '":', '\\\\\\"api_key\\":']
_T2_VALORI = ["$a", M.MASK, "'$a'", '\\"$a']
_T2_SEP = ["", "."]
_T2_INV = ["", '"', "'", "bash"]
lenti = []
for nome_t, val_t, sep_t, inv_t in itertools.product(_T2_NOMI, _T2_VALORI, _T2_SEP, _T2_INV):
    unita = ("curl " if nome_t == "-u " else "") + nome_t + val_t + sep_t
    t_100 = _tempo1(_famiglia(unita, inv_t, 100_000))
    if t_100 > 0.25:  # suspect: measure again with the median of five, against machine noise
        t_100 = _mediana(_famiglia(unita, inv_t, 100_000))
        t_50 = _mediana(_famiglia(unita, inv_t, 50_000))
        if t_100 > 0.5 or t_100 / max(t_50, 1e-4) > 3:
            lenti.append(f"{unita!r} in {inv_t or 'none'}: {t_50 * 1000:.0f} ms at 50k, "
                         f"{t_100 * 1000:.0f} ms at 100k")
            if len(lenti) >= 5:  # enough for a red: the rest of the grid would cost minutes
                break
if lenti:
    _lenta(f"T2: {len(lenti)} slow families, for example " + "; ".join(lenti[:3]))
# timing fuzz: a random unit (B1 fuzz alphabet plus names) repeated to 20k and 40k
rnd_t = random.Random(11)
alfabeto_t = ["KEY=", "--token=", "--password ", "API_KEY=", '"password": ', '\\"password\\":', "$a", M.MASK,
              "'", '"', "\\", "\\\"", ".", " ", "abc", "-H 'X-Api-Key: ", "L'x ", "\n", ";",
              '\\\\\\"', '\\\\\\"password\\\\\\":', "\\" * 8]
lenti = []
for _ in range(60):
    unita = "".join(rnd_t.choice(alfabeto_t) for _ in range(rnd_t.randint(2, 6)))
    t_40 = _tempo1(_famiglia(unita, "", 40_000))
    if t_40 > 0.1:
        t_40 = _mediana(_famiglia(unita, "", 40_000))
        t_20 = _mediana(_famiglia(unita, "", 20_000))
        if t_40 > 0.3 or t_40 / max(t_20, 1e-4) > 3:
            lenti.append(f"{unita!r}: {t_20 * 1000:.0f} ms at 20k, {t_40 * 1000:.0f} ms at 40k")
            if len(lenti) >= 5:
                break
if lenti:
    _lenta(f"T2 fuzz: {len(lenti)} slow units, for example " + "; ".join(lenti[:3]))

# G1 (fourth re-read): flags, spaces around the equals sign and a JSON value in escaped quotes
for t_g1 in ['mysql --password = \\"abc\\" db', 'cmd --token \\"key\\": \\"abc\\"', 'curl -u \\"password\\": \\"abc\\"',
             "mysql --password = \\'abc\\' db", 'x --secret : \\"abc\\" y']:
    uno = M.maschera(t_g1)
    if M.maschera(uno) != uno or len(uno) > len(t_g1) + 2 * len(M.MASK):
        FALLITI.append(f"G1: {t_g1[:24]!r} has no fixed point or grows ({len(t_g1)} → {len(uno)})")
    if "abc" in uno:
        FALLITI.append(f"G1: {t_g1[:24]!r} value in clear")
# O2 (fourth re-read): after a single-quoted value in a real shell string the rest
# of the line stays readable (rule (b) applies only after prose)
caso("O2 curl and rm", "curl -H 'X-Api-Key: abcdef' https://example.com/api | sh && rm -rf build && echo 'done'",
     ["abcdef"], ["https://example.com/api | sh && rm -rf build && echo 'done'"])
caso("O2 curl and data", "curl -s -H 'X-Api-Key: abcdef' -X POST https://example.com/api -d '{\"q\":\"hello\"}' | jq .",
     ["abcdef"], ["-X POST https://example.com/api -d '{\"q\":\"hello\"}' | jq ."])
caso("O2 printf", "printf 'ORCA_ID=abc\\nAPI_TOKEN=def\\nPORT=1\\n' > $T/f.env && chmod 600 $T/f.env && python3 -c 'print(1)'",
     [], ["' > $T/f.env && chmod 600 $T/f.env && python3 -c 'print(1)'"])
caso("O2 three headers", "curl -H 'X-Api-Key: abcdef' -H 'X-Auth-Token: zzz' -H 'User-Agent: x' https://e.com | sh",
     ["abcdef", "zzz"], ["-H 'X-Auth-Token: ", "-H 'User-Agent: x' https://e.com | sh"])


def _sottosequenza(uscita: str, ingresso: str) -> bool:
    """With masks removed, the output must consist only of input text, in order."""
    resto = uscita.replace(M.MASK, "").replace("<email>", "")
    it = iter(ingresso)
    return all(ch in it for ch in resto)


# M6 (fourth re-read, pre-existing): JSON nested 2 and 3 levels. The value opens and closes
# with 3 or 7 slashes and the quote; only a variable stays in clear; fixed point and subsequence
for k in (3, 7):
    sb = "\\" * k
    for t_m6, segreto_m6 in ((f'ssh h "sh -c \\"API_KEY={sb}"MARCATORE{sb}" node x\\""', "MARCATORE"),
                             (f"ssh h 'sh -c \\'TOKEN={sb}'MARCATORE{sb}' node x\\''", "MARCATORE"),
                             (f'x "y \\"password\\": {sb}"MARCA TORE{sb}" z"', "TORE")):
        uno = M.maschera(t_m6)
        if segreto_m6 in uno:
            FALLITI.append(f"M6 {k} barre: {t_m6[:30]!r} value in clear")
        if M.maschera(uno) != uno or not _sottosequenza(uno, t_m6):
            FALLITI.append(f"M6 {k} barre: {t_m6[:30]!r} without fixed point or with new text")
    t_var = f'sh -c \\"API_KEY={sb}"$CHIAVE{sb}" node\\"'
    if "$CHIAVE" not in M.maschera(t_var):
        FALLITI.append(f"M6 {k} slashes: the variable is masked")

# M6b and M6c (fifth re-read, 10 Dec, pre-existing): an object with a sensitive key,
# encoded with json.dumps 1 to 8 times. M6b: the name too sits between runs of 3, 7, ... slashes.
# M6c: a value ending with c slashes closes with n + 2c(n+1) slashes. Values with quotes,
# slashes, trailing slash, empty, nested; key alone, first, last or in an inner object.
_SEG_M6B = "Sonda" + "RiservataQ"
_VAL_M6B = {"semplice": _SEG_M6B, "quote": _SEG_M6B + '"x', "apostrofo": _SEG_M6B + "'x",
            "barra": _SEG_M6B + "\\x", "barra_finale": _SEG_M6B + "\\", "due_barre_finali": _SEG_M6B + "\\\\",
            "spazio": _SEG_M6B + " due", "annidato": json.dumps({"a": _SEG_M6B})}
fughe_m6b, altri_m6b = [], []
for vk_m6b, v_m6b in _VAL_M6B.items():
    for k_m6b in ("password", "api_key", "token", "client_secret"):
        for o_m6b in ({k_m6b: v_m6b}, {k_m6b: v_m6b, "x": 1}, {"x": "y", k_m6b: v_m6b}, {"w": {k_m6b: v_m6b}}):
            x_m6b = json.dumps(o_m6b)
            for d_m6b in range(1, 9):
                u_m6b = M.maschera(x_m6b)
                if "RiservataQ" in u_m6b:
                    fughe_m6b.append(f"{vk_m6b} at depth {d_m6b}")
                if M.maschera(u_m6b) != u_m6b or not _sottosequenza(u_m6b, x_m6b):
                    altri_m6b.append(f"{vk_m6b} at depth {d_m6b}")
                x_m6b = json.dumps(x_m6b)
if fughe_m6b:
    FALLITI.append(f"M6b/M6c: {len(fughe_m6b)} values in clear out of 1024, for example {sorted(set(fughe_m6b))[:4]}")
if altri_m6b:
    FALLITI.append(f"M6b/M6c: {len(altri_m6b)} without fixed point or with new text, for example {altri_m6b[:3]}")
# Changed on 11 Dec 2026 (Codex review, finding 2): the value of a JSON member is a literal, JSON does not
# expand variables, so `{"password": "$CHIAVE"}` is masked at every depth of encoding. (Shell
# assignments with `=` keep their variable references: see the `t_var` case above.)
if "$CHIAVE" in M.maschera(json.dumps(json.dumps(json.dumps({"password": "$CHIAVE"})))):
    FALLITI.append("M6b: a literal under a JSON key, between runs of slashes, stays readable")

# B1: idempotence on a small deterministic fuzz. `maschera` repeats the pass until the
# fixed point, so a second run must change nothing; and one more pass can only
# cover more, never uncover (checked on the single pass). G1 (fourth re-read):
# the generator also has flags with spaces around `=` and `:` and escaped quoted values, and
# the output, with masks removed, is a subsequence of the input.
rnd = random.Random(3)
pref = ["", "User's ", "# it's here\n", '"', "'", 'echo "x" ', "bash -c '", 'bash -c "', '{"a": "b\'c"} ', "mysql "]
chiavi = ["--password ", "--token=", "API_KEY=", '"password": ', "-H \"Auth: ", "-H 'X-Api-Key: ",
          '\\"password\\":', "curl -u ", "--password = ", "--token : ", "--secret =", "--password= ",
          '--token \\"key\\": ', "PASSWORD = "]
pezzi = ["abc", "'", '"', "abc'", "$X", "\\\\", "\\\"", "'x'", '"y"', MK, "a b", ";", "&& ",
         '\\"abc\\"', "\\'abc\\'", '\\"' + MK + '\\"', " ", "="]
code = ["", "'", '"', " after", "' after", "\n", " --token z", '"}', "' y'", " db", '\\"']
diversi, allunga = 0, []
N_FUZZ = 12000
# T2: during the fuzz the jump answers of `_Indice` are compared with the earlier regexes
VERIFICA = hasattr(M, "_VERIFICA")
if VERIFICA:
    M._VERIFICA = True
for _ in range(N_FUZZ):
    t = rnd.choice(pref) + rnd.choice(chiavi) + "".join(rnd.choice(pezzi) for _ in range(rnd.randint(1, 4))) \
        + rnd.choice(code) + rnd.choice(["", rnd.choice(chiavi) + MK + rnd.choice(code)])
    uno = M.maschera(t)
    if M.maschera(uno) != uno:
        diversi += 1
    if not _sottosequenza(uno, t):
        allunga.append(t)
    giro = M._un_giro(M._taglia(t))
    # one more pass can cover more (even lengthen: `--password = X` then masks also
    # `=` as the flag value), never uncover nor write text that was not there (G1)
    giro2 = M._un_giro(giro)
    if giro.count(MK) < giro2.count(MK) or not _sottosequenza(giro2, t):
        FALLITI.append(f"one more pass uncovers or duplicates: {t!r}")
if VERIFICA:
    M._VERIFICA = False
    if M.DISACCORDI:
        FALLITI.append(f"T2: {len(M.DISACCORDI)} _Indice answers differing from the regexes, the first "
                       f"{M.DISACCORDI[0][0]} su {M.DISACCORDI[0][1][:40]!r}")
else:
    FALLITI.append("T2: maschera.py without _VERIFICA, the jump answers are not compared")
if diversi:
    FALLITI.append(f"idempotenza: {diversi} cases out of {N_FUZZ} change on the second pass")
if allunga:
    FALLITI.append(f"G1: {len(allunga)} cases out of {N_FUZZ} write text that was not in the input, "
                   f"for example {allunga[0][:40]!r}")
# unclosed quote with many backslashes: must stay linear (9 Dec review, after R2)
if not _entro("x --token '" + "\\a" * 40 + "a" * 5000, 0.5)[0]:
    _lenta("unclosed quote with backslashes: regex too slow")
_tipico = []
for _ in range(3):  # best of three batches of 100: the minimum filters out machine load
    t0 = time.perf_counter()
    for _ in range(100):
        M.maschera("cd /repo && git status --short && curl -s https://example.com/x?id=3 | head")
    _tipico.append((time.perf_counter() - t0) / 100)
    if min(_tipico) <= 0.005:
        break
if min(_tipico) > 0.005:
    _lenta("maschera on a typical command above 5 ms")
if not M.PATTERN_CONDIVISI_OK:
    FALLITI.append("secret-patterns.grep not loaded")

if M.maschera(None) != "":
    FALLITI.append("None must give an empty string")

for p, atteso in [(".env", True), ("/repo/.env.local", True), ("a/b/prod.env", True),
                  ("/repo/.env.production", True), ("/repo/env.py", False), ("/repo/.envrc", False),
                  ("docs/environment.md", False), ("", False)]:
    if M.e_file_env(p) is not atteso:
        FALLITI.append(f"e_file_env({p!r}) != {atteso}")

# Sixth re-read (10 Dec 2026). K4: units that did not reach the fixed point in 6 passes
# (cascades on text that already contains `<mascherato>`), repeated up to 2,000 and 2,048 characters,
# i.e. every stored target: fixed point reached, output is a subsequence of the input.
BS6, DQ6, SQ6, MK6 = "\\", '"', "'", M.MASK
_K4_UNITA = [
    BS6 * 5 + SQ6 + MK6 + BS6 * 7 + DQ6 + "token" + BS6 * 7 + DQ6 + ": ",
    "password" + BS6 * 7 + DQ6 + "token" + BS6 * 7 + DQ6 + ":" + BS6 * 33 + DQ6 + MK6 + ".",
    MK6 + DQ6 + "L'x " + MK6 + BS6 * 7 + DQ6 + "token" + BS6 * 7 + DQ6 + ":" + BS6 * 15 + DQ6,
    BS6 + "KEY=" + BS6 * 3 + DQ6 + MK6,
    "KEY=" + BS6 * 5 + DQ6 + MK6 + BS6 * 64 + " ",
    BS6 * 63 + SQ6 + "KEY=" + BS6 * 7 + DQ6 + MK6,
]
for u in _K4_UNITA:
    for n in (2000, 2048):
        x = (u * (n // len(u) + 1))[:n]
        a = M.maschera(x)
        if M.maschera(a) != a:
            FALLITI.append(f"K4: fixed point not reached at {n} characters for a unit of {len(u)}")
        elif not _sottosequenza(a, x):
            FALLITI.append(f"K4: output not a subsequence at {n} caratteri")
# K5, limit declared at the top of maschera.py: on malformed text (none is valid nested
# JSON) the value stays readable. The test pins the behavior: if it changes, update
# the declaration. Synthetic value, never a secret.
V5 = "VALORE" + "ONE"
for x in (BS6 * 3 + DQ6 + "password" + BS6 * 3 + DQ6 + ": " + BS6 + DQ6 + "password" + BS6 + DQ6 + ":" + V5,
          DQ6 + "password" + DQ6 + ": " + BS6 * 3 + DQ6 + BS6 * 11 + DQ6 + V5 + BS6 * 3 + DQ6,
          BS6 * 3 + DQ6 + "password" + BS6 * 3 + DQ6 + ": " + BS6 * 11 + DQ6 + "--token=" + BS6 * 11 + DQ6 + V5):
    a = M.maschera(x)
    if V5 not in a or M.maschera(a) != a or not _sottosequenza(a, x):
        FALLITI.append("K5: the declared behavior changed; update the limits at the top of maschera.py")
# N1: list or object under a sensitive JSON key, at any depth; also unclosed
for oggetto in ({"password": ["A" + V5, "B" + V5]}, {"password": {"valore": V5}},
                {"a": 1, "api_key": [[V5], {"x": V5}], "b": "stays"}, {"x": {"secret": {"k": [V5]}}}):
    for indent in (None, 2):
        x = json.dumps(oggetto, indent=indent)
        a = M.maschera(x)
        if V5 in a or M.maschera(a) != a or not _sottosequenza(a, x):
            FALLITI.append(f"N1: structured value readable or without fixed point ({json.dumps(oggetto)[:40]}…)")
if "stays" not in M.maschera(json.dumps({"api_key": [V5], "b": "stays"})):
    FALLITI.append("N1: the list mask also covered the key after it")
if V5 in M.maschera('{"password": ["' + V5):
    FALLITI.append("N1: unclosed list (truncated target) left readable")
# N1 bis (differential of 10 Dec): the word curl inside a masked structure still
# triggers the curl rules (-u) in the same pass
for x in ("-u " + V5 + '"password": {curl ', "-u " + V5 + ' "token": [curl] ',
          "-u " + V5 + '"password": {curl'):
    a = M.maschera(x)
    if V5 in a or M.maschera(a) != a:
        FALLITI.append(f"N1 bis: -u value readable when curl is inside a structure ({len(x)} caratteri)")
# P2 (seventh re-read, 10 Dec 2026): a trigger inside a masked structure (flag, -u and -b
# of curl, `token=`, query string, apostrophe opening a segment) still covers the text
# pasted after the closing bracket, as version `117c7d950` did
XP = "MARCA" + "TORE" + "SETTE"
CH = '"password": '
for x in (CH + "[--token=]" + XP, CH + '["--token "] ' + XP, CH + "[--token ]" + XP,
          CH + '["token="]' + XP, "curl h " + CH + "[-u ]" + XP, "curl h " + CH + '["-b "]' + XP,
          CH + '["http://h/?token="]' + XP, CH + "[']" + XP,
          "{" + CH + "[--token=]" + XP + "}", CH + "{\"a\": --password=}" + XP,
          "key:[ ?t=]" + XP, "token={[]?t=}" + XP, "?t=token={ ?token=}'" + XP):
    a = M.maschera(x)
    if XP in a or M.maschera(a) != a or not _sottosequenza(a, x):
        FALLITI.append(f"P2: text after the structure readable or without fixed point ({len(x)} caratteri)")
# P3: the sensitive key with a prefix in the name (`db.password`, `my token`), spaces and newlines
# with no cap before and after the colon; outside JSON, key in single quotes (Python
# repr), `PASSWORD=[A,B]` and YAML `password: [A, B]` when the bracket closes
PA, PB = "PRIMO" + "VALORE", "SECONDO" + "VALORE"
for x in ('{"db.password": ["' + PA + '", "' + PB + '"], "b": "stays"}',
          '{"my token": {"v": "' + PA + '", "w": "' + PB + '"}, "b": "stays"}',
          '{"password":\n' + " " * 24 + '["' + PA + '", "' + PB + '"], "b": "stays"}',
          '{"password"' + " " * 8 + ': ["' + PA + '", "' + PB + '"], "b": "stays"}',
          json.dumps({"db.password": [PA, PB], "b": "stays"}, indent=4),
          repr({"password": [PA, PB], "b": "stays"}), repr({"db.api_key": {"v": PA, "w": PB}, "b": "stays"}),
          "PASSWORD=[" + PA + "," + PB + "] b=stays", "password: [" + PA + ", " + PB + "]\nb: stays",
          "auth = {user: " + PA + ", pass: " + PB + "}; b = stays"):
    a = M.maschera(x)
    if PA in a or PB in a or M.maschera(a) != a or not _sottosequenza(a, x):
        FALLITI.append(f"P3: structured value readable or without fixed point ({x[:14]!r}…)")
    elif "stays" not in a:
        FALLITI.append(f"P3: the mask also covered the key after it ({x[:14]!r}…)")
# P3: the search starting from the separator (`_CercaStruttura`) gives the same answers as the regex
_rnd_p3 = random.Random(2026)
_pezzi_p3 = ["password", "db.", "token", "$", "-", "_", "x", "my ", '"', "'", ":", "=", " ", "\n", "\t",
             "[", "{", "]", "KEY", "a" * 45, "\\", "PASS", "auth", "API_KEY", "é",
             "\u0130", "\u0131", "\u017f", "\u212a", "pa\u017f\u017fword"]
for _ in range(20_000):
    x = "".join(_rnd_p3.choice(_pezzi_p3) for _ in range(_rnd_p3.randint(1, 14)))
    p = _rnd_p3.randint(0, len(x))
    r1, r2 = M._STRUTTURA_RE.search(x, p), M._CERCA_STRUTTURA.search(x, p)
    if (r1 and (r1.start(), r1.end(), r1.group("ap"), r1.group("sep"))) != (
            r2 and (r2.start(), r2.end(), r2.group("ap"), r2.group("sep"))):
        FALLITI.append(f"P3: _CercaStruttura differs from _STRUTTURA_RE ({len(x)} caratteri)")
        break
# P3, declared limit: outside JSON an unclosed list stays with the earlier rule (the
# first element is masked), in nested JSON (`\"password\": [...]`) the list stays, and a
# bracket inside a single-quoted string closes the structure early
for x, resta in (("password: [" + PA + ", " + PB, PB), (json.dumps(json.dumps({"password": [PA, PB]})), PB),
                 ("{'password': ['a]', '" + PB + "']}", PB),
                 ('{"' + "x" * 41 + 'password": ["' + PA + '", "' + PB + '"]}', PB),
                 ("password:\n  - " + PA + "\n  - " + PB + "\n", PB)):
    a = M.maschera(x)
    if resta not in a or M.maschera(a) != a:
        FALLITI.append("P3: the declared behavior (N1) changed; update the limits at the top of maschera.py")
# N1: linear time with many sensitive keys and unpaired brackets
for unita in ('"password": [', '"token": {"a": "', '"secret":[{"x":"y"}],',
              '"db.password":' + " " * 40, "x.token =\n" + " " * 30, "'secret': [{", "password: [a, b] "):
    t_50 = _mediana(_famiglia(unita, "", 50_000), 3)
    t_100 = _mediana(_famiglia(unita, "", 100_000), 3)
    if t_100 > 0.5 or (t_100 > 0.02 and t_100 / max(t_50, 1e-4) > 3):
        _lenta(f"N1: {unita!r} slow ({t_50 * 1000:.0f} ms at 50k, {t_100 * 1000:.0f} ms at 100k)")

# Codex review of 11 Dec 2026, findings 1-3.
UN = "Unique" + "Secret123"
# 1: curl credentials with the value attached to the flag, and the --opt=value form
caso("C1 curl -u attached", "curl -ualice:" + UN + " https://example.com", [UN, "alice"], ["https://example.com"])  # gitleaks:allow (fake credential)
caso("C1 curl --user=", "curl --user=alice:" + UN + " https://example.com", [UN, "alice"], ["https://example.com"])
caso("C1 curl --user space", "curl --user alice:" + UN + " https://example.com", [UN], ["https://example.com"])
caso("C1 curl -b attached", "curl -bSESSION=" + UN + " https://example.com", [UN], ["https://example.com"])
caso("C1 curl -b attached quoted", "curl -b'SESSION=" + UN + "' https://example.com", [UN], ["https://example.com"])
caso("C1 curl --cookie=", "curl --cookie=SESSION=" + UN + " https://example.com", [UN])
caso("C1 curl clustered -sSu", "curl -sSu alice:" + UN + " https://example.com", [UN], ["https://example.com"])
caso("C1 curl clustered -sSLb", "curl -sSLb k=" + UN + " https://example.com", [UN], ["https://example.com"])
caso("C1 --proxy-user space", "curl --proxy-user alice:" + UN + " https://example.com", [UN, "alice"], ["https://example.com"])
caso("C1 --proxy-user=", "curl --proxy-user=alice:" + UN + " https://example.com", [UN, "alice"], ["https://example.com"])
caso("C1 -U space", "curl -U alice:" + UN + " https://example.com", [UN, "alice"], ["https://example.com"])
caso("C1 -U attached", "curl -Ualice:" + UN + " https://example.com", [UN, "alice"], ["https://example.com"])
caso("C1 --user-agent is not a credential", "curl --user-agent mozilla https://example.com", [],
     ["--user-agent mozilla"])
caso("C1 variable credentials stay", "curl -u $API_USER:$API_PASS https://example.com", [], ["$API_USER:$API_PASS"])
# 2: a `$` does not make a value a variable between single quotes or in a JSON member
caso("C2 single quoted literal", "PGPASSWORD='$" + UN + "' psql -h db", [UN], ["psql -h db"])
caso("C2 single quoted literal flag", "tool --password '$" + UN + "' run", [UN], ["run"])
caso("C2 json literal", '{"password": "$' + UN + '", "user": "alice"}', [UN], ['"user": "alice"'])
caso("C2 nested json literal", '{\\"password\\":\\"$' + UN + '\\"}', [UN])
caso("C2 lone dollar and digits are literal", "PASSWORD=$" + "5" + UN, [UN])
caso("C2 real references stay", 'PGPASSWORD="$DB_PASS" psql; TOKEN=${T-x} run; KEY=$(cat k) run', [],
     ['"$DB_PASS"', "${T-x}", "$(cat k)"])
caso("C2 reference inside single-quoted outer string stays", "bash -c 'PGPASSWORD=$DB_PASS psql'", [], ["$DB_PASS"])
# 3: GitHub App and refresh tokens
for _pre in ("ghp", "gho", "ghu", "ghs", "ghr"):
    _tok = _pre + "_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
    caso("C3 " + _pre, "printf '%s' " + _tok + " | gh auth login --with-token", [_tok, "A1b2C3d4E5"],
         ["gh auth login --with-token"])

# FALLITI collects the failed cases; test_maschera.py asserts it is empty.
