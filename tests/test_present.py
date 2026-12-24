"""展示模式：藏起路徑、即時數據、擁有者的按鈕。

從 test_v0260 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import os
import unittest

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class PresentModeTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)

    def tearDown(self):
        demo.cleanup(self.d)

    def test_off_by_default(self):
        self.assertFalse(self.hub.present)
        self.assertEqual(self.hub.show_owner, self.hub.owner_mode)

    def test_hides_owner_paths_and_data(self):
        h = self.hub
        h.ui_set("present", True)
        self.assertTrue(h.owner_mode)                 # 背景照常是擁有者
        self.assertFalse(h.show_owner)                # 畫面上不出現
        p = os.path.join(self.d, "Users", "someone", "MagicTool")
        self.assertEqual(h.display_folder(p), "MagicTool")
        for app in h.apps():
            v = h.view(app)
            self.assertIsNone(v["owner"])
            self.assertIsNone(v["pending"])
            self.assertIsNone(v["data"])
            self.assertFalse(v.get("can_receive"))
        h.ui_set("present", False)
        self.assertEqual(h.display_folder(p), p)


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class PresentWindowTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1280x800")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_toggle_present(self):
        w = self.win
        self.assertIsNotNone(w.recv_btn)
        w.toggle_present()
        self.gui._pump(self.root, 4)
        self.assertTrue(self.hub.present)
        self.assertIsNone(w.recv_btn)
        self.assertEqual(w.badge.cget("text"), "展示模式 ✕")
        for card in w.cards.values():
            self.assertIsNone(card.receive_btn)
        texts = [x[0] for x in w.settings_items() if x and x[0] != "sub"]
        self.assertTrue(any("展示模式" in t for t in texts))
        w.toggle_present()
        self.gui._pump(self.root, 4)
        self.assertFalse(self.hub.present)
        self.assertEqual(w.badge.cget("text"), "擁有者模式")


if __name__ == "__main__":
    unittest.main()
