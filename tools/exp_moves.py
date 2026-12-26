"""實驗：平常的動作中間有幾個畫到一半的樣子。只在實驗分支。"""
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


def film(name, fn, box=None):
    rest(0.2)
    b = box or (root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height())
    cam = Camera(b)
    cam.start()
    rest(0.15)
    t0 = time.perf_counter()
    try:
        fn()
    except Exception as e:
        print(name, "出錯", repr(e)[:160])
    took = time.perf_counter() - t0
    rest(1.4)
    cam.on = False
    cam.join()
    old, new = cam.shots[2][1], cam.shots[-1][1]
    out = []
    for t, s in cam.shots:
        o, n = same(s, old), same(s, new)
        kind = "舊" if o > CLOSE and o >= n else "新" if n > CLOSE else f"中間{o:.2f}/{n:.2f}"
        if out and out[-1][0] == kind:
            out[-1][2] = t
        else:
            out.append([kind, t, t])
    print(f"{name}：程式 {took*1000:.0f} ms；" + " → ".join(f"{k}@{1000*(a-t0):.0f}~{1000*(b_-t0):.0f}" for k, a, b_ in out[:14]) + f"｜中間 {sum(k.startswith('中') for k, _a, _b in out)} 段")
    sys.stdout.flush()


for mode in ("wall", "fridge", "normal"):
    win.set_view_mode(mode)
    rest(1.5)
    print("==", mode)
    film("看詳細", lambda: win.jump_to("magictool"))
    film("看另一個", lambda: win.jump_to("magpie"))
    if win.wall is not None:
        film("回去", lambda: win.hide_detail())
    film("搜尋 m", lambda: win.search.set("m"))
    film("清掉搜尋", lambda: win.search.set(""))
    film("只看有新版", lambda: win.set_filter("update"))
    film("看全部", lambda: win.set_filter("all"))
    film("釘選", lambda: win.toggle_pin("lowtempanalysis") if hasattr(win, "toggle_pin") else None)
    full = (0, 0, root.winfo_screenwidth(), root.winfo_screenheight())
    film("最大化", lambda: root.state("zoomed"), full)
    film("還原", lambda: root.state("normal"), full)
    film("藏起來", lambda: win.hide_to_background("minimize"), full)
    film("叫回來", lambda: win.show_window(), full)
    film("檢查更新", lambda: win.refresh_cards())
win.close()
root.destroy()
demo.cleanup(folder)
