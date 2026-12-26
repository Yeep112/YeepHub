"""主視窗記住大小、位置、有沒有放到最大（v0.73.0）：以前每次打開都是 1100×760，螢幕大的人每次都要自己拉。"""
import unittest
from unittest import mock

from yeephub import demo
from yeephub.gui_base import fit_window, parse_geometry

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class FitWindowTest(unittest.TestCase):
    ONE, TWO = (0, 0, 1920, 1080), (-1280, 0, 3200, 1080)             # 一個螢幕；左邊再接一個 1280 寬的

    def test_same_place_when_it_fits(self):
        self.assertEqual(fit_window("1300x900+200+60", self.ONE), "1300x900+200+60")
        self.assertEqual(fit_window("900x640+-1200+80", self.TWO), "900x640+-1200+80")            # 在第二個螢幕上：留在那裡

    def test_pulled_back_when_the_screen_is_gone_or_smaller(self):
        self.assertEqual(fit_window("953x1003+-7+0", self.ONE), "953x1003+-7+0")                   # Windows 靠左貼齊半邊：不要每次往右跑一點
        self.assertEqual(fit_window("900x640+-1200+80", self.ONE), "900x640+0+80")
        self.assertEqual(fit_window("1800x1000+100+50", (0, 0, 1366, 768)), "1366x728+0+0")
        for geo in ("900x640+5000+5000", "900x640+-5000+-5000", "4000x3000+0+0", "560x420+1900+1060"):
            w, h, x, y = parse_geometry(fit_window(geo, self.ONE))
            self.assertTrue(x >= -8 and y >= 0 and x + w <= 1928 and y + h <= 1080, (geo, w, h, x, y))

    def test_nonsense(self):
        for geo in (None, "", "zoomed", "1x1+0+0", "0x0+0+0", 5):
            self.assertIsNone(fit_window(geo, self.ONE), geo)


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class WindowTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False, home="wall")
        self.addCleanup(demo.cleanup, self.d)
        self.wins = []

    def tearDown(self):
        for root, win in self.wins:
            if not win._closed:
                win.close()
                root.destroy()

    def open(self):
        root = tk.Tk()
        win = self.gui.HubWindow(root, self.hub)
        win.remember_in_demo = True
        self.wins.append((root, win))
        self.gui._pump(root, 4)
        return root, win

    def test_next_time_it_opens_the_same(self):
        root, win = self.open()
        self.assertEqual(win._asked, (1100, 760))                                        # 第一次照舊（雲端 Mac 的螢幕比這個小，視窗會被系統縮小）
        root.geometry("900x620+30+40")
        self.gui._pump(root, 4)
        self.assertIsNone(self.hub.ui_get("win_geo"))                                    # 還沒停下來：先不寫
        win._geo_tick()
        saved = self.hub.ui_get("win_geo")
        self.assertEqual(parse_geometry(saved["geo"])[:2], (900, 620))
        self.assertFalse(saved["zoomed"])
        win.close()
        root.destroy()
        root, win = self.open()
        self.assertEqual(parse_geometry(root.geometry())[:2], (900, 620))
        self.assertFalse(win.zoom_like_last_time())

    def test_maximised_keeps_the_size_to_go_back_to(self):
        root, win = self.open()
        root.geometry("920x640+10+20")
        self.gui._pump(root, 4)
        with mock.patch.object(root, "state", return_value="normal"):
            win.remember_window()
        back = self.hub.ui_get("win_geo")["geo"]
        with mock.patch.object(root, "state", return_value="zoomed"), mock.patch.object(root, "geometry", return_value="1920x1040+0+0"):
            win.remember_window()
        self.assertEqual(self.hub.ui_get("win_geo"), {"geo": back, "zoomed": True})
        for state in ("withdrawn", "iconic"):                                              # 藏起來、縮在工作列：不記
            with mock.patch.object(root, "state", return_value=state):
                self.assertIsNone(win.remember_window())
        self.assertTrue(self.hub.ui_get("win_geo")["zoomed"])
        self.assertNotIn("win_geo", __import__("yeephub.prefs", fromlist=["x"]).UI_KEYS)     # 換一台電腦螢幕不一樣：不放進設定備份
        win.close()
        root.destroy()

        self.hub.ui_set("win_geo", {"geo": back, "zoomed": True})
        root, win = self.open()
        self.assertTrue(win.open_zoomed)
        self.assertIsNone(win.remember_window())                                           # 還沒放到最大之前不要把它記成「沒有」
        states = []
        real = root.state
        with mock.patch.object(root, "state", side_effect=lambda s=None: states.append(s) if s == "zoomed" else real()), \
                mock.patch.object(root, "focus_force"):                                    # 虛擬螢幕沒有視窗管理員：真的搶焦點會讓 Tk 當掉
            win.hide_to_background("hide")
            self.assertEqual(states, [])                                                   # 藏在背景：視窗不會自己跳出來
            win.show_window()
            self.assertEqual(states, ["zoomed"])                                           # 叫出來才放到最大，只有第一次
            win.show_window()
            self.assertEqual(states, ["zoomed"])

    def test_first_time_on_a_scaled_screen_is_bigger(self):
        keep = self.gui.tk_scaling(1.5 * 96 / 72)
        self.addCleanup(self.gui.tk_scaling, keep)
        root, win = self.open()
        del self.hub.demo_root                                                           # 示範資料一律 1100×760（截圖、自我測試）；真的才放大
        try:
            with mock.patch.object(root, "winfo_screenwidth", return_value=2560), mock.patch.object(root, "winfo_screenheight", return_value=1440):
                geo, zoomed = win._start_geometry()
                w, h = (int(n) for n in geo.split("x"))
                self.assertTrue(abs(w - 1650) < 8 and abs(h - 1140) < 8 and not zoomed, geo)   # 1100×760 的 1.5 倍（Tk 的縮放有一點捨入）
            with mock.patch.object(root, "winfo_screenwidth", return_value=1366), mock.patch.object(root, "winfo_screenheight", return_value=768):
                self.assertEqual(win._start_geometry(), ("1229x760", False))                  # 小螢幕：不超過螢幕
            self.hub.ui_set("win_geo", "壞掉的")
            self.assertEqual(win._start_geometry(), ("1100x760", False))
        finally:
            self.hub.demo_root = self.d

    def test_covers_are_arranged_once_when_opening(self):
        """第一次就要排對：大小猜錯會整面重畫一次，打開慢兩成（v0.73.0）。"""
        from yeephub import gui_wall
        for extra in (0, 34):                                                             # 34：上面多一排分類
            hub, d = demo.make(owner_mode=True, extra=extra, home="wall")
            self.addCleanup(demo.cleanup, d)
            hub.ui_set("win_geo", {"geo": "900x600+0+0", "zoomed": False})
            sizes, real = [], gui_wall.Wall.arrange
            with mock.patch.object(gui_wall.Wall, "arrange", autospec=True, side_effect=lambda w: (sizes.append(w.size()), real(w))[1]):
                root = tk.Tk()
                win = self.gui.HubWindow(root, hub)
                self.wins.append((root, win))
                self.gui._pump(root, 6)
            shown = parse_geometry(root.geometry())[:2]
            win.close()                                                                    # 一次只能有一個主視窗（圖是跟著第一個的）
            root.destroy()
            self.assertEqual(shown, (900, 600))
            self.assertEqual(len(set(sizes)), 1, (extra, sizes))


if __name__ == "__main__":
    unittest.main()
