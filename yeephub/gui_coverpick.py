"""「換封面」小視窗（v0.71.0）：圖樣 × 顏色，上面馬上看到首頁會是什麼樣子；也可以用自己的圖片。

每個軟體都能換，以後新加的也是。只存在這台電腦（ui.cover_picks，設定備份會帶走）；圖都是自己畫的（covers.py）。
只 import gui_base、gui_preview、gui_dialogs 這幾層。"""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

from . import covers
from .gui_base import *  # noqa: F401,F403
from .gui_preview import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403
from .gui_dialogs import _Dialog

__all__ = ["CoverDialog", "COVER_COLORS", "PATTERN_NAMES"]

PATTERN_NAMES = {"waves": "海浪", "rings": "圓環", "bars": "長條", "quilt": "拼布", "peaks": "山", "dots": "圓點", "rays": "日出",
                 "cubes": "方塊", "ribbons": "彩帶", "orbit": "軌道"}
COVER_COLORS = (("#4f6bed", "藍紫"), ("#2f8fd8", "天空藍"), ("#14a098", "湖綠"), ("#2f9e5b", "草綠"), ("#86a82c", "嫩綠"), ("#f2b32a", "黃"),
                ("#f0803c", "橘"), ("#de4b3f", "紅"), ("#d84a80", "桃紅"), ("#9450cc", "紫"), ("#64748b", "灰藍"), ("#8a6a4f", "咖啡"))


class CoverDialog(_Dialog):
    """選一種圖樣、一個顏色。第一格是「原本的」：那個軟體自己的封面。"""

    ART_H, STRIP = 164, 50

    def __init__(self, win, card):
        self.card, self.aid = card, card.app["id"]
        app = win.hub.app(self.aid)
        self.base = {k: v for k, v in app.items() if k != "cover_pick"}          # 沒有自己選過的樣子
        pick = app.get("cover_pick")
        self.color0 = app.get("color") or win.t["accent"]
        self.pattern, self.color = pick if pick else (None, self.color0)
        super().__init__(win, "換封面", "600x660", attr="cover_dlg")
        t, f = self.t, self.f
        self.hero("", f"{app['name']} 的封面")
        self.sub.configure(text="點圖樣、點顏色，上面就是首頁會看到的樣子。換了隨時可以換回來。")
        fr = tk.Frame(self.inner, bg=t["surface"])
        fr.grid(row=0, column=0, sticky="ew", padx=6, pady=(4, 0))
        self.view = tk.Canvas(fr, bg=t["surface"], highlightthickness=0, bd=0, height=px(win, self.ART_H))
        self.view.wrap = False
        self.view.pack(fill="x")
        self.view.bind("<Configure>", lambda e: self.draw())
        self.name = app["name"]
        self._head(1, "圖樣")
        self.tiles = {}
        fl = Flow(self.inner, t["surface"], hgap=px(win, 8), vgap=px(win, 8), share=True)
        fl.grid(row=2, column=0, sticky="ew", padx=6)
        self.flow = fl
        for key in (None,) + covers.PATTERNS:
            cell = tk.Frame(fl, bg=t["surface"], cursor="hand2", takefocus=1, highlightthickness=0)
            pic = tk.Label(cell, bg=t["surface"], bd=0, padx=0, pady=0)
            pic.wrap = False
            pic.grid(row=0, column=0)
            lbl = tk.Label(cell, text="原本的" if key is None else PATTERN_NAMES[key], font=f.small, bg=t["surface"], bd=0, padx=0, pady=1)
            lbl.wrap = False
            lbl.grid(row=1, column=0)
            for w in (cell, pic, lbl):
                w.bind("<ButtonRelease-1>", lambda e, k=key: self.pick_pattern(k))
            for seq in ("<Return>", "<space>"):
                cell.bind(seq, lambda e, k=key: self.pick_pattern(k))
            cell.bind("<FocusIn>", lambda e: self.draw_tiles())
            cell.bind("<FocusOut>", lambda e: self.draw_tiles())
            self.tiles[key] = fl.add(cell)
            cell.pic, cell.lbl = pic, lbl
        self._head(3, "顏色")
        fl = Flow(self.inner, t["surface"], hgap=px(win, 8), vgap=px(win, 8), share=True)
        fl.grid(row=4, column=0, sticky="ew", padx=6, pady=(0, 8))
        self.dots = {}
        for color, name in ((self.color0, "這個軟體的顏色"),) + tuple(c for c in COVER_COLORS if c[0] != str(self.color0).lower()):
            dot = tk.Label(fl, bg=t["surface"], bd=0, padx=0, pady=0, cursor="hand2", takefocus=1, highlightthickness=0)
            dot.wrap = False
            dot.bind("<Enter>", lambda e, w=dot, n=name: win.show_tip(w, n))
            dot.bind("<Leave>", lambda e, w=dot: win.hide_tip(w))
            for seq in ("<ButtonRelease-1>", "<Return>", "<space>"):
                dot.bind(seq, lambda e, c=color: self.pick_color(c))
            dot.bind("<FocusIn>", lambda e: self.draw_dots())
            dot.bind("<FocusOut>", lambda e: self.draw_dots())
            self.dots[color] = fl.add(dot)
        self.use_btn = self.foot.add(Btn(self.foot, win, "用這張", command=self.use, kind="primary"))
        self.foot.add(Btn(self.foot, win, "用自己的圖片…", command=self.own))
        self.foot.add(Btn(self.foot, win, "取消", command=self.close, kind="ghost"))
        self.draw_all()

    def _head(self, r, text):
        Para(self.inner, text=text, font=self.f.h3, fg=self.t["text"], bg=self.t["surface"], anchor="w").grid(
            row=r, column=0, sticky="ew", padx=6, pady=(px(self.win, 14), px(self.win, 6)))

    # ---- 現在選的 ----
    def app_now(self):
        return dict(self.base, cover_pick=(self.pattern, self.color)) if self.pattern else self.base

    def pick_pattern(self, key):
        self.pattern = key
        self.draw_all()
        return "break"

    def pick_color(self, color):
        """先點顏色也可以：原本的封面顏色是固定的，就換成照它挑好的圖樣。"""
        self.color = color
        if self.pattern is None:
            self.pattern = covers.pattern_of(self.base)
        self.draw_all()
        return "break"

    # ---- 畫 ----
    def draw_all(self):
        self.draw()
        self.draw_tiles()
        self.draw_dots()

    def draw(self):
        """大的那張：名字那一條和首頁一樣。"""
        win, c = self.win, self.view
        w, h, strip = c.winfo_width(), px(win, self.ART_H), px(win, self.STRIP)
        if w <= 8:
            return
        tone, _key = win._tone()
        cover = covers.cover_for(self.app_now(), win.t["accent"])
        got, texts = covers.raster(cover, w, h, label=strip, radius=px(win, 18), page=self.t["surface"], tone=tone)
        self.photo = tk.PhotoImage(master=c, data=got.ppm(), format="PPM")
        c.delete("all")
        c.create_image(0, 0, image=self.photo, anchor="nw")
        for item in texts:
            draw_live(c, 0, 0, item, win.today_words(), tkfont.Font(c, family=win.f.family, size=-max(8, int(item[3])), weight="bold"))
        c.create_text(px(win, 18), h - strip // 2, text=self.name, anchor="w", font=win.f.h1, fill=covers.ink(tone(cover.strip)))

    def _ring(self, w, on):
        return self.t["accent"] if on else self.t["muted"] if self.top.focus_get() is w else None

    def draw_tiles(self):
        """每一種圖樣小小一張，用現在選的顏色；選中的外面一圈。"""
        win, t = self.win, self.t
        w, h, b, r = px(win, 82), px(win, 58), px(win, 3), px(win, 12)
        tone, _key = win._tone()
        for key, cell in self.tiles.items():
            app = self.base if key is None else dict(self.base, cover_pick=(key, self.color))
            cover = covers.cover_for(app, t["accent"])
            on = key == self.pattern
            ring = self._ring(cell, on)
            sig = (cover.key, ring, win.theme)
            if getattr(cell, "sig", None) != sig:
                cell.sig = sig
                img = covers.raster(cover, w - 4 * b, h - 4 * b, radius=r - 2 * b, page=t["surface"], tone=tone)[0]
                out = tk.PhotoImage(master=cell, width=w, height=h)
                out.put(t["surface"], to=(0, 0, w, h))
                if ring:
                    out.tk.call(out, "copy", painter(win).outline(w, h, r, b, ring))
                art = tk.PhotoImage(master=cell, data=img.ppm(), format="PPM")
                out.tk.call(out, "copy", art, "-to", 2 * b, 2 * b)
                cell.pic.configure(image=out)
                cell.pic.image = out
            cell.lbl.configure(fg=t["accent"] if on else t["sub"], font=win.f.bold if on else win.f.small)
        self.flow.queue_reflow()

    def draw_dots(self):
        win, t = self.win, self.t
        d, b = px(win, 36), px(win, 3)
        for color, dot in self.dots.items():
            ring = self._ring(dot, self.pattern is not None and color.lower() == self.color.lower())
            sig = (ring, win.theme)
            if getattr(dot, "sig", None) == sig:
                continue
            dot.sig = sig
            out = tk.PhotoImage(master=dot, width=d, height=d)
            out.put(t["surface"], to=(0, 0, d, d))
            if ring:
                out.tk.call(out, "copy", painter(win).outline(d, d, d / 2, b, ring))
            out.tk.call(out, "copy", painter(win).glass(d - 4 * b, d - 4 * b, d // 2 - 2 * b, color), "-to", 2 * b, 2 * b)
            dot.configure(image=out)
            dot.image = out

    # ---- 用 ----
    def use(self):
        win, aid = self.win, self.aid
        win.hub.set_cover(aid, self.pattern, self.color if self.pattern else None)
        if (win.hub.ui_get("card_pics") or {}).get(aid):                 # 本來用自己的圖片：換成這張
            win.set_card_picture(aid, None)
        self.close()
        win.cover_changed(aid)

    def own(self):
        """自己的圖片（GIF 滑過去會動）：沿用卡片本來就有的「換卡片圖片」。"""
        self.close()
        self.win.cards.get(self.aid, self.card).on_choose_picture()             # 開著的時候換了排法：卡片是新的
