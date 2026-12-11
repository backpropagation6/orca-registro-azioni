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
