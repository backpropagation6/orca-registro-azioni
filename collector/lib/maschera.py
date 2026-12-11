#!/usr/bin/env python3
# Independent copy born from the author's private version on 10 Dec 2026; it diverges on purpose.
"""maschera.py: shared secret masking for the actions registry.

What it masks (replaced with `<mascherato>` or `<email>`):
  - the tokens of the shared list `lib/secret-patterns.grep` plus the prefixes of `_EXTRA`
    (Stripe test, Telegram, Slack and Discord webhooks, Supabase, Google OAuth, old-style
    `sk-`, npm), extended to the end of the token, and PRIVATE KEY blocks;
  - JWTs (`eyJ....`), `Bearer <value>`, credentials inside a URL (`user:pass@`);
  - assignments and flags with a sensitive name: `ORCA_AGENT_HOOK_TOKEN=...`, `API_KEY="a b"`,
    `"password": "..."`, `\\"password\\":\\"...\\"`, `OPENAI_KEY=...`, `DB_PASS=...`,
    `--token ...`, `--password=...`; with `curl` also `-u user:pass`, `-uuser:pass`, `-sSu user:pass`, `--user[=]user:pass`, `--proxy-user[=]`/`-U` and `-b`/`--cookie`;
  - the whole value of a `Cookie` header or assignment (all the `k=v; ...`);
  - the value of a header passed with `-H`/`--header` (also `-sH`, `-HX:v`, `--header=`) whose name
    is not in `_HEADER_INNOCUI`, read as the shell reads the word, up to its end (a lone variable
    reference outside single quotes stays; not under `grep`/`rg`, where `-H` takes no header);
    this rule runs once the others no longer change the text;
  - sensitive query-string parameters (`?token=...&sig=...&X-Goog-Signature=...`, also with
    a percent-encoded name);
  - email addresses (the domain stays: `<email>@example.it`), also in `Name <email>`.

It does not touch variable references (`$TOKEN`, `${ORCA_AGENT_HOOK_TOKEN-}`, `$(cmd)`): they are not
secrets and help to understand a command. A reference counts only where the shell expands it: between
single quotes (`PGPASSWORD='$X'`) and as the value of a JSON member (`"password": "$X"`) a `$` is a
literal character and the value is masked. `maschera` repeats the pass until the text stops
changing (at most `_GIRI_MAX` times), because a second pass can cover more (merge two nearby
masks, drop a trailing quote, `--password = X` that also masks `=`); it never uncovers
anything and never writes text that was not there: with the masks removed, the output is a
subsequence of the input (fuzz tests in `test_maschera.py`). If after `_GIRI_MAX` passes the
text still changes, `NON_CONVERGENTI` grows and a warning without values goes to stderr.

Declared limits: after a "trusted" closing quote (see `_sostituisci`) the text that follows
is outside the value, like the shell: `curl -H 'X-Api-Key: abc' https://... | sh` keeps the URL
and the pipe (rule (b) only applies after prose). For a header, a word attached to the closing
quote is part of the shell word and is masked too (`-H "Auth: abc";SECRET`). A
segment that is never closed, or that wraps to a new line, after the apostrophe of a prose
stays readable (`L'x --password abc' SECRET`). `--token= x` (space after the equals sign)
masks `x`.

Further declared limits:
  - Fixed point up to `_CORTO` characters (2,048: every stored target and URL), with at most
    `_GIRI_MAX_CORTI` passes, is measured, not proven: 0 cases without a fixed point out of
    42,000 plus mutations [own measurement, 10 Dec 2026]. The worst case found within 2,048
    characters costs 139 ms [median of 5]; 142.9 ms with 102 passes [N=1]. Beyond that
    `_GIRI_MAX` passes remain and a text may not get there, even without `<mascherato>` in the
    input (4 cases out of 8,000): `NON_CONVERGENTI` grows and the header rule, which otherwise
    waits for the fixed point, runs once on the last text.
  - On malformed text that is not valid nested JSON, reading the runs of backslashes around
    name and value can leave the value out: `\\\"password\\\": \"password\":X`,
    `"password": \\\"<11 backslashes>"X\\\"`, `\\\"password\\\": <11 backslashes>"--token=<11
    backslashes>"X` leave X readable.
  - A list or object under a sensitive key is masked entirely, up to the closing bracket: in
    plain JSON (`"password": [...]`, `"db.password": {...}`, `"my token"`, spaces and newlines
    around the colon), in Python repr (`'password': [...]`), with `PASSWORD=[A,B]` and in YAML
    (`password: [A, B]`). Still readable: inside a nested JSON string (`\"password\": [...]`)
    the whole list, because one pass per backslash level would be needed and the time would
    no longer be linear; outside plain JSON, a structure that does not close (`password: [A, B`
    without `]`: only `A` is masked), because masking up to the end of the text would cover
    code and prose; a bracket inside a single-quoted string (`'password': ['a]', 'B']`: `B`
    stays), because brackets are paired skipping only double-quoted strings (a prose
    apostrophe would hide the rest); a key with more than 40 name characters attached to the
    sensitive core, as for scalars; block-style YAML (`password:` with `- A` lines below),
    which has no brackets.
    Other forms where at least one value stays readable: round brackets (Python tuple under the
    key, bash array `PASSWORDS=(a b)`: the second value stays); text pasted after the closing
    bracket (`PASSWORD=[A]B`, `password: [A][0] B`: `B` stays); a list after a flag with a
    space (`--password [A, B]`: `B` stays); a name that continues after the core with a dot or
    a space (`"password.list"`, `"password list"`, list or scalar: everything stays; `"my token"`
    is covered); `"password" => [...]`, a key in backticks, a comment, anchor or YAML tag
    between key and list, a non-breaking space or vertical tab before the list, a key written
    with `\\u` escapes: everything stays. One family is covered less than in an earlier version:
    an outer sensitive name with an open quote, inside a sensitive key with a list or object,
    then pasted text (pattern `token="pass": []"` followed by the value). It is malformed text.
  - Beyond 4,095 backslashes around key and value (more than 12 JSON encodings) the value
    stays readable.
  - A value that starts with `$NAME`, `${` or `$(` stays, outside single quotes and outside JSON members,
    because it reads as a variable: a real secret that starts that way, in a shell assignment or flag
    (`PASSWORD=$abc123`), stays readable. A bare `$` or `$` + digit is masked.
  - Clustered short flags of curl are read when the cluster ends in `u` or `b` and the value is the next
    word (`curl -sSu user:pass`, `-sSLb k=v`); with the value attached to a cluster (`-sSuuser:pass`) it
    stays readable. Only `-u`/`-b` alone take an attached value.

Linear time: names are searched on their own, the end of the outer string is computed once
per string, the end of a word once per position (`_Parole`); a value left as is (variable,
already masked) is recognised with binary searches (`_Indice`), without rereading the word:
with many names in a long word each name costs little, and a header flag that falls inside a
word already read is not read again [own measurement, 11 Dec 2026: the 320 families of the T2
grid in `tests/maschera_cases.py` plus 10 header families, each repeated to 100,000
characters, N=1 per family, the slowest 179 ms]; bounded quantifiers on names and a cap of
`MAX_INGRESSO` characters (beyond it the text is cut before masking, dropping the half token
left at the end), because the hook has a 50 ms budget.

If `secret-patterns.grep` is missing, `PATTERN_CONDIVISI_OK` is False, a warning goes to
stderr and only the fallback prefixes remain: whoever writes a registry (ingest, hook) must
refuse to start (fail-closed), not mask halfway in silence.

Of `.env` files the registry keeps only the name: `e_file_env(path)` says whether a path is an
environment file, and callers never store file contents.

Standard library only.
"""
from __future__ import annotations

import re
from functools import lru_cache
import sys
from bisect import bisect_left, bisect_right
from pathlib import Path
from urllib.parse import unquote

MASK = "<mascherato>"
MAX_INGRESSO = 100_000
_PATTERNS_FILE = Path(__file__).with_name("secret-patterns.grep")

# Tail of a token: after the recognised prefix, mask up to the first
# character that a token does not contain.
_TAIL = r"[A-Za-z0-9_\-./+=]*"

# Prefixes in addition to the shared list (which is not touched: the commit guards use it
# too). Candidates to join it after a check on those guards.
_EXTRA = [
    r"sk_test_[A-Za-z0-9]{8}", r"rk_test_[A-Za-z0-9]{8}",
    r"\b\d{6,12}:AA[A-Za-z0-9_-]{30}",                       # Telegram bot
    r"(?<=hooks\.slack\.com/services/)T[A-Z0-9]{6}",          # Slack webhook in the path
    r"(?<=/api/webhooks/)\d{6}",                              # Discord webhook
    r"sbp_[A-Za-z0-9]{20}", r"sb_secret_[A-Za-z0-9_-]{10}",   # Supabase
    r"ya29\.[A-Za-z0-9_-]{10}", r"GOCSPX-[A-Za-z0-9_-]{10}", r"\b1//0[A-Za-z0-9_-]{20}",  # Google OAuth
    r"\bsk-[A-Za-z0-9_-]{20}",                                # old-style sk- (OpenAI, OpenRouter ...)
    r"\bnpm_[A-Za-z0-9]{20}",
]
_RISERVA = [r"sk-(ant|proj)-[A-Za-z0-9_-]{8}", r"gh[pousr]_[A-Za-z0-9]{10}",
            r"github_pat_[A-Za-z0-9]{10}", r"AKIA[0-9A-Z]{16}", r"AIza[A-Za-z0-9_-]{10}",
            r"xox[bpoas]-[0-9A-Za-z-]{8}", r"sk_live_[A-Za-z0-9]{8}", r"rk_live_[A-Za-z0-9]{8}",
            r"whsec_[A-Za-z0-9]{8}", r"hf_[A-Za-z0-9]{16}", r"glpat-[A-Za-z0-9_-]{10}",
            r"re_[A-Za-z0-9]{20}", r"apify_api_[A-Za-z0-9]{8}"]


def _carica_pattern_condivisi() -> tuple[list[str], bool]:
    try:
        righe = _PATTERNS_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        righe = []
    out = [r.strip() for r in righe
           if r.strip() and not r.strip().startswith("#") and "PRIVATE KEY" not in r]
    if out:
        return out, True
    print(f"maschera: {_PATTERNS_FILE} missing or empty: using the fallback prefixes only", file=sys.stderr)
    return _RISERVA, False


_CONDIVISI, PATTERN_CONDIVISI_OK = _carica_pattern_condivisi()
_TOKEN_RE = re.compile("(?:" + "|".join(f"(?:{p})" for p in _CONDIVISI + _EXTRA) + ")" + _TAIL)
_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----.*?(?:-----END [A-Z ]{0,40}PRIVATE KEY-----|\Z)", re.S)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}")
_BEARER_RE = re.compile(r"(\b(?:Bearer|Basic|Token)\s+)(?!<mascherato>)([A-Za-z0-9_\-./+=~]{8,})", re.I)
_URL_USERINFO_RE = re.compile(r"(\b[a-z][a-z0-9+.-]{0,20}://)([^/\s:@<>\"']{1,200}):([^/\s@<>\"']{1,500})@", re.I)

# Names that make the assigned value sensitive. Quantifiers limited to 40:
# without a limit the regex was quadratic on long strings of letters and hyphens.
_NUCLEO = (
    r"TOKEN|SECRET|PASSWORD|PASSWD|PASSPHRASE|API[_-]?KEY|APIKEY|ACCESS[_-]?KEY|PRIVATE[_-]?KEY|"
    r"CLIENT[_-]?SECRET|CREDENTIALS?|COOKIE|AUTH(?:ORIZATION)?(?![A-Za-z])|"
    r"(?<![A-Za-z])KEY(?![A-Za-z])|(?<![A-Za-z])PASS(?![A-Za-z])|(?<=[_-])PWD(?![A-Za-z])|"
    r"(?<=[_-])RK(?![A-Za-z])"
)
_NOME_SENSIBILE = r"[A-Za-z0-9_\-]{0,40}(?:" + _NUCLEO + r")[A-Za-z0-9_\-]{0,40}"
# Quoted segments of a shell word: a closed quote also holds across several lines; one never
# closed reaches the end of the line. No length cap. Quoted segments and bare parts concatenate
# in any order (`'a'"b"c`, `abc'def'`, `'it'\''s'` are a single word). If the value already sits
# inside an outer string (`-H "Auth: $T"`, `bash -c "x --token abc"`), it ends at its closing
# quote: `_sostituisci` decides, following the quotes of the text from the left.
# Alternatives with a different first character: a failed attempt costs one scan, and it
# fails only if that quote no longer exists afterwards, so at most once per kind.
_SEG_APICI = r"""'[^']*'|'[^'\n]*|"(?:\\[\s\S]|[^"\\])*"|"(?:\\.|[^"\\\n])*"""
# VAR=value, VAR: value, "var": "multi word value", \"var\":\"value\" (nested JSON).
_ASSEGNA_PRE = (r"""(?P<pre>(?<![A-Za-z0-9_$\-])(?:(?<!\\)\\{0,4095}["'])?(?P<nome>""" + _NOME_SENSIBILE
                + r""")(?P<nq>\\{0,4095}["'])?[ \t]{0,5}(?P<sep>=|:)[ \t]{0,5})""")
# Nested JSON: in the value between \"...\" the pairs `\\x` are characters of the inner JSON
# (`\\\\` backslash, `\\\"` quote, `\\u00e0`); only `\"` closes.
_PAROLA_ASSEGNA = r"""(?:""" + _SEG_APICI + r"""|\\[^"'\s]|[^\s"',;&|)}\]\\])+"""
_ASSEGNA_RE = re.compile(
    _ASSEGNA_PRE
    + r"""(?:\\"(?P<v1>(?:[^"\n\\]|\\\\(?:\\\\|\\"|[^"\n\\])|\\[^"\n\\])*)(?P<c1>\\")"""
    r"""|\\'(?P<v2>(?:[^'\n\\]|\\\\(?:\\\\|\\'|[^'\n\\])|\\[^'\n\\])*)(?P<c2>\\')"""
    r"""|(?P<parola>""" + _PAROLA_ASSEGNA + r"""))""",
    re.I,
)
_ASSEGNA_PRE_RE = re.compile(_ASSEGNA_PRE, re.I)
# A maximal run of backslashes followed by a quote. JSON nested k levels deep opens and closes
# the value with 2^k - 1 backslashes: `\"`, `\\\"`, ...
_SERIE_RE = re.compile(r"""(?<!\\)(\\+)(["'])""")
LIMITE_SERIE = 4096
# A header passed with `-H` or `--header` (curl, wget, http clients): the value is masked unless the
# header name is in `_HEADER_INNOCUI`, whatever the name says (`X-Tok`, `X-Session` and any custom
# name). The header is read as the shell reads one word: `-H 'X: v'`, `-H X:"v"`, `-HX:v`,
# `-sH 'X: v'`, `--header=X:v`, `-H$'X: v'`, also a value attached after the closing quote
# (`'X: 'v`), up to the first unquoted space, newline or backtick (an attached `;cmd` is masked
# too); a quote never closed runs to the end of the line. The value stays only when it is empty,
# exactly `<mascherato>` (or `Bearer <mascherato>`, `Basic <mascherato>`, `Token <mascherato>`), or
# a lone variable reference outside single quotes (`-H "X-Tok: $T"`). Not under `grep`, `rg` and
# the like, where `-H` means "print the file name" and the next word is a pattern: the start of the
# command is read with the quotes (`_inizi_comando`), and a flag inside quotes is masked. The rule runs
# only once the other rules no longer change the text (`_giro`): its mask covers whole words and
# would otherwise hide a name (`token=`, `--password`) that another rule still looks for.
_HEADER_INNOCUI = frozenset((
    "accept", "accept-charset", "accept-encoding", "accept-language", "anthropic-beta", "anthropic-version",
    "cache-control", "connection", "content-encoding", "content-length", "content-type", "dnt", "host",
    "if-match", "if-modified-since", "if-none-match", "notion-version", "origin", "pragma", "prefer",
    "range", "referer", "upgrade-insecure-requests", "user-agent", "x-github-api-version", "x-requested-with",
))
_HEADER_FLAG_RE = re.compile(r"""(?<![\w-])(?:-H|-[A-Za-z]{1,8}H(?=[ \t"'$])|--header(?=[ \t=]))(?:[ \t]{1,5}|=)?""")
_HEADER_NOME_RE = re.compile(r"[ \t]{0,5}([A-Za-z0-9][A-Za-z0-9._-]{0,60})[ \t]{0,5}:[ \t]{0,5}")
_HEADER_SOLO_NOME_RE = re.compile(r"[ \t]{0,5}([A-Za-z0-9][A-Za-z0-9._-]{0,60})")
_DUE_PUNTI_RE = re.compile(r"[ \t]{0,5}:[ \t]{0,5}")
_SOLO_VARIABILE = re.compile(r"\$(?:\{[^}\s]{1,200}\}|[A-Za-z_][A-Za-z0-9_]{0,100})")
_VALORE_GIA_COPERTO = re.compile(r"(?:(?:bearer|basic|token)[ \t]{1,5})?" + re.escape(MASK), re.I)
_GREP_SIMILI = frozenset(("grep", "egrep", "fgrep", "zgrep", "rg", "ugrep", "ag", "ack"))
_PRIMA_PAROLA_RE = re.compile(r"[ \t]*(?:[A-Za-z_][A-Za-z0-9_]{0,60}=[^\s]{0,200}[ \t]+){0,5}([^\s]{1,200})")
_GREP_RE = re.compile(r"(?<![\w-])(?:[efzu]?grep|rg|ag|ack)(?![\w-])")
_SEGNI_SHELL_RE = re.compile(r"[\\'\"`;&|\n()]")
_FINE_PAROLA = frozenset(" \t\n`")  # a shell operator attached to the value is masked with it
_LIMITE_HEADER = 4000


def _parola_shell(s: str, i: int) -> tuple[str, list[int], list[str], int]:
    """The shell word that starts at `i`, at most `_LIMITE_HEADER` characters: its text without
    quotes, for each character its index in `s` and what it sat in (`'+` or `"+` inside a quote
    closed later, `'` or `"` inside one never closed on the line, `\\` when escaped, empty
    otherwise), and the index where the word ends. `$'…'` counts as a single-quoted segment."""
    testo, pos, dentro = [], [], []
    n, fine = len(s), min(len(s), i + _LIMITE_HEADER)
    while i < fine:
        c = s[i]
        if c == "<" and s.startswith(MASK, i):  # an earlier mask is part of the word
            testo.extend(MASK); pos.extend(range(i, i + len(MASK))); dentro.extend([""] * len(MASK))
            i += len(MASK)
            continue
        if c in _FINE_PAROLA:
            break
        ansi = c == "$" and i + 1 < fine and s[i + 1] in "'\""
        if c in "'\"" or ansi:
            q = s[i + 1] if ansi else c
            j, primo = i + (2 if ansi else 1), len(testo)
            while j < fine and s[j] != q and s[j] != "\n":
                if s[j] == "\\" and j + 1 < fine and (ansi or (q == '"' and s[j + 1] in '"\\$`')):
                    j += 1
                testo.append(s[j]); pos.append(j)
                j += 1
            chiusa = j < n and s[j] == q
            dentro.extend([("'" if ansi else q) + ("+" if chiusa else "")] * (len(testo) - primo))
            if not chiusa:
                return "".join(testo), pos, dentro, j  # never closed: the value runs to the end of the line
            i = j + 1
            continue
        if c == "\\" and i + 1 < fine and s[i + 1] != "\n":
            i += 1
            testo.append(s[i]); pos.append(i); dentro.append("\\")  # escaped: a literal character
        else:
            testo.append(s[i]); pos.append(i); dentro.append("")
        i += 1
    return "".join(testo), pos, dentro, i


def _inizi_comando(s: str) -> tuple[list[int], list[int]]:
    """Where each command of `s` starts, read once from left to right with the quotes: from
    position `punti[k]` on, the command starts at `inizi[k]`, or `inizi[k]` is -1 inside quotes.
    A command starts after an unquoted `;`, `&`, `|`, newline, `(`, `)` or backtick."""
    punti, inizi = [0], [0]
    q, inizio, salta = "", 0, -1
    for m in _SEGNI_SHELL_RE.finditer(s):
        j, c = m.start(), m.group()
        if j < salta:
            continue  # escaped character
        if q == "'":
            if c == "'":
                q = ""
                punti.append(j + 1); inizi.append(inizio)
        elif c == "\\":
            salta = j + 2
        elif q == '"':
            if c == '"':
                q = ""
                punti.append(j + 1); inizi.append(inizio)
        elif c in "'\"":
            q = c
            punti.append(j); inizi.append(-1)
        else:
            inizio = j + 1
            punti.append(j + 1); inizi.append(inizio)
    return punti, inizi


def _sotto_grep(s: str, i: int, tabella: tuple[list[int], list[int]]) -> bool:
    """True when the command that holds position `i` starts with a grep-like program. A flag
    inside quotes is not under grep (the header is masked)."""
    punti, inizi = tabella
    a = inizi[bisect_right(punti, i) - 1]
    if a < 0:
        return False
    m = _PRIMA_PAROLA_RE.match(s, a, i)  # assignments before the program are skipped
    return m is not None and m.group(1).rsplit("/", 1)[-1] in _GREP_SIMILI


def _maschera_header(s: str) -> str:
    if "-H" not in s and "--header" not in s and not re.search(r"-[A-Za-z]{1,8}H", s):
        return s
    out, ultimo, letto = [], 0, 0
    tabella = _inizi_comando(s) if _GREP_RE.search(s) else None
    for m in _HEADER_FLAG_RE.finditer(s):
        if m.start() < letto:
            continue  # inside a word already read: not a flag of its own
        testo, pos, dentro, fine = _parola_shell(s, m.end())
        letto = max(fine, m.end())
        n = _HEADER_NOME_RE.match(testo)
        k = n.end() if n else 0
        if not n and _HEADER_SOLO_NOME_RE.fullmatch(testo):
            # `-H X-Tok :v`: the name alone, then the colon and the value in the next word
            d = _DUE_PUNTI_RE.match(s, fine)
            if d:
                n = _HEADER_SOLO_NOME_RE.fullmatch(testo)
                testo, pos, dentro, fine = _parola_shell(s, d.end())
                letto, k = max(fine, d.end()), 0
        if not n or not pos or k >= len(pos) or n.group(1).lower() in _HEADER_INNOCUI:
            continue
        valore = testo[k:]
        if (not valore.strip() or _VALORE_GIA_COPERTO.fullmatch(valore.strip())
                or (_SOLO_VARIABILE.fullmatch(valore.strip()) and not any(q[:1] in ("'", "\\") for q in dentro[k:]))
                or (tabella is not None and _sotto_grep(s, m.start(), tabella))):
            continue
        # the whole rest of the word goes; a quote open at the start of the value is closed again
        # with its own closing quote, so quotes stay paired and the output stays a subsequence
        chiudi = dentro[k][0] if dentro[k].endswith("+") else ""
        da = pos[k] - 1 if dentro[k] == "\\" else pos[k]  # with the backslash that escapes it
        out.append(s[ultimo:da])
        out.append(MASK + chiudi)
        ultimo = fine
    if not out:
        return s
    out.append(s[ultimo:])
    return "".join(out)


# Cookie: the whole value, up to end of line or double quote (several k=v; k2=v2 pairs).
_COOKIE_RE = re.compile(r"""(\b(?:set-)?cookie[ \t]{0,3}[:=][ \t]{0,3})(?!<mascherato>)([^\s"'][^\n"']{0,4000})""", re.I)
# Value of a flag: the whole shell word (quoted segments and bare ones concatenated, `\x` counts
# as one character). Before, with 'first second', the part after the space stayed in plain text;
# then `'a'"b"`, `abc'def'`, multi-line values and the tail beyond 2000 characters stayed.
_PAROLA_FLAG = r"""(?:""" + _SEG_APICI + r"""|\\.|[^\s'"\\])+"""
_VALORE_FLAG = r"(?P<parola>" + _PAROLA_FLAG + ")"
# --token value, --password=value, --api-key value
_FLAG_PRE = (r"(?P<pre>--(?:token|password|passwd|secret|api-key|apikey|auth|access-token|client-secret|cookie)"
             r"(?:=|\s+))")
_FLAG_RE = re.compile(_FLAG_PRE + _VALORE_FLAG, re.I)
# curl -u user:pass, curl -b 'k=v' (only inside a curl command: -b and -u elsewhere mean other things)
# `-u user:pass`, `-uuser:pass` (value attached), `--user user:pass`, `--user=user:pass`, same for -b/--cookie.
# Clustered short flags that end in u or b (`-su user:pass`, `-sSLb k=v`) take the value as the next word.
_CURL_PRE = r"""(?P<pre>(?<![\w-])(?:-[A-Za-z]{0,10}[ubU]\s+|-[ubU](?=\S)|--(?:proxy-)?user(?:=|\s+)))"""
_CURL_RE = re.compile(_CURL_PRE + _VALORE_FLAG)
_FLAG_PRE_RE, _CURL_PRE_RE = re.compile(_FLAG_PRE, re.I), re.compile(_CURL_PRE)
_QUERY_ESATTI = {"t", "key", "code", "pass", "pwd", "session", "sessionid", "jwt", "otp", "hash", "sid"}
_QUERY_PAROLE = re.compile(r"token|secret|sig|password|passwd|apikey|api_key|authkey|auth|credential|"
                           r"access_key|private|otp|session_key", re.I)
_QUERY_RE = re.compile(
    r"(?P<pre>[?&](?P<nome>[A-Za-z0-9_.%\-]{1,80})=)(?P<val>(?!<mascherato>)[^&#\s\"'<>]{1,4000})")
_EMAIL_RE = re.compile(r"(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]{1,64}@([A-Za-z0-9\-]{1,63}(?:\.[A-Za-z0-9\-]{1,63}){0,8}\.[A-Za-z]{2,24})\b")

_ENV_RE = re.compile(r"(^|/)(\.env(\.[A-Za-z0-9_.\-]+)?|[^/]+\.env)$")


def _query_sub(m: re.Match) -> str:
    nome = unquote(m.group("nome")).lower()
    if nome in _QUERY_ESATTI or _QUERY_PAROLE.search(nome):
        return m.group("pre") + MASK
    return m.group(0)


_AUTH_INIZIO = re.compile(r"(?i)bearer|basic|token")
_SEG_UNICO = re.compile(r"""'[^']*'?|"(?:\\.|[^"\\])*"?|[^'"]*""", re.S)
_PAROLE_AUTH = re.compile(r"(?i)(bearer|basic|token)(\s|$)")


# A real variable reference: `$NAME`, `${...}`, `$(...)`. A bare `$` or `$` + digit/punctuation is a
# literal character of the value. Between single quotes nothing expands, and the value of a JSON
# member (`"password": "$x"`) is a literal too: both are masked even when they start with `$`.
_RIF_VAR = re.compile(r"\$[A-Za-z_{(]")


def _e_variabile(dentro: str, q: str, letterale: bool) -> bool:
    return q != "'" and not letterale and _RIF_VAR.match(dentro) is not None


def _parola_mascherata(w: str, assegna: bool, letterale: bool = False) -> str | None:
    """The masked word, or None if it must be left as is (variable, already masked, empty)."""
    q = w[0] if w[0] in "'\"" else ""
    if _SEG_UNICO.fullmatch(w):
        chiusa = bool(q) and len(w) > 1 and w.endswith(q)
        dentro = w[len(q):len(w) - 1 if chiusa else len(w)]
        if not dentro or _e_variabile(dentro, q, letterale) or dentro.startswith(MASK):
            return None
        if assegna and (_PAROLE_AUTH.match(dentro) or (not q and dentro.startswith("<"))):
            return None
        return q + MASK + (q if chiusa else "")
    return q + MASK + q


class _Apici:
    """State of the shell quotes of the original text, read from the left once: says whether a
    position lies inside a string between '...' or "..." opened earlier (None if outside).
    `cambi` counts the openings and closings before the requested position: it identifies the
    current outer string. Every change is remembered, so a backward question (two names of
    different kinds that end out of order) costs a binary search."""

    _SALTO = {None: re.compile(r"[\\'\"]"), "'": re.compile(r"'"), '"': re.compile(r'[\\"]')}

    def __init__(self, testo: str):
        self.t, self.pos, self._stato = testo, 0, None
        self._dove: list[int] = []  # position of every quote that changes the state
        self._dopo: list = []  # state after that change
        self._aperte: list[int] = []  # opening of the current string after that change
        self.stato, self.cambi, self.aperta = None, 0, -1

    def a(self, fine: int):
        while self.pos < fine:
            m = self._SALTO[self._stato].search(self.t, self.pos, fine)
            if not m:
                self.pos = fine
                break
            c, self.pos = m.group(), m.end()
            if c == "\\":
                self.pos += 1
            else:
                aperta = m.start() if self._stato is None else -1
                self._stato = c if self._stato is None else None
                self._dove.append(m.start())
                self._dopo.append(self._stato)
                self._aperte.append(aperta)
        i = bisect_left(self._dove, fine)  # changes with the quote before `fine`
        self.cambi = i
        self.stato = self._dopo[i - 1] if i else None
        self.aperta = self._aperte[i - 1] if i else -1
        return self.stato

    def da_prosa(self) -> bool:
        """The current string is opened by an apostrophe between two letters (`L'utente`, `c'è`)."""
        i = self.aperta
        return self.stato == "'" and 0 < i < len(self.t) - 1 and self.t[i - 1].isalpha() and self.t[i + 1].isalpha()


# End of the outer string between "..." (the closing quote, skipping `\x` pairs).
_CHIUDE_DOPPI = re.compile(r'(?:\\[\s\S]|[^"\\])*"')
# Segment between quotes closed on the same line, starting at the closing quote (b).
_SEG_RIGA = {"'": re.compile(r"'[^'\n]*'"), '"': re.compile(r'"(?:\\[^\n]|[^"\\\n])*"')}
# A complete word, with its own quotes all closed: the part before the outer quote.
_SEG_CHIUSI = r"""'[^']*'|"(?:\\[\s\S]|[^"\\])*" """.rstrip()
_COMPLETA = {
    "flag": re.compile(r"(?:" + _SEG_CHIUSI + r"""|\\.|[^\s'"\\])+"""),
    "assegna": re.compile(r"(?:" + _SEG_CHIUSI + r"""|\\[^"'\s]|[^\s"',;&|)}\]\\])+"""),
}
# Inside "..." the apostrophe is a character like any other (the shell does not read it): the part
# before the quote is complete if it has no spaces. An outer double quote does not come from prose.
_COMPLETA_DOPPI = {
    "flag": re.compile(r"""(?:\\.|[^\s"\\])+"""),
    "assegna": re.compile(r"""(?:\\[^"\s]|[^\s",;&|)}\]\\])+"""),
}
# After the closing quote of a real shell string comes a space or an operator.
_DOPO_APICE = frozenset(" \t\n\r;&|)>,}]`")


# Stretches of bare characters (`\x` pairs included) of a word, per kind of value.
_NUDI = {"flag": re.compile(r"""(?:\\.|[^\s'"\\])+"""),
         "assegna": re.compile(r"""(?:\\[^"'\s]|[^\s"',;&|)}\]\\])+""")}
_APERTO_DOPPI = re.compile(r'"(?:\\.|[^"\\\n])*')


class _Parole:
    """End of the shell word that starts at `p` (same grammar as `_SEG_APICI` plus the bare
    characters of the kind), read in jumps and remembered: every position is read at most once
    per text, so many words that end together cost as one."""

    def __init__(self, testo: str, tipo: str):
        self.t, self.n, self.memo, self.seg = testo, len(testo), {}, {}
        self.inizi, self.fini = [], []
        for m in _NUDI[tipo].finditer(testo):
            self.inizi.append(m.start())
            self.fini.append(m.end())

    def _fine_segmento(self, p: int) -> int:
        e = self.seg.get(p)
        if e is None:
            t = self.t
            if t[p] == "'":
                j = t.find("'", p + 1)
                if j >= 0:
                    e = j + 1
                else:
                    k = t.find("\n", p + 1)
                    e = k if k >= 0 else self.n
            else:
                m = _CHIUDE_DOPPI.match(t, p + 1)
                e = m.end() if m else _APERTO_DOPPI.match(t, p).end()
            self.seg[p] = e
        return e

    def fine(self, p: int) -> int:
        cammino, e = [], None
        while e is None:
            if p in self.memo:
                e = self.memo[p]
                break
            cammino.append(p)
            if p >= self.n:
                e = p
            elif self.t[p] in "'\"":
                p = self._fine_segmento(p)
            else:
                i = bisect_right(self.inizi, p) - 1
                if i >= 0 and p < self.fini[i]:
                    p = self.fini[i]
                else:
                    e = p
        for x in cammino:
            self.memo[x] = e
        return e


_NUDI_COMPLETA = {
    ("'", "flag"): r"""(?:\\.|[^\s'"\\])+""",
    ("'", "assegna"): r"""(?:\\[^"'\s]|[^\s"',;&|)}\]\\])+""",
    ('"', "flag"): r"""(?:\\.|[^\s"\\])+""",
    ('"', "assegna"): r"""(?:\\[^"\s]|[^\s",;&|)}\]\\])+""",
}


@lru_cache(maxsize=4096)
def _aperture_chiuse(L: int) -> tuple[int, ...]:
    """The openings n (odd, at least 3) that a run of L backslashes closes: L + 1 = (n + 1)(2c + 1)
    with c >= 0, that is n + 1 = 2^a * e, with 2^a the power of 2 in L + 1 and e a divisor of the
    odd part. Runs beyond 2 * LIMITE_SERIE: none (the closing would be beyond the limit)."""
    if L < 3 or L % 2 == 0 or L > 2 * LIMITE_SERIE:
        return ()
    m, a = L + 1, 1
    while m % 2 == 0:
        m //= 2
        a *= 2
    out, e = [], 1
    while e * e <= m:
        if m % e == 0:
            out.extend({e, m // e})
        e += 1
    return tuple(sorted(a * d - 1 for d in out if a * d - 1 >= 3))


class _Indice:
    """Questions about the text that cost a binary search instead of the length of the word.
    Every `continue` of `_sostituisci` that leaves a value as is (variable, already masked) must
    cost little: the next name, in the same word, asks the question again, and with K names in a
    long word of length L an O(L) answer would cost K times L."""

    def __init__(self, testo: str):
        self.t, self.n = testo, len(testo)
        self._doppi: dict[int, int] = {}
        self.apici = [i for i, ch in enumerate(testo) if ch in "'\""]
        self.singoli = [i for i in self.apici if testo[i] == "'"]
        self._corse: dict = {}
        self._raggiunge: dict = {}
        self._serie: dict | None = None
        self.a_capo = [i for i, ch in enumerate(testo) if ch == "\n"]

    def chiusura_serie(self, v: int) -> tuple[int, int] | None:
        """Nested JSON at several levels. If in `v` starts an odd run of at least three backslashes
        followed by a quote (not preceded by another backslash), returns
        (length of the opening, start of the closing): the first equal run, exact, on the same line and
        within LIMITE_SERIE characters. Otherwise None."""
        t = self.t
        if self._serie is None:
            # A value that ends with c literal backslashes closes with a run of n + 2c(n+1)
            # backslashes, i.e. L + 1 = (n + 1)(2c + 1). For each run, record the openings n (odd, at least
            # 3) that it closes, and where the real closing starts: the last n backslashes. The ones before
            # belong to the value.
            self._serie = {}
            for m in _SERIE_RE.finditer(t):
                L = len(m.group(1))
                for n in _aperture_chiuse(L):
                    self._serie.setdefault((n, m.group(2)), []).append(m.start() + L - n)
        if v > 0 and t[v - 1] == "\\":
            return None
        m = _SERIE_RE.match(t, v)
        if not m:
            return None
        n = len(m.group(1))
        if n < 3 or n % 2 == 0:
            return None
        lista = self._serie.get((n, m.group(2)), [])
        i = bisect_right(lista, v + n)  # the opening run closes itself: search after it
        if i == len(lista):
            return None
        c = lista[i]
        j = bisect_left(self.a_capo, v)
        fine_riga = self.a_capo[j] if j < len(self.a_capo) else self.n
        if c >= fine_riga or c - v > LIMITE_SERIE:
            return None
        return n + 1, c

    def nessun_apice(self, a: int, b: int) -> bool:
        i = bisect_left(self.apici, a)
        return i == len(self.apici) or self.apici[i] >= b

    def fine_doppi(self, p: int) -> int:
        """End (after the closing quote) of the segment between "..." that opens at `p`, or -1."""
        e = self._doppi.get(p)
        if e is None:
            m = _CHIUDE_DOPPI.match(self.t, p + 1)
            e = self._doppi[p] = m.end() if m else -1
        return e

    def prossimo_singolo(self, a: int) -> int:
        i = bisect_left(self.singoli, a)
        return self.singoli[i] if i < len(self.singoli) else self.n

    def resta(self, v: int, e: int, assegna: bool, letterale: bool = False) -> bool:
        """`_parola_mascherata(testo[v:e], assegna, letterale) is None`, without copying the word."""
        t = self.t
        if e - v <= 2:
            return _parola_mascherata(t[v:e], assegna, letterale) is None
        q = t[v] if t[v] in "'\"" else ""
        d = v + len(q)
        rif = q != "'" and not letterale
        if not ((rif and _RIF_VAR.match(t, d)) or t.startswith(MASK, d)
                or (assegna and (_AUTH_INIZIO.match(t, d) or (not q and t.startswith("<", d))))):
            return False  # however the word ends, the value is masked
        if not q:
            unico = self.nessun_apice(v, e)
        elif q == "'":
            unico = self.prossimo_singolo(v + 1) >= e - 1
        else:
            se = self.fine_doppi(v)
            unico = se == e if 0 <= se <= e else _SEG_UNICO.fullmatch(t, v, e) is not None
        if not unico:
            return False
        chiusa = bool(q) and t[e - 1] == q
        f = e - 1 if chiusa else e
        if f <= d or (rif and _RIF_VAR.match(t, d, f)) or t.startswith(MASK, d, f):
            return True
        return assegna and (_PAROLE_AUTH.match(t, d, f) is not None or (not q and t.startswith("<", d, f)))

    def completa(self, v: int, c: int, q: str, gramm: str) -> bool:
        """`(_COMPLETA_DOPPI if q == '"' else _COMPLETA)[gramm].fullmatch(testo, v, c)`, read in jumps
        (bare stretches precomputed, segments between quotes) and remembered per position inside the same
        outer string. The first character decides the token, so there is a single reading; `v` always
        starts a token (before it comes `=`, `:` or a space, never `\\`)."""
        chiave = (q, gramm)
        corse = self._corse.get(chiave)
        if corse is None:
            corse = self._corse[chiave] = ([], [])
            for m in re.finditer(_NUDI_COMPLETA[chiave], self.t):
                corse[0].append(m.start())
                corse[1].append(m.end())
        memo = self._raggiunge.setdefault((chiave, c), {})
        t, p, cammino, esito = self.t, v, [], None
        while esito is None:
            if p in memo:
                esito = memo[p]
                break
            if p >= c:
                esito = p == c
                break
            cammino.append(p)
            ch = t[p]
            if ch == q:
                esito = False  # the outer quote closes at c: there is no other one before it
            elif ch == '"':  # only inside '...': a "..." segment closed before c
                se = self.fine_doppi(p)
                if se < 0 or se > c:
                    esito = False
                else:
                    p = se
            else:
                i = bisect_right(corse[0], p) - 1
                if i >= 0 and p < corse[1][i]:
                    p = corse[1][i]
                else:
                    esito = False
        for x in cammino:
            memo[x] = esito
        return esito


def _estendi(fuori: list[str]) -> None:
    """The value of a name found inside an already masked word goes beyond the word: the mask just
    written also covers the rest (same outcome at the second pass)."""
    ultimo = fuori[-1] if fuori else ""
    if not (ultimo.endswith(MASK) or (ultimo[-1:] in "'\"" and ultimo[:-1].endswith(MASK))):
        fuori.append(MASK)


def _sostituisci(specie: list[tuple], testo: str) -> str:
    """Like `regex.sub` for structures, flags, curl and assignments together, in a single pass from
    the left. One pass only because a sensitive name inside a value already masked by another kind
    still counts. Each kind is (name search, full regex or None, type); the search has
    `search(text, pos)`. The "struttura" kind masks up to the closing bracket and does not move
    `cerca`: a trigger inside the structure whose value goes beyond the bracket lengthens the mask.

    The quote that closes the outer string ends the value only if it can be trusted: the part before
    it (`corta`) is a complete word, with its own quotes closed and no spaces, and after the quote
    comes a space, an operator or the end. Then `corta` is masked and the quote stays. If it is an
    apostrophe (prose may have closed a fake string: `L'x ... --password abc' SECRET'`), a segment
    between apostrophes closed on the same line right after it is masked too, except for a space
    between two real strings (`'a=1' '--token=b'`); with an empty value (`PASSWORD=';SECRET`) the
    word that the quote would open is masked. Otherwise the quote is inside the value (`abc'SECRET`,
    `"abc' SECRET"`, `"'SECRET"`) and the whole word is masked. A name inside an already masked
    word still counts: if its value goes beyond, the mask is lengthened.

    Declared limit: after the trusted quote, a segment that is never closed or that wraps to a new
    line stays readable (`L'x --password abc' SECRET` with no other quote on the line).

    Linear time: candidates are searched by name only (`pre`), each kind advances on its own; the
    end of the outer string is computed once per string; the end of a word comes from `_Parole`,
    which does not reread a stretch already read. Invariant: every `continue` costs at most a few
    binary searches. Before knowing that the value stays as is, the word is not copied and `[v,c)`
    is not reread: `_Indice.resta` and `_Indice.completa` say so. A word is copied only when masked,
    and then `pos` goes past it. A nested JSON value left as is does not move `pos`."""
    parole: dict[str, _Parole] = {}
    fuori, pos, cerca, apici, chiusure = [], 0, 0, _Apici(testo), {}
    coppie: dict[int, int] | None = None
    query: tuple[list, list, list] | None = None  # sensitive values of the query strings
    idx = _Indice(testo)
    n = len(testo)
    prossimi: list = [False] * len(specie)  # False = to search, None = finished
    visti: set[tuple[int, int]] = set()
    da = [0] * len(specie)  # two kinds on the same name (`--token=`): each has its own turn
    while True:
        mp, scelta = None, -1
        for i, (pre_i, _, _) in enumerate(specie):
            m_i = prossimi[i]
            if m_i is False or (m_i is not None and m_i.start() < cerca):
                m_i = prossimi[i] = pre_i.search(testo, max(da[i], cerca))
            if m_i is not None and (mp is None or m_i.start() < mp.start()):
                mp, scelta = m_i, i
        if mp is None:
            break
        _, regex, tipo = specie[scelta]
        assegna = tipo == "assegna"
        s, v = mp.start(), mp.end()
        da[scelta], prossimi[scelta] = s + 1, False
        if tipo == "struttura":  # list or object under a sensitive key
            if coppie is None:
                coppie = _coppie_parentesi(testo)
            c = coppie.get(v)
            if c is None:
                if mp.group("ap") != '"' or mp.group("sep") != ":":
                    continue  # outside JSON only a closed structure; the rest goes to the assignments
                c = n - 1  # JSON not closed (target cut): up to the end
            # a sensitive query string inside the structure (`key: [ ?t=]X`) whose value goes beyond the
            # bracket: the query rule runs later and would no longer see it. If the query name is also a
            # sensitive name (`?token=`), the next pass reads `token=<mascherato>` plus the pasted text as a
            # single word: it is done right away
            if query is None:
                query = ([], [], [])
                for mq in _QUERY_RE.finditer(testo):
                    if _query_sub(mq) != mq.group(0):
                        query[0].append(mq.start("val"))
                        query[1].append(mq.end())
                        query[2].append(_NOME_INTERO_RE.fullmatch(unquote(mq.group("nome"))) is not None)
            iq = bisect_right(query[0], c) - 1
            if iq >= 0 and query[1][iq] >= c + 1:
                fq = query[1][iq]
                if query[2][iq]:
                    if "assegna" not in parole:
                        parole["assegna"] = _Parole(testo, "assegna")
                    fq = max(fq, parole["assegna"].fine(fq))
                c = fq - 1
            if v < pos:
                if c + 1 > pos:
                    _estendi(fuori)
                    pos = c + 1
                continue
            # `cerca` does not move: the triggers inside (flag, curl, assignments, an apostrophe that opens a
            # segment) are still read and, if their value goes beyond the closing bracket, they lengthen
            # the mask
            fuori.append(testo[pos:v] + MASK)
            pos = c + 1
            continue
        # JSON member (`"password": "$x"`, name and colon): the value is a literal, a `$` does not make it a variable
        lett = assegna and mp.group("nq") is not None and mp.group("sep") == ":"
        if tipo == "assegna" and mp.group("nome").startswith("--"):
            mf = _FLAG_PRE_RE.match(testo, mp.start("nome"))
            if mf and mf.end() == v:  # `--token=`: read by the flag kind, which is wider
                continue
        # same value already seen: `"token: ` and `token: ` in the same kind are read once;
        # `--token=` of two kinds, the second only if the first has not already covered it
        if (scelta, v) in visti or ((-1, v) in visti and v < pos):
            continue
        visti.update(((scelta, v), (-1, v)))
        serie = idx.chiusura_serie(v) if assegna and testo.startswith("\\\\", v) else None
        if serie and testo.startswith(MASK, v + serie[0]):
            continue  # already masked one pass earlier
        if serie and (serie[1] == v + serie[0] or (not lett and _RIF_VAR.match(testo, v + serie[0]) is not None)
                      or _PAROLE_AUTH.match(testo, v + serie[0], serie[1])):
            # variable, empty or authentication: as before the nested-JSON grammar (the other grammars). With a
            # `continue` the closing would depend on the next unit, which another grammar can change: one unit
            # per pass and no fixed point (time grid)
            serie = None
        if serie:  # value between equal runs of backslashes, at any depth
            L, c = serie
            if v < pos:
                if c + L > pos:
                    _estendi(fuori)
                    pos = c + L
                continue
            fuori.append(testo[pos:v + L] + MASK)
            pos = cerca = c
            continue
        json_annidato = assegna and testo.startswith(("\\\"", "\\'"), v)
        if json_annidato:
            m = regex.match(testo, s)
            if not m or m.group("parola") is not None or not (m.group("v1") or m.group("v2")):
                continue  # empty value (`\"\"`): the word stays to the other kinds
            if v < pos:  # inside an already masked word
                if m.end() > pos:
                    _estendi(fuori)
                    pos = m.end()
                continue
            # the name may sit inside an already masked value and the value after it
            # (`--password = \"abc\"`): write from `pos`, never the name a second time
            nuova_json = _assegna_json(m)
            if nuova_json == m.group(0):  # variable or already masked: the names inside still count
                continue
            fuori.append(testo[pos:v] + nuova_json[v - s:])
            pos = cerca = m.end()
            continue
        gramm = "flag" if tipo == "curl" else tipo
        if gramm not in parole:
            parole[gramm] = _Parole(testo, gramm)
        parola = parole[gramm]
        if v < pos:  # name inside an already masked word: it counts only if the value goes beyond
            e = parola.fine(v)
            if e > pos:
                _estendi(fuori)
                pos = e
            continue
        q = apici.a(v)
        if q is not None:
            c = chiusure.get(apici.cambi)
            if c is None:
                if q == "'":
                    c = testo.find("'", v)
                else:
                    mc = _CHIUDE_DOPPI.match(testo, v)
                    c = mc.end() - 1 if mc else -1
                chiusure[apici.cambi] = c
            fidato = c >= v and (c + 1 == n or testo[c + 1] in _DOPO_APICE or testo.startswith(MASK, c + 1))
            if fidato and c > v:
                ok = idx.completa(v, c, q, gramm)
                if _VERIFICA and ok != bool((_COMPLETA_DOPPI if q == '"' else _COMPLETA)[gramm].fullmatch(testo, v, c)):
                    DISACCORDI.append(("completa", testo, v, c))
                fidato = ok
            if fidato:
                if c > v and idx.resta(v, c, assegna, lett):  # variable or already masked: the names inside still count
                    if _VERIFICA and _parola_mascherata(testo[v:c], assegna, lett) is not None:
                        DISACCORDI.append(("resta", testo, v, c))
                    continue
                nuova = _parola_mascherata(testo[v:c], assegna, lett) if c > v else None
                if _VERIFICA and c > v and nuova is None:
                    DISACCORDI.append(("resta", testo, v, c))
                fuori.append(testo[pos:v] + (nuova or ""))
                pos = cerca = c
                # (b): the closing quote opens, for the word, a segment closed on the line. Only for the
                # apostrophe: a double quote does not come from prose. Only after a prose: the closing quote of a
                # real shell string closes the value, and the rest of the line stays readable
                d = _SEG_RIGA[q].match(testo, c) if q == "'" and apici.da_prosa() else None
                if d and d.end() - 1 > c:
                    dentro, e = testo[c + 1:d.end() - 1], d.end()
                    continua = e < n and testo[e] not in _DOPO_APICE and not testo.startswith(MASK, e)
                    # `' '` between two real strings (`'a=1' '--token=b'`) is not a segment of the value
                    if dentro and dentro != MASK and not (continua and dentro.isspace() and not apici.da_prosa()):
                        fuori.append(q + MASK)
                        pos = max(e, parola.fine(c)) if continua else e - 1
                elif c == v and apici.da_prosa():  # empty value and no quote after it on the line: the quote may open it
                    e = parola.fine(c)
                    if e > c + 1 and testo[c + 1:e] not in (MASK, MASK + q):
                        fuori.append(q + MASK)
                        pos = e
                continue
        e = parola.fine(v)
        if e == v:
            continue
        if idx.resta(v, e, assegna, lett):  # variable or already masked: it stays, and the names inside still count
            if _VERIFICA and _parola_mascherata(testo[v:e], assegna, lett) is not None:
                DISACCORDI.append(("resta", testo, v, e))
            continue
        nuova = _parola_mascherata(testo[v:e], assegna, lett)
        if nuova is None:
            if _VERIFICA:
                DISACCORDI.append(("resta", testo, v, e))
            continue
        fuori.append(testo[pos:v] + nuova)
        pos = e
    fuori.append(testo[pos:])
    return "".join(fuori)


# A sensitive key followed by a list or an object: `"password": ["A", "B"]`,
# `"db.password": {"v": "A"}`, `'password': [...]` (Python repr), `PASSWORD=[A,B]`, YAML
# `password: [A, B]`. Everything is masked, up to the bracket that closes it. The name is searched
# as in `_ASSEGNA_PRE` (a prefix like `db.` or `my ` stays out of the name); spaces and newlines
# without a cap, but each stretch of spaces follows one name only, so the search stays linear. In
# plain JSON (`name"` and colon) a structure that is not closed is masked up to the end of the
# text; elsewhere, only if it closes. Brackets are paired in a single pass with a stack, outside
# JSON strings. The search is a kind of `_sostituisci`: the triggers inside the structure still
# count. Reference (the tests compare it with `_CercaStruttura`, which gives the same answers):
_STRUTTURA_RE = re.compile(r"(?<![A-Za-z0-9_$\-])(?P<nome>" + _NOME_SENSIBILE
                           + r")(?P<ap>[\"']?)[ \t\r\n]*(?P<sep>[:=])[ \t\r\n]*(?=[\[{])", re.I)
_NOME_INTERO_RE = re.compile(r"(?<![A-Za-z0-9_$\-])(?:" + _NOME_SENSIBILE + r")", re.I)
_ANCORA_RE = re.compile(r"[:=][ \t\r\n]*(?=[\[{])")
# with re.I the class `[A-Za-z0-9_\-]` also takes the dotted/dotless I, long s and the Kelvin sign: same answers as the regex
_CAR_NOME = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-\u0130\u0131\u017f\u212a")


class _Trovata:
    __slots__ = ("_s", "_e", "_g")

    def __init__(self, s: int, e: int, ap: str, sep: str):
        self._s, self._e, self._g = s, e, {"ap": ap, "sep": sep}

    def start(self) -> int:
        return self._s

    def end(self) -> int:
        return self._e

    def group(self, nome: str) -> str:
        return self._g[nome]


class _CercaStruttura:
    """`_STRUTTURA_RE.search`, but starting from the colon or equals sign followed by a bracket
    (rare), and then backwards: spaces, quote, name. The full regex tries the name at every word
    start and cost about 25% of the pass on long families [own measurement]. Linear: each stretch
    of spaces lies between one name and one separator only, and the name is read backwards for at
    most `_NOME_MAX` characters (the whole name is the whole word)."""

    _NOME_MAX = 128

    def search(self, t: str, p: int):
        while True:
            m = _ANCORA_RE.search(t, p)
            if m is None:
                return None
            k = m.start()
            while k > p and t[k - 1] in " \t\r\n":
                k -= 1
            ap = t[k - 1] if k > p and t[k - 1] in "\"'" else ""
            e = k - len(ap)
            w = e
            while w > p and e - w <= self._NOME_MAX and t[w - 1] in _CAR_NOME:
                w -= 1
            if (e > w and e - w <= self._NOME_MAX and (w == 0 or t[w - 1] not in _CAR_NOME)
                    and _NOME_INTERO_RE.fullmatch(t, w, e)):
                return _Trovata(w, m.end(), ap, t[m.start()])
            p = m.end()


_CERCA_STRUTTURA = _CercaStruttura()


def _coppie_parentesi(s: str) -> dict[int, int]:
    """Position of `[` or `{` -> position of the bracket that closes it, outside JSON strings. A
    newline closes a string (JSON does not allow it inside): so an unpaired quote does not hide
    the rest of the text. A closing of the other kind empties the stack."""
    coppie, pila, in_str, esc = {}, [], False, False
    for i, ch in enumerate(s):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"' or ch == "\n":
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "[" or ch == "{":
            pila.append(i)
        elif ch == "]" or ch == "}":
            if pila and s[pila[-1]] == ("[" if ch == "]" else "{"):
                coppie[pila.pop()] = i
            else:
                pila.clear()
    return coppie


def _assegna_json(m: re.Match) -> str:
    for gv, apice, gc in (("v1", '\\"', "c1"), ("v2", "\\'", "c2")):
        v = m.group(gv)
        if v is None:
            continue
        lett = m.group("nq") is not None and m.group("sep") == ":"
        if not v or (not lett and _RIF_VAR.match(v)) or v.startswith(MASK) or _PAROLE_AUTH.match(v):
            return m.group(0)
        return m.group("pre") + apice + MASK + m.group(gc)
    return m.group(0)



def _taglia(s: str) -> str:
    if len(s) <= MAX_INGRESSO:
        return s
    # also drop a token cut in half: it would not stay recognisable
    s = s[:MAX_INGRESSO]
    fine = len(s)
    while fine > 0 and fine > MAX_INGRESSO - 4000 and (s[fine - 1].isalnum() or s[fine - 1] in "_-./+="):
        fine -= 1
    return s[:fine] + "…"


def maschera(testo: object) -> str:
    """Return `testo` with the secrets masked. None -> empty string.

    Repeats the pass until the text stops changing: a second pass can only cover more, so the
    fixed point is the most covered result, and whoever masks old rows again (local database,
    copies) gets the same text."""
    if testo is None:
        return ""
    s = testo if isinstance(testo, str) else str(testo)
    if not s:
        return s
    s = _taglia(s)
    giri = _GIRI_MAX_CORTI if len(s) <= _CORTO else _GIRI_MAX
    for _ in range(giri):
        nuovo = _giro(s)
        if nuovo == s:
            return s
        s = nuovo
    global NON_CONVERGENTI
    if _giro(s) != s:
        NON_CONVERGENTI += 1
        print("maschera: fixed point not reached after %d passes (text of %d characters)" % (giri, len(s)),
              file=sys.stderr)
        s = _maschera_header(s)  # the header rule waits for a fixed point: here it runs anyway
    return s


_GIRI_MAX = 6
# On malformed text that already contains `<mascherato>`, a cascade of masks advances one piece
# per pass, and the passes grow with the length (from 24 to 381 passes between 500 and 8,000
# characters for the worst unit of 4,000 random ones [own measurement]). Up to `_CORTO`
# characters, i.e. every stored target or URL (2,000 plus the ellipsis), the passes go up to
# `_GIRI_MAX_CORTI`: masking old rows again always finds the fixed point. Beyond, `_GIRI_MAX` keeps
# the time linear; the hook cuts to 2,000 after the mask.
_CORTO = 2048
_GIRI_MAX_CORTI = 300
# Consistency checks for the tests: with `_VERIFICA` the jumping answers of `_Indice` are compared
# with the earlier regexes, and every difference ends up in `DISACCORDI`.
_VERIFICA = False
DISACCORDI: list = []
# Texts that still change after `_GIRI_MAX` passes: only the number, never the text.
NON_CONVERGENTI = 0


def _un_giro(s: str) -> str:
    s = _PRIVATE_KEY_RE.sub(MASK, s)
    s = _TOKEN_RE.sub(MASK, s)
    s = _JWT_RE.sub(MASK, s)
    s = _URL_USERINFO_RE.sub(lambda m: m.group(1) + MASK + "@", s)
    s = _BEARER_RE.sub(lambda m: m.group(1) + MASK, s)
    s = _COOKIE_RE.sub(lambda m: m.group(1) + MASK, s)
    # structures are a kind of `_sostituisci`: nothing is removed first, so the curl word and every
    # trigger inside a masked list still count
    specie = [(_CERCA_STRUTTURA, None, "struttura"), (_FLAG_PRE_RE, _FLAG_RE, "flag")]
    if re.search(r"\bcurl\b", s):
        specie.append((_CURL_PRE_RE, _CURL_RE, "curl"))
    specie.append((_ASSEGNA_PRE_RE, _ASSEGNA_RE, "assegna"))
    s = _sostituisci(specie, s)  # a single pass: a name inside a masked value still counts
    s = _QUERY_RE.sub(_query_sub, s)
    s = _EMAIL_RE.sub(lambda m: "<email>@" + m.group(1), s)
    return s


def _giro(s: str) -> str:
    """One pass. The second reading of the headers runs only once the other rules no longer
    change the text: its mask covers whole words and would hide a name they still look for."""
    nuovo = _un_giro(s)
    return nuovo if nuovo != s else _maschera_header(s)


def e_file_env(percorso: object) -> bool:
    """True if the path is an environment file (`.env`, `.env.local`, `x.env`)."""
    if not percorso:
        return False
    return bool(_ENV_RE.search(str(percorso).strip().rstrip("/")))


if __name__ == "__main__":  # command-line filter: stdin -> masked stdout
    sys.stdout.write(maschera(sys.stdin.read()))
