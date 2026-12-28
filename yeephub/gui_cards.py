"""Yeep Hub 的卡片（Card）：一個軟體一張。

v0.33.0 從 gui.py 拆出來。只 import gui_base、gui_dialogs；要用主視窗的東西一律走 `self.win`，不能 import gui。
對外還是用 `yeephub.gui`。"""
from __future__ import annotations

import os
import re
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk
from . import ROOT, __version__, config, estimate, localapps, procs, sources, textfix
from . import jumplist, looks, media, paint, shortcuts
from .gui_base import *  # noqa: F401,F403
from .gui_preview import CoverArt
from .gui_dialogs import *  # noqa: F401,F403
from .gui_progress import *  # noqa: F401,F403

__all__ = [
    "Card",
    "ci_short",
    "seen_at",
]


# ---------------------------------------------------------------------------
# 一個軟體的卡片
# ---------------------------------------------------------------------------
def ci_short(text, full=False):
    """「還在跑：Mac、Windows · Python 3.9（…）、…」→「還在跑（剩 4 項）」（v0.56.0）：一長串名字會把卡片撐成三行，
    每跑完一台又縮一行，整頁跟著跳。按「重點」展開時才列全部（full）。兩台以內的短名字照舊。"""
    text = str(text or "")
    m = re.match(r"(還在跑|沒有通過)：(.+)$", text)
    if full or not m or len(text) <= 24:
        return text
    n, depth = 1, 0
    for ch in m.group(2):                 # 名字裡的括號也有「、」：不算
        depth += (ch in "（(") - (ch in "）)")
        n += ch == "、" and depth <= 0
    return f"{m.group(1)}（{'剩 ' if m.group(1) == '還在跑' else ''}{n} 項）"


def seen_at(at, now=None):
    """這次檢查讀不到、畫面上是上次看到的（v0.90.2）→「19:13 看的，剛才讀不到 GitHub」；不是今天看的加日期。"""
    then = time.localtime(float(at))
    same = then[:3] == time.localtime(now or time.time())[:3]
    return time.strftime("%H:%M" if same else "%m/%d %H:%M", then) + " 看的，剛才讀不到 GitHub"


class Card(RoundFrame):
    # 畫內容的時候才有的：還沒輪到畫的卡片（unfilled）也會被問到，先有空的（v0.86.0）
    receive_btn = cancel_btn = new_btn = later_btn = None
    _pend_text = ""

    def __init__(self, master, win, app):
        self.win, self.app, self.t, self.f = win, app, win.t, win.f
        self.beside = win.wall is not None          # 首頁是封面牆、冰箱：這張卡片是右邊的「詳細」（v0.70.0：上面放封面、名字大一點、不重複寫）
        self._shot = None                  # 上緣現在放的圖（圓角要照它的像素畫）
        self._top_fill = None              # 沒有截圖時上緣的顏色
        super().__init__(master, win, r=14, fill=self.t["surface"], border=self.t["border"],
                         outer=self.t["side"] if self.beside else self.t["bg"])        # 封面牆：放在右邊深色那一塊裡
        self.busy = False
        self.notes_open = False
        self.owner_notes_open = False   # 待收那一版的重點（worklog）展開了嗎
        self.tile_open = False          # 精簡排法：這一格點開看詳細了嗎（v0.61.0）
        self.cancel = None
        self.stage = None
        self.stage_pct, self.stage_text = 0, ""
        self.v = None
        self.fail = None           # 一開就結束：{"code", "log", "tail"}
        self.open_btn = self.lead_btn = self.more_btn = None
        self.prog = self.prog_lbl = None
        self._width = 0
        self._band_key, self._band_w = None, 0
        self._fit_job = None
        self._fit_used = None      # (欄寬, 上次照多寬換行)
        self._top_key = None       # 上緣的圖是照什麼做的；一樣就不重做（v0.50.0）
        self._anim = None          # 卡片圖片是會動的 GIF 時
        self.opening = False       # 按了「開啟」、視窗還沒出現的那幾秒（v0.53.0）
        self.activity = None       # 正在做什麼（動態島顯示用）：打開中、收更新中…
        self.columnconfigure(0, weight=1)
        S = self.t["surface"]
        # 上緣：截圖或自己的圖片（從左上角裁成一樣高，v0.50.0），下緣一條軟體的顏色（下載、安裝時是進度條）
        self.top = tk.Frame(self, bg=S, height=BAND)
        self.top.grid(row=0, column=0, sticky="ew")
        self.top.grid_propagate(False)
        # 截圖（精簡排法時藏起來；沒有截圖就用它的顏色畫一塊）
        self.shot_path = asset(app.get("screenshot"))
        self.thumb = tk.Label(self.top, bg=self.t["surface2"], bd=0, padx=0, pady=0, cursor="hand2")
        self.thumb.wrap = False
        self.thumb.bind("<Double-Button-1>", lambda e: self.on_open())
        self.art = CoverArt(self.top, win, S) if self.beside else None
        self.band = tk.Canvas(self, height=BAND, highlightthickness=0, bd=0, bg=S)
        self.band.place(in_=self.top, relx=0, rely=1.0, anchor="sw", relwidth=1.0, height=BAND)
        self.band.bind("<Configure>", lambda e: self.draw_band())
        # 標題列
        head = tk.Frame(self, bg=S)
        head.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(PAD - 4, 0))
        head.columnconfigure(1, weight=1)
        self.head = head
        icon = win.img.fit(icon_of(app), 36)
        if icon is not None:
            self.icon_lbl = tk.Label(head, bg=S, bd=0, image=icon)
        else:                      # 沒有圖示：名字第一個字＋它的顏色的圓角方塊（v0.15.0）
            self.icon_lbl = letter_icon(head, app["name"], app.get("color") or self.t["accent"],
                                        int(36 * win.ui_scale()), S)
        self.icon_lbl.wrap = False
        if not self.beside:
            self.icon_lbl.grid(row=0, column=0, sticky="w", padx=(0, 10))
        # 狀態點（v0.32.0）：圖示右下角。綠＝最新、藍＝有新版、紫＝可以收、橘＝要修（v0.50.0：畫進圖示裡）
        self.icon_img = icon
        self.dot_state = self.dot_color = None
        title = app["name"] + ("（本身）" if app.get("role") == "hub" else "")
        self.title_lbl = Para(head, text=title, font=self.f.h1 if self.beside else self.f.h2, bg=S, fg=self.t["text"], anchor="w",
                                  justify="left")
        self.title_lbl.grid(row=0, column=1, sticky="w")
        for w in () if self.beside else (head, self.title_lbl, self.icon_lbl):          # 按住名字拖到別張卡片上：換位置（v0.8.0）
            w.bind("<ButtonPress-1>", lambda e: win.drag_start(self, e), add="+")
            w.bind("<B1-Motion>", win.drag_move, add="+")
            w.bind("<ButtonRelease-1>", win.drag_end, add="+")
        if not self.beside:
            self.title_lbl.configure(cursor="fleur")
        self.pin_btn = Btn(head, win, "☆", command=self.on_pin, kind="ghost", font=self.f.h3,
                           tip="釘選：放到最上面那一排")
        self.pin_btn.configure(padx=px(win, 6), pady=px(win, 3))
        self.pin_btn.grid(row=0, column=3, sticky="e")
        self.side = tk.Frame(head, bg=S)         # 列表排法：主要按鈕放在名字右邊（v0.15.0）
        self.side.grid(row=0, column=4, sticky="e")
        self.chips = Flow(head, S, hgap=5, vgap=4)
        self.chips.grid(row=1, column=0, columnspan=5, sticky="ew", pady=(8, 0))      # 整張卡片寬（v0.50.0）：少換行
        self.tag_lbl = Para(self, text=localapps.one_line(app), font=self.f.body, bg=S, fg=self.t["sub"],
                            anchor="nw", justify="left")
        self.tag_lbl.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(8, 0))
        if app.get("plain") and app.get("tagline"):          # 內行人要看的那句（支援哪些儀器、檔案）：滑鼠停著時說
            # 停半秒才出現、放在這行字上面（v0.61.0）：以前滑鼠一經過就跳出來，剛好蓋住下面的「開啟」「更多」
            self.tag_lbl.bind("<Enter>", lambda e: win.show_tip(self.tag_lbl, app["tagline"], delay=self.TIP_WAIT_MS, above=True))
            self.tag_lbl.bind("<Leave>", lambda e: win.hide_tip(self.tag_lbl))
        # 按鈕固定在說明的正下方（v0.50.0）：「開啟」是這個軟體最重要的動作，每張卡片都在同一個位置，不用捲到底找
        self.actions = Flow(self, S, hgap=8, vgap=8)
        self.actions.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(12, 0))
        self.msg = Para(self, text="", font=self.f.small, bg=S, fg=self.t["muted"], anchor="w", justify="left")
        self.msg.grid(row=4, column=0, sticky="ew", padx=PAD, pady=(8, 0))
        self.body = tk.Frame(self, bg=S)
        self.body.grid(row=5, column=0, sticky="ew", padx=PAD, pady=(8, 0))
        self.body.columnconfigure(0, weight=1)
        extra = self.extra_text(False)
        self.extra_lbl = Para(self, text=extra, font=self.f.small, bg=S, fg=self.t["muted"],
                              anchor="w", justify="left")
        if extra:
            self.extra_lbl.grid(row=6, column=0, sticky="ew", padx=PAD, pady=(6, 0))
        # 同一列的卡片一樣高：多出來的空間放在最下面（v0.15.0）
        tk.Frame(self, bg=S, height=PAD - 2, width=1).grid(row=7, column=0)
        self.rowconfigure(7, weight=1)
        self.recv_line, self.bg_receiving, self.update_btn = "", False, None
        self._pend_lines = 1
        self.recv_note = ""        # 收更新時寫在「待收」那一行的字（v0.57.0）：不另外多一行
        self.pend_lbl = None
        self._fade_job = None
        self.bind("<Configure>", self._on_resize)
        for w in (self, self.chips, self.actions):          # 精簡排法：點空白的地方也能展開、收起（名字那一列留給拖曳）
            w.bind("<ButtonRelease-1>", self._tile_click, add="+")
        self.bind("<Enter>", lambda e: self.configure(highlightbackground=self.t["accent"]))
        self.bind("<Leave>", lambda e: self.configure(highlightbackground=self.edge()))
        self.take_over(win.old_card(app["id"]))

    # 換外觀、換首頁、換分組時卡片整張是新的：這些跟著過去
    CARRY = ("busy", "cancel", "stage", "stage_pct", "stage_text", "activity", "opening", "fail", "fail_ver",
             "bg_receiving", "recv_line", "recv_note", "recv_t0", "_step", "notes_open", "owner_notes_open")

    def take_over(self, old):
        """接著寫舊的那張寫到一半的事（v0.86.0）：正在收、正在裝、正在打開、剛剛那句話。
        以前新的這張不知道自己正在忙：進度不見、按鈕可以再按一次，「一個一個收」收完這個就停在那裡，沒有下一個、也沒有總結。"""
        if old is None or old is self:
            return
        for k in self.CARRY:
            setattr(self, k, getattr(old, k))
        text, bad = old.said
        if text:
            self.said = (text, bad)
            self.msg.configure(text=text, fg=self.t["bad"] if bad else self.t["muted"])
            self.show_msg()
            self._msg_job = self.after(self.MSG_SETTLE_MS, self.settle_msg)

    def extra_text(self, installed):
        """卡片最下面的小字：免責聲明一直都在；「需要先裝什麼」裝好之後就不用再看（v0.52.0）。"""
        app = self.app
        return "\n".join(x for x in ("需要：" + app["requires"] if app.get("requires") and not installed else "",
                                     app.get("disclaimer") or "") if x)

    def paint_corners(self):
        """上面兩個角蓋在截圖上：照截圖的像素畫（v0.50.0）。"""
        over = self._shot is not None or self._top_fill is not None
        super().paint_corners(("sw", "se") if over else None)
        if not over:
            return
        p = painter(self.win)
        for which in ("nw", "ne"):
            if self._shot is not None:
                w, want = self.winfo_width(), self._shot.width()
                if abs(w - want) > self.FIT_SLACK:              # 還沒排到位：用等一下的寬度，不用先算一次暫時的
                    w = want
                img = p.corner_over(self._r, which, self._shot, -1 if which == "nw" else w - self._r - 1, -1,
                                    self._outer, self._border)
            else:
                img = p.corner(self._r, which, self._top_fill, self._outer, self._border)
            c = self._corners[which]
            if getattr(c, "image", None) is not img:
                c.configure(image=img)
                c.image = img
            c.lift()

    TIP_WAIT_MS = 500

    # ---- 尺寸 ----
    FIT_SLACK = 24           # 真的寬度和欄寬差這麼多以內＝已經排到位（左右留白每一欄差幾個像素）

    _height = 0

    def _on_resize(self, e):
        if e.height != self._height:           # 按鈕後來才換行之類的，高度晚一點才變（v0.57.0）：同一列要不要拉齊再看一次
            self._height = e.height
            if not self.win.defer("even_rows", self.win.queue_even_rows):
                self.win.queue_even_rows()
        if abs(e.width - self._width) > 2:
            self._width = e.width
            used, want = self._fit_used, self.win.card_width()
            # 已經照這個欄寬算過（v0.48.0）：Tk 會分好幾步把卡片改到最後的寬度，中間不用每步重算。
            # 差很多的一定是暫時的（卡片的寬度是欄寬決定的）：跟著它重算的話，字變窄 → 卡片跟著變窄 → 再重算…一張要算十次（v0.50.0）
            if used and used[0] == want:
                self.paint_corners()       # 右上角蓋在截圖上：對到的像素跟著寬度走
                if used[1] > e.width >= want - self.FIT_SLACK and not self._recheck:
                    self._recheck = True   # 比算的窄一點：多半是還沒排完（v0.52.0）；停下來還是這樣才重算
                    self.win._later(120, self._fit_if_narrow)
                return
            self.queue_fit()

    _recheck = False

    def _fit_if_narrow(self):
        self._recheck = False
        try:
            if self.winfo_exists() and self._fit_used and 1 < self.winfo_width() < self._fit_used[1] - 2:
                self.queue_fit()
        except tk.TclError:
            pass

    def queue_fit(self):
        if self.win.defer(("fit", id(self)), self.queue_fit):   # 拖曳改大小中：停下來再換行、換截圖（v0.10.0）
            return
        if self._fit_job is None:
            self._fit_job = self.after_idle(self.fit)

    def destroy(self):
        if self._fit_job is not None:
            try:
                self.after_cancel(self._fit_job)
            except tk.TclError:
                pass
            self._fit_job = None
        if getattr(self, "_msg_job", None) is not None:
            try:
                self.after_cancel(self._msg_job)
            except tk.TclError:
                pass
            self._msg_job = None
        if getattr(self, "_fade_job", None) is not None:
            try:
                self.after_cancel(self._fade_job)
            except tk.TclError:
                pass
            self._fade_job = None
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        super().destroy()

    def draw_band(self):
        """截圖下緣那條線：軟體自己的顏色。下載、安裝時：已完成的部分有顏色，其餘是淡灰。"""
        c = self.band
        try:
            w = c.winfo_width()
        except tk.TclError:
            return
        if w <= 1:
            return
        t = self.t
        a = b = self.app.get("color") or t["accent"]
        pct = self.stage_pct if self.stage else self.recv_pct()
        key = (a, b, self.busy, self.stage, pct)
        if key == self._band_key and self._band_w > 1:
            if w != self._band_w:            # 只是寬度變了：整條橫向拉長（一次呼叫），不用重畫 32 格（v0.10.0）
                c.scale("all", 0, 0, w / self._band_w, 1)
                self._band_w = w
            return
        self._band_key, self._band_w = key, w
        c.delete("all")
        end = w
        if self.busy:
            end = max(int(w * 0.04), int(w * min(100, pct or 0) / 100)) if pct is not None else w
            c.create_rectangle(0, 0, w, BAND, fill=t["surface2"], outline=t["surface2"])
        steps = 1 if not self.busy or pct is not None else 2
        for i in range(steps):
            x0, x1 = end * i / steps, end * (i + 1) / steps + 1
            col = _mix(a, b, i / max(1, steps - 1)) if not (self.busy and pct is None) else t["accent"]
            c.create_rectangle(x0, 0, x1, BAND, fill=col, outline=col)

    def fit_top(self, width=None, want=None):
        """卡片上緣的圖（截圖、自己的圖片、沒有圖時的色塊）。截圖捲進畫面時只做這一段，字不用重新換行（v0.50.0）。"""
        if width is None:
            want, width = self._fit_used or (self.win.card_width(), self.win.card_width())
        pic = self.win.card_picture(self.app["id"])
        # 圖做成欄寬那麼寬（比卡片多幾個像素），超出的被 top 這個框裁掉：卡片差幾個像素不用重做
        iw, ih = max(60, want), max(60, min(int(want * 0.36), px(self.win, 180)))
        waiting = bool(self.shot_path) and pic is None and not self.win.compact and not self.win.shot_in_view(self)
        key = (iw, ih, waiting, self.win.compact, self.busy)
        if pic is None and self._anim is None and key == self._top_key:
            self.paint_corners()
            return                          # 圖一樣：不用重做（字重新換行時也會走到這裡）
        self._top_key = key if pic is None else None
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        self._shot = self._top_fill = None
        if self.win.compact:
            self.thumb.place_forget()
            ih = 0
        elif pic is not None:
            frames = pic.fit(width - 2, int(width * 0.62))
            ih = frames[0].height()
            if self.win.motion_ok() and len(frames) > 1:
                self._anim = looks.Anim(self.thumb, frames, pic.delays,
                                        lambda f: self.thumb.configure(image=f))
            else:                          # 「減少動畫」：只放第一格
                self.thumb.configure(image=frames[0])
                self.thumb.image = frames[0]
            self._top_fill = self.t["surface2"]
            self.thumb.configure(text="", anchor="center")
            self.thumb.place(x=0, y=0, relwidth=1.0, height=ih)
            if self.art is not None:
                self.art.place_forget()
        elif self.art is not None:               # 詳細：和首頁同一張封面。縮成這麼小的截圖看不出是什麼
            ih = px(self.win, 124)
            self._shot = self.art.show(self.app, iw, ih)
            self.art.place(x=0, y=0, width=iw, height=ih)
            self.thumb.place_forget()
        elif self.shot_path:
            self._shot_waiting = waiting
            # 截圖捲進畫面才讀（v0.26.0，改善建議「流暢度」）：還沒看到的先放一樣大的空白，捲到了 HubWindow 再叫 fit()
            img = self.win.img.blank(iw, ih) if self._shot_waiting else \
                self.win.img.cover(self.shot_path, iw, ih, self.t["surface2"])
            if img is not None:
                self.thumb.configure(image=img, text="", anchor="nw")
                if self._shot_waiting:
                    self._top_fill = self.t["surface2"]
                else:
                    self._shot = img
                self.thumb.place(x=0, y=0, width=iw, height=ih)
        else:
            self._top_fill = paint.on_color(self.app.get("color") or self.t["accent"])[0]
            self.thumb.configure(image="", text=self.app["name"], font=self.f.h1, anchor="center",
                                 fg=paint.on_color(self.app.get("color") or self.t["accent"])[1],
                                 bg=self._top_fill, wraplength=max(120, width - 60))
            self.thumb.place(x=0, y=0, relwidth=1.0, height=ih)
        if self.win.compact:         # 精簡、列表：平常沒有上緣那條線（v0.50.0），忙的時候才出現
            self.top.grid_remove()
            if self.busy:            # 疊在卡片最上緣、不佔高度（v0.57.0）：以前多出 4 px，那一列以下全部往下移
                self.band.place(in_=self, x=0, relx=0, rely=0, anchor="nw", relwidth=1.0, height=BAND)
            else:
                self.band.place_forget()
        else:
            self.band.place(in_=self.top, relx=0, rely=1.0, anchor="sw", relwidth=1.0, height=BAND)
            self.top.grid()
            if int(self.top.cget("height")) != ih + BAND:
                self.top.configure(height=ih + BAND)
        tk.Misc.lift(self.band)              # Canvas 自己的 lift 是抬高圖形，不是元件
        self.paint_corners()

    def _final_width(self, want):
        """排好之後這張卡片真的多寬（v0.52.0）：每欄一樣寬，扣掉這一欄左右的間距。
        以前估得寬了幾個像素，排好以後又整張重算一次。"""
        cols = max(1, self.win._cols or 1)
        try:
            pad = self.grid_info().get("padx", 0)
            pad = sum(pad) if isinstance(pad, tuple) else 2 * int(pad)
        except (tk.TclError, ValueError, TypeError):
            pad = GAP
        return int(want + (cols - 1) * GAP / cols - pad) - 1

    def _left_of(self, w):
        """剛做好、還沒畫出來的字離卡片左邊多遠（v0.57.0）：以前一律猜 PAD + 18，畫出來以後再量又不一樣，字從兩行變一行、卡片跟著跳。
        一層一層往上加留白，和畫出來以後量的一樣；算不出來（不在最左邊那一欄）才用猜的。"""
        x, p = 0, w
        while p is not self:
            if p is None or p.winfo_manager() != "grid":
                return PAD + 18
            info = p.grid_info()
            if int(info.get("column", 0)):
                return PAD + 18
            pad = info.get("padx", 0)
            x += int(str(pad[0] if isinstance(pad, (tuple, list)) else str(pad).split()[0]))
            p = p.master
            x += int(str(p.cget("padx"))) + int(str(p.cget("highlightthickness"))) + int(str(p.cget("bd")))
        return x

    def fit(self):
        """截圖和文字寬度跟著卡片走：視窗變窄時換行，不會被切掉。"""
        self._fit_job = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        width = self.winfo_width()
        if width <= 1 or self.unfilled:          # 還沒輪到畫內容：畫的時候再算（v0.53.0）
            return
        want = self.win.card_width()
        # 剛換欄數、改寬度，卡片還沒排到位：直接照新的欄寬算，等一下就是這個寬度
        if abs(width - want) > self.FIT_SLACK:
            width = max(100, self._final_width(want))
        width = min(width, want)
        self._fit_used = (want, width)
        self.fit_top(width, want)
        left = self.winfo_rootx()
        side = (0 if self.beside else self.icon_lbl.winfo_reqwidth() + 10) + self.pin_btn.winfo_reqwidth() + 8
        if self.side.winfo_children():
            # 列表排法：按鈕在名字右邊；很窄、名字會被擠到放不下時，按鈕改放到名字下面一行
            sw = self.side.winfo_reqwidth()
            stacked = width - 2 * PAD - side - sw - 6 < int(200 * self.win.ui_scale())
            if stacked != getattr(self, "_side_stacked", None):
                self._side_stacked = stacked
                if stacked:
                    self.side.grid(row=2, column=0, columnspan=5, rowspan=1, sticky="w", pady=(6, 0))
                else:
                    self.side.grid(row=0, column=4, columnspan=1, rowspan=1, sticky="e", pady=0)
            if not stacked:
                side += sw + 6
            # 寬的列表：標籤也放在名字後面，一個軟體一行（v0.50.0）
            chips_w = sum(c.winfo_reqwidth() + 5 for c in self.chips.items)
            inline = not stacked and self.title_lbl.winfo_reqwidth() + chips_w + side + 60 < width - 2 * PAD
            self.head.columnconfigure(1, weight=0 if inline else 1)
            self.head.columnconfigure(2, weight=1 if inline else 0)
            if inline:
                self.chips.grid(row=0, column=2, columnspan=1, sticky="ew", padx=(14, 6), pady=0)
            else:
                self.chips.grid(row=1, column=0, columnspan=5, sticky="ew", padx=0, pady=(8, 0))
        self.title_lbl.configure(wraplength=max(80, width - 2 * PAD - side - 12))
        self.fit_lead(width)
        for w in _descendants(self):
            if w.winfo_class() != "Label" or isinstance(w, Btn) or not getattr(w, "wrap", True) \
                    or w is self.title_lbl:
                continue
            # 區塊左右的留白一樣寬：可用寬度 = 卡片寬 − 2 × 左邊的距離（再留一點邊）
            # 卡片一時被撐得比欄寬還寬時（剛打開、還沒排好），量到的 x 會比欄寬還大 → 換行寬度變 100、整張卡片變成一條很高的字
            # （v0.18.0：150% 時捲動區超過 X 視窗的上限 32767，Linux 直接 BadAlloc）：x 不合理就用預設的留白
            x = (w.winfo_rootx() - left) if w.winfo_ismapped() else self._left_of(w)
            if not 0 <= x <= width // 3:
                x = PAD + 18
            w.configure(wraplength=max(100, width - 2 * x - 12))
        if not self.win.list_mode:
            lines = str(tk.Label.cget(self.tag_lbl, "text")).count("\n") + 1
            self.tag_lbl.configure(height=lines if self.win.compact else max(self.win.tag_lines(width - 2 * PAD - 12), lines))
        for fl in [self.chips, self.actions] + [w for w in _descendants(self.body) if isinstance(w, Flow)]:
            fl.reflow()
        q = getattr(self.win, "queue_even_rows", None)
        if q is not None:
            q()                         # 高度可能變了：同一列要不要拉成一樣高重新看一次（v0.41.0）

    # ---- 內容 ----
    def chip(self, text, tone="muted"):
        fg, bg = chip_colors(self.t, tone)
        return self.chips.add(Pill(self.chips, self.win, text, fg, bg))

    def label(self, parent, text, kind="body", **kw):
        t = self.t
        fg = {"body": t["text"], "sub": t["sub"], "muted": t["muted"], "accent": t["accent"], "warn": t["warn"],
              "owner": t["owner"], "bad": t["bad"], "good": t["good"]}[kind]
        font = kw.pop("font", self.f.small if kind == "muted" else self.f.body)
        return Para(parent, text=text, font=font, fg=fg, bg=parent.cget("bg"), anchor="w", justify="left", **kw)

    def link(self, parent, text, command):
        lbl = self.label(parent, text, "accent", cursor="hand2")
        lbl.bind("<Button-1>", lambda e: command())
        return lbl

    def flow_link(self, parent, text, command):
        """放在一排按鈕裡的次要動作（看說明、收起）：沒有框的按鈕，滑過去才有底色。"""
        return Btn(parent, self.win, text, command=command, kind="ghost")

    def panel(self, row, tone):
        """有底色的區塊（更新、擁有者、下載中、開啟失敗）。"""
        bg = {"info": self.t["info_bg"], "owner": self.t["owner_bg"], "plain": self.t["surface2"],
              "bad": self.t["bad_bg"]}[tone]
        f = RoundFrame(self.body, self.win, r=10, fill=bg, padx=14, pady=11)
        f.grid(row=row, column=0, sticky="ew", pady=(6, 2))
        f.columnconfigure(0, weight=1)
        return f

    unfilled = False             # 換外觀時還沒輪到畫內容（v0.53.0，HubWindow._fill_tick）

    _sig = None

    def refresh(self, v):
        """整張重畫。"""
        self.drop_old_fail(v)
        self._refresh(v)
        self._sig = self.win.card_sig(self, v)
        self.win.card_touched(self)

    def needs_redraw(self, v):
        """要整張重做嗎（不是改幾個字就好）。"""
        if self.unfilled:
            return True
        sig = self.win.card_sig(self, v)
        return sig is None or sig != self._sig

    def refresh_if_changed(self, v):
        """畫出來會一樣就不重畫（v0.56.0），只把「開啟」按鈕換成現在的樣子。回傳有沒有重畫。"""
        if self.needs_redraw(v):
            self.refresh(v)
            return True
        self.v = v
        self.patch(v)
        self.show_opening()
        self.win.card_touched(self)
        return False

    # ---- 只差幾個字的不重做（v0.62.0）----
    def pend_line(self, v):
        """「待收 v…　雲端 …」那一行。"""
        pend = v.get("pending") or {}
        ci = {"success": "✓", "failure": "✗", "running": "…", "none": "？", "no_cloud": "!"}.get(pend.get("ci_state"), "？")
        opened = self.owner_notes_open and not (self.win.compact and (self.win.list_mode or not self.tile_open))
        text = ci_short(pend.get("ci_text", ""), opened)
        at = v.get("pending_at")
        if v.get("pending_miss") and at:                                                               # 這次讀不到，寫的是上次看到的（v0.90.2）
            text = seen_at(at)
        elif pend.get("ci_state") == "running" and at and time.time() - float(at) > self.OLD_CI_S:
            text = f"{time.strftime('%H:%M', time.localtime(float(at)))} 看的時候還在跑"       # 很久沒查了：不要說得像是現在（v0.66.0）
        return f"待收 v{pend.get('version')}　雲端 {ci} {text}"

    OLD_CI_S = 15 * 60
    fail_ver = None             # card.msg 寫的是哪一版沒發佈（v0.66.0）

    def drop_old_fail(self, v):
        """上一版沒收成的那句話，待收的已經換成新的一版、或都收完了 → 拿掉，不然會跟新的那一行互相矛盾（v0.66.0）。"""
        if self.fail_ver and not self.busy and str((v.get("pending") or {}).get("version")) != str(self.fail_ver):
            self.fail_ver = None
            self.say("")

    @staticmethod
    def data_line(data, compact):
        when = ("舊資料・" if data.get("stale") else "") + (_ago(data.get("updated")) or "")
        line = data.get("line") if not compact else ""
        if not line and when:                                 # 沒有那句話時，單獨寫「剛剛」看不懂。一直都要有字：一下有一下沒有的話整張要重做
            when += "更新"
        return "　·　".join(x for x in (line, when) if x)

    def hard_view(self, v):
        """view 裡「變了就要整張重畫」的部分。拿掉畫面上看不到的（幾點查的、估時間用的原始數字），
        和 patch 改字就好的（雲端跑到第幾項、即時數據的值、多久以前）；後者換成「看得到的樣子有沒有變」。"""
        x = {k: a for k, a in v.items() if k not in ("checked_at", "pending_at")}
        opened = self.owner_notes_open
        lo, hi, basis = (tuple(v.get("time") or ()) + (None, None, ""))[:3]
        x["time"] = [estimate.fmt_range(lo, hi) if lo is not None else "", basis if self.notes_open else ""]
        if not opened:
            x.pop("receive_time", None)
        pend = v.get("pending")
        if pend and has_pending(v):
            state = pend.get("ci_state")
            can = bool(v.get("can_receive"))
            waiting = can and state == "running" and not opened
            x["pending"] = {k: a for k, a in pend.items() if k not in ("ci_state", "ci_text", "ci_seconds")}
            x["receive_note"] = "" if waiting else v.get("receive_note")
            x["pend_look"] = [can, not can and state == "running", "" if can else self.receive_reason(v)]
        data = v.get("data")
        if data:
            x["data"] = [[(label, tone) for label, _val, tone in data.get("items") or []], bool(self.data_line(data, False)),
                         bool(self.data_line(data, True)), {k: a for k, a in data.items() if k not in ("items", "line", "updated", "stale")}]
        return x

    data_vals, data_lbl, data_compact = (), None, False

    def patch(self, v):
        """整張不用重做：把差的那幾個字換掉。一樣的不碰（Tk 連一樣的字都會重畫一次）。"""
        def put(lbl, text):
            if lbl is not None and str(lbl.cget("text")) != text:
                lbl.configure(text=text)
                return True
            return False
        moved = False
        try:
            if self.pend_lbl is not None and has_pending(v):
                self._pend_text = self.pend_line(v)
                moved = put(self.pend_lbl, self.receiving_text() or self._pend_text)
                if self.receive_btn is not None and v.get("can_receive"):
                    waiting = (v["pending"] or {}).get("ci_state") == "running" and not self.owner_notes_open
                    self.receive_btn.tip = (v.get("receive_note") or "") if waiting else ""
            data = v.get("data")
            if data and self.data_vals:
                wider = [put(lbl, str(val)) for lbl, (_l, val, _t) in zip(self.data_vals, data["items"])]
                if any(wider):
                    self.data_flow.queue_reflow()
                    moved = True
            if data and self.data_lbl is not None:
                moved = put(self.data_lbl, self.data_line(data, self.data_compact)) or moved
        except (tk.TclError, KeyError, TypeError, ValueError):
            return False
        if moved:
            self.win.queue_even_rows()
        return moved

    def show_opening(self):
        """「▶ 開啟」⇄「打開中…」：只換這顆按鈕（v0.56.0；以前整張卡片拆掉重做三次）。"""
        b = self.open_btn
        if b is None:
            return
        try:
            if self.opening:
                b.configure(text=OPENING)
                b.off("正在打開，視窗幾秒內會出現")
            elif str(b.cget("text")) == OPENING:
                b.configure(text="▶ 開啟")
                if not (self.v or {}).get("is_installed") or not (self.v or {}).get("can_open", True):
                    b.off((self.v or {}).get("open_note") or "這台電腦還沒安裝")
                else:
                    b.reason = ""
                    b.state(["!disabled"])
            else:
                return
            if not self.win.list_mode:
                self.actions.reflow()            # 字的寬度不一樣：只挪旁邊的「更多」
        except tk.TclError:
            pass

    def _refresh(self, v):
        self.v, self.unfilled = v, False
        app = self.app
        self.measure_pend()
        self.measure_actions()
        for w in self.body.winfo_children():
            w.destroy()
        self.chips.clear()
        self.actions.clear()
        for w in self.side.winfo_children():
            w.destroy()
        self.update_btn = self.later_btn = self.what_at = None
        self.update_folded = False      # 「有新版」縮成一句話（v0.61.0）：「稍後、先不要這一版」改放在「更多」
        lst = self.win.list_mode                # 列表排法：一行一個（v0.15.0）
        # 精簡排法（v0.61.0）：一格只有名字、狀態、按鈕，固定矮；點開（tile_open）才是完整的卡片（沒有截圖）
        tile = self.is_tile()
        if lst:
            self.tag_lbl.grid_remove()
            self.actions.grid_remove()
            self.msg.grid_configure(pady=(0, 4))
            self.show_msg()
        else:
            if tile and v["is_installed"]:       # 裝好的軟體不用再讀一次它是什麼；還沒裝的留著
                self.tag_lbl.grid_remove()
            else:
                self.tag_lbl.grid()
            self.actions.grid()
            self.msg.grid_configure(pady=(8, 0))
            self.show_msg()
        self.prog = self.prog_lbl = None
        self.pin_btn.configure(text="★" if app["id"] in self.win.pins else "☆")
        pub = v.get("published") or {}
        status = card_status(v)
        self.set_dot(dot_state(v, status))
        compact = self.win.compact and (lst or not self.tile_open)      # 精簡排法：只留名字、狀態和按鈕（軟體很多時一眼看完）
        extra = self.extra_text(v["is_installed"] and v.get("can_open", True))
        if extra != self.extra_lbl.cget("text"):
            self.extra_lbl.configure(text=extra)
        if compact or not extra:
            self.extra_lbl.grid_remove()
        else:
            self.extra_lbl.grid(row=6, column=0, sticky="ew", padx=PAD, pady=(6, 0))
        # 小標籤
        # 在網站更新的（Tallomi）：Yeep Hub 讀的是這台電腦硬碟上的檔案；比網站上新 = 收更新套用了但還沒發佈（v0.9.1，
        # 使用者看到卡片 v1.81.24、Tallomi 裡 1.81.23、網站 1.81.23 以為互相矛盾）
        # v0.10.0 起每個軟體都看（以前只有 Tallomi）：這台電腦的檔案比已發佈的新 = 收更新套用了、還沒發佈
        ahead = bool(v["installed"] and pub.get("version") and v["is_installed"]
                     and sources.newer(v["installed"], pub["version"])) and not v.get("just_published")
        if v["installed"]:
            self.chip(f"這台電腦 v{v['installed']}" if v["website_only"] else f"v{v['installed']}")
        plain = not self.win.hub.owner_mode and not compact       # 一般使用者（v0.52.0）：版本號下面那塊有，標籤只寫「有新版」
        tone, text = {"update": ("warn", "有新版" if plain else f"有新版 v{pub.get('version')}"), "latest": ("good", "最新"),
                      "missing": ("muted", "還沒裝"), "skipped": ("muted", f"已略過 v{pub.get('version')}"),
                      "paused": ("muted", f"暫停到 {_day(v.get('paused_until'))}"),
                      "dev": ("info", "開發資料夾"), "website": ("info", "在網站更新"),
                      "unknown": ("muted", "還沒檢查"), "local": ("info", "自己加的")}[status]
        if ahead:
            tone, text = "warn", "比網站新・還沒發佈"
        elif v.get("just_published"):              # v0.20.0：剛發佈，網站（GitHub）幾分鐘後才看得到
            tone, text = "info", "剛發佈・網站更新中"
        if not (self.beside and status == "update" and not ahead):        # 詳細：下面那一塊就寫著哪一版
            self.chip(text, tone)
        finished = self.finished()                  # 剛收完的那一分鐘（v0.58.0）
        if finished and (lst or tile):
            self.chip(self.finished_text(finished, chip=True), "good")
        elif has_pending(v) and not finished and not self.beside:
            quiet = v.get("rules_only")
            self.chip(f"待收 v{v['pending']['version']}" + ("・可以晚點收" if quiet else ""), "muted" if quiet else "owner")
        # 精簡的一格剛收完（v0.61.0）：「收更新」那顆不見了，按鈕可能從兩排變一排；那一分鐘照原本的高度撐著，整列才不會變矮
        self.rowconfigure(3, minsize=self.act_h + 12 if tile and finished and self.act_h > 1 else 0)
        if v.get("new_app"):
            self.chip("新加入", "good")
        if v.get("queued"):
            self.chip("排隊等網路", "owner")
        if app.get("unofficial"):
            self.chip("非官方", "warn")
        if self.fail:
            self.chip("開啟失敗", "bad")
        if v.get("running"):
            self.chip("開著", "good")
        if self.win.hub.last_offline:
            self.chip("離線", "muted")
        if (lst or tile) and not ((self.busy and not (self.bg_receiving or self.recv_note)) or self.fail):   # 列表、精簡：平常沒有下面那一塊，下載、開不起來才展開
            self.body.grid_remove()
        else:
            self.body.grid()

        r = 0
        after_owner = None
        # 下載中（可以取消）
        if self.busy and self.stage:
            p = self.panel(r, "plain")
            r += 1
            self.prog_lbl = self.label(p, self.stage_text or "準備中…", "sub")
            self.prog_lbl.grid(row=0, column=0, sticky="ew")
            self.prog = ttk.Progressbar(p, mode="determinate", maximum=100, style="Hub.Horizontal.TProgressbar")
            self.prog.grid(row=1, column=0, sticky="ew", pady=(6, 0))
            self.prog.configure(value=self.stage_pct or 0)
            if self.cancel is not None and self.stage == "download":
                self.cancel_btn = Btn(p, self.win, "取消下載", command=self.on_cancel, kind="danger")
                self.cancel_btn.grid(row=0, column=1, rowspan=2, sticky="e", padx=(10, 0))
        # 一打開就結束
        if self.fail:
            p = self.panel(r, "bad")
            r += 1
            why = self.fail_why()                          # 白話說為什麼、可以怎麼做（v0.86.0；以前擁有者看到的是一段英文），原文在「看紀錄」
            self.label(p, f"{app['name']} 一打開就關掉了" + (f"：{why['title']}" if why["title"] else ""), "bad", font=self.f.bold).grid(row=0, column=0, sticky="ew")
            self.label(p, why["next"] + "。", "sub").grid(row=1, column=0, sticky="ew", pady=(4, 0))
            fl = Flow(p, p.cget("bg"))
            fl.grid(row=2, column=0, sticky="ew", pady=(8, 0))
            fl.add(Btn(fl, self.win, "用一般視窗開", command=self.on_open_visible))
            fl.add(Btn(fl, self.win, "看紀錄", command=self.on_show_log))
            fl.add(Btn(fl, self.win, "知道了", command=self.on_clear_fail, kind="ghost"))
        # 即時數據（v0.7.0）：軟體自己在本機寫的小檔（樣品數、最近分析的檔名…；金額不顯示），離線也看得到
        data = v.get("data")
        self.data_vals, self.data_lbl = (), None
        if data:
            r = self.draw_data(r, data, compact)
        # 開著的還是舊的（v0.9.1）：軟體在即時數據寫了正在跑的版本（pid 還活著）、又和硬碟上的檔案不一樣
        # Yeep Hub 自己：一直在背景開著（v0.10.0），收更新／更新後硬碟上的檔案比正在跑的新 → 要真的結束再打開
        if app.get("role") == "hub" and v["installed"] and sources.newer(v["installed"], __version__):
            self.label(self.body, f"開著的 Yeep Hub 是 v{__version__}，這台電腦的檔案已經是 v{v['installed']}：重新打開才是新版",
                       "warn").grid(row=r, column=0, sticky="ew", pady=(0, 2))
            if not self.busy and not v.get("receive_busy"):
                self.link(self.body, "⟳ 重新打開", self.win.restart_now).grid(row=r + 1, column=0, sticky="w", pady=(0, 4))
            r += 2
        if v.get("unreleased") and not compact:
            self.label(self.body, v["unreleased"]["text"], "warn").grid(row=r, column=0, sticky="ew", pady=(0, 2))
            self.link(self.body, "複製給那個對話", self.on_copy_ask).grid(row=r + 1, column=0, sticky="w", pady=(0, 4))
            r += 2
        if v.get("running_old") and not compact:
            self.label(self.body, f"{app['name']} 開著的是 v{v['running_old']}，這台電腦的檔案已經是 v{v['installed']}："
                                  f"關掉 {app['name']} 再打開才會用新的", "warn").grid(row=r, column=0, sticky="ew", pady=(0, 4))
            r += 1
        if compact:
            pass
        elif v["website_only"]:
            cur = "下載和更新在 Tallomi 的網站" + (f"　·　網站上最新 v{pub['version']}（{pub.get('date', '')}）"
                                               if pub.get("version") else "")
            if ahead:
                cur += (f"\n這台電腦有新版 v{v['installed']}，但還沒發佈（網站還是 v{pub.get('version')}），"
                        "同事拿不到：收更新套用了、發佈沒有完成。")
                if not v.get("running_old"):
                    cur += f"{app['name']} 開著的話，裡面顯示的是打開那時候的版本，重開才會換。"
            self.label(self.body, cur, "muted").grid(row=r, column=0, sticky="ew")
            r += 1
        elif v["is_installed"]:
            # 資料夾路徑不寫在卡片上了（v0.61.0）：平常用不到，每張卡片佔兩行。在「⋯ 更多」→「打開資料夾（路徑）」
            if ahead and not compact:
                self.label(self.body, f"這台電腦有新版 v{v['installed']}，但還沒發佈（main 上還是 v{pub.get('version')}），"
                                      "同事拿不到。", "warn").grid(row=r, column=0, sticky="ew", pady=(2, 0))
                r += 1
        else:
            self.label(self.body, "這台電腦還沒有。按「安裝」就會放好，之後從這裡打開（已經裝過了：「⋯ 更多」→「已經裝了」）", "muted").grid(
                row=r, column=0, sticky="ew")
            r += 1
        if v.get("update_offer") and v["is_installed"] and not compact:      # v0.42.0：自己加的軟體可以從 GitHub Release 更新，但要你先同意
            self.label(self.body, f"可以從 GitHub（{v['update_offer']}）的 Release 更新：按「允許從 GitHub 更新…」之後才會檢查、才能更新。",
                       "muted").grid(row=r, column=0, sticky="ew", pady=(4, 0))
            r += 1
        # 更新
        if v["update"] and v["dev_folder"]:
            self.label(self.body, f"main 上已發佈 v{pub['version']}：開發資料夾用 GitHub Desktop 的 Fetch／Pull",
                       "accent").grid(row=r, column=0, sticky="ew", pady=(6, 0))
            r += 1
        elif status == "update" and not (self.busy and self.stage) and self.win.focus_active():
            # 專注模式：只留一行，不展開更新說明（結束專注後恢復）
            row = tk.Frame(self.body, bg=self.t["surface"])
            row.grid(row=r, column=0, sticky="ew", pady=(4, 0))
            self.label(row, f"有新版 v{pub['version']}（專注中，先不打擾）", "muted").grid(row=0, column=0, sticky="w")
            self.link(row, "現在更新", self.on_update).grid(row=0, column=1, sticky="w", padx=(8, 0))
            r += 1
        elif status == "update" and not (self.busy and self.stage) and self.one_block(v, finished, compact) == "receive":
            # 擁有者的電腦上也有待收的（v0.61.0）：待收那一塊照舊，這一件縮成一句話，畫在它下面。
            # 要多大、多久直接寫出來（使用者 2026-12-13：更新前要知道）；已經下載好在等的也照樣說；「稍後、先不要這一版、暫停」在「更多」。
            # 這版改了什麼不在這裡展開（自己發佈的版本；「更多」的版本紀錄有）
            self.update_folded = True

            def after_owner(row):
                box = tk.Frame(self.body, bg=self.t["surface"])
                box.grid(row=row, column=0, sticky="ew", pady=(4, 0))
                box.columnconfigure(0, weight=1)
                self.label(box, self.other_update_text(v), "muted").grid(row=0, column=0, sticky="ew")
                fl = Flow(box, self.t["surface"], hgap=8, vgap=2)
                fl.grid(row=1, column=0, sticky="ew", pady=(6 if self.beside else 0, 0))
                self.update_btn = fl.add(Btn(fl, self.win, "更新", command=self.on_update, kind="soft") if self.beside
                                         else self.flow_link(fl, "更新", self.on_update))
                if self.busy:
                    self.update_btn.off("正在忙：等這個動作做完")
        elif status == "update" and not (self.busy and self.stage):
            p = self.panel(r, "info")
            r += 1
            # v0.24.0：預設收成一行「有新版 v… → v…　[更新] [▾]　▾ N 條說明」；說明、下載大小、時間點開才展開，
            # 「稍後／先不要這一版／暫停更新 1 週」收進 ▾ 選單（展開時照舊排出來）
            vers = [] if compact else sources.notes_between(pub, v["installed"])
            n_items = sum(len(ns) for _ver, _date, ns in vers)
            opened = self.notes_open and not compact
            head = tk.Frame(p, bg=p.cget("bg"))
            head.columnconfigure(0, weight=1)
            head.grid(row=0, column=0, sticky="ew")
            self.label(head, f"有新版　v{v['installed'] or '?'} → v{pub['version']}"
                             + (f"　{pub.get('date', '')}" if opened else ""), "accent",
                       font=self.f.h3).grid(row=0, column=0, sticky="ew")
            rr = 1
            if opened:
                if len(vers) > 1:
                    self.label(p, f"這次會跳過 {len(vers) - 1} 版，一起更新到 v{pub['version']}：", "sub").grid(
                        row=rr, column=0, sticky="ew", pady=(4, 0))
                    rr += 1
                self.what_at = p
                rr = self.draw_versions(p, rr, vers, full=len(vers) < 2 and not self.beside)
                size = estimate.fmt_bytes(v["download_size"]) if v["download_size"] else "?"
                if v["download_size"] and not v["download_size_exact"]:
                    size = "約 " + size
                lo, hi, basis = v["time"]
                facts = [f"下載 {size}"]
                if v["unpacked_size"]:
                    facts.append(f"裝好約 {estimate.fmt_bytes(v['unpacked_size'])}")
                facts.append(f"時間：{estimate.fmt_range(lo, hi)}")
                self.label(p, "　·　".join(facts), "sub").grid(row=rr, column=0, sticky="ew", pady=(6, 0))
                self.label(p, basis, "muted").grid(row=rr + 1, column=0, sticky="ew")
                rr += 2
            if v["staged"]:
                waiting = self.app["id"] in self.win.hub.install_on_close()
                self.label(p, f"v{v['staged'].get('version')} 已經下載好："
                              + (f"你關掉 {self.app['name']} 之後會在背景自動裝好" if waiting
                                 else "下次從這裡按「開啟」時先更新再開"), "muted").grid(row=rr, column=0, sticky="ew")
                rr += 1
            fl = Flow(p, p.cget("bg"))
            fl.grid(row=rr, column=0, sticky="ew", pady=(6 if not opened else 8, 0))
            self.update_btn = fl.add(Btn(fl, self.win, "更新", command=self.on_update, kind="soft"))
            if self.busy:
                self.update_btn.off("正在忙：等這個動作做完")
            if opened:
                if self.beside or len(vers) > 1:
                    fl.add(self.flow_link(fl, "看全部…", lambda: self.win.open_notes(self.app["id"])))
                fl.add(Btn(fl, self.win, "稍後", command=self.on_later))
                fl.add(Btn(fl, self.win, "先不要這一版", command=self.on_skip))
                fl.add(Btn(fl, self.win, "暫停更新 1 週", command=self.on_pause))
                fl.add(self.flow_link(fl, "▴ 收起", self.toggle_notes))
            else:
                if compact:                  # 卡片排法不放（v0.52.0）：兩個一樣的向下箭頭分不出來；「稍後」那幾個在展開的說明下面
                    self.later_btn = fl.add(Btn(fl, self.win, "▾", command=self.update_menu, tip="稍後、先不要這一版、暫停 1 週"))
                else:
                    fl.add(self.flow_link(fl, self.WHAT_OPEN if n_items else "▾ 看大小和時間", self.toggle_notes))
        elif status in ("skipped", "paused"):
            row = tk.Frame(self.body, bg=self.t["surface"])
            row.grid(row=r, column=0, sticky="ew", pady=(4, 0))
            if status == "skipped":
                self.label(row, f"先不要 v{pub['version']}", "muted").grid(row=0, column=0, sticky="w")
                self.link(row, "取消", self.on_unskip).grid(row=0, column=1, sticky="w", padx=(8, 0))
            else:
                self.label(row, f"v{pub['version']} 暫停到 {_day(v['paused_until'])}", "muted").grid(
                    row=0, column=0, sticky="w")
                self.link(row, "恢復更新", self.on_unpause).grid(row=0, column=1, sticky="w", padx=(8, 0))
            r += 1
        rb = v.get("rollback")
        if rb and not v["dev_folder"] and not compact:
            backs = v.get("backups") or [rb]
            if len(backs) > 1:         # 留了好幾版（v0.16.0）：選要回到哪一版
                vers = "、".join("v" + b["version"] for b in backs if b.get("version"))
                text = (f"↶ 還原到以前的版本（留了 {len(backs)} 版{('：' + vers) if vers else ''}，"
                        f"多佔 {estimate.fmt_bytes(sum(b.get('bytes', 0) for b in backs))}）")
            else:
                text = (f"↶ 還原上一版{(' v' + rb['version']) if rb.get('version') else ''}"
                        f"（保留上一版多佔 {estimate.fmt_bytes(rb.get('bytes', 0))}）")
            self.link(self.body, text, self.on_rollback).grid(row=r, column=0, sticky="ew", pady=(4, 0))
            r += 1
        # 擁有者
        self.receive_btn = None
        self.receive_log_btn = None
        self.ask_btn = self.pend_lbl = None
        if v.get("owner"):
            pend = v.get("pending")
            self.pend_panel = None
            if finished:
                self.draw_finished(r, finished)
                r += 1
            elif has_pending(v):
                p = self.pend_panel = self.panel(r, "owner")
                r += 1
                stack = v.get("pending_stack") or []
                vers = sources.pending_versions(pend, pub.get("version")) if pub.get("version") else []       # 一次收好幾版（v0.77.0）
                opened = self.owner_notes_open and not compact
                # v0.52.0：平常只有兩行——哪一版、雲端結果、按鈕；時間、上次收更新、這一版改了什麼，按「▾ 重點」才展開
                self._pend_text = self.pend_line(v)
                self.pend_lbl = self.label(p, self.receiving_text() or self._pend_text, "owner", font=self.f.bold)
                self.pend_lbl.grid(row=0, column=0, sticky="ew")
                if self.busy and self._pend_lines > 1:
                    self.pend_lbl.configure(height=self._pend_lines)        # 本來兩行的，收的時候也留兩行
                lo, hi, basis = v.get("receive_time") or (None, None, "")
                if v.get("rules_only"):                          # v0.55.0：不用每個都馬上收
                    self.label(p, sources.QUIET_TEXT, "body").grid(row=1, column=0, sticky="ew", pady=(4, 0))
                note = v.get("receive_note") or ""               # 收不了、要在視窗裡按 Y：這種一定寫出來
                if ((v.get("receive_fail") or {}).get("why") or {}).get("key") == "pc_busy" and not opened:
                    note = "" if v.get("can_receive") else note      # 下面「上次收更新」已經寫了，不寫兩次
                waiting = v.get("can_receive") and pend.get("ci_state") == "running" and not opened
                if waiting:
                    note = ""                    # 「會等它跑完」放在按鈕的說明裡（v0.56.0）：雲端一跑完少一行，整頁會跳一下
                if opened:
                    if len(stack) > 1 and len(vers) < 2:
                        note += ("\n" if note else "") + f"疊了 {len(stack)} 版（v{stack[0]} → v{stack[-1]}），收一次就好"
                    if lo is not None:
                        note += ("\n" if note else "") + f"時間：{estimate.fmt_range(lo, hi)}（{basis}）"
                    if v.get("receive_last") and not v.get("receive_busy"):
                        note += ("\n" if note else "") + "上次收更新：" + v["receive_last"]
                if note and not compact:
                    self.label(p, note, "muted").grid(row=2, column=0, sticky="ew", pady=(4, 0))
                # 這一版改了什麼：直接在卡片上看，不用另外開「版本紀錄」（v0.6.0）。寫給使用者看的說明；開發紀錄留在「版本紀錄 → 待收」（v0.67.0）
                wl = sources.pending_said(pend)
                pts = wl["points"]
                rr = 3
                if wl.get("title") and opened:
                    self.label(p, wl["title"], "body", font=self.f.bold).grid(row=rr, column=0, sticky="ew",
                                                                             pady=(6, 0))
                    rr += 1
                self.what_at = p if opened else None
                if opened:
                    if len(vers) > 1:
                        self.label(p, f"{len(vers)} 版一起收，收一次就好", "body").grid(row=rr, column=0, sticky="ew", pady=(6, 0))
                    rr = self.draw_versions(p, rr + 1, vers if len(vers) > 1 else [("", "", pts)], full=len(vers) < 2 and not self.beside)
                q = v.get("queued")
                if q:
                    qr = tk.Frame(p, bg=p.cget("bg"))
                    qr.grid(row=rr, column=0, sticky="ew", pady=(6, 0))
                    self.label(qr, f"已排隊（{_when(q.get('at'))}）：連上網路後打開 Yeep Hub 會提醒你一鍵收", "owner").grid(
                        row=0, column=0, sticky="w")
                    self.link(qr, "取消排隊", self.on_unqueue).grid(row=0, column=1, sticky="w", padx=(8, 0))
                    rr += 1
                fail = v.get("receive_fail")
                if fail and not v.get("receive_busy"):
                    # 上次收這一版沒發佈（v0.10.0）：原因和下一步直接寫在卡片上，不用再截圖
                    why = fail.get("why") or {}
                    self.label(p, f"上次收更新（{fail.get('when') or '?'}）沒有發佈：{why.get('title', '原因不明')}",
                               "body" if why.get("key") == "pc_busy" else "bad",
                               font=self.f.bold).grid(row=rr, column=0, sticky="ew", pady=(8, 0))
                    rr += 1
                    if why.get("next"):
                        self.label(p, "下一步：" + why["next"], "body").grid(row=rr, column=0, sticky="ew", pady=(2, 0))
                        rr += 1
                fl = Flow(p, p.cget("bg"))
                fl.grid(row=rr, column=0, sticky="ew", pady=(8, 0))
                self.receive_btn = fl.add(Btn(fl, self.win, "再收一次" if fail else "收更新", command=self.on_receive,
                                              kind="soft", color=self.t["owner"]))
                if waiting:
                    self.receive_btn.tip = v.get("receive_note") or ""
                self.ask_btn = None
                if not v.get("can_receive") and not self.busy and pend.get("ci_state") != "running":
                    # v0.31.0：收不了 → 一鍵把原因（和紀錄）複製起來，貼到那個軟體的對話
                    self.ask_btn = fl.add(Btn(fl, self.win, "複製給那個對話", command=self.on_copy_ask))
                if self.busy:
                    self.receive_btn.off("正在收更新" if self.bg_receiving else "正在忙：等這個動作做完")
                elif not v.get("can_receive"):
                    self.receive_btn.off(self.receive_reason(v))
                self.receive_log_btn = None
                if fail and not self.busy:
                    self.receive_log_btn = fl.add(Btn(fl, self.win, "看紀錄", command=self.on_receive_log))
                if self.busy and getattr(self, "bg_receiving", False):     # 背景收更新中（v0.13.0）
                    fl.add(self.flow_link(fl, "看進度", self.on_receive_progress))
                    if self.hold_h > 1 and not compact:
                        # 收的時候這一塊不比按下去那一刻矮（v0.61.0）：平常那一排在窄的卡片、放大的螢幕會排成兩排，收的時候只要一排，
                        # 不撐著的話一按收更新，下面的卡片全部往上跳。用按下去那一刻量的（hold_h），不用「重畫前那一塊多高」（pend_h）：
                        # 中間「先看看網路…」那一下字不一樣，Windows 上那一塊會暫時高一點，照它撐的話卡片反而變高
                        tk.Frame(p, bg=p.cget("bg"), width=1, height=max(1, self.hold_h - 22)).grid(row=0, column=1, rowspan=rr + 1)
                elif not compact:                      # 收的時候「重點」的位置讓給「看進度」（v0.57.0）：窄的卡片才不會多一排
                    if opened and (self.beside or len(vers) > 1):
                        fl.add(self.flow_link(fl, "看全部…", lambda: self.win.open_notes(self.app["id"])))
                    fl.add(self.flow_link(fl, "▴ 收起" if opened else self.WHAT_OPEN if pts else "▾ 詳細",
                                          self.toggle_owner_notes))
            elif not compact:
                txt = "擁有者：剛才讀不到 GitHub，不知道有沒有還沒收的版本" if v.get("pending_miss") else \
                    "擁有者：目前沒有 Claude 準備好、還沒收的版本"            # 幾點查的在最下面那一行；寫在這裡每查一次每張都要重畫（v0.56.0）
                if v.get("receive_busy") or v.get("receive_last"):       # 兩邊收更新互相提醒（v0.9.0）
                    txt += "\n" + (v["receive_busy"] or "上次收更新：" + v["receive_last"])
                self.label(self.body, txt, "muted").grid(row=r, column=0, sticky="ew", pady=(4, 0))
                r += 1
        if after_owner is not None:          # 「另外有新版」那一行，接在待收（或剛收完）那一塊下面
            after_owner(r)
            r += 1
        if self.beside and v["is_installed"] and status in ("latest", "website", "dev") and not (has_pending(v) and v.get("owner")):
            r = self.draw_whats_new(r, v)
        entry_notes = [f"{e['label']}：{e['note']}" for e in app.get("entries", []) if e.get("note")]
        if entry_notes and not compact and not v["is_installed"]:        # 裝好了就不用再看怎麼裝（v0.52.0）
            self.label(self.body, "\n".join(entry_notes), "muted").grid(row=r, column=0, sticky="ew", pady=(4, 0))
            r += 1
        # 按鈕。每張卡片只有一顆主要按鈕（實心色）：有新版時是「更新」，「開啟」就變成外框（v0.15.0）
        self.open_btn = self.fold_btn = self.lead_btn = None
        self.more_btn = None
        main = self.main_action(v)
        host = self.side if lst else self.actions
        put = (lambda b: (b.pack(side="left", padx=(6, 0)), b)[1]) if lst else self.actions.add

        def next_btn():
            """列表、精簡：現在最該做的那一件（更新、收更新、安裝、去網站）。精簡的「安裝」由下面那一段放。"""
            if main == "update":
                self.update_btn = put(Btn(host, self.win, "更新", command=self.on_update, kind="soft"))
                if self.busy:
                    self.update_btn.off("正在忙：等這個動作做完")
            elif main == "receive":
                self.receive_btn = put(Btn(host, self.win, "收更新", command=self.on_receive, kind="soft",
                                           color=self.t["owner"]))
                if tile:
                    self.tile_btn(self.receive_btn, "收更新中 9/9")
                else:
                    # 列表（v0.61.0）：這顆收的時候不變寬也不變窄（進度寫成比較短的「收 3/4」），那一列才不會多一排；
                    # 不能像精簡那樣先留寬：最窄的視窗、150% 會把旁邊的「開啟」擠到被切掉
                    self.receive_btn.min_w = self.receive_btn._font.measure("收更新") + 2 * self.receive_btn._pad[0]
                if self.busy:
                    self.receive_btn.off("正在收更新" if self.bg_receiving else "正在忙：等這個動作做完")
                elif not v.get("can_receive"):
                    self.receive_btn.off(self.receive_reason(v))
            elif main == "install" and lst:
                b = put(Btn(host, self.win, "安裝", command=self.on_install_default, kind="primary"))
                if not pub:
                    b.off("還沒查到已發佈的版本：先按上面的「檢查更新」")
                elif self.busy:
                    b.off("正在忙：等這個動作做完")
            elif main == "website":
                put(Btn(host, self.win, "前往網站", kind="primary",
                        command=lambda: webbrowser.open(app["published"]["website"])))
        if lst:
            next_btn()
        if app.get("role") != "hub" and (not lst or main in ("open", "update", "receive")):
            # 「開啟」永遠是實心的（v0.50.0）：裝好的軟體，打開它才是最常做的事；更新、收更新用淡底色。只有還沒裝時，主要的才是「安裝」。
            # v0.61.0：一律用外觀的主色。以前用軟體自己的顏色，Inspectr（灰）看起來像不能按，一個畫面六七種顏色搶著看；
            # 軟體的顏色留在圖示和卡片上緣那條線
            solid = main not in ("install", "website")
            if solid or lst:          # 還沒裝的不放一顆灰的「開啟」（v0.52.0）：第一次看到的人只要找「安裝」
                self.open_btn = put(Btn(host, self.win, "▶ 開啟", command=self.on_open,
                                    kind="primary" if solid else "secondary"))
            if self.open_btn is None:
                pass
            elif self.opening:                 # v0.53.0：視窗要幾秒才出現；按鈕上直接寫，不會以為沒按到又按一次
                self.open_btn.configure(text=OPENING)
                self.open_btn.off("正在打開，視窗幾秒內會出現")
            elif self.busy:
                self.open_btn.off("正在忙：等這個動作做完")
            elif not v["is_installed"]:
                self.open_btn.off("這台電腦還沒安裝")
            elif not v.get("can_open", True):                 # v0.41.0：打不開就先灰掉、寫原因，不要按了才說
                self.open_btn.off(v.get("open_note") or "找不到啟動檔")
            need_copy = bool(v["is_installed"] and v.get("dev_folder") and not v.get("can_open", True))   # 開發資料夾只有原始碼：可以另外裝一份發佈版
            if not lst and not tile and v.get("update_offer") and v["is_installed"]:
                self.actions.add(Btn(self.actions, self.win, "允許從 GitHub 更新…", command=self.on_allow_updates, kind="secondary"))
            if not lst and (not v["is_installed"] or need_copy) and not v["website_only"]:
                b = self.actions.add(Btn(self.actions, self.win, "安裝發佈版" if need_copy else "安裝",
                                         command=self.on_install_default,
                                         kind="primary" if main == "install" else "secondary"))
                if main == "install":
                    self.lead_btn = b
                if not pub:
                    b.off("還沒查到已發佈的版本：先按上面的「檢查更新」")
                elif self.busy:
                    b.off("正在忙：等這個動作做完")
        if tile:                 # 「開啟」永遠在最前面、每一格同一個位置；再來才是現在該做的那一件
            next_btn()
        if lst or tile:
            self.more_btn = put(Btn(host, self.win, "⋯", command=self.on_more, kind="ghost", tip="" if lst else "更多"))
            if tile:
                self.fold_btn = put(Btn(host, self.win, "▾", command=self.toggle_tile, kind="ghost", tip="看詳細（點這一格空白的地方也可以）"))
                self.tile_btn(self.more_btn)
                self.tile_btn(self.fold_btn)
            self.update_btn_progress()
            self.draw_band()
            self.queue_fit()
            return
        self.lead_btn = self.lead_btn or self.open_btn
        if self.beside and v["website_only"] and not v["is_installed"]:
            self.lead_btn = self.actions.add(self.site_btn())
        if self.beside and self.lead_btn is not None:            # 詳細：最重要的那一顆佔滿一排，「更多」在它右邊（fit_lead）
            self.actions.items.remove(self.lead_btn)
            self.actions.items.insert(0, self.lead_btn)
            self.more_btn = self.more_action()
            self.actions.items.remove(self.more_btn)
            self.actions.items.insert(1, self.more_btn)
        ctx = None
        for a in self.win.hub.actions(app):            # yeep.json 和外掛加的按鈕（v0.7.0）
            label = a["label"]
            if "{" in label:                            # {sample} 這種：顯示現在的值（v0.8.0）
                from . import plugins as PL
                ctx = ctx if ctx is not None else self.win.hub.action_context(app)
                try:
                    shown, miss = PL.fill({"label": label}, ctx)
                    label = shown["label"] if not miss else PL.PLACEHOLDER.sub(
                        lambda m: CTX_NAMES.get(m.group(1), m.group(1)), label)
                except PL.PluginError:
                    pass
            b = Btn(self.actions, self.win, ("↗ " if a.get("url") else "▤ ") + label, kind="chip",
                    command=lambda a=a: self.win.run_action(self, a))
            self.actions.add(b)
        if v["website_only"] and not v["is_installed"] and not self.beside:
            self.actions.add(self.site_btn())
        for e in app.get("entries", []) if not v["is_installed"] else ():      # 裝好的：收進「⋯ 更多」（v0.52.0），每張卡片只剩開啟和更多
            if e.get("url"):
                self.actions.add(Btn(self.actions, self.win, e["label"], command=lambda u=e["url"]: webbrowser.open(u)))
        if self.more_btn is None:
            self.more_btn = self.more_action()
        if self.win.compact:         # 精簡排法點開的那一格
            self.fold_btn = self.actions.add(self.flow_link(self.actions, "▴ 收起", self.toggle_tile))
        self.update_btn_progress()
        self.draw_band()
        self.queue_fit()

    def site_btn(self):
        app = self.app
        return Btn(self.actions, self.win, f"前往 {app['name']} 網站", kind="primary",
                   command=lambda: webbrowser.open(app["published"]["website"]))

    def more_action(self):
        return self.actions.add(Btn(self.actions, self.win, "⋯ 更多", command=self.on_more, kind="secondary"))

    def fit_lead(self, width):
        """詳細（v0.70.0）：「開啟」拉到和「更多」合起來剛好一整排。每個軟體都在同一個位置、一樣大，不用找。"""
        b, m = self.lead_btn, self.more_btn
        if not self.beside or b is None or m is None or not b.winfo_exists():
            return
        room = width - 2 * PAD - 2 * int(str(self.cget("highlightthickness"))) - self.actions.hgap - m.winfo_reqwidth()
        if b.min_w != room:
            b.min_w = room
            b._paint(False)
            self.actions.queue_reflow()

    # 更新的說明、待收那一版的重點：同一個說法（v0.61.0；以前一個叫「N 條說明」、一個叫「N 個重點」）。
    # 不要比「▾ 3 個重點」長：這一排在窄的卡片、放大的螢幕要和收更新時的「看進度」佔一樣多排，不然一按收更新卡片就變矮
    WHAT_OPEN = "▾ 改了什麼"

    def is_tile(self):
        """精簡排法、而且這一格沒有點開。"""
        return bool(self.win.compact and not self.win.list_mode and not self.tile_open)

    def tile_btn(self, b, longest=""):
        """精簡那一格的按鈕：每顆一樣高；字會變長的（收更新 → 收更新中 3/4）先留好寬度。這樣收的時候旁邊的不用換行，整格不會跳。"""
        b._pad = (b._pad[0], px(self.win, 6))
        if longest:
            b.min_w = b._font.measure(longest) + 2 * b._pad[0]
        b._paint(False)
        return b

    def toggle_tile(self):
        if not self.win.compact or self.win.list_mode:
            return
        self.tile_open = not self.tile_open
        self.refresh(self.v)

    def _tile_click(self, e):
        if e.widget in (self, self.chips, self.actions) and self.v is not None:
            self.toggle_tile()

    def other_update_text(self, v):
        """「有新版」縮成一句話時寫什麼：版本、要下載多大、大概多久；已經下載好的寫它在等什麼。"""
        pub, staged = v.get("published") or {}, v.get("staged")
        if staged:
            waiting = self.app["id"] in self.win.hub.install_on_close()
            return f"另外有新版 v{staged.get('version')} 已經下載好：" + (
                f"你關掉 {self.app['name']} 之後會在背景自動裝好" if waiting else "下次從這裡按「開啟」時先更新再開")
        facts = []
        if v.get("download_size"):
            facts.append("下載" + (" " if v.get("download_size_exact") else "約 ") + estimate.fmt_bytes(v["download_size"]))
        lo, hi = (tuple(v.get("time") or ()) + (None, None))[:2]
        if lo is not None:
            facts.append(estimate.fmt_range(lo, hi))
        return f"另外有新版 v{pub.get('version')}" + (f"（{'，'.join(facts)}）" if facts else "")

    def one_block(self, v, finished=None, compact=False):
        """有新版、又有待收（或剛收完）："receive"＝待收那一塊照舊，「有新版」縮成一行；不是兩件都有 → None（照舊）。
        擁有者的電腦上待收的永遠先：收得了就收，收不了要看原因、複製給那個對話（第 77 條），都是要你做的事；
        自己裝的那一份舊了比較不急。專注中、精簡、下載中照舊。"""
        if compact or not v.get("owner") or not (has_pending(v) or finished) or card_status(v) != "update" or v["dev_folder"] \
                or self.win.focus_active() or (self.busy and self.stage):
            return None
        return "receive"

    def main_action(self, v=None):
        """這張卡片現在的主要按鈕：update／receive／install／website／open（v0.15.0）。"""
        v = v or self.v
        app = self.app
        row = self.win.list_mode or self.is_tile()
        pend = bool(v.get("owner") and has_pending(v))
        if card_status(v) == "update" and not v["dev_folder"]:
            # 列表、精簡只放得下一件（v0.61.0）：有新版、又有待收而且收得了 → 先收（和卡片排法先展開哪一塊一樣）
            return "receive" if row and pend and v.get("can_receive") else "update"
        if pend:
            return "receive" if row else "open"
        if not v["is_installed"]:
            if v["website_only"]:
                return "website"
            return "install" if app.get("role") != "hub" else "open"
        return "open"

    def on_copy_ask(self):
        text = self.win.hub.ask_text(self.app["id"])
        if not text:
            return ""
        try:
            self.win.root.clipboard_clear()
            self.win.root.clipboard_append(text)
        except tk.TclError:
            return ""
        self.say(f"已複製：貼到 {self.app['name']} 的對話就好")
        return text

    def receive_reason(self, v=None):
        """收更新按鈕為什麼不能按（滑鼠移上去看得到，v0.15.0）。"""
        v = v or self.v or {}
        pend = v.get("pending") or {}
        return (v.get("receive_busy") or v.get("receive_note")
                or ("雲端測試還在跑，跑完就能收" if pend.get("ci_state") == "running" else "")
                or ("雲端測試沒有通過：" + (pend.get("ci_text") or "") if pend.get("ci_state") == "failure" else "")
                or "現在收不了：按「⋯」→「收更新前檢查」看原因")

    def receive_left(self, now=None):
        """收更新大約還要多久（v0.16.0）：用這台電腦最近 5 次的中位數，沒有紀錄就用雲端測試的時間估。"""
        t0 = self.recv_t0
        if not t0:
            return ""
        return estimate.remaining_text(self.receive_expected(), (now or time.time()) - t0)

    def receive_expected(self):
        hist = self.win.hub.store.timings(self.app["id"], "receive_s")
        lo, hi, _basis = (self.v or {}).get("receive_time") or (None, None, "")
        return estimate.expected(hist, ((lo + hi) / 2) if lo and hi else None)

    def recv_step(self, line=None):
        """收更新程式印的「3/4」→ (3, 4)；還沒印到 → None。印過就記著（後面是一大堆測試的點點）。"""
        m = re.search(r"(?<![\d/])(\d{1,2})\s*[/／]\s*(\d{1,2})(?![\d/])", (line or self.recv_line or "")[:40])
        if m and int(m.group(2)):
            self._step = (min(int(m.group(1)), int(m.group(2))), int(m.group(2)))
        return self._step if self.bg_receiving else None

    _step = None

    def recv_pct(self, now=None):
        """背景收更新做了幾 %（上緣那條，v0.57.0）：照這台電腦最近收這個軟體花多久算，最多 95；沒有紀錄就看第幾步。不是在背景收 → None。"""
        if not (self.busy and self.bg_receiving):
            return None
        exp = self.receive_expected() if self.recv_t0 else None
        if exp:
            return int(min(95, max(3, 100 * ((now or time.time()) - self.recv_t0) / exp)))
        step = self.recv_step()
        return int(100 * step[0] / step[1]) if step else 3

    recv_t0 = None

    def receiving_text(self):
        """收更新時「待收」那一行改寫的字（v0.57.0）：正在收 v1.2.3　第 3／4 步　大約還要 2 分鐘。沒有在收 → ""。"""
        if not self.busy or not (self.bg_receiving or self.recv_note):
            return ""
        step = self.recv_step()
        base = f"正在收 v{((self.v or {}).get('pending') or {}).get('version') or '?'}"
        where, left = f"第 {step[0]}／{step[1]} 步" if step else self.recv_note, self.receive_left() if self.bg_receiving else ""
        room = self.win.card_width() - 2 * PAD - px(self.win, 40)
        for bits in ((base, where, left), (base, left or where)):      # 放不下就少寫一點，不要變兩行
            text = "　".join(x for x in bits if x)
            if self.f.bold.measure(text) <= room:
                return text
        return base

    # ---- 剛收完（v0.58.0，使用者 2026-12-25）：寫在原本「待收」的位置、一樣高，一分鐘後才收掉 ----
    pend_panel = None
    pend_h = 0

    act_h = 0
    hold_h = 0                   # 收更新按下去那一刻「待收」那一塊多高（HubWindow.start_receive 量的；收完歸零）

    def measure_actions(self):
        """記著按鈕那一排畫在畫面上時多高（精簡的一格剛收完時用，見 _refresh）。"""
        try:
            h = self.actions.winfo_height() if self.actions.winfo_ismapped() else 0
        except tk.TclError:
            return self.act_h
        if h > 1:
            self.act_h = h
        return self.act_h

    def measure_pend(self):
        """記著「待收」那一塊畫在畫面上時多高：重畫之後量到的是 1，收完時就不知道原本多高。"""
        try:
            h = self.pend_panel.winfo_height() if self.pend_panel is not None else 0
        except tk.TclError:
            return self.pend_h
        if h > 1:
            self.pend_h = h
        return self.pend_h

    def finished(self):
        """剛收完、還沒收掉的那一筆（HubWindow.recv_done）；已經有更新的一版在等 → None，直接讓你看新的那一版。"""
        d = getattr(self.win, "recv_done", {}).get(self.app["id"])
        pend = (self.v or {}).get("pending") or {}
        if not d or self.busy or (has_pending(self.v or {}) and pend.get("version") != d["version"]):
            return None
        return d

    def finished_text(self, d, chip=False):
        """放得下就寫花了多久，放不下只寫收完了，不要變兩行。
        列表、精簡的那顆標籤（v0.61.0）：和它換掉的「待收 v…」一樣寬（綠色的「已收 v…」），不然放大的螢幕上
        標籤那一排多 200 px，會被擠到名字下面一行、整列變高。"""
        if chip:
            return f"已收 v{d['version']}"
        base = f"✓ v{d['version']} 收更新完成"
        text = f"{base}　花了 {estimate.fmt_seconds(d['secs'])}"
        room = self.win.card_width() - 2 * PAD - px(self.win, 40)
        return text if self.f.bold.measure(text) <= room else base

    what_at = None               # 「改了什麼」展開的那一塊：從右邊的總覽點進來時捲到那裡（v0.77.0）

    def draw_versions(self, p, r, vers, most=6, first=4, older=2, full=False):
        """更新說明，一次好幾版的每一版一行版本號、下面是說明；最新的多列幾條，前面的每版最重要的一兩條（v0.77.0）。
        每條只寫開頭那句（v0.78.0；一條一兩百字，塞在右邊窄窄的那一塊要捲好幾頁），全文按「看全部」。full：照原樣全部寫出來。回傳下一列。"""
        shown = [x for x in vers if x[2]][:most]
        for i, (ver, _date, notes) in enumerate(shown):
            if len(shown) > 1:
                self.label(p, f"v{ver}", "sub", font=self.f.bold).grid(row=r, column=0, sticky="ew", pady=(8, 0))
            # 項目符號後面不放空白：tk 只在空白斷行，中文長句會讓符號自己留在一行
            said = notes if full else [sources.brief(n, 36) for n in notes[:older if i else first]]
            self.label(p, "\n".join("・" + n for n in said), "body").grid(row=r + 1, column=0, sticky="ew", pady=(2, 0))
            r += 2
        left = len([x for x in vers if x[2]]) - len(shown)
        if left > 0:
            self.label(p, f"前面還有 {left} 版", "muted").grid(row=r, column=0, sticky="ew", pady=(8, 0))
            r += 1
        return r

    def draw_whats_new(self, r, v):
        """右邊的詳細：這台電腦的這一版（和這次一起換過來的前面幾版）多了什麼。從「剛換好的」點進來直接展開（v0.77.0；以前點進來找不到那一句的下文）。"""
        vers = self.win.hub.whats_new(self.app["id"], v["installed"])
        if not vers:
            return r
        box = tk.Frame(self.body, bg=self.t["surface"])
        box.grid(row=r, column=0, sticky="ew", pady=(6, 0))
        box.columnconfigure(0, weight=1)
        rr = 1
        if self.notes_open:
            self.what_at = box
            self.label(box, "這一版多了什麼" if len(vers) < 2 else f"這次 {len(vers)} 版一起換過來，多了什麼", "body", font=self.f.bold).grid(row=0, column=0, sticky="ew")
            rr = self.draw_versions(box, rr, vers)
        fl = Flow(box, self.t["surface"])
        fl.grid(row=rr, column=0, sticky="ew", pady=(4 if self.notes_open else 0, 0))
        if self.notes_open:
            fl.add(self.flow_link(fl, "看全部…", lambda: self.win.open_notes(self.app["id"])))
        self.new_btn = fl.add(self.flow_link(fl, "▴ 收起" if self.notes_open else "▾ 這一版多了什麼", self.toggle_notes))
        return r + 1

    def draw_finished(self, row, d):
        p = self.panel(row, "owner")
        self.label(p, self.finished_text(d), "owner", font=self.f.bold).grid(row=0, column=0, sticky="ew")
        if d.get("window"):
            self.label(p, "收更新視窗還開著，看完可以關掉", "muted").grid(row=1, column=0, sticky="ew", pady=(4, 0))
        fl = Flow(p, p.cget("bg"))
        fl.grid(row=2, column=0, sticky="new", pady=(8, 0))
        fl.add(self.flow_link(fl, "知道了", lambda: self.win.clear_finished(self.app["id"])))
        if self.win.hub.receive_tail(self.app["id"]):
            fl.add(self.flow_link(fl, "看紀錄", self.on_receive_log))
        # 撐成和剛剛那一塊一樣高：下面的卡片不會動
        tk.Frame(p, bg=p.cget("bg"), width=1, height=max(1, d.get("h", 0) - 22)).grid(row=0, column=1, rowspan=3)
        p.rowconfigure(2, weight=1)

    def show_receiving(self):
        """只換字和上緣那條，卡片不重做、不變高。"""
        self.update_btn_progress()
        self.draw_band()
        flow = getattr(self.receive_btn, "master", None)
        if isinstance(flow, Flow):
            flow.reflow()                       # 按鈕的字變寬了：旁邊的「看進度」讓開
        if self.pend_lbl is not None:
            try:
                self.pend_lbl.configure(text=self.receiving_text() or self._pend_text)
            except tk.TclError:
                pass

    def update_btn_progress(self):
        """按鈕自己顯示進度（v0.15.0）：下載、安裝時是「開啟」那顆，背景收更新時是「收更新」那顆。"""
        if self.busy and self.stage and self.open_btn is not None:
            word = "下載中" if self.stage == "download" else "安裝中"
            self.open_btn.set_progress(self.stage_pct, f"{word} {int(self.stage_pct or 0)}%")
        elif self.open_btn is not None:
            self.open_btn.set_progress(None)
        if self.busy and self.bg_receiving and self.receive_btn is not None:
            step = self.recv_step()
            if self.win.list_mode:              # 列表的那顆寬度不變：字不能比「收更新」長
                text = f"收 {step[0]}/{step[1]}" if step else "收更新"
            else:
                text = f"收更新中 {step[0]}/{step[1]}" if step else "收更新中…"
            self.receive_btn.set_progress(self.recv_pct() or 3, text)
        if self.busy:
            self.win.card_touched(self)             # 封面上的進度、右邊那一格（v0.67.0）

    def fade_in(self, steps=6, ms=40):
        """新出現的卡片：外框從主題色淡回平常的顏色（Tk 沒有半透明，只能做到這樣；v0.15.0）。「減少動畫」、休眠、專注時不跑。"""
        if not self.win.motion_ok():
            return False
        if self._fade_job is not None:
            try:
                self.after_cancel(self._fade_job)
            except tk.TclError:
                pass
        a, b = self.t["accent"], self.t["border"]

        def step(i):
            self._fade_job = None
            try:
                if not self.winfo_exists():
                    return
                self.configure(highlightbackground=_mix(a, b, i / steps))
                if i < steps:
                    self._fade_job = self.after(ms, lambda: step(i + 1))
            except tk.TclError:
                pass
        step(0)
        return True

    def status(self, v=None):
        return card_status(v or self.v)

    def draw_data(self, r, data, compact=False):
        """即時數據那一塊：幾個「標籤 值」小方塊＋一行說明＋多久以前。"""
        t = self.t
        box = tk.Frame(self.body, bg=t["surface"])
        box.grid(row=r, column=0, sticky="ew", pady=(2, 4))
        box.columnconfigure(0, weight=1)
        fl = Flow(box, t["surface"], hgap=6, vgap=6)
        fl.grid(row=0, column=0, sticky="ew")
        tones = {"good": (t["good"], t["good_bg"]), "warn": (t["warn"], t["warn_bg"]), "bad": (t["bad"], t["bad_bg"]),
                 "info": (t["accent"], t["info_bg"])}
        vals = []
        for label, value, tone in data["items"]:
            fg, bg = tones.get(tone, (t["text"], t["surface2"]))
            cell = RoundFrame(fl, self.win, r=8, fill=bg, padx=12, pady=5)
            lb = tk.Label(cell, text=label, font=self.f.small, fg=t["muted"] if not tone else fg, bg=bg, anchor="w")
            lb.wrap = False
            lb.grid(row=0, column=0, sticky="w")
            vl = tk.Label(cell, text=value, font=self.f.h3, fg=fg, bg=bg, anchor="w")
            vl.wrap = False
            vl.grid(row=1, column=0, sticky="w")
            vals.append(vl)
            fl.add(cell)
        self.data_vals, self.data_flow, self.data_compact = vals, fl, compact
        line = self.data_line(data, compact)
        if line:
            self.data_lbl = self.label(box, line, "muted")
            self.data_lbl.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.data_box = box
        return r + 1

    def toggle_notes(self):
        self.notes_open = not self.notes_open
        self.refresh(self.v)
        self.win.see_what(self)

    UPDATE_MENU = (("稍後", "on_later"), ("先不要這一版", "on_skip"), ("暫停更新 1 週", "on_pause"))

    def update_menu_items(self):
        """「更新」旁邊 ▾ 的選項（v0.24.0）：[(字, 動作)]。"""
        return [(text, getattr(self, fn)) for text, fn in self.UPDATE_MENU]

    def update_menu(self):
        m = tk.Menu(self, tearoff=0)
        for text, fn in self.update_menu_items():
            m.add_command(label=text, command=fn)
        w = getattr(self, "later_btn", None)
        if w is None or not w.winfo_exists():
            w = self
        try:
            m.tk_popup(w.winfo_rootx(), w.winfo_rooty() + w.winfo_height())
        finally:
            m.grab_release()

    def toggle_owner_notes(self):
        self.owner_notes_open = not self.owner_notes_open
        self.refresh(self.v)
        self.win.see_what(self)

    def on_unqueue(self):
        self.win.hub.unqueue_receive(self.app["id"])
        self.say("已取消排隊")
        self.win.after_change(self)
        self.win.check_queue()

    DOT_COLORS = {"ok": "good", "update": "accent", "receive": "owner", "fix": "warn"}

    def set_dot(self, state):
        self.dot_state = state
        self.dot_color = self.t[self.DOT_COLORS[state]] if state else None
        if self.icon_img is None:                       # 沒有圖示的（名字第一個字）：小圓點疊在角落
            self.icon_lbl.delete("dot")
            if state:
                w = int(self.icon_lbl.cget("width"))
                d = max(9, int(10 * self.win.ui_scale()))
                self.icon_lbl.create_oval(w - d - 1, w - d - 1, w - 1, w - 1, fill=self.dot_color, outline=self.t["surface"],
                                          width=2, tags="dot")
            return
        img = self.icon_img
        if state:
            img = painter(self.win).dotted(self.icon_img, max(9, int(10 * self.win.ui_scale())), self.dot_color,
                                           self.t["surface"], self.t["surface"])
        self.icon_lbl.configure(image=img)
        self.icon_lbl.image = img

    def edge(self):
        """外框的顏色：用方向鍵選到的那張是主題色（v0.32.0）。"""
        return self.t["accent"] if self.win.kb_aid == self.app["id"] else self.t["border"]

    MSG_SETTLE_MS = 10 * 60 * 1000

    said = ("", False)               # 最近說的一句話、是不是壞消息（第一次使用的視窗蓋在上面，也要看得到；v0.74.0）

    def say(self, text, error=False):
        self.said = (text, bool(error))
        self.msg.configure(text=text, fg=self.t["bad"] if error else self.t["muted"])
        self.show_msg()
        # v0.30.0：訊息放 10 分鐘後收成一行淡字（舊訊息不要一直佔位置）；一則訊息只排一次、卡片關掉時取消
        if getattr(self, "_msg_job", None) is not None:
            try:
                self.after_cancel(self._msg_job)
            except tk.TclError:
                pass
            self._msg_job = None
        if text:
            try:
                self._msg_job = self.after(self.MSG_SETTLE_MS, self.settle_msg)
            except tk.TclError:
                pass
        self.win.card_said(self, text, error)

    def own_height(self):
        """這張卡片自己要多高，不算下面那行訊息（v0.57.0）：訊息來來去去，不能讓隔壁那張一下拉長、一下縮短。"""
        h = self.winfo_reqheight()
        if self.msg.winfo_manager():
            pad = self.msg.grid_info().get("pady", 0)
            pad = [int(str(p)) for p in (pad if isinstance(pad, (tuple, list)) else str(pad).split())]
            h -= self.msg.winfo_reqheight() + (pad[0] * 2 if len(pad) == 1 else sum(pad))
        return h

    def show_msg(self):
        """沒有訊息時不佔一行（v0.50.0）。"""
        try:
            if str(self.msg.cget("text")):
                self.msg.grid()
            else:
                self.msg.grid_remove()
        except tk.TclError:
            pass

    def settle_msg(self):
        self._msg_job = None
        if self.busy or self.bg_receiving:             # 還在跑的不動
            return False
        text = str(self.msg.cget("text"))
        first = text.splitlines()[0] if text else ""
        if len(first) > 40:
            first = first[:39] + "…"
        self.msg.configure(text=first, fg=self.t.get("faint", self.t["muted"]))
        return True

    def set_busy(self, on, text=""):
        self.busy = on
        if not on:
            self.stage, self.cancel, self.stage_pct, self.stage_text = None, None, 0, ""
            self.activity = None
        if text:
            self.say(text)
        self.refresh_if_changed(self.win.hub.view(self.app))
        self.win.island_changed()

    def start_stage(self, stage, cancel=None):
        self.stage, self.cancel, self.stage_pct, self.stage_text = stage, cancel, 0, ""
        self.refresh(self.win.hub.view(self.app))
        self.win.island_changed()

    def progress(self, stage, done, total):
        if stage != self.stage:
            self.stage = stage
            self.refresh(self.win.hub.view(self.app))
        pct = (done / total * 100) if total else 0
        self.stage_pct = pct if stage == "install" else min(pct, 99)
        self.stage_text = (("下載中 " + estimate.fmt_bytes(done) + (f" / {estimate.fmt_bytes(total)}" if total else ""))
                           if stage == "download" else f"安裝中 {done}/{total} 個檔案（這一步很快，不能取消）")
        try:
            self.prog.configure(value=self.stage_pct)
            self.prog_lbl.configure(text=self.stage_text)
        except (AttributeError, tk.TclError):
            pass
        self.update_btn_progress()
        self.draw_band()
        self.win.island_changed()

    # ---- 按鈕 ----
    def on_open(self):
        if self.open_btn is not None and not self.open_btn.instate(["disabled"]):
            self.win.open_app(self)

    def on_open_visible(self):
        try:
            self.win.hub.open_visible(self.app["id"])
            self.say("已用一般視窗打開：錯誤訊息會留在那個視窗裡")
        except Exception as e:  # noqa: BLE001
            self.say(f"打不開：{e}", error=True)

    def on_show_log(self):
        info = self.win.hub.last_log(self.app["id"])
        if info is None:
            self.say("還沒有開啟紀錄（從 Yeep Hub 打開過一次之後才有）")
            return None
        name, fail = self.app["name"], self.fail
        why = self.fail_why() if fail else {}
        say = {"head": f"{name} 沒有開起來", "tone": "bad", "why": why.get("title") or why.get("error"), "next": why.get("next"), "act": why.get("act")} if fail else {"head": "上次打開的時候"}
        return LogDialog(self.win, self.app, dict(info, say=say))

    def fail_why(self):
        """一打開就關掉的原因（白話，v0.86.0）：{title, next, act, error}；認不出來的 title 是空的。"""
        from . import openwhy
        return openwhy.explain((self.fail or {}).get("tail"), self.win.hub.owner_mode)

    def on_rename(self):
        cur = self.app["name"]
        orig = self.app.get("orig_name", cur)
        name = ask_text(self.win, f"{orig} 要叫什麼？", "只改這台電腦上 Yeep Hub 顯示的名字（軟體本身不會變）；空白 = 用回原本的名字。",
                        cur, max_len=self.win.hub.NAME_MAX)
        if name is None:
            return
        self.win.hub.rename(self.app["id"], name)
        self.win.rebuild()

    def on_choose_icon(self):
        path = filedialog.askopenfilename(title=f"{self.app['name']} 的圖示（正方形的 PNG、GIF 最好看）",
                                          filetypes=media.FILETYPES)
        if not path:
            return
        try:
            dest = media.import_picture(path, self.win.hub.data_dir, f"icon-{self.app['id']}")
        except media.MediaError as e:
            messagebox.showinfo(self.win.hub.name, str(e), parent=self.win.root)
            return
        self.win.hub.set_icon(self.app["id"], dest)
        self.win.rebuild()

    def on_clear_icon(self):
        media.forget(self.win.hub.data_dir, f"icon-{self.app['id']}")
        self.win.hub.set_icon(self.app["id"], None)
        self.win.rebuild()

    def on_clear_name(self):
        self.win.hub.rename(self.app["id"], "")
        self.win.rebuild()

    def on_launch_args(self):
        hub = self.win.hub
        cur = hub.launch_args(self.app["id"])
        text = ask_text(self.win, f"{self.app['name']} 的啟動參數",
                        "從 Yeep Hub 打開時，接在啟動檔後面的參數（一行，用空白分開；有空白的參數用 \"雙引號\" 包起來）。"
                        "不知道要填什麼就留空。打不開時可以在「⋯」→「看完整的開啟紀錄」看原因。",
                        cur, max_len=hub.ARGS_MAX)
        if text is None:
            return
        try:
            saved = hub.set_launch_args(self.app["id"], text)
        except Exception as e:  # noqa: BLE001
            messagebox.showinfo(hub.name, str(e), parent=self.win.root)
            return
        self.say(f"啟動參數：{saved}" if saved else "不加啟動參數")
        self.win.after_change(self)

    def on_clear_fail(self):
        self.fail = None
        self.refresh(self.win.hub.view(self.app))

    def on_cancel(self):
        if self.cancel is not None:
            self.cancel.set()
            self.say("取消中…")

    def on_pin(self):
        self.win.hub.toggle_pin(self.app["id"])
        self.win.pins = self.win.hub.pins()
        self.pin_btn.configure(text="★" if self.app["id"] in self.win.pins else "☆")
        self.win.draw_dock()
        self.win.layout()

    def on_update(self):
        self.win.start_update(self)

    def on_later(self):
        self.win.hub.snooze(self.app["id"])
        self.say("這次先不更新；下次打開 Yeep Hub 會再提醒")
        self.win.after_change(self)

    def on_skip(self):
        ver = (self.v.get("published") or {}).get("version")
        self.win.hub.skip(self.app["id"], ver)
        self.say(f"先不要 v{ver}；有更新的版本時會再提醒")
        self.win.after_change(self)

    def on_pause(self):
        until = self.win.hub.pause(self.app["id"])
        self.say(f"暫停更新到 {_day(until)}；之後有新版會再提醒，想早點更新按「恢復更新」")
        self.win.after_change(self)

    def on_unpause(self):
        self.win.hub.unpause(self.app["id"])
        self.win.after_change(self)

    def on_unskip(self):
        self.win.hub.unskip(self.app["id"])
        self.win.after_change(self)

    def on_rollback(self):
        self.win.start_rollback(self)

    def on_receive(self):
        self.win.start_receive(self)

    def on_receive_progress(self):
        """背景收更新的進度（v0.13.0）：還要多久、在做什麼（v0.68.0），紀錄收在「看細節」。"""
        from . import receivelog as RL
        info = {"path": RL.tail_path(self.app["id"]), "text": "",
                "info": f"v{((self.v or {}).get('pending') or {}).get('version') or '?'}　背景收更新中"}
        return ReceiveProgress(self.win, self.app, info)

    def on_receive_log(self):
        """收更新視窗最後幾行（v0.10.0）。"""
        hub = self.win.hub
        aid = self.app["id"]
        fail = (self.v or {}).get("receive_fail") or hub.receive_fail(aid) or {}
        last = hub.last_receive(aid) or {}
        why = fail.get("why") or {}
        secs = last.get("secs") if last and (not fail or str(last.get("version")) == str(fail.get("version"))) else None
        took = f"花了 {estimate.fmt_seconds(secs)}" if secs else ""
        if fail:
            say = {"head": f"v{fail.get('version') or '?'} 沒有收成", "tone": "bad", "why": why.get("title"), "next": why.get("next"), "act": why.get("action")}
        elif last.get("done"):
            say = {"head": f"v{last.get('version') or '?'} 收好了", "tone": "good", "next": "已經發佈，大家下次打開就會看到這一版。"}
        else:
            say = {"head": "上次收更新的時候"}
        from . import receivelog as RL
        when = fail.get("when") or (_when(last["at"]) if last.get("at") else "")
        info = {"path": RL.tail_path(aid), "text": "\n".join(hub.receive_tail(aid)), "info": "　".join(x for x in (when, took) if x), "say": say}
        return LogDialog(self.win, self.app, info, kind="receive")

    def more_items(self):
        """「⋯ 更多」選單的項目：[(文字, 動作)]，None 是分隔線。"""
        v = self.v or {}
        app, hub, aid = self.app, self.win.hub, self.app["id"]
        role_hub = app.get("role") == "hub"
        items, adv, look = [], [], []
        # 先放人會想做的事；改樣子、進階各收成一個子選單（v0.52.0；以前一長串 17 項，沒有人看得完）
        if v.get("website_only"):
            items.append(("打開它的網站", lambda: webbrowser.open(app["published"]["website"])))
        if v.get("is_installed"):
            for e in app.get("entries", []):
                if e.get("url"):
                    items.append((e["label"] + "（網頁）", lambda u=e["url"]: webbrowser.open(u)))
        hand = hub.handoffs(aid)     # 帶著現在的資料打開別的軟體（v0.17.0）
        for to, name, ctx in hand:
            items.append((f"用 {name} 打開（{'、'.join(f'{k} {v}' for k, v in ctx.items())}）",
                          lambda to=to, ctx=ctx: self.win.handoff(aid, to, ctx)))
        if items:
            items.append(None)
        if not role_hub and not v.get("is_installed"):
            items.append(("已經裝了：選資料夾…", self.on_choose_folder))
            if not v.get("website_only"):
                items.append(("安裝到別的地方…", self.on_install_new))
        if v.get("folder") and os.path.isdir(v["folder"]):
            # 路徑寫在這裡（v0.61.0，以前在每張卡片最下面佔兩行）；一般使用者照舊不寫路徑（v0.52.0），展示模式只有資料夾名稱
            show = hub.owner_mode or not v.get("is_installed")
            items.append((f"打開資料夾（{hub.display_folder(v['folder'])}）" if show else "打開資料夾", lambda: open_path(v["folder"])))
            clone = (v.get("owner") or {}).get("clone")
            if clone and hub.show_owner and os.path.isdir(clone) \
                    and os.path.normcase(os.path.abspath(clone)) != os.path.normcase(os.path.abspath(v["folder"])):
                items.append((f"打開收更新用的資料夾（{hub.display_folder(clone)}）", lambda: open_path(clone)))
        if v.get("rollback") and not v.get("dev_folder"):
            items.append(("還原上一版…", self.on_rollback))
        if v.get("is_installed") and not v.get("dev_folder") and not v.get("website_only") and not v.get("local"):
            mode = hub.auto_update_mode(aid)                 # v0.34.0：這個軟體要不要自動更新，可以和總開關不一樣
            items.append(("sub", "自動更新這個軟體：" + dict(hub.AUTO_MODES)[mode]
                          + ("（現在" + ("開" if hub.auto_update_on() else "關") + "）" if mode == "follow" else ""),
                          [(("● " if mode == k else "○ ") + text, lambda k=k: self.on_auto_mode(k)) for k, text in hub.AUTO_MODES]))
        if getattr(self, "update_folded", False):          # 卡片上「有新版」只剩一句話（v0.61.0）：這兩個選項放這裡，「暫停更新 1 週」本來就在下面
            ver = (v.get("published") or {}).get("version")
            items.append((f"新版 v{ver}：稍後再提醒", self.on_later))
            items.append((f"新版 v{ver}：先不要這一版", self.on_skip))
        if v.get("skipped"):
            items.append(("取消「先不要這一版」", self.on_unskip))
        if v.get("paused_until"):
            items.append((f"恢復更新（暫停到 {_day(v['paused_until'])}）", self.on_unpause))
        elif getattr(self, "update_folded", False) or (not role_hub and v.get("is_installed") and not v.get("dev_folder")):
            items.append(("暫停更新 1 週", self.on_pause))
        hidden = aid in (hub.ui_get("card_data_hidden") or [])
        if v.get("data") or hidden:
            items.append(("顯示卡片上的數據" if hidden else "隱藏卡片上的數據（例如分享螢幕時）",
                          lambda: self.win.toggle_card_data(aid, hidden)))
        look.append(("改名字…", self.on_rename))
        if app.get("orig_name"):
            look.append((f"用回原本的名字（{app['orig_name']}）", self.on_clear_name))
        look.append(("換圖示…（PNG、GIF）", self.on_choose_icon))
        if app.get("icon_file"):
            look.append(("用回原本的圖示", self.on_clear_icon))
        if self.beside:                                    # 首頁是封面牆、冰箱：換的是封面（v0.71.0）
            look += self.win.cover_items(aid)
        else:
            look.append(("換卡片圖片…（PNG、GIF）", self.on_choose_picture))
            if hub.ui_get("card_pics", {}).get(aid):
                look.append(("用回軟體截圖", self.on_clear_picture))
        look += [("往前移一格（也可以直接拖卡片的名字）", lambda: self.win.nudge_card(aid, -1)),
                 ("往後移一格", lambda: self.win.nudge_card(aid, 1))]
        items += [None, ("sub", "名字、圖示、順序", look)]
        if not role_hub:               # 一鍵打開一組軟體（v0.16.0）
            items.append(("加入一鍵組合…", lambda: self.win.ask_add_to_set(aid)))
            for name in hub.sets_of(aid):
                items.append((f"從組合「{name}」拿掉", lambda n=name: (hub.remove_from_set(n, aid), self.win.draw_dock())))
            if v.get("is_installed"):
                adv.append(("換資料夾…", self.on_choose_folder))
            args = hub.launch_args(aid)
            adv += [("啟動參數…" + (f"（{args[:20]}{'…' if len(args) > 20 else ''}）" if args else ""), self.on_launch_args),
                    ("看完整的開啟紀錄", self.on_show_log), ("用一般視窗開（看得到錯誤訊息）", self.on_open_visible)]
        adv.append(("這個軟體的動態", lambda: self.win.open_activity(aid)))
        if v.get("is_installed") and v.get("dev_folder") and not v.get("can_open", True) and not v.get("website_only"):
            adv.append(("安裝發佈版到別的資料夾…", self.on_install_new))
        if app.get("repo"):
            adv.append(("在 GitHub 上看", lambda: webbrowser.open(f"https://github.com/{app['repo']}")))
        items.append(("sub", "進階（打不開時看這裡）" if not role_hub else "進階", adv))
        if app.get("local"):
            items.append(None)
            if v.get("update_offer"):
                items.append(("允許從 GitHub 更新…", self.on_allow_updates))
            elif v.get("local_updates"):
                items.append(("不要再從 GitHub 更新這個軟體", self.on_forbid_updates))
            items.append(("拿掉這張卡片（資料夾裡的東西不動）", self.on_remove_local))
        return items

    def all_more_items(self):
        """「⋯ 更多」連子選單裡的都攤開：[(文字, 動作)]。"""
        out = []
        for it in self.more_items():
            if it is not None:
                out += list(it[2]) if it[0] == "sub" else [it]
        return out

    ALLOW_TEXT = ("要讓 Yeep Hub 從 GitHub 更新「{name}」嗎？\n\n"
                  "來源：github.com/{repo} 最新的正式 Release（這是這個軟體自己的 yeep.json 寫的，不是 Yeep Hub 的清單）。\n\n"
                  "· 只有你按「更新」才會下載、安裝，不會自動更新。\n"
                  "· 下載後比對 GitHub 給的 SHA-256，不一樣或沒有就不裝。\n"
                  "· 上一版會留著，可以一鍵還原。\n"
                  "· 這等於信任這個 repo 的作者：新版的程式會在你的電腦上執行。不認識的來源請按取消。")

    def on_allow_updates(self):
        hub, aid = self.win.hub, self.app["id"]
        repo = hub.local_update_offer(hub.app(aid))
        if not repo:
            return False
        if not messagebox.askokcancel(hub.name, self.ALLOW_TEXT.format(name=self.app["name"], repo=repo),
                                      parent=self.win.root, default=messagebox.CANCEL):
            return False
        win, name = self.win, self.app["name"]
        hub.allow_local_updates(aid)
        win.rebuild()                       # 這個軟體的資料換了（多了發佈的來源）：卡片重畫，這張（self）之後不能再用
        win.show_flash(f"之後會檢查 {name} 在 GitHub（{repo}）有沒有新版；要停掉：卡片「⋯ 更多」")
        win.run_bg(None, lambda: hub.refresh(auto=True, only=[aid]), lambda *_a: win.refresh_cards())
        return True

    def on_forbid_updates(self):
        win, name = self.win, self.app["name"]
        win.hub.forbid_local_updates(self.app["id"])
        win.rebuild()
        win.show_flash(f"不再從 GitHub 更新 {name}（已經裝好的版本不動）")

    def on_install_default(self):
        """一鍵裝到平常的位置，不用先選資料夾（v0.42.0 只有開發資料夾，v0.52.0 起每個軟體都是）；找不到合適的位置才讓你選。
        要裝到別的地方：「⋯ 更多」→「安裝到別的地方…」。"""
        folder = self.win.hub.default_install_folder(self.app)
        if not folder:
            return self.on_install_new()
        self.say(f"安裝到 {self.win.hub.display_folder(folder)}…")
        self.win.start_update(self, folder=folder, new=True)
        return folder

    def on_remove_local(self):
        if messagebox.askokcancel(self.win.hub.name, f"拿掉「{self.app['name']}」這張卡片？\n"
                                  "只是不顯示在 Yeep Hub 裡，資料夾裡的東西都不會動。之後想加回來：「⋯」→「加入既有資料夾」。",
                                  parent=self.win.root):
            self.win.hub.remove_local(self.app["id"])
            self.win.rebuild()

    def on_auto_mode(self, mode):
        hub, aid = self.win.hub, self.app["id"]
        hub.set_auto_update_mode(aid, mode)
        self.say("自動更新：" + dict(hub.AUTO_MODES)[hub.auto_update_mode(aid)])
        if hub.auto_update_for(aid) and (self.v or {}).get("update"):
            self.win.auto_update(aid)                        # 剛改成自動、現在就有新版：直接更新
        return hub.auto_update_mode(aid)

    def on_more(self):
        m = tk.Menu(self, tearoff=0)
        for it in self.more_items():
            if it is None:
                m.add_separator()
            elif it[0] == "sub":                    # 子選單（v0.34.0）：("sub", 標題, [(文字, 動作)])
                sub = tk.Menu(m, tearoff=0)
                for text, fn in it[2]:
                    sub.add_command(label=text, command=fn)
                m.add_cascade(label=it[1], menu=sub)
            else:
                m.add_command(label=it[0], command=it[1])
        try:
            m.tk_popup(self.more_btn.winfo_rootx(), self.more_btn.winfo_rooty() + self.more_btn.winfo_height())
        finally:
            m.grab_release()

    def on_choose_picture(self):
        path = filedialog.askopenfilename(title=f"{self.app['name']} 的卡片圖片", filetypes=media.FILETYPES)
        if path:
            err = self.win.set_card_picture(self.app["id"], path)
            if err:
                messagebox.showinfo(self.win.hub.name, err, parent=self.win.root)

    def on_clear_picture(self):
        self.win.set_card_picture(self.app["id"], None)

    def on_choose_folder(self):
        d = filedialog.askdirectory(title=f"{self.app['name']} 裝在哪個資料夾？", mustexist=True)
        if d:
            self.win.hub.set_folder(self.app["id"], d)
            self.win.after_change(self)

    def on_install_new(self):
        parent = filedialog.askdirectory(title=f"要把 {self.app['name']} 裝在哪個資料夾裡？", mustexist=True)
        if not parent:
            return
        folder = self.win.hub.default_new_folder(self.app, parent)
        if not messagebox.askokcancel(self.win.hub.name, f"安裝到：\n{folder}", parent=self.win.root):
            return
        self.win.start_update(self, folder=folder, new=True)
