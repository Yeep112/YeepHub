"""Claude Desktop 的設定不被蓋掉、AI 最後一次連進來。

從 test_v0100.py 搬來（v0.44.0：測試檔依功能命名，內容沒改）。"""
import os
import time
import unittest

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ClaudeDesktopTest(unittest.TestCase):
    """加到 Claude Desktop 的設定。"""

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.hub.online = lambda probe=None: True
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.d)

    def _wait(self, secs=0.4):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def _labels(self, w):
        return "\n".join(x.cget("text") for x in self.gui._descendants(w) if x.winfo_class() == "Label")

    # ---- Claude Desktop 的設定 ----
    def test_desktop_config_not_added_while_claude_runs(self):
        from yeephub.ai import mcp_server as MS
        self.win.on_ai()
        dlg = self.win.ai_dlg
        path = os.environ["YEEP_CLAUDE_CONFIG"]
        if os.path.exists(path):
            os.remove(path)
        self.assertFalse(dlg._desktop_checked(None, True, None, ask=lambda text: False))   # 開著、你按取消
        self.assertFalse(MS.desktop_has_us())
        self.assertIn("沒有加", dlg.note.cget("text"))
        asked = []
        self.assertTrue(dlg._desktop_checked(None, True, None, ask=lambda text: asked.append(text) or True))
        self.assertIn("結束", asked[0])
        self.assertTrue(MS.desktop_has_us(exact=True))
        self.assertTrue(self.hub.ui_get("ai_desktop_added"))
        self.assertIn("確認在裡面", dlg.note.cget("text"))
        self.assertIn("有 Yeep Hub ✓", dlg.desk_text())
        self.assertTrue(dlg._desktop_checked(None, False, None, ask=lambda text: self.fail("關著就不用問")))
        dlg.close()

    def test_startup_notice_when_config_overwritten(self):
        win = self.win
        self.hub.demo_root = None             # demo 平常不檢查；這裡要測
        self.hub.ui_set("ai_desktop_added", False)
        self.assertFalse(win.check_desktop_config(has=True))
        self.assertTrue(self.hub.ui_get("ai_desktop_added"))          # 設定裡有 → 記下來
        win.set_notice(None)
        self.assertTrue(win.check_desktop_config(has=False))          # 之後被蓋掉 → 提醒
        self.assertIn("Claude Desktop 的設定裡沒有 Yeep Hub", win.notice_state["text"])
        win.forget_desktop()
        self.assertIsNone(win.notice_state)
        self.assertFalse(win.check_desktop_config(has=False))         # 說不用了就不再提醒

    def test_bridge_last_seen(self):
        from yeephub.ai.bridge import Bridge
        b = Bridge(self.win, lambda fn, t=60: fn(), owner=False)
        self.assertIsNone(b.last_seen)
        b.handle({"op": "hello"})
        self.assertIsNotNone(b.last_seen)
        self.assertEqual(b.last_what, "hello")
        self.win.ai = b
        self.win.on_ai()
        self.assertIn("Claude 最後一次連進來：剛剛", self.win.ai_dlg.seen_text())
        self.win.ai_dlg.close()
        self.win.ai = None


if __name__ == "__main__":
    unittest.main()
