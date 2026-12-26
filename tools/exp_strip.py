"""實驗：把換外觀那一瞬間的每一個樣子存成圖。只在實驗分支。"""
import base64, ctypes, io, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["YEEP_NO_GH_TOKEN"] = "1"
from tools import film
film.W, film.H, film.STEP = 640, 430, 1
import tkinter as tk
from PIL import Image
from yeephub import demo, gui, stillpaint
real = stillpaint.api()
hub, folder = demo.make(owner_mode=False, home="wall")
root = tk.Tk()
root.geometry("1280x860+40+20")
win = gui.HubWindow(root, hub)


def rest(secs):
    end = time.time() + secs
    while time.time() < end:
        root.update()
        time.sleep(0.004)


rest(2)
win._go_live()
box = (root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height())


class Cam(film.Camera):
    pass


def near(a, b):
    n = len(a)
    return sum(abs(a[i] - b[i]) < 10 for i in range(0, n, 41)) / (n // 41)


def shoot(tag, change):
    cam = Cam(box)
    cam.start()
    rest(0.15)
    t0 = time.perf_counter()
    change()
    rest(1.2)
    cam.on = False
    cam.join()
    keep = []
    for t, raw in cam.shots:
        if not keep or near(raw, keep[-1][1]) < 0.985:
            keep.append((t, raw))
    print(tag, [round(1000 * (t - t0)) for t, _r in keep])
    for i, (t, raw) in enumerate(keep[:10]):
        im = Image.frombuffer("RGB", (film.W, film.H), raw, "raw", "BGRX", 0, 1)
        out = io.BytesIO()
        im.save(out, "PNG")
        name = f"strip-{tag}-{i}-{max(0, round(1000 * (t - t0)))}"
        print(f"==SHOT {name}.png {film.W}x{film.H} {len(out.getvalue())}==")
        b = base64.b64encode(out.getvalue()).decode()
        for k in range(0, len(b), 4000):
            print(b[k:k + 4000])
        print("==END==")
    sys.stdout.flush()


import contextlib
swap = gui.HubWindow._swap
for tag, on in (("before", False), ("after", True)):          # before：只有捲動區先不畫（v0.62.0～v0.87.0 的做法）
    gui.HubWindow._swap = swap if on else (lambda self: contextlib.nullcontext())
    win.set_theme("light"); win.set_view_mode("wall"); rest(1.5)
    shoot(tag + "-dark", lambda: win.set_theme("dark"))
    win.set_theme("light"); rest(1.5)
    shoot(tag + "-cards", lambda: win.set_view_mode("normal"))
    win.set_view_mode("wall"); rest(1.5)
    shoot(tag + "-fridge", lambda: win.set_view_mode("fridge"))
win.close()
root.destroy()
demo.cleanup(folder)
