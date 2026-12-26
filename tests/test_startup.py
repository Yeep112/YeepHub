"""一定要打得開（v0.86.0）：記住的設定壞掉、有一項讓它開不起來，都要先用原本的樣子開；整個開不起來要說怎麼辦。"""
import importlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from yeephub import ROOT, demo, fsutil, prefs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class LauncherTest(unittest.TestCase):
    """YeepHub.pyw：整個開不起來時要讓人看得到、知道怎麼辦（pythonw 沒有黑色視窗）。"""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="yeephub-launcher-")
        self.addCleanup(fsutil.rmtree, self.d)
        shutil.copyfile(os.path.join(ROOT, "YeepHub.pyw"), os.path.join(self.d, "yeephub_launcher.py"))         # 抄一份當成模組讀，不會真的打開
        was = list(sys.path)
        sys.path.insert(0, self.d)
        try:
            with mock.patch.object(sys, "dont_write_bytecode", True):
                self.mod = importlib.import_module("yeephub_launcher")
        finally:
            sys.path[:] = was
        self.addCleanup(sys.modules.pop, "yeephub_launcher", None)
        p = mock.patch("yeephub.config.data_dir", return_value=self.d)
        p.start()
        self.addCleanup(p.stop)
        self.seen = []

    def test_nothing_opens_says_what_to_do(self):
        def broken(_argv):
            raise SyntaxError("invalid syntax (gui.py, line 3)")
        self.assertEqual(self.mod.start([], run=broken, show=self.seen.append), 1)
        with open(os.path.join(self.d, "logs", "error.log"), encoding="utf-8") as f:
            self.assertIn("SyntaxError", f.read())
        self.assertEqual(len(self.seen), 1)
        for want in ("Yeep Hub 打不開", "可以怎麼做：到 Yeep Hub 的網站重新下載一次", "invalid syntax", "error.log"):
            self.assertIn(want, self.seen[0])
        self.assertNotIn("Traceback", self.seen[0])
        os.mkdir(os.path.join(self.d, ".git"))                                        # 開發資料夾：收下一版
        self.assertIn("雙擊這個資料夾裡的「收更新」", self.mod.words("ValueError: x", ""))

    def test_normal_start_is_untouched(self):
        self.assertEqual(self.mod.start(["--open", "x"], run=len, show=self.seen.append), 2)
        with self.assertRaises(SystemExit):
            self.mod.start([], run=lambda _a: sys.exit(0), show=self.seen.append)
        self.assertEqual(self.seen, [])

    def test_self_test_never_waits_for_a_click(self):
        with mock.patch("builtins.print"):
            self.assertEqual(self.mod.start(["--selftest"], run=lambda _a: 1 / 0, show=self.seen.append), 1)
        self.assertEqual(self.seen, [])


class CleanTest(unittest.TestCase):
    def test_only_odd_shapes_are_dropped(self):
        good = {"pins": ["magictool"], "theme": "dark", "share_font": 1, "focus_until": None, "auto_check_time": None, "cover_picks": {"daybook": "waves"}, "以後才有的": [1]}
        ui = dict(good, card_pics="怪", card_data_hidden=None, big_tiles={"a": 1}, compact="是")
        self.assertEqual(sorted(prefs.clean(ui)), ["big_tiles", "card_data_hidden", "card_pics", "compact"])
        self.assertEqual(ui, good)

    def test_sections_are_always_there(self):
        hub, d = demo.make()
        self.addCleanup(demo.cleanup, d)
        hub.store.data["skip"] = ["壞掉"]
        self.assertEqual(hub.store.section("skip"), {})
        self.assertTrue(hub.view(hub.app("magictool")))


@unittest.skipUnless(HAVE_TK, "這台沒有畫面")
class OpenTest(unittest.TestCase):
    ODD = [None, "怪", [1], {"a": 1}, -5]

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True, home="wall")
        self.addCleanup(demo.cleanup, self.d)

    def open(self):
        root, win = self.gui._open_window(self.hub, tk.Tk)
        self.addCleanup(lambda: (win._closed or win.close(), root.destroy()))
        return root, win

    def shut(self, root, win):
        win.close()
        root.destroy()
        self._cleanups.pop()

    def test_odd_settings_do_not_stop_it(self):
        """每一種放清單、對照表的設定，寫成別的樣子都要開得起來，而且用的是原本的樣子（不是整個退回去）。"""
        base = dict(self.hub.store.section("ui"))
        for i, k in enumerate(("card_data_hidden", "card_pics", "cover_picks", "focus_until", "theme", "pins", "groups_closed", "dlg_geo")):
            with self.subTest(k):
                self.hub.store.data["ui"] = dict(base, **{k: self.ODD[1 + i % 4] if k != "theme" else [1]})
                prefs.clean(self.hub.store.section("ui"))
                root, win = self.open()
                self.assertEqual(win.start_trouble, "")
                self.shut(root, win)

    def test_a_setting_that_breaks_it(self):
        hub, gui = self.hub, self.gui
        hub.ui_set("sort", "name")
        hub.ui_set("tray", False)
        real = gui.HubWindow._load_view_prefs

        def picky(win):
            if win.hub.ui_get("sort") == "name":
                raise KeyError("name")
            return real(win)
        with mock.patch.object(gui.HubWindow, "_load_view_prefs", picky):
            root, win = self.open()
        self.assertIn("KeyError", win.start_trouble)
        self.assertFalse(hub.ui_get("tray", True))                                    # 開關留著
        with open(hub.error_log_path(), encoding="utf-8") as f:
            self.assertIn("KeyError", f.read())
        self.assertTrue(win.tell_start_trouble())
        self.assertIn("設定還留著", win.notice_state["text"])
        win.notice_state["buttons"][0][1]()
        self.assertIn("KeyError", root.clipboard_get())
        with open(hub.store.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["ui_aside"]["ui"]["sort"], "name")            # 原本的設定留著
        self.shut(root, win)
        hub.ui_set("theme", "dark")                                                    # 這段時間改的
        root, win = self.open()
        self.assertIsNone(hub.ui_get("sort"))                                          # 同一版：不再試
        self.shut(root, win)
        with mock.patch.object(gui, "__version__", "99.0.0"):
            root, win = self.open()                                                    # 換了一版：原本的設定再試一次
        self.assertEqual((hub.ui_get("sort"), hub.ui_get("theme"), win.start_trouble), ("name", "dark", ""))
        self.assertFalse(hub.store.section("ui_aside"))

    def test_a_record_that_breaks_it(self):
        """問題不在畫面設定、在存下來的更新資料：畫面設定照用，紀錄重新來。"""
        hub = self.hub
        hub.ui_set("sort", "name")
        hub.store.section("dirs")["magictool"] = "D:\\MagicTool"
        hub.store.data["cache"]["magictool"]["published"]["value"]["download"] = "怪"
        root, win = self.open()
        self.assertIn("AttributeError", win.start_trouble)
        self.assertEqual((hub.ui_get("sort"), hub.store.section("dirs")["magictool"]), ("name", "D:\\MagicTool"))
        self.assertFalse(hub.store.section("ui_aside"))
        self.assertTrue(os.path.exists(hub.store.beside("broken")))
        win.tell_start_trouble()
        self.assertIn("設定和軟體都沒有動", win.notice_state["text"])

    def test_when_nothing_helps_it_is_said(self):
        with mock.patch.object(self.gui.HubWindow, "_load_view_prefs", side_effect=KeyError("x")), self.assertRaises(KeyError):
            self.gui._open_window(self.hub, tk.Tk)
        self.assertTrue(self.hub.store.section("cache"))                              # 什麼都沒有存回去
        self.assertIsNone(getattr(tk, "_default_root"))                               # 沒有留下空白的視窗

    def test_quiet_when_nothing_happened(self):
        root, win = self.open()
        self.assertFalse(win.tell_start_trouble())
        self.hub.store.recovered = "bak"
        self.assertTrue(win.tell_start_trouble())
        self.assertIn("前一天", win.notice_state["text"])


if __name__ == "__main__":
    unittest.main()
