"""Tests for collector/install.py. Everything uses a temporary CLAUDE_CONFIG_DIR and HOME.

launchctl is never run: a fake `launchctl` first in PATH (see _isolate.py) writes a marker file,
and the tests assert that the marker does not exist. The LaunchAgent is only ever dry-run.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _isolate  # noqa: F401  (must come first)

COLLECTOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(COLLECTOR))
INSTALL = COLLECTOR / "install.py"
HOOK = COLLECTOR / "hook.py"
OTHER = {"matcher": "Bash", "hooks": [{"type": "command", "command": "/opt/other/guard.sh", "timeout": 10}]}
BASE = {"theme": "dark", "permissions": {"allow": ["Read"]},
        "hooks": {"PreToolUse": [OTHER], "PostToolUse": [{"matcher": "Edit", "hooks": [
            {"type": "command", "command": "/opt/other/fmt.sh"}]}]}}


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-install-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = self.tmp / "claude-config"
        self.cfg.mkdir()
        self.settings = self.cfg / "settings.json"
        self.assertFalse(os.path.exists(_isolate.MARKER))

    def tearDown(self):
        self.assertFalse(os.path.exists(_isolate.MARKER), "launchctl was called")

    def run_install(self, *args, stdin=subprocess.DEVNULL, env=None):
        e = {**os.environ, "CLAUDE_CONFIG_DIR": str(self.cfg), "HOME": str(self.tmp / "home")}
        e.update(env or {})
        return subprocess.run([sys.executable, str(INSTALL), *args], capture_output=True, text=True,
                              stdin=stdin, env=e)

    def read(self):
        return json.loads(self.settings.read_text())

    def backups(self):
        return sorted(self.cfg.glob("settings.json.bak-*"))

    def ours(self, event):
        return [h for g in self.read()["hooks"][event] for h in g["hooks"] if str(HOOK) in h["command"]]



class InstallTest(_Base):
    def test_install_keeps_other_hooks_and_backs_up(self):
        self.settings.write_text(json.dumps(BASE, indent=2))
        p = self.run_install("--yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("+++", p.stdout, "diff not shown")
        cur = self.read()
        self.assertEqual(cur["theme"], "dark")
        self.assertEqual(cur["hooks"]["PreToolUse"], [OTHER])
        self.assertEqual(cur["hooks"]["PostToolUse"][0], BASE["hooks"]["PostToolUse"][0])
        for ev in ("PostToolUse", "PostToolUseFailure"):
            mine = self.ours(ev)
            self.assertEqual(len(mine), 1, ev)
            self.assertEqual((mine[0]["type"], mine[0]["timeout"], mine[0]["async"]), ("command", 5, True))
        groups = [g for g in cur["hooks"]["PostToolUse"] if g["matcher"] == "*"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(self.backups()), 1)
        self.assertEqual(json.loads(self.backups()[0].read_text()), BASE, "backup differs from the original")

    def test_idempotent_and_uninstall_restores(self):
        self.settings.write_text(json.dumps(BASE, indent=2))
        self.run_install("--yes")
        once = self.read()
        p = self.run_install("--yes")
        self.assertEqual(p.returncode, 0)
        self.assertEqual(self.read(), once)
        self.assertEqual(len(self.ours("PostToolUse")), 1)
        self.assertEqual(len(self.backups()), 1, "a no-op install must not write a backup")
        p = self.run_install("--uninstall", "--yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.read(), BASE, "uninstall did not restore the original settings")

    def test_uninstall_on_empty_start_leaves_no_hooks_key(self):
        self.settings.write_text(json.dumps({"theme": "dark"}))
        self.run_install("--yes")
        self.run_install("--uninstall", "--yes")
        self.assertEqual(self.read(), {"theme": "dark"})

    def test_uninstall_keeps_a_preexisting_empty_hooks_key(self):
        self.settings.write_text(json.dumps({"theme": "dark", "hooks": {}}))
        self.run_install("--yes")
        self.assertIn("PostToolUse", self.read()["hooks"])
        p = self.run_install("--uninstall", "--yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.read(), {"theme": "dark", "hooks": {}}, "the user's empty hooks key was removed")

    def test_uninstall_keeps_a_preexisting_empty_event_list(self):
        self.settings.write_text(json.dumps({"hooks": {"Stop": []}}))
        self.run_install("--yes")
        self.run_install("--uninstall", "--yes")
        self.assertEqual(self.read(), {"hooks": {"Stop": []}})

    def test_missing_settings_file_is_created_private(self):
        p = self.run_install("--yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.settings.stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(self.ours("PostToolUseFailure")), 1)
        self.assertEqual(self.backups(), [])

    def test_invalid_json_is_never_written(self):
        self.settings.write_text("{ not json")
        p = self.run_install("--yes")
        self.assertEqual(p.returncode, 1)
        self.assertEqual(self.settings.read_text(), "{ not json")
        self.assertEqual(self.backups(), [])

    def test_no_terminal_without_yes_writes_nothing(self):
        self.settings.write_text(json.dumps(BASE))
        p = self.run_install()
        self.assertEqual(p.returncode, 2)
        self.assertEqual(self.read(), BASE)
        self.assertEqual(self.backups(), [])

    def test_declined_writes_nothing(self):
        import install
        self.settings.write_text(json.dumps(BASE))
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.cfg)}), \
                mock.patch("sys.stdin.isatty", return_value=True), mock.patch("sys.stdout.isatty", return_value=True), \
                mock.patch("builtins.input", return_value="n"):
            rc = install.main([])
        self.assertEqual(rc, 3)
        self.assertEqual(self.read(), BASE)

    def test_dry_run_writes_nothing(self):
        self.settings.write_text(json.dumps(BASE))
        p = self.run_install("--dry-run", "--launchagent")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("+++", p.stdout)
        self.assertEqual(self.read(), BASE)
        self.assertEqual(self.backups(), [])
        if sys.platform == "darwin":
            self.assertIn("launchctl bootstrap", p.stdout)
            self.assertIn("<key>StartInterval</key>", p.stdout)
        self.assertFalse((self.tmp / "home" / "Library").exists(), "dry run created files")

    def test_yes_alone_never_installs_the_launchagent(self):
        p = self.run_install("--yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.tmp / "home" / "Library" / "LaunchAgents").exists())
        if sys.platform == "darwin":
            self.assertIn("LaunchAgent skipped", p.stdout)

    def test_launchagent_refused_when_home_is_not_the_account_home(self):
        p = self.run_install("--yes", "--launchagent")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.tmp / "home" / "Library" / "LaunchAgents").exists())

    def test_hook_command_roundtrip(self):
        import install
        cmd = install.hook_command()
        import shlex
        self.assertEqual(shlex.split(cmd)[1], str(HOOK))
        self.assertTrue(install.is_ours(cmd))
        self.assertFalse(install.is_ours("/usr/bin/python3 /elsewhere/hook.py"))


class CodexReviewTest(_Base):
    """Codex review of 11 Dec 2026, findings 6-10."""

    def run_main(self, *args):
        import install
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.cfg)}):
            return install.main(list(args))

    # 6: settings changed between the read and the write
    def test_concurrent_change_is_merged_not_overwritten(self):
        import install
        self.settings.write_text(json.dumps(BASE))
        denial = {"permissions": {"allow": ["Read"], "deny": ["Bash(rm:*)"]}}

        def foreign_edit(question, assume_yes):  # another program edits the file while we "ask"
            data = json.loads(self.settings.read_text())
            data.update(denial)
            self.settings.write_text(json.dumps(data))
            return True

        with mock.patch.object(install, "confirm", foreign_edit):
            rc = self.run_main()
        self.assertEqual(rc, 0)
        cur = self.read()
        self.assertEqual(cur["permissions"], denial["permissions"], "the concurrent change was lost")
        self.assertEqual(len(self.ours("PostToolUse")), 1)
        self.assertEqual(json.loads(self.backups()[0].read_text())["permissions"], denial["permissions"],
                         "the backup must hold the content that was replaced")
        self.assertEqual(list(self.cfg.glob("*.lock")), [], "lock file left behind")

    def test_change_right_before_the_rename_is_merged_once_and_aborts_if_it_keeps_changing(self):
        import install
        self.settings.write_text(json.dumps(BASE))
        calls = []

        def edit_once():
            if not calls:
                calls.append(1)
                data = json.loads(self.settings.read_text())
                data["theme"] = "light"
                self.settings.write_text(json.dumps(data))

        with mock.patch.object(install, "_prima_della_verifica", edit_once):
            self.assertEqual(self.run_main("--yes"), 0)
        self.assertEqual(self.read()["theme"], "light")
        self.assertEqual(len(self.ours("PostToolUse")), 1)

        for b in self.backups():
            b.unlink()
        self.settings.write_text(json.dumps(BASE))
        n = []

        def always_edit():
            n.append(1)
            self.settings.write_text(json.dumps({**BASE, "theme": "t%d" % len(n)}))

        with mock.patch.object(install, "_prima_della_verifica", always_edit):
            self.assertEqual(self.run_main("--yes"), 1)
        self.assertEqual(self.read(), {**BASE, "theme": "t%d" % len(n)}, "an aborted install must not write")
        self.assertEqual(list(self.cfg.glob("settings.json.*")), [], "temporary or lock files left behind")

    # 7: only the exact command is ours
    def test_foreign_command_with_our_path_as_argument_is_not_ours(self):
        import install
        foreign = {"type": "command", "command": "python3 /opt/audit.py " + str(HOOK)}
        self.assertFalse(install.is_ours(foreign["command"]))
        self.assertFalse(install.is_ours("/opt/wrapper " + str(HOOK)))
        self.assertFalse(install.is_ours("python3 " + str(HOOK) + " --extra"))
        self.assertTrue(install.is_ours("python3 " + str(HOOK)))
        start = {"hooks": {"PostToolUse": [{"matcher": "*", "hooks": [foreign]}]}}
        self.settings.write_text(json.dumps(start))
        self.assertEqual(self.run_main("--yes"), 0)
        mine = [h for g in self.read()["hooks"]["PostToolUse"] for h in g["hooks"] if h["command"] == install.hook_command()]
        self.assertEqual(len(mine), 1, "installation was skipped because of a foreign hook")
        self.assertIn(foreign, self.read()["hooks"]["PostToolUse"][0]["hooks"])
        self.assertEqual(self.run_main("--uninstall", "--yes"), 0)
        self.assertEqual(self.read(), start, "uninstall removed or kept the wrong entries")

    # 8: a symlinked settings.json is refused, nothing is replaced
    def test_symlinked_settings_is_refused(self):
        target = self.tmp / "shared.json"
        target.write_text(json.dumps(BASE))
        self.settings.symlink_to(target)
        for args in (("--yes",), ("--uninstall", "--yes"), ("--dry-run",)):
            p = self.run_install(*args)
            self.assertEqual(p.returncode, 1, args)
            self.assertIn("symlink", p.stderr)
        self.assertTrue(self.settings.is_symlink(), "the link was replaced")
        self.assertEqual(json.loads(target.read_text()), BASE)
        self.assertEqual(self.backups(), [])

    def test_installer_files_use_the_safe_destination_rules(self):
        # fourth Codex pass, finding B: lock, state record, backup and the settings folder
        self.settings.write_text(json.dumps(BASE))
        unrelated = self.tmp / "unrelated.txt"
        unrelated.write_text("keep")
        os.chmod(unrelated, 0o644)
        # a hard link planted as the lock file
        os.link(unrelated, self.settings.with_name("settings.json.lock"))
        p = self.run_install("--yes")
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("hard link", p.stderr)
        self.assertEqual((unrelated.read_text(), unrelated.stat().st_mode & 0o777), ("keep", 0o644))
        self.assertEqual(json.loads(self.settings.read_text()), BASE)
        self.settings.with_name("settings.json.lock").unlink()
        # a settings folder open to group/others
        os.chmod(self.cfg, 0o777)
        p = self.run_install("--yes")
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("writable by group or others", p.stderr)
        self.assertEqual(json.loads(self.settings.read_text()), BASE)
        self.assertEqual(self.backups(), [])
        os.chmod(self.cfg, 0o755)
        p = self.run_install("--yes")
        self.assertEqual(p.returncode, 0, p.stderr)

    # 10: uninstall gives back an event key that was there empty
    def test_uninstall_restores_a_preexisting_empty_hook_event(self):
        for start in ({"hooks": {"PostToolUse": []}},
                      {"theme": "dark", "hooks": {"PostToolUseFailure": [], "Stop": []}}):
            for b in self.backups():
                b.unlink()
            self.settings.write_text(json.dumps(start))
            self.assertEqual(self.run_main("--yes"), 0)
            self.assertEqual(len(self.ours("PostToolUse")), 1)
            self.assertEqual(self.run_main("--uninstall", "--yes"), 0)
            self.assertEqual(self.read(), start)

    def test_original_shape_is_recorded_per_install_cycle(self):
        # second Codex pass, finding 6: an older cycle must not decide what a later uninstall restores
        self.settings.write_text(json.dumps({}))
        self.assertEqual(self.run_main("--yes"), 0)
        self.assertEqual(self.run_main("--uninstall", "--yes"), 0)
        self.assertEqual(self.read(), {})
        self.assertEqual(list(self.cfg.glob("*.registro-azioni-state")), [], "state left after uninstall")
        later = {"hooks": {"PostToolUse": []}}
        self.settings.write_text(json.dumps(later))
        self.assertEqual(self.run_main("--yes"), 0)
        self.assertEqual(self.run_main("--uninstall", "--yes"), 0)
        self.assertEqual(self.read(), later, "the empty event added after the first cycle was not restored")
        # and the other way round: an empty key from an old cycle must not come back
        self.settings.write_text(json.dumps({"theme": "dark"}))
        self.assertEqual(self.run_main("--yes"), 0)
        self.assertEqual(self.run_main("--uninstall", "--yes"), 0)
        self.assertEqual(self.read(), {"theme": "dark"})

    # 9: the LaunchAgent is removed only if it points at this copy. launchctl is never run: subprocess is mocked.
    def test_launchagent_removal_checks_ownership(self):
        import plistlib
        import install
        plist = self.tmp / "agent.plist"
        mine = {"Label": install.LABEL, "ProgramArguments": [sys.executable, str(install.INGEST)]}
        other = {"Label": install.LABEL, "ProgramArguments": [sys.executable, "/other/clone/collector/ingest.py"]}
        for data, removed in ((mine, True), (other, False)):
            plist.write_bytes(plistlib.dumps(data))
            with mock.patch.object(install, "plist_path", lambda: plist), \
                    mock.patch.object(sys, "platform", "darwin"), \
                    mock.patch.object(install, "home_is_account_home", lambda: True), \
                    mock.patch.object(install.subprocess, "run") as run:
                install.launchagent_remove(False)
            self.assertEqual(plist.exists(), not removed)
            self.assertEqual(run.called, removed, "launchctl bootout must run only for our own agent")
        plist.write_text("not a plist")
        with mock.patch.object(install, "plist_path", lambda: plist), mock.patch.object(sys, "platform", "darwin"), \
                mock.patch.object(install.subprocess, "run") as run:
            install.launchagent_remove(False)
        self.assertTrue(plist.exists())
        self.assertFalse(run.called)

    def test_launchagent_install_does_not_replace_another_clones_agent(self):
        import plistlib
        import install
        plist = self.tmp / "Library" / "LaunchAgents" / "agent.plist"
        plist.parent.mkdir(parents=True)
        other = {"Label": install.LABEL, "ProgramArguments": [sys.executable, "/other/clone/collector/ingest.py"]}
        plist.write_bytes(plistlib.dumps(other))
        with mock.patch.object(install, "plist_path", lambda: plist), mock.patch.object(sys, "platform", "darwin"), \
                mock.patch.object(install, "home_is_account_home", lambda: True), \
                mock.patch.object(install.subprocess, "run") as run:
            install.launchagent_install(600, False, True, True)
        self.assertEqual(plistlib.loads(plist.read_bytes()), other)
        self.assertFalse(run.called)


class CodexHookTest(_Base):
    """--codex registers the hook in <CODEX_HOME>/hooks.json (PostToolUse only); --uninstall removes it."""

    def setUp(self):
        super().setUp()
        self.codex = self.tmp / "codex-home"
        self.codex.mkdir(mode=0o700)
        self.hooks = self.codex / "hooks.json"
        self.env = {"CODEX_HOME": str(self.codex)}

    def codex_ours(self):
        data = json.loads(self.hooks.read_text())
        return {ev: [h for g in lst for h in g["hooks"] if str(HOOK) in h["command"]]
                for ev, lst in data["hooks"].items()}

    def test_install_idempotent_and_uninstall_restores(self):
        prima = {"description": "mine", "hooks": {"PreToolUse": [OTHER]}}
        self.hooks.write_text(json.dumps(prima, indent=2))
        p = self.run_install("--yes", "--codex", env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("/hooks", p.stdout)
        data = json.loads(self.hooks.read_text())
        self.assertEqual(set(data), {"description", "hooks"}, "Codex refuses unknown top-level keys")
        self.assertEqual(data["hooks"]["PreToolUse"], [OTHER])
        mine = self.codex_ours()
        self.assertEqual(len(mine["PostToolUse"]), 1)
        self.assertNotIn("PostToolUseFailure", data["hooks"])
        self.assertEqual((mine["PostToolUse"][0]["timeout"], mine["PostToolUse"][0]["async"]), (5, True))
        self.assertEqual(len(self.ours("PostToolUseFailure")), 1, "Claude Code settings still written")
        once = self.hooks.read_text()
        self.assertEqual(self.run_install("--yes", "--codex", env=self.env).returncode, 0)
        self.assertEqual(self.hooks.read_text(), once, "second run changed hooks.json")
        p = self.run_install("--uninstall", "--yes", env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(self.hooks.read_text()), prima)

    def test_uninstall_goes_on_when_one_part_fails(self):
        """Final review (11 Dec 2026), finding 8: unreadable Claude settings do not keep the Codex hook."""
        self.assertEqual(self.run_install("--yes", "--codex", env=self.env).returncode, 0)
        self.settings.write_text("{ not json")
        p = self.run_install("--uninstall", "--yes", env=self.env)
        self.assertNotEqual(p.returncode, 0, "a failed part must give a non-zero exit")
        self.assertIn("Claude Code settings", p.stderr)
        self.assertNotIn("PostToolUse", json.loads(self.hooks.read_text()).get("hooks", {}),
                         "Codex hook left in place after the Claude part failed")
        self.assertEqual(self.settings.read_text(), "{ not json", "unreadable settings were changed")

    def test_new_hooks_file_and_no_codex_without_the_option(self):
        self.assertEqual(self.run_install("--yes", env=self.env).returncode, 0)
        self.assertFalse(self.hooks.exists(), "hooks.json written without --codex")
        p = self.run_install("--yes", "--codex", env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(self.codex_ours()["PostToolUse"]), 1)
        self.assertEqual(self.hooks.stat().st_mode & 0o777, 0o600)
        self.run_install("--uninstall", "--yes", env=self.env)
        self.assertNotIn("PostToolUse", json.loads(self.hooks.read_text()).get("hooks", {}))

    def test_missing_codex_folder_is_skipped(self):
        p = self.run_install("--yes", "--codex", env={"CODEX_HOME": str(self.tmp / "nope")})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("not found", p.stdout)
        self.assertFalse((self.tmp / "nope").exists())

    def test_dry_run_writes_nothing(self):
        p = self.run_install("--dry-run", "--codex", env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(self.hooks.exists())
        self.assertIn("hooks.json not written", p.stdout)

if __name__ == "__main__":
    unittest.main()
