"""拍下換外觀、換首頁的那一瞬間：中間有幾個畫到一半的樣子（v0.88.0）。只有 Windows 看得出來，Linux、Mac 上不用跑。

    python tools/film.py          現在的樣子
    python tools/film.py --off    不蓋著舊畫面（stillpaint 關掉），用來比較

示範資料，不碰真的東西。每一行：從按下去開始，畫面是「舊的 → （中間） → 新的」各多久。中間要是 0 段。
雲端量：在 claude/ 開頭的分支把 .github/workflows/shots.yml 的「拍截圖」換成這一行，Actions → 截圖 → Run workflow（大約 2 分鐘）。
2026-12-27 的結果：以前 2～4 段、最長 0.37 秒；v0.88.0 起 0 段，換好的時間一樣。"""
import ctypes
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W, H, STEP, CLOSE = 240, 160, 7, 0.985          # 縮小成多大來比、幾個點取一個、多像才算一樣


class Camera(threading.Thread):
    """一直拍螢幕上的那一塊（縮小），記時間。"""

    def __init__(self, box):
        super().__init__(daemon=True)
        self.box, self.on, self.shots = box, True, []

    def run(self):
        u, g, p, i = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.c_void_p, ctypes.c_int
        for f, res, args in ((u.GetDC, p, [p]), (g.CreateCompatibleDC, p, [p]), (g.CreateCompatibleBitmap, p, [p, i, i]), (g.SelectObject, p, [p, p]),
                             (g.StretchBlt, i, [p] + [i] * 4 + [p] + [i] * 4 + [ctypes.c_uint32]), (g.GetBitmapBits, ctypes.c_long, [p, ctypes.c_long, p]),
                             (g.SetStretchBltMode, i, [p, i]), (g.DeleteDC, i, [p]), (g.DeleteObject, i, [p]), (u.ReleaseDC, i, [p, p])):
            f.restype, f.argtypes = res, args
        screen = u.GetDC(None)
        mem, bmp = g.CreateCompatibleDC(screen), g.CreateCompatibleBitmap(screen, W, H)
        old = g.SelectObject(mem, bmp)
        g.SetStretchBltMode(mem, 3)
        buf = ctypes.create_string_buffer(W * H * 4)
        while self.on:
            t = time.perf_counter()
            g.StretchBlt(mem, 0, 0, W, H, screen, *self.box, 0x40CC0020)            # SRCCOPY | CAPTUREBLT（蓋著的那張也拍得到）
            g.GetBitmapBits(bmp, len(buf), buf)
            self.shots.append((t, buf.raw if STEP == 1 else buf.raw[::4 * STEP]))
            time.sleep(0.004)
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(None, screen)


def same(a, b):
    return sum(abs(x - y) < 10 for x, y in zip(a, b)) / len(a)


def story(shots):
    """[[舊的／新的／中間, 開始, 結束]]：連續一樣的併成一段。"""
    old, new, out = shots[2][1], shots[-1][1], []
    for t, s in shots:
        o, n = same(s, old), same(s, new)
        kind = "舊的" if o > CLOSE and o >= n else "新的" if n > CLOSE else "中間"
        if out and out[-1][0] == kind:
            out[-1][2] = t
        else:
            out.append([kind, t, t])
    return out


def main(argv):
    if not sys.platform.startswith("win"):
        print("只有 Windows 拍得出來（其他系統整個畫好才換上去）")
        return 0
    os.environ["YEEP_NO_GH_TOKEN"] = "1"
    import tkinter as tk
    from yeephub import demo, gui, stillpaint
    if "--off" in argv:
        stillpaint._api = False
    hub, folder = demo.make(owner_mode=True, home="wall")
    root = tk.Tk()
    root.geometry("1280x860+40+20")
    win = gui.HubWindow(root, hub)

    def rest(secs):
        end = time.time() + secs
        while time.time() < end:
            root.update()
            time.sleep(0.005)
    rest(2)
    win._go_live()
    box = (root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height())
    worst = 0
    for name, change in (("深色", lambda: win.set_theme("dark")), ("淺色", lambda: win.set_theme("light")), ("卡片", lambda: win.set_view_mode("normal")),
                         ("深色的卡片", lambda: win.set_theme("dark")), ("封面牆", lambda: win.set_view_mode("wall")),
                         ("冰箱", lambda: win.set_view_mode("fridge")), ("淺色的冰箱", lambda: win.set_theme("light"))):
        cam = Camera(box)
        cam.start()
        rest(0.15)
        start = time.perf_counter()
        change()
        rest(2.2)
        cam.on = False
        cam.join()
        parts = story(cam.shots)
        half = [p for p in parts if p[0] == "中間"]
        worst = max(worst, len(half))
        print(f"{name}：" + " → ".join(f"{k}（{1000 * (a - start):.0f}～{1000 * (b - start):.0f} 毫秒）" for k, a, b in parts[:9]) + f"　畫到一半的 {len(half)} 段")
    win.close()
    root.destroy()
    demo.cleanup(folder)
    print("最多", worst, "段")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
