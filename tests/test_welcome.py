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
        self.assertEqual([k for k, w in dlg.theme_btns.items() if w.name_lbl.cget("fg") == dlg.t["accent"]], [win.theme_pref])   # 現在用的打勾
        other = "dark" if win.theme_pref != "dark" else "light"
        new = dlg.pick_theme(other)
        self.gui._pump(self.root, 3)
        self.assertEqual(win.theme_pref, other)
        self.assertEqual(self.hub.ui_get("theme"), other)
        self.assertIsNot(new, dlg)                               # 主視窗重畫了：引導也重開一次
        self.assertIs(win.welcome_dlg, new)
        self.assertEqual(new.theme_btns[other].name_lbl.cget("fg"), new.t["accent"])
        self.assertEqual(new.t, win.t)
        for card, _installed in new.apps():                      # 指到新的卡片，不是重畫前的
            self.assertIs(win.cards[card.app["id"]], card)
        new.close()
        self.assertIsNone(win.welcome_dlg)

    def test_first_question_decides_what_is_listed(self):
        """v0.52.0：先問主要用在哪——選「生活」就只列生活的、首頁那一組排最前面、實驗室先收起來；其他的按一下就看得到。"""
        win, hub = self.win, self.hub
        for c in win.cards.values():
            if c.app.get("role") != "hub":
                c.v = dict(c.v, is_installed=False)
        dlg = win.open_welcome()
        everything = set(dlg.install_btns)
        dlg.pick_use("life")
        self.assertEqual(hub.ui_get("use_for"), "life")
        self.assertEqual({hub.app(a)["group"] for a in dlg.install_btns}, {"life"})
        self.assertEqual(win.groups()[0][0][0], "life")
        self.assertIn("lab", hub.ui_get("groups_closed"))
        dlg.more()
        self.assertEqual(set(dlg.install_btns), everything)
        dlg.pick_use("")                                            # 都會用到：全部列、都展開
        self.assertEqual(set(dlg.install_btns), everything)
        self.assertNotIn("lab", hub.ui_get("groups_closed"))
        dlg.close()

    def test_install_here_is_one_click_and_shows_when_done(self):
        win = self.win
        card = win.cards["magpie"]
        card.v = dict(card.v, is_installed=False)
        dlg = win.open_welcome()
        got = []
        card.on_install_default = lambda: (got.append("magpie"), setattr(card, "busy", True))
        dlg.install(card)
        self.assertEqual(got, ["magpie"])
        self.assertTrue(dlg.install_btns["magpie"].instate(["disabled"]))      # 正在裝：不能再按一次
        card.busy, card.v = False, dict(card.v, is_installed=True)
        dlg.refresh_installed()
        self.assertNotIn("magpie", dlg.install_btns)
        dlg.close()


if __name__ == "__main__":
    unittest.main()
