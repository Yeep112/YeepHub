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
        # 使用者電腦收更新時可能正按著滑鼠：測試不看真的滑鼠
        p = mock.patch.object(gui, "mouse_down", return_value=False)
        self.mouse = p.start()
        self.addCleanup(p.stop)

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

    def _inner_width(self):
        return int(float(self.win.scroll.canvas.itemcget(self.win.scroll._win, "width")))

    # ---- v0.48.0：使用者「放大縮小視窗的時候會有卡頓」 ----
    def test_cards_hold_still_while_dragging(self):
        """拖曳中裡面的卡片整塊不動（以前每一格全部的元件都跟著重排），停下來一次到位。"""
        win, canvas = self.win, self.win.scroll.canvas
        win._live = True
        before = self._inner_width()
        win.resizing = True
        with mock.patch.object(canvas, "winfo_width", return_value=before + 300):
            win._on_width()
            self.assertEqual(self._inner_width(), before)
            self.assertIn("width", win._deferred)
            win.settle()
            self.assertEqual(self._inner_width(), before + 300)
        win._on_width()

    def test_slow_computer_still_counts_as_dragging(self):
        """一格就要 0.5 秒的電腦：還是算拖曳中（以前超過 160 毫秒就當成第一下，每一格都全部重排）。"""
        win = self.win
        win._live = True
        win.settle()
        win._last_resize_t = 0.0
        win._note_resize(1000, 700)
        self.assertFalse(win.resizing)
        win._last_resize_t -= 0.5
        win._note_resize(1010, 700)
        self.assertTrue(win.resizing)
        win.settle()

    def test_holding_the_border_waits_longer(self):
        win = self.win
        win._live = True
        win.settle()
        win._last_resize_t = 0.0
        self.mouse.return_value = True
        win._note_resize(1000, 700)
        self.assertTrue(win.resizing)                      # 按著邊框：第一下就算拖曳
        win._settle_tick()
        self.assertTrue(win.resizing)                      # 停一下但還按著：先不重排
        self.assertIsNotNone(win._settle_job)
        win._last_resize_t -= self.gui.RESIZE_HOLD_MS / 1000 + 0.1
        win._settle_tick()
        self.assertFalse(win.resizing)                     # 按著停很久：重排給你看
        win._note_resize(1020, 700)
        self.mouse.return_value = False
        win._settle_tick()
        self.assertFalse(win.resizing)                     # 放開了：馬上重排

    def test_each_card_is_fitted_once(self):
        """寬度和欄數一起變（最大化、還原）：每張卡片只重算一次（以前 2～3 次）。"""
        win = self.win
        self._wait(0.3)
        for size in ("700x760", "1100x760"):
            win._live = False                              # 只看一下到位的情況
            counts = {}
            real = self.gui.Card.fit

            def fit(card, counts=counts, real=real):
                counts[card.app["id"]] = counts.get(card.app["id"], 0) + 1
                real(card)
            with mock.patch.object(win, "_lazy_shots"), mock.patch.object(self.gui.Card, "fit", fit):
                cols = win._cols
                self.root.geometry(size)
                for _ in range(30):
                    self.root.update()
                    time.sleep(0.01)
            if win._cols == cols:
                self.skipTest("視窗大小沒有真的改（視窗管理員不讓改）")
            self.assertTrue(counts)
            self.assertLessEqual(max(counts.values()), 1, counts)
            want = win.card_width()
            for aid, card in win.cards.items():
                if card.winfo_ismapped():
                    self.assertLessEqual(abs(card.winfo_width() - want), card.FIT_SLACK, aid)
                    self.assertLessEqual(card._fit_used[1], card.winfo_width(), aid)

    def test_guesses_the_width_only_once(self):
        """欄寬沒變時不能一直猜：猜的寬度和真的寬度來回跳，視窗會整個停住（v0.48.0 開發時排版自我測試抓到）。"""
        card = next(iter(self.win.cards.values()))
        want = self.win.card_width()
        real = want - card.FIT_SLACK - 10
        with mock.patch.object(card, "winfo_width", return_value=real):
            card._fit_used = (want + 50, want + 40)        # 上次是別的欄寬
            card.fit()
            self.assertGreater(card._fit_used[1], real)    # 先照新的欄寬算
            card.fit()
            self.assertEqual(card._fit_used, (want, real))  # 還是這麼窄：照真的寬度
            card.fit()
            self.assertEqual(card._fit_used, (want, real))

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
