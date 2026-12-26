"""封面牆、冰箱的排版自我測試（v0.67.0、v0.69.0）：`python YeepHub.pyw --selftest` 會跑，tests/test_gui.py 也會。

封面牆是畫在一個 Canvas 上的，yeep-core 的 layoutcheck 只看得到元件，看不到畫上去的字；這裡另外檢查：
每個軟體都有一張封面、不重疊、不超出、不會太小；名字、按鈕、左上角那一塊都在自己的封面裡，名字沒有被截短；右邊那一塊沒有跑出視窗。
不 import gui：要開視窗的函式由 gui.selftest_run 傳進來。"""
from __future__ import annotations

import os
import time
import tkinter as tk

from . import wallplan
from .gui_base import _pump, _shot, px
from .gui_wall import EDGE

SIZES = ((560, 420), (900, 700), (1366, 768), (1920, 1040))


def has_chinese(win):
    """這台電腦畫得出中文嗎。沒有中文字型的（極少數 Linux 測試環境）一個字畫成「\\u66f4」六個字寬，量字就沒有意義，只量位置。"""
    return win.f.body.measure("更新") <= win.f.body.measure("MMMM")


def check_wall(root, win, where, problems, expect=None):
    """現在的封面牆有沒有問題；有就加進 problems。expect：應該看到哪幾個軟體（預設：清單裡除了 Yeep Hub 自己的全部）。"""
    from .yeep_core import layoutcheck
    win.hide_tip()                                    # 滑鼠剛好停在上面時浮出來的說明，不算
    words = has_chinese(win)
    found, _boxes = layoutcheck.audit(root, where) if words else ([], None)
    problems += found
    head = win.header                                 # 標題列：名字是畫上去的，按鈕不能蓋到它
    boxes = [(head.type(i), head.bbox(i)) for i in head.find_all() if head.type(i) in ("text", "window")] if words else []
    for n, (kind, a) in enumerate(boxes):
        for _kind, b in boxes[n + 1:]:
            if a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1:
                problems.append(f"{where}：標題列的東西疊在一起 {a} {b}")
    if win.side_mode == "over":                       # 窄的視窗，右邊那一塊蓋過封面：封面沒在畫
        if win.side.winfo_rootx() + win.side.winfo_width() > root.winfo_rootx() + root.winfo_width() + 1:
            problems.append(f"{where}：右邊那一塊超出視窗")
        return
    wall, c = win.wall, win.wall.canvas
    want = [a["id"] for a in win.hub.apps() if a.get("role") != "hub"] if expect is None else list(expect)
    if sorted(wall.tiles) != sorted(want):
        problems.append(f"{where}：封面不對：{sorted(wall.tiles)}，應該 {sorted(want)}")
        return
    k, width, edge = win.ui_scale(), c.winfo_width(), px(win, EDGE)
    least = (wallplan.MIN_W * k * 0.82, wallplan.MIN_H * k * 0.9) if wall.MOVES else (100 * k, 80 * k)       # 冰箱：一顆樣品加名字
    tiles = list(wall.tiles.values())
    names = {a["id"]: a["name"] for a in win.hub.apps()}
    for i, t in enumerate(tiles):
        name = names[t.aid]
        if t.x < edge - 1 or t.x + t.w > width - edge + 1:
            problems.append(f"{where}：{name} 的封面超出左右（{t.x}～{t.x + t.w}，整塊寬 {width}）")
        if t.w < least[0] or t.h < least[1]:
            problems.append(f"{where}：{name} 的封面太小（{t.w}×{t.h}）")
        for o in tiles[i + 1:]:
            if t.x < o.x + o.w and o.x < t.x + t.w and t.y < o.y + o.h and o.y < t.y + t.h:
                problems.append(f"{where}：{name} 和 {names[o.aid]} 的封面疊在一起")
        if not words:
            continue
        shown = "".join(str(c.itemcget(i, "text")) for i in c.find_withtag(t.tag + ":name"))
        if "…" in shown and len(name) <= (24 if wall.MOVES else 16):             # 冰箱的名字最多兩行，特別長的可以截短（滑過去看得到全名）
            problems.append(f"{where}：{name} 的名字被截短了：{shown}")
        for item in c.find_withtag(t.tag):
            if c.type(item) != "text" or not c.itemcget(item, "text") or float(c.itemcget(item, "angle") or 0):
                continue
            x0, y0, x1, y1 = c.bbox(item)
            if x0 < t.x - 2 or x1 > t.x + t.w + 2 or y0 < t.y - 3 or y1 > t.y + t.h + 3:
                problems.append(f"{where}：{name} 封面上的「{c.itemcget(item, 'text')}」超出封面")
    for item in c.find_withtag("back") if words else ():                       # 冰箱左邊的溫度：在畫面裡、不壓到樣品
        if c.type(item) != "text":
            continue
        x0, y0, x1, y1 = c.bbox(item)
        said = c.itemcget(item, "text")
        if x0 < 0 or x1 > width or y1 > max(c.winfo_height(), wall._planned[3]):
            problems.append(f"{where}：「{said}」超出冰箱")
        if any(x0 < t.x + t.w and t.x < x1 and y0 < t.y + t.h and t.y < y1 for t in tiles):
            problems.append(f"{where}：「{said}」和樣品疊在一起")
    if win.side_mode == "beside":
        right = win.side.winfo_rootx() + win.side.winfo_width()
        if right > root.winfo_rootx() + root.winfo_width() + 1 or win.side.winfo_rootx() < wall.winfo_rootx() + wall.winfo_width() - 1:
            problems.append(f"{where}：右邊那一塊超出視窗或蓋到封面")


def sized(root, win, w, h, at=""):
    """換大小，等它真的變好：慢的電腦（雲端 Windows）上，剛打開的視窗要過一下才變成新的大小，太早量會量到舊的版面。測試也用這個。"""
    root.geometry(f"{w}x{h}{at}")
    last, same, end = None, 0, time.time() + 3
    while same < 3 and time.time() < end:
        _pump(root, 2)
        now = (root.winfo_width(), root.winfo_height(), win.side_mode)
        same = same + 1 if now == last else 0
        last = now
        if now[:2] != (w, h):                         # 螢幕比要的小時永遠到不了：等到不再變就好
            time.sleep(0.05)


def _states(win, hub):
    """把會出現在畫面上的樣子都做出來：一個在下載、一個收更新中、一個沒開起來。"""
    cards = [c for c in win.cards.values() if c.app.get("role") != "hub"]
    a, b, c = cards[0], cards[1], cards[2]
    a.busy, a.stage, a.stage_pct, a.stage_text = True, "download", 45, "下載中 4.5 MB / 10 MB"
    b.busy, b.recv_note = True, "正在收更新"
    c.fail = {"code": 1, "log": "", "tail": "ModuleNotFoundError: No module named 'numpy'"}
    win.wall_sync()
    return a, b, c


def run(window, shot_dir=None, light=False, scale_now=1.0, many=40):
    """window(root, hub) → HubWindow。light：使用者電腦收更新時用的，只測這台螢幕的縮放、一種大小。"""
    from . import demo
    problems = []
    plans = [("wall", True, 1.0, "light", 0), ("wall", False, 1.0, "dark", 0), ("wall", False, 1.0, "anime", 0), ("wall", True, 1.5, "korean", 0),
             ("wall", True, 1.25, "dark", 0), ("wall", True, 1.0, "light", many), ("wall", False, 1.5, "light", many),
             ("fridge", True, 1.0, "light", 0), ("fridge", False, 1.5, "dark", 0), ("fridge", True, 1.25, "korean", many)]
    sizes = SIZES
    if light:
        plans, sizes = [("wall", True, scale_now, "light", 0)], SIZES[2:3]
    for home, owner, scale, theme, extra in plans:
        hub, folder = demo.make(owner_mode=owner, extra=extra, home=home)
        root, win = tk.Tk(), None
        try:
            root.tk.call("tk", "scaling", scale * 96 / 72)
            hub.ui_set("theme", theme)
            hub.ui_set("reduce_motion", home == "fridge")                  # 冰箱換一層會慢慢降：量排版時不要動到一半
            win = window(root, hub)
            win.dpi_finder = lambda root: None                             # 測的是假裝的縮放：不要發現「螢幕其實是 100%」又排回去
            who = f"{'封面牆' if home == 'wall' else '冰箱'} {'擁有者' if owner else '使用者'} {theme}{f' {extra} 個假軟體' if extra else ''} {int(scale * 100)}%"
            for w, h in sizes:
                sized(root, win, w, h)
                where = f"{who} {w}x{h}"
                check_wall(root, win, where, problems)
                if shot_dir:
                    _shot(root, os.path.join(shot_dir, f"{home}-{'owner' if owner else 'user'}-{theme}{'-many' if extra else ''}-{int(scale * 100)}-{w}x{h}.png"))
                if win.side_wanted() and win.side_mode != "beside":        # 窄的視窗：「N 個更新」按下去蓋過封面，再按回來
                    win.toggle_side()
                    _pump(root, 4)
                    if win.side_mode != "over":
                        problems.append(f"{where}：窄的視窗打不開右邊那一塊")
                    check_wall(root, win, where + " 打開右邊", problems)
                    win.toggle_side()
                    _pump(root, 3)
                    if win.side_mode != "off":
                        problems.append(f"{where}：右邊那一塊關不掉")
            if extra:
                continue
            aid = next(i for i in win.wall_order() if i != "yeephub")
            win.show_detail(aid)                                           # 一個軟體的完整卡片（展開更新說明）
            card = win.cards[aid]
            card.notes_open = True
            card.refresh(hub.view(card.app))
            _pump(root, 6)
            check_wall(root, win, f"{who} 詳細", problems)
            if card.winfo_width() > win.side.inside() + 2:
                problems.append(f"{who}：詳細的卡片超出右邊那一塊")
            win.hide_detail()
            if win.side_mode == "over":
                problems.append(f"{who}：看完詳細沒有回到封面")
            _states(win, hub)
            _pump(root, 5)
            check_wall(root, win, f"{who} 下載、收更新、開不起來", problems)
            if shot_dir:
                _shot(root, os.path.join(shot_dir, f"{home}-{'owner' if owner else 'user'}-{theme}-states.png"))
            win.search.set("magpie")
            _pump(root, 4)
            check_wall(root, win, f"{who} 搜尋", problems, ["magpie"])
            win.search.set("找不到的字zz")
            _pump(root, 4)
            if win.wall.tiles or win.wall.empty is None or not win.wall.empty.winfo_ismapped():
                problems.append(f"{who}：搜尋不到東西時應該說找不到")
            check_wall(root, win, f"{who} 搜尋不到", problems, [])
            win.search.set("")
            win.set_notice("提醒的字很長的時候也要能換行，按鈕不能被擠出去，窄的視窗按鈕放到下面。" * 2, [("知道了", lambda: None, "primary"),
                                                                              ("換回卡片", lambda: None, "flat")])
            for w, h in sizes[:1] + sizes[-1:]:
                sized(root, win, w, h)
                check_wall(root, win, f"{who} 有提醒 {w}x{h}", problems)
            win.set_notice(None)
            for c in win.cards.values():
                c.busy, c.stage, c.fail, c.recv_note = False, None, None, ""
            demo.calm(hub)                                                 # 都收完了（平常最常看到的）：這七天的長條、剛換好的
            win.refresh_cards()
            _pump(root, 6)
            check_wall(root, win, f"{who} 沒有事要做", problems)
            if owner and not any(r["kind"] == "fresh" for r in win.side_rows()[2]):
                problems.append(f"{who}：都收完時右邊應該列出剛換好的")
            if shot_dir:
                _shot(root, os.path.join(shot_dir, f"{home}-{'owner' if owner else 'user'}-{theme}-calm.png"))
            dlg = win.on_looks()                                           # 換樣子：預覽圖
            _pump(root, 4)
            from .yeep_core import layoutcheck
            problems += layoutcheck.audit(dlg.top, f"{who} 換樣子")[0] if has_chinese(win) else []
            if shot_dir:
                time.sleep(0.1)
                _shot(root, os.path.join(shot_dir, f"{home}-{'owner' if owner else 'user'}-{theme}-looks.png"), dlg.top)
            dlg.close()
        finally:
            if win:
                win.close()
            root.destroy()
            demo.cleanup(folder)
    return problems
