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


class DeniedNet(FakeNet):
    """v0.52.0：讀不到測試結果（這個帳號沒有權限）。"""
    def check_runs(self, repo, sha):
        raise NetError("GitHub 回應 403（https://api.github.com/repos/x/y/check-runs）", status=403)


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
    def test_unreadable_is_unknown_not_bad(self):
        """v0.52.0：GitHub 不給讀（Daybook 403）→「查不到」，不要說不能收；也不能當成可以收。"""
        st, why = check_receive.check(self.app(), DeniedNet())
        self.assertEqual(st, "unknown")
        self.assertNotIn("https://", why)
        lines = []
        self.assertEqual(check_receive.main(["magictool"], net=DeniedNet(), out=lines.append), 3)
        self.assertIn("？ 查不到", lines[0])
        st, why = check_receive.with_pc((st, why), self.app(), {"magictool": {"version": "9.9.9", "can": True, "why": "", "failed": False}})
        self.assertEqual(st, "unknown")
        self.assertIn("你電腦上的 Yeep Hub 查到 v9.9.9：可以收", why)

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


class PcStateTest(unittest.TestCase):
    """v0.44.0：--state 把使用者電腦上的 Yeep Hub 狀態一起看（2026-12-23 Magic Tool v0.96.0：GitHub 說可以收、卡片說不能收）。"""
    WHY = "這一版上次在這台電腦沒收成（雲端測試過了，只有這台電腦上的測試沒過）"

    def state(self, version="9.9.9", can=False, failed="9.9.9", note=WHY):
        app = {"id": "magictool", "name": "Magic Tool", "pending": {"version": version, "can_receive": can, "note": note}}
        if failed:
            app["last_receive_failed"] = {"version": failed, "reason": "測試沒過"}
        return json.dumps({"hub": "Yeep Hub", "apps": [app, {"id": "magpie", "name": "Magpie", "pending": None}]}, ensure_ascii=False)

    def run_with(self, text, ids=("magictool",), **net):
        from tests.helpers import tempdir, write
        import os
        said = []
        with tempdir() as d:
            f = os.path.join(d, "state.json")
            write(f, text)
            code = check_receive.main(["--state", f] + list(ids), net=FakeNet(**net), out=said.append)
        return code, "\n".join(said)

    def test_failed_on_the_users_computer_means_no(self):
        code, said = self.run_with(self.state())
        self.assertEqual(code, 1)
        self.assertIn("✗", said)
        self.assertIn("只有這台電腦上的測試沒過", said)

    def test_new_version_or_ready_is_fine(self):
        code, said = self.run_with(self.state(version="9.9.8", failed="9.9.8"))
        self.assertEqual(code, 0)
        self.assertIn("還沒看到這一版", said)
        code, said = self.run_with(self.state(can=True, failed=None, note=""))
        self.assertEqual((code, "✓" in said), (0, True))
        self.assertNotIn("你電腦上", said)
        code, said = self.run_with(self.state(can=False, failed=None, note="另一邊正在收"))
        self.assertEqual(code, 0)                                   # 不是收失敗：等一下就好，只註明
        self.assertIn("另一邊正在收", said)

    def test_app_not_in_that_hub_yet(self):
        code, said = self.run_with(self.state(), ids=("lowtempanalysis",))
        self.assertEqual(code, 0)
        self.assertIn("清單裡還沒有這個軟體", said)

    def test_summary_text_works_too(self):
        lines = ["Yeep Hub：沒有待收", f"Magic Tool：待收 v9.9.9（疊了 2 版，從 v9.9.8）　雲端 success 全部通過　不能收：{self.WHY}　上次沒發佈：測試沒過：貼給 Claude",
                 "Magpie：待收 v9.9.9　雲端 success 全部通過　可以收"]
        for text in ("\n".join(lines), json.dumps(lines, ensure_ascii=False)):
            code, said = self.run_with(text, ids=("magictool", "magpie"))
            self.assertEqual(code, 1)
            self.assertIn("✗ 不能收　Magic Tool", said)
            self.assertIn("✓ 可以收　Magpie", said)

    def test_unreadable_state_stops(self):
        code, said = self.run_with("這不是狀態")
        self.assertEqual(code, 2)
        self.assertEqual(check_receive.main(["--state"], net=FakeNet(), out=lambda s: None), 2)

    def test_reminder_without_state(self):
        said = []
        check_receive.main(["magictool"], net=FakeNet(), out=said.append)
        self.assertIn("--state", said[-1])

    def test_hub_window_check_says_the_same(self):
        from unittest import mock
        from yeephub import demo, receivecheck
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        hub.exists = lambda p: True
        fail = {"why": {"key": "tests_local", "title": "只有這台電腦上的測試沒過", "next": "貼給 Claude"}}
        with mock.patch.object(receivecheck, "check", return_value=("ready", "v9.9.9：雲端測試 全部通過")):
            hub.receive_fail = lambda aid, pend=None: fail if aid == "magictool" and pend["version"] == "9.9.9" else None
            rows = {r["id"]: r for r in hub.receive_check(online=True)}
        self.assertEqual(rows["magictool"]["state"], "bad")
        self.assertIn("只有這台電腦上的測試沒過", rows["magictool"]["text"])
        self.assertEqual(rows["magpie"]["state"], "ready")


if __name__ == "__main__":
    unittest.main()
