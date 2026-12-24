"""一直在背景開著：只開一個、按 ✕ 縮起來、叫出來時再檢查。

從 test_v0100.py 搬來（v0.44.0：測試檔依功能命名，內容沒改）。"""
import json
import os
import time
import unittest

from tests.helpers import tempdir, until
from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class InstanceTest(unittest.TestCase):
    """一直在背景開著：同一台電腦只開一個；再打開一次就把現有的叫出來。"""

    def test_hand_over_to_running(self):
        from yeephub import instance
        with tempdir() as d:
            self.assertFalse(instance.hand_over(d))                     # 沒有開著的
            got = []
            srv = instance.Server(d, lambda a, arg: got.append((a, arg))).start()
            try:
                self.assertTrue(instance.hand_over(d, "show"))
                self.assertTrue(instance.hand_over(d, "open", "magictool"))
                for _ in range(50):
                    if len(got) >= 2:
                        break
                    time.sleep(0.02)
                self.assertEqual(got, [("show", None), ("open", "magictool")])
                self.assertFalse(instance.hand_over(d, "delete_everything"))   # 只認得 show / open
                with open(os.path.join(d, instance.FILE), encoding="utf-8") as f:
                    info = json.load(f)
                # 金鑰不對：不接
                with open(os.path.join(d, instance.FILE), "w", encoding="utf-8") as f:
                    json.dump(dict(info, token="wrong"), f)
                self.assertFalse(instance.hand_over(d, "show"))
                with open(os.path.join(d, instance.FILE), "w", encoding="utf-8") as f:
                    json.dump(info, f)
                # 當掉留下的舊檔（pid 不在了）→ 自己開
                self.assertFalse(instance.hand_over(d, "show", pid_alive=lambda pid: False))
            finally:
                srv.stop()
            self.assertFalse(os.path.exists(os.path.join(d, instance.FILE)))   # 真的結束才刪
            self.assertFalse(instance.hand_over(d))


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class BackgroundTest(unittest.TestCase):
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

    def test_close_button_keeps_running(self):
        win = self.win
        told = []
        self.assertEqual(win.close_mode(), "minimize")
        self.assertEqual(win.on_close_button(tell=told.append), "minimize")
        self.gui._pump(self.root, 2)
        self.assertFalse(win._closed)                                   # 沒有結束
        self.assertEqual(len(told), 1)
        self.assertIn("結束 Yeep Hub", told[0])
        win.on_close_button(tell=told.append)
        self.assertEqual(len(told), 1)                                  # 只說第一次
        win.q.put(("instance", "show", None))                            # 又從捷徑打開一次
        self.assertTrue(until(self.root, lambda: self.root.state() in ("normal", "zoomed")))
        self.assertIn(self.root.state(), ("normal", "zoomed"))          # Mac 叫回來時可能是 zoomed
        win.set_close_mode("hide")
        self.assertEqual(win.on_close_button(tell=told.append), "hide")
        self.gui._pump(self.root, 2)
        self.assertEqual(self.root.state(), "withdrawn")
        self.assertTrue(win.show_window())
        items = [it[0] for it in win.settings_items() if it]
        self.assertIn("結束 Yeep Hub", items)

    def test_quit_mode_and_quit_app(self):
        win = self.win
        stopped = []
        win.on_quit = lambda: stopped.append(1)
        win.set_close_mode("quit")
        self.assertEqual(win.on_close_button(tell=lambda t: self.fail("結束就不用說")), "quit")
        self.assertTrue(win._closed)
        self.assertEqual(stopped, [1])
        self.assertNotIn(win, self.gui._WINDOWS)

    def test_long_in_background_checks_again_when_shown(self):
        win = self.win
        calls = []
        win.start_refresh = lambda auto=True: calls.append(auto)
        win._refresh_t = time.time() - win.REFRESH_AFTER_S - 10
        win.on_focus_in()
        self.assertTrue(until(self.root, lambda: calls))
        self.gui._pump(self.root, 3)
        self.assertEqual(calls, [True])
        win.on_focus_in()                                               # 剛查過：不再查
        time.sleep(0.6)
        self.gui._pump(self.root, 3)
        self.assertEqual(calls, [True])


if __name__ == "__main__":
    unittest.main()
