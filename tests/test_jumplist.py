"""工作列右鍵選單（最近用過的軟體）和 YeepHub.pyw --open。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from tests.helpers import ROOT
from yeephub import APP_ID, demo, jumplist


class Done:
    def __init__(self, code=0, out=b"ok category 2 slots=10"):
        self.returncode, self.stdout = code, out


class RecentTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.root = demo.make(owner_mode=False)
        self.hub.store.section("opens").clear()     # 示範資料本來有「最近開過」兩個；這裡自己設

    def tearDown(self):
        demo.cleanup(self.root)

    def opened(self, aid, ago):
        self.hub.store.section("opens")[aid] = {"n": 1, "at": time.time() - ago}

    def test_newest_first_and_only_found_ones(self):
        self.opened("magpie", 30)
        self.opened("magictool", 10)
        self.opened("lowtempanalysis", 20)
        self.opened("yeephub", 1)                  # Yeep Hub 自己不放
        shutil.rmtree(self.hub.store.section("dirs")["lowtempanalysis"])   # 資料夾不見了：不放
        self.assertEqual([a["id"] for a in jumplist.recent(self.hub)], ["magictool", "magpie"])
        self.assertEqual(len(jumplist.recent(self.hub, limit=1)), 1)

    def test_spec(self):
        self.opened("inspectr", 5)
        sp = jumplist.spec(self.hub, exe=sys.executable)
        self.assertEqual(sp["app_id"], APP_ID)
        self.assertEqual(sp["category"], "最近用過")
        item = sp["items"][0]
        self.assertEqual(item["title"], "Inspectr")
        self.assertTrue(item["args"].endswith("--open inspectr"))
        self.assertIn("YeepHub.pyw", item["args"])
        self.assertTrue(item["icon"].endswith("yeephub.ico"))

    def test_update_writes_spec_and_runs_script(self):
        self.opened("magpie", 5)
        calls = []

        def run(cmd, **kw):
            calls.append((cmd, kw))
            return Done()
        self.assertFalse(jumplist.update(self.hub, platform="linux", run=run))
        self.assertEqual(calls, [])
        self.assertTrue(jumplist.update(self.hub, platform="win32", run=run))
        cmd, kw = calls[0]
        self.assertEqual(cmd[cmd.index("-File") + 1], jumplist.SCRIPT)
        spec_path = cmd[cmd.index("-Spec") + 1]
        with open(spec_path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["items"][0]["title"], "Magpie")
        self.assertIn("timeout", kw)

    def test_failure_is_quiet(self):
        self.assertFalse(jumplist.update(self.hub, platform="win32", run=lambda c, **k: Done(1, b"boom")))

        def crash(cmd, **kw):
            raise OSError("no powershell")
        self.assertFalse(jumplist.update(self.hub, platform="win32", run=crash))

    def test_script_is_plain_ascii(self):
        with open(jumplist.SCRIPT, "rb") as f:
            data = f.read()
        data.decode("ascii")
        self.assertIn(b"6332DEBF-87B5-4670-90C0-5E57B408A49E", data)

    @unittest.skipUnless(sys.platform.startswith("win"), "只有 Windows 有工作列選單")
    def test_real_jumplist(self):
        """真的寫一個選單給 Windows（用測試專用的身分，不碰真的 Yeep Hub 的選單），寫完刪掉。"""
        d = tempfile.mkdtemp(prefix="yeephub-jump-")
        test_id = "Yeep112.YeepHubTest"
        try:
            self.opened("magpie", 5)
            self.opened("magictool", 2)
            sp = jumplist.spec(self.hub, app_id=test_id)
            self.assertEqual(len(sp["items"]), 2)
            ok, out = jumplist.write(sp, os.path.join(d, "spec.json"))
            self.assertTrue(ok, out)
            self.assertRegex(out, r"ok (category|tasks) 2")
            ok, out = jumplist.write(dict(sp, items=[]), os.path.join(d, "spec.json"))
            self.assertTrue(ok, out)
            ok, out = jumplist.write(sp, os.path.join(d, "spec.json"), delete=True)
            self.assertTrue(ok, out)
        finally:
            shutil.rmtree(d, ignore_errors=True)


try:
    import tkinter  # noqa: F401  — gui 要有 tkinter 才 import 得了
    HAVE_TKINTER = True
except Exception:  # noqa: BLE001
    HAVE_TKINTER = False


@unittest.skipUnless(HAVE_TKINTER, "這個 Python 沒有 tkinter")
class OpenFromJumpListTest(unittest.TestCase):
    def test_open_ok_and_unknown(self):
        from yeephub import gui
        hub, root = demo.make(owner_mode=False)
        try:
            calls = []
            hub.open = lambda aid: calls.append(aid) or {"proc": None}
            self.assertIsNone(gui.open_from_jumplist("magpie", hub))
            self.assertEqual(calls, ["magpie"])
            self.assertIn("找不到", gui.open_from_jumplist("no-such-app", hub))

            def fail(aid):
                raise RuntimeError("在資料夾找不到啟動檔")
            hub.open = fail
            self.assertIn("啟動檔", gui.open_from_jumplist("magpie", hub))
        finally:
            demo.cleanup(root)

    def test_early_exit_is_an_error(self):
        from yeephub import gui
        hub, root = demo.make(owner_mode=False)
        try:
            proc = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(3)"])
            hub.open = lambda aid: {"proc": proc}
            self.assertIn("代碼 3", gui.open_from_jumplist("magpie", hub))
        finally:
            demo.cleanup(root)


if __name__ == "__main__":
    unittest.main()
