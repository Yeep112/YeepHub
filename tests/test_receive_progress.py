"""收更新進行中：卡片、標題列、右下角圖示的進度；很多行時不卡；收完就不再等視窗關掉。

從 test_v0130、test_v0140、test_v0150、test_v0190、test_v0230 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import os
import subprocess
import threading
import time
import unittest
from unittest import mock

from tests.helpers import FakeTray, isolate_marks, tempdir, write
from yeephub import demo, owner
from yeephub.yeep_core import receivemark as RM

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class HangingProc:
    """像停在「按任意鍵」的收更新視窗：不關。"""

    def __init__(self):
        self.closed = threading.Event()

    def wait(self, timeout=None):
        if timeout is None:
            self.closed.wait()
            return 0
        if self.closed.wait(timeout):
            return 0
        raise subprocess.TimeoutExpired("cmd", timeout)

    def poll(self):
        return 0 if self.closed.is_set() else None


class ConfirmTest(unittest.TestCase):
    def test_env_only_when_confirmed(self):
        with tempdir() as d:
            seen = []

            class P:
                def wait(self):
                    return 0

            def popen(cmd, cwd=None, **kw):
                seen.append(kw["env"])
                return P()
            info = {"clone": d, "receive": os.path.join(d, "收更新.bat")}
            with mock.patch.dict(os.environ, {"YEEP_RECEIVE_CONFIRMED": "1"}):     # 外面殘留的不能帶進去
                owner.run_receive(info, popen=popen, platform="linux", mark=False)
                owner.run_receive(info, popen=popen, platform="linux", mark=False, confirmed=True)
            self.assertNotIn("YEEP_RECEIVE_CONFIRMED", seen[0])
            self.assertEqual(seen[1]["YEEP_RECEIVE_CONFIRMED"], "1")

    def test_honors_confirm(self):
        with tempdir() as d:
            write(os.path.join(d, "tools", "receive_update.ps1"), "if ($env:YEEP_RECEIVE_CONFIRMED -eq '1') {}")
            write(os.path.join(d, "old.py"), "input('收下並發佈？')")
            self.assertTrue(owner.honors_confirm(d, "tools/receive_update.ps1"))
            self.assertFalse(owner.honors_confirm(d, "old.py"))                       # 舊版的收更新：開視窗
            self.assertFalse(owner.honors_confirm(d, "nothing.py"))
            self.assertFalse(owner.honors_confirm(d, "../x"))
            self.assertFalse(owner.honors_confirm(None, "x"))

    def test_background_only_when_program_knows(self):
        hub, dd = demo.make(owner_mode=True)
        try:
            hub.ui_set("receive_bg", True)
            with tempdir() as d:
                write(os.path.join(d, "lta", "updater.py"), "os.environ.get('YEEP_RECEIVE_CONFIRMED')")
                hub.owners["lowtempanalysis"] = dict(hub.owners.get("lowtempanalysis") or {}, clone=d)
                self.assertEqual(hub.receive_in_background("lowtempanalysis", platform="win32"), (True, ""))
                ok, why = hub.receive_in_background("lowtempanalysis", platform="win32", confirmed=False)
                self.assertFalse(ok)
                self.assertIn("AI", why)                                             # AI 叫的：視窗裡自己確認
                write(os.path.join(d, "lta", "updater.py"), "input()")
                self.assertFalse(hub.receive_in_background("lowtempanalysis", platform="win32")[0])
                hub.owners["tallomi"] = dict(hub.owners.get("tallomi") or {}, clone=d)   # 不讀真的 D:\pennyworth（v0.28.0）
                self.assertFalse(hub.receive_in_background("tallomi", platform="win32")[0])    # 還沒認得的 Tallomi：開視窗
        finally:
            demo.cleanup(dd)


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class LiveProgressTest(unittest.TestCase):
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

    def _wait(self, secs=0.5):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def test_live_progress(self):
        from yeephub import receivelog as RL
        win = self.win
        card = next(c for c in win.receive_cards())
        aid = card.app["id"]
        log = RL.tail_path(aid)
        write(log, "1/4 抓 GitHub 上的 pending…\n")
        card.busy, card.bg_receiving = True, True
        card.refresh(self.hub.view(card.app))
        texts = [b.cget("text") for b in self.gui._descendants(card) if isinstance(b, self.gui.Btn)]
        self.assertIn("看進度", texts)
        dlg = card.on_receive_progress()
        self.assertIn("1/4", dlg.txt.get("1.0", "end"))
        with open(log, "a", encoding="utf-8") as f:
            f.write("3/4 套用並測試…\n")
        dlg._live_size = -2
        if dlg._live_job:
            dlg.top.after_cancel(dlg._live_job)
        dlg._live_tick()
        self.assertIn("3/4", dlg.txt.get("1.0", "end"))
        self.assertIsNotNone(dlg._live_job)                                          # 還在收：繼續跟著
        card.busy = False
        dlg.top.after_cancel(dlg._live_job)
        dlg._live_tick()
        self.assertIsNone(dlg._live_job)
        self.assertIn("跑完了", dlg.note.cget("text"))
        dlg.close()
        card.bg_receiving = False


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class BatchProgressTest(unittest.TestCase):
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

    def test_tray_tip_follows_receive(self):
        win = self.win
        win.tray = FakeTray()
        tips = []
        win.tray.set_tip = tips.append
        card = next(iter(win.cards.values()))
        self.assertEqual(win.update_tray_tip(), self.hub.name)
        card.busy, card.bg_receiving, card.recv_line = True, True, "3/4 套用並測試…"
        self.assertEqual(win.update_tray_tip(), f"{self.hub.name}：正在收 {card.app['name']} 3/4")
        win._batch_total, win._batch, win._receive_chain = 3, ["x"], True
        self.assertIn(f"第 2／3 個 {card.app['name']} 3/4", win.update_tray_tip())
        win._batch_total, win._batch, win._receive_chain = 0, [], False
        card.busy, card.bg_receiving = False, False
        self.assertEqual(win.update_tray_tip(), self.hub.name)
        self.assertEqual(tips[-1], self.hub.name)

    def test_batch_note(self):
        g = self.gui
        ok = {"app": "a", "name": "A", "state": "ok"}
        self.assertEqual(g.batch_note([ok, dict(ok, app="b")], 720), "2 個都發佈了（12 分鐘）")
        res = [ok, {"app": "m", "name": "Magic Tool", "state": "fail", "text": "測試沒過"},
               {"app": "c", "name": "C", "state": "stop"}]
        text = g.batch_note(res, 0)
        self.assertEqual(text, "1 個發佈了；Magic Tool 沒有發佈：測試沒過；1 個沒收")
        self.assertEqual(g.batch_note_app(res), "m")
        self.assertIsNone(g.batch_note_app([ok]))

    def test_batch_in_background_one_summary(self):
        win = self.win
        win.tray = FakeTray()
        win.root.withdraw()
        self.gui._pump(self.root, 2)
        win._batch_results = [{"app": "a", "name": "A", "state": "ok", "version": "1", "secs": 5},
                              {"app": "b", "name": "B", "state": "ok", "version": "2", "secs": 5}]
        win._batch_t0 = time.time() - 600
        dlg = win.batch_summary()
        self.assertEqual(len(win.tray.notes), 1)                           # 只跳一個總結
        self.assertIn("2 個都發佈了", win.tray.notes[0][1])
        dlg.close()


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class HeaderProgressTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1100x760")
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

    def test_receive_button_shows_step(self):
        win = self.win
        card = next(c for c in win.receive_cards() if c.receive_btn is not None)
        card.busy, card.bg_receiving, card.recv_line = True, True, "3/4 套用並測試…"
        card.refresh(self.hub.view(card.app))
        self.assertEqual(card.receive_btn.cget("text"), "收更新中 3/4")
        self.assertEqual(round(card.receive_btn.progress_pct), 75)
        self.assertEqual(card.receive_btn.reason, "正在收更新")
        card.busy, card.bg_receiving, card.recv_line = False, False, ""
        card.refresh(self.hub.view(card.app))


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class ReceiveFloodTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)
        self.card = next(iter(self.win.cards.values()))
        self.card.busy, self.card.bg_receiving, self.card.recv_t0 = True, True, time.time()

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def _count(self, obj, name):
        calls = []
        orig = getattr(obj, name)

        def wrap(*a, **k):
            calls.append(a)
            return orig(*a, **k)
        setattr(obj, name, wrap)
        return calls

    def test_many_lines_one_update(self):
        win, card = self.win, self.card
        says = self._count(card, "show_receiving")
        isl = self._count(win, "island_changed")
        for i in range(3000):
            win.q.put(("recvline", card, f"tests/test_x.py::test_{i} PASSED [{i % 100}%]"))
        t0 = time.perf_counter()
        win._poll()
        spent = time.perf_counter() - t0
        self.assertLessEqual(len(says), 1)                               # 3000 行：卡片只改一次
        self.assertLessEqual(len(isl), 1)
        self.assertLess(spent, 1.0)
        self.assertIn("99%", card.recv_line)                              # 是最後一行（v0.66.0 起寫成「測試跑到 99%」）
        for i in range(50):                                               # 0.4 秒內又來的：先記著
            win.q.put(("recvline", card, f"第 {i} 行"))
        win._poll()
        self.assertLessEqual(len(says), 1)
        self.assertIsNotNone(win._recv_job)
        deadline = time.time() + 3
        while win._recv_job is not None and time.time() < deadline:
            self.root.update()
            time.sleep(0.02)
        self.assertEqual(card.recv_line, "第 49 行")                     # 到時間一起更新
        self.assertEqual(len(says), 2)
        win.q.put(("recvline", card, "第 49 行"))                         # 一樣的字：不動畫面
        win._recv_last = 0
        win._poll()
        self.assertEqual(len(says), 2)

    def test_line_after_done_is_dropped(self):
        win, card = self.win, self.card
        card.recv_line = ""
        win.q.put(("recvline", card, "最後一行"))
        win.q.put((card, lambda c, r, e: None, None, None))                # 收完了（同一輪）
        win._poll()
        self.assertFalse(card.busy)
        self.assertEqual(card.recv_line, "")                             # 收完之後不會又跳回進度

    def test_download_progress_only_last(self):
        win, card = self.win, self.card
        calls = self._count(card, "progress")
        for i in range(500):
            win.q.put(("progress", card, "download", i * 1000, 500000))
        win._poll()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], 499000)


class WaitTest(unittest.TestCase):
    def test_returns_when_marked_done(self):
        p, calls = HangingProc(), []
        fin = lambda: calls.append(1) or len(calls) >= 2
        t0 = time.monotonic()
        self.assertIsNone(owner.wait_receive(p, fin, log=None, poll=0.05))
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(len(calls), 2)

    def test_waits_a_little_for_the_tail_log(self):
        p = HangingProc()
        t0 = time.monotonic()
        owner.wait_receive(p, lambda: True, log="/nonexistent/tail.txt", poll=0.05, tail_wait=0.6)
        self.assertGreaterEqual(time.monotonic() - t0, 0.5)

    def test_window_closed_first_gives_exit_code(self):
        p = HangingProc()
        p.closed.set()
        self.assertEqual(owner.wait_receive(p, lambda: False, poll=0.05), 0)

    def test_old_fakes_and_errors(self):
        class Old:
            def wait(self):
                return 3
        self.assertEqual(owner.wait_receive(Old(), lambda: True), 3)       # 不收 timeout 的假程式
        p = HangingProc()
        threading.Timer(0.3, p.closed.set).start()
        self.assertEqual(owner.wait_receive(p, lambda: 1 / 0, poll=0.05), 0)   # 讀不到紀錄：照舊等視窗關


class HubReceiveTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, self.d)
        self.aid = next(a for a, info in self.hub.owners.items() if info
                        and owner.can_receive(self.hub.store.get_cache(a, "pending")[0])[0])
        self.clone = os.path.join(self.d, "clone")
        os.makedirs(os.path.join(self.clone, ".git"))
        self.hub.owners[self.aid] = dict(self.hub.owners[self.aid], clone=self.clone)
        isolate_marks(self.hub, self.d, keep=self.aid)
        self.hub.marks = True
        owner_poll = owner.FINISH_POLL_S
        owner.FINISH_POLL_S = 0.05
        self.addCleanup(setattr, owner, "FINISH_POLL_S", owner_poll)

    def test_window_left_open_does_not_keep_card_busy(self):
        procs, seen = [], {}

        def popen(cmd, cwd=None, env=None, **kw):
            p = HangingProc()
            procs.append(p)
            threading.Timer(20, p.closed.set).start()     # 出錯時也不會一直卡著：20 秒後視窗自己「關掉」

            def program():                         # 收更新程式：開始、記成「資料夾」（有的收更新沒讀到環境變數）、收完、停在按任意鍵
                time.sleep(0.2)
                RM.start(cwd, "9.9.9", by="folder", pid=os.getpid())
                v = self.hub.view(self.hub.app(self.aid))
                seen["busy"] = v["receive_busy"]
                seen["news"] = self.hub.receive_news()
                time.sleep(0.2)
                RM.finish(cwd, "published", "9.9.9")
                seen["news_after"] = self.hub.receive_news()
            threading.Thread(target=program, daemon=True).start()
            return p
        self.addCleanup(lambda: [p.closed.set() for p in procs])
        orig = owner.wait_receive
        owner.wait_receive = lambda proc, finished=None, log=None: orig(proc, finished, log, poll=0.05, tail_wait=0.2)
        self.addCleanup(setattr, owner, "wait_receive", orig)
        t0 = time.monotonic()
        _done, secs = self.hub.receive(self.aid, popen=popen)
        self.assertLess(time.monotonic() - t0, 12, seen)                       # 沒有等到視窗關掉（20 秒）；雲端 Windows 有時候慢
        self.assertIn(self.aid, self.hub.window_left)
        self.assertEqual(seen["busy"], "")                                      # 不說「資料夾的收更新正在收」
        self.assertEqual(seen["news"], [])
        self.assertEqual(seen["news_after"], [])                                # 也不說「資料夾的收更新收了」
        self.assertEqual(self.hub.receive_news(), [])
        self.assertEqual(self.hub.receiving, {})
        self.assertFalse(any("資料夾" in e["text"] for e in self.hub.events(self.aid)))

    def test_older_record_does_not_count(self):
        RM.start(self.clone, "1.0.0", by="folder", pid=os.getpid(), now=time.time() - 3600)
        RM.finish(self.clone, "published", "1.0.0", now=time.time() - 3500)
        self.assertFalse(self.hub.mark_done_since(self.aid, time.time()))
        self.assertTrue(self.hub.mark_done_since(self.aid, time.time() - 3700))

    def test_real_folder_receive_still_announced(self):
        RM.start(self.clone, "1.2.3", by="folder", pid=os.getpid())
        RM.finish(self.clone, "published", "1.2.3")
        self.assertEqual([a for a, _t in self.hub.receive_news()], [self.aid])  # 沒在從 Yeep Hub 收：照舊說


if __name__ == "__main__":
    unittest.main()
