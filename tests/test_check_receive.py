"""tools/check_receive.py：推完 pending、叫使用者收之前確認 Yeep Hub 的收更新真的能用（使用者 2026-12-14）。不連網（假的 Net）。"""
import json
import unittest

from tools import check_receive
from yeephub import config
from yeephub.net import NetError


class FakeNet:
    def __init__(self, version="9.9.9", ci="success", rel="ahead", bat=True, main="aaa"):
        self.version, self.ci, self.rel, self.bat, self.main = version, ci, rel, bat, main

    def refs(self, repo):
        return {"main": self.main, "pending": "bbb"}

    def raw(self, repo, sha, path, timeout=15):
        if path.endswith(".bat"):
            if not self.bat:
                raise NetError("404")
            return b"@echo off\r\n"
        if path.endswith(".json"):
            return json.dumps({"version": self.version}).encode()
        return f'VERSION = "{self.version}"\n__version__ = "{self.version}"\n'.encode()

    def raw_json(self, repo, sha, path, timeout=15):
        return {"version": self.version, "ci": {"result": "passed" if self.ci == "success" else self.ci}}

    def check_runs(self, repo, sha):
        state = {"success": ("completed", "success"), "running": ("in_progress", None),
                 "failure": ("completed", "failure")}[self.ci if self.ci in ("success", "running", "failure") else "success"]
        return [{"name": "Windows", "status": state[0], "conclusion": state[1]}]

    def compare(self, repo, base, head):
        return self.rel


class HeadNet(FakeNet):
    """v0.27.0：會回答預設分支的假 Net。"""
    def __init__(self, head="main", **kw):
        super().__init__(**kw)
        self.head = head

    def default_branch(self, repo):
        if self.head is NetError:
            raise NetError("沒有網路")
        return self.head


class CheckReceiveTest(unittest.TestCase):
    def app(self, aid="magictool"):
        return config.find(config.load(), aid)

    def test_ready_wait_bad(self):
        self.assertEqual(check_receive.check(self.app(), FakeNet())[0], "ready")
        self.assertEqual(check_receive.check(self.app(), FakeNet(ci="running"))[0], "wait")
        st, why = check_receive.check(self.app(), FakeNet(ci="failure"))
        self.assertEqual(st, "bad")
        st, why = check_receive.check(self.app(), FakeNet(rel="diverged"))
        self.assertEqual(st, "bad")
        self.assertIn("main", why)
        st, why = check_receive.check(self.app(), FakeNet(bat=False))
        self.assertEqual(st, "bad")
        self.assertIn("收更新.bat", why)

    def test_already_released(self):
        st, _ = check_receive.check(self.app(), FakeNet(main="bbb"))       # pending 就是 main：發佈過了
        self.assertEqual(st, "none")

    def test_tallomi_update_package(self):
        self.assertEqual(check_receive.check(self.app("tallomi"), FakeNet(ci="no_cloud"))[0], "ready")

    def test_main_exit_code(self):
        lines = []
        self.assertEqual(check_receive.main(["magictool"], net=FakeNet(), out=lines.append), 0)
        self.assertIn("✓ 可以收", lines[0])
        self.assertEqual(check_receive.main(["magictool"], net=FakeNet(ci="failure"), out=lines.append), 1)


class DefaultBranchTest(unittest.TestCase):
    """v0.27.0：預設分支不是 main 要說（2026-12-20 YeepHub 的預設分支被設成 pending）。"""
    def app(self, aid="magictool"):
        return config.find(config.load(), aid)

    def test_parse(self):
        from yeephub.net import parse_default_branch
        data = (b"001e# service=git-upload-pack\n0000"
                b"0155" + b"a" * 40 + b" HEAD\x00multi_ack side-band-64k symref=HEAD:refs/heads/pending agent=git/github\n")
        self.assertEqual(parse_default_branch(data), "pending")
        self.assertIsNone(parse_default_branch(b"0000"))
        self.assertIsNone(parse_default_branch(None))

    def test_wrong_default_is_bad(self):
        st, why = check_receive.check(self.app(), HeadNet(head="pending"))
        self.assertEqual(st, "bad")
        self.assertIn("預設分支", why)
        self.assertIn("main", why)
        st, _ = check_receive.check(self.app(), HeadNet(head="pending", main="bbb"))   # 沒有待收也要說
        self.assertEqual(st, "bad")

    def test_main_or_unknown_is_fine(self):
        self.assertEqual(check_receive.check(self.app(), HeadNet(head="main"))[0], "ready")
        self.assertEqual(check_receive.check(self.app(), HeadNet(head=None))[0], "ready")
        self.assertEqual(check_receive.check(self.app(), HeadNet(head=NetError))[0], "ready")   # 讀不到就跳過

    def test_tallomi_not_checked(self):
        self.assertEqual(check_receive.check(self.app("tallomi"), HeadNet(head="pending", ci="no_cloud"))[0], "ready")


if __name__ == "__main__":
    unittest.main()
