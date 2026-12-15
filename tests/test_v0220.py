"""v0.22.0：點通知就更新、發佈後自動更新、「新版一發佈就通知」可以選 1／2／5 分鐘（用電池放慢）、網站 🆕（tests/site.test.js）。"""
import sys
import time
import unittest

from tests.test_v0110 import FakeTray
from yeephub import demo, power, prefs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class IntervalTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)

    def tearDown(self):
        demo.cleanup(self.d)

    def test_choices_and_battery(self):
        hub = self.hub
        self.assertEqual(hub.quick_interval(), 120)                       # 預設 2 分鐘
        for key, plugged, batt in (("60", 60, 300), ("120", 120, 300), ("300", 300, 600)):
            hub.ui_set("quick_every", key)
            self.assertEqual(hub.quick_interval(battery=False), plugged)
            self.assertEqual(hub.quick_interval(battery=True), batt)       # 用電池：2 倍、至少 5 分鐘
            self.assertEqual(hub.quick_interval(battery=None), plugged)    # 看不出來：當作插著電
        hub.ui_set("quick_every", "7")
        self.assertEqual(hub.quick_every(), "120")                         # 看不懂的不用
        self.assertFalse(hub.auto_update_on())                             # 自動更新預設關
        for k in ("quick_every", "auto_update"):
            self.assertIn(k, prefs.UI_KEYS)

    def test_power_never_crashes(self):
        r = power.on_battery()
        self.assertIn(r, (True, False, None))
        if not sys.platform.startswith("win"):
            self.assertIsNone(r)


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class GuiTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)
        self.win.tray = FakeTray()
        self.aid = next(a for a, c in self.win.cards.items() if not c.v.get("dev_folder"))
        self.card = self.win.cards[self.aid]
        self.card.v = dict(self.card.v, update=True, published=dict(self.card.v.get("published") or {}, version="9.9.9"))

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

    def test_click_notification_starts_update(self):
        win, aid = self.win, self.aid
        started = []
        win.start_update = lambda card, folder=None, new=False: started.append(card.app["id"])
        win.hide_to_background("tray")
        self.gui._pump(self.root, 2)
        self.hub.news_to_tell = lambda: [("update", aid, "9.9.9")]
        text = win.tell_news()
        self.assertIn("點這裡就更新", text)
        self.assertTrue(win._last_note["update"])
        win.on_tray("balloon")
        self.assertEqual(started, [aid])                                    # 點通知＝按「更新」
        win.notify("收更新", "x", app=aid)                                   # 別的通知：只跳到卡片
        win.on_tray("balloon")
        self.assertEqual(started, [aid])

    def test_two_updates_click_only_jumps(self):
        win = self.win
        started = []
        win.start_update = lambda card, folder=None, new=False: started.append(card)
        win.hide_to_background("tray")
        self.gui._pump(self.root, 2)
        other = next(a for a in win.cards if a != self.aid)
        self.hub.news_to_tell = lambda: [("update", self.aid, "9.9.9"), ("update", other, "1.0")]
        self.assertNotIn("點這裡就更新", win.tell_news())
        win.on_tray("balloon")
        self.assertEqual(started, [])                                       # 好幾個：不一次全部更新

    def test_auto_update_installs_or_waits(self):
        win, hub, aid, card = self.win, self.hub, self.aid, self.card
        hub.ui_set("auto_update", True)
        hub.preflight = lambda app, folder=None: {"ok": True, "problems": [], "running": False}
        hub.update = lambda a, folder=None, progress=None, cancel=None: {"version": "9.9.9", "files": 3}
        hub.news_to_tell = lambda: [("update", aid, "9.9.9")]
        self.assertIsNone(win.tell_news())                                  # 不說「有新版」，自己裝
        self.assertTrue(self.wait(lambda: any("已自動更新到 v9.9.9" in n[1] for n in win.tray.notes)), win.tray.notes)
        # 開著：先下載，你關掉時才裝（不會替你關掉）
        card.v = dict(card.v, update=True)
        staged, onclose = [], []
        hub.preflight = lambda app, folder=None: {"ok": True, "problems": [], "running": True}
        hub.stage = lambda a, progress=None, cancel=None: staged.append(a) or "9.9.9"
        hub.set_install_on_close = lambda a, v: onclose.append((a, v))
        win.start_close_watch = lambda: True
        self.assertTrue(win.auto_update(aid))
        self.assertTrue(self.wait(lambda: onclose == [(aid, "9.9.9")]))
        self.assertTrue(any("關掉它之後自動裝好" in n[1] for n in win.tray.notes))
        # 開發資料夾、正在忙的不動
        card.v = dict(card.v, update=True, dev_folder=True)
        self.assertFalse(win.auto_update(aid))

    def test_menu_interval_and_toggle(self):
        win, hub = self.win, self.hub
        sub = next(it for it in win.settings_items() if it and it[0] == "sub" and "新版一發佈就通知" in it[1])
        self.assertEqual(len([it for it in sub[2] if it and it[0][0] in "●○"]), 4)   # 1／2／5 分鐘、不要
        win.set_quick_every("300")
        self.assertEqual((hub.quick_every(), hub.quick_on()), ("300", True))
        win.set_quick_every("off")
        self.assertFalse(hub.quick_on())
        win.set_quick_every("60")
        hub.demo_root = None
        orig = power.on_battery
        try:
            power.on_battery = lambda: True
            self.assertEqual(win.schedule_quick_check(), 300)                  # 用電池：放慢
            power.on_battery = lambda: False
            self.assertEqual(win.schedule_quick_check(), 60)
        finally:
            power.on_battery = orig
        self.assertIn("auto_update", [r[0] for r in win.switch_rows()])
        self.assertTrue(any("發佈後自動更新" in (it[0] if it[0] != "sub" else it[1]) for it in win.settings_items() if it))
        m = tk.Menu(self.root, tearoff=0)
        win._fill_menu(m, win.settings_items())                                 # 說明那一行（沒有動作）不會出錯
        m.destroy()


if __name__ == "__main__":
    unittest.main()
