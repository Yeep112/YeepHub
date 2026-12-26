"""「改了什麼」小視窗（v0.78.0）：一個軟體這次多了什麼，一版一段；每一條開頭那句是粗的，掃過去就知道有哪幾件，細節在下面。

以前「改了什麼」是把整段說明塞進右邊窄窄的那一塊：一條一兩百字、一次收七版，要捲好幾頁。
只 import gui_base、gui_preview、gui_dialogs；要用主視窗的東西一律走傳進來的 `win`。對外還是用 `yeephub.gui`。"""
from __future__ import annotations

import tkinter as tk

from . import estimate, sources
from .gui_base import *  # noqa: F401,F403
from .gui_preview import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403
from .gui_dialogs import _Dialog

__all__ = ["NotesDialog", "notes_for"]


def notes_for(hub, app, v, ver=None):
    """現在該看的是哪幾版的說明 → (哪一種, 從哪一版, [(版本, 日期, [說明])])。
    receive：等你收的那幾版；update：可以更新的那幾版；now：這台電腦現在的這一版（和這次一起換過來的）。沒有說明 → 空的清單。
    ver：只看指定的那一版（版本紀錄、指令面板找到的某一條）。"""
    v = v or {}
    latest, have = (v.get("published") or {}).get("version"), v.get("installed")
    waiting = v.get("owner") and has_pending(v) and hub.show_owner
    if ver:
        rows = (sources.pending_versions(v["pending"], latest) if waiting else []) + sources.notes_between(v.get("published"), "0")
        return "now", None, (hub.whats_new(app["id"], have) if ver == have else []) or [r for r in rows if r[0] == ver and r[2]][:1]
    if waiting:
        return "receive", latest, [r for r in sources.pending_versions(v["pending"], latest) if r[2]]
    if card_status(v) in ("update", "skipped", "paused"):
        return "update", have, [r for r in sources.notes_between(v.get("published"), have) if r[2]]
    return "now", None, hub.whats_new(app["id"], have)


class NotesDialog(_Dialog):
    """上面是那個軟體的封面，下面一版一段：左邊版本和日期，右邊每一條先講重點、再講細節。"""

    ART = 104

    def __init__(self, win, aid, ver=None):
        self.aid = aid
        super().__init__(win, "改了什麼", "660x640", attr="notes_dlg")
        t, f = self.t, self.f
        app, v = win.hub.app(aid), win.hub.view(win.hub.app(aid))
        self.kind, old, vers = notes_for(win.hub, app, v, ver)
        self.app, self.vers = app, vers
        n, ver = len(vers), vers[0][0] if vers else ""
        self.hero(n if n > 1 else "", {"receive": "版一起收", "update": "版一起換", "now": "版一起換過來的"}[self.kind] if n > 1 else f"v{ver} 多了什麼")
        self.sub.configure(text=app["name"] + (f"　v{old} → v{ver}" if old and n > 1 else f"　{vers[0][1]}" if vers and vers[0][1] else ""))
        # 封面放最上面，其他的往下移一列
        self.art = CoverArt(self.top, win, t["surface"])
        self.art.grid(row=0, column=0, sticky="ew")
        self._hero.grid_configure(row=1)
        self.sub.grid_configure(row=2)
        self.canvas.master.grid_configure(row=3)
        self.foot.grid_configure(row=4)
        self.top.rowconfigure(2, weight=0)
        self.top.rowconfigure(3, weight=1)
        self._art_w = 0
        self.top.bind("<Configure>", self._on_size, add="+")
        self.art.show(app, px(win, 660), px(win, self.ART))
        for i, (ver, date, notes) in enumerate(vers):
            fr = self.row_frame(2 * i)
            tag = tk.Frame(fr, bg=t["surface"])
            tag.grid(row=0, column=0, rowspan=2 * len(notes), sticky="n", padx=(0, px(win, 16)))
            tag.columnconfigure(0, minsize=px(win, 74))
            Para(tag, text=f"v{ver}", font=f.bold, fg=t["text"], bg=t["surface"], anchor="w").grid(row=0, column=0, sticky="w")
            if date:
                Para(tag, text=str(date)[5:].replace("-", "/"), font=f.small, fg=t["muted"], bg=t["surface"], anchor="w").grid(row=1, column=0, sticky="w")
            for k, note in enumerate(notes):
                first, rest = sources.lead(note)
                Para(fr, text=first, font=f.bold, fg=t["text"], bg=t["surface"], anchor="w", justify="left", wraplength=420).grid(
                    row=2 * k, column=1, sticky="w", pady=(px(win, 10) if k else 0, 0))
                if rest:
                    Para(fr, text=rest, font=f.body, fg=t["sub"], bg=t["surface"], anchor="w", justify="left", wraplength=420).grid(
                        row=2 * k + 1, column=1, sticky="w", pady=(px(win, 2), 0))
            if i < n - 1:
                tk.Frame(self.inner, bg=t["border"], height=1).grid(row=2 * i + 1, column=0, sticky="ew", padx=14)
        self._buttons(v)

    def _on_size(self, e):
        """視窗變寬變窄：封面跟著，一張不到 20 毫秒。"""
        if e.widget is self.top and e.width != self._art_w and e.width > 80:
            self._art_w = e.width
            self.art.show(self.app, e.width, px(self.win, self.ART))

    def _buttons(self, v):
        """看完就能收、能更新：和卡片上同一顆；現在不能按的寫原因。"""
        win, card = self.win, self.win.cards.get(self.aid)
        if card is not None and self.kind == "receive":
            lo, hi = (tuple(v.get("receive_time") or ()) + (None, None))[:2]
            mins = f"，約 {estimate.fmt_seconds((lo + hi) / 2)}" if lo is not None and hi is not None else ""
            b = self.go_btn = self.foot.add(Btn(self.foot, win, "收更新" + mins, command=self.go, kind="primary"))
            if card.busy:
                b.off("正在收更新" if card.bg_receiving else "正在忙：等這個動作做完")
            elif not v.get("can_receive"):
                b.off(card.receive_reason(v))
        elif card is not None and self.kind == "update" and card_status(v) == "update" and not v["dev_folder"]:
            b = self.go_btn = self.foot.add(Btn(self.foot, win, "更新", command=self.go, kind="primary"))
            if card.busy:
                b.off("正在忙：等這個動作做完")
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost" if self.kind != "now" else "primary"))

    go_btn = None

    def go(self):
        """按下去那一刻再找卡片：開著的時候換過排法，卡片是新的。"""
        card, kind = self.win.cards.get(self.aid), self.kind
        self.close()
        if card is not None:
            (card.on_receive if kind == "receive" else card.on_update)()
