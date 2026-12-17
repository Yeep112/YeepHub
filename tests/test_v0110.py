"""v0.11.0：右下角的小圖示（Windows）、開機自動啟動、藏在背景時收完跳通知、AI 連線跟著一起開、
資料夾雙擊收的那次也看得到沒發佈的原因（yeep-core 1.5.0 receivemark 的 tail）。"""
import os
import sys
import time
import unittest

from tests.helpers import isolate_marks, tempdir
from yeephub import autostart, demo, instance, tray as TR
from yeephub.yeep_core import receivemark as RM

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class AutostartTest(unittest.TestCase):
    def test_linux_and_mac_files(self):
        with tempdir() as d:
            env = {autostart.ENV_DIR: d}
            for plat, name in (("linux", "yeephub.desktop"), ("darwin", "tw.yeep.yeephub.plist")):
                self.assertFalse(autostart.enabled(plat, env))
                p = autostart.enable(plat, env, exe="/usr/bin/python3", root="/opt/YeepHub")
                self.assertEqual(os.path.basename(p), name)
                self.assertTrue(autostart.enabled(plat, env))
                with open(p, encoding="utf-8") as f:
                    text = f.read()
                self.assertIn("--background", text)
                self.assertIn(os.path.join("/opt/YeepHub", "YeepHub.pyw"), text)
                self.assertTrue(autostart.disable(plat, env))
                self.assertFalse(autostart.enabled(plat, env))
                self.assertFalse(autostart.disable(plat, env))

    def test_windows_shortcut_command(self):
        with tempdir() as d:
            env = {autostart.ENV_DIR: d}
            seen = []

            def run(cmd, **kw):
                seen.append(cmd)
                with open(autostart.path("win32", env), "w", encoding="utf-8") as f:
                    f.write("lnk")

                class R:
                    returncode, stdout = 0, b""
                return R()
            p = autostart.enable("win32", env, exe="C:\\py\\python.exe", root="D:\\YeepHub", run=run)
            self.assertEqual(os.path.basename(p), "Yeep Hub.lnk")
            ps = seen[0][-1]
            self.assertIn("--background", ps)
            self.assertIn("YeepHub.pyw\" --background", ps)
            self.assertIn("WindowStyle=7", ps)                    # 開起來不跳視窗
            self.assertTrue(autostart.enabled("win32", env))

    def test_default_folders(self):
        self.assertTrue(autostart.folder("win32", {"APPDATA": "C:\\U\\AppData\\Roaming"}).endswith("Startup"))
        self.assertTrue(autostart.folder("darwin", {}).endswith("LaunchAgents"))
        self.assertTrue(autostart.folder("linux", {}).endswith("autostart"))


class TrayTest(unittest.TestCase):
    def test_menu(self):
        mine = dict(TR.menu_items(owner=True))
        self.assertIn("收更新前檢查…", mine.values())
        self.assertNotIn("收更新前檢查…", dict(TR.menu_items(owner=False)).values())
        self.assertEqual(TR.ACTIONS[9], "quit")
        for mid, _t in TR.menu_items(owner=True):
            self.assertTrue(mid == 0 or mid in TR.ACTIONS)

    @unittest.skipIf(sys.platform.startswith("win"), "Windows 另外測")
    def test_not_windows(self):
        t = TR.Tray(lambda a: None)
        self.assertFalse(t.start())
        self.assertIn("Windows", t.error)
        self.assertFalse(t.notify("x", "y"))

    @unittest.skipUnless(sys.platform.startswith("win"), "要真的 Windows")
    def test_real_tray(self):
        """真的放一個圖示、跳一個通知、拿掉。雲端的 Windows 沒有工作列時 ok 可能是 False，但不能當掉。"""
        t = TR.Tray(lambda a: None, tip="Yeep Hub 測試")
        ok = t.start()
        try:
            if ok:
                self.assertTrue(t.notify("測試", "這是測試通知"))
                time.sleep(0.3)
        finally:
            t.stop()
        self.assertIsNone(t.hwnd)


class InstancePingTest(unittest.TestCase):
    def test_ping_does_nothing(self):
        with tempdir() as d:
            got = []
            srv = instance.Server(d, lambda a, arg: got.append(a)).start()
            try:
                self.assertTrue(instance.hand_over(d, "ping"))
                time.sleep(0.2)
                self.assertEqual(got, [])                              # 開機那次：已經開著就什麼都不做
            finally:
                srv.stop()


class FakeTray:
    ok = True

    def __init__(self):
        self.notes = []

    def notify(self, title, text):
        self.notes.append((title, text))
        return True

    def stop(self):
        self.ok = False


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class BackgroundV0110Test(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_tray_close_mode_and_actions(self):
        win = self.win
        self.assertEqual(win.close_mode(), "minimize")                    # 沒有圖示：縮到工作列
        win.tray = FakeTray()
        self.assertEqual(win.close_mode(), "tray")                        # 有圖示：預設藏到右下角
        self.assertIn("tray", [k for k, _t in win.CLOSE_MODES])
        self.assertEqual(win.on_close_button(tell=lambda t: None), "tray")
        self.gui._pump(self.root, 2)
        self.assertEqual(self.root.state(), "withdrawn")                  # 不佔工作列
        self.assertTrue(win.hidden())
        self.assertIsNotNone(win._bg_job)                                 # 開始看收更新紀錄
        win.q.put(("tray", "show"))
        self.gui._pump(self.root, 3)
        time.sleep(0.15)
        self.gui._pump(self.root, 2)
        self.assertIn(self.root.state(), ("normal", "zoomed"))
        opened = []
        win.open_receive_check = lambda: opened.append("check")
        win.open_receive_batch = lambda: opened.append("batch")
        win.on_tray("check")
        win.on_tray("batch")
        self.assertEqual(opened, ["check", "batch"])
        win.tray.ok = False
        self.assertEqual(win.close_mode(), "minimize")                    # 圖示沒了就不能藏到那裡

    def test_background_notifies_when_other_side_finishes(self):
        win = self.win
        win.tray = FakeTray()
        win.hide_to_background("tray")
        self.gui._pump(self.root, 2)
        self.hub.receive_news = lambda: [("magictool", "Magic Tool：20:10 從資料夾的收更新收了 v0.64.0（已發佈）")]
        self.hub.refresh = lambda auto=True, only=None: None
        win._bg_job = None
        win._bg_tick()
        self.assertEqual(win.tray.notes[0][1], "Magic Tool：20:10 從資料夾的收更新收了 v0.64.0（已發佈）")
        self.assertIsNotNone(win._bg_job)                                 # 藏著就繼續看
        win.show_window()
        self.gui._pump(self.root, 2)
        win._bg_job = None
        win._bg_tick()
        self.assertIsNone(win._bg_job)                                    # 叫出來就停
        win.tray = None
        self.assertFalse(win.notify("x", "沒有圖示就在動態島說"))

    def test_ai_auto(self):
        win = self.win
        self.assertFalse(win.restore_ai())
        win.on_ai()
        win.ai_dlg.on_toggle()                                            # 你按「開啟」→ 記住
        self.assertTrue(self.hub.ui_get("ai_auto"))
        win.ai_dlg.on_toggle()                                            # 你按「中斷」→ 不再自動開
        self.assertFalse(self.hub.ui_get("ai_auto"))
        win.ai_dlg.close()
        win.toggle_ai_auto()
        self.assertIsNotNone(win.ai)
        win.ai_stop()
        self.assertTrue(win.restore_ai())
        self.assertIsNotNone(win.ai)
        win.ai_stop()
        labels = [it[0] for it in win.settings_items() if it and it[0] != "sub"]
        self.assertTrue(any("開機時在背景開 Yeep Hub" in x for x in labels))
        self.assertTrue(any("AI 連線跟著 Yeep Hub 一起開" in x for x in labels))

    def test_toggle_autostart_uses_test_folder(self):
        win = self.win
        if sys.platform.startswith("win"):
            self.skipTest("Windows 會真的叫 PowerShell 建捷徑（AutostartTest 用假的測）")
        self.assertFalse(autostart.enabled())
        win.toggle_autostart()
        self.assertTrue(autostart.enabled())
        self.assertTrue(autostart.path().startswith(os.environ[autostart.ENV_DIR]))
        win.toggle_autostart()
        self.assertFalse(autostart.enabled())

    def test_folder_receive_reason(self):
        """在資料夾雙擊收的那次沒發佈：卡片、AI、動態島也看得到原因（yeep-core 1.5.0 的 tail）。"""
        hub = self.hub
        aid = next(c.app["id"] for c in self.win.receive_cards())
        pend, _ = hub.store.get_cache(aid, "pending")
        with tempdir() as clone:
            os.makedirs(os.path.join(clone, ".git"))
            hub.owners[aid] = dict(hub.owners[aid], clone=clone)
            isolate_marks(hub, clone, keep=aid)
            hub.marks = True
            RM.start(clone, pend["version"], by="folder")
            RM.finish(clone, "not_published", pend["version"],
                      tail=["跑測試…", "⚠ 測試沒有全部通過，所以沒有發佈，網站沒有更新。"])
            fail = hub.view(hub.app(aid))["receive_fail"]
            self.assertEqual(fail["by"], "folder")
            self.assertEqual(fail["why"]["key"], "tests")
            self.assertIn("測試沒有全部通過", "\n".join(hub.receive_tail(aid)))
            news = dict(hub.receive_news())
            self.assertIn("這台電腦上的測試沒過", news[aid])
            RM.start(clone, pend["version"], by="folder")
            RM.finish(clone, "published", pend["version"])
            self.assertIsNone(hub.view(hub.app(aid))["receive_fail"])          # 後來發佈了 → 不再說
            hub.marks = False


if __name__ == "__main__":
    unittest.main()
