"""封面牆（v0.67.0，使用者 2026-12-26「現在太單調了」）的兩塊畫面：左邊一牆的封面（Wall）、右邊那一塊（Side）。

  ‧ Wall 是**一個** Canvas：每個軟體一張剛好那麼大的圖（covers.raster 現場畫，幾毫秒一張）加幾個字，不是一堆小元件，所以改大小、重畫都很輕。
    點封面＝打開；右鍵或「⋯」＝選單；拖到別張上＝換位置；方向鍵、Enter 也可以。
  ‧ Side：要你處理的事集中在這裡（收更新、有新版、要請 Claude 修的），或某一個軟體的完整卡片（gui_cards.Card，照舊那一張）。

這裡只管怎麼畫，要畫什麼由主視窗給（gui_win_wall.WallMixin）。只 import gui_base，不能 import gui。"""
from __future__ import annotations

import collections
import math
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from . import covers, looks, paint, wallplan
from .gui_base import *  # noqa: F401,F403
from .gui_preview import WeekBars, draw_live

__all__ = ["Wall", "Side", "wall_ink"]

RADIUS = 20
EDGE = 5                     # 封面外面留幾個像素畫外框（鍵盤選到、拖到這張上面）
INKS = covers.INKS
wall_ink = covers.ink            # 這個底色上面放白字還是深色字（網站用同一套）


class Tile:
    __slots__ = ("aid", "tag", "x", "y", "w", "h", "big", "sig", "art", "drawn", "rough", "img", "label", "strip", "ink", "stage", "lines")

    def __init__(self, aid):
        self.aid, self.tag = aid, "t:" + aid
        self.x = self.y = self.w = self.h = 0
        self.big, self.sig, self.art, self.drawn, self.strip, self.ink = False, None, 0, False, "#000000", "#ffffff"
        self.rough = False               # 現在是先畫的那張（解析度比較低），等一下換成清楚的
        self.img = None                  # 正在用的圖：留著參照，不然 Python 收掉圖就不見了
        self.label = 0
        self.stage, self.lines = "", 2   # 冰箱（gui_fridge）用的：掛在哪一層、名字幾行

    def has(self, x, y):
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h


class Wall(tk.Frame):
    GUTTER = 15              # 右邊留給捲軸的地方（不用捲就空著，也是和右邊那一塊的距離）
    MOVES = True             # 可以拖著換位置嗎
    DARK_EDGE = 0.13         # 深色外觀：封面邊緣一圈很淡的白線（v0.94.0；網站的 --edge 同一個意思）

    def __init__(self, master, win):
        t = win.t
        super().__init__(master, bg=t["wall"])
        self.win, self.t = win, t
        self.canvas = tk.Canvas(self, bg=t["wall"], highlightthickness=0, bd=0, takefocus=1, yscrollincrement=px(win, 30))
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Wall.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=self._yset)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, minsize=px(win, self.GUTTER))
        self.rowconfigure(0, weight=1)
        self.tiles, self.order, self.looks = {}, [], {}
        self.uniform = False
        self.edge = self.DARK_EDGE if covers.luminance(t["wall"]) < 0.05 else 0.0
        self.hover = self.picked = self.empty = None
        self.drag = None
        self.guess = (0, 0)                    # 還沒排版、量不到大小時先用這個（主視窗算給的）
        self._size = self._planned = None
        self._job = self._fill = self._work = self._sweep_job = None
        self._images = collections.OrderedDict()
        self._labels = collections.OrderedDict()   # 名字多大、幾行：量過的留著，換回剛剛的大小不用重算（v0.73.0；放大再還原快一倍）
        self._fonts = {}
        c = self.canvas
        c.bind("<Configure>", self._on_size)
        c.bind("<Motion>", self._on_motion)
        c.bind("<Leave>", lambda e: self._set_hover(None))
        c.bind("<ButtonPress-1>", self._on_press)
        c.bind("<B1-Motion>", self._on_drag)
        c.bind("<ButtonRelease-1>", self._on_release)
        c.bind("<Button-3>", self._on_menu)
        c.bind("<Button-2>", self._on_menu)            # Mac 的右鍵
        c.bind("<FocusOut>", lambda e: self.pick(None) if self.picked else None)

    # ---- 字 ----
    def font(self, size, bold=True):
        """size：像素。"""
        key = (max(8, int(size)), bold)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(self.win.root, family=self.win.f.family, size=-key[0], weight="bold" if bold else "normal")
        return self._fonts[key]

    def _fit(self, text, room, big, small, lines):
        """名字放得下的最大字：→ (字型, [一行一行])。一個英文字不拆成兩半；縮到最小還是太長才拆、才截短。"""
        words = [w for w in text.split() if w] or [text]
        for size in range(int(big), int(small) - 1, -1):
            f = self.font(size)
            if max(f.measure(w) for w in words) > room and any(ord(ch) < 0x2e80 for w in words for ch in w):
                continue
            got = paint.break_text(f.measure, text, room).split("\n")
            if len(got) <= lines:
                return f, got
        f = self.font(small)
        return f, looks.clip_lines(f, text, room, lines)

    # ---- 排 ----
    def show(self, aids, look, uniform=False):
        """aids：照順序；look：{id: 要畫什麼}（WallMixin.wall_look）。一樣的不重畫。uniform：搜尋、篩選的結果，每張一樣大。"""
        self.order, self.looks, self.uniform = list(aids), look, bool(uniform)
        if self.empty is not None and aids:
            self.empty.destroy()
            self.empty = None
        self.arrange()
        if self._sweep_job is None and any(x.get("opening") for x in look.values()):
            self._sweep()

    def size(self):
        e = px(self.win, EDGE)
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w <= 1 or h <= 1:
            w, h = self.guess
        return max(0, w - 2 * e), max(0, h - 2 * e)

    def arrange(self):
        self._job = None
        w, h = self.size()
        if w < 60:
            return
        k, e, gap = self.win.ui_scale(), px(self.win, EDGE), px(self.win, 12)
        n = len(self.order)
        rects, total = wallplan.grid(n, w, gap, k) if self.uniform else wallplan.plan(n, w, h, gap, k)
        for aid in [a for a in self.tiles if a not in self.looks or a not in self.order]:
            self.canvas.delete(self.tiles.pop(aid).tag)
        self._size = (w, h)
        region = (0, 0, w + 2 * e, max(total, h) + 2 * e)
        if region != self._planned:
            self._planned = region
            self.canvas.configure(scrollregion=region)
        now = []
        for i, (aid, (x, y, tw, th)) in enumerate(zip(self.order, rects)):
            tile = self.tiles.get(aid)
            if tile is None:
                tile = self.tiles[aid] = Tile(aid)
            big = i == 0 and not self.uniform and tw >= 300 * k and th >= 236 * k
            place = (x + e, y + e, tw, th, big)
            if place != (tile.x, tile.y, tile.w, tile.h, tile.big):
                tile.x, tile.y, tile.w, tile.h, tile.big = place
                tile.sig = None
            now.append(tile)
        self._coarse, end = self._how_coarse(now), time.monotonic() + self.DRAW_S
        for tile in now:
            self._draw(tile, late=time.monotonic() > end)
        self._coarse = 1
        if self.picked and self.picked not in self.tiles:
            self.picked = None
        self._outline()
        self._set_hover(self.hover if self.hover in self.tiles else None, force=True)

    def _how_coarse(self, tiles):
        """這一次要新畫的加起來太大（放大到整個螢幕、2K、4K）：每一張都先畫粗幾倍的，馬上看得到、不卡住，等一下再一張一張換成清楚的（v0.73.0）。"""
        area = 0
        for t in tiles:
            look = self.looks[t.aid]
            if t.sig is None and look["picture"] is None and self._on_screen(t):
                t.label = self._label_of(t, look)["h"]
                area += 0 if self._key(t, look) in self._images else t.w * t.h
        return max(1, min(5, math.ceil(math.sqrt(area / self.AT_ONCE))))

    def _on_size(self, _e=None):
        if self.win.defer("wall", self._on_size):            # 拖曳改大小中：停下來再排
            return
        if self._job is None and self.size() != self._size:
            self._job = True
            self.win._later(0, self._resized)

    def _resized(self):
        self._job = None
        if self.win.defer("wall", self._on_size):
            return
        if self.win.place_side():                            # 視窗變寬、變窄：右邊那一塊先放好（或拿掉），封面只排一次
            self.win.root.update_idletasks()
        if self.size() != self._size:
            self.arrange()

    # ---- 畫一張 ----
    def _on_screen(self, tile):
        h = self.canvas.winfo_height()
        if h <= 1:
            h = self.guess[1] or 800
        top = self.canvas.canvasy(0)
        return tile.y < top + h * 1.4 and tile.y + tile.h > top - h * 0.4

    def _draw(self, tile, now=False, late=False):
        """要捲才看得到的先畫底色和名字，圖等一下再補（打開時不用等 40 張都畫好）。late：這次排版已經花太久，沒畫過的也先這樣。"""
        look = self.looks[tile.aid]
        ready = now or tile.drawn and tile.sig is not None or self._on_screen(tile)
        sig = (tile.w, tile.h, tile.big, tile.x, tile.y, look["sig"])
        if sig == tile.sig and tile.drawn:
            return
        c, tag, win, t = self.canvas, tile.tag, self.win, self.t
        c.delete(tag)
        tile.sig, tile.drawn = sig, ready
        cover, tone = look["cover"], look["tone"]
        tile.strip = tone(cover.strip)
        ink = tile.ink = wall_ink(tile.strip)
        lab = self._label_of(tile, look)
        x, y, w, h = tile.x, tile.y, tile.w, tile.h
        tile.label = lab["h"]
        if late and ready and look["picture"] is None and self._key(tile, look) not in self._images:
            tile.drawn = ready = False
        tile.art = h - lab["h"]
        tile.rough, old = False, tile.img                             # old：換好新的才放掉舊的
        if ready:
            tile.img, texts, tile.rough = self._cover(tile, look)
            if tile.rough:
                self._fill_soon()
            c.create_image(x, y, image=tile.img, anchor="nw", tags=(tag,))
            for tx in texts:
                self._live(tile, tx, look)
        else:
            tile.img = None
            c.create_rectangle(x, y, x + w, y + tile.art, fill=tone(cover.bg), outline="", tags=(tag,))
            c.create_rectangle(x, y + tile.art, x + w, y + h, fill=tile.strip, outline="", tags=(tag,))
            self._fill_soon()
        if look["pct"] is not None:                                   # 正在下載、收更新：名字上面那條線跟著長
            bar = max(3, px(win, 6))
            c.create_rectangle(x, y + tile.art - bar, x + w, y + tile.art, fill=paint.mix(tile.strip, ink, 0.25), outline="", tags=(tag,))
            c.create_rectangle(x, y + tile.art - bar, x + max(bar, int(w * look["pct"] / 100)), y + tile.art, fill=ink, outline="", tags=(tag,))
        ty = y + tile.art + lab["top"]
        for line in lab["name"]:
            c.create_text(x + lab["pad"], ty, text=line, font=lab["font"], fill=ink, anchor="nw", tags=(tag, tag + ":name"))
            ty += lab["line"]
        for line in lab["desc"]:
            c.create_text(x + lab["pad"], ty, text=line, font=lab["small"], fill=paint.mix(ink, tile.strip, 0.12), anchor="nw", tags=(tag,))
            ty += lab["small_line"]
        if lab["button"]:
            bw, bh = lab["button"]
            dark = ink == INKS[0]
            fill = "#ffffff" if dark else paint.mix(tile.strip, INKS[1], 0.95)
            fg = paint.readable(tile.strip, "#ffffff") if dark else "#ffffff"
            bx, by = x + w - lab["pad"] - bw, y + tile.art + (lab["h"] - bh) // 2
            c.create_image(bx, by, image=win.paint.glass(bw, bh, bh // 2, fill), anchor="nw", tags=(tag,))
            f, size = lab["btn_font"], lab["btn_icon"]
            ix = bx + (bw - size - px(win, 9) - f.measure(look["action"])) // 2
            if size:
                c.create_image(ix, by + bh // 2, image=win.paint.icon(look["icon"], size, fg, fill), anchor="w", tags=(tag,))
            c.create_text(ix + size + px(win, 9), by + bh // 2, text=look["action"], font=f, fill=fg, anchor="w", tags=(tag,))
        if look["badge"]:
            self._badge(tile, look, lab)
        del old

    # ---- 打開中：一條線從左跑到右（v0.72.0）----
    SWEEP_MS, SWEEP_S = 33, 1.15

    def _sweep_box(self, tile):
        """那條線在哪裡跑：(x, y, 寬, 高)。名字上面。"""
        bar = max(3, px(self.win, 4))
        return tile.x, tile.y + tile.art - bar, tile.w, bar

    def _sweep(self):
        """軟體的視窗要幾秒才出現：看得出正在動，不會以為沒按到。打開了就停；「減少動畫」、藏起來時不跑。"""
        self._sweep_job = None
        c = self.canvas
        c.delete("sweep")
        going = [t for a, t in self.tiles.items() if t.drawn and self.looks.get(a, {}).get("opening")]
        if not going or not self.win.motion_ok() or self.win.hidden():
            return
        u = (time.monotonic() % self.SWEEP_S) / self.SWEEP_S * 1.35 - 0.35
        for tile in going:
            x, y, w, h = self._sweep_box(tile)
            a, b = int(max(0.0, u) * w), int(min(1.0, u + 0.35) * w)
            if b > a:                                     # 剛要進來、快要出去的那一瞬間不到一個像素寬：不畫
                c.create_rectangle(x + a, y, x + b, y + h, fill=tile.ink, outline="", tags=("sweep",))
        self._sweep_job = True
        self.win._later(self.SWEEP_MS, self._sweep)

    def _badge(self, tile, look, lab):
        text, tone = look["badge"]
        win, c, t = self.win, self.canvas, self.t
        f, edge = self.font(px(win, 13)), int(lab["pad"] * 0.75)
        padx, h = px(win, 12), px(win, 29)
        text = looks.clip_text(f, text, tile.w - 2 * edge - 2 * padx)
        w = f.measure(text) + 2 * padx
        fg = {"bad": "#b3261e", "good": "#14693f"}.get(tone) or paint.readable(tile.strip, "#ffffff", 5.5)
        x, y = tile.x + edge, tile.y + edge
        c.create_image(x, y, image=win.paint.glass(w, h, h // 2, "#ffffff", 0.80 if tone == "quiet" else 0.97), anchor="nw", tags=(tile.tag,))
        c.create_text(x + w // 2, y + h // 2, text=text, font=f, fill=fg, tags=(tile.tag,))

    def _label_of(self, tile, look):
        key = (look["name"], look["desc"] if tile.big else "", look["action"] if tile.big else "", bool(look["icon"]), tile.big, tile.w, tile.h)
        lab = self._labels.get(key)
        if lab is None:
            lab = self._labels[key] = self._label(tile, look)
            if len(self._labels) > 200:
                self._labels.popitem(last=False)
        else:
            self._labels.move_to_end(key)
        return lab

    def _label(self, tile, look):
        """名字多大、幾行，放名字的那一條多高。"""
        k, w, h = self.win.ui_scale(), tile.w, tile.h
        out = {"desc": [], "small": None, "small_line": 0, "button": None}
        if tile.big:
            pad = out["pad"] = int(max(16 * k, min(28 * k, w * 0.04)))
            out["btn_font"] = f = self.font(max(15 * k, min(19 * k, w * 0.027)))
            icon = out["btn_icon"] = int(f.metrics("linespace") * 0.72) // 2 * 2 if look["icon"] else 0
            bh = int(max(40 * k, min(56 * k, h * 0.12)))
            bw = f.measure(look["action"]) + icon + px(self.win, 9) + int(bh * 0.95)
            room = w - 2 * pad - bw - 18 * k
            big = max(24 * k, min(46 * k, w * 0.066))
            font, name = self._fit(look["name"], max(60, room), big, 22 * k, 1)
            beside = len(name) == 1 and "…" not in name[0]
            if not beside:                              # 名字和按鈕放不進同一排：名字用整排，按鈕不畫（整張封面本來就可以點）
                room = w - 2 * pad
                font, name = self._fit(look["name"], room, big, 20 * k, 2)
            small = out["small"] = self.font(max(13 * k, min(17 * k, w * 0.026)), False)
            desc = looks.clip_lines(small, look["desc"], room, 2, even=True) if look["desc"] else []
            out["small_line"] = small.metrics("linespace")
            line = font.metrics("linespace")
            inner = line * len(name) + out["small_line"] * len(desc)
            if beside:
                out["button"] = (int(bw), bh)
                inner = max(inner, bh)
            top = int(pad * 0.62)
            out.update(font=font, name=name, desc=desc, line=line, h=int(inner + top + pad * 0.72))
            out["top"] = (out["h"] - line * len(name) - out["small_line"] * len(desc)) // 2
        else:
            pad = out["pad"] = int(max(13 * k, min(20 * k, w * 0.062)))
            font, name = self._fit(look["name"], w - 2 * pad, max(17 * k, min(27 * k, w * 0.094, h * 0.128)), 14 * k, 2)
            if "…" in name[-1]:                         # 名字特別長：小一點、三行，盡量整個寫出來
                font, name = self._fit(look["name"], w - 2 * pad, 15 * k, 13 * k, 3)
            line = font.metrics("linespace")
            top = int(pad * 0.55)
            out.update(font=font, name=name, line=line, top=top, h=int(line * len(name) + top + pad * 0.7))
        out["h"] = min(out["h"], int(h * 0.62))
        return out

    MAX_KEEP = 9_000_000                 # 留著的圖最多幾個像素（正在用的另外算，Tile.img 自己留著）
    AT_ONCE = 700_000                    # 一次排版最多當場畫幾個像素（1100×760 的視窗全部畫清楚的剛好）；超過就先畫粗的
    DRAW_S = 0.1                         # 一次排版最多花幾秒畫圖，剩下的先有底色和名字，馬上再補（舊電腦）
    _coarse = 1
    ROUGH = 320_000                      # 比這個大的（2K、4K 螢幕）先畫低解析度的，馬上看得到，等一下再換清楚的

    @staticmethod
    def _key(tile, look):
        return tile.aid, tile.w, tile.h, tile.label, look["art"]

    def _photo_of(self, img):
        return tk.PhotoImage(master=self.win.root, data=img.ppm(), format="PPM")

    def _cover(self, tile, look):
        """→ (圖, 要另外放的字, 是不是先畫的那張)。同樣大小、同樣樣子的只畫一次；換回剛剛的大小不用重畫。"""
        key = self._key(tile, look)
        hit = self._images.get(key)
        if hit is not None:
            self._images.move_to_end(key)
            return hit + (False,)
        w, h, r, page = tile.w, tile.h, px(self.win, RADIUS), self.t["wall"]
        n = max(self._coarse if w * h > 30_000 else 1, 1 if w * h <= self.ROUGH else 2 if w * h <= self.ROUGH * 4 else 3)
        if look["picture"] is not None:
            hit = self._photo(look["picture"], w, h, tile.label, r, page, look), []
        elif n > 1:
            img, texts = covers.raster(look["cover"], -(-w // n), -(-h // n), tile.label // n, r // n, page, look["tone"], self.edge)
            return self._photo_of(img).zoom(n, n), [(live, x * n, y * n, size * n) + tuple(more) for live, x, y, size, *more in texts], True
        else:
            img, texts = covers.raster(look["cover"], w, h, tile.label, r, page, look["tone"], self.edge)
            hit = self._photo_of(img), texts
        self._keep(key, hit)
        return hit + (False,)

    def _keep(self, key, hit):
        self._images[key] = hit
        total = sum(k[1] * k[2] for k in self._images)
        for old in list(self._images):
            if total <= self.MAX_KEEP or old == key:
                break
            total -= old[1] * old[2]
            del self._images[old]

    def _photo(self, pic, w, h, label, r, page, look):
        """使用者自己的圖片當封面：蓋滿上面那一塊，名字那一條照舊。"""
        plain = covers.Raster(w, h, look["tone"](look["cover"].strip))
        plain.corners(r, page)
        out = tk.PhotoImage(master=self.win.root, data=plain.ppm(), format="PPM")
        pic.paste(out, 0, w, h - label)
        for which, x in (("nw", 0), ("ne", w - r)):
            corner = self.win.paint.corner_over(r, which, out, x, 0, page)
            out.tk.call(out, "copy", corner, "-to", x, 0)
        return out

    def _live(self, tile, tx, look):
        """封面上會變的字（Daybook 的今天幾號）。"""
        draw_live(self.canvas, tile.x, tile.y, tx, look["live"], self.font(tx[3]), tile.tag)

    # ---- 使用者自己的 GIF：滑鼠在上面才動 ----
    _gif = None                          # (tile, 圖, 第幾格, after 的工作)

    def _play(self, tile):
        """封面是會動的 GIF：滑鼠移上去才一格一格換（直接改那張圖，圓角那兩小塊不動）；移開就回到第一格。"""
        now = self._gif
        if now is not None and tile is not None and now[0] is tile and now[1] is tile.img:
            return
        self._stop_gif()
        pic = self.looks[tile.aid]["picture"] if tile is not None and tile.aid in self.looks else None
        if pic is None or not pic.animated or tile.img is None or not self.win.motion_ok():
            return
        self._gif = (tile, tile.img, 0, self.canvas.after(max(20, int(pic.delays[0])), self._gif_tick))

    def _gif_frame(self, tile, img, i):
        w, h, r = tile.w, tile.h - tile.label, px(self.win, RADIUS)
        one = tk.PhotoImage(master=self.win.root, width=w, height=h)
        self.looks[tile.aid]["picture"].paste(one, i, w, h)
        img.tk.call(img, "copy", one, "-from", r, 0, w - r, r, "-to", r, 0)
        img.tk.call(img, "copy", one, "-from", 0, r, w, h, "-to", 0, r)

    def _gif_tick(self):
        tile, img, i, _job = self._gif
        self._gif = None
        look = self.looks.get(tile.aid)
        if self.tiles.get(tile.aid) is not tile or img is not tile.img or look is None or look["picture"] is None:
            return                                              # 中間重畫過、換過圖
        i = (i + 1) % len(look["picture"].frames)
        try:
            self._gif_frame(tile, img, i)
            self._gif = (tile, img, i, self.canvas.after(max(20, int(look["picture"].delays[i])), self._gif_tick))
        except tk.TclError:
            pass

    def _stop_gif(self):
        if self._gif is None:
            return
        tile, img, i, job = self._gif
        self._gif = None
        try:
            self.canvas.after_cancel(job)
            if i and img is tile.img and self.looks.get(tile.aid, {}).get("picture") is not None:
                self._gif_frame(tile, img, 0)
        except tk.TclError:
            pass

    # ---- 還沒畫圖的（要捲才看得到的）----
    SLICE = 0.014                        # 一次最多做幾秒，中間讓滑鼠先動

    def _fill_soon(self):
        if self._fill is None:
            self._fill = True
            self.win._later(12, self._fill_tick)

    def _todo(self):
        """下一張要補的：看得到的先；還沒有圖的比「只差清楚一點」的先。沒有了 → None。"""
        todo = [t for t in self.tiles.values() if not t.drawn or t.rough]
        return min(todo, key=lambda t: (not self._on_screen(t), t.rough)) if todo else None

    def _fill_tick(self):
        """要捲才看得到的、先畫了粗的：一小步一小步補上清楚的圖（covers.steps），做到一半大小又變了就換做新的。"""
        self._fill = None
        if self.win.resizing or self.win.hidden():
            self.win._later(300, self._fill_soon)
            return
        end, did, tile = time.monotonic() + self.SLICE, False, self._todo()
        while tile is not None and time.monotonic() < end:
            look = self.looks[tile.aid]
            key = self._key(tile, look)
            if key in self._images or look["picture"] is not None:
                tile.sig, did = None, True
                self._draw(tile, now=True)
                tile = self._todo()
                continue
            if self._work is None or self._work[0] != key:
                self._work = key, covers.steps(look["cover"], tile.w, tile.h, tile.label, px(self.win, RADIUS), self.t["wall"], look["tone"], self.edge)
            got = next(self._work[1])
            if got is not None:
                self._work = None
                self._keep(key, (self._photo_of(got[0]), got[1]))
        if tile is not None:
            self._fill_soon()
        if did:
            self._outline()
            self._set_hover(self.hover, force=True)

    # ---- 捲動 ----
    def _yset(self, a, b):
        self.bar.set(a, b)
        need = not (float(a) <= 0.0 and float(b) >= 1.0)
        if need and not self.bar.winfo_manager():
            self.bar.grid(row=0, column=1, sticky="ns", padx=(px(self.win, 3), 0))
        elif not need and self.bar.winfo_manager():
            self.bar.grid_remove()

    def see(self, aid):
        tile = self.tiles.get(aid)
        if tile is None or not self._planned:
            return
        h, total = self.canvas.winfo_height(), self._planned[3]
        top = self.canvas.canvasy(0)
        if h <= 1 or total <= h:
            return
        if tile.y < top or tile.y + tile.h > top + h:
            y = tile.y - px(self.win, EDGE) if tile.y < top or tile.h >= h else tile.y + tile.h + px(self.win, EDGE) - h
            self.canvas.yview_moveto(max(0.0, y / total))

    # ---- 滑鼠、鍵盤 ----
    def at(self, x, y):
        """視窗裡的 (x, y) 是哪一張。"""
        cx, cy = self.canvas.canvasx(x), self.canvas.canvasy(y)
        return next((t for t in self.tiles.values() if t.has(cx, cy)), None)

    def _on_motion(self, e):
        tile = self.at(e.x, e.y)
        self._set_hover(tile.aid if tile else None)

    def _more_box(self, tile):
        d = px(self.win, 34)
        m = px(self.win, 12)
        return tile.x + tile.w - m - d, tile.y + m, d

    def _set_hover(self, aid, force=False):
        if aid == self.hover and not force:
            return
        c, win = self.canvas, self.win
        c.delete("hover")
        if aid != self.hover:
            win.hide_tip(c)
        self.hover = aid
        c.configure(cursor="hand2" if aid else "arrow")
        tile = self.tiles.get(aid) if aid else None
        self._play(tile if tile is not None and tile.drawn and not self.drag else None)
        if tile is None or not tile.drawn or self.drag:
            return
        look = self.looks[aid]
        fg = paint.readable(tile.strip, "#ffffff")
        x, y, d = self._more_box(tile)
        c.create_image(x, y, image=win.paint.glass(d, d, d // 2, "#ffffff"), anchor="nw", tags=("hover",))
        s = px(win, 20)
        c.create_image(x + d // 2, y + d // 2, image=win.paint.icon("more", s, fg, "#ffffff"), tags=("hover",))
        if look["go"]:                                                 # 中間一顆：點了會怎樣（打開、安裝）
            d = min(px(win, 66 if tile.big else 54), int(tile.art * 0.6))
            if d >= px(win, 30):
                cx, cy = tile.x + tile.w // 2, tile.y + tile.art // 2
                c.create_image(cx, cy, image=win.paint.glass(d, d, d // 2, "#ffffff"), tags=("hover",))
                s = int(d * 0.42) // 2 * 2
                c.create_image(cx + (s // 12 if look["go"] == "play" else 0), cy, image=win.paint.icon(look["go"], s, fg, "#ffffff"), tags=("hover",))
        if look["tip"] and not force:
            root = c.winfo_rootx(), c.winfo_rooty()
            top = c.canvasy(0)
            win.show_tip(c, look["tip"], delay=700, at=(root[0] + tile.x + px(win, 10), int(root[1] + tile.y - top + tile.h + 6)))

    def _on_press(self, e):
        self.canvas.focus_set()
        tile = self.at(e.x, e.y)
        self.drag = None
        self._down = (tile, e.x_root, e.y_root) if tile else None
        self.win.hide_tip(self.canvas)

    _down = None

    def _on_drag(self, e):
        if not self._down or self.uniform:
            return
        tile, x0, y0 = self._down
        if self.drag is None:
            if abs(e.x_root - x0) + abs(e.y_root - y0) < px(self.win, 9) or len(self.tiles) < 2:
                return
            self.drag = {"tile": tile, "x": x0, "y": y0, "to": None}
            self._set_hover(None, force=True)
            self.canvas.configure(cursor="fleur")
            self.canvas.tag_raise(tile.tag)
        d = self.drag
        self.canvas.move(tile.tag, e.x_root - d["x"], e.y_root - d["y"])
        d["x"], d["y"] = e.x_root, e.y_root
        h = self.canvas.winfo_height()
        if (e.y < px(self.win, 30) or e.y > h - px(self.win, 30)) and self.canvas.yview() != (0.0, 1.0):      # 拖到上下邊：跟著捲
            before = self.canvas.canvasy(0)
            self.canvas.yview_scroll(-1 if e.y < h / 2 else 1, "units")
            self.canvas.move(tile.tag, 0, self.canvas.canvasy(0) - before)
        cx, cy = self.canvas.canvasx(e.x), self.canvas.canvasy(e.y)
        to = next((t for t in self.tiles.values() if t is not tile and t.has(cx, cy)), None)
        if to is not d["to"]:
            d["to"] = to
            self._outline()
            self.canvas.tag_raise(tile.tag)

    def _on_release(self, e):
        down, self._down = self._down, None
        d, self.drag = self.drag, None
        if d is not None:
            tile = d["tile"]
            tile.sig = None
            self.canvas.configure(cursor="arrow")
            to = d["to"]
            self._outline()
            if to is None or not self.win.wall_drop(tile.aid, to.aid):
                self._draw(tile, now=True)
            return
        tile = self.at(e.x, e.y)
        if down is None or tile is None or tile is not down[0]:           # 按下去才發現按錯，移開再放就不算
            return
        x, y, size = self._more_box(tile)
        cx, cy = self.canvas.canvasx(e.x), self.canvas.canvasy(e.y)
        if x - 4 <= cx <= x + size + 4 and y - 4 <= cy <= y + size + 4 and self.hover == tile.aid:
            self.win.wall_menu(tile.aid, e)
            return
        self.win.wall_open(tile.aid)

    def _on_menu(self, e):
        tile = self.at(e.x, e.y)
        if tile is not None:
            self.win.hide_tip(self.canvas)
            self.win.wall_menu(tile.aid, e)
        return "break"

    def pick(self, aid):
        """方向鍵選到哪一張：外面畫一圈。"""
        self.picked = aid if aid in self.tiles else None
        self._outline()
        if self.picked:
            self.see(self.picked)

    def _outline(self):
        c = self.canvas
        c.delete("ring")
        to = self.drag["to"] if self.drag else None
        for tile, color in ((self.tiles.get(self.picked), self.t["accent"]), (to, self.t["owner"])):
            if tile is None:
                continue
            o, th = px(self.win, EDGE), max(2, px(self.win, 3))
            r = px(self.win, RADIUS) + o
            x0, y0, x1, y1 = tile.x - o, tile.y - o, tile.x + tile.w + o, tile.y + tile.h + o
            for which, x, y in (("nw", x0, y0), ("ne", x1 - r, y0), ("sw", x0, y1 - r), ("se", x1 - r, y1 - r)):
                c.create_image(x, y, image=self.win.paint.ring(r, th, color, which), anchor="nw", tags=("ring",))
            for box in ((x0 + r, y0, x1 - r, y0 + th), (x0 + r, y1 - th, x1 - r, y1), (x0, y0 + r, x0 + th, y1 - r), (x1 - th, y0 + r, x1, y1 - r)):
                c.create_rectangle(*box, fill=color, outline="", tags=("ring",))

    # ---- 沒有東西可以顯示 ----
    def show_empty(self, title, sub, btns):
        for tile in self.tiles.values():
            self.canvas.delete(tile.tag)
        self.tiles, self.order, self.looks = {}, [], {}
        self._outline()
        self._set_hover(None, force=True)
        if self.empty is not None:
            self.empty.destroy()
        t, win, f = self.t, self.win, self.win.f
        fr = self.empty = tk.Frame(self, bg=t["wall"])
        wide = max(200, self.size()[0] - px(win, 60))
        Para(fr, text=title, font=f.h1, fg=t["text"], bg=t["wall"], justify="center", wraplength=wide).grid(row=0, column=0)
        if sub:
            Para(fr, text=sub, font=f.body, fg=t["muted"], bg=t["wall"], justify="center", wraplength=wide).grid(row=1, column=0, pady=(px(win, 6), 0))
        row = tk.Frame(fr, bg=t["wall"])
        row.grid(row=2, column=0, pady=(px(win, 16), 0))
        for i, (text, fn) in enumerate(btns):
            Btn(row, win, text, command=fn, kind="primary" if i == 0 else "flat").grid(row=0, column=i, padx=px(win, 4))
        fr.place(relx=0.5, rely=0.42, anchor="center")
        self._planned = None
        self.canvas.configure(scrollregion=(0, 0, 1, 1))


class Side(RoundFrame):
    """右邊那一塊：一格一件事。兩種樣子：總覽（rows）和一個軟體的完整卡片（host 裡放 Card）。"""

    WIDTH = 344

    def __init__(self, master, win):
        t = win.t
        super().__init__(master, win, r=RADIUS, fill=t["side"], outer=t["wall"], width=px(win, self.WIDTH))
        self.t, self.f = t, win.f
        self.grid_propagate(False)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        m = px(win, 14)
        self.top = tk.Frame(self, bg=t["side"])
        self.top.columnconfigure(1, weight=1)
        self.top.grid(row=0, column=0, sticky="ew", padx=(m + 4, m), pady=(m + 2, px(win, 6)))
        self.scroll = ScrollFrame(self, win, bg=t["side"], style="Side.Vertical.TScrollbar", thin=px(win, 14), line=t["side_line"])
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=(m, 0))
        self.home = tk.Frame(self.scroll.inner, bg=t["side"])
        self.host = tk.Frame(self.scroll.inner, bg=t["side"])
        self.scroll.inner.columnconfigure(0, weight=1)
        for fr in (self.home, self.host):
            fr.columnconfigure(0, weight=1)
        self.home.grid(row=0, column=0, sticky="ew")
        self.foot = tk.Frame(self, bg=t["side"])
        self.foot.grid(row=2, column=0, sticky="ew", padx=(m + 4, m), pady=(px(win, 8), m))
        self.foot.columnconfigure(0, weight=1)
        self.foot_lbl = Para(self.foot, text="", font=self.f.small, fg=t["side_sub"], bg=t["side"], anchor="w", justify="left")
        self.foot_lbl.grid(row=0, column=0, sticky="ew")
        self.check = Btn(self.foot, win, "⟳", command=lambda: win.start_refresh(auto=False), kind="side", tip="檢查更新")
        self.check.grid(row=0, column=1, sticky="e", padx=(px(win, 8), 0))
        self.foot.bind("<Configure>", lambda e: self.foot_lbl.configure(wraplength=max(80, e.width - self.check.winfo_reqwidth() - px(win, 20))))
        self.shape = None                  # 現在畫的是哪些格（一樣就只改字）
        self.parts = {}
        self.mode = None
        for fr in (self.top, self.scroll, self.foot):       # 四個角的圖不要蓋到裡面的按鈕
            tk.Misc.lift(fr)

    def inside(self):
        """裡面可以用的寬度（卡片、一格一格的）。"""
        return px(self.win, self.WIDTH) - 2 * px(self.win, 14)

    def text_width(self):
        """白色格子裡的字最多多寬。"""
        return self.inside() - 2 * px(self.win, 16) - px(self.win, 6)

    # ---- 上面那一排 ----
    def head(self, number, words, back=None):
        """總覽：大大的數字＋一句話；某個軟體：← 回去。"""
        key = ("back" if back else "num", str(number), words)
        if self.mode == key:
            return
        if self.mode and self.mode[0] == key[0] == "num" and self.parts.get("num"):
            self.parts["num"].configure(text=str(number))
            self.parts["words"].configure(text=words)
            self._show_num(number)
            self.mode = key
            return
        self.mode = key
        for w in self.top.winfo_children():
            w.destroy()
        t, win = self.t, self.win
        self.top.grid_configure(pady=(px(win, 16), px(win, 12 if back else 6)))
        if back:
            Btn(self.top, win, "← " + words, command=back, kind="side").grid(row=0, column=0, sticky="w")
            return
        big = win.wall.font(px(win, 46))
        self.parts["num"] = tk.Label(self.top, text=str(number), font=big, fg=t["side_fg"], bg=t["side"], bd=0, padx=0, pady=0)
        self.parts["num"].wrap = False
        self.parts["words"] = Para(self.top, text=words, font=win.wall.font(px(win, 18)), fg=t["side_fg"], bg=t["side"], anchor="w", justify="left",
                                   wraplength=px(win, self.WIDTH - 110))
        self.parts["words"].grid(row=0, column=1, sticky="w")
        self._show_num(number)

    def _show_num(self, number):
        n, words = self.parts["num"], self.parts["words"]
        if str(number):
            n.grid(row=0, column=0, sticky="w", padx=(0, px(self.win, 10)))
        else:
            n.grid_remove()
        words.configure(wraplength=px(self.win, self.WIDTH - (40 if not str(number) else 110)))

    # ---- 一格一格 ----
    BADGE = 30                   # 每一格前面的小封面多大

    def fill(self, rows):
        """rows：[{"kind", "aid", "title", "text", "pct", "btns": [(key, 字, 樣式, 函式)]}]。
        一樣的格子留著只改字、換位置，只有多出來的才新做（雲端測完、收完一個時，其他格不用跟著重做）。回傳有沒有新做或拿掉。"""
        shape = [(r["kind"], r.get("aid"), bool(r.get("text")), r.get("pct") is None, tuple((b[0], b[2]) for b in r.get("btns", ())),
                  (r.get("title"), bool(i)) if r["kind"] == "section" else "") for i, r in enumerate(rows)]
        if shape == self.shape:
            for r, p in zip(rows, self.parts["rows"]):
                self._update(r, p)
            return False
        old = {}
        for s, p in zip(self.shape or [], self.parts.get("rows", [])):
            old.setdefault(s, []).append(p)
        with self.win.still():
            parts = []
            for i, (r, s) in enumerate(zip(rows, shape)):
                p = old[s].pop(0) if old.get(s) else None
                if p is None:
                    p = self._row(i, r)
                else:
                    p["frame"].grid_configure(row=i)
                    self._update(r, p)
                parts.append(p)
            for p in [p for ps in old.values() for p in ps]:
                p["frame"].destroy()
            for p in parts:                                      # Tab 移動的順序照畫面上的順序
                tk.Misc.lift(p["frame"])
            self.parts["rows"], self.shape = parts, shape
        return True

    def _update(self, r, p):
        def put(w, text):
            if w is not None and w.cget("text") != text:
                w.configure(text=text)
        put(p.get("title"), r.get("title") or "")
        put(p.get("text"), self._short(r.get("text") or "", r.get("lines", 3)))
        badge = p.get("badge")
        if isinstance(badge, tk.Label):                          # 換了封面、換了圖示、過了半夜（日曆上的日期）
            img = app_image(self.win, r["app"], px(self.win, self.BADGE), str(badge.cget("bg")))
            if img is not None and str(badge.cget("image")) != str(img):
                badge.configure(image=img)
                badge.image = img
        for b, spec in zip(p.get("btns", ()), r.get("btns", ())):
            put(b, spec[1])
            b.command = spec[3]
        if p.get("bar") is not None and r.get("pct") is not None:
            p["bar"].set(r["pct"])
        if p.get("week") is not None:
            p["week"].show(r["days"])

    def _short(self, text, lines):
        """最多幾行，太長的截短（完整的在那個軟體的卡片裡）。"""
        f, room = self.f.small if lines < 3 else self.f.body, self.text_width()
        return "\n".join(looks.clip_lines(f, text, room, lines))

    def _row(self, i, r):
        kind = r["kind"]
        if kind == "section":
            return self._section(i, r)
        if kind == "line":
            return self._line(i, r)
        if kind == "wide":
            return self._wide(i, r)
        if kind == "week":
            return self._week(i, r)
        t, win, f, p = self.t, self.win, self.f, {"btns": []}
        dark = kind in ("fix", "note", "fresh")           # 要請 Claude 修的、訊息、剛換好的：沒有白底，不跟等你收的搶
        bg, fg, sub = (t["side"], t["side_fg"], t["side_sub"]) if dark else (t["item"], t["item_fg"], t["item_sub"])
        fr = tk.Frame(self.home, bg=bg) if dark else RoundFrame(self.home, win, r=14, fill=bg, outer=t["side"], padx=px(win, 16), pady=px(win, 13))
        fr.grid(row=i, column=0, sticky="ew", pady=(0, px(win, 12)), padx=(px(win, 4), 0) if dark else 0)
        fr.columnconfigure(0, weight=1)
        p["frame"] = fr
        head = tk.Frame(fr, bg=bg)
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(1, weight=1)
        app = r.get("app")
        if app is not None:
            p["badge"] = app_badge(head, win, app, size=self.BADGE)
            p["badge"].grid(row=0, column=0, padx=(0, px(win, 10)))
        p["title"] = Para(head, text=r.get("title") or "", font=f.h2, fg=fg, bg=bg, anchor="w", justify="left",
                          wraplength=self.text_width() - (px(win, self.BADGE + 10) if app is not None else 0))
        p["title"].grid(row=0, column=1, sticky="w")
        if r.get("open"):
            for w in (head, p["title"]) + tuple(head.winfo_children()):
                w.configure(cursor="hand2")
                w.bind("<ButtonRelease-1>", lambda e, fn=r["open"]: fn())
        if r.get("text"):
            p["text"] = Para(fr, text=self._short(r["text"], r.get("lines", 3)), font=f.small if r.get("lines", 3) < 3 else f.body, fg=sub, bg=bg, anchor="w",
                             justify="left")
            p["text"].grid(row=1, column=0, sticky="ew", pady=(px(win, 5), 0))
        if r.get("pct") is not None:
            p["bar"] = ThinBar(fr, win, t["accent"], paint.mix(bg, t["item_fg"], 0.12), bg)
            p["bar"].grid(row=2, column=0, sticky="ew", pady=(px(win, 11), px(win, 3)))
            p["bar"].set(r["pct"])
        if r.get("btns"):
            row = Flow(fr, bg, hgap=px(win, 8), vgap=px(win, 6), middle=True)
            row.grid(row=3, column=0, sticky="ew", pady=(px(win, 11), 0))
            for key, text, style, fn in r["btns"]:
                b = Btn(row, win, text, command=fn, kind=style)
                b.key = key
                p["btns"].append(row.add(b))
        if not dark:
            fr.lift_corners()
        return p

    def _wide(self, i, r):
        """只有一顆按鈕的一排（一個一個收）。"""
        key, text, style, fn = r["btns"][0]
        b = Btn(self.home, self.win, text, command=fn, kind=style)
        b.key = key
        b.grid(row=i, column=0, sticky="w", pady=(0, px(self.win, 14)))
        return {"btns": [b], "frame": b}

    def _week(self, i, r):
        """沒事的時候：這七天的長條（v0.72.0）。"""
        t, win = self.t, self.win
        side = t["side"]
        bars = WeekBars(self.home, win, side, used=paint.mix(side, t["side_fg"], 0.34), new=paint.mix(t["accent"], "#ffffff", 0.22),
                        ink=t["side_fg"], dim=t["side_sub"], legend="below", day=43, tall=64)
        bars.show(r["days"])
        bars.grid(row=i, column=0, sticky="w", pady=(px(win, 2), px(win, 16)))
        return {"frame": bars, "week": bars}

    def _section(self, i, r):
        t, win = self.t, self.win
        fr = tk.Frame(self.home, bg=t["side"])
        fr.grid(row=i, column=0, sticky="ew", pady=(px(win, 4), px(win, 8)), padx=(px(win, 4), 0))
        fr.columnconfigure(0, weight=1)
        if i:
            tk.Frame(fr, bg=t["side_line"], height=1).grid(row=0, column=0, sticky="ew", pady=(0, px(win, 12)))
        Para(fr, text=r["title"], font=self.f.bold, fg=t["side_fg"], bg=t["side"], anchor="w").grid(row=1, column=0, sticky="w")
        return {"frame": fr}

    def _line(self, i, r):
        """一行一個（只改規則、可以晚點收的）：圖示、名字、一顆小按鈕。"""
        t, win, p = self.t, self.win, {"btns": []}
        fr = p["frame"] = tk.Frame(self.home, bg=t["side"])
        fr.grid(row=i, column=0, sticky="ew", pady=(0, px(win, 8)), padx=(px(win, 4), 0))
        fr.columnconfigure(1, weight=1)
        p["badge"] = app_badge(fr, win, r["app"], size=self.BADGE)
        p["badge"].grid(row=0, column=0, padx=(0, px(win, 10)))
        name = Para(fr, text=r["title"], font=self.f.body, fg=t["side_fg"], bg=t["side"], anchor="w", justify="left", wraplength=px(win, self.WIDTH - 170))
        name.grid(row=0, column=1, sticky="w")
        if r.get("open"):
            name.configure(cursor="hand2")
            name.bind("<ButtonRelease-1>", lambda e, fn=r["open"]: fn())
        for j, (key, text, style, fn) in enumerate(r.get("btns", ())):
            b = Btn(fr, win, text, command=fn, kind=style)
            b.key = key
            b.grid(row=0, column=2 + j, sticky="e")
            p["btns"].append(b)
        p["title"] = name
        return p

    def button(self, aid, key):
        """測試、快捷鍵用：那個軟體那一格的某一顆按鈕。"""
        for s, p in zip(self.shape or [], self.parts.get("rows", [])):
            if s[1] == aid:
                for b in p.get("btns", ()):
                    if b.key == key:
                        return b
        return None


def today(now=None):
    """封面上會變的字：{"day": "26"}。"""
    return {"day": str(time.localtime(now).tm_mday)}
