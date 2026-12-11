"""Random comparison of `riassumi_comando` with an earlier copy of `lib/bersaglio.py`.

Not part of the test suite (no `test_` prefix). Usage, from the repository root:

    mkdir /tmp/vecchio && for f in bersaglio.py maschera.py destinazione.py secret-patterns.grep; do
        git show <commit>:collector/lib/$f > /tmp/vecchio/$f; done
    python3 -I collector/tests/differenziale_bersaglio.py /tmp/vecchio/bersaglio.py SEED N

Prints how many random commands show a secret that the earlier copy hid, and the first ones.
Two secrets: a word shaped like a token (never shown anywhere) and a short word that always
follows `--token`; the short one counts only where the documented rule does not show a word
(a program name or a subcommand: after an operator, a reserved word that starts a command,
`{`, `(`, a wrapper such as `sudo`, or a tool with subcommands).
"""
import importlib.util as u
import random
import sys
from pathlib import Path


def carica(nome, path):
    sp = u.spec_from_file_location(nome, path)
    m = u.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


vecchio = carica("bersaglio_vecchio", sys.argv[1])
nuovo = carica("bersaglio_nuovo", Path(__file__).resolve().parents[1] / "lib" / "bersaglio.py")
S = "segretissimo"
T = "Zq9" + "x" * 29
PEZZI = ["git ", "-C ", "--token ", "--token " + S + " ", T + " ", "status ", "; ", "&& ", "| ", "\n", "if ",
         "then ", "fi ", "case ", "in ", ") ", ";; ", "esac ", "do ", "done ", "for ", "# ", "it's ", "'", '"',
         "$((", "))", "<<", "EOF", "<<-", "\\", "cat ", "echo ", "(", "$(", "{ ", "} ", "x=1 ", "sudo ",
         "docker ", "<<<", "a|", "*) ", "-sH ", "2>&1 ", "> f "]
PROGRAMMA_DOPO = {"", ";", "&&", "||", "|", "&", "(", ")", "{", "if", "then", "else", "elif", "do", "while",
                  "until", "!"}
random.seed(int(sys.argv[2]))
peggio = []
for _ in range(int(sys.argv[3])):
    t = "".join(random.choice(PEZZI) for _ in range(random.randint(2, 16)))
    o, n = vecchio.riassumi_comando(t), nuovo.riassumi_comando(t)
    for v in (S, T):
        if v in o or v not in n:
            continue
        toks = n.split()
        prima = toks[toks.index(v) - 1] if toks.index(v) else ""
        if v == S and (prima in PROGRAMMA_DOPO or prima in nuovo._CON_SOTTOCOMANDO or prima in nuovo._INVOLUCRI):
            continue
        peggio.append((t, o, n))
print(len(peggio))
for x in peggio[:8]:
    print(repr(x))
