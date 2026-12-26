"""實驗：小視窗打開時中間有幾個畫到一半的樣子。只在實驗分支。"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["YEEP_NO_GH_TOKEN"] = "1"
from tools.film import Camera, same, CLOSE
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
        time.sleep(0.005)


rest(2)
win._go_live()
root.attributes("-topmost", False)
box = (root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height())
print("動畫", end=" ")
import ctypes
from ctypes import wintypes
class ANIM(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("iMinAnimate", ctypes.c_int)]
an = ANIM(ctypes.sizeof(ANIM), 0)
ctypes.windll.user32.SystemParametersInfoW(0x48, an.cbSize, ctypes.byref(an), 0)
print(an.iMinAnimate)
DOs = [("設定", lambda: win.open_settings()), ("換樣子", lambda: win.on_looks()), ("改了什麼", lambda: win.open_notes("magictool")), ("動態", lambda: win.open_activity()),
       ("體檢", lambda: win.open_health()), ("版本紀錄", lambda: win.open_versions()), ("一個一個收", lambda: win.open_receive_batch()), ("指令", lambda: win.open_palette()),
       ("外掛", lambda: win.open_plugins()), ("AI", lambda: win.on_ai()), ("第一次", lambda: win.open_welcome())]


def tops():
    return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]


for turn in (1, 2):
    for name, fn in DOs:
        cam = Camera(box)
        cam.start()
        rest(0.15)
        t0 = time.perf_counter()
        try:
            fn()
        except Exception as e:
            print(name, "開不了", repr(e)[:100])
        took = time.perf_counter() - t0
        rest(1.6)
        cam.on = False
        cam.join()
        old, new = cam.shots[2][1], cam.shots[-1][1]
        out = []
        for t, s in cam.shots:
            o, n = same(s, old), same(s, new)
            kind = "舊" if o > CLOSE and o >= n else "新" if n > CLOSE else f"中間{n:.2f}"
            if out and out[-1][0] == kind:
                out[-1][2] = t
            else:
                out.append([kind, t, t])
        print(f"[{turn}] {name}：程式 {took*1000:.0f} ms；" + " → ".join(f"{k}@{1000*(a-t0):.0f}~{1000*(b-t0):.0f}" for k, a, b in out[:14]) + f"｜中間 {sum(k.startswith('中') for k, _a, _b in out)} 段")
        sys.stdout.flush()
        for w in tops():
            w.destroy()
        for a in win.DIALOGS:
            setattr(win, a, None)
        rest(0.3)
win.close()
root.destroy()
demo.cleanup(folder)
