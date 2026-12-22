"""v0.30.0：搜尋框打狀態、指令面板最近用過和「？」、右下角「1 小時內不要通知」、動態只看收更新／沒成功的、卡片訊息 10 分鐘後收成一行。"""
import time
import unittest

from yeephub import demo, tray

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class TrayTest(unittest.TestCase):
    def test_quiet_item(self):
        ids = [i for i, _t in tray.menu_items(owner=True)]
        self.assertIn(5, ids)
        self.assertEqual(tray.ACTIONS[5], "quiet")
        self.assertLess(ids.index(5), ids.index(9))


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class GuiTest(unittest.TestCase):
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

    def test_search_status_words(self):
        win, hub = self.win, self.hub
        views = {a["id"]: (a, hub.view(a)) for a in hub.apps()}
        for word, test in (("待收", lambda v: self.gui.has_pending(v)), ("有新版", lambda v: self.gui.card_status(v) == "update"),
                           ("沒裝", lambda v: not v["is_installed"]), ("已安裝", lambda v: bool(v["is_installed"]))):
            win.search.set(word)
            got = {aid for aid, (a, v) in views.items() if win.matches(a, v)}
            self.assertEqual(got, {aid for aid, (a, v) in views.items() if test(v)}, word)
        win.search.set("magic")                              # 一般的字照舊找名字
        self.assertEqual({aid for aid, (a, v) in views.items() if win.matches(a, v)}, {"magictool"})
        win.search.set("")

    def test_palette_recent_and_help(self):
        win = self.win
        pal = self.gui.Palette(win)
        acts = pal.matches("?")
        self.assertTrue(acts)
        self.assertFalse(any(it["text"].startswith("打開 ") for it in acts))
        self.assertEqual(pal.matches("？"), acts)
        k = next(i for i, it in enumerate(pal.shown) if it["text"] == "體檢") if any(
            it["text"] == "體檢" for it in pal.shown) else None
        pal.shown = [it for it in pal.items if it["text"] == "體檢"]
        ran = []
        pal.shown[0] = dict(pal.shown[0], run=lambda: ran.append(1))
        pal.run(0)
        self.gui._pump(self.root, 3)
        self.assertEqual(self.hub.ui_get("palette_recent"), ["體檢"])
        pal2 = self.gui.Palette(win)
        self.assertEqual(pal2.matches("")[0]["text"], "體檢")          # 最近用過的排最前面
        pal2.close()
        del k

    def test_tray_quiet_and_no_news_while_focused(self):
        from tests.test_v0110 import FakeTray
        win = self.win
        win.tray = FakeTray()
        win.on_tray("quiet")
        self.assertTrue(win.focus_active())
        win.hide_to_background("tray")
        self.gui._pump(self.root, 2)
        aid = next(iter(win.cards))
        self.hub.news_to_tell = lambda: [("update", aid, "9.9")]
        n = len(win.tray.notes)
        self.assertTrue(win.tell_news())
        self.assertEqual(len(win.tray.notes), n)                       # 專注時不跳
        win.on_tray("quiet")
        self.assertFalse(win.focus_active())

    def test_activity_filters(self):
        hub, win = self.hub, self.win
        aid = next(iter(win.cards))
        hub.log_event("receive", aid, "收更新 v1：已發佈")
        hub.log_event("receive", aid, "收更新 v2：沒有發佈（測試沒過）")
        hub.log_event("open", aid, "打開")
        dlg = self.gui.ActivityDialog(win)
        allev = hub.events()
        dlg.set_only("receive")
        self.assertTrue(all(e["kind"] == "receive" for e in dlg.pick(allev)))
        dlg.set_only("failed")
        got = dlg.pick(allev)
        self.assertTrue(got and all("沒有發佈" in e["text"] or e["kind"] == "openfail" or "失敗" in e["text"] for e in got))
        dlg.set_only("failed")                                         # 再按一次＝取消
        self.assertEqual(dlg.pick(allev), allev)
        dlg.close()

    def test_card_message_settles(self):
        card = next(iter(self.win.cards.values()))
        card.say("收更新完成，花了 1 分 20 秒（收更新視窗還開著，看完可以關掉）\n第二行")
        self.assertIsNotNone(card._msg_job)
        self.assertTrue(card.settle_msg())
        self.assertNotIn("\n", card.msg.cget("text"))
        self.assertLessEqual(len(card.msg.cget("text")), 40)
        card.say("x")
        card.busy = True
        self.assertFalse(card.settle_msg())                             # 還在跑的不動
        card.busy = False
        card.say("")
        self.assertIsNone(card._msg_job)


if __name__ == "__main__":
    unittest.main()
