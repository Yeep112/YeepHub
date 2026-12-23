"""拖曳改大小不卡：連續改的時候貴的工作先記著，停下來做一次。

從 test_v0100.py 搬來（v0.44.0：測試檔依功能命名，內容沒改）。"""
import time
import unittest
from unittest import mock

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ResizeTest(unittest.TestCase):
    """視窗改大小。"""

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.hub.online = lambda probe=None: True
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.d)

    def _wait(self, secs=0.4):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def _labels(self, w):
        return "\n".join(x.cget("text") for x in self.gui._descendants(w) if x.winfo_class() == "Label")

    # ---- 拖曳改大小 ----
    def test_drag_resize_defers_until_settled(self):
        win = self.win
        self.assertIn("if {\"%W\" eq \".\"}", self.root.bind("<Configure>"))    # 只聽視窗本身
        win._live = True
        win.settle()
        win._last_resize_t = 0.0                            # 很久沒改大小了（Mac 開視窗後還會來幾個改大小的事件）
        win._note_resize(1000, 700)
        self.assertFalse(win.resizing)                     # 第一下（最大化、還原）馬上照常重排
        win._note_resize(1010, 700)
        self.assertTrue(win.resizing)                      # 連續改 → 拖曳中
        card = next(iter(win.cards.values()))
        card._fit_job = None
        card.queue_fit()
        self.assertIsNone(card._fit_job)                   # 換行、換截圖先記著
        self.assertIn(("fit", id(card)), win._deferred)
        if win._layout_job:                                # Mac：開視窗時排著的那一次還沒跑
            self.root.after_cancel(win._layout_job)
            win._layout_job = None
        win._queue_layout()
        self.assertIn("layout", win._deferred)
        win.settle()
        self.assertFalse(win.resizing)
        self.assertEqual(win._deferred, {})
        self.assertIsNotNone(card._fit_job)                # 停下來才做一次
        self._wait(0.1)

    def test_drag_resize_settles_by_itself(self):
        win = self.win
        win._live = True
        win._note_resize(900, 700)
        win._note_resize(905, 700)
        self.assertTrue(win.resizing)
        self._wait(self.gui.RESIZE_SETTLE_MS / 1000 + 0.3)
        self.assertFalse(win.resizing)

    def test_opening_window_is_not_a_drag(self):
        """剛打開的前 1.5 秒：開視窗時連續改好幾次大小，不算拖曳（測試、自我測試馬上量排版也對）。
        （不直接看 _live：電腦忙的時候開視窗本身就超過 1.5 秒，使用者電腦收更新時就是這樣）"""
        self.win._live = False
        self.win.resizing = False
        self.win._note_resize(800, 600)
        self.win._note_resize(810, 600)
        self.assertFalse(self.win.resizing)

    def test_band_stretches_without_redrawing(self):
        card = next(iter(self.win.cards.values()))
        c = card.band
        card._band_key, card._band_w = None, 0
        card.draw_band()
        n = len(c.find_all())
        self.assertGreater(n, 10)
        first = c.find_all()
        w0 = card._band_w
        with mock.patch.object(c, "winfo_width", return_value=w0 + 200):
            card.draw_band()
        self.assertEqual(c.find_all(), first)              # 同一批方塊，只拉長
        self.assertEqual(card._band_w, w0 + 200)
        card.busy, card.stage, card.stage_pct = True, "download", 30
        card.draw_band()
        self.assertNotEqual(c.find_all(), first)           # 進度變了 → 重畫

    def test_dock_tile_width_estimate_matches_tk(self):
        for tiles in self.win.shelf_tiles.values():
            for tile in tiles:
                self.assertLessEqual(abs(tile.est_width() - tile.winfo_reqwidth()), 2, tile.app["id"])


if __name__ == "__main__":
    unittest.main()
