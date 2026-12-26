"""收更新的進度視窗（v0.68.0）：先講還要多久、現在在做什麼；一大串紀錄收起來，要看再打開。跑完換成結果和下一步。

只 import gui_base、gui_preview、gui_dialogs；要用主視窗的東西一律走傳進來的 `win`。對外還是用 `yeephub.gui`。"""
from __future__ import annotations

import re
import time
import tkinter as tk

from . import covers, estimate
from .gui_base import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403

__all__ = ["ReceiveProgress"]


def countdown(expected, elapsed):
    """還要多久 → (大數字, 一句話)：("4", "分鐘後好")、("", "快好了")、("", "比平常久一點")；不知道要多久 → ("", "正在收")。"""
    if not expected or elapsed is None:
        return "", "正在收"
    left = expected - elapsed
    if left <= -max(60, expected * 0.2):
        return "", "比平常久一點，還在跑"
    if left < 45:
        return "", "快好了"
    return str(max(1, int(round(left / 60)))), "分鐘後好"


class ReceiveProgress(LogDialog):
    """背景收更新：上面是那個軟體的封面，下面「4 分鐘後好」、在做什麼、第幾步。"""

    WIDTH, ART, MORE = 540, 150, 330
    GEO = "progress"
    face = None

    def __init__(self, win, app, info):
        super().__init__(win, app, info, kind="receive", live=True)
        t, f, top = self.t, self.f, self.top = win.t, win.f, self.top
        self.opened = False
        self._art_w = 0
        for w in (self.hd, self.head_lbl, self.box, self.tools, self.note):
            w.grid_remove()
        face = self.face = tk.Frame(top, bg=t["surface"])
        face.grid(row=0, column=0, sticky="ew")
        face.columnconfigure(0, weight=1)
        self.art = tk.Label(face, bg=t["surface"], bd=0, padx=0, pady=0, anchor="nw")
        self.art.wrap = False
        self.art.grid(row=0, column=0, sticky="ew")
        self.what = Para(face, text="", font=f.bold, fg=t["sub"], bg=t["surface"], anchor="w", bd=0, padx=0)
        self.what.grid(row=1, column=0, sticky="ew", padx=24, pady=(px(win, 16), 0))
        line = tk.Frame(face, bg=t["surface"])
        line.grid(row=2, column=0, sticky="ew", padx=24, pady=(px(win, 2), 0))
        line.columnconfigure(1, weight=1)
        self.num = tk.Label(line, font=f.big, fg=t["text"], bg=t["surface"], bd=0, padx=0, pady=0)
        self.num.wrap = False
        self.words = Para(line, font=f.h1, fg=t["text"], bg=t["surface"], anchor="w", justify="left", bd=0, padx=0, wraplength=380)
        self.words.grid(row=0, column=1, sticky="ew")
        self.cover = covers.cover_for(app)
        self.bar = ThinBar(face, win, self.cover.strip, t["border"], t["surface"])                # 和封面同一個顏色
        self.bar.grid(row=3, column=0, sticky="ew", padx=24, pady=(px(win, 10), 0))
        self.step = Para(face, text="", font=f.h3, fg=t["text"], bg=t["surface"], anchor="w", justify="left", bd=0, padx=0, wraplength=480)
        self.step.grid(row=4, column=0, sticky="ew", padx=24, pady=(px(win, 14), 0))
        self.small = Para(face, text="", font=f.body, fg=t["sub"], bg=t["surface"], anchor="w", justify="left", bd=0, padx=0, wraplength=480)
        self.small.grid(row=5, column=0, sticky="ew", padx=24, pady=(px(win, 3), 0))
        self.btns = Flow(face, t["surface"])
        self.btns.grid(row=6, column=0, sticky="ew", padx=24, pady=px(win, 18))
        self.main_btn = self.btns.add(Btn(self.btns, win, "縮到背景，好了再叫我", command=self.to_background, kind="primary"))
        self.copy_btn = Btn(self.btns, win, "複製給 Claude", command=self.copy_for_claude)
        self.more_btn = self.btns.add(Btn(self.btns, win, "看細節", command=self.flip, kind="ghost"))
        top.minsize(px(win, 380), px(win, 300))
        top.bind("<Configure>", self._on_size, add="+")
        self.sync()
        center_on(win, top, f"{self.WIDTH}x{self._height() / win.ui_scale():.0f}")

    # ---- 大小、封面 ----
    def _height(self):
        self.top.update_idletasks()
        return self.face.winfo_reqheight() + (px(self.win, self.MORE) if self.opened else 0) + (0 if self.art.cget("image") else px(self.win, self.ART))

    def _on_size(self, e):
        if e.widget is not self.top or e.width == self._art_w or e.width < 80:
            return
        self._art_w = e.width
        for w in (self.what, self.step, self.small):
            w.configure(wraplength=e.width - 52)
        self.words.configure(wraplength=max(140, e.width - 52 - (self.num.winfo_reqwidth() + 14 if self.num.cget("text") else 0)))
        self._draw_art(e.width)

    def _draw_art(self, w):
        """上面那張封面：和首頁同一張（covers.py 畫的）；視窗變寬就重畫，一張不到 20 毫秒。"""
        try:
            got, _texts = covers.raster(self.cover, w, px(self.win, self.ART), page=self.t["surface"])
            img = tk.PhotoImage(master=self.top, data=got.ppm(), format="PPM")
        except (tk.TclError, ValueError):
            return
        self.art.configure(image=img)
        self.art.image = img

    def flip(self):
        """看細節：收更新程式印的字、找字、複製。視窗跟著變高、變矮。"""
        self.opened = not self.opened
        for w in (self.box, self.tools, self.note):
            w.grid() if self.opened else w.grid_remove()
        self.more_btn.configure(text="收起細節" if self.opened else "看細節")
        self.btns.reflow()
        self._refit()

    def _refit(self):
        """裡面變多、變少：視窗跟著變高、變矮（寬度、位置不動，放得進螢幕）。"""
        try:
            w, _h, x, y = parse_geometry(self.top.geometry()) or (px(self.win, self.WIDTH), 0, 60, 60)
            h = min(self._height(), self.top.winfo_screenheight() - 90)
            self.top.geometry(f"{w}x{h}+{x}+{max(0, min(y, self.top.winfo_screenheight() - h - 60))}")
            if self.opened:
                self.txt.see("end")
        except tk.TclError:
            pass

    # ---- 現在到哪 ----
    def card(self):
        return self.win.cards.get(self.app["id"])

    def sync(self):
        """照卡片記著的進度換字：還要多久、第幾步、在做什麼；跑完換成結果。"""
        card, aid, t = self.card(), self.app["id"], self.t
        if card is None:
            return
        pend = (card.v or {}).get("pending") or {}
        if card.busy:
            ver = pend.get("version") or "?"
            number, words = countdown(card.receive_expected(), time.time() - card.recv_t0 if card.recv_t0 else None)
            doing = re.sub(r"^\s*\d+\s*[/／]\s*\d+\s*", "", card.recv_line or "").strip().rstrip("….")
            step = card.recv_step()
            self._say(f"正在收 {self.app['name']} v{ver}", number, words, "text", doing or "先確認雲端測試、抓新的版本",
                      (f"第 {step[0]}／{step[1]} 步。" if step else "") + "這段時間可以照常用電腦，關掉這個視窗也會繼續收。", card.recv_pct() or 3)
            return
        done = getattr(self.win, "recv_done", {}).get(aid)
        last = self.win.hub.last_receive(aid) or {}
        if done or last.get("done"):
            secs = (done or last).get("secs")
            self._say(f"{self.app['name']} v{(done or last).get('version') or '?'}", "", "收好了", "good", "已經發佈",
                      (f"花了 {estimate.fmt_seconds(secs)}。" if secs else "") + "大家下次打開就會看到這一版。", 100)
        else:
            why = last.get("why") or {}
            self._say(f"{self.app['name']} v{last.get('version') or pend.get('version') or '?'}", "", "沒有發佈", "bad", why.get("title") or "原因在細節的最後幾行",
                      why.get("next") or "", None)
            if self.copy_btn not in self.btns.items:                  # 貼給那個軟體的對話最快
                self.btns.items.insert(0, self.copy_btn)
        if self.main_btn.command != self.close:
            self.main_btn.configure(text="關閉")
            self.main_btn.command = self.close
            self.btns.reflow()
            self._refit()

    def _say(self, what, number, words, tone, step, small, pct):
        t = self.t
        for w, text in ((self.what, what), (self.num, number), (self.words, words), (self.step, step), (self.small, small)):
            if w.cget("text") != text:
                w.configure(text=text)
        self.words.configure(fg=t[tone])
        self.num.grid(row=0, column=0, padx=(0, px(self.win, 12))) if number else self.num.grid_remove()
        self.bar.set(pct) if pct is not None else self.bar.grid_remove()

    def _live_tick(self):
        super()._live_tick()
        if self.face is not None:
            try:
                self.sync()
            except tk.TclError:
                pass

    def to_background(self):
        """關掉這個視窗；收完一定跳通知（就算 Yeep Hub 開著）。"""
        card = self.card()
        if card is not None and card.busy:
            self.win.call_me.add(self.app["id"])
        self.close()
