"""v0.35.0：設定分頁、第一次使用（裝哪幾個、自動更新、開機啟動）。網站的複製網址在 site.test.js。"""
import unittest

from yeephub import demo, prefs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class GuiTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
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

    def test_settings_tabs(self):
        dlg = self.gui.SettingsDialog(self.win)
        total = dlg.apply_query()
        counts = {}
        for key, _label, _words in dlg.TABS:
            counts[key] = dlg.set_tab(key)
        self.assertEqual(counts[""], total)
        for key in ("update", "look", "bg", "ai"):
            self.assertTrue(0 < counts[key] < total, (key, counts))
        self.assertEqual(counts["receive"], 0)                 # v0.52.0：不收更新的人，沒有「收更新」的設定和分頁
        self.assertEqual(len(dlg.tabs.winfo_children()), len(dlg.TABS) - 1)
        dlg.set_tab("ai")
        dlg.query.set("排法")                       # 有打字：不管分頁，全部找
        self.assertEqual(dlg.apply_query(), 1)
        dlg.query.set("")
        self.assertEqual(dlg.apply_query(), counts["ai"])
        self.assertEqual(dlg.set_tab("沒有這個分頁"), total)
        dlg.close()

    def test_welcome_only_for_fresh_non_owner(self):
        win, hub = self.win, self.hub
        self.assertFalse(win.should_welcome())                  # 示範資料：不跳
        hub.demo_root = None
        for c in win.cards.values():
            c.v = dict(c.v, is_installed=False)
        self.assertTrue(win.should_welcome())
        hub.owners["magictool"] = {"clone": self.d}
        self.assertFalse(win.should_welcome())                  # 擁有者的電腦：不跳
        hub.owners.pop("magictool")
        next(c for c in win.cards.values() if c.app.get("role") != "hub").v["is_installed"] = True
        self.assertFalse(win.should_welcome())                  # 已經在用了：不跳
        for c in win.cards.values():
            c.v = dict(c.v, is_installed=False)
        dlg = win.maybe_welcome()
        self.assertIsNotNone(dlg)
        self.assertTrue(dlg.install_btns)                       # 每個沒裝的都有「安裝」
        self.assertIn("auto_update", dlg.switches)
        names = {c.app["id"] for c, _i in dlg.apps()}
        self.assertNotIn("yeephub", names)
        dlg.done()
        self.assertTrue(hub.ui_get("welcomed"))
        self.assertFalse(win.should_welcome())                  # 看過就不再跳
        self.assertIn("welcomed", prefs.UI_KEYS)
        self.assertTrue(any("第一次使用" in it["text"] for it in win.palette_items()))


if __name__ == "__main__":
    unittest.main()
