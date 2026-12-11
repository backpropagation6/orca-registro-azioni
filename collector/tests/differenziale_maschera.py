"""Random comparison of `maschera` with an earlier copy of `lib/maschera.py`.

Not part of the test suite (no `test_` prefix). Usage, from the repository root:

    mkdir /tmp/vecchio && for f in maschera.py secret-patterns.grep; do
        git show origin/main:collector/lib/$f > /tmp/vecchio/$f; done
    python3 -I collector/tests/differenziale_maschera.py /tmp/vecchio/maschera.py SEED N

Prints how many random commands show a secret that the earlier copy hid, and the first ones.
Commands with a grep-like program are left out of that count (there `-H` takes no header and
the next word is a pattern, kept on purpose). For every command it also checks that the new
output does not change when masked again, that masking converges, and that with the masks
removed the output is a subsequence of the input.
"""
import importlib.util as u
import random
import re
import sys
from pathlib import Path


def carica(nome, path):
    sp = u.spec_from_file_location(nome, path)
    m = u.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def sottosequenza(piccola: str, grande: str) -> bool:
    it = iter(grande)
    return all(c in it for c in piccola)


vecchio = carica("maschera_vecchia", sys.argv[1])
M = carica("maschera_nuova", Path(__file__).resolve().parents[1] / "lib" / "maschera.py")
S = "Sk9q" + "Zr" * 6
PEZZI = ["curl ", "grep ", "-H", " ", "-H ", "-sH ", "--header", "=", "'", '"', "X-Tok", ":", " ", S, "$T", "\\",
         "\n", ";", "|", "Accept", "Bearer ", M.MASK, "a b", "(", "`", "rg ", "x=1 ", "https://x.it/?token=", ".",
         "  ", "--token ", "--password=", "api_key=", "token='", "$'", "Cookie: ", "-u ", "KEY=", '"password": ']
GREP = re.compile(r"(?<![\w-])(?:[efzu]?grep|rg|ag|ack)(?![\w-])")
random.seed(int(sys.argv[2]))
peggio = []
for _ in range(int(sys.argv[3])):
    t = "".join(random.choice(PEZZI) for _ in range(random.randint(3, 14)))
    prima = M.NON_CONVERGENTI
    o, n = vecchio.maschera(t), M.maschera(t)
    if M.NON_CONVERGENTI > prima:
        peggio.append(("non convergent", t))
    elif S not in o and S in n and not GREP.search(t):
        peggio.append(("shown", t))
    elif M.maschera(n) != n:
        peggio.append(("not idempotent", t))
    elif not sottosequenza(n.replace(M.MASK, ""), t):
        peggio.append(("not a subsequence", t))
print(len(peggio))
for x in peggio[:12]:
    print(repr(x))
