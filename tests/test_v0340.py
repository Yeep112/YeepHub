"""v0.34.0：每個軟體自己的自動更新設定、自動更新後說「這版改了什麼」、體檢一次修好、設定找字。（網站每軟體一頁在 site.test.js）"""
import time
import unittest

from yeephub import demo, prefs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class HubTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, self.d)

    def test_per_app_mode(self):
        hub = self.hub
        self.assertEqual(hub.auto_update_mode("magpie"), "follow")
        self.assertFalse(hub.auto_update_for("magpie"))                 # 總開關預設關
        hub.set_auto_update_mode("magpie", "on")
        self.assertTrue(hub.auto_update_for("magpie"))
        self.assertFalse(hub.auto_update_for("magictool"))
        hub.ui_set("auto_update", True)
        hub.set_auto_update_mode("magictool", "off")
        self.assertFalse(hub.auto_update_for("magictool"))              # 總開關開著，這個不要
        self.assertTrue(hub.auto_update_for("inspectr"))
        hub.set_auto_update_mode("magictool", "follow")
        self.assertNotIn("magictool", hub.ui_get("auto_update_apps"))
        hub.ui_set("auto_update_apps", "壞掉的")
        self.assertEqual(hub.auto_update_mode("magpie"), "follow")
        self.assertIn("auto_update_apps", prefs.UI_KEYS)

    def test_auto_updated_once(self):
        hub = self.hub
        hub.note_auto_updated("magpie", "9.9", ["改了 A", "改了 B"])
        got = hub.auto_updated_unseen()
        self.assertEqual([(a, v, n) for a, _nm, v, n in got], [("magpie", "9.9", ["改了 A", "改了 B"])])
        self.assertEqual(hub.auto_updated_unseen(), [])                 # 只說一次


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

    def wait(self, cond, secs=5):
        end = time.time() + secs
        while not cond() and time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)
        return cond()

    def card(self):
        return next(c for c in self.win.cards.values()
                    if c.v.get("is_installed") and not c.v.get("dev_folder") and not c.v.get("website_only"))

    def test_only_chosen_app_auto_updates_and_tells_what_changed(self):
        win, hub = self.win, self.hub
        card = self.card()
        aid = card.app["id"]
        other = next(a for a in win.cards if a != aid)
        for c in (card, win.cards[other]):
            c.v = dict(c.v, update=True, published=dict(c.v.get("published") or {}, version="9.9.9", notes=["修好 X", "加了 Y"]))
        sub = next(it for it in card.more_items() if it and it[0] == "sub" and "自動更新" in it[1])
        self.assertEqual(len(sub[2]), 3)
        hub.preflight = lambda app, folder=None: {"ok": True, "problems": [], "running": False}
        hub.update = lambda a, folder=None, progress=None, cancel=None: {"version": "9.9.9", "files": 3}
        hub.set_auto_update_mode(aid, "on")                             # 總開關關著，只有這個自動
        hub.news_to_tell = lambda: [("update", aid, "9.9.9"), ("update", other, "9.9.9")]
        text = win.tell_news()
        self.assertIn(hub._name(other), text)                           # 另一個照舊只通知
        self.assertNotIn(hub._name(aid) + " v", text)
        self.assertTrue(self.wait(lambda: "這版改了" in str(win.cards[aid].msg.cget("text"))),
                        win.cards[aid].msg.cget("text"))
        self.assertIn("修好 X", win.cards[aid].msg.cget("text"))
        self.assertEqual(hub.auto_updated_unseen(), [])                 # 說過了
        self.assertEqual(card.on_auto_mode("off"), "off")

    def test_health_fix_all(self):
        win, hub = self.win, self.hub
        dlg = self.gui.HealthDialog(win)
        ran = []
        win.do_housekeep = lambda *a, **k: ran.append("housekeep")
        hub.errors_seen = lambda *a, **k: ran.append("errorlog")
        dlg.issues = [{"fix": "housekeep", "text": "慢"}, {"fix": "errorlog", "text": "錯"}, {"fix": "folder", "app": "x", "text": "不見"}]
        self.assertEqual(len(dlg.auto_fixable()), 2)
        self.assertEqual(dlg.fix_all(), ["errorlog", "housekeep"])
        self.assertEqual(sorted(ran), ["errorlog", "housekeep"])
        dlg.issues = [{"fix": "folder", "app": "x", "text": "不見"}]
        self.assertEqual(dlg.fix_all(), [])
        dlg.close()

    def test_settings_search(self):
        dlg = self.gui.SettingsDialog(self.win)
        total = dlg.apply_query()
        self.assertGreater(total, 8)
        dlg.query.set("自動更新")
        n = dlg.apply_query()
        self.assertTrue(0 < n < total)
        dlg.query.set("排法")
        self.assertEqual(dlg.apply_query(), 1)
        dlg.query.set("沒有這種設定zzz")
        self.assertEqual(dlg.apply_query(), 0)
        dlg.query.set("")
        self.assertEqual(dlg.apply_query(), total)
        dlg.close()


if __name__ == "__main__":
    unittest.main()
