"""v0.23.0：收更新程式寫了「收完」就不再等視窗關掉（卡片不會一直寫「收更新視窗執行中」）；
Yeep Hub 自己正在收的那一次，就算收更新程式記成「資料夾」，也不說成「資料夾的收更新正在收／收了」。"""
import os
import subprocess
import threading
import time
import unittest

from yeephub import demo, owner
from yeephub.yeep_core import receivemark as RM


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
        self.hub.marks = True
        owner_poll = owner.FINISH_POLL_S
        owner.FINISH_POLL_S = 0.05
        self.addCleanup(setattr, owner, "FINISH_POLL_S", owner_poll)

    def test_window_left_open_does_not_keep_card_busy(self):
        procs, seen = [], {}

        def popen(cmd, cwd=None, env=None, **kw):
            p = HangingProc()
            procs.append(p)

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
        self.assertLess(time.monotonic() - t0, 5)                              # 沒有等到視窗關掉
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
