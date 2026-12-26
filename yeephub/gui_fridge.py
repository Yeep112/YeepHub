"""首頁的另一種樣子「冰箱」（v0.69.0）：剖開的稀釋冷凍機，每個軟體一顆掛著的樣品，越新的越冷。收好、更新好就降到最底下。

排法和底圖在 fridgeplan（純計算）；點、選單、鍵盤、右邊那一塊全部沿用 Wall。底圖是 Canvas 的方塊加幾個圓角，不用存大圖，改大小很快。
只 import gui_base、gui_wall；每顆寫什麼、掛在哪一層由主視窗（WallMixin）決定。"""
from __future__ import annotations

import time
import tkinter as tk

from . import covers, fridgeplan, looks, paint
from .gui_base import *  # noqa: F401,F403
from .gui_preview import draw_live
from .gui_wall import *  # noqa: F401,F403
from .gui_wall import EDGE, Tile

__all__ = ["Fridge", "draw_fridge"]

RING = "#e0a53c"                     # 銅樣品座
COUNT, COUNT_SHORT = "{n}／{total} 個到底溫了", "{n}／{total} 個"


def draw_fridge(c, plan, painter_, tone, x=0, y=0, tag="back"):
    """把 fridgeplan.shapes 畫到 Canvas（首頁和「換樣子」的預覽圖共用）。"""
    for s in fridgeplan.shapes(plan, tone, covers.mix):
        if s[0] == "rect":
            _k, x0, y0, x1, y1, color = s
            c.create_rectangle(x + x0, y + y0, x + x1, y + y1, fill=color, outline="", tags=(tag,))
        else:
            _k, which, cx, cy, r, th, color = s
            c.create_image(x + cx, y + cy, image=painter_.ring(r, th, color, which), anchor="nw", tags=(tag,))


class Fridge(Wall):
    """和 Wall 一樣的用法（show、arrange、tiles、pick、see…），只是照狀態一層一層掛，不能拖。"""

    MOVES = False                    # 位置照狀態排：沒有「放到最大的那一格」「往前移」
    SLIDE_S = 1.1                    # 換了一層：花幾秒降下去

    def __init__(self, master, win):
        super().__init__(master, win)
        self._back = None
        self._slides = {}
        self._slide_job = None

    # ---- 排 ----
    def stages(self):
        """[(哪一層, [id…])]，照冰箱從上到下；一般使用者沒有「雲端在測」「只改規則」那兩層。"""
        keys = fridgeplan.OWNER if self.win.hub.show_owner else fridgeplan.USER
        by = {k: [] for k in keys}
        for aid in self.order:
            key = self.looks[aid].get("stage", "base")
            by[key if key in by else "cool"].append(aid)
        return [(k, by[k]) for k in keys]

    def arrange(self):
        self._job = None
        w, h = self.size()
        if w < 60 or not self.order:
            return
        k, e = self.win.ui_scale(), px(self.win, EDGE)
        name = self.font(px(self.win, 13))
        groups = self.stages()
        p = fridgeplan.plan(groups, w, h, k)
        long = [2 if any(name.measure(self.looks[a]["name"]) > p.size + 26 * k for a in ids) else 1 for _key, ids in groups]
        if 1 in long:                                    # 名字都一行放得下的那幾層矮一點：樣品可以大一點
            p = fridgeplan.plan(groups, w, h, k, long)
        lines = {s["key"]: s["lines"] for s in p.stages}
        for aid in [a for a in self.tiles if a not in self.looks or a not in self.order]:
            self._slides.pop(aid, None)
            self.canvas.delete(self.tiles.pop(aid).tag)
        self._size = (w, h)
        region = (0, 0, w + 2 * e, p.h + 2 * e)
        if region != self._planned:
            self._planned = region
            self.canvas.configure(scrollregion=region)
        self._draw_back(p, e)
        self.plan = p
        where = {a: key for key, ids in groups for a in ids}
        for aid in self.order:
            x, y, tw, th = p.cells[aid]
            tile, stage = self.tiles.get(aid), where[aid]
            was = None
            if tile is None:
                tile = self.tiles[aid] = Tile(aid)
            elif tile.drawn and tile.stage != stage:
                was = (tile.x, tile.y)                   # 換了一層：從原本的地方慢慢降（或升）過去
            place = (x + e, y + e, tw, th)
            if place != (tile.x, tile.y, tile.w, tile.h) or tile.stage != stage or tile.lines != lines[stage]:
                tile.x, tile.y, tile.w, tile.h = place
                tile.stage, tile.lines, tile.sig = stage, lines[stage], None
            self._draw(tile)
            if was is not None:
                self._slide(tile, was)
        if self.picked and self.picked not in self.tiles:
            self.picked = None
        self._outline()
        self._set_hover(self.hover if self.hover in self.tiles else None, force=True)

    def _draw_back(self, p, e):
        """底圖和左邊的溫度。跟上次一樣就不重畫。"""
        win, tone = self.win, next(iter(self.looks.values()))["page_tone"]
        total = len(self.order)
        key = (p.w, p.h, p.size, self.win.theme, total, tuple((s["key"], s["y"], s["x0"], s["n"]) for s in p.stages))
        if key == self._back:
            return
        self._back = key
        c, k = self.canvas, p.k
        c.delete("back")
        draw_fridge(c, p, win.paint, tone, e, e)
        r = px(win, 20)
        first, last = (tone(fridgeplan.STAGES[s["key"]][1]) for s in (p.stages[0], p.stages[-1]))
        page = self.t["wall"]
        for which, x, y, fill in (("nw", 0, 0, first), ("ne", p.w - r, 0, first), ("sw", 0, p.h - r, last), ("se", p.w - r, p.h - r, last)):
            c.create_image(e + x, e + y, image=win.paint.corner(r, which, fill, page), anchor="nw", tags=("back",))
        owner = win.hub.show_owner
        for s in p.stages:
            temp, color, mine, plain = fridgeplan.STAGES[s["key"]]
            ink = wall_ink(tone(color))
            words = mine if owner else plain
            x, y = e + s["text"], e + s["y"] + px(win, 8 if p.wide else fridgeplan.PLATE + 3)
            if p.wide:
                side = p.left >= fridgeplan.LABEL_W * k
                big, small = (self.font(px(win, n)) for n in ((30, 14) if side else (22, 12)))
                room = int(p.left) - px(win, 30 if side else 16)
                c.create_text(x, y, text=temp, font=big, fill=ink, anchor="nw", tags=("back",))
                y += big.metrics("linespace") - px(win, 2)
                for line in paint.break_text(small.measure, words, room).split("\n")[:2]:
                    c.create_text(x, y, text=line, font=small, fill=ink, anchor="nw", tags=("back",))
                    y += small.metrics("linespace")
                if s["key"] == "base" and s["n"] and y + small.metrics("linespace") < e + p.h:
                    c.create_text(x, y + px(win, 6 if side else 2), text=(COUNT if side else COUNT_SHORT).format(n=s["n"], total=total), font=self.font(px(win, 13 if side else 12), False),
                                  fill=covers.mix(ink, tone(color), 0.2), anchor="nw", tags=("back",))
            else:
                f = self.font(px(win, 14))
                words += f"　{s['n']}／{total}" if s["key"] == "base" and s["n"] else ""
                c.create_text(x, y, text=looks.clip_text(f, f"{temp}　{words}", 2 * (p.cx - s["text"])), font=f, fill=ink, anchor="nw", tags=("back",))
        c.tag_lower("back")

    # ---- 一顆 ----
    def _spot(self, tile):
        """圓角的樣品座在哪：(左, 上, 邊長)。"""
        s = self.plan.size
        return tile.x + (tile.w - s) // 2, tile.y + self.plan.hang, s

    def _draw(self, tile, now=False):
        look, p = self.looks[tile.aid], self.plan
        ready = now or tile.drawn and tile.sig is not None or self._on_screen(tile)
        sig = (tile.x, tile.y, tile.w, tile.h, p.size, look["sig"], tile.stage)
        if sig == tile.sig and tile.drawn:
            return
        c, tag, win, tone = self.canvas, tile.tag, self.win, look["tone"]
        c.delete(tag)
        tile.sig, tile.drawn, tile.rough = sig, ready, False
        band = look["page_tone"](fridgeplan.STAGES[tile.stage][1])
        ink = tile.ink = wall_ink(band)
        x, y, s = self._spot(tile)
        cx, b, r = tile.x + tile.w // 2, max(2, px(win, 4)), max(6, int(s * 0.24))
        tile.art, tile.label = 2 * p.hang + s, 0
        rod = max(2, px(win, 6))
        c.create_rectangle(cx - rod // 2, tile.y, cx - rod // 2 + rod, y + b, fill=look["page_tone"]("#8d98ad"), outline="", tags=(tag,))
        ring, old = tone(RING), tile.img
        if ready:
            tile.img, texts = self._puck(tile, look, s, b, r, ring)
            tile.strip = tone(look["cover"].strip)
            c.create_image(x, y, image=tile.img, anchor="nw", tags=(tag,))
            for item in texts:
                draw_live(c, x + b, y + b, item, look["live"], self.font(item[3]), tag)
        else:
            tile.img = None
            c.create_image(x, y, image=win.paint.glass(s, s, r, ring), anchor="nw", tags=(tag,))
            self._fill_soon()
        ty = y + s + px(win, 5)
        f, name = self._fit(look["name"], tile.w - 2, px(win, 13), px(win, 11), tile.lines)          # 一個英文字不拆成兩半：放不下就小一點
        for line in name:
            c.create_text(cx, ty, text=line, font=f, fill=ink, anchor="n", tags=(tag, tag + ":name"))
            ty += p.line
        if look["pct"] is not None:                                   # 正在下載、收更新：樣品座下緣一條線跟著長
            bar, w = max(3, px(win, 6)), s - 2 * r
            c.create_rectangle(x + r, y + s - b - bar, x + r + w, y + s - b, fill=paint.mix(ring, "#000000", 0.45), outline="", tags=(tag,))
            c.create_rectangle(x + r, y + s - b - bar, x + r + max(bar, int(w * look["pct"] / 100)), y + s - b, fill="#ffffff", outline="", tags=(tag,))
        del old

    def _puck(self, tile, look, s, b, r, ring):
        """一顆樣品：銅座（粗 b、圓角 r）裡面是那個軟體的封面，或使用者自己的圖片；圓角外面透明。"""
        key = (tile.aid, s, s, "puck", look["art"])
        hit = self._images.get(key)
        if hit is not None:
            self._images.move_to_end(key)
            return hit
        side, mask = s - 2 * b, paint.corner_mask(r)
        if look["picture"] is not None:
            hit = self._own_picture(look["picture"], s, side, b, r, ring, mask), []
        else:
            img, texts = covers.raster(look["cover"], side, side, 0, max(3, r - b), ring, look["tone"])
            edge = bytes(paint.rgb(ring)) + b"\xff"
            rows = []
            for y in range(s):
                line = bytearray(edge * s)
                if b <= y < s - b:
                    art = img.rows[y - b]
                    for ch in range(3):
                        line[4 * b + ch:4 * (s - b) + ch:4] = art[ch::3]
                j = y if y < r else s - 1 - y
                if j < r:
                    for i in range(r):
                        line[4 * i + 3] = line[4 * (s - 1 - i) + 3] = round(255 * mask[j][i])
                rows.append(bytes(line))
            hit = tk.PhotoImage(master=self.win.root, data=paint.alpha_png(s, s, rows), format="png"), texts
        self._keep(key, hit)
        return hit

    def _own_picture(self, pic, s, side, b, r, ring, mask):
        """使用者自己的圖片：Tk 只給得出整個像素的透明，圓角外面那幾格挖掉。"""
        inner = tk.PhotoImage(master=self.win.root, width=side, height=side)
        pic.paste(inner, 0, side, side)
        small = max(3, r - b)
        for which, x, y in (("nw", 0, 0), ("ne", side - small, 0), ("sw", 0, side - small), ("se", side - small, side - small)):
            inner.tk.call(inner, "copy", self.win.paint.corner_over(small, which, inner, x, y, ring), "-to", x, y)
        out = tk.PhotoImage(master=self.win.root, width=s, height=s)
        out.put(ring, to=(0, 0, s, s))
        out.tk.call(out, "copy", inner, "-to", b, b)
        for j in range(r):
            for i in range(r):
                if mask[j][i] < 0.5:
                    for x, y in ((i, j), (s - 1 - i, j), (i, s - 1 - j), (s - 1 - i, s - 1 - j)):
                        out.tk.call(out, "transparency", "set", x, y, True)
        return out

    def _play(self, tile):
        """一顆很小，GIF 不動（封面牆才動）。"""

    def _fill_tick(self):
        """要捲才看得到的那幾顆：一次補幾張。"""
        self._fill = None
        if self.win.resizing or self.win.hidden():
            self.win._later(300, self._fill_soon)
            return
        end, did = time.monotonic() + self.SLICE, False
        todo = sorted((t for t in self.tiles.values() if not t.drawn), key=lambda t: not self._on_screen(t))
        for tile in todo:
            tile.sig, did = None, True
            self._draw(tile, now=True)
            if time.monotonic() > end:
                break
        if any(not t.drawn for t in self.tiles.values()):
            self._fill_soon()
        if did:
            self._outline()
            self._set_hover(self.hover, force=True)

    # ---- 換了一層：慢慢降下去 ----
    def _slide(self, tile, was):
        dx, dy = was[0] - tile.x, was[1] - tile.y
        if not (dx or dy) or not self.win.motion_ok() or self.win.hidden():
            return
        self.canvas.move(tile.tag, dx, dy)
        self.canvas.tag_raise(tile.tag)
        self._slides[tile.aid] = [tile, tile.sig, time.monotonic(), dx, dy, dx, dy]      # …, 從哪裡來, 現在還差多少
        if self._slide_job is None:
            self._slide_job = True
            self.win._later(16, self._slide_tick)

    def _slide_tick(self):
        self._slide_job = None
        now = time.monotonic()
        for aid, it in list(self._slides.items()):
            tile, sig, t0, dx, dy, atx, aty = it
            if self.tiles.get(aid) is not tile or tile.sig != sig:             # 中間重畫過：已經在對的地方了
                del self._slides[aid]
                continue
            u = min(1.0, (now - t0) / self.SLIDE_S)
            left = 1 - (4 * u ** 3 if u < 0.5 else 1 - (2 - 2 * u) ** 3 / 2)     # 先慢、中間快、再慢
            nx, ny = round(dx * left), round(dy * left)
            self.canvas.move(tile.tag, nx - atx, ny - aty)
            it[5], it[6] = nx, ny
            if u >= 1.0:
                del self._slides[aid]
        if self._slides:
            self._slide_job = True
            self.win._later(16, self._slide_tick)

    def _sweep_box(self, tile):
        x, y, s = self._spot(tile)
        b, r, bar = max(2, px(self.win, 4)), max(6, int(s * 0.24)), max(3, px(self.win, 4))
        return x + r, y + s - b - bar, s - 2 * r, bar

    # ---- 滑鼠 ----
    def _more_box(self, tile):
        x, y, s = self._spot(tile)
        d = px(self.win, 28)
        return x + s - int(d * 0.55), y - int(d * 0.4), d              # 一半在樣品外面：很小的樣品，中間也還按得到「開啟」

    def _on_drag(self, e):
        """位置是照狀態排的：不能拖。"""

    def show_empty(self, title, sub, btns):
        self.canvas.delete("back")
        self._back = None
        super().show_empty(title, sub, btns)
