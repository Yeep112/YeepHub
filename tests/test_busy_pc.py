"""收更新開始時卡片不變高、這台電腦正在跑別的測試時先提醒（v0.57.0）。資料都是示範的，不看這台電腦真的有沒有在跑。"""
import os
import subprocess
import time
import unittest
from unittest import mock

from tests.helpers import until
from yeephub import demo, procs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class RunnerProcessTest(unittest.TestCase):
    def ask(self, platform, code=0, out=""):
        seen = []

        def run(cmd, **kw):
            seen.append(cmd)
            return subprocess.CompletedProcess(cmd, code, out, "")
        with mock.patch.object(procs.sys, "platform", platform):
            return procs.tests_running(run), seen[0]

    def test_asks_for_one_name_only(self):
        yes, cmd = self.ask("win32", out='"Runner.Worker.exe","1234","Console","1","80,000 K"\r\n')
        self.assertTrue(yes)
        self.assertEqual(cmd[:3], ["tasklist", "/FI", "IMAGENAME eq Runner.Worker.exe"])      # 不列出別的程式、不讀指令列
        self.assertFalse(self.ask("win32", out="INFO: No tasks are running which match the specified criteria.\r\n")[0])
        self.assertTrue(self.ask("darwin", code=0, out="55\n")[0])
        self.assertFalse(self.ask("darwin", code=1)[0])

    def test_unknown_does_not_block(self):
        self.assertFalse(procs.tests_running(mock.Mock(side_effect=OSError("沒有這個指令"))))
        self.assertFalse(procs.tests_running(mock.Mock(side_effect=subprocess.TimeoutExpired("x", 1))))
        self.assertTrue(os.environ.get("YEEPHUB_NO_RUNNER_CHECK"))              # 測試時不看這台電腦真的有沒有
        self.assertFalse(procs.tests_running())


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ReceiveStartTest(unittest.TestCase):
    SCALE = None                # 螢幕縮放：下面 125%、150% 各再跑一次同樣的測試

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        if self.SCALE:           # Tk 的縮放整個行程共用：這個測試跑完要設回去
            self.addCleanup(gui.tk_scaling, gui.tk_scaling(self.SCALE * 96 / 72))
            # Windows 查得到螢幕真的 DPI（雲端 96）：發現和 tk 的縮放不一樣會整個重排回 100%，卡片全部換新的
            p = mock.patch.object(gui, "window_dpi", lambda root: None)
            p.start()
            self.addCleanup(p.stop)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        self.root.geometry("1250x900+0+0")     # 卡片夠寬：沒有向量字型的雲端 Linux 字特別寬，不要剛好換行
        self.aid = next(c.app["id"] for c in self.win.receive_cards() if c.v.get("can_receive") and c.app["id"] != "tallomi")
        self.card = self.win.cards[self.aid]
        self.card.v["pending"].update(ci_state="success", ci_text="全部通過")
        self.card.refresh(self.hub.view(self.card.app))
        self.hub.online = lambda probe=None: True
        self.hub.receive_in_background = lambda aid, platform=None, confirmed=True: (True, "")
        self.got, self.go = [], None
        self.hub.receive = self.receive
        p = mock.patch.object(gui.messagebox, "askokcancel", return_value=True)
        p.start()
        self.addCleanup(p.stop)
        gui._pump(self.root, 8)

    def tearDown(self):
        self.go = True
        until(self.root, lambda: not self.card.busy, 5)
        self.win.close()
        self.root.destroy()

    def receive(self, aid, on_line=None, **kw):
        self.got.append(aid)
        end = time.time() + 20
        while not self.go and time.time() < end:
            time.sleep(0.02)
        return True, 2.0

    def spots(self):
        """每張卡片的位置和高度。同一列的卡片會晚一點點才對齊高度（even_rows）：等它排完再量，不然慢的電腦量到一半的樣子。"""
        self.gui._pump(self.root, 6)
        self.assertTrue(until(self.root, lambda: not self.win._even_job, settle=4))
        return {a: (c.winfo_rooty() - self.win.inner.winfo_rooty(), c.winfo_height()) for a, c in self.win.cards.items()}

    def test_nothing_moves_when_it_starts(self):
        for view in ("normal", "compact", "list"):
            with self.subTest(view):
                if view != "normal":
                    self.go = True
                    until(self.root, lambda: not self.card.busy)
                    self.go = None
                    self.win.clear_finished(self.aid)
                    self.win.set_view_mode(view)
                    self.assertTrue(self.win.compact)
                    self.card = self.win.cards[self.aid]
                    self.got.clear()
                self.card.say("上一次的訊息")
                before = self.spots()
                self.win.start_receive(self.card)
                self.assertTrue(until(self.root, lambda: self.got))
                self.assertEqual(self.spots(), before)
                self.assertIn("正在收 v", self.card.pend_lbl.cget("text"))
                self.assertNotIn("上一次", self.card.msg.cget("text"))
                self.win.q.put(("recvline", self.card, "3/4 套用到你的資料夾並在你的電腦上測試…"))
                self.win.q.put(("recvline", self.card, "......... 緊接著一堆測試的點點"))      # 併在一起畫：不能漏掉第幾步
                self.assertTrue(until(self.root, lambda: self.card.recv_line.startswith("....")))
                self.assertEqual(self.card.recv_step(), (3, 4))
                # 列表的那顆收的時候寬度不變，字寫短一點（v0.61.0）
                self.assertIn("收 3/4" if view == "list" else "收更新中 3/4", self.card.receive_btn._text)
                self.assertEqual(self.spots(), before)

    def gone_after_receive(self):
        """像真的一樣：收完以後就沒有待收的版本了。"""
        view = self.hub.view

        def after(app, *a, **k):
            v = view(app, *a, **k)
            if app["id"] == self.aid and self.go:
                v = dict(v, pending=None, can_receive=False)
            return v
        self.hub.view = after

    def labels(self):
        return [str(w.cget("text")) for w in self.gui._descendants(self.card) if w.winfo_class() == "Label" and w.winfo_ismapped()]

    def test_nothing_moves_when_it_finishes(self):
        """v0.58.0：收完寫在原本「待收」的位置，下面的卡片不動；過一會兒才收掉。"""
        self.gone_after_receive()
        self.card.say("上一次的訊息")
        before = self.spots()
        self.win.start_receive(self.card)
        self.assertTrue(until(self.root, lambda: self.got))
        self.go = True
        self.assertTrue(until(self.root, lambda: self.aid in self.win.recv_done and not self.card.busy))
        self.assertEqual(self.spots(), before)
        self.assertTrue(any("收更新完成" in t for t in self.labels()))
        self.assertFalse(any("待收" in t for t in self.labels()))
        d = self.win.recv_done[self.aid]
        with mock.patch.object(self.win, "_pointer_inside", return_value=(5, 5)):       # 滑鼠剛動過：先不收掉
            self.win._finished_tick(self.aid, d, (1, 1))
            self.assertIsNotNone(self.card.finished())
            d["t"] -= self.win.FINISHED_MAX_S + 1                                       # 一直在動也不會永遠留著
            self.win._finished_tick(self.aid, d, (1, 1))
        self.assertIsNone(self.card.finished())
        self.spots()
        self.assertFalse(any("收更新完成" in t for t in self.labels()))
        self.assertFalse(self.card.msg.winfo_ismapped())                                # 撐高度的空白行也收掉

    def test_finished_in_list_and_when_a_newer_one_waits(self):
        self.gone_after_receive()
        for view in ("list", "compact"):                                               # 精簡的一格一格也一樣（v0.61.0）
            with self.subTest(view):
                self.go = None
                self.win.clear_finished(self.aid)
                self.got.clear()
                self.win.set_view_mode(view)
                self.card = self.win.cards[self.aid]
                before = self.spots()
                self.win.start_receive(self.card)
                self.assertTrue(until(self.root, lambda: self.got))
                self.assertEqual(self.spots(), before)
                self.go = True
                self.assertTrue(until(self.root, lambda: self.aid in self.win.recv_done and not self.card.busy))
                self.assertEqual(self.spots(), before)
                # 那顆標籤和它換掉的「待收 v…」一樣寬（「已收 v…」）：標籤那一排不會被擠到名字下面一行
                self.assertEqual(len([t for t in self.labels() if t.startswith("已收 v")]), 1, self.labels())
                self.assertFalse(any("收更新完成" in t for t in self.labels()))
        self.go = None                                                                 # 又有一版在等，版本不一樣：直接看新的
        self.win.recv_done[self.aid]["version"] = "0.0.1"
        self.card.refresh(self.hub.view(self.card.app))
        self.assertIsNone(self.card.finished())

    def test_a_message_does_not_change_the_card_next_to_it(self):
        """對齊一列高度時不算下面那行訊息：不然訊息一出現或一消失，隔壁那張就跟著拉長、縮短。"""
        self.card.say("")
        self.spots()
        own = self.card.own_height()
        self.card.say("已經開啟")
        self.spots()
        self.assertGreater(self.card.winfo_reqheight(), own)
        self.assertEqual(self.card.own_height(), own)

    def test_long_status_is_not_hidden_behind_the_search_box(self):
        """使用者 2026-12-24 的截圖：右上角「…更新…（不開視窗，跑完跳通知）」左半邊被搜尋框蓋住。"""
        win = self.win
        for text in ("收更新：3/4 套用到你的資料夾並在你的電腦上測試，這一步最久", "好了"):
            win.show_flash(text, force=True)
            isl = win.island
            self.assertTrue(until(self.root, lambda: win._header_job is None and abs(isl.cur_w - isl.target_w) < 1))
            box = win.header.bbox("island")
            search = win.search_box.winfo_x() + win.search_box.winfo_width()
            self.assertGreaterEqual(box[0], search, text)

    def test_progress_line_follows_the_usual_time(self):
        card = self.card
        card.busy = card.bg_receiving = True
        with mock.patch.object(type(card), "receive_expected", return_value=200):
            card.recv_t0 = 1000
            self.assertEqual([card.recv_pct(now) for now in (1001, 1100, 1190, 9000)], [3, 50, 95, 95])
        card.busy = card.bg_receiving = False
        self.assertIsNone(card.recv_pct(2000))
        self.assertEqual(card.receiving_text(), "")

    def test_busy_computer_asks_first(self):
        win = self.win
        with mock.patch.object(self.gui.procs, "tests_running", return_value=True):
            win.start_receive(self.card)
            self.assertTrue(until(self.root, lambda: win.busy_dlg is not None))
            self.assertEqual(self.got, [])                                    # 還沒收
            self.assertFalse(self.card.busy)
            win.busy_dlg.now_btn.invoke()                                      # 現在就收
            self.assertTrue(until(self.root, lambda: self.got == [self.aid]))
            self.assertIsNone(win.busy_dlg)

    def test_wait_then_only_reminds(self):
        win, answers = self.win, [True, True, False]
        win.RUNNER_EVERY_MS = 20
        with mock.patch.object(self.gui.procs, "tests_running", side_effect=lambda *a: answers.pop(0) if answers else False):
            win.start_receive(self.card)
            self.assertTrue(until(self.root, lambda: win.busy_dlg is not None))
            win.busy_dlg.wait_btn.invoke()
            self.assertTrue(until(self.root, lambda: win.notice_state))
        self.assertIn("跑完了", win.notice_state["text"])
        self.assertEqual(self.got, [])                                        # 不會自己收
        self.assertIsNone(win._runner_wait)                                    # 不再看了
        win.notice_state["buttons"][0][1]()                                     # 按「收更新」才收
        self.assertTrue(until(self.root, lambda: self.got == [self.aid]))

    # ---- 使用者 2026-12-26 22:02 的截圖「收更新訊息衝突」（v0.66.0）----
    def test_it_does_not_say_ready_while_something_is_being_received(self):
        win = self.win
        win.RUNNER_EVERY_MS = 20
        other = next(c for a, c in win.cards.items() if a != self.aid)
        other.busy = other.bg_receiving = True
        with mock.patch.object(self.gui.procs, "tests_running", return_value=False):
            win.wait_for_tests([self.aid])
            until(self.root, lambda: win.notice_state, 0.5)
            self.assertIsNone(win.notice_state)                                # 一次只收一個：別的正在收，還不能說可以收
            other.busy = other.bg_receiving = False
            self.assertTrue(until(self.root, lambda: win.notice_state))
        self.assertIn("現在可以收", win.notice_state["text"])
        self.card.v["pending"]["ci_state"] = "running"                          # 那一版的雲端還在跑：也還不行
        self.assertTrue(win._not_yet([self.aid]))

    def test_starting_another_one_takes_the_ready_line_away_until_it_is_done(self):
        win = self.win
        win.tests_finished([self.aid])
        self.assertTrue(win.notice_state["ready"])
        other = next(c for a, c in win.cards.items() if a != self.aid and c.v.get("can_receive"))
        with mock.patch.object(self.gui.procs, "tests_running", return_value=False):
            win._run_receive(other)
            self.assertIsNone(win.notice_state)
            self.assertEqual(win._runner_wait["ids"], [self.aid])               # 收完再提醒
        win._runner_wait = None

    def test_batch_waits_too_and_cancel_leaves_nothing_half_done(self):
        win = self.win
        ids = [c.app["id"] for c in win.receive_cards() if c.v.get("can_receive")]
        with mock.patch.object(self.gui.procs, "tests_running", return_value=True):
            win.start_batch(ids)
            self.assertTrue(until(self.root, lambda: win.busy_dlg is not None))
            win.busy_dlg.close()
        self.assertEqual((win._batch, win._receive_chain, self.got), ([], False, []))
        self.assertIsNone(win._runner_wait)

    def test_tallomi_pauses_the_runner_itself(self):
        with mock.patch.object(self.gui.procs, "tests_running", return_value=True) as ask:
            self.assertEqual(self.win._before_receive(["tallomi"]), (True, False))
            ask.assert_not_called()
            self.assertEqual(self.win._before_receive(["magictool"]), (True, True))



class Scaled125Test(ReceiveStartTest):
    """放大到 125% 的螢幕（v0.61.0）：收更新開始、收完，一樣一張卡片都不動。
    以前只在 100% 測：字放大以後按鈕那一排比較容易換行，125%、150% 各有一種情況會跳（列表裡剛收完、列表裡開始收）。"""
    SCALE = 1.25
    # 跟縮放沒關係的（進度怎麼算、先問、等、排隊、Tallomi）只在 100% 測一次：每個都要重開一次視窗，雲端 Windows 很慢（v0.72.0）
    test_progress_line_follows_the_usual_time = test_busy_computer_asks_first = test_wait_then_only_reminds = None
    test_it_does_not_say_ready_while_something_is_being_received = test_starting_another_one_takes_the_ready_line_away_until_it_is_done = None
    test_batch_waits_too_and_cancel_leaves_nothing_half_done = test_tallomi_pauses_the_runner_itself = None


class Scaled150Test(Scaled125Test):
    SCALE = 1.5


if __name__ == "__main__":
    unittest.main()
