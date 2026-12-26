"""做到一半換外觀、換首頁、換排法（v0.86.0）：正在收、正在裝、正在打開的要接著做完，畫面也要看得到。

卡片整張是新的，背景那件事拿著的還是舊的那張：以前進度不見、按鈕可以再按一次，「一個一個收」收完這個就停在那裡。"""
import threading
import time
import unittest
from unittest import mock

from tests.helpers import until
from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "這台沒有畫面")
class MidwayTest(unittest.TestCase):
    HOME = "wall"

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.dir = demo.make(owner_mode=True, home=self.HOME)
        self.addCleanup(demo.cleanup, self.dir)
        self.root = tk.Tk()
        self.root.geometry("1100x760+0+0")
        self.win = gui.HubWindow(self.root, self.hub)
        self.addCleanup(lambda: (self.win.close(), self.root.destroy()))
        self.pump()
        self.errors = []
        self.root.report_callback_exception = lambda *a: self.errors.append(a)
        self.go = threading.Event()
        self.addCleanup(self.go.set)

    def pump(self, n=6):
        self.gui._pump(self.root, n)

    # 換外觀、換首頁、改名字（整個重建）、換卡片排法
    def changes(self):
        w = self.win
        return {"外觀": lambda: w.set_theme("dark" if w.theme != "dark" else "light"), "首頁": lambda: w.set_view_mode("normal" if w.home == "wall" else "wall"), "重建": w.rebuild}

    def ready(self):
        return [a for a, c in self.win.cards.items() if (c.v or {}).get("can_receive") and a != "yeephub"]

    def slow_receive(self, calls):
        def receive(aid, on_line=None, **_kw):
            calls.append(aid)
            if on_line:
                on_line("3/4 在這台電腦測試")
            self.go.wait(20)
            return True, 12.0
        return [mock.patch.object(self.hub, "receive", side_effect=receive), mock.patch.object(self.hub, "receive_in_background", return_value=(True, ""))]

    def test_batch_goes_on(self):
        for how, change in self.changes().items():
            with self.subTest(how):
                self.go.clear()
                calls, w = [], self.win
                a, b = self.ready()[:2]
                p1, p2 = self.slow_receive(calls)
                with p1, p2:
                    w.start_batch([a, b], probe=lambda *_a, **_k: (True, ""))
                    self.assertTrue(until(self.root, lambda: w.cards[a].recv_line, 8))
                    change()
                    self.pump()
                    card = w.cards[a]
                    self.assertTrue(card.busy and card.bg_receiving)
                    self.assertEqual(card.recv_step(), (3, 4))                          # 看得到做到哪裡，不是從頭
                    self.assertIn("正在收", card.receiving_text())
                    if w.wall is not None:
                        self.assertIn("正在收", " ".join(self.gui._all_text(w.side)))
                    self.assertIn("正在忙", w.why_closed(card))                         # 不能再按一次
                    self.go.set()
                    self.assertTrue(until(self.root, lambda: w.summary_dlg is not None, 12))
                self.assertEqual(calls, [a, b])
                self.assertFalse(any(c.busy for c in w.cards.values()))
                w.summary_dlg.close()
                self.assertEqual(self.errors, [])

    def test_update_finishes_on_the_new_card(self):
        w = self.win
        aid = next(a for a, c in w.cards.items() if (c.v or {}).get("update") and not c.v.get("dev_folder"))

        def update(_aid, _folder, progress=None, cancel=None):
            progress("download", 1, 4)
            self.go.wait(20)
            progress("download", 3, 4)
            return {"version": "9.9.9", "files": 7}
        with mock.patch.object(self.hub, "preflight", return_value={"ok": True, "problems": [], "running": False}), \
                mock.patch.object(self.hub, "update", side_effect=update):
            w.start_update(w.cards[aid])
            self.assertTrue(until(self.root, lambda: w.cards[aid].stage_pct == 25, 8))
            old = w.cards[aid]
            self.changes()["外觀"]()
            self.pump()
            card = w.cards[aid]
            self.assertIsNot(card, old)
            self.assertEqual((card.busy, card.stage, card.stage_pct), (True, "download", 25))
            self.assertIs(card.cancel, old.cancel)                                      # 新的這張一樣可以取消
            self.go.set()
            self.assertTrue(until(self.root, lambda: not w.cards[aid].busy, 8))
        self.assertIn("9.9.9", w.cards[aid].said[0])
        self.assertEqual(self.errors, [])

    def test_opening_and_what_was_said(self):
        w = self.win
        card = w.cards["magictool"]
        card.opening = True
        w.cards["daybook"].say("打不開：找不到檔案", error=True)
        self.changes()["外觀"]()
        self.pump()
        self.assertTrue(w.cards["magictool"].opening)
        self.assertEqual(w.cards["daybook"].said, ("打不開：找不到檔案", True))
        w.q.put(("openfail", card, 3, None))                                            # 換外觀前按的，換了以後才知道沒開起來
        self.assertTrue(until(self.root, lambda: w.cards["magictool"].fail, 5))
        self.assertFalse(w.cards["magictool"].opening)
        self.assertIn("沒有開起來", w.cards["magictool"].said[0])


class MidwayCardsTest(MidwayTest):
    """首頁是卡片的時候也一樣；多兩件只有卡片才有的事。"""
    HOME = "cards"

    def test_hidden_by_a_search(self):
        """正在收的、排著隊的剛好被搜尋藏起來：換外觀之後照樣收完。"""
        w, calls = self.win, []
        a, b = self.ready()[:2]
        p1, p2 = self.slow_receive(calls)
        with p1, p2:
            w.start_batch([a, b], probe=lambda *_a, **_k: (True, ""))
            self.assertTrue(until(self.root, lambda: calls, 8))
            w.search.set("tallomi")
            self.pump()
            self.changes()["外觀"]()
            self.pump()
            self.assertTrue(w.cards[a].busy)
            self.go.set()
            self.assertTrue(until(self.root, lambda: w.summary_dlg is not None, 12))
        self.assertEqual(calls, [a, b])
        w.search.set("")
        self.pump()
        self.assertTrue(w.cards[a].winfo_ismapped())
        self.assertEqual(self.errors, [])

    def test_open_list_window_keeps_working(self):
        """「收更新」的小視窗開著時換了排法：「只收這個」按的是現在的那張卡片。"""
        w = self.win
        dlg = w.open_receive_batch()
        aid = self.ready()[0]
        w.cards[aid].destroy()
        w.cards.pop(aid)
        w.layout()
        self.pump()
        with mock.patch.object(w, "start_receive") as go:
            dlg.one_btns[aid].invoke()
        self.assertIs(go.call_args[0][0], w.cards[aid])


if __name__ == "__main__":
    unittest.main()
