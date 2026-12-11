"""Test isolation, imported first by every test module.

The test suite must never touch the real home of whoever runs it: it points HOME and every
state path at a temporary folder, drops Orca variables, and puts a fake `launchctl` first in
PATH. The fake only writes a marker file, so a test can prove that nothing ever called it.
"""
import os
import stat
import tempfile

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
if not os.environ.get("REGISTRO_TEST_HOME"):
    ROOT = tempfile.mkdtemp(prefix="registro-test-home-")
    os.environ["REGISTRO_TEST_HOME"] = ROOT
    os.environ["HOME"] = ROOT
    os.environ["REGISTRO_AZIONI_HOOK_DIR"] = os.path.join(ROOT, "hook-state")
    os.environ["REGISTRO_AZIONI_DB"] = os.path.join(ROOT, "state", "azioni.db")
    os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(ROOT, "claude-config")
    # The older tests check what the mask does to whole commands: they run with the whole command
    # stored. The reduced form (the default) has its own tests, which drop this variable.
    os.environ["REGISTRO_AZIONI_COMANDO_INTERO"] = "1"
    for k in list(os.environ):
        if k.startswith("ORCA_"):
            del os.environ[k]
    STUBS = os.path.join(ROOT, "stubs")
    os.makedirs(STUBS)
    MARKER = os.path.join(ROOT, "launchctl-was-called")
    stub = os.path.join(STUBS, "launchctl")
    with open(stub, "w") as f:
        f.write('#!/bin/sh\necho "$@" >> "%s"\nexit 0\n' % MARKER)
    os.chmod(stub, stat.S_IRWXU)
    os.environ["PATH"] = STUBS + os.pathsep + os.environ.get("PATH", "")
    os.environ["REGISTRO_TEST_LAUNCHCTL_MARKER"] = MARKER

ROOT = os.environ["REGISTRO_TEST_HOME"]
MARKER = os.environ["REGISTRO_TEST_LAUNCHCTL_MARKER"]
assert os.path.realpath(os.path.expanduser("~")) == os.path.realpath(ROOT), "HOME isolation failed"
