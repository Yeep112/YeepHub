"""清單多了新軟體（v0.44.0）：兩週內、還沒開過 → 卡片標「新加入」，動態島說一次。"""
import time
import unittest

from yeephub import config, demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

DAY = 86400


class NewAppTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, self.d)
        next(a for a in self.hub.cfg["apps"] if a["id"] == "daybook")["added"] = "2036-03-10"
        self.t0 = config.parse_day("2036-03-10")

    def test_two_weeks_until_opened(self):
        hub = self.hub
        app = hub.app("daybook")
        self.assertTrue(hub.is_new_app(app, self.t0 + DAY))
        self.assertFalse(hub.is_new_app(app, self.t0 + 14 * DAY))
        self.assertFalse(hub.is_new_app(app, self.t0 - 3 * DAY))
        self.assertFalse(hub.is_new_app(hub.app("magpie"), self.t0 + DAY))            # 沒寫 added 的：不算新
        hub.store.section("opens")["daybook"] = {"n": 1, "at": self.t0 + DAY}
        self.assertFalse(hub.is_new_app(app, self.t0 + 2 * DAY))

    def test_told_once(self):
        got = self.hub.new_apps_untold(self.t0 + DAY)
        self.assertEqual([g[0] for g in got], ["daybook"])
        self.assertTrue(got[0][2])
        self.assertEqual(self.hub.new_apps_untold(self.t0 + DAY), [])

    def test_added_must_be_a_date(self):
        cfg = config.load()
        for bad in ("昨天", "2026-13-40", 20261223):
            cfg["apps"][-1]["added"] = bad
            with self.assertRaises(config.ConfigError):
                config.validate(cfg)

    @unittest.skipUnless(HAVE_TK, "沒有 tkinter")
    def test_chip_and_one_line(self):
        from yeephub import gui
        hub = self.hub
        next(a for a in hub.cfg["apps"] if a["id"] == "daybook")["added"] = time.strftime("%Y-%m-%d")
        root = tk.Tk()
        win = gui.HubWindow(root, hub)
        try:
            gui._pump(root, 4)

            def chips(aid):
                return [w.cget("text") for w in gui._descendants(win.cards[aid].chips) if w.winfo_class() == "Label"]
            self.assertIn("新加入", chips("daybook"))
            self.assertNotIn("新加入", chips("magpie"))
            said = []
            win.show_flash = lambda text, *a, **k: said.append(text)
            win.hidden = lambda: False
            win.should_welcome = lambda: False
            win.tell_new_apps()
            win.tell_new_apps()
            self.assertEqual(len(said), 1)
            self.assertIn("Daybook", said[0])
            self.assertIn(hub.app("daybook")["tagline"], said[0])
        finally:
            win.close()
            root.destroy()


if __name__ == "__main__":
    unittest.main()
