"""Tests for lib/destinazione.py, the shared safe-destination helper (fifth Codex pass, finding 3)."""
import importlib.util
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import _isolate  # noqa: F401  (must come first)

COLLECTOR = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("destinazione", COLLECTOR / "lib" / "destinazione.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
FLAG = os.O_RDWR | os.O_CREAT


class DestinazioneTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-dest-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def refused(self, path, fragment):
        with self.assertRaises(D.DestinoNonSicuro) as cm:
            os.close(D.apri_destinazione(path, FLAG))
        self.assertIn(fragment, str(cm.exception))

    def test_intermediate_symlink_in_an_open_folder_is_refused(self):
        # shared (0777, replaceable by anyone) / alias -> protected folder / state / azioni.db
        safe = self.tmp / "protected"
        (safe / "state").mkdir(parents=True, mode=0o700)
        os.chmod(safe, 0o700)
        shared = self.tmp / "shared"
        shared.mkdir()
        os.chmod(shared, 0o777)
        (shared / "alias").symlink_to(safe)
        self.refused(shared / "alias" / "state" / "azioni.db", "writable by group or others without the sticky bit")
        self.assertEqual(list((safe / "state").iterdir()), [])
        # the same link in a folder only we can write to is fine (/var -> /private/var on macOS works the same)
        mine = self.tmp / "mine"
        mine.mkdir(mode=0o700)
        (mine / "alias").symlink_to(safe)
        fd, reale = D.apri_destinazione(mine / "alias" / "state" / "azioni.db", FLAG, con_percorso=True)
        os.close(fd)
        self.assertEqual(reale, str(safe / "state" / "azioni.db"))  # the path to give SQLite has no link

    def test_relative_link_with_parent_steps_is_validated(self):
        (self.tmp / "a" / "b").mkdir(parents=True, mode=0o700)
        (self.tmp / "real" / "s").mkdir(parents=True, mode=0o700)
        os.symlink("../../real", self.tmp / "a" / "b" / "go")
        fd, reale = D.apri_destinazione(self.tmp / "a" / "b" / "go" / "s" / "x.db", FLAG, con_percorso=True)
        os.close(fd)
        self.assertEqual(reale, str(self.tmp / "real" / "s" / "x.db"))
        # a link whose target walks through an open folder is refused
        wide = self.tmp / "wide"
        wide.mkdir()
        (wide / "inner" / "s").mkdir(parents=True, mode=0o700)
        os.chmod(wide, 0o777)
        os.symlink(str(wide / "inner"), self.tmp / "a" / "b" / "go2")
        self.refused(self.tmp / "a" / "b" / "go2" / "s" / "x.db", "without the sticky bit")

    def test_final_folder_symlink_parent_steps_and_foreign_names(self):
        real = self.tmp / "real"
        real.mkdir(mode=0o700)
        (self.tmp / "link").symlink_to(real)
        self.refused(self.tmp / "link" / "x.db", "symlink")
        self.refused(str(real) + "/../real/x.db", "'..'")
        (real / "f.db").symlink_to(self.tmp / "elsewhere")
        self.refused(real / "f.db", "symlink")
        (real / "sub").write_text("x")
        self.refused(real / "sub" / "x.db", "not a directory")

    def test_hard_link_mode_and_truncate(self):
        d = self.tmp / "d"
        d.mkdir(mode=0o700)
        other = self.tmp / "other"
        other.write_text("keep")
        os.chmod(other, 0o644)
        os.link(other, d / "a")
        self.refused(d / "a", "hard link")
        with self.assertRaises(D.DestinoNonSicuro):
            os.close(D.apri_destinazione(d / "a", os.O_WRONLY | os.O_CREAT | os.O_TRUNC))
        self.assertEqual((other.read_text(), other.stat().st_mode & 0o777), ("keep", 0o644))
        # truncation happens after the checks
        (d / "b").write_text("old")
        os.close(D.apri_destinazione(d / "b", os.O_WRONLY | os.O_CREAT | os.O_TRUNC))
        self.assertEqual((d / "b").read_text(), "")
        self.assertEqual(stat.S_IMODE((d / "b").stat().st_mode), 0o600)

    def test_ingest_swap_through_intermediate_link_never_touches_the_other_database(self):
        # the review's scenario at the program level: shared (0777) / alias -> protected / state / azioni.db
        safe = self.tmp / "protected"
        (safe / "state").mkdir(parents=True, mode=0o700)
        os.chmod(safe, 0o700)
        victim = self.tmp / "victim.db"
        con = sqlite3.connect(victim)
        con.execute("CREATE TABLE t (x)")
        con.commit()
        con.close()
        os.chmod(victim, 0o644)
        before = victim.read_bytes()
        shared = self.tmp / "shared"
        shared.mkdir()
        os.chmod(shared, 0o777)
        (shared / "alias").symlink_to(safe)
        env = {**os.environ}
        p = subprocess.run([sys.executable, str(COLLECTOR / "ingest.py"), "--db",
                            str(shared / "alias" / "state" / "azioni.db"),
                            "--claude-dir", str(self.tmp / "c"), "--codex-dir", str(self.tmp / "x"),
                            "--codex-index", str(self.tmp / "none.jsonl"), "--orca-db", str(self.tmp / "none.db")],
                           capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertEqual((victim.read_bytes(), stat.S_IMODE(victim.stat().st_mode)), (before, 0o644))
        self.assertEqual(list((safe / "state").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
