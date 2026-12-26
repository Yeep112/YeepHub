"""縮小的預覽圖（v0.67.0 從 gui_dialogs 拆出來）：「換樣子」和第一次使用，選之前就看得到首頁長什麼樣子、每種顏色是什麼感覺。

只 import gui_base；要用主視窗的東西一律走傳進來的 `win`。"""
from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont

from . import covers, fridgeplan, wallplan
from .gui_base import *  # noqa: F401,F403

__all__ = ["press_all", "look_tile", "home_tile", "draw_home", "draw_preview", "CoverArt", "draw_live", "WeekBars"]


def draw_live(c, x, y, item, words, font, tag="live"):
    """封面上會變的字（Daybook 的今天幾號）。SVG 的字以底線對齊，Tk 是以中間對齊：照字型的高度換算。
    item：covers.raster 給的那一筆；words：{"day": "27"}；font：那個大小的字型。"""
    live, tx, ty, size, color, angle, _anchor, raw = item
    a = math.radians(angle)
    down = (math.sin(a), math.cos(a))
    up = 0.36 * size                                        # 數字的中間在底線上面多少
    off = font.metrics("ascent") - up - font.metrics("linespace") / 2
    c.create_text(x + tx - (up + off) * down[0], y + ty - (up + off) * down[1], text=words.get(live, raw), font=font, fill=color,
                  angle=angle, tags=(tag,))


class CoverArt(tk.Canvas):
    """一張封面（v0.70.0）：收更新進度、軟體的詳細都用這個，和首頁上的是同一張，會變的字也一樣。"""

    def __init__(self, master, win, bg):
        super().__init__(master, bg=bg, highlightthickness=0, bd=0)
        self.win, self.photo, self._key, self._font = win, None, None, None
        self.wrap = False

    def show(self, app, w, h, radius=0, page=None):
        """畫成 w×h。一樣的不重畫。回傳那張圖（卡片的圓角要照它的像素畫）。"""
        tone, tone_key = self.win._tone()
        cover = covers.cover_for(app, self.win.t["accent"])
        words = self.win.today_words()
        key = (cover.key, w, h, radius, tone_key, tuple(words.items()))
        if key == self._key:
            return self.photo
        got, texts = covers.raster(cover, w, h, radius=radius, page=page or str(self.cget("bg")), tone=tone)
        self._key, self.photo = key, tk.PhotoImage(master=self, data=got.ppm(), format="PPM")
        self.delete("all")
        self.configure(width=w, height=h)
        self.create_image(0, 0, image=self.photo, anchor="nw")
        for item in texts:
            self._font = tkfont.Font(self, family=self.win.f.family, size=-max(8, int(item[3])), weight="bold")
            draw_live(self, 0, 0, item, words, self._font)
        return self.photo


class WeekBars(tk.Canvas):
    """這七天：一天一根，下面是打開幾次、上面疊換好幾個新版（v0.71.0 動態；v0.72.0 首頁右邊也有）。只在這台電腦的畫面上。"""

    def __init__(self, master, win, bg, used, new, ink, dim, legend="right", day=44, tall=52):
        super().__init__(master, bg=bg, highlightthickness=0, bd=0)
        self.win, self.colors, self.legend, self.day, self.tall = win, (used, new, ink, dim), legend, day, tall
        self.wrap, self.days = False, None

    def show(self, days):
        """一樣的不重畫。"""
        if days == self.days:
            return
        self.days = days
        win, f, (used, new, ink, dim) = self.win, self.win.f, self.colors
        w, tall, line, p = px(win, self.day), px(win, self.tall), tkfont.Font(self, font=f.small).metrics("linespace"), painter(win)
        self.delete("all")
        top, base, bar, r = max(1, max(a + b for _d, a, b in days)), line + tall, px(win, 22), px(win, 5)
        for i, (name, a, b) in enumerate(days):
            x, last = i * w + (w - bar) // 2, i == len(days) - 1
            ha, hb = (max(px(win, 5), int(tall * v / top)) if v else 0 for v in (a, b))
            ha = min(ha, tall - hb)                          # 有保底高度時不要超過最上面
            for h, y, color in ((ha, base - ha, used), (hb, base - ha - hb - (px(win, 2) if ha else 0), new)):
                if h > 0:
                    self.create_image(x, y, image=p.glass(bar, h, min(r, h // 2), color), anchor="nw")
            if a + b:
                self.create_text(x + bar // 2, base - ha - hb - px(win, 3 if ha and hb else 1), text=str(a + b), anchor="s", font=f.small, fill=dim)
            else:
                self.create_image(x, base - px(win, 3), image=p.glass(bar, px(win, 3), 1, covers.mix(str(self.cget("bg")), dim, 0.4)), anchor="nw")
            self.create_text(x + bar // 2, base + px(win, 3), text=name, anchor="n", font=f.bold if last else f.small, fill=ink if last else dim)
        width, height = len(days) * w, base + line + px(win, 6)
        d, at = px(win, 11), []
        for i, (color, text) in enumerate(((new, "換新版"), (used, "打開"))):
            if self.legend == "right":
                at.append((width + px(win, 14), line + tall // 2 + (i * 2 - 1) * px(win, 10), color, text))
            else:
                at.append(((w - bar) // 2 + i * px(win, 78), height + px(win, 4) + line // 2, color, text))
        for x, y, color, text in at:
            self.create_image(x, y, image=p.glass(d, d, px(win, 3), color), anchor="w")
            self.create_text(x + px(win, 17), y, text=text, anchor="w", font=f.small, fill=dim)
        if self.legend == "right":
            width += px(win, 106)
        else:
            height += line + px(win, 6)
        self.configure(width=width, height=height)


def press_all(fr, fn):
    """整塊都可以按（框和裡面的每一個元件；Enter、空白鍵也可以）。"""
    for w in [fr] + [w for w in fr.winfo_children() if not getattr(w, "corner", False)]:
        w.bind("<ButtonRelease-1>", lambda e: fn())
    for ev in ("<Return>", "<space>"):
        fr.bind(ev, lambda e: fn())


LOOK_CARD = (156, 104)


def look_tile(master, win, key, name, pick):
    """一種外觀的預覽磚（v0.52.0；「外觀」和第一次使用共用）：縮小的首頁＋名字，現在用的打勾。"""
    t, f = win.t, win.f
    on = win.theme_pref == key
    fr = RoundFrame(master, win, r=12, fill=t["info_bg"] if on else t["surface2"], border=t["accent"] if on else t["border"],
                    padx=px(win, 8), pady=px(win, 8), cursor="hand2", takefocus=1)
    w, h = (px(win, n) for n in LOOK_CARD)
    c = tk.Canvas(fr, width=w, height=h, bg=t["surface"], highlightthickness=0, bd=0, cursor="hand2")
    c.wrap = False
    wall = getattr(win, "home", "") == "wall"
    if key == "auto":                  # 左半淺色、右半深色
        draw_preview(c, THEMES["light"], w, h, wall=wall)
        draw_preview(c, THEMES["dark"], w, h, x0=w // 2, wall=wall)
    else:
        draw_preview(c, THEMES[key], w, h, wall=wall)
    _tile_name(fr, win, c, name, on, lambda: pick(key))
    return fr


def _tile_name(fr, win, c, name, on, press, note="", wide=0):
    """預覽磚下面那一行：名字（現在用的打勾）、一句話；整塊都可以點。"""
    t, f = win.t, win.f
    c.grid(row=0, column=0, columnspan=2)
    lb = tk.Label(fr, text=name, font=f.bold if on or note else f.body, fg=t["accent"] if on else t["text"],
                  bg=fr.cget("bg"), anchor="w", bd=0, cursor="hand2")
    lb.wrap = False
    lb.grid(row=1, column=0, sticky="w", pady=(px(win, 7), 0))
    fr.name_lbl = lb
    fr.columnconfigure(0, weight=1)
    if on:
        ic = painter(win).icon("check", px(win, 16), t["accent"], t["info_bg"])
        m = tk.Label(fr, image=ic, bg=fr.cget("bg"), bd=0)
        m.image, m.wrap = ic, False
        m.grid(row=1, column=1, sticky="e", pady=(px(win, 7), 0))
    if note:
        Para(fr, text=note, font=f.small, fg=t["muted"], bg=fr.cget("bg"), anchor="w", justify="left", wraplength=wide).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(px(win, 2), 0))
    press_all(fr, press)
    if not on:
        fr.bind("<Enter>", lambda e: fr.configure(highlightbackground=t["accent"]))
        fr.bind("<Leave>", lambda e: fr.configure(highlightbackground=t["border"]))


HOME_CARD = (272, 158)
HOME_NOTES = {"wall": "一張封面一個軟體，要處理的事在右邊",
              "fridge": "越新的越冷：收好、更新好就降到最底下",
              "normal": "一個軟體一張卡片，版本和按鈕都寫在上面",
              "compact": "一格一格，名字和按鈕而已",
              "list": "一行一個，最不佔地方"}


def home_tile(master, win, key, name, pick):
    """首頁一種樣子的預覽（v0.67.0）：用這台電腦上自己的軟體、現在的顏色縮小畫。"""
    t = win.t
    on = win.view_mode() == key
    fr = RoundFrame(master, win, r=14, fill=t["info_bg"] if on else t["surface2"], border=t["accent"] if on else t["border"],
                    padx=px(win, 8), pady=px(win, 8), cursor="hand2", takefocus=1)
    w, h = (px(win, n) for n in HOME_CARD)
    c = tk.Canvas(fr, width=w, height=h, bg=t["surface"], highlightthickness=0, bd=0, cursor="hand2")
    c.wrap = False
    draw_home(c, win, key, w, h)
    _tile_name(fr, win, c, name, on, lambda: pick(key), HOME_NOTES[key], w)
    return fr


def _boxer(c, s, x0=0):
    def box(x, y, x2, y2, color, r=3):
        x, y, x2, y2, r = x * s, y * s, x2 * s, y2 * s, r * s
        if x2 <= x0:
            return
        x = max(x, x0)
        c.create_polygon(x + r, y, x2 - r, y, x2, y, x2, y + r, x2, y2 - r, x2, y2, x2 - r, y2, x + r, y2, x, y2, x, y2 - r,
                         x, y + r, x, y, smooth=True, fill=color, outline="")
    return box


def draw_home(c, win, key, w, h):
    """縮小的首頁（四種樣子）。封面牆：真的封面、真的排法（wallplan），其他三種用每個軟體的顏色畫方塊。"""
    t, s = win.t, w / 272.0
    box = _boxer(c, s)
    apps = [a for a in win.hub.apps() if a.get("role") != "hub"]
    if key in ("wall", "fridge"):
        by = {a["id"]: a for a in apps}
        apps = [by[i] for i in win.wall_order() if i in by][:9]
        c.create_rectangle(0, 0, w, h, fill=t["wall"], outline="")
        box(8, 7, 44, 13, t["text"], 2)
        box(52, 5, 214, 15, t["pill"], 5)
        for x in (222, 240):
            box(x, 5, x + 14, 15, t["pill"], 5)
        box(206, 22, 264, 152, t["side"], 7)
        box(212, 28, 222, 40, t["side_fg"], 2)
        box(226, 32, 256, 37, t["side_sub"], 2)
        for y in (46, 80, 114):
            box(212, y, 258, y + 29, t["item"], 4)
            box(217, y + 6, 244, y + 10, t["item_fg"], 1)
            box(217, y + 16, 240, y + 24, t["accent"], 3)
        c.pics, tone = [], win._tone()[0]
        if key == "fridge":
            _small_fridge(c, win, apps, tone, int(8 * s), int(22 * s), int(192 * s), int(130 * s))
            return
        gap = max(2, int(5 * s))
        rects, _total = wallplan.plan(len(apps), int(192 * s), int(130 * s), gap, w / 1500.0)
        for a, (x, y, tw, th) in zip(apps, rects):
            if y + th > 131 * s:
                continue
            img, texts = covers.raster(covers.cover_for(a, t["accent"]), tw, th, label=int(th * 0.22), radius=max(2, int(6 * s)),
                                       page=t["wall"], tone=tone)
            pic = tk.PhotoImage(master=c, data=img.ppm(), format="PPM")
            c.pics.append(pic)
            x, y = x + int(8 * s), y + int(22 * s)
            c.create_image(x, y, image=pic, anchor="nw")
            for live, tx, ty, size, color, _angle, _anchor, raw in texts:
                c.create_text(x + tx, y + ty - size * 0.36, text=win.today_words().get(live, raw), fill=color,
                              font=(win.f.family, -max(6, int(size)), "bold"))
        return
    c.create_rectangle(0, 0, w, h, fill=t["bg"], outline="")
    a, b = t["grad"]
    for i in range(24):
        c.create_rectangle(w * i / 24, 0, w * (i + 1) / 24 + 1, 30 * s, fill=_mix(a, b, i / 23), outline="")
    box(10, 10, 62, 17, t["on_grad"], 2)
    box(226, 8, 262, 21, t["glass"], 5)
    colors = [x.get("color") or t["accent"] for x in apps] or [t["accent"]]
    pick = lambda i: colors[i % len(colors)]
    if key == "normal":
        for i in range(6):
            x, y = 10 + (i % 3) * 86, 38 + (i // 3) * 62
            box(x, y, x + 80, y + 56, t["surface"], 5)
            box(x, y, x + 80, y + 15, _mix(t["surface"], pick(i), 0.45), 4)
            box(x + 7, y + 20, x + 44, y + 25, t["text"], 1)
            box(x + 7, y + 29, x + 66, y + 32, t["border"], 1)
            box(x + 7, y + 38, x + 34, y + 50, t["accent"], 4)
    elif key == "compact":
        for i in range(12):
            x, y = 10 + (i % 3) * 86, 38 + (i // 3) * 29
            box(x, y, x + 80, y + 24, t["surface"], 5)
            box(x + 6, y + 6, x + 18, y + 18, pick(i), 3)
            box(x + 24, y + 9, x + 52, y + 14, t["text"], 1)
            box(x + 58, y + 6, x + 74, y + 18, t["accent"], 4)
    else:
        for i in range(8):
            y = 38 + i * 15
            box(10, y, 262, y + 12, t["surface"], 3)
            box(15, y + 2, 23, y + 10, pick(i), 2)
            box(30, y + 4, 84, y + 8, t["text"], 1)
            box(96, y + 4, 180, y + 8, t["border"], 1)
            box(236, y + 2, 256, y + 10, t["accent"], 3)


def _small_fridge(c, win, apps, tone, x, y, w, h):
    """縮小的冰箱：每一層一條顏色、銅板、照現在狀態掛著的樣品（真的封面）。"""
    order = fridgeplan.OWNER if win.hub.show_owner else fridgeplan.USER
    at = {k: [] for k in order}
    for a in apps:
        k = win.fridge_stage(win.hub.view(a), win.cards.get(a["id"]))
        at[k if k in at else "cool"].append(a)
    rows, side = [0.8 + (0.9 if at[k] else 0) for k in order], max(8, int(h * 0.13))
    top = 0.0
    for i, k in enumerate(order):
        y0, y1 = y + h * top / sum(rows), y + h * (top + rows[i]) / sum(rows)
        top += rows[i]
        c.create_rectangle(x, y0, x + w, y1 + 1, fill=tone(fridgeplan.STAGES[k][1]), outline="")
        half = w * (0.36 - 0.03 * i)
        c.create_rectangle(x + w * 0.56 - half, y0, x + w * 0.56 + half, y0 + max(2, h * 0.022), fill=tone((fridgeplan.STEEL if i == 0 else fridgeplan.GOLD)[0]), outline="")
        c.create_text(x + w * 0.03, y0 + h * 0.03, text=fridgeplan.STAGES[k][0], anchor="nw", fill=covers.ink(tone(fridgeplan.STAGES[k][1])),
                      font=(win.f.family, -max(7, int(h * 0.062)), "bold"))
        for j, a in enumerate(at[k][:7]):
            n = min(7, len(at[k]))
            img, _texts = covers.raster(covers.cover_for(a, win.t["accent"]), side, side, radius=max(2, side // 5), page=tone(fridgeplan.STAGES[k][1]), tone=tone)
            pic = tk.PhotoImage(master=c, data=img.ppm(), format="PPM")
            c.pics.append(pic)
            c.create_image(x + w * 0.56 + (j - (n - 1) / 2) * side * 1.35, y0 + h * 0.045, image=pic, anchor="n")


def draw_preview(c, k, w, h, x0=0, wall=False):
    """縮小的首頁：標題列、一塊啟動磚、三張卡片（每張有名字和一顆「開啟」）。用那個外觀自己的顏色。wall：封面牆的樣子。"""
    s = w / 156.0
    box = _boxer(c, s, x0)
    if wall:
        base = k.get("cover_tone")
        tint = (lambda col: covers.mix(col, base[0], base[1])) if base else (lambda col: col)
        c.create_rectangle(x0, 0, w, h, fill=k["wall"], outline="")
        box(7, 6, 34, 11, k["text"], 2)
        box(40, 5, 120, 12, k["pill"], 3)
        box(126, 5, 149, 12, k["pill"], 3)
        for x, y, x2, y2, col, top in ((7, 18, 59, 98, "#14213d", "#e3b457"), (63, 18, 88, 56, "#7c3f91", "#ffc83d"), (92, 18, 117, 56, "#ff7b5c", "#1b48b0"),
                                       (63, 60, 88, 98, "#22a699", "#ffd166"), (92, 60, 117, 98, "#ffb01f", "#ffffff")):
            box(x, y, x2, y2, tint(col), 5)
            box(x + (x2 - x) * 0.28, y + (y2 - y) * 0.2, x2 - (x2 - x) * 0.22, y + (y2 - y) * 0.62, tint(top), 4)
        box(122, 18, 149, 98, k["side"], 5)
        for y in (32, 54, 76):
            box(125, y, 146, y + 18, k["item"], 3)
            box(128, y + 10, 139, y + 15, k["accent"], 2)
        return
    c.create_rectangle(x0, 0, w, h, fill=k["bg"], outline="")
    a, b = k["grad"]
    for i in range(24):
        xa, xb = w * i / 24, w * (i + 1) / 24 + 1
        if xb > x0:
            c.create_rectangle(max(xa, x0), 0, xb, 27 * s, fill=_mix(a, b, i / 23), outline="")
    box(8, 8, 46, 13, k["on_grad"], 2)
    box(8, 17, 74, 20, k["on_grad2"], 1)
    box(118, 8, 148, 19, k["glass"], 4)
    tone = k.get("tile_tone")
    for i, col in enumerate(("#2e7d6b", "#5b5bd6", "#d9730d")):
        col = _mix(col, tone[0], tone[1]) if tone else col
        x = 8 + i * 48
        box(x, 33, x + 44, 45, col, 4)
        box(x, 51, x + 44, 98, k["surface"], 4)
        box(x + 5, 57, x + 28, 61, k["text"], 1)
        box(x + 5, 65, x + 38, 68, k["muted"], 1)
        box(x + 5, 71, x + 32, 74, k["muted"], 1)
        box(x + 5, 82, x + 26, 92, col, 4)
