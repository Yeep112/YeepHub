"""捲動區（v0.89.0）：捲到很下面、內容忽然變短的時候，不能整塊空白。

亂按測試找到的，以前就有：Tk 的捲動區裡整塊內容跑到看得到的範圍外面時會把它藏起來，也不說大小變了，範圍一直是舊的，捲也捲不回來。
會碰到的時候：右邊那一塊捲到下面、更新一個一個收完；卡片首頁捲到最下面再放大視窗。資料都是示範的。"""
import unittest

from yeephub import demo
from tests.helpers import until

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 tkinter 或沒有螢幕")
class ShorterPageTest(unittest.TestCase):
    def open(self, home, size, extra=20):
        from yeephub import gui
        self.gui = gui
        self.hub, d = demo.make(owner_mode=True, home=home, extra=extra)
        self.addCleanup(demo.cleanup, d)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        self.addCleanup(lambda: (None if self.win._closed else self.win.close(), gui.remove(self.root)))
        self.root.geometry(size)                                  # 開好以後才改：主視窗會自己決定一開始多大
        gui._pump(self.root, 8)
        self.win._go_live()

    def bottom(self):
        """捲到最下面；內容至少比看得到的高兩倍，不然測不到。"""
        c = self.win.scroll.canvas
        self.assertGreater(self.win.scroll.inner.winfo_reqheight(), 2 * c.winfo_height())
        c.yview_moveto(1.0)
        self.gui._pump(self.root, 4)

    def seen(self):
        """看得到內容，而且沒有捲到內容外面。"""
        s = self.win.scroll

        def good():
            return bool(s.inner.winfo_viewable()) and s.canvas.canvasy(0) < max(1, s.inner.winfo_reqheight()) and s.canvas.yview()[1] <= 1.0
        self.assertTrue(until(self.root, good, secs=5), (s.canvas.canvasy(0), s.inner.winfo_reqheight(), s.canvas.cget("scrollregion")))

    def test_right_side_after_everything_is_received(self):
        self.open("wall", "1100x520")
        self.bottom()
        demo.calm(self.hub)
        self.win.refresh_cards()
        self.seen()

    def test_cards_when_nothing_matches(self):
        self.open("cards", "760x420")
        self.bottom()
        self.win.search.set("qqqq")
        self.assertTrue(until(self.root, lambda: self.win.empty.winfo_manager()))
        self.seen()
        self.win.search.set("")
        self.seen()

    def test_cards_when_the_window_grows(self):
        self.open("cards", "620x420")
        self.bottom()
        old = self.win.scroll.inner.winfo_reqheight()
        self.root.geometry("1800x900")
        self.assertTrue(until(self.root, lambda: self.win.scroll.inner.winfo_reqheight() < old - 900))        # 比剛剛捲到的地方還矮
        self.seen()

    def test_small_window_with_less_in_it(self):
        """小視窗（設定、動態、版本…）是同一種捲動區。"""
        self.open("wall", "1100x700", extra=30)
        dlg = self.gui._Dialog(self.win, "測試", "420x300")
        self.addCleanup(dlg.close)
        rows = [dlg.row_frame(i, self.win.t["surface2"]) for i in range(30)]
        for fr in rows:
            tk.Label(fr, text="一列").grid(row=0, column=1)
        self.gui._pump(self.root, 6)
        dlg.canvas.yview_moveto(1.0)
        self.gui._pump(self.root, 3)
        self.assertGreater(dlg.canvas.canvasy(0), 300)
        for fr in rows[2:]:
            fr.destroy()
        self.assertTrue(until(self.root, lambda: dlg.inner.winfo_viewable() and dlg.canvas.canvasy(0) < dlg.inner.winfo_reqheight(), secs=5))


    def test_line_where_the_list_is_cut_off(self):
        """上面、下面還有東西的那一邊有一條細線，捲到底就不見（v0.94.0）；不佔位置。"""
        self.open("wall", "1100x760")
        edge, c = self.win.scroll.edge, self.win.scroll.canvas
        shown = lambda: [bool(w.winfo_manager()) for w in edge.lines]  # noqa: E731
        c.yview_moveto(0.0)
        self.assertTrue(until(self.root, lambda: shown() == [False, True]), shown())
        high = c.winfo_height()
        c.yview_moveto(0.4)
        self.assertTrue(until(self.root, lambda: shown() == [True, True]), shown())
        self.bottom()
        self.assertTrue(until(self.root, lambda: shown() == [True, False]), shown())
        self.assertEqual(c.winfo_height(), high)

    def test_dialog_line_and_palette_border(self):
        self.open("wall", "1100x760")
        dlg = self.win.open_settings()
        self.assertTrue(until(self.root, lambda: [bool(w.winfo_manager()) for w in dlg.edge.lines] == [False, True]))
        dlg.close()
        self.assertTrue(self.win.open_palette())
        top = self.win.palette.top                                # 焦點在裡面時 Tk 用 highlightcolor，沒給就是全黑的框
        self.assertEqual(str(top.cget("highlightcolor")), str(top.cget("highlightbackground")))
        self.win.palette.close()


if __name__ == "__main__":
    unittest.main()
