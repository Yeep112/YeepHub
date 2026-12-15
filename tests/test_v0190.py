"""v0.19.0：背景收更新時捲動不卡（2026-12-15 影片：收 Yeep Hub 時捲動一頓一頓）。
測試一秒印好幾百行：每個軟體只留最後一行、最多 0.4 秒更新一次卡片／動態島／右下角圖示；下載進度也只畫最後一筆。"""
import time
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
        says = self._count(card, "say")
        isl = self._count(win, "island_changed")
        for i in range(3000):
            win.q.put(("recvline", card, f"tests/test_x.py::test_{i} PASSED [{i % 100}%]"))
        t0 = time.perf_counter()
        win._poll()
        spent = time.perf_counter() - t0
        self.assertLessEqual(len(says), 1)                               # 3000 行：卡片只改一次
        self.assertLessEqual(len(isl), 1)
        self.assertLess(spent, 1.0)
        self.assertIn("test_2999", card.recv_line)                        # 是最後一行
        for i in range(50):                                               # 0.4 秒內又來的：先記著
            win.q.put(("recvline", card, f"line {i}"))
        win._poll()
        self.assertLessEqual(len(says), 1)
        self.assertIsNotNone(win._recv_job)
        deadline = time.time() + 3
        while win._recv_job is not None and time.time() < deadline:
            self.root.update()
            time.sleep(0.02)
        self.assertEqual(card.recv_line, "line 49")                     # 到時間一起更新
        self.assertEqual(len(says), 2)
        win.q.put(("recvline", card, "line 49"))                         # 一樣的字：不動畫面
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


if __name__ == "__main__":
    unittest.main()
