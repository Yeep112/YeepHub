"""實驗：換外觀、換首頁時，畫面上中間有幾個樣子（一直拍螢幕）。只在實驗分支。"""
import contextlib, ctypes, os, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["YEEP_NO_GH_TOKEN"] = "1"
os.environ.setdefault("YEEPHUB_TEST_HIDDEN", "0")
import tests  # noqa
import tkinter as tk
from ctypes import wintypes as w
from yeephub import demo, gui, stillpaint
u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
P = ctypes.c_void_p
for f, r, a in ((u.GetDC, P, [P]), (g.CreateCompatibleDC, P, [P]), (g.CreateCompatibleBitmap, P, [P, ctypes.c_int, ctypes.c_int]), (g.SelectObject, P, [P, P]),
                (g.StretchBlt, ctypes.c_int, [P] + [ctypes.c_int] * 4 + [P] + [ctypes.c_int] * 4 + [w.DWORD]),
                (g.GetBitmapBits, w.LONG, [P, w.LONG, P]), (g.SetStretchBltMode, ctypes.c_int, [P, ctypes.c_int])):
    f.restype, f.argtypes = r, a
W, H = 240, 160


class Camera(threading.Thread):
    def __init__(self, box):
        super().__init__(daemon=True)
        self.box, self.on, self.shots = box, True, []

    def run(self):
        sc = u.GetDC(None)
        mem = g.CreateCompatibleDC(sc)
        bmp = g.CreateCompatibleBitmap(sc, W, H)
        g.SelectObject(mem, bmp)
        g.SetStretchBltMode(mem, 3)
        buf = ctypes.create_string_buffer(W * H * 4)
        x, y, wd, ht = self.box
        while self.on:
            t = time.perf_counter()
            g.StretchBlt(mem, 0, 0, W, H, sc, x, y, wd, ht, 0x00CC0020 | 0x40000000)
            g.GetBitmapBits(bmp, len(buf), buf)
            raw = buf.raw
            self.shots.append((t, bytes(raw[i] for i in range(0, len(raw), 4 * 7))))         # 每 7 個點取一個
            time.sleep(0.004)


def same(a, b):
    return sum(abs(x - y) < 10 for x, y in zip(a, b)) / len(a)


def story(shots, old, new):
    out, last = [], None
    for t, s in shots:
        o, n = same(s, old), same(s, new)
        kind = "舊" if o > 0.985 and o >= n else "新" if n > 0.985 else f"中間(舊{o:.2f}/新{n:.2f})"
        if last and last[0] == kind:
            last[2] = t
        else:
            last = [kind, t, t]
            out.append(last)
    return out


hub, d = demo.make(owner_mode=True, home="wall")
root = tk.Tk()
root.geometry("1280x860+40+20")
win = gui.HubWindow(root, hub)
gui._pump(root, 20)
win._go_live()
TOP = os.environ.get("TOPMOST", "1") == "1"
root.attributes("-topmost", TOP)
print("最上層", TOP, "藏著的桌面", os.environ.get("YEEPHUB_TEST_HIDDEN"))


def rest(secs):
    end = time.time() + secs
    while time.time() < end:
        root.update()
        time.sleep(0.005)


rest(2.0)
print("api", bool(stillpaint.api()))
box = (root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height())
do = [("深色", lambda: win.set_theme("dark")), ("淺色", lambda: win.set_theme("light")), ("卡片", lambda: win.set_view_mode("normal")),
      ("深色卡片", lambda: win.set_theme("dark")), ("封面牆", lambda: win.set_view_mode("wall")), ("冰箱", lambda: win.set_view_mode("fridge")),
      ("淺色冰箱", lambda: win.set_theme("light")), ("封面牆", lambda: win.set_view_mode("wall"))]
swap = gui.HubWindow._swap
a = stillpaint.api()
real_cover, real_place = a.cover, a.place


def place(top, above, *rest_):
    ctypes.set_last_error(0)
    got = real_place(top, above, *rest_)
    k = ctypes.windll.kernel32.GetLastError()
    name = ctypes.create_unicode_buffer(80)
    ctypes.windll.user32.GetClassNameW(w.HWND(above if above and above > 0 else 0), name, 80)
    print(f"  place(above={above}「{name.value}」) → {got} err {k}  看得到 {ctypes.windll.user32.IsWindowVisible(w.HWND(top))}")
    return got


a.place = place
for label in ("新的",):
    gui.HubWindow._swap = swap if label == "新的" else (lambda self: contextlib.nullcontext())
    for name, fn in do:
        cam = Camera(box)
        cam.start()
        rest(0.15)
        t0 = time.perf_counter()
        fn()
        took = time.perf_counter() - t0
        rest(2.2)
        cam.on = False
        cam.join()
        old, new = cam.shots[2][1], cam.shots[-1][1]
        parts = story(cam.shots, old, new)
        mid = [p for p in parts if p[0].startswith("中")]
        print(f"[{label}] {name}：程式 {took*1000:.0f} ms，拍了 {len(cam.shots)} 張；" +
              " → ".join(f"{k} {1000*(b-a):.0f}ms@{1000*(a-t0):.0f}" for k, a, b in parts[:14]) + (f"…共 {len(parts)} 段" if len(parts) > 14 else "") + f"｜中間 {len(mid)} 段")
        sys.stdout.flush()
win.close()
root.destroy()
demo.cleanup(d)
