"""Tests for lib/bersaglio.py: writes to environment files keep only the file name (Codex review, finding 4)."""
import importlib.util
import unittest
from pathlib import Path

import _isolate  # noqa: F401  (must come first)

LIB = Path(__file__).resolve().parents[1] / "lib"
spec = importlib.util.spec_from_file_location("bersaglio", LIB / "bersaglio.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)

VALORE = "Unique" + "Secret123"


def bers(cmd):
    return B.bersaglio_e_url("Bash", {"command": cmd})


class EnvWriteTest(unittest.TestCase):
    def check(self, cmd, name, tail=""):
        target, urls = bers(cmd)
        self.assertNotIn(VALORE, target, cmd)
        self.assertIn(B.SEGNAPOSTO_ENV, target, cmd)
        self.assertEqual(urls, [], cmd)
        if tail:
            self.assertIn(tail, target)

    def test_redirection(self):
        self.check("printf 'CUSTOM=" + VALORE + "\\n' > .env", ".env")
        self.check("echo CUSTOM=" + VALORE + " >> ./config/.env.local", ".env.local")
        self.check('echo CUSTOM=' + VALORE + ' > "prod.env"', "prod.env")

    def test_tee_and_pipeline(self):
        self.check("echo CUSTOM=" + VALORE + " | tee -a .env", ".env")
        self.check("cd app && printf %s " + VALORE + " | tee .env && npm start", ".env")

    def test_grouped_loops_and_odd_destinations(self):
        for cmd, name in (('{ echo "A=1"; echo "B=' + VALORE + '"; } > .env', ".env"),
                          ("( echo A=1; echo B=" + VALORE + " ) > .env", ".env"),
                          ("for i in 1 2; do echo B=" + VALORE + "; done > .env", ".env"),
                          ("echo B=" + VALORE + " >| .env", ".env"),
                          ("echo B=" + VALORE + ' > "my dir/.env"', ".env"),
                          ("echo B=" + VALORE + " > 'my dir/prod.env' && ls", "prod.env"),
                          ("echo B=" + VALORE + " &> .env", ".env"),
                          ("echo B=" + VALORE + " 2>> app.env", "app.env")):
            target, urls = bers(cmd)
            self.assertNotIn(VALORE, target, cmd)
            self.assertIn(B.SEGNAPOSTO_ENV, target, cmd)

    def test_tee_options_and_quoted_heredoc_delimiters(self):
        # second Codex pass, finding 2
        for cmd, name in (("printf 'C=" + VALORE + "' | tee -- .env", ".env"),
                          ("echo " + VALORE + " | tee -a -- .env", ".env"),
                          ("echo " + VALORE + " | tee --append .env.local", ".env.local"),
                          ("echo " + VALORE + " | tee out.log .env", ".env")):
            target, urls = bers(cmd)
            self.assertNotIn(VALORE, target, cmd)
            self.assertIn(B.SEGNAPOSTO_ENV, target, cmd)
        for head, delim in (("cat > .env <<'ENV-END'", "ENV-END"), ('cat > .env <<"EOF"', "EOF"),
                            ("cat > .env <<-EOF", "EOF"), ("cat <<'a.b' > .env", "a.b"),
                            ("tee .env <<END_OF.TXT", "END_OF.TXT")):
            target, urls = bers(head + "\nA=https://example.com/" + VALORE + "\n" + delim + "\nls -la")
            self.assertNotIn(VALORE, target, head)
            self.assertEqual(urls, [], head)

    def test_heredoc_fails_closed(self):
        # third Codex pass, finding 1: continued header, a body line that merely contains the delimiter,
        # exact terminator, tab-indented terminator; the whole command goes and no URL is extracted
        body = "CUSTOM=https://example.com/" + VALORE
        for cmd in ("cat <<'ENV-END' \\\n> .env\n" + body + "\nENV-END",
                    "cat > .env <<EOF\nA=1\n EOF\n" + body + "\nEOF",
                    "cat > .env <<EOF\nA=1\nEOF \n" + body + "\nEOF",
                    "cat <<-EOF > .env\n\tA=1\n\tEOF\n" + body + "\nEOF",
                    "cat <<EOF > out.txt\nsee .env\n" + body + "\nEOF"):
            target, urls = bers(cmd)
            self.assertNotIn(VALORE, target, cmd)
            self.assertEqual(urls, [], cmd)
            self.assertTrue(target == B.SEGNAPOSTO_ENV, cmd)
        # a heredoc that has nothing to do with environment files is left alone
        plain = "cat <<EOF > notes.txt\nhello\nEOF\nls"
        self.assertEqual(bers(plain)[0], plain)

    def test_class_is_closed(self):
        # fourth Codex pass, finding A: one rule for the whole class (continuations, quotes, every writer)
        secret = "CUSTOM=https://example.com/" + VALORE
        cases = [
            ("printf '%s' '" + secret + "' > \\\n.env", ".env"),  # redirection continued on the next line
            ("printf '%s' '" + secret + "' \\\n  > \\\n  .env", ".env"),
            ("printf %s " + VALORE + " > '.env'", ".env"),
            ('printf %s ' + VALORE + ' > ".env"', ".env"),
            ("printf %s " + VALORE + " > .e''nv", ".env"),
            ("printf %s " + VALORE + " &> .env", ".env"),
            ("printf %s " + VALORE + " >& .env", ".env"),
            ("printf %s " + VALORE + " > out.txt && cp out.txt .env", ".env"),
            ("echo " + VALORE + " > out.txt; mv out.txt prod.env", "prod.env"),
            ("echo " + VALORE + " > /tmp/x; install -m 600 /tmp/x app/.env.local", ".env.local"),
            ("sed -i 's/A=1/A=" + VALORE + "/' .env", ".env"),
            ("sed -i.bak 's/A=1/A=" + VALORE + "/' .env", ".env"),
            ("sed -Ei 's/A=1/A=" + VALORE + "/' .env", ".env"),
            ("sed --in-place 's/A=1/A=" + VALORE + "/' .env", ".env"),
            ("perl -pi -e 's/A=1/A=" + VALORE + "/' .env", ".env"),
            ("dd if=/dev/stdin of=.env <<< " + VALORE, ".env"),
            ("dd of='.env' if=x # " + VALORE, ".env"),
            ("echo " + VALORE + " | tee -a .env", ".env"),
            ("cat <<EOF > .env\n" + secret + "\nEOF", ".env"),
            ("echo " + VALORE + " && cat x > y; ln -sf z .env", ".env"),
            ("rsync -a src " + VALORE + ":.env", ".env"),
        ]
        for cmd, name in cases:
            target, urls = bers(cmd)
            self.assertNotIn(VALORE, target, cmd)
            self.assertEqual(target, B.SEGNAPOSTO_ENV, cmd)
            self.assertEqual(urls, [], cmd)

    def test_path_qualified_and_wrapped_writers(self):
        # fifth Codex pass, finding 1
        secret = "CUSTOM=https://example.com/" + VALORE
        for w in ("/usr/bin/tee", "./tee", "../bin/tee", "env tee", "/usr/bin/env tee", "command tee",
                  "busybox tee", "sudo tee", "sudo -u root /usr/bin/tee", "exec tee", "xargs tee", "t\\ee",
                  "'/usr/bin/tee'", '"./tee"', "nice -n 5 /opt/x/bin/tee"):
            cmd = "printf '%s' '" + secret + "' | " + w + " .env"
            target, urls = bers(cmd)
            self.assertEqual((target, urls), (B.SEGNAPOSTO_ENV, []), cmd)
        for w in ("/bin/cp a", "/bin/mv a", "/usr/bin/install a", "/bin/ln -s a", "/usr/bin/rsync a",
                  "/usr/bin/truncate -s0", "/usr/bin/sed -i " + VALORE, "/usr/bin/perl -pi -e " + VALORE,
                  "/usr/bin/env sed -i " + VALORE, "/bin/dd if=" + VALORE + " of="):
            cmd = w + " .env"
            self.assertEqual(bers(cmd)[0], B.SEGNAPOSTO_ENV, cmd)
        # a directory that is merely called tee is not a writer
        self.assertEqual(bers("cat /opt/tee/notes .env")[0], "cat /opt/tee/notes .env")

    def test_editors_and_interpreters_are_writers_whatever_the_options(self):
        # sixth Codex pass: attached backup suffixes and clustered options must not matter
        for w in ("sed -iBAK 's/A/" + VALORE + "/'", "sed -i.bak 's/A/" + VALORE + "/'",
                  "sed -E -i 's/A/" + VALORE + "/'", "sed -n 1p", "sed --in-place=.b s/a/" + VALORE + "/",
                  "perl -piBAK -e 's/A/" + VALORE + "/'", "perl -pi.bak -e 's/A/" + VALORE + "/'",
                  "perl -e 'print " + VALORE + "'", "ruby -i.bak -pe '$_=\"" + VALORE + "\"'",
                  "ruby -e 'puts 1'", "awk -i inplace '{print \"" + VALORE + "\"}'", "gawk 1",
                  "python3 -c 'print(1)'", "python3.12 x.py", "node -e '1'", "/usr/bin/sed -iBAK s/a/b/",
                  "env perl -piBAK -e s/a/b/", "vim -c wq", "ed -s"):
            for cmd in (w + " .env", w + " ./app/.env.local"):
                self.assertEqual(bers(cmd), (B.SEGNAPOSTO_ENV, []), cmd)
        # the same words without an environment file are left alone
        for cmd in ("sed -iBAK s/a/b/ notes.txt", "perl -pi.bak -e 1 x.txt", "node app.js", "ls .envrc | sed s/a/b/"):
            self.assertEqual(bers(cmd)[0], cmd)

    def test_placeholder_is_constant(self):
        # fifth Codex pass, finding 2: nothing of the command, in particular of the content, survives
        for cmd in ("printf '%s' 'CUSTOM=" + VALORE + ".env' > .env",
                    "echo " + VALORE + ".env.local | tee x.env",
                    "echo " + VALORE + ".env > /a/b/" + VALORE + ".env",
                    "cat > " + VALORE + ".env <<EOF\n" + VALORE + ".env\nEOF"):
            target, urls = bers(cmd)
            self.assertEqual((target, urls), (B.SEGNAPOSTO_ENV, []), cmd)
            self.assertNotIn(VALORE, target)
            self.assertNotIn("Secret", target)
        self.assertEqual(B.SEGNAPOSTO_ENV, "<scrittura su file di ambiente>")

    def test_multiline_quoted_content(self):
        target, _ = bers("printf 'A=1\nB=" + VALORE + "\n' > .env\nls -la")
        self.assertNotIn(VALORE, target)
        self.assertEqual(target, B.SEGNAPOSTO_ENV)  # the whole command goes

    def test_url_inside_written_content_is_not_extracted(self):
        target, urls = bers("echo 'API=https://example.com/x?k=" + VALORE + "' > .env")
        self.assertNotIn(VALORE, target)
        self.assertEqual(urls, [])

    def test_heredoc_still_reduced(self):
        target, _ = bers("cat > .env <<'EOF'\nA=" + VALORE + "\nEOF")
        self.assertNotIn(VALORE, target)

    def test_other_commands_untouched(self):
        for cmd in ("echo 'a;b' > notes.txt; echo ok", "sed -i s/a/b/ notes.txt", "cp a.txt b.txt", "ls .env.d",
                    "sed -n 1p .envrc", "cat \\\nnotes.txt", "git status && ls .envrc", "cat .env.example | wc -l"):
            self.assertEqual(bers(cmd)[0], cmd)
        target, urls = bers("curl https://example.com/a > out.html")
        self.assertEqual((target, urls), ("curl https://example.com/a > out.html", [("https://example.com/a", None)]))


class HostInversoTest(unittest.TestCase):
    """host_inverso feeds the indexed host search of the panel; it must match hostInverso in src/worker.ts."""

    def test_cases(self):
        for url, atteso in [
            ("https://a.example.com/p?q=1", "com.example.a"),
            ("http://example.com", "com.example"),
            ("example.com/", "com.example"),
            ("  HTTPS://Example.com#x  ", "com.Example"),
            ("https://example.com:8080/x", "com:8080.example"),  # port stays on its label, as in the query
            ("https://<mascherato>@example.com/x", "com.<mascherato>@example"),
            ("file:///etc/hosts", ""),
            ("", ""),
        ]:
            self.assertEqual(B.host_inverso(url), atteso, url)


if __name__ == "__main__":
    unittest.main()

class ComandoRidottoTest(unittest.TestCase):
    """Default: a shell command is stored as program names and operators (lib/bersaglio.py)."""

    def setUp(self):
        import os
        vecchio = os.environ.pop(B.ENV_COMANDO_INTERO, None)
        if vecchio is not None:
            self.addCleanup(os.environ.__setitem__, B.ENV_COMANDO_INTERO, vecchio)

    def test_cases(self):
        A = B.ALTRO
        for cmd, atteso in [
            ("git push origin main", f"git push {A}"),
            ("curl -u alice:" + VALORE + " https://x.it/a | jq .k > out.json 2>&1", f"curl {A} | jq {A}"),  # gitleaks:allow (fake credential)
            ("cd /repo && npm install && npm test", f"cd {A} && npm install && npm test"),
            ("API_KEY=" + VALORE + " python3 script.py --token " + VALORE, f"python3 {A}"),
            ("sudo -u root env FOO=1 timeout 5 /usr/bin/git status", f"sudo env timeout git status {A}"),
            ('echo "a; ' + VALORE + '" ; ls -la', f"echo {A} ; ls {A}"),
            ("cat > notes.txt <<EOF\n" + VALORE + "\nrm -rf /\nEOF\necho done", f"cat {A} ; echo {A}"),
            ("echo '" + VALORE, "<comando: " + str(len("echo '" + VALORE)) + " car.>"),
            ("ls\n\nls", "ls ; ls"),
            ("$EDITOR " + VALORE, A),
            ("ls 2>/dev/null >&2 | wc -l", f"ls {A} | wc {A}"),
            ("printf x > .env", B.SEGNAPOSTO_ENV),
        ]:
            self.assertEqual(B.comando_da_salvare(cmd), atteso, cmd)
            self.assertNotIn(VALORE, B.comando_da_salvare(cmd), cmd)

    def test_final_review_cases(self):
        """Final review (11 Dec 2026), findings 1, 4 and 6: groups, continuations, words shaped
        like a token, heredoc bodies with an apostrophe, very long commands."""
        A = B.ALTRO
        H = "Zq9" + "x" * 29  # shaped like a token the mask does not know
        h = H.lower()
        for cmd, atteso in [
            (f"KEYS=({h})", A),
            (f"export T=$({h})", f"export {A}"),
            (f"arr+=({h})", f"arr {A}"),
            (f"(({h}))", A),
            (f"tee >({h})", f"tee {A}"),
            (f"x=$($({h}))", A),
            (f"mycli login \\\n  --user bob \\\n  {h}", f"mycli {A}"),
            ("docker run \\\n  -e K=v \\\n  img", f"docker run {A}"),
            (f"sudo {H}", f"sudo {A}"),
            (f"x=1 {H}", A),
            (f"git {h}", f"git {A}"),
            ("(cd /repo && make build)", f"( cd {A} && make build )"),
            ("ls;(cd a && ls)", f"ls ; ( cd {A} && ls )"),
            ("diff <(ls a) <(ls b)", f"diff {A}"),
            ("cat > nota.md <<'EOF'\nL'agente scrive " + h + "\nEOF\nls -la", f"cat {A} ; ls {A}"),
            ("cat <<-FINE\n\t" + h + "\n\tFINE\ngit status", f"cat {A} ; git status"),
            ('cat <<<"' + h + '" && ls', f"cat {A} && ls"),
            ("cat <<EOF\n" + h + "\nnever closed", f"cat {A}"),
        ]:
            self.assertEqual(B.comando_da_salvare(cmd), atteso, repr(cmd))
            self.assertNotIn(h, B.comando_da_salvare(cmd).lower(), repr(cmd))
        lungo = "echo " + "a" * B._LUNGHEZZA_MAX
        self.assertEqual(B.comando_da_salvare(lungo), f"<comando: {len(lungo)} car.>")

    def test_targeted_reread_cases(self):
        """Targeted re-read (11 Dec 2026), N5: reserved words, arithmetic with `<<`, a comment
        with an apostrophe and options before the subcommand keep the command readable."""
        A = B.ALTRO
        h = "zq9" + "x" * 29
        for cmd, atteso in [
            (f"if [ -f {h} ]; then git push origin main; fi", f"if {A} ; then git push {A} ; fi"),
            (f"for f in {h}; do python3 $f; done", f"for {A} ; do python3 {A} ; done"),
            ("echo $((1<<3))\ngit push", f"echo {A} ; git push"),
            (f"echo $(( a << {h} ))\nls", f"echo {A} ; ls"),
            (f"ls # it's {h}", "ls"),
            (f"git -C /{h} status", f"git {A}"),
            (f"case $1 in start) systemctl start {h};; esac", f"case {A} ) systemctl start {A} ; esac"),
        ]:
            self.assertEqual(B.comando_da_salvare(cmd), atteso, repr(cmd))
            self.assertNotIn(h, B.comando_da_salvare(cmd), repr(cmd))

    def test_third_round_cases(self):
        """Targeted re-read (11 Dec 2026), third round: an option before the subcommand hides the
        rest, a `<<` of an unknown form stores only the length, comments are dropped only outside
        quotes, arithmetic is not blanked on a line with a quote, `case` patterns are hidden."""
        A = B.ALTRO
        s = "segretissimo"
        for cmd, atteso in [
            (f"vercel --token {s} deploy", f"vercel {A}"),
            (f"docker --password {s} login", f"docker {A}"),
            (f"npm --otp {s} publish", f"npm {A}"),
            (f"echo 'x\n# ' \"y\nz ' w\n{s}\n# \"\nls # it's", f"echo {A} ; ls"),
            (f"echo '((' ; cat <<EOF ; echo '))'\n{s}\nEOF", f"echo {A}"),
            (f"case $x in a) :;; {s}) :;; esac", f"case {A} ) {A} ; {A} ) {A} ; esac"),
            (f"case $x in\n a|{s}) echo;;\n *) ls;;\nesac\ngit push", f"case {A} ) echo ; {A} ) ls ; esac ; git push"),
        ]:
            self.assertEqual(B.comando_da_salvare(cmd), atteso, repr(cmd))
        for cmd in [f"cat <<EO\"F\"\n{s}\nEOF\nls", f"cat <<E\\OF\n{s}\nEOF\nls", f"cat <<END!\n{s}\nEND!\nls",
                    f"cat <<$'EOF'\n{s}\nEOF\nls", f'echo "a<<{s}"; ls',
                    # fourth re-read, B2: a quoted delimiter that goes on is not a delimiter bash uses
                    f"cat <<'EO'F > f\nEO\n{s} rotate\nEOF", f'cat <<"EOF"x\n{s}\nEOFx']:
            self.assertEqual(B.comando_da_salvare(cmd), f"<comando: {len(cmd)} car.>", repr(cmd))

    def test_hostile_commands_stay_fast(self):
        import time
        env_nome = "." + "env"
        for cmd in ["(" * 1_000_000, '"' + "a" * 1_000_000, "a" * 200_000 + env_nome, "dd " * 70_000 + env_nome,
                    "cat <<EOF\n" + "x y\n" * 130_000 + "EOF\nls",
                    "".join(f"cat <<E{i}\n" for i in range(4_000)) + "x\n" * 4_000]:
            migliore = min(self._tempo(time, cmd) for _ in range(3))
            self.assertLess(migliore, 1.0, repr(cmd[:12]))

    @staticmethod
    def _tempo(time, cmd):
        t = time.perf_counter()
        B.bersaglio_e_url("Bash", {"command": cmd})
        return time.perf_counter() - t

    def test_urls_still_come_from_the_whole_command(self):
        target, urls = B.bersaglio_e_url("Bash", {"command": "curl -s https://api.example.com/x?q=1 | jq ."})
        self.assertEqual(target, f"curl {B.ALTRO} | jq {B.ALTRO}")
        self.assertEqual([u for u, _ in urls], ["https://api.example.com/x?q=1"])

    def test_whole_command_on_request(self):
        import os
        os.environ[B.ENV_COMANDO_INTERO] = "1"
        try:
            self.assertEqual(B.comando_da_salvare("git push origin main"), "git push origin main")
        finally:
            del os.environ[B.ENV_COMANDO_INTERO]

