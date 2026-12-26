"""換外觀、換首頁、關視窗以後不能留下東西（v0.87.0）。

兩件事在這裡抓：
- Windows 的雲端測試倒過一次：「先不要畫」的計時掛在被拆掉的元件上，名字被新的按鈕用到，取消的時候取消到別人的 → 視窗關不掉。
- 每換一次外觀，舊的右邊那一塊（每張卡片和圖）都還留在記憶體裡（滾輪的綁定拿著它）。
資料都是示範的；Windows 的系統函式用假的，每個系統都測得到。"""
import gc
import unittest
from unittest import mock

from yeephub import demo, stillpaint
from tests.helpers import strays, until

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class FakeWindows:
    """「先不要畫、蓋一張剛剛的樣子」的系統函式：記得蓋了哪幾張、拿掉了沒。"""

    def __init__(self):
        self.n, self.on = 0, set()

    def cover(self, _hwnd):
        self.n += 1
        self.on.add(self.n)
        return self.n

    def destroy(self, top):
        self.on.discard(top)
        return 1

    def send(self, *_a):
        return 0

    redraw = send


@unittest.skipUnless(HAVE_TK, "沒有 tkinter 或沒有螢幕")
class LeftoversTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.fake = FakeWindows()
        p = mock.patch.object(stillpaint, "_api", self.fake)
        p.start()
        self.addCleanup(p.stop)
        self.hub, self.d = demo.make(owner_mode=True, home="wall")
        self.addCleanup(demo.cleanup, self.d)
        self.root = tk.Tk()
        self.root.geometry("1000x700+0+0")
        self.win = gui.HubWindow(self.root, self.hub)
        self.addCleanup(self.shut)
        self.pump(6)

    def shut(self):
        if not self.win._closed:
            self.win.close()
        self.gui.remove(self.root)

    def pump(self, n=3):
        self.gui._pump(self.root, n)

    def pictures(self):
        """現在有幾張圖：等它畫完（封面、磁鐵是一張一張補的）、收過垃圾再數。"""
        last = []

        def same():
            gc.collect()
            last.append(len(self.root.tk.splitlist(self.root.tk.call("image", "names"))))
            return len(last) > 6 and len(set(last[-6:])) == 1
        self.assertTrue(until(self.root, same))
        return last[-1]

    def change(self, i):
        """換一種樣子：外觀和首頁輪流換。"""
        if i % 3 == 2:
            self.win.set_view_mode(("fridge", "normal", "wall")[i // 3 % 3])
        else:
            self.win.set_theme(("dark", "light")[i % 2])

    def test_a_new_look_leaves_no_timer_and_no_picture_behind(self):
        """剛重排完（那張還蓋著、計時還沒到）就換外觀：舊的計時一起停、蓋著的那張馬上拿掉、沒有誰的命令被別人刪掉。"""
        for i in range(9):
            with self.win.still():
                pass
            self.assertTrue(self.fake.on, "這一步要蓋著一張才測得到")
            before = set(self.fake.on)
            self.change(i)
            self.assertFalse(before & self.fake.on, "舊畫面的那張還蓋在新的上面")
            self.assertEqual(strays(self.root), ([], []))
            self.pump()
            self.assertEqual(strays(self.root), ([], []))
        self.assertTrue(until(self.root, lambda: not self.fake.on))
        self.assertGreater(self.fake.n, 8)

    def test_looks_do_not_pile_up(self):
        """換很多次外觀：圖、卡片不會越來越多（以前每換一次多 58 張圖、8 張卡片）。"""
        for mode in ("wall", "normal"):
            self.win.set_view_mode(mode)
            sizes = []
            for i in range(4):
                self.win.set_theme(("dark", "light")[i % 2])
                sizes.append((self.pictures(), sum(type(o) is self.gui.Card for o in gc.get_objects())))
            self.assertLessEqual(sizes[3][0], sizes[1][0] + 5, (mode, sizes))             # 一樣是淺色，隔了兩次
            self.assertLessEqual(sizes[3][1], sizes[1][1], (mode, sizes))

    def test_wheel_goes_to_the_new_page(self):
        """滾輪只綁一次：換了外觀以後，捲的是新的那一塊，不是拆掉的。"""
        self.root.geometry("760x420")
        for mode in ("normal", "wall", "normal"):
            self.win.set_view_mode(mode)
            self.win.set_theme("dark" if self.win.theme == "light" else "light")
            self.pump(6)
            turned = []
            with mock.patch.object(self.win.scroll, "_turn", side_effect=lambda n, e: turned.append(n)):
                self.win.header.event_generate("<Button-5>", x=3, y=3)
                self.win.header.event_generate("<Button-4>", x=3, y=3)
                self.root.update()
            self.assertEqual(turned, [3, -3], mode)

    def break_one(self):
        """弄壞一個元件：它的命令已經被別人刪掉（Windows 上真的發生過的樣子）。"""
        w = next(w for w in self.gui._descendants(self.root) if isinstance(w, self.gui.Btn) and w._tclCommands)
        self.root.tk.deletecommand(w._tclCommands[0])
        self.assertTrue(strays(self.root)[0])

    def test_one_broken_piece_never_stops_a_new_look(self):
        kinds = [type(w).__name__ for w in self.root.winfo_children()]
        self.break_one()
        self.win.set_theme("dark" if self.win.theme == "light" else "light")
        self.pump()
        self.assertEqual([type(w).__name__ for w in self.root.winfo_children()], kinds)       # 舊的一個都不剩
        self.assertEqual(strays(self.root), ([], []))
        self.assertTrue(self.win.wall.tiles)

    def test_quit_always_closes(self):
        self.break_one()
        self.win.quit_app()
        with self.assertRaises(tk.TclError):                                                 # 主視窗真的沒了（不然程式不會結束）
            self.root.winfo_exists()
        self.assertIsNone(getattr(tk, "_default_root", None))

    def test_closing_stops_every_timer(self):
        self.win._go_live()
        self.win._on_width()                                                                 # 寬度變了，等著重排
        self.assertIsNotNone(self.win._width_job)
        self.win.close()
        self.assertEqual(self.root.tk.splitlist(self.root.tk.call("after", "info")), ())


if __name__ == "__main__":
    unittest.main()
