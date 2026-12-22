"""第一次使用的引導（WelcomeDialog）。v0.35.0 的測試在 test_v0350.py；v0.37.0 起新的寫在這裡。"""
import unittest

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class WelcomeTest(unittest.TestCase):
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

    def test_step_four_picks_a_look_with_the_same_action_as_the_menu(self):
        win = self.win
        dlg = win.open_welcome()
        self.assertEqual(set(dlg.theme_btns), {"auto"} | {k for k, _n in self.gui.THEME_ORDER})
        self.assertTrue(dlg.theme_btns[win.theme_pref].cget("text").startswith("✓"))
        other = "dark" if win.theme_pref != "dark" else "light"
        new = dlg.pick_theme(other)
        self.gui._pump(self.root, 3)
        self.assertEqual(win.theme_pref, other)
        self.assertEqual(self.hub.ui_get("theme"), other)
        self.assertIsNot(new, dlg)                               # 主視窗重畫了：引導也重開一次
        self.assertIs(win.welcome_dlg, new)
        self.assertTrue(new.theme_btns[other].cget("text").startswith("✓"))
        self.assertEqual(new.t, win.t)
        for card, _installed in new.apps():                      # 指到新的卡片，不是重畫前的
            self.assertIs(win.cards[card.app["id"]], card)
        new.close()
        self.assertIsNone(win.welcome_dlg)


if __name__ == "__main__":
    unittest.main()
