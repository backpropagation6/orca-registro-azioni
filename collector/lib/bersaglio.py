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
import re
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
_NOME_ENV_RE = re.compile(r"""[^\s<>|&;()=:]*\.env(?:\.[\w.-]+)?(?![\w-])""")
# Any construct that can write: a redirection (`>`, `>>`, `>|`, `&>`), a heredoc, or a command that
# writes or moves files. Deliberately broad: it is only ever combined with an environment-file name.
_SCRITTURA_RE = re.compile(
    r"""> | <<(?!<)
      | (?<![\w./-])(?:tee|cp|mv|install|ln|rsync|truncate)(?![\w.-])
      | (?<![\w./-])dd\b[^;&|\n]*\bof=
      | (?<![\w./-])(?:sed|perl|ruby|awk|gawk|ed|ex|vi|vim|python[\d.]*|node)(?![\w.-])""",
    re.X)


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
    senza_dir = re.sub(r"[^\s<>|&;()`${}=:]*/(?=[^\s/<>|&;()`${}])", "", piatto)
    if _SCRITTURA_RE.search(piatto) or _SCRITTURA_RE.search(senza_dir):
        return SEGNAPOSTO_ENV
    return cmd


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
        cmd = inp["command"] if isinstance(inp["command"], str) else " ".join(map(str, inp["command"]))
        ridotto = riduci_comando_env(cmd)
        # URLs come from the reduced text: a URL inside what is written to an environment file is content
        return ridotto, [(u, None) for u in urls + trova_url(ridotto)]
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
