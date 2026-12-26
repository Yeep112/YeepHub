"""實驗：在「換樣子」小視窗裡點一種顏色，小視窗自己中間不見多久。只在實驗分支。"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["YEEP_NO_GH_TOKEN"] = "1"
from tools import film
import tkinter as tk
from yeephub import demo, gui
hub, folder = demo.make(owner_mode=True, home="wall")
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
for turn, key in enumerate(("dark", "light", "dark")):
    win.on_looks()
    rest(1.2)
    dlg = win.looks_dlg
    t = dlg.top
    box = (t.winfo_rootx(), t.winfo_rooty(), t.winfo_width(), t.winfo_height())
    cam = film.Camera(box)
    cam.start()
    rest(0.15)
    t0 = time.perf_counter()
    dlg.pick(key)
    took = time.perf_counter() - t0
    rest(1.6)
    cam.on = False
    cam.join()
    old, new, out = cam.shots[2][1], cam.shots[-1][1], []
    for at, s in cam.shots:
        o, n = film.same(s, old), film.same(s, new)
        kind = "舊" if o > film.CLOSE and o >= n else "新" if n > film.CLOSE else f"中間{o:.2f}/{n:.2f}"
        if out and out[-1][0] == kind:
            out[-1][2] = at
        else:
            out.append([kind, at, at])
    print(f"換成{key}：程式 {took*1000:.0f} ms；" + " → ".join(f"{k}@{1000*(a-t0):.0f}~{1000*(b-t0):.0f}" for k, a, b in out[:16]) + f"｜中間 {sum(k.startswith('中') for k, _a, _b in out)} 段")
win.close()
root.destroy()
demo.cleanup(folder)
