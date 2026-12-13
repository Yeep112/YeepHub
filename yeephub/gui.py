"""Yeep Hub 的視窗（tkinter，標準函式庫，Python 3.9 可以跑，不用裝任何套件）。

設計（v0.2.0）
  ‧ 上方漸層標題列：名字、一句話總覽（幾個有新版、幾個等你收）、搜尋（Ctrl+F，Enter 直接開第一個）。
  ‧ 篩選小標籤：全部／有新版／等你收／已安裝／還沒裝；排序：常用（開最多次的在前）或名稱；
    釘選 ☆ 的軟體排在最前面。軟體按 apps.json 的 group 分組。
  ‧ 卡片：截圖、圖示、版本和狀態小標籤、說明、更新區（更新／稍後／略過這一版，下載中可以取消）、
    擁有者區（Claude 準備好的版本＋雲端測試＋收更新）、按鈕（開啟、更多 ⋯）。
  ‧ 兩種排法：卡片（有截圖，視窗寬就多欄）和精簡（沒有截圖，軟體很多時一眼看完）。
  ‧ 淺色／深色：跟著 Windows 的設定，也可以自己切換（會記住）。
  ‧ 軟體變多也不擠：欄數跟著視窗寬度走，按鈕放不下會換行，內容超出可以捲動；自我測試會用 40 個假軟體檢查。
花時間的事（查版本、下載、安裝、收更新）都在背景執行緒做，畫面不會卡住；結果用 queue 傳回畫面。
"""
from __future__ import annotations

import math
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from tkinter import filedialog, messagebox, ttk

from . import ROOT, __version__, estimate, procs, textfix
from .taskbar import set_app_id
from .hub import Hub

PAD = 16
GAP = 14
MIN_CARD = 330          # 卡片最窄（欄數 = 可用寬度 ÷ 這個）
MIN_ROW = 520           # 精簡排法一列最窄
MAX_COLS = 4

THEMES = {
    "light": {
        "bg": "#f3f5fa", "surface": "#ffffff", "surface2": "#eef1f8", "border": "#e1e6f0",
        "text": "#1c2333", "sub": "#4d566b", "muted": "#6f7a8f", "accent": "#4f6bed", "accent2": "#3d57d6",
        "on_accent": "#ffffff", "good": "#13865a", "good_bg": "#e3f6ec", "warn": "#a65c00", "warn_bg": "#fff1dc",
        "bad": "#c93636", "bad_bg": "#fde8e8", "owner": "#7448d8", "owner_bg": "#f1ebff",
        "info_bg": "#edf1ff", "grad": ("#4f6bed", "#8b5cf6"), "on_grad": "#ffffff", "on_grad2": "#e4e8ff",
        "glass": "#ffffff", "glass_fg": "#3d57d6", "glass_hover": "#eef1ff",
    },
    "dark": {
        "bg": "#11141b", "surface": "#1a1f2b", "surface2": "#232a38", "border": "#2c3445",
        "text": "#e8ecf4", "sub": "#b3bbcc", "muted": "#8f9ab0", "accent": "#7b93ff", "accent2": "#94a8ff",
        "on_accent": "#0f1320", "good": "#49d18f", "good_bg": "#173326", "warn": "#f2b45a", "warn_bg": "#3a2b14",
        "bad": "#ff7a7a", "bad_bg": "#3a1c1f", "owner": "#b79bff", "owner_bg": "#2a2240",
        "info_bg": "#1f2742", "grad": ("#3046b8", "#6a3fc9"), "on_grad": "#ffffff", "on_grad2": "#d6dcff",
        "glass": "#ffffff", "glass_fg": "#3046b8", "glass_hover": "#e9ecff",
    },
}

GROUP_OTHER = "其他"
PINNED = "★"


def _when(ts):
    return time.strftime("%m/%d %H:%M", time.localtime(ts)) if ts else ""


def system_dark():
    """Windows 設定成深色模式了嗎（讀 AppsUseLightTheme；讀不到就當淺色）。"""
    if not sys.platform.startswith("win"):
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except Exception:  # noqa: BLE001
        return False


def _mix(c1, c2, t):
    t = min(1.0, max(0.0, t))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def asset(rel):
    """apps.json 裡的相對路徑（icons/…、shots/…）→ docs 底下的檔案；沒有就 None。"""
    if not rel or "://" in rel or ".." in rel:
        return None
    p = os.path.join(ROOT, "docs", *rel.split("/"))
    return p if os.path.isfile(p) else None


def card_status(v):
    """卡片的狀態：update / skipped / latest / missing / dev / website / unknown。"""
    pub = v.get("published") or {}
    if v["dev_folder"]:
        return "dev"
    if v["website_only"]:
        return "website"
    if not v["is_installed"]:
        return "missing"
    if v["update"]:
        if v["skipped"] == pub.get("version"):
            return "skipped"
        if v["hidden"]:
            return "latest"
        return "update"
    return "latest" if pub.get("version") else "unknown"


def has_pending(v):
    p = v.get("pending")
    return bool(p and p.get("version") and not p.get("same_as_main"))


FAMILIES = {"win": ["Microsoft JhengHei UI", "Microsoft JhengHei"], "darwin": ["PingFang TC", "Heiti TC"],
            "other": ["Noto Sans CJK TC", "Noto Sans TC", "WenQuanYi Zen Hei", "WenQuanYi Micro Hei"]}


def pick_family(root):
    """有中文字的字型（Windows 正黑體、Mac 蘋方；都沒有就用系統預設）。"""
    key = "win" if sys.platform.startswith("win") else "darwin" if sys.platform == "darwin" else "other"
    have = set(tkfont.families(root))
    for fam in FAMILIES[key]:
        if fam in have:
            return fam
    return tkfont.nametofont("TkDefaultFont").actual("family")


class Fonts:
    def __init__(self, root):
        fam = pick_family(root)
        self.family = fam
        self.h1 = tkfont.Font(root, family=fam, size=18, weight="bold")
        self.h2 = tkfont.Font(root, family=fam, size=12, weight="bold")
        self.h3 = tkfont.Font(root, family=fam, size=11, weight="bold")
        self.body = tkfont.Font(root, family=fam, size=10)
        self.bold = tkfont.Font(root, family=fam, size=10, weight="bold")
        self.small = tkfont.Font(root, family=fam, size=9)
        self.chip = tkfont.Font(root, family=fam, size=9, weight="bold")
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family=fam)
            except Exception:  # noqa: BLE001
                pass


class Images:
    """PNG 只讀一次；縮小用 subsample（整數倍），同一個倍數也只做一次。"""

    def __init__(self):
        self.full, self.small = {}, {}

    def load(self, path):
        if path not in self.full:
            try:
                self.full[path] = tk.PhotoImage(file=path)
            except Exception:  # noqa: BLE001
                self.full[path] = None
        return self.full[path]

    def fit(self, path, max_w, max_h=None):
        """縮到放得進 max_w×max_h 的最大尺寸。tk 只能整數倍放大（zoom）、縮小（subsample），
        所以用「放大 a 倍再縮小 b 倍」（a ≤ 3、b ≤ 8）湊出最接近的比例；結果會快取。"""
        img = self.load(path) if path else None
        if img is None:
            return None
        target = max_w / max(1, img.width())
        if max_h:
            target = min(target, max_h / max(1, img.height()))
        a, b = scale_fraction(target)
        key = (path, a, b)
        if key not in self.small:
            out = img.zoom(a, a) if a > 1 else img
            self.small[key] = out.subsample(b, b) if b > 1 else out
        return self.small[key]


def scale_fraction(target, max_zoom=3, max_sub=8):
    """不超過 target 的最大 a/b（1 ≤ a ≤ max_zoom、1 ≤ b ≤ max_sub）；target ≥ 1 時回傳 (1, 1)（不放大）。"""
    if target >= 1:
        return 1, 1
    best = (1, max_sub)
    for b in range(1, max_sub + 1):
        for a in range(1, max_zoom + 1):
            if a < b and a / b <= target + 1e-9 and a / b > best[0] / best[1]:
                best = (a, b)
    return best


class Btn(tk.Label):
    """平面按鈕（顏色跟著主題走，滑過去會變色，可以用 Tab 移過來按 Enter／空白鍵）。
    state()／instate() 和 ttk 的按鈕一樣用。"""

    def __init__(self, master, win, text, command=None, kind="secondary", font=None, **kw):
        self.win, self.kind, self.command = win, kind, command
        self._disabled = False
        f = font or (win.f.bold if kind in ("primary", "glass", "owner") else
                     win.f.chip if kind.startswith("chip") else win.f.body)
        padx, pady = (10, 3) if kind.startswith("chip") else (14, 5)
        super().__init__(master, text=text, font=f, cursor="hand2", padx=padx, pady=pady, bd=0,
                         highlightthickness=1, takefocus=1, **kw)
        self._paint(False)
        self.bind("<Enter>", lambda e: self._paint(True))
        self.bind("<Leave>", lambda e: self._paint(False))
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Return>", self._click)
        self.bind("<space>", self._click)

    def colors(self, hover):
        t = self.win.t
        parent = self.master.cget("bg")
        if self.kind == "primary":
            return (t["accent2"] if hover else t["accent"]), t["on_accent"], t["accent"]
        if self.kind == "owner":
            c = _mix(t["owner"], "#000000", 0.15) if hover else t["owner"]
            return c, "#ffffff", c
        if self.kind == "danger":
            return t["bad_bg"], t["bad"], t["bad"]
        if self.kind == "ghost":
            c = t["surface2"] if hover else parent
            return c, t["accent"], c
        if self.kind == "chip":
            return (t["surface2"] if hover else t["surface"]), t["sub"], t["border"]
        if self.kind == "chip_on":
            return t["accent"], t["on_accent"], t["accent"]
        if self.kind == "glass":
            c = t["glass_hover"] if hover else t["glass"]
            return c, t["glass_fg"], c
        return (t["surface2"] if hover else t["surface"]), t["text"], t["border"]

    def _paint(self, hover):
        t = self.win.t
        if self._disabled:
            bg, fg, border = t["surface2"], t["muted"], t["border"]
        else:
            bg, fg, border = self.colors(hover)
        self.configure(bg=bg, fg=fg, activebackground=bg, highlightbackground=border, highlightcolor=t["accent"],
                       cursor="arrow" if self._disabled else "hand2")

    def _click(self, _e=None):
        if not self._disabled and self.command:
            self.command()
        return "break"

    def invoke(self):
        self._click()

    def state(self, specs=None):
        if specs is None:
            return ("disabled",) if self._disabled else ()
        for s in specs:
            if s == "disabled":
                self._disabled = True
            elif s == "!disabled":
                self._disabled = False
        self._paint(False)
        return ()

    def instate(self, specs):
        if "disabled" in specs:
            return self._disabled
        if "!disabled" in specs:
            return not self._disabled
        return True


class Flow(tk.Frame):
    """一排按鈕／小標籤：放不下就換行（視窗窄的時候不會被切掉）。"""

    def __init__(self, master, bg, hgap=6, vgap=6):
        super().__init__(master, bg=bg, height=1)
        self.items, self.hgap, self.vgap = [], hgap, vgap
        self._last_w = 0
        self._job = None
        self.bind("<Configure>", self._on_conf)

    def add(self, w):
        self.items.append(w)
        if self._job is None:
            self._job = self.after_idle(self.reflow)
        return w

    def destroy(self):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        super().destroy()

    def clear(self):
        for w in self.items:
            w.destroy()
        self.items = []

    def _on_conf(self, e):
        if e.width != self._last_w:
            self._last_w = e.width
            self.reflow()

    def reflow(self):
        self._job = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        width = self.winfo_width()
        if width <= 1:
            width = max(1, self.master.winfo_width() - 2 * PAD)
        x = y = row_h = 0
        for w in self.items:
            if not w.winfo_exists():
                continue
            ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + ww > width:
                x, y, row_h = 0, y + row_h + self.vgap, 0
            w.place(in_=self, x=x, y=y)
            x += ww + self.hgap
            row_h = max(row_h, wh)
        h = max(1, y + row_h)
        if int(self.cget("height")) != h:
            self.configure(height=h)


class ScrollFrame(tk.Frame):
    """直的放不下就能捲動（滑鼠滾輪也可以）。"""

    def __init__(self, master, win):
        super().__init__(master, bg=win.t["bg"])
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, bg=win.t["bg"])
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Hub.Vertical.TScrollbar")
        self.inner = tk.Frame(self.canvas, bg=win.t["bg"])
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.bar.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        # 整個視窗只有這一塊會捲：滑鼠在哪裡滾都捲它（游標在卡片上也可以）
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)
        self.canvas.bind_all("<Button-4>", lambda e: self._scroll(-3))
        self.canvas.bind_all("<Button-5>", lambda e: self._scroll(3))

    def _scroll(self, n):
        try:
            if self.canvas.yview() != (0.0, 1.0):
                self.canvas.yview_scroll(n, "units")
        except tk.TclError:
            pass

    def _on_wheel(self, e):
        step = -1 if e.delta > 0 else 1
        if sys.platform == "darwin":
            step = -e.delta
        self._scroll(step * 3)


def _descendants(w):
    for c in w.winfo_children():
        yield c
        yield from _descendants(c)


def open_path(path):
    """用系統預設的程式打開紀錄檔或資料夾。"""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# 一個軟體的卡片
# ---------------------------------------------------------------------------
class Card(tk.Frame):
    def __init__(self, master, win, app):
        self.win, self.app, self.t, self.f = win, app, win.t, win.f
        super().__init__(master, bg=self.t["surface"], highlightthickness=1, highlightbackground=self.t["border"],
                         highlightcolor=self.t["accent"])
        self.busy = False
        self.notes_open = False
        self.cancel = None
        self.stage = None
        self.stage_pct, self.stage_text = 0, ""
        self.v = None
        self.fail = None           # 一開就結束：{"code", "log", "tail"}
        self.open_btn = None
        self.prog = self.prog_lbl = None
        self._width = 0
        self._fit_job = None
        self.columnconfigure(0, weight=1)
        S = self.t["surface"]
        # 截圖（精簡排法時藏起來；沒有截圖就用它的顏色畫一塊）
        self.shot_path = asset(app.get("screenshot"))
        self.thumb = tk.Label(self, bg=self.t["surface2"], bd=0, cursor="hand2")
        self.thumb.wrap = False
        self.thumb.bind("<Double-Button-1>", lambda e: self.on_open())
        # 標題列
        head = tk.Frame(self, bg=S)
        head.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(PAD - 4, 0))
        head.columnconfigure(1, weight=1)
        self.head = head
        self.icon_lbl = tk.Label(head, bg=S, bd=0)
        self.icon_lbl.wrap = False
        icon = win.img.fit(asset(app.get("icon")), 36)
        if icon is not None:
            self.icon_lbl.configure(image=icon)
        else:
            self.icon_lbl.configure(text=app["name"][:1], font=self.f.h2, fg="#ffffff",
                                    bg=app.get("color") or self.t["accent"], width=2)
        self.icon_lbl.grid(row=0, column=0, rowspan=2, sticky="nw", padx=(0, 10), pady=(2, 0))
        title = app["name"] + ("（本身）" if app.get("role") == "hub" else "")
        self.title_lbl = tk.Label(head, text=title, font=self.f.h2, bg=S, fg=self.t["text"], anchor="w",
                                  justify="left")
        self.title_lbl.grid(row=0, column=1, sticky="w")
        self.pin_btn = Btn(head, win, "☆", command=self.on_pin, kind="ghost", font=self.f.h3)
        self.pin_btn.configure(padx=6, pady=0)
        self.pin_btn.grid(row=0, column=2, sticky="ne")
        self.chips = Flow(head, S, hgap=5, vgap=4)
        self.chips.grid(row=1, column=1, columnspan=2, sticky="ew", pady=(3, 0))
        self.tag_lbl = tk.Label(self, text=app.get("tagline", ""), font=self.f.body, bg=S, fg=self.t["sub"],
                                anchor="w", justify="left")
        self.tag_lbl.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(8, 0))
        extra = []
        if app.get("requires"):
            extra.append("需要：" + app["requires"])
        if app.get("disclaimer"):
            extra.append(app["disclaimer"])
        self.extra_lbl = tk.Label(self, text="\n".join(extra), font=self.f.small, bg=S, fg=self.t["muted"],
                                  anchor="w", justify="left")
        if extra:
            self.extra_lbl.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(4, 0))
        self.body = tk.Frame(self, bg=S)
        self.body.grid(row=4, column=0, sticky="ew", padx=PAD, pady=(8, 0))
        self.body.columnconfigure(0, weight=1)
        self.actions = Flow(self, S)
        self.actions.grid(row=5, column=0, sticky="ew", padx=PAD, pady=(10, 0))
        self.msg = tk.Label(self, text="", font=self.f.small, bg=S, fg=self.t["muted"], anchor="w", justify="left")
        self.msg.grid(row=6, column=0, sticky="ew", padx=PAD, pady=(6, PAD - 4))
        self.rowconfigure(7, weight=1)
        self.bind("<Configure>", self._on_resize)
        self.bind("<Enter>", lambda e: self.configure(highlightbackground=self.t["accent"]))
        self.bind("<Leave>", lambda e: self.configure(highlightbackground=self.t["border"]))

    # ---- 尺寸 ----
    def _on_resize(self, e):
        if abs(e.width - self._width) > 2:
            self._width = e.width
            self.queue_fit()

    def queue_fit(self):
        if self._fit_job is None:
            self._fit_job = self.after_idle(self.fit)

    def destroy(self):
        if self._fit_job is not None:
            try:
                self.after_cancel(self._fit_job)
            except tk.TclError:
                pass
            self._fit_job = None
        super().destroy()

    def fit(self):
        """截圖和文字寬度跟著卡片走：視窗變窄時換行，不會被切掉。"""
        self._fit_job = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        width = self.winfo_width()
        if width <= 1:
            return
        width = min(width, self.win.card_width())   # 卡片被撐寬時，照欄寬重算，下一輪就縮回來
        if self.win.compact:
            self.thumb.grid_remove()
        elif self.shot_path:
            img = self.win.img.fit(self.shot_path, width - 2, int(width * 0.62))
            if img is not None:
                self.thumb.configure(image=img, text="")
                self.thumb.grid(row=0, column=0, sticky="ew")
        else:
            self.thumb.configure(image="", text=self.app["name"], font=self.f.h1, fg="#ffffff",
                                 bg=self.app.get("color") or self.t["accent"], height=3,
                                 wraplength=max(120, width - 60))
            self.thumb.grid(row=0, column=0, sticky="ew")
        left = self.winfo_rootx()
        side = self.icon_lbl.winfo_reqwidth() + 10 + self.pin_btn.winfo_reqwidth() + 8
        self.title_lbl.configure(wraplength=max(80, width - 2 * PAD - side - 12))
        for w in _descendants(self):
            if w.winfo_class() != "Label" or isinstance(w, Btn) or not getattr(w, "wrap", True) \
                    or w is self.title_lbl:
                continue
            # 區塊左右的留白一樣寬：可用寬度 = 卡片寬 − 2 × 左邊的距離（再留一點邊）
            x = (w.winfo_rootx() - left) if w.winfo_ismapped() else PAD + 12
            w.configure(wraplength=max(100, width - 2 * x - 12))
        for fl in [self.chips, self.actions] + [w for w in _descendants(self.body) if isinstance(w, Flow)]:
            fl.reflow()

    # ---- 內容 ----
    def chip(self, text, tone="muted"):
        t = self.t
        fg, bg = {"good": (t["good"], t["good_bg"]), "warn": (t["warn"], t["warn_bg"]),
                  "bad": (t["bad"], t["bad_bg"]), "owner": (t["owner"], t["owner_bg"]),
                  "info": (t["accent"], t["info_bg"])}.get(tone, (t["sub"], t["surface2"]))
        lbl = tk.Label(self.chips, text=text, font=self.f.chip, fg=fg, bg=bg, padx=8, pady=1)
        lbl.wrap = False
        return self.chips.add(lbl)

    def label(self, parent, text, kind="body", **kw):
        t = self.t
        fg = {"body": t["text"], "sub": t["sub"], "muted": t["muted"], "accent": t["accent"], "warn": t["warn"],
              "owner": t["owner"], "bad": t["bad"], "good": t["good"]}[kind]
        font = kw.pop("font", self.f.small if kind == "muted" else self.f.body)
        return tk.Label(parent, text=text, font=font, fg=fg, bg=parent.cget("bg"), anchor="w", justify="left", **kw)

    def link(self, parent, text, command):
        lbl = self.label(parent, text, "accent", cursor="hand2")
        lbl.bind("<Button-1>", lambda e: command())
        return lbl

    def panel(self, row, tone):
        """有底色的區塊（更新、擁有者、下載中、開啟失敗）。"""
        bg = {"info": self.t["info_bg"], "owner": self.t["owner_bg"], "plain": self.t["surface2"],
              "bad": self.t["bad_bg"]}[tone]
        f = tk.Frame(self.body, bg=bg, padx=12, pady=10)
        f.grid(row=row, column=0, sticky="ew", pady=(6, 2))
        f.columnconfigure(0, weight=1)
        return f

    def refresh(self, v):
        self.v = v
        app = self.app
        for w in self.body.winfo_children():
            w.destroy()
        self.chips.clear()
        self.actions.clear()
        self.prog = self.prog_lbl = None
        self.pin_btn.configure(text="★" if app["id"] in self.win.pins else "☆")
        pub = v.get("published") or {}
        status = card_status(v)
        compact = self.win.compact          # 精簡排法：只留名字、狀態和按鈕（軟體很多時一眼看完）
        if compact:
            self.extra_lbl.grid_remove()
        elif self.extra_lbl.cget("text"):
            self.extra_lbl.grid()
        # 小標籤
        if v["installed"]:
            self.chip(f"v{v['installed']}")
        tone, text = {"update": ("warn", f"有新版 v{pub.get('version')}"), "latest": ("good", "最新"),
                      "missing": ("muted", "還沒裝"), "skipped": ("muted", f"已略過 v{pub.get('version')}"),
                      "dev": ("info", "開發資料夾"), "website": ("info", "在網站更新"),
                      "unknown": ("muted", "還沒檢查")}[status]
        self.chip(text, tone)
        if has_pending(v):
            self.chip(f"待收 v{v['pending']['version']}", "owner")
        if app.get("unofficial"):
            self.chip("非官方", "warn")
        if self.fail:
            self.chip("開啟失敗", "bad")

        r = 0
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
            self.label(p, f"{app['name']} 一打開就結束了（代碼 {self.fail['code']}）", "bad",
                       font=self.f.bold).grid(row=0, column=0, sticky="ew")
            if self.fail.get("tail"):
                self.label(p, self.fail["tail"][-400:], "muted").grid(row=1, column=0, sticky="ew", pady=(4, 0))
            fl = Flow(p, p.cget("bg"))
            fl.grid(row=2, column=0, sticky="ew", pady=(8, 0))
            fl.add(Btn(fl, self.win, "用一般視窗開", command=self.on_open_visible))
            fl.add(Btn(fl, self.win, "看紀錄", command=self.on_show_log))
            fl.add(Btn(fl, self.win, "知道了", command=self.on_clear_fail, kind="ghost"))
        # 位置
        loc = v["folder"] or ""
        if compact:
            pass
        elif v["website_only"]:
            cur = "下載和更新在 Tallomi 的網站" + (f"　·　網站上最新 v{pub['version']}（{pub.get('date', '')}）"
                                               if pub.get("version") else "")
            self.label(self.body, cur, "muted").grid(row=r, column=0, sticky="ew")
            r += 1
            if loc and v["is_installed"]:
                self.label(self.body, loc, "muted").grid(row=r, column=0, sticky="ew")
                r += 1
        elif v["is_installed"]:
            self.label(self.body, loc + ("　·　開發資料夾" if v["dev_folder"] else ""), "muted").grid(
                row=r, column=0, sticky="ew")
            r += 1
        else:
            self.label(self.body, "這台電腦還沒安裝（裝在別的資料夾的話：按「⋯」選資料夾）", "muted").grid(
                row=r, column=0, sticky="ew")
            r += 1
        # 更新
        if v["update"] and v["dev_folder"]:
            self.label(self.body, f"main 上已發佈 v{pub['version']}：開發資料夾用 GitHub Desktop 的 Fetch／Pull",
                       "accent").grid(row=r, column=0, sticky="ew", pady=(6, 0))
            r += 1
        elif status == "update" and not (self.busy and self.stage):
            p = self.panel(r, "info")
            r += 1
            self.label(p, f"有新版　v{v['installed'] or '?'} → v{pub['version']}　{pub.get('date', '')}", "accent",
                       font=self.f.h3).grid(row=0, column=0, sticky="ew")
            notes = [] if compact else (pub.get("notes") or [])
            shown = notes if self.notes_open else notes[:3]
            rr = 1
            # 項目符號後面不放空白：tk 只在空白斷行，中文長句會讓符號自己留在一行
            if shown:
                self.label(p, "\n".join("・" + n for n in shown), "body").grid(row=rr, column=0, sticky="ew",
                                                                            pady=(4, 0))
                rr += 1
                if len(notes) > 3:
                    self.link(p, "▴ 收起" if self.notes_open else f"▾ 還有 {len(notes) - 3} 條",
                              self.toggle_notes).grid(row=rr, column=0, sticky="w")
                    rr += 1
            size = estimate.fmt_bytes(v["download_size"]) if v["download_size"] else "?"
            if v["download_size"] and not v["download_size_exact"]:
                size = "約 " + size
            lo, hi, basis = v["time"]
            facts = [f"下載 {size}"]
            if v["unpacked_size"]:
                facts.append(f"裝好約 {estimate.fmt_bytes(v['unpacked_size'])}")
            facts.append(f"時間：{estimate.fmt_range(lo, hi)}")
            self.label(p, "　·　".join(facts), "sub").grid(row=rr, column=0, sticky="ew", pady=(6, 0))
            if not compact:
                self.label(p, basis, "muted").grid(row=rr + 1, column=0, sticky="ew")
            if v["staged"]:
                self.label(p, f"v{v['staged'].get('version')} 已經下載好：下次從這裡按「開啟」時先更新再開",
                           "muted").grid(row=rr + 2, column=0, sticky="ew")
            fl = Flow(p, p.cget("bg"))
            fl.grid(row=rr + 3, column=0, sticky="ew", pady=(8, 0))
            self.update_btn = fl.add(Btn(fl, self.win, "更新", command=self.on_update, kind="primary"))
            if self.busy:
                self.update_btn.state(["disabled"])
            fl.add(Btn(fl, self.win, "稍後", command=self.on_later))
            fl.add(Btn(fl, self.win, "略過這一版", command=self.on_skip))
        elif status == "skipped":
            row = tk.Frame(self.body, bg=self.t["surface"])
            row.grid(row=r, column=0, sticky="ew", pady=(4, 0))
            self.label(row, f"已略過 v{pub['version']}", "muted").grid(row=0, column=0, sticky="w")
            self.link(row, "取消略過", self.on_unskip).grid(row=0, column=1, sticky="w", padx=(8, 0))
            r += 1
        rb = v.get("rollback")
        if rb and not v["dev_folder"]:
            self.link(self.body, f"↶ 還原上一版{(' v' + rb['version']) if rb.get('version') else ''}"
                                 f"（保留上一版多佔 {estimate.fmt_bytes(rb.get('bytes', 0))}）",
                      self.on_rollback).grid(row=r, column=0, sticky="ew", pady=(4, 0))
            r += 1
        # 擁有者
        self.receive_btn = None
        if v.get("owner"):
            pend = v.get("pending")
            if has_pending(v):
                p = self.panel(r, "owner")
                r += 1
                ci = {"success": "✓", "failure": "✗", "running": "…", "none": "？", "no_cloud": "!"}.get(
                    pend.get("ci_state"), "？")
                self.label(p, f"Claude 準備好 v{pend['version']}　雲端測試 {ci} {pend.get('ci_text', '')}", "owner",
                           font=self.f.bold).grid(row=0, column=0, sticky="ew")
                lo, hi, basis = v.get("receive_time") or (None, None, "")
                note = v.get("receive_note") or ""
                if lo is not None:
                    note = (note + "　" if note else "") + f"時間：{estimate.fmt_range(lo, hi)}（{basis}）"
                if note and not compact:
                    self.label(p, note, "muted").grid(row=1, column=0, sticky="ew", pady=(4, 0))
                fl = Flow(p, p.cget("bg"))
                fl.grid(row=2, column=0, sticky="ew", pady=(8, 0))
                self.receive_btn = fl.add(Btn(fl, self.win, "收更新", command=self.on_receive, kind="owner"))
                if not v.get("can_receive") or self.busy:
                    self.receive_btn.state(["disabled"])
            elif not compact:
                when = _when(v.get("pending_at"))
                self.label(self.body, "擁有者：目前沒有 Claude 準備好、還沒收的版本" + (f"（{when} 查的）" if when else ""),
                           "muted").grid(row=r, column=0, sticky="ew", pady=(4, 0))
                r += 1
        entry_notes = [f"{e['label']}：{e['note']}" for e in app.get("entries", []) if e.get("note")]
        if entry_notes and not compact:
            self.label(self.body, "\n".join(entry_notes), "muted").grid(row=r, column=0, sticky="ew", pady=(4, 0))
            r += 1
        # 按鈕
        self.open_btn = None
        if app.get("role") != "hub":
            self.open_btn = self.actions.add(Btn(self.actions, self.win, "開啟", command=self.on_open,
                                                 kind="primary"))
            if self.busy or not v["is_installed"]:
                self.open_btn.state(["disabled"])
            if not v["is_installed"] and not v["website_only"]:
                b = self.actions.add(Btn(self.actions, self.win, "安裝到…", command=self.on_install_new))
                if not pub or self.busy:
                    b.state(["disabled"])
        if v["website_only"]:
            self.actions.add(Btn(self.actions, self.win, "前往 Tallomi 網站",
                                 command=lambda: webbrowser.open(app["published"]["website"])))
        for e in app.get("entries", []):
            if e.get("url"):
                self.actions.add(Btn(self.actions, self.win, e["label"], command=lambda u=e["url"]: webbrowser.open(u)))
        self.more_btn = self.actions.add(Btn(self.actions, self.win, "⋯ 更多", command=self.on_more, kind="ghost"))
        self.queue_fit()

    def status(self, v=None):
        return card_status(v or self.v)

    def toggle_notes(self):
        self.notes_open = not self.notes_open
        self.refresh(self.v)

    def say(self, text, error=False):
        self.msg.configure(text=text, fg=self.t["bad"] if error else self.t["muted"])

    def set_busy(self, on, text=""):
        self.busy = on
        if not on:
            self.stage, self.cancel, self.stage_pct, self.stage_text = None, None, 0, ""
        if text:
            self.say(text)
        self.refresh(self.win.hub.view(self.app))

    def start_stage(self, stage, cancel=None):
        self.stage, self.cancel, self.stage_pct, self.stage_text = stage, cancel, 0, ""
        self.refresh(self.win.hub.view(self.app))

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
        log = (self.fail or {}).get("log") or self.win.hub.log_path(self.app["id"], new=False)
        if log and os.path.exists(log):
            open_path(log)
        else:
            self.say("還沒有開啟紀錄（從 Yeep Hub 打開過一次之後才有）")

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
        self.say(f"已略過 v{ver}；有更新的版本時會再提醒")
        self.win.after_change(self)

    def on_unskip(self):
        self.win.hub.unskip(self.app["id"])
        self.win.after_change(self)

    def on_rollback(self):
        self.win.start_rollback(self)

    def on_receive(self):
        self.win.start_receive(self)

    def more_items(self):
        """「⋯ 更多」選單的項目：[(文字, 動作)]，None 是分隔線。"""
        v = self.v or {}
        items = []
        if self.app.get("role") != "hub":
            items.append(("換資料夾…" if v.get("is_installed") else "已經裝了：選資料夾…", self.on_choose_folder))
        if v.get("folder") and os.path.isdir(v["folder"]):
            items.append(("打開資料夾", lambda: open_path(v["folder"])))
        if v.get("rollback") and not v.get("dev_folder"):
            items.append(("還原上一版…", self.on_rollback))
        if v.get("skipped"):
            items.append(("取消略過", self.on_unskip))
        if self.app.get("role") != "hub":
            items += [None, ("看上次開啟的紀錄", self.on_show_log), ("用一般視窗開（看得到錯誤訊息）", self.on_open_visible)]
        items += [None, ("在 GitHub 上看", lambda: webbrowser.open(f"https://github.com/{self.app['repo']}"))]
        return items

    def on_more(self):
        m = tk.Menu(self, tearoff=0)
        for it in self.more_items():
            if it is None:
                m.add_separator()
            else:
                m.add_command(label=it[0], command=it[1])
        try:
            m.tk_popup(self.more_btn.winfo_rootx(), self.more_btn.winfo_rooty() + self.more_btn.winfo_height())
        finally:
            m.grab_release()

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


# ---------------------------------------------------------------------------
# 主視窗
# ---------------------------------------------------------------------------
class HubWindow:
    FILTERS = [("all", "全部"), ("update", "有新版"), ("receive", "等你收"), ("installed", "已安裝"),
               ("missing", "還沒裝")]

    def __init__(self, root, hub):
        self.root, self.hub = root, hub
        self.q = queue.Queue()
        self.cards, self.sections = {}, {}
        self.img = Images()
        self._after = self._layout_job = self._header_job = None
        self._cols = None
        self.errors = None
        root.title(f"{hub.name} v{__version__}")
        root.geometry("1100x760")
        root.minsize(560, 420)
        textfix.install(root)
        self.f = Fonts(root)
        theme = hub.ui_get("theme") or ("dark" if system_dark() else "light")
        self.theme = theme if theme in THEMES else "light"
        self.compact = bool(hub.ui_get("compact", False))
        self.sort = hub.ui_get("sort", "used")
        self.filter = "all"
        self.pins = hub.pins()
        self.search = tk.StringVar(root)
        self.search.trace_add("write", lambda *a: self.layout())
        self.build()
        root.bind("<Control-f>", lambda e: self.focus_search())
        root.bind("<F5>", lambda e: self.start_refresh(auto=False))
        self._after = root.after(100, self._poll)

    # ---- 建畫面（換主題時整個重建） ----
    def build(self):
        self.t = t = THEMES[self.theme]
        for w in self.root.winfo_children():
            w.destroy()
        self.cards, self.sections = {}, {}
        self.root.configure(bg=t["bg"])
        self._style()
        # 整個畫面（標題列、篩選、卡片）都在可以捲動的區域裡：視窗再矮也不會把卡片擠不見
        self.scroll = ScrollFrame(self.root, self)
        self.scroll.grid(row=0, column=0, sticky="nsew")
        self.inner = self.scroll.inner
        self.inner.columnconfigure(0, weight=1)
        # 漸層標題列
        self.header = tk.Canvas(self.inner, highlightthickness=0, bd=0, width=1, height=150, bg=t["grad"][0])
        self.header.grid(row=0, column=0, sticky="ew")
        self.header.bind("<Configure>", lambda e: self._queue_header())
        self.hdr_icon = self.img.fit(asset("icons/yeephub.png"), 44)
        self.hdr_btns = tk.Frame(self.header, bg=t["grad"][1])
        self.check_btn = Btn(self.hdr_btns, self, "⟳ 檢查更新", command=lambda: self.start_refresh(auto=False),
                             kind="glass")
        self.check_btn.grid(row=0, column=0)
        self.view_btn = Btn(self.hdr_btns, self, self._view_text(), command=self.toggle_view, kind="glass")
        self.view_btn.grid(row=0, column=1, padx=(6, 0))
        self.theme_btn = Btn(self.hdr_btns, self, "☾ 深色" if self.theme == "light" else "☀ 淺色",
                             command=self.toggle_theme, kind="glass")
        self.theme_btn.grid(row=0, column=2, padx=(6, 0))
        self.badge = None
        if self.hub.owner_mode:
            self.badge = tk.Label(self.header, text="擁有者模式", font=self.f.chip, fg=t["grad"][1], bg="#ffffff",
                                  padx=8, pady=1)
        self.search_box = tk.Frame(self.header, bg="#ffffff")
        self.search_box.columnconfigure(1, weight=1)
        tk.Label(self.search_box, text="⌕", font=self.f.h3, fg="#6b7280", bg="#ffffff").grid(row=0, column=0,
                                                                                           padx=(10, 4))
        self.search_entry = tk.Entry(self.search_box, textvariable=self.search, font=self.f.body, bd=0,
                                     relief="flat", bg="#ffffff", fg="#111827", insertbackground="#111827",
                                     highlightthickness=0)
        self.search_entry.grid(row=0, column=1, sticky="ew", ipady=7)
        self.search_hint = tk.Label(self.search_box, text="Ctrl+F 搜尋・Enter 開啟", font=self.f.small,
                                    fg="#8a92a0", bg="#ffffff")
        self.search_hint.grid(row=0, column=2, padx=(6, 10))
        self.search_entry.bind("<Return>", lambda e: self.open_first())
        self.search_entry.bind("<Escape>", lambda e: self.search.set(""))
        # 篩選
        self.filters = Flow(self.inner, t["bg"], hgap=6)
        self.filters.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(12, 4))
        self.scroll.canvas.bind("<Configure>", lambda e: self._queue_layout(), add="+")
        self.empty = tk.Label(self.inner, font=self.f.body, fg=t["muted"], bg=t["bg"], pady=40,
                              text="沒有符合的軟體。換個關鍵字，或點「全部」。")
        # 最下面一行：檢查時間
        self.status = tk.Label(self.root, text="", font=self.f.small, fg=t["muted"], bg=t["bg"], anchor="w",
                               justify="left", padx=PAD, pady=6)
        self.status.grid(row=1, column=0, sticky="ew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        self.root.bind("<Configure>", self._on_root_conf)
        self._cols = None
        self.layout()
        self.show_status(self.errors)
        self._draw_header()

    def _on_root_conf(self, e):
        if e.widget is self.root:
            try:
                self.status.configure(wraplength=max(200, e.width - 2 * PAD - 12))
            except tk.TclError:
                pass

    def _view_text(self):
        return "☰ 精簡" if not self.compact else "▦ 卡片"

    def _style(self):
        t = self.t
        s = ttk.Style(self.root)
        if "clam" in s.theme_names():
            s.theme_use("clam")
        s.configure("Hub.Horizontal.TProgressbar", troughcolor=t["border"], background=t["accent"],
                    bordercolor=t["border"], lightcolor=t["accent"], darkcolor=t["accent"], thickness=8)
        s.configure("Hub.Vertical.TScrollbar", troughcolor=t["bg"], background=t["surface2"], bordercolor=t["bg"],
                    arrowcolor=t["muted"], lightcolor=t["surface2"], darkcolor=t["surface2"])
        s.map("Hub.Vertical.TScrollbar", background=[("active", t["border"])])

    # ---- 標題列 ----
    def _queue_header(self):
        if self._header_job:
            return
        self._header_job = self.root.after(30, self._draw_header)

    def _draw_header(self):
        self._header_job = None
        c = self.header
        try:
            if not c.winfo_exists():
                return
        except tk.TclError:
            return
        t = self.t
        w = max(c.winfo_width(), 300)
        c.delete("all")
        x0, y = PAD + 4, PAD
        tx = x0
        if self.hdr_icon is not None:
            c.create_image(x0, y, image=self.hdr_icon, anchor="nw")
            tx = x0 + self.hdr_icon.width() + 12
        title_w = self.f.h1.measure(self.hub.name)
        badge_w = (self.badge.winfo_reqwidth() + 10) if self.badge else 0
        btn_w, btn_h = self.hdr_btns.winfo_reqwidth(), self.hdr_btns.winfo_reqheight()
        same_row = tx + title_w + badge_w + btn_w + 24 <= w - PAD
        line_h = self.f.h1.metrics("linespace")
        c.create_text(tx, y + 2, text=self.hub.name, font=self.f.h1, fill=t["on_grad"], anchor="nw")
        if self.badge:
            c.create_window(tx + title_w + 10, y + 2 + line_h // 2, window=self.badge, anchor="w")
        y_text = y + max(line_h, self.hdr_icon.height() if self.hdr_icon else 0) + 6
        if same_row:
            c.create_window(w - PAD, y, window=self.hdr_btns, anchor="ne")
            self.hdr_btns.configure(bg=_mix(t["grad"][0], t["grad"][1], (w - PAD - btn_w / 2) / w))
        else:
            c.create_window(x0, y_text, window=self.hdr_btns, anchor="nw")
            self.hdr_btns.configure(bg=_mix(t["grad"][0], t["grad"][1], (x0 + btn_w / 2) / w))
            y_text += btn_h + 10
        summ = c.create_text(x0, y_text, text=self.summary(), font=self.f.body, fill=t["on_grad2"], anchor="nw",
                             width=w - 2 * x0)
        y_search = c.bbox(summ)[3] + 12
        c.create_window(x0, y_search, window=self.search_box, anchor="nw", width=w - 2 * x0)
        if w > 560:
            self.search_hint.grid()
        else:
            self.search_hint.grid_remove()
        h = y_search + self.search_box.winfo_reqheight() + PAD
        steps = 96
        for i in range(steps):
            col = _mix(t["grad"][0], t["grad"][1], i / (steps - 1))
            c.create_rectangle(w * i / steps, 0, w * (i + 1) / steps + 1, h, fill=col, outline=col, tags="bg")
        # 兩個淡淡的圓，讓標題列不那麼平
        c.create_oval(w - 240, -140, w + 80, 150, fill=_mix(t["grad"][1], "#ffffff", 0.12), outline="", tags="bg")
        c.create_oval(w * 0.42, h - 46, w * 0.42 + 280, h + 160, fill=_mix(t["grad"][0], "#ffffff", 0.08),
                      outline="", tags="bg")
        c.tag_lower("bg")
        if int(c.cget("height")) != h:
            c.configure(height=h)

    def summary(self):
        views = [self.hub.view(a) for a in self.hub.apps()]
        n_up = sum(1 for v in views if card_status(v) == "update")
        n_recv = sum(1 for v in views if has_pending(v))
        n_inst = sum(1 for v in views if v["is_installed"])
        parts = [f"{len(views)} 個軟體", f"{n_inst} 個已安裝", f"{n_up} 個有新版" if n_up else "都是最新版"]
        if self.hub.owner_mode:
            parts.append(f"{n_recv} 個等你收" if n_recv else "沒有等你收的")
        return "　·　".join(parts)

    # ---- 篩選、排序、分組、排版 ----
    def _queue_layout(self):
        if self._layout_job:
            return
        self._layout_job = self.root.after(60, self._relayout_cols)

    def _relayout_cols(self):
        self._layout_job = None
        if self.columns() != self._cols:
            self.layout()

    def columns(self):
        width = self.scroll.canvas.winfo_width()
        if width <= 1:
            width = self.root.winfo_width() - 20
        avail = width - 2 * PAD
        return columns_for(avail, self.compact)

    def card_width(self):
        """現在一張卡片該有多寬（照視窗寬度和欄數算）。"""
        width = self.scroll.canvas.winfo_width()
        if width <= 1:
            width = self.root.winfo_width() - 20
        cols = self._cols or self.columns()
        return max(120, (width - 2 * PAD - (cols - 1) * GAP) // cols)

    def matches(self, app, v):
        q = self.search.get().strip().lower()
        if q:
            hay = " ".join([app["name"], app.get("tagline", ""), app["id"]]).lower()
            if q not in hay:
                return False
        st = card_status(v)
        return {"all": True, "update": st == "update", "receive": has_pending(v),
                "installed": v["is_installed"], "missing": not v["is_installed"]}[self.filter]

    def ordered(self):
        apps = self.hub.apps()
        order = {a["id"]: i for i, a in enumerate(apps)}
        if self.sort == "name":
            return sorted(apps, key=lambda a: a["name"].lower())
        return sorted(apps, key=lambda a: (-self.hub.open_count(a["id"]), order[a["id"]]))

    def groups(self):
        """[(組的 id, 組名, [軟體])]：釘選的最前面，接著照 apps.json 的 groups，沒分組的放「其他」。"""
        gl = self.hub.cfg.get("hub", {}).get("groups", [])
        names = {g["id"]: g["name"] for g in gl}
        out, views = {}, {}
        for app in self.ordered():
            v = views[app["id"]] = self.hub.view(app)
            if not self.matches(app, v):
                continue
            gid = PINNED if app["id"] in self.pins else (app.get("group") if app.get("group") in names else GROUP_OTHER)
            out.setdefault(gid, []).append(app)
        keys = [PINNED] + [g["id"] for g in gl] + [GROUP_OTHER]
        label = dict(names, **{PINNED: "★ 釘選", GROUP_OTHER: GROUP_OTHER})
        return [(k, label[k], out[k]) for k in keys if k in out], views

    def layout(self):
        try:
            if not self.inner.winfo_exists():
                return
        except (AttributeError, tk.TclError):
            return
        t = self.t
        cols = self._cols = self.columns()
        self.draw_filters()
        groups, views = self.groups()
        for sec in self.sections.values():
            sec["frame"].grid_remove()
        visible = set()
        r = 2                   # 0 是標題列、1 是篩選
        for gid, label, apps in groups:
            sec = self.sections.get(gid)
            if sec is None:
                frame = tk.Frame(self.inner, bg=t["bg"])
                frame.columnconfigure(0, weight=1)
                head = tk.Label(frame, font=self.f.h3, fg=t["sub"], bg=t["bg"], anchor="w")
                head.grid(row=0, column=0, sticky="ew", pady=(6, 8))
                grid = tk.Frame(frame, bg=t["bg"])
                grid.grid(row=1, column=0, sticky="ew")
                sec = self.sections[gid] = {"frame": frame, "head": head, "grid": grid}
            sec["head"].configure(text=f"{label}　{len(apps)}")
            sec["frame"].grid(row=r, column=0, sticky="ew", padx=PAD, pady=(4, 6))
            r += 1
            grid = sec["grid"]
            for i in range(MAX_COLS):
                grid.columnconfigure(i, weight=1 if i < cols else 0, uniform="c" if i < cols else "")
            for i, app in enumerate(apps):
                card = self.cards.get(app["id"])
                if card is None or card.master is not grid:
                    if card is not None:
                        card.destroy()
                    card = self.cards[app["id"]] = Card(grid, self, app)
                    card.refresh(views[app["id"]])
                c = i % cols
                card.grid(row=i // cols, column=c, sticky="nsew",
                          padx=(0 if c == 0 else GAP // 2, 0 if c == cols - 1 else GAP // 2), pady=(0, GAP))
                visible.add(app["id"])
        for aid, card in self.cards.items():
            if aid not in visible:
                card.grid_remove()
        if visible:
            self.empty.grid_remove()
        else:
            self.empty.grid(row=r, column=0, sticky="ew")
        self._queue_header()

    def draw_filters(self):
        self.filters.clear()
        views = [self.hub.view(a) for a in self.hub.apps()]
        counts = {"all": len(views),
                  "update": sum(1 for v in views if card_status(v) == "update"),
                  "receive": sum(1 for v in views if has_pending(v)),
                  "installed": sum(1 for v in views if v["is_installed"]),
                  "missing": sum(1 for v in views if not v["is_installed"])}
        for key, name in self.FILTERS:
            if key == "receive" and not self.hub.owner_mode:
                continue
            if key not in ("all",) and not counts[key] and self.filter != key:
                continue        # 沒有東西的篩選不顯示，免得一排都是 0
            self.filters.add(Btn(self.filters, self, f"{name}　{counts[key]}",
                                 kind="chip_on" if self.filter == key else "chip",
                                 command=lambda k=key: self.set_filter(k)))
        self.filters.add(Btn(self.filters, self, "排序：常用的在前" if self.sort == "used" else "排序：名稱",
                             kind="chip", command=self.toggle_sort))

    def set_filter(self, key):
        self.filter = key
        self.layout()

    def toggle_sort(self):
        self.sort = "name" if self.sort == "used" else "used"
        self.hub.ui_set("sort", self.sort)
        self.layout()

    def toggle_view(self):
        self.compact = not self.compact
        self.hub.ui_set("compact", self.compact)
        self.view_btn.configure(text=self._view_text())
        self._cols = None
        self.layout()
        for card in self.cards.values():
            card.refresh(self.hub.view(card.app))

    def toggle_theme(self):
        self.theme = "dark" if self.theme == "light" else "light"
        self.hub.ui_set("theme", self.theme)
        self.img = Images()
        self.build()

    def focus_search(self):
        self.scroll.canvas.yview_moveto(0)
        self.search_entry.focus_set()
        return "break"

    def open_first(self):
        """搜尋框按 Enter：打開第一個看得到、可以開的軟體。"""
        for _gid, _label, apps in self.groups()[0]:
            for app in apps:
                card = self.cards.get(app["id"])
                if card is not None and card.open_btn is not None and not card.open_btn.instate(["disabled"]):
                    self.open_app(card)
                    return "break"
        return "break"

    def visible_cards(self):
        return [c for c in self.cards.values() if c.winfo_ismapped()]

    def after_change(self, card):
        card.refresh(self.hub.view(card.app))
        self.draw_filters()
        self._queue_header()

    def close(self):
        for job in (self._after, self._layout_job, self._header_job):
            if job:
                try:
                    self.root.after_cancel(job)
                except Exception:  # noqa: BLE001
                    pass
        self._after = self._layout_job = self._header_job = None

    def show_status(self, errors=None):
        self.errors = errors
        times = [self.hub.store.get_cache(a["id"], "published")[1] for a in self.hub.apps()]
        times = [x for x in times if x]
        parts = []
        if errors and "*" in errors:
            parts.append(errors["*"] + (f"；顯示 {_when(min(times))} 存下來的資料" if times else ""))
        elif times:
            parts.append(f"{_when(min(times))} 檢查過")
        else:
            parts.append("還沒檢查過更新（要有網路）")
        bad = [k for k in (errors or {}) if k != "*"]
        if bad:
            names = sorted({self.hub.app(k.split(':')[0])["name"] for k in bad})
            parts.append("讀不到：" + "、".join(names) + "（" + str(errors[bad[0]]) + "）")
        parts.append("沒有網路也能開軟體、看上次的資料")
        self.status.configure(text="　·　".join(parts))

    # ---- 背景工作 ----
    def run_bg(self, card, fn, done, busy_text=""):
        if card:
            card.set_busy(True, busy_text)

        def work():
            try:
                self.q.put((card, done, fn(), None))
            except Exception as e:  # noqa: BLE001 — 錯誤顯示在卡片上
                self.q.put((card, done, None, e))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if item[0] == "progress":
                    _, card, stage, d, total = item
                    if card.winfo_exists():
                        card.progress(stage, d, total)
                    continue
                if item[0] == "openfail":
                    _, card, code, log = item
                    if card.winfo_exists():
                        card.fail = {"code": code, "log": log, "tail": procs.tail(log) if log else ""}
                        card.say(f"{card.app['name']} 沒有開起來", error=True)
                        card.refresh(self.hub.view(card.app))
                    continue
                card, done, res, err = item
                if card is not None and card.winfo_exists():
                    card.set_busy(False)
                done(card, res, err)
        except queue.Empty:
            pass
        except tk.TclError:
            pass
        try:
            self._after = self.root.after(100, self._poll)
        except tk.TclError:
            pass

    def progress_cb(self, card):
        return lambda stage, d, total: self.q.put(("progress", card, stage, d, total))

    def refresh_cards(self):
        for app in self.hub.apps():
            card = self.cards.get(app["id"])
            if card is not None:
                card.refresh(self.hub.view(app))
        self.layout()

    def start_refresh(self, auto=True):
        self.check_btn.state(["disabled"])
        self.status.configure(text="檢查更新中…")

        def done(_card, res, err):
            try:
                self.check_btn.state(["!disabled"])
            except tk.TclError:
                pass
            self.refresh_cards()
            self.show_status(res if not err else {"*": f"檢查失敗：{err}"})

        self.run_bg(None, lambda: self.hub.refresh(auto=auto), done)

    def open_app(self, card):
        aid = card.app["id"]
        card.fail = None

        def go():
            staged = self.hub.apply_staged(aid, progress=lambda d, total: self.q.put(("progress", card, "install",
                                                                                      d, total)))
            return staged, self.hub.open(aid)

        def done(card, res, err):
            if err:
                card.say(f"打不開：{err}", error=True)
            else:
                staged, info = res
                card.say((f"已先更新到 v{staged}，" if staged else "") + "已在背景打開，視窗幾秒內會出現")
                self.watch_open(card, info)
            self.after_change(card)

        self.run_bg(card, go, done)

    def watch_open(self, card, info):
        """打開後看 20 秒：如果它一開就結束而且回報錯誤，卡片上會說，並可以看紀錄或用一般視窗開。"""
        proc = (info or {}).get("proc")
        if proc is None:
            return

        def work():
            code = procs.wait_early_exit(proc, 20)
            if code:
                self.q.put(("openfail", card, code, info.get("log")))

        threading.Thread(target=work, daemon=True).start()

    def start_update(self, card, folder=None, new=False):
        aid = card.app["id"]

        def download(fn, done_cb, text):
            ev = threading.Event()
            self.run_bg(card, lambda: fn(ev.is_set), done_cb, text)
            card.start_stage("download", ev)

        def after_check(card, pf, err):
            if err:
                card.say(f"檢查失敗：{err}", error=True)
                return
            if not pf["ok"]:
                messagebox.showwarning(self.hub.name, "\n".join(pf["problems"]), parent=self.root)
                return
            if pf["running"] is True:
                choice = ask_running(self, card.app["name"])
                if choice == "next":
                    download(lambda c: self.hub.stage(aid, progress=self.progress_cb(card), cancel=c), staged_done,
                             "下載中…")
                elif choice == "close":
                    download(lambda c: self._close_then_update(card.app, folder, c), update_done, "請它關掉中…")
                return
            if pf["running"] is None and not new and card.app.get("role") != "hub":
                if not messagebox.askokcancel(self.hub.name, f"看不出 {card.app['name']} 是不是開著。\n"
                                              "如果開著，請先關掉再按「確定」。", parent=self.root):
                    return
            download(lambda c: self.hub.update(aid, folder, progress=self.progress_cb(card), cancel=c), update_done,
                     "下載中…")

        def cancelled(err):
            return "已取消" in str(err)

        def staged_done(card, ver, err):
            if err:
                card.say("已取消下載，什麼都沒有改" if cancelled(err) else f"下載失敗：{err}", error=not cancelled(err))
            else:
                card.say(f"v{ver} 已經下載並驗證好；下次從這裡按「開啟」時會先更新再打開")
            self.after_change(card)

        def update_done(card, res, err):
            if err:
                card.say("已取消下載，什麼都沒有改" if cancelled(err) else f"沒有更新：{err}", error=not cancelled(err))
            else:
                extra = "　重新打開 Yeep Hub 後生效" if card.app.get("role") == "hub" else ""
                card.say(f"已更新到 v{res['version']}（{res['files']} 個檔案）；上一版留著，可以一鍵還原{extra}")
            self.after_change(card)

        self.run_bg(card, lambda: self.hub.preflight(card.app, folder), after_check, "檢查空間和是不是開著…")

    def _close_then_update(self, app, folder, cancel=None):
        folder = folder or self.hub.folder(app)
        plist = procs.list_processes(self.hub.proc_runner) or []
        procs.ask_close(procs.running_in(folder, plist), self.hub.proc_runner)
        if not procs.wait_closed(folder, 30, self.hub.proc_runner):
            raise RuntimeError("它還開著（可能在問要不要存檔）。存好、關掉之後再按一次「更新」")
        return self.hub.update(app["id"], folder, progress=self.progress_cb(self.cards[app["id"]]), cancel=cancel)

    def start_rollback(self, card):
        rb = card.v.get("rollback") or {}
        if not messagebox.askokcancel(self.hub.name, f"把 {card.app['name']} 還原成上一版"
                                      f"{(' v' + rb['version']) if rb.get('version') else ''}？\n請先關掉它。",
                                      parent=self.root):
            return

        def done(card, ver, err):
            card.say(f"沒有還原：{err}" if err else f"已還原到上一版{(' v' + ver) if ver else ''}", error=bool(err))
            self.after_change(card)

        self.run_bg(card, lambda: self.hub.rollback(card.app["id"]), done, "還原中…")

    def start_receive(self, card):
        pend = card.v.get("pending") or {}
        if not messagebox.askokcancel(self.hub.name, f"收 {card.app['name']} v{pend.get('version')}？\n"
                                      "會開一個新視窗跑收更新（和雙擊收更新.bat 一樣：確認雲端測試、在這台電腦測試、發佈）。",
                                      parent=self.root):
            return

        def done(card, res, err):
            if err:
                card.say(f"收更新沒有完成：{err}", error=True)
            else:
                ok, secs = res
                card.say(f"收更新完成，花了 {estimate.fmt_seconds(secs)}" if ok
                         else "收更新視窗關了，但 pending 還在：看一下那個視窗最後的訊息", error=not ok)
            self.after_change(card)

        self.run_bg(card, lambda: self.hub.receive(card.app["id"]), done, "收更新視窗執行中…（跑完會自動更新這張卡片）")


def columns_for(avail, compact):
    """可用寬度能放幾欄（軟體再多也一樣：欄數只看寬度，超出的往下排、可以捲動）。"""
    min_w = MIN_ROW if compact else MIN_CARD
    return max(1, min(MAX_COLS, (avail + GAP) // (min_w + GAP)))


def ask_running(win, name):
    """軟體正開著：關掉並更新 / 下次開啟時更新 / 取消。回傳 "close" / "next" / None。"""
    root, t, f = win.root, win.t, win.f
    top = tk.Toplevel(root, bg=t["surface"])
    top.title(win.hub.name)
    top.transient(root)
    top.resizable(False, False)
    out = {"v": None}
    tk.Label(top, text=f"{name} 正開著", font=f.h2, fg=t["text"], bg=t["surface"], anchor="w").grid(
        row=0, column=0, sticky="w", padx=20, pady=(18, 4))
    tk.Label(top, text="「關掉並更新」會請它關閉（跟按視窗的 × 一樣，沒存的東西它會問你），關好之後更新。\n"
                       "「下次開啟時更新」現在先下載好，下次從 Yeep Hub 打開它時先更新。",
             font=f.body, fg=t["sub"], bg=t["surface"], wraplength=440, justify="left").grid(
        row=1, column=0, sticky="w", padx=20)
    fl = tk.Frame(top, bg=t["surface"])
    fl.grid(row=2, column=0, sticky="e", padx=20, pady=18)

    def pick(v):
        out["v"] = v
        top.destroy()

    Btn(fl, win, "關掉並更新", command=lambda: pick("close"), kind="primary").grid(row=0, column=0, padx=(0, 6))
    Btn(fl, win, "下次開啟時更新", command=lambda: pick("next")).grid(row=0, column=1, padx=(0, 6))
    Btn(fl, win, "取消", command=lambda: pick(None), kind="ghost").grid(row=0, column=2)
    top.grab_set()
    root.wait_window(top)
    return out["v"]


def icon_path():
    p = os.path.join(ROOT, "assets", "yeephub.ico")
    return p if os.path.exists(p) else None


def main(argv=None, hub=None):
    argv = argv or []
    if "--shot" in argv:
        return shot_main(argv[argv.index("--shot") + 1:])
    set_app_id()
    root = tk.Tk()
    ico = icon_path()
    if ico and sys.platform.startswith("win"):
        try:
            root.iconbitmap(default=ico)
        except tk.TclError:
            pass
    hub = hub or Hub()
    win = HubWindow(root, hub)
    root.after(300, lambda: win.start_refresh(auto=True))      # 打開時查一次（離線模式就不連網）
    root.mainloop()
    return 0


# ---------------------------------------------------------------------------
# 自我測試：python YeepHub.pyw --selftest [截圖資料夾]
# 用假資料（不連網、不碰真的軟體）開視窗，縮到最小、放大，各檢查一次有沒有東西被切掉；
# 卡片和精簡兩種排法、淺色和深色都看；另外用 40 個假軟體看「軟體很多」時也不會擠。
# ---------------------------------------------------------------------------
SIZES = [(560, 420), (900, 700), (1366, 768)]


def _pump(root, n=4):
    for _ in range(n):
        root.update_idletasks()
        root.update()


def check_window(root, win, where, problems):
    from .yeep_core import layoutcheck
    found, _boxes = layoutcheck.audit(root, where)
    problems += found
    width = win.scroll.canvas.winfo_width()
    edge = win.scroll.canvas.winfo_rootx() + width
    if win.scroll.canvas.winfo_height() < root.winfo_height() * 0.6:
        problems.append(f"{where}：可以捲動的區域太矮（{win.scroll.canvas.winfo_height()}）")
    min_ok = min((MIN_ROW if win.compact else MIN_CARD) - 30, width - 2 * PAD - 10)
    for card in win.visible_cards():
        if card.winfo_width() < min_ok:
            problems.append(f"{where}：{card.app['name']} 的卡片太窄（{card.winfo_width()}）")
        if card.winfo_rootx() + card.winfo_width() > edge + 2:
            problems.append(f"{where}：{card.app['name']} 的卡片超出右邊")
        for fl in [card.chips, card.actions]:
            for it in fl.items:
                if it.winfo_ismapped() and it.winfo_rootx() + it.winfo_width() > card.winfo_rootx() + card.winfo_width():
                    problems.append(f"{where}：{card.app['name']} 的「{it.cget('text')}」超出卡片")


def selftest(shot_dir=None, scales=(1.0, 1.25, 1.5), many=40):
    from . import demo
    problems = []
    for owner_mode in (True, False):
        hub, root_dir = demo.make(owner_mode=owner_mode)
        try:
            for scale in scales:
                for theme, compact in (("light", False), ("dark", True)):
                    root, win = tk.Tk(), None
                    try:
                        root.tk.call("tk", "scaling", scale * 96 / 72)
                        hub.ui_set("theme", theme)
                        hub.ui_set("compact", compact)
                        win = HubWindow(root, hub)
                        first = next(c for c in win.cards.values() if card_status(c.v) == "update")
                        first.notes_open = True            # 有一張展開說明，看展開後也不會被切
                        first.refresh(hub.view(first.app))
                        for w, h in SIZES:
                            root.geometry(f"{w}x{h}")
                            _pump(root)
                            where = (f"{'擁有者' if owner_mode else '使用者'} {theme}{' 精簡' if compact else ''} "
                                     f"{int(scale * 100)}% {w}x{h}")
                            check_window(root, win, where, problems)
                            if shot_dir:
                                _shot(root, os.path.join(shot_dir, f"{'owner' if owner_mode else 'user'}-{theme}"
                                                                   f"{'-compact' if compact else ''}-"
                                                                   f"{int(scale * 100)}-{w}x{h}.png"))
                        win.search.set("magpie")
                        _pump(root)
                        names = [c.app["id"] for c in win.visible_cards()]
                        if names != ["magpie"]:
                            problems.append(f"搜尋 magpie 應該只剩 Magpie，結果是 {names}")
                        win.search.set("找不到的字zz")
                        _pump(root)
                        if win.visible_cards() or not win.empty.winfo_ismapped():
                            problems.append("搜尋不到東西時應該顯示「沒有符合的軟體」")
                        win.search.set("")
                        win.set_filter("update")
                        _pump(root)
                        for c in win.visible_cards():
                            if card_status(c.v) != "update":
                                problems.append(f"篩選「有新版」卻出現 {c.app['name']}")
                        win.set_filter("all")
                    finally:
                        if win:
                            win.close()
                        root.destroy()
        finally:
            demo.cleanup(root_dir)
    if many:
        hub, root_dir = demo.make(owner_mode=True, extra=many)
        try:
            for scale in (1.0, 1.5):
                for compact in (False, True):
                    root, win = tk.Tk(), None
                    try:
                        root.tk.call("tk", "scaling", scale * 96 / 72)
                        hub.ui_set("compact", compact)
                        hub.ui_set("theme", "light")
                        win = HubWindow(root, hub)
                        for w, h in ((560, 420), (1366, 768), (1920, 1040)):
                            root.geometry(f"{w}x{h}")
                            _pump(root, 6)
                            where = f"{many} 個假軟體 {'精簡' if compact else '卡片'} {int(scale * 100)}% {w}x{h}"
                            check_window(root, win, where, problems)
                            n = len(win.visible_cards())
                            if n != len(hub.apps()):
                                problems.append(f"{where}：只看到 {n} 張卡片（應該 {len(hub.apps())}）")
                            if shot_dir and scale == 1.0:
                                _shot(root, os.path.join(shot_dir,
                                                         f"many-{'compact' if compact else 'cards'}-{w}x{h}.png"))
                    finally:
                        if win:
                            win.close()
                        root.destroy()
        finally:
            demo.cleanup(root_dir)
    return problems


def _shot(root, path):
    """有 Pillow 才截圖（雲端 CI 才裝；使用者電腦不需要）。"""
    try:
        from PIL import ImageGrab
    except Exception:  # noqa: BLE001
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    root.lift()
    _pump(root, 2)
    x, y = root.winfo_rootx(), root.winfo_rooty()
    try:
        ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(path)
    except Exception:  # noqa: BLE001
        pass


def shot_main(argv):
    """網站和卡片用的 Yeep Hub 截圖（假資料、不連網）：python YeepHub.pyw --shot 資料夾"""
    from . import demo
    out = argv[0] if argv else "shots"
    hub, root_dir = demo.make(owner_mode=False)
    try:
        for theme in ("light", "dark"):
            root = tk.Tk()
            win = None
            try:
                hub.ui_set("theme", theme)
                hub.ui_set("compact", False)
                win = HubWindow(root, hub)
                root.geometry("1280x800+0+0")
                _pump(root, 8)
                time.sleep(0.5)
                _pump(root, 4)
                _shot(root, os.path.join(out, f"hub-{theme}.png"))
            finally:
                if win:
                    win.close()
                root.destroy()
    finally:
        demo.cleanup(root_dir)
    return 0


def selftest_main(argv):
    shot_dir = argv[0] if argv else None
    problems = selftest(shot_dir)
    for p in problems:
        print("✗", p)
    print("自我測試：" + ("全部通過" if not problems else f"{len(problems)} 個排版問題"))
    return 1 if problems else 0
