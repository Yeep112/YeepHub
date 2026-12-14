"""推 pending 之前的檢查（tools/prepush.py，v0.9.1）：用暫存的 git repo 模擬 GitHub，不連網。"""
import importlib.util
import json
import os
import shutil
import subprocess
import unittest

from tests.helpers import ROOT, tempdir, write

GIT = shutil.which("git")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_TERMINAL_PROMPT="0")


def load():
    spec = importlib.util.spec_from_file_location("yh_prepush", os.path.join(ROOT, "tools", "prepush.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(cwd, *args):
    p = subprocess.run([GIT, *args], cwd=cwd, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if p.returncode:
        raise RuntimeError(p.stdout)
    return p.stdout.strip()


def commit(work, version, msg):
    write(os.path.join(work, "release.json"), json.dumps({"version": version}))
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", msg)


@unittest.skipUnless(GIT, "沒有 git")
class PrepushTest(unittest.TestCase):
    def setUp(self):
        self.p = load()
        os.environ.update({k: ENV[k] for k in ENV if k.startswith("GIT_")})

    def world(self, d):
        origin = os.path.join(d, "origin.git")
        git(d, "init", "--bare", "-q", origin)
        work = os.path.join(d, "work")
        git(d, "init", "-q", work)
        git(work, "checkout", "-q", "-b", "main")
        commit(work, "0.9.0", "v0.9.0")
        git(work, "remote", "add", "origin", origin)
        git(work, "push", "-q", "origin", "main", "main:pending")
        git(work, "fetch", "-q", "origin")
        return origin, work

    def test_same_version_as_main_is_refused(self):
        with tempdir() as d:
            _o, work = self.world(d)
            write(os.path.join(work, "fix.txt"), "x")
            commit(work, "0.9.0", "fix on the released version")
            problems = self.p.check(work, log=lambda *_: None)
            self.assertTrue(any("main 已經是 v0.9.0" in x and "v0.9.1" in x for x in problems), problems)
            commit(work, "0.9.1", "bump")
            self.assertEqual(self.p.check(work, log=lambda *_: None), [])

    def test_must_sit_on_latest_pending(self):
        with tempdir() as d:
            origin, work = self.world(d)
            other = os.path.join(d, "other")
            git(d, "clone", "-q", origin, other)
            git(other, "checkout", "-q", "pending")
            commit(other, "0.9.1", "another chat")
            git(other, "push", "-q", "origin", "HEAD:pending")
            write(os.path.join(work, "mine.txt"), "x")
            commit(work, "0.9.2", "mine, not rebased")
            problems = self.p.check(work, log=lambda *_: None)
            self.assertTrue(any("rebase origin/pending" in x for x in problems), problems)
            git(work, "rebase", "-q", "-X", "theirs", "origin/pending")
            self.assertEqual(self.p.check(work, log=lambda *_: None), [])
