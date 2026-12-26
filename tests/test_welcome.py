"""第一次使用的引導（gui_welcome.WelcomeDialog）：主要用在哪、一張一張封面、安裝的進度、兩個開關、顏色。"""
import unittest

from tests.helpers import until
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
        dlg._fold_bodies[0].flip()                                # 顏色收起來的：打開再選
        new = dlg.pick_theme(other)
        self.assertTrue(new.folds["look"])                        # 重開以後還是打開的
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
        self.assertEqual({x.card.app["id"] for x in dlg.tiles} - everything, {"tallomi"})      # 只有網站的也列：寫「不用裝」（v0.73.0）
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

    def test_covers_do_not_overlap_after_choosing(self):
        """選了別的重排：每一塊先算好自己多大再放（以前後加的會擠在一起）。"""
        dlg = self.win.open_welcome()
        dlg.top.geometry("760x640")
        for use in ("lab", "", "life"):
            dlg.pick_use(use)
            self.gui._pump(self.root, 3)
            for flow in (dlg.uses, dlg.picks):
                boxes = [(w.winfo_x(), w.winfo_y(), w.winfo_x() + w.winfo_width(), w.winfo_y() + w.winfo_height()) for w in flow.items]
                self.assertTrue(boxes and all(b[2] - b[0] > 40 for b in boxes), (use, boxes))
                for i, a in enumerate(boxes):
                    self.assertLessEqual(a[2], flow.winfo_width() + 1)
                    for b in boxes[:i]:
                        self.assertTrue(a[0] >= b[2] or b[0] >= a[2] or a[1] >= b[3] or b[1] >= a[3], (use, a, b))
        self.assertTrue(until(self.root, lambda: all(x.drawn for x in dlg.tiles)))
        dlg.close()

    def test_install_here_is_one_click_and_shows_when_done(self):
        win = self.win
        card = win.cards["magpie"]
        card.v = dict(card.v, is_installed=False)
        dlg = win.open_welcome()
        got = []
        card.on_install_default = lambda: (got.append("magpie"), setattr(card, "busy", True))
        dlg.install(card)
        tile = next(x for x in dlg.tiles if x.card is card)
        self.assertEqual(got, ["magpie"])
        self.assertTrue(dlg.install_btns["magpie"].instate(["disabled"]))      # 正在裝：不能再按一次
        self.assertIsNotNone(dlg._job)                                          # 有在裝才看進度
        card.stage, card.stage_pct = "download", 45
        dlg.refresh_installed()
        self.assertEqual(dlg.install_btns["magpie"].cget("text"), "下載中 45%")
        wide = dlg.install_btns["magpie"].winfo_reqwidth()
        card.stage, card.stage_pct = "install", 100
        dlg.refresh_installed()
        self.assertEqual((dlg.install_btns["magpie"].cget("text"), dlg.install_btns["magpie"].winfo_reqwidth()), ("安裝中 100%", wide))
        card.busy, card.stage, card.v = False, None, dict(card.v, is_installed=True)
        dlg.refresh_installed()
        self.assertNotIn("magpie", dlg.install_btns)
        self.assertIs(next(x for x in dlg.tiles if x.card is card), tile)        # 只換下面那一行，封面不重畫
        self.assertIn("✓ 裝好了", self.gui._all_text(tile.foot))
        self.assertIn("開啟", self.gui._all_text(tile.foot))
        opened = []
        self.win.open_app = lambda c: opened.append(c.app["id"])
        next(b for b in tile.foot.winfo_children() if isinstance(b, self.gui.Btn)).invoke()
        self.assertEqual(opened, ["magpie"])                                    # 和卡片上那顆「開啟」同一個動作
        self.assertTrue(until(self.root, lambda: dlg._job is None))              # 裝完就不再看了
        dlg.close()


    def test_buttons_follow_the_new_cards_when_the_view_changes(self):
        """開著這個視窗換排法（卡片 → 精簡）：卡片整張是新的，「開啟」要按到新的那張（tests/monkey.py 抓到的）。"""
        win = self.win
        dlg = win.open_welcome()
        old = win.cards["magpie"]
        win.set_view_mode("list")
        win.set_view_mode("normal")
        win.set_view_mode("compact")
        self.gui._pump(self.root, 3)
        tile = next(x for x in dlg.tiles if x.aid == "magpie")
        self.assertIs(tile.card, win.cards["magpie"])
        self.assertIsNot(tile.card, old)
        opened = []
        win.open_app = lambda c: opened.append(c)
        next(b for b in tile.foot.winfo_children() if isinstance(b, self.gui.Btn)).invoke()
        self.assertEqual(opened, [win.cards["magpie"]])
        dlg.close()

    def test_a_failed_install_says_why_right_there(self):
        """主視窗被這個視窗蓋住：沒裝成的原因寫在那張封面下面，按一下再試（v0.74.0）。"""
        win = self.win
        card = win.cards["magpie"]
        card.v = dict(card.v, is_installed=False)
        dlg = win.open_welcome()
        tile = next(x for x in dlg.tiles if x.card is card)
        self.assertEqual(tile.state, "new")
        card.on_install_default = lambda: card.say("沒有更新：連不上 GitHub", error=True)
        dlg.install(card)
        self.assertEqual((tile.state, dlg.install_btns["magpie"].cget("text")), ("fail", "再試一次"))
        self.assertIn("連不上 GitHub", tile.desc.cget("text").replace("\n", ""))
        card.on_install_default = lambda: setattr(card, "busy", True)
        dlg.install_btns["magpie"].invoke()                                     # 再試一次：變回進度，紅字不見
        self.assertEqual(tile.state, "busy")
        self.assertNotIn("連不上", tile.desc.cget("text"))
        card.busy = False
        dlg.refresh_installed()
        self.assertEqual(tile.state, "new")
        dlg.close()


if __name__ == "__main__":
    unittest.main()
