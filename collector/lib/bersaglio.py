#!/usr/bin/env python3
# Independent copy born from the author's private version on 10 Dec 2026; it diverges on purpose.
"""bersaglio.py: from a tool name and input to a readable target and the URLs it opens.

Used by `ingest.py` (transcript ingestion) and `hook.py` (PostToolUse hook): same rule,
same target. The target is NOT masked: whoever stores it goes through `maschera.py`.

Light on purpose (only `json`, `re` and `maschera.py`): the hook has a 50 ms budget.
Standard library only, Python 3.9.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
from pathlib import Path

_spec = importlib.util.spec_from_file_location("maschera", Path(__file__).with_name("maschera.py"))
_maschera_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_maschera_mod)
e_file_env = _maschera_mod.e_file_env

URL_RE = re.compile(r"""\b(?:https?|file)://[^\s"'<>`)\]}\\]+""")


STRUMENTI_BROWSER = {"navigate", "computer", "form_input", "javascript_tool", "javascript_exec", "browser_batch",
                     "tabs_create", "tabs_create_mcp", "preview_start", "find", "read_page"}


def pulisci_url(u: str) -> str:
    return u.rstrip(".,;:!?'\"")


def trova_url(testo: str) -> list[str]:
    return [pulisci_url(u) for u in URL_RE.findall(testo or "")]


def chiave_url(u: str) -> str:
    """Comparison form: no scheme and no trailing `/` (`https://x.it/a/` -> `x.it/a`)."""
    return re.sub(r"^[A-Za-z][A-Za-z0-9+.-]{0,20}://", "", (u or "").strip()).rstrip("/")


def host_inverso(u: str):
    """Host of `chiave_url(u)` with its labels reversed (`https://a.x.it/p` -> `it.x.a`); "" if none.

    Stored in `azioni_url.host_inv` and indexed: the panel finds the URLs of a host and of its
    subdomains with one range on the index (`it.x` and everything from `it.x.` to `it.x/`).
    Must match `hostInverso` in `src/worker.ts`."""
    h = re.split(r"[/?#]", chiave_url(u), maxsplit=1)[0]
    return ".".join(reversed(h.split("."))) if h else ""


def testo_di(contenuto) -> str:
    """Flat text of a message or result content (string, list of blocks)."""
    if contenuto is None:
        return ""
    if isinstance(contenuto, str):
        return contenuto
    if isinstance(contenuto, list):
        return "\n".join(testo_di(b) for b in contenuto)
    if isinstance(contenuto, dict):
        if "text" in contenuto and isinstance(contenuto["text"], str):
            return contenuto["text"]
        if "content" in contenuto:
            return testo_di(contenuto["content"])
        return ""
    return str(contenuto)


CHIAVI_VISIBILI = {
    "action", "name", "ref", "tabId", "tab_id", "coordinate", "scroll_direction", "scroll_amount",
    "server", "tool", "to", "cc", "bcc", "recipient", "recipients", "channel", "channel_id",
    "channel_name", "user_id", "subagent_type", "description", "model", "preset", "width", "height",
    "limit", "offset", "pattern", "query", "skill", "status", "mode", "method", "slug", "doc_id",
    "collection", "project", "projectId", "id", "path", "max_chars", "depth", "filter", "scope",
    "type", "intent", "glob", "output_mode", "timeout", "run_in_background", "foreground", "level",
    "lines", "search", "serverId", "colorScheme", "repeat", "duration", "zoom", "region",
}
MAX_VISIBILE = 160


def riassumi_input(inp: dict, cerca_url: bool = False) -> tuple[str, list[str]]:
    parti, urls = [], []
    for k, v in inp.items():
        if k in CHIAVI_VISIBILI and isinstance(v, (str, int, float, bool)) and len(str(v)) <= MAX_VISIBILE:
            parti.append(f"{k}={v}")
        elif k in CHIAVI_VISIBILI and isinstance(v, list) and all(isinstance(x, (int, float)) for x in v):
            parti.append(f"{k}={v}")
        elif isinstance(v, (dict, list)):
            s = json.dumps(v, ensure_ascii=False)
            parti.append(f"<{k}: {len(s)} car.>")
            if cerca_url:
                urls += trova_url(s)
        else:
            parti.append(f"<{k}: {len(str(v))} car.>")
            if cerca_url and isinstance(v, str):
                urls += trova_url(v)
    return " ".join(parti), urls


# An environment-file name anywhere in the text: `.env`, `.env.local`, `prod.env` (not `.envrc`).
# Only ever searched, never extracted: no prefix, so the search stays linear on a long word.
_NOME_ENV_RE = re.compile(r"""\.env(?:\.[\w.-]+)?(?![\w-])""")
# Any construct that can write: a redirection (`>`, `>>`, `>|`, `&>`), a heredoc, or a command that
# writes or moves files. Deliberately broad: it is only ever combined with an environment-file name.
_SCRITTURA_RE = re.compile(
    r"""> | <<(?!<)
      | (?<![\w./-])(?:tee|cp|mv|install|ln|rsync|truncate)(?![\w.-])
      | (?<![\w./-])(?:sed|perl|ruby|awk|gawk|ed|ex|vi|vim|python[\d.]*|node)(?![\w.-])""",
    re.X)
# The directory part of a word (`/usr/bin/tee` -> `tee`). Anchored at the start of a word and with
# `/` outside the repeated class, so a long word costs one scan.
_DIRECTORY_RE = re.compile(r"(?<![^\s<>|&;()`${}=:])(?:[^\s<>|&;()`${}=:/]*/)+(?=[^\s/<>|&;()`${}])")
# `dd ... of=` within one simple command, checked per segment so the time stays linear
_DD_RE = re.compile(r"(?<![\w./-])dd\b")
_OF_RE = re.compile(r"\bof=")


def _dd_scrive(testo: str) -> bool:
    for seg in re.split(r"[;&|\n]", testo):
        m = _DD_RE.search(seg)
        if m and _OF_RE.search(seg, m.end()):
            return True
    return False


SEGNAPOSTO_ENV = "<scrittura su file di ambiente>"  # a CONSTANT: never a piece of the command


def riduci_comando_env(cmd: str) -> str:
    """Command text without anything that could be written to an environment file.

    One fail-closed rule, no shell parsing (quotes, continuations, groups, heredoc bodies and
    terminators are too many ways to be wrong): backslash-newline continuations are joined, quotes and
    backslashes are dropped and the directory part of every word is cut (`/usr/bin/tee`, `./tee`,
    `env tee`, `sudo tee`, `busybox tee` all read as `tee`). If the command then names an environment
    file (`.env`, `.env.*`, `*.env`) AND holds any write construct (`>`, `>>`, `>|`, `&>`, `<<`, `tee`,
    `dd of=`, `cp`, `mv`, `install`, `ln`, `rsync`, `truncate`, or any editor or interpreter word: `sed`, `perl`, `ruby`, `awk`, `gawk`, `ed`, `ex`, `vi`, `vim`, `python`, `node`, with or without options), the WHOLE command
    becomes the constant `<scrittura su file di ambiente>`: no file name, no URL, no substring of the
    original (a name taken from the text could come from the content being written).
    Side effect, on purpose: a command that only READS such a file through one of these (`sed -n 1p .env`,
    `cat .env 2>&1`) is hidden too.
    Not covered: a name or a writer built at run time (`f=.e; ${f}nv`, `$(which tee)`, globs like
    `/usr/bin/t?e`), another language runtime not listed, and a destination held in a variable."""
    piatto = re.sub(r"\\\r?\n", "", cmd)
    piatto = re.sub(r"""['"\\]""", "", piatto)
    if not _NOME_ENV_RE.search(piatto):
        return cmd
    senza_dir = _DIRECTORY_RE.sub("", piatto)
    if any(_SCRITTURA_RE.search(t) or _dd_scrive(t) for t in (piatto, senza_dir)):
        return SEGNAPOSTO_ENV
    return cmd


# --------------------------------------------------------------------------- reduced commands
#
# By default the registry does not store a shell command as written: only the program names, a
# subcommand word for the tools in `_CON_SOTTOCOMANDO` (`git push`, `npm install`) and the
# operators between commands; every other word becomes `…`. Values, file names, quoted text and
# heredoc bodies are never stored, so a secret in a form the mask does not know is not stored
# either. URLs are still taken from the whole command (masked, as before). With
# REGISTRO_AZIONI_COMANDO_INTERO=1 in the environment the whole command is stored, masked.

ENV_COMANDO_INTERO = "REGISTRO_AZIONI_COMANDO_INTERO"
_OPERATORI = {";", "&&", "||", "|", "&", "|&", ";;", "(", ")", "\n"}
# wrappers whose next word is the real program, with their options that take a value
_INVOLUCRI = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U"}, "env": {"-u", "-C", "-S"},
    "command": set(), "exec": {"-a"}, "nice": {"-n"}, "nohup": set(), "time": set(),
    "timeout": {"-s", "-k"}, "xargs": {"-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a"},
}
_PUNTEGGIATURA = set(";&|()\n")
_CON_SOTTOCOMANDO = {
    "git", "gh", "npm", "pnpm", "yarn", "bun", "deno", "npx", "pip", "pip3", "uv", "poetry", "cargo", "go",
    "docker", "podman", "kubectl", "helm", "brew", "apt", "apt-get", "make", "terraform", "gcloud", "aws",
    "az", "systemctl", "launchctl", "orca", "claude", "codex", "supabase", "vercel", "firebase", "heroku",
}
_PAROLA_PROGRAMMA = re.compile(r"[A-Za-z0-9._+-]{1,40}")
_PAROLA_SOTTOCOMANDO = re.compile(r"[a-z][a-z0-9-]{0,24}")
_ASSEGNAZIONE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")
_DURATA = re.compile(r"[0-9.]+[smhd]?")
ALTRO = "\u2026"  # …


def comando_intero() -> bool:
    return os.environ.get(ENV_COMANDO_INTERO) == "1"


# a command longer than this, once heredoc bodies are dropped, is stored as its length only: the
# parse stays far below the 5 second timeout of the hook (test_bersaglio.py, hostile commands)
_LUNGHEZZA_MAX = 20_000
# `<<WORD`, `<<-WORD`, `<<'WORD'`, `<<"WORD"`, `<<\WORD`; not the here-string `<<<`
# (the delimiter, quoted or bare, must end the word: `$((1<<3))` and `"a<<b"` are not heredocs, and
# `<<'EO'F` or `<<"EOF"x`, whose delimiter goes on, are not recognized, so the `<<` count of
# `_senza_corpi_heredoc` fails and the whole command becomes `<comando: N car.>`)
_HEREDOC_RE = re.compile(r"""(?<!<)<<(?!<)(-?)[ \t]*(?:'([^'\n]{1,80})'|"([^"\n]{1,80})"|\\?([A-Za-z0-9_.-]{1,80}))(?=[\s;&|<>]|$)""")


def _senza_aritmetica(riga: str) -> str:
    """`riga` with each `(( … ))` blanked, so that `<<` inside arithmetic is not read as a
    heredoc; a line with a quote is left as is. One left-to-right pass with str.find: linear
    also on `((((…`."""
    if "<<" not in riga or "((" not in riga or "'" in riga or '"' in riga:
        return riga  # with a quote on the line `((` may be text: nothing is blanked
    pezzi, i = [], 0
    while True:
        a = riga.find("((", i)
        if a < 0:
            break
        b = riga.find("))", a + 2)
        if b < 0:
            break
        pezzi.append(riga[i:a])
        pezzi.append(" " * (b + 2 - a))
        i = b + 2
    pezzi.append(riga[i:])
    return "".join(pezzi)

# reserved words: shown, and the next word is again a command (`if x; then git push; fi`), except
# after `for`, `select`, `case` and `in`, where the next words are names and values
_RISERVATE_COMANDO = frozenset(("if", "then", "else", "elif", "do", "while", "until", "!", "{", "fi", "done", "esac", "}"))
_RISERVATE_NOMI = frozenset(("for", "select", "case", "in"))
_RISERVATE_CHIUSURA = frozenset(("fi", "done", "esac", "}"))
_PEZZI_OPERATORE = re.compile(r"\(\(|&&|\|\||;;|\|&|[;&|()\n]")


def _sembra_token(w: str) -> bool:
    """A word shaped like a key or a token: never shown, even where a program name goes."""
    return len(w) > 32 or (len(w) >= 16 and any(c.isdigit() for c in w))


_DOPPIO_MINORE_RE = re.compile(r"(?<!<)<<(?!<)")


def _senza_corpi_heredoc(cmd: str) -> str | None:
    """The command without heredoc bodies: each body line is dropped up to its terminator line
    (a terminator never found drops everything after the heredoc line). None when a line holds a
    `<<` that is not a heredoc this reader knows (`<<$'EOF'`, `<<EO"F"`, `"a<<b"`): its body
    could be read as commands, so the caller stores only the length."""
    out: list[str] = []
    attesi: list[tuple[bool, str]] = []
    k = 0                    # next terminator expected in `attesi` (an index: popping the front is quadratic)
    for riga in cmd.split("\n"):
        if k < len(attesi):
            dash, fine = attesi[k]
            r = riga.rstrip("\r")
            if (r.lstrip("\t") if dash else r) == fine:
                k += 1
            continue
        out.append(riga)
        senza_aritmetica = _senza_aritmetica(riga)  # `(( a << b ))`
        attesi = [(m.group(1) == "-", m.group(2) or m.group(3) or m.group(4))
                  for m in _HEREDOC_RE.finditer(senza_aritmetica)]
        if len(attesi) != len(_DOPPIO_MINORE_RE.findall(senza_aritmetica)):
            return None
        k = 0
    return "\n".join(out)


def _parole(testo: str, commenti: bool = False) -> list[str] | None:
    lex = shlex.shlex(testo, posix=True, punctuation_chars=";&|()\n")
    lex.whitespace = " \t\r"
    lex.commenters = "#" if commenti else ""  # shlex skips `#` inside quotes
    try:
        return list(lex)
    except ValueError:
        return None


def riassumi_comando(cmd: str) -> str:
    """Reduced form of a shell command: `curl -u a:b https://x | jq .k > out` -> `curl … | jq …`.

    Heredoc bodies are dropped before parsing, and a backslash-newline joins two lines. Groups
    whose content is not a command in the shown position (`$( )`, `=( )`, `<( )`, `>( )`,
    `(( ))`, `f()`) are hidden whole; a `(` where a command starts is a subshell and is read.
    A word shaped like a token is never shown. A command that does not parse (an open quote),
    or that is longer than `_LUNGHEZZA_MAX`, becomes `<comando: N car.>`."""
    senza_corpi = _senza_corpi_heredoc(cmd)
    if senza_corpi is None:
        return f"<comando: {len(cmd)} car.>"
    testo = re.sub(r"\\\r?\n", " ", senza_corpi)
    if len(testo) > _LUNGHEZZA_MAX:
        return f"<comando: {len(cmd)} car.>"
    parole = _parole(testo)
    if parole is None:
        # a comment with an apostrophe (`ls # it's`) does not parse: try again with shlex
        # reading comments (outside quotes only; a `#` inside a word also starts one there)
        parole = _parole(testo, commenti=True)
    if parole is None:
        return f"<comando: {len(cmd)} car.>"
    out: list[str] = []
    seg: list[str] = []      # what is shown of the current command
    nascosto = False         # some word of the current command is hidden
    stato = "inizio"         # inizio | dopo_involucro | sottocomando | argomenti
    prog = ""
    salta = False            # the next word is the target of a redirection, or the value of an option
    gruppo = 0               # depth of a hidden group
    prec: str | None = None  # previous word or operator piece
    casi = 0                 # depth of `case … esac`
    attesa_in = False        # after `case WORD`, waiting for `in`
    motivi = False           # reading the patterns of a `case` item, up to `)`: all hidden

    def chiudi():
        nonlocal seg, nascosto
        if nascosto and (not seg or seg[-1] != ALTRO):
            seg.append(ALTRO)
        if seg:
            out.append(" ".join(seg))
        seg, nascosto = [], False

    for i, w in enumerate(parole):
        if set(w) <= _PUNTEGGIATURA:
            for op in _PEZZI_OPERATORE.findall(w):
                if motivi and op in ("|", "(", "\n"):
                    prec = op
                    continue                   # `a|b)`, `(a)`, a newline before a pattern
                if motivi and op == ")":
                    motivi = False             # end of the patterns: the command of the item follows
                if gruppo:
                    gruppo += op.count("(") - op.count(")")
                    gruppo = max(gruppo, 0)
                    prec = op
                    continue
                inizio_comando = prec is None or (set(prec) <= _PUNTEGGIATURA and prec != ")")
                if op == "((" or (op == "(" and not inizio_comando):
                    gruppo, nascosto, salta = len(op), True, False
                    prec = op
                    continue
                if salta and op == "&":
                    prec = op
                    continue                   # `>&2`: still the redirection
                salta = False
                chiudi()
                out.append(";" if op == "\n" else op)
                stato, prog, prec = "inizio", "", op
                if op == ";;" and casi:
                    motivi = True              # the next item starts with its patterns
            continue
        if gruppo:
            nascosto, prec = True, w
            continue
        if motivi or (attesa_in and w == "in"):
            prec = w
            if w == "esac" and motivi:
                motivi, casi = False, casi - 1
                seg.append(w)
                stato = "argomenti"            # a closing word: only redirections may follow
                continue
            if attesa_in:
                attesa_in, motivi = False, True
            nascosto = True                    # a pattern of a `case` item, or the `in` before them
            continue
        prec = w
        if set(w) <= {"<", ">"}:
            salta, nascosto = True, True
            continue
        if w.isdigit() and i + 1 < len(parole) and set(parole[i + 1]) <= {"<", ">"}:
            continue                           # file descriptor of a redirection: `2>`
        if salta:
            salta = False
            continue
        if stato == "inizio" and w in _RISERVATE_COMANDO | _RISERVATE_NOMI:
            seg.append(w)
            # after `for`/`case`/`in` come names and values; after a closing word (`fi`, `done`,
            # `esac`, `}`) only redirections: in both cases nothing more is a command
            stato = "argomenti" if w in _RISERVATE_NOMI or w in _RISERVATE_CHIUSURA else "inizio"
            if w == "case":
                casi, attesa_in = casi + 1, True
            elif w == "esac" and casi:
                casi -= 1
            continue
        if stato in ("inizio", "dopo_involucro"):
            if stato == "dopo_involucro" and w.startswith("--") and "=" not in w:
                stato, nascosto = "argomenti", True  # a long option of a wrapper may take a value: all hidden
                continue
            if _ASSEGNAZIONE.match(w) or (stato == "dopo_involucro" and (w.startswith("-") or _DURATA.fullmatch(w))):
                nascosto = True
                salta = stato == "dopo_involucro" and w in _INVOLUCRI.get(prog, ())
                continue
            nome = w.rstrip("/").rsplit("/", 1)[-1]
            if not _PAROLA_PROGRAMMA.fullmatch(nome) or _sembra_token(nome):
                seg.append(ALTRO)
                stato = "argomenti"
                continue
            seg.append(nome)
            prog = nome
            stato = "dopo_involucro" if nome in _INVOLUCRI else (
                "sottocomando" if nome in _CON_SOTTOCOMANDO else "argomenti")
            continue
        if stato == "sottocomando" and w.startswith("-"):
            stato, nascosto = "argomenti", True  # an option before the subcommand may take a value: all hidden
            continue
        if stato == "sottocomando" and _PAROLA_SOTTOCOMANDO.fullmatch(w) and not _sembra_token(w):
            seg.append(w)
            stato = "argomenti"
            continue
        stato = "argomenti"
        nascosto = True
    chiudi()
    testo = " ".join(x for x in out if x)
    testo = re.sub(r"(?:\s*;)+\s*$", "", re.sub(r"^\s*(?:;\s*)+", "", testo))
    return re.sub(r"(?:\s*;\s*){2,}", " ; ", testo).strip() or f"<comando: {len(cmd)} car.>"


def comando_da_salvare(cmd: str) -> str:
    """Target of a shell command: environment-file writes reduced, then the reduced form unless
    REGISTRO_AZIONI_COMANDO_INTERO=1. Take URLs from `riduci_comando_env(cmd)`, not from this."""
    env = riduci_comando_env(cmd)
    if comando_intero() or env == SEGNAPOSTO_ENV:
        return env
    return riassumi_comando(env)


def bersaglio_e_url(strumento: str, inp) -> tuple[str, list[tuple[str, int | None]]]:
    """Readable target (not yet masked) and URLs opened by a call.

    Returns `(target, [(url, step)])`: `step` is the action index inside a
    `browser_batch`, otherwise None.
    """
    nome = str(strumento or "").split("__")[-1]
    browser = nome in STRUMENTI_BROWSER or "browser" in str(strumento or "").lower()
    if not isinstance(inp, dict):
        s = testo_di(inp) if not isinstance(inp, str) else inp
        return f"<input: {len(s)} car.>", [(u, None) for u in trova_url(s)]
    urls: list[str] = []
    for k in ("url", "uri", "href"):
        v = inp.get(k)
        if isinstance(v, str) and v and v not in ("back", "forward"):
            urls.append(pulisci_url(v))
    if nome == "browser_batch":
        parti, passi = [], []
        azioni = inp.get("actions") if isinstance(inp.get("actions"), list) else []
        for i, a in enumerate(azioni):
            if not isinstance(a, dict):
                continue
            sub_in = a.get("input") if isinstance(a.get("input"), dict) else {}
            sub_b, sub_p = bersaglio_e_url(str(a.get("name") or ""), sub_in)
            parti.append(f"{a.get('name')}({sub_b})")
            passi += [(u, i) for u, _ in sub_p]
        return "; ".join(parti), [(u, None) for u in urls] + passi
    if "command" in inp and isinstance(inp["command"], (str, list)):
        cmd = inp["command"] if isinstance(inp["command"], str) else shlex.join(map(str, inp["command"]))
        ridotto = riduci_comando_env(cmd)
        # URLs come from the reduced text: a URL inside what is written to an environment file is content
        return comando_da_salvare(cmd), [(u, None) for u in urls + trova_url(ridotto)]
    for k in ("file_path", "notebook_path", "path"):
        if isinstance(inp.get(k), str):
            p = inp[k]
            return (p + " [file di ambiente: solo il nome]" if e_file_env(p) else p), [(u, None) for u in urls]
    resto = {k: v for k, v in inp.items() if k not in ("url", "uri", "href")}
    riass, dal_testo = riassumi_input(resto, cerca_url=browser)
    urls += [u for u in dal_testo if u not in urls]
    if inp.get("url") or inp.get("uri") or inp.get("href"):
        primo = next((pulisci_url(inp[k]) for k in ("url", "uri", "href") if isinstance(inp.get(k), str)), "")
        return (primo + (" " + riass if riass else "")).strip(), [(u, None) for u in urls]
    return riass, [(u, None) for u in urls]
