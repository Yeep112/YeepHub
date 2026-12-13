"""Yeep Hub 的視窗（tkinter，標準函式庫，Python 3.9 可以跑，不用裝任何套件）。

一個軟體一張卡片：打開、目前版本、有新版時的「更新／稍後／略過這一版」、還原上一版；
擁有者電腦上另外有「Claude 準備好的版本＋雲端測試狀態＋收更新」。
花時間的事（查版本、下載、安裝、收更新）都在背景執行緒做，畫面不會卡住；結果用 queue 傳回畫面。
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

from . import __version__, estimate, textfix
from .hub import Hub

PAD = 10
WRAP = 620
NO_WRAP = {"Title.TLabel", "Badge.TLabel", "Link.TLabel"}


def _when(ts):
    return time.strftime("%m/%d %H:%M", time.localtime(ts)) if ts else ""


class ScrollFrame(ttk.Frame):
    """直的放不下就能捲動（滑鼠滾輪也可以）。"""

    def __init__(self, master):
        super().__init__(master)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.bar.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.bind("<Enter>", lambda e: self._wheel(True))
        self.canvas.bind("<Leave>", lambda e: self._wheel(False))

    def _wheel(self, on):
        if on:
            self.canvas.bind_all("<MouseWheel>", self._on_wheel)
            self.canvas.bind_all("<Button-4>", lambda e: self.canvas.yview_scroll(-3, "units"))
            self.canvas.bind_all("<Button-5>", lambda e: self.canvas.yview_scroll(3, "units"))
        else:
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.canvas.unbind_all(seq)

    def _on_wheel(self, e):
        step = -1 if e.delta > 0 else 1
        if sys.platform == "darwin":
            step = -e.delta
        self.canvas.yview_scroll(step * 3, "units")


class Card(ttk.Frame):
    """一個軟體的卡片。refresh(view) 依照最新狀態重畫。"""

    def __init__(self, master, gui, app):
        super().__init__(master, style="Card.TFrame", padding=PAD)
        self.gui, self.app = gui, app
        self.busy = False
        self.notes_open = False
        self.columnconfigure(0, weight=1)
        head = ttk.Frame(self, style="In.TFrame")
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(2, weight=1)
        title = app["name"] + ("（Yeep Hub 本身）" if app.get("role") == "hub" else "")
        ttk.Label(head, text=title, style="Title.TLabel").grid(row=0, column=0, sticky="w")
        if app.get("unofficial"):
            ttk.Label(head, text="非官方", style="Badge.TLabel").grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.open_btn = ttk.Button(head, text="開啟", style="Accent.TButton", command=self.on_open)
        if app.get("role") != "hub":
            self.open_btn.grid(row=0, column=3, sticky="e")
        ttk.Label(self, text=app.get("tagline", ""), style="Sub.TLabel", wraplength=WRAP,
                  justify="left").grid(row=1, column=0, sticky="w", pady=(2, 0))
        extra = []
        if app.get("requires"):
            extra.append("需要：" + app["requires"])
        if app.get("disclaimer"):
            extra.append(app["disclaimer"])
        if extra:
            ttk.Label(self, text="\n".join(extra), style="Note.TLabel", wraplength=WRAP,
                      justify="left").grid(row=2, column=0, sticky="w", pady=(2, 0))
        self.body = ttk.Frame(self, style="In.TFrame")
        self.body.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        self.body.columnconfigure(0, weight=1)
        self.progress = ttk.Progressbar(self, mode="determinate", maximum=100)
        self.msg = ttk.Label(self, text="", style="Note.TLabel", wraplength=WRAP, justify="left")
        self.msg.grid(row=5, column=0, sticky="w")
        self._width = 0
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, e):
        if abs(e.width - self._width) > 4:
            self._width = e.width
            self.after_idle(self.fit_text)

    def fit_text(self):
        """字的換行寬度跟著卡片寬度走：視窗變窄時換行，不會被切掉。"""
        width = self.winfo_width()
        if width <= 1:
            return
        left = self.winfo_rootx()
        for w in _descendants(self):
            if w.winfo_class() == "TLabel" and str(w.cget("style")) not in NO_WRAP:
                x = w.winfo_rootx() - left if w.winfo_ismapped() else PAD
                w.configure(wraplength=max(120, width - x - PAD - 6))

    # ---- 畫內容 ----
    def refresh(self, v):
        self.v = v
        for w in self.body.winfo_children():
            w.destroy()
        r = 0

        def row(widget, **kw):
            nonlocal r
            kw.setdefault("sticky", "w")
            widget.grid(row=r, column=0, **kw)
            r += 1
            return widget

        def buttons(*specs):
            f = ttk.Frame(self.body, style="In.TFrame")
            for i, (text, cmd, *opt) in enumerate(specs):
                b = ttk.Button(f, text=text, command=cmd)
                if opt and opt[0] is False:
                    b.state(["disabled"])
                b.grid(row=0, column=i, padx=(0 if i == 0 else 6, 0))
            return row(f, pady=(4, 0))

        loc = v["folder"] or ""
        if v["website_only"]:
            cur = f"目前：v{v['installed']}" if v["installed"] else "電腦上還沒找到"
            row(ttk.Label(self.body, text=f"{cur}　｜　下載和更新在 Tallomi 的網站", style="Body.TLabel",
                          wraplength=WRAP))
            pub = v.get("published") or {}
            if pub.get("version"):
                row(ttk.Label(self.body, text=f"網站上的最新版：v{pub['version']}（{pub.get('date', '')}）",
                              style="Body.TLabel"))
            buttons(("前往 Tallomi 網站", lambda: webbrowser.open(self.app["published"]["website"])),
                    ("選資料夾…", self.on_choose_folder))
        elif v["is_installed"]:
            text = f"目前：v{v['installed'] or '?'}　｜　{loc}"
            if v["dev_folder"]:
                text += "（開發資料夾）"
            row(ttk.Label(self.body, text=text, style="Body.TLabel", wraplength=WRAP))
            if self.app.get("role") != "hub":
                buttons(("換資料夾…", self.on_choose_folder))
        else:
            row(ttk.Label(self.body, text="這台電腦還沒安裝（或在別的資料夾）", style="Body.TLabel"))
            buttons(("安裝到…", self.on_install_new, bool(v.get("published"))), ("已經裝了：選資料夾…", self.on_choose_folder))

        for e in self.app.get("entries", []):
            if e.get("url"):
                f = ttk.Frame(self.body, style="In.TFrame")
                ttk.Button(f, text=e["label"], command=lambda u=e["url"]: webbrowser.open(u)).grid(row=0, column=0)
                ttk.Label(f, text=e.get("note", ""), style="Note.TLabel", wraplength=WRAP - 160).grid(
                    row=0, column=1, sticky="w", padx=(8, 0))
                row(f, pady=(4, 0))

        pub = v.get("published") or {}
        if v["update"] and v["dev_folder"]:
            row(ttk.Label(self.body, text=f"main 上已發佈 v{pub['version']}：開發資料夾用 GitHub Desktop 的 Fetch／Pull",
                          style="Note.TLabel", wraplength=WRAP), pady=(6, 0))
        elif v["update"] and not v["hidden"] and not v["website_only"]:
            row(ttk.Separator(self.body), sticky="ew", pady=(8, 4))
            row(ttk.Label(self.body, text=f"有新版：v{v['installed'] or '?'} → v{pub['version']}（{pub.get('date', '')}）",
                          style="Update.TLabel"))
            notes = pub.get("notes") or []
            shown = notes if self.notes_open else notes[:3]
            if shown:
                lab = row(ttk.Label(self.body, text="\n".join("‧ " + n for n in shown), style="Body.TLabel",
                                    wraplength=WRAP, justify="left", cursor="hand2" if len(notes) > 3 else ""))
                if len(notes) > 3:
                    more = row(ttk.Label(self.body, text=("▴ 收起" if self.notes_open else f"▾ 還有 {len(notes) - 3} 條"),
                                         style="Link.TLabel", cursor="hand2"))
                    for w in (lab, more):
                        w.bind("<Button-1>", lambda e: self.toggle_notes())
            size = estimate.fmt_bytes(v["download_size"]) if v["download_size"] else "?"
            if v["download_size"] and not v["download_size_exact"]:
                size = "約 " + size
            lo, hi, basis = v["time"]
            facts = [f"下載 {size}"]
            if v["unpacked_size"]:
                facts.append(f"裝好約 {estimate.fmt_bytes(v['unpacked_size'])}")
            facts.append(f"時間：{estimate.fmt_range(lo, hi)}")
            row(ttk.Label(self.body, text="　｜　".join(facts), style="Body.TLabel", wraplength=WRAP))
            row(ttk.Label(self.body, text=basis, style="Note.TLabel"))
            if v["staged"]:
                row(ttk.Label(self.body, text=f"v{v['staged'].get('version')} 已經下載好：下次從這裡按「開啟」時先更新再開",
                              style="Note.TLabel", wraplength=WRAP))
            buttons(("更新", self.on_update, not self.busy), ("稍後", self.on_later), ("略過這一版", self.on_skip))
        elif v["update"] and v["skipped"] == pub.get("version"):
            f = ttk.Frame(self.body, style="In.TFrame")
            ttk.Label(f, text=f"已略過 v{pub['version']}", style="Note.TLabel").grid(row=0, column=0)
            link = ttk.Label(f, text="取消略過", style="Link.TLabel", cursor="hand2")
            link.grid(row=0, column=1, padx=(8, 0))
            link.bind("<Button-1>", lambda e: self.on_unskip())
            row(f, pady=(4, 0))
        elif pub.get("version") and v["is_installed"] and not v["update"]:
            row(ttk.Label(self.body, text=f"已經是最新版（GitHub 上是 v{pub['version']}）", style="Note.TLabel"))

        rb = v.get("rollback")
        if rb and not v["dev_folder"]:
            f = ttk.Frame(self.body, style="In.TFrame")
            ttk.Button(f, text=f"還原上一版{(' v' + rb['version']) if rb.get('version') else ''}",
                       command=self.on_rollback).grid(row=0, column=0)
            ttk.Label(f, text=f"保留上一版多佔 {estimate.fmt_bytes(rb.get('bytes', 0))}", style="Note.TLabel").grid(
                row=0, column=1, padx=(8, 0))
            row(f, pady=(4, 0))

        if v.get("owner"):
            row(ttk.Separator(self.body), sticky="ew", pady=(8, 4))
            pend = v.get("pending")
            if pend and pend.get("version") and not pend.get("same_as_main"):
                ci = {"success": "✓", "failure": "✗", "running": "…", "none": "？", "no_cloud": "!"}.get(
                    pend.get("ci_state"), "？")
                row(ttk.Label(self.body, text=f"Claude 準備好 v{pend['version']}　雲端測試 {ci} {pend.get('ci_text', '')}",
                              style="Owner.TLabel", wraplength=WRAP))
                lo, hi, basis = v.get("receive_time") or (None, None, "")
                f = ttk.Frame(self.body, style="In.TFrame")
                b = ttk.Button(f, text="收更新", command=self.on_receive)
                if not v.get("can_receive") or self.busy:
                    b.state(["disabled"])
                b.grid(row=0, column=0)
                note = v.get("receive_note") or ""
                if lo is not None:
                    note = (note + "　" if note else "") + f"時間：{estimate.fmt_range(lo, hi)}（{basis}）"
                ttk.Label(f, text=note, style="Note.TLabel", wraplength=WRAP - 120).grid(row=0, column=1, sticky="w",
                                                                                        padx=(8, 0))
                row(f, pady=(4, 0))
            else:
                when = _when(v.get("pending_at"))
                row(ttk.Label(self.body, text="擁有者：目前沒有 Claude 準備好、還沒收的版本" + (f"（{when} 查的）" if when else ""),
                              style="Note.TLabel"))
        self.open_btn.state(["disabled"] if (self.busy or not v["is_installed"]) else ["!disabled"])
        self.after_idle(self.fit_text)

    def toggle_notes(self):
        self.notes_open = not self.notes_open
        self.refresh(self.v)

    def say(self, text, error=False):
        self.msg.configure(text=text, style="Error.TLabel" if error else "Note.TLabel")

    def set_busy(self, on, text=""):
        self.busy = on
        if on:
            self.progress.grid(row=4, column=0, sticky="ew", pady=(6, 0))
            self.progress.configure(value=0)
        else:
            self.progress.grid_remove()
        if text:
            self.say(text)
        self.refresh(self.gui.hub.view(self.app))

    # ---- 按鈕 ----
    def on_open(self):
        self.gui.open_app(self)

    def on_update(self):
        self.gui.start_update(self)

    def on_later(self):
        self.gui.hub.snooze(self.app["id"])
        self.say("這次先不更新；下次打開 Yeep Hub 會再提醒")
        self.refresh(self.gui.hub.view(self.app))

    def on_skip(self):
        ver = (self.v.get("published") or {}).get("version")
        self.gui.hub.skip(self.app["id"], ver)
        self.say(f"已略過 v{ver}；有更新的版本時會再提醒")
        self.refresh(self.gui.hub.view(self.app))

    def on_unskip(self):
        self.gui.hub.unskip(self.app["id"])
        self.refresh(self.gui.hub.view(self.app))

    def on_rollback(self):
        self.gui.start_rollback(self)

    def on_receive(self):
        self.gui.start_receive(self)

    def on_choose_folder(self):
        d = filedialog.askdirectory(title=f"{self.app['name']} 裝在哪個資料夾？", mustexist=True)
        if d:
            self.gui.hub.set_folder(self.app["id"], d)
            self.refresh(self.gui.hub.view(self.app))

    def on_install_new(self):
        parent = filedialog.askdirectory(title=f"要把 {self.app['name']} 裝在哪個資料夾裡？", mustexist=True)
        if not parent:
            return
        folder = self.gui.hub.default_new_folder(self.app, parent)
        if not messagebox.askokcancel(self.gui.hub.name, f"安裝到：\n{folder}", parent=self.gui.root):
            return
        self.gui.start_update(self, folder=folder, new=True)


class HubWindow:
    def __init__(self, root, hub):
        self.root, self.hub = root, hub
        self.q = queue.Queue()
        self.cards = {}
        root.title(f"{hub.name} v{__version__}")
        root.geometry("900x700")
        root.minsize(560, 420)
        textfix.install(root)
        self._style()
        top = ttk.Frame(root, padding=(PAD, PAD, PAD, 4))
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(2, weight=1)
        ttk.Label(top, text=hub.name, style="Hub.TLabel").grid(row=0, column=0, sticky="w")
        if hub.owner_mode:
            ttk.Label(top, text="擁有者模式", style="Badge2.TLabel").grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.check_btn = ttk.Button(top, text="⟳ 檢查更新", command=lambda: self.start_refresh(auto=False))
        self.check_btn.grid(row=0, column=3, sticky="e")
        sf = ttk.Frame(top)
        sf.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(6, 0))
        sf.columnconfigure(1, weight=1)
        ttk.Label(sf, text="搜尋").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.layout_cards())
        ttk.Entry(sf, textvariable=self.search).grid(row=0, column=1, sticky="ew")
        self.status = ttk.Label(root, text="", style="Note.TLabel", padding=(PAD, 0, PAD, 4), wraplength=WRAP + 200)
        self.status.grid(row=1, column=0, sticky="ew")
        self.scroll = ScrollFrame(root)
        self.scroll.grid(row=2, column=0, sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)
        for app in hub.apps():
            card = Card(self.scroll.inner, self, app)
            self.cards[app["id"]] = card
            card.refresh(hub.view(app))
        self.scroll.inner.columnconfigure(0, weight=1)
        self.layout_cards()
        self.show_status()
        root.bind("<Configure>", lambda e: e.widget is root and self.status.configure(
            wraplength=max(200, e.width - 2 * PAD)))
        self._after = root.after(100, self._poll)

    def close(self):
        try:
            self.root.after_cancel(self._after)
        except Exception:  # noqa: BLE001
            pass

    def _style(self):
        s = ttk.Style(self.root)
        if "vista" in s.theme_names():
            s.theme_use("vista")
        elif "clam" in s.theme_names():
            s.theme_use("clam")
        family = "Microsoft JhengHei UI" if sys.platform.startswith("win") else None
        if family:
            try:
                import tkinter.font as tkfont
                for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
                    tkfont.nametofont(name).configure(family=family)
            except Exception:  # noqa: BLE001
                pass
        bg = "#ffffff"
        s.configure("Card.TFrame", background=bg, relief="solid", borderwidth=1)
        s.configure("In.TFrame", background=bg)
        for name, opts in {"Title.TLabel": {"font": ("", 13, "bold")}, "Sub.TLabel": {"foreground": "#444"},
                           "Body.TLabel": {}, "Note.TLabel": {"foreground": "#666"},
                           "Link.TLabel": {"foreground": "#1a5fb4"}, "Update.TLabel": {"foreground": "#1a5fb4",
                                                                                         "font": ("", 10, "bold")},
                           "Owner.TLabel": {"foreground": "#7a3e00"}, "Error.TLabel": {"foreground": "#b00020"},
                           "Badge.TLabel": {"foreground": "#7a3e00", "font": ("", 9, "bold")}}.items():
            s.configure(name, background=bg, **opts)
        s.configure("Hub.TLabel", font=("", 16, "bold"))
        s.configure("Badge2.TLabel", foreground="#7a3e00", font=("", 9, "bold"))
        s.configure("Accent.TButton", font=("", 10, "bold"))

    def layout_cards(self):
        q = self.search.get().strip().lower()
        r = 0
        for app in self.hub.apps():
            card = self.cards[app["id"]]
            hay = " ".join([app["name"], app.get("tagline", ""), app.get("description", "")]).lower()
            if q and q not in hay:
                card.grid_remove()
                continue
            card.grid(row=r, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
            r += 1

    def show_status(self, errors=None):
        times = [self.hub.store.get_cache(a["id"], "published")[1] for a in self.hub.apps()]
        times = [t for t in times if t]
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
            parts.append("讀不到：" + "、".join(names) + "（" + str(next(iter(errors[k] for k in bad))) + "）")
        self.status.configure(text="　".join(parts))

    # ---- 背景工作 ----
    def run_bg(self, card, fn, done, busy_text=""):
        if card:
            card.set_busy(True, busy_text)

        def work():
            try:
                res = fn()
                self.q.put((card, done, res, None))
            except Exception as e:  # noqa: BLE001 — 錯誤顯示在卡片上
                self.q.put((card, done, None, e))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if item[0] == "progress":
                    _, card, stage, d, t = item
                    pct = (d / t * 100) if t else 0
                    card.progress.configure(value=pct if stage == "install" else min(pct, 99))
                    card.say(("下載中 " + estimate.fmt_bytes(d) + (f" / {estimate.fmt_bytes(t)}" if t else ""))
                             if stage == "download" else f"安裝中 {d}/{t} 個檔案")
                    continue
                card, done, res, err = item
                if card:
                    card.set_busy(False)
                done(card, res, err)
        except queue.Empty:
            pass
        self._after = self.root.after(100, self._poll)

    def progress_cb(self, card):
        return lambda stage, d, t: self.q.put(("progress", card, stage, d, t))

    def refresh_cards(self):
        for app in self.hub.apps():
            self.cards[app["id"]].refresh(self.hub.view(app))

    def start_refresh(self, auto=True):
        self.check_btn.state(["disabled"])
        self.status.configure(text="檢查更新中…")

        def done(_card, res, err):
            self.check_btn.state(["!disabled"])
            self.refresh_cards()
            self.show_status(res if not err else {"*": f"檢查失敗：{err}"})

        self.run_bg(None, lambda: self.hub.refresh(auto=auto), done)

    def open_app(self, card):
        aid = card.app["id"]

        def go():
            staged = self.hub.apply_staged(aid, progress=lambda d, t: self.q.put(("progress", card, "install", d, t)))
            used = self.hub.open(aid)
            return staged, used

        def done(card, res, err):
            if err:
                card.say(f"打不開：{err}", error=True)
            else:
                staged, used = res
                card.say((f"已先更新到 v{staged}，" if staged else "") + f"已開啟（{used}）")
            card.refresh(self.hub.view(card.app))

        self.run_bg(card, go, done)

    def start_update(self, card, folder=None, new=False):
        aid = card.app["id"]

        def check():
            return self.hub.preflight(card.app, folder)

        def after_check(card, pf, err):
            if err:
                card.say(f"檢查失敗：{err}", error=True)
                return
            if not pf["ok"]:
                messagebox.showwarning(self.hub.name, "\n".join(pf["problems"]), parent=self.root)
                return
            if pf["running"] is True:
                choice = ask_running(self.root, self.hub.name, card.app["name"])
                if choice == "next":
                    self.run_bg(card, lambda: self.hub.stage(aid, progress=self.progress_cb(card)), staged_done,
                                "下載中…")
                    return
                if choice != "close":
                    return
                self.run_bg(card, lambda: self._close_then_update(card.app, folder), update_done, "請它關掉中…")
                return
            if pf["running"] is None and not new and card.app.get("role") != "hub":
                if not messagebox.askokcancel(self.hub.name, f"看不出 {card.app['name']} 是不是開著。\n"
                                              "如果開著，請先關掉再按「確定」。", parent=self.root):
                    return
            self.run_bg(card, lambda: self.hub.update(aid, folder, progress=self.progress_cb(card)), update_done,
                        "下載中…")

        def staged_done(card, ver, err):
            if err:
                card.say(f"下載失敗：{err}", error=True)
            else:
                card.say(f"v{ver} 已經下載並驗證好；下次從這裡按「開啟」時會先更新再打開")
            card.refresh(self.hub.view(card.app))

        def update_done(card, res, err):
            if err:
                card.say(f"沒有更新：{err}", error=True)
            else:
                extra = "　重新打開 Yeep Hub 後生效" if card.app.get("role") == "hub" else ""
                card.say(f"已更新到 v{res['version']}（{res['files']} 個檔案）；上一版留著，可以一鍵還原{extra}")
            card.refresh(self.hub.view(card.app))

        self.run_bg(card, check, after_check, "檢查空間和是不是開著…")

    def _close_then_update(self, app, folder):
        from . import procs
        folder = folder or self.hub.folder(app)
        plist = procs.list_processes(self.hub.proc_runner) or []
        procs.ask_close(procs.running_in(folder, plist), self.hub.proc_runner)
        if not procs.wait_closed(folder, 30, self.hub.proc_runner):
            raise RuntimeError("它還開著（可能在問要不要存檔）。存好、關掉之後再按一次「更新」")
        return self.hub.update(app["id"], folder, progress=self.progress_cb(self.cards[app["id"]]))

    def start_rollback(self, card):
        rb = card.v.get("rollback") or {}
        if not messagebox.askokcancel(self.hub.name, f"把 {card.app['name']} 還原成上一版"
                                      f"{(' v' + rb['version']) if rb.get('version') else ''}？\n請先關掉它。",
                                      parent=self.root):
            return

        def done(card, ver, err):
            card.say(f"沒有還原：{err}" if err else f"已還原到上一版{(' v' + ver) if ver else ''}", error=bool(err))
            card.refresh(self.hub.view(card.app))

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
            card.refresh(self.hub.view(card.app))

        self.run_bg(card, lambda: self.hub.receive(card.app["id"]), done, "收更新視窗執行中…（跑完會自動更新這張卡片）")


def _descendants(w):
    for c in w.winfo_children():
        yield c
        yield from _descendants(c)


def ask_running(root, title, name):
    """軟體正開著：關掉並更新 / 下次開啟時更新 / 取消。回傳 "close" / "next" / None。"""
    win = tk.Toplevel(root)
    win.title(title)
    win.transient(root)
    win.resizable(False, False)
    out = {"v": None}
    ttk.Label(win, text=f"{name} 正開著。", padding=(PAD, PAD, PAD, 0), font=("", 11, "bold")).grid(row=0, column=0,
                                                                                                    sticky="w")
    ttk.Label(win, text="「關掉並更新」會請它關閉（跟按視窗的 × 一樣，沒存的東西它會問你），關好之後更新。\n"
                        "「下次開啟時更新」現在先下載好，下次從 Yeep Hub 打開它時先更新。",
              padding=PAD, wraplength=440, justify="left").grid(row=1, column=0, sticky="w")
    f = ttk.Frame(win, padding=(PAD, 0, PAD, PAD))
    f.grid(row=2, column=0, sticky="e")

    def pick(v):
        out["v"] = v
        win.destroy()

    ttk.Button(f, text="關掉並更新", command=lambda: pick("close")).grid(row=0, column=0, padx=(0, 6))
    ttk.Button(f, text="下次開啟時更新", command=lambda: pick("next")).grid(row=0, column=1, padx=(0, 6))
    ttk.Button(f, text="取消", command=lambda: pick(None)).grid(row=0, column=2)
    win.grab_set()
    root.wait_window(win)
    return out["v"]


def icon_path():
    from . import ROOT
    p = os.path.join(ROOT, "assets", "yeephub.ico")
    return p if os.path.exists(p) else None


def main(argv=None, hub=None):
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
# 用假資料（不連網、不碰真的軟體）開視窗，縮到最小、放大，各檢查一次有沒有東西被切掉。
# ---------------------------------------------------------------------------
SIZES = [(560, 420), (900, 700), (1366, 768)]


def selftest(shot_dir=None, scales=(1.0, 1.25, 1.5)):
    from . import demo
    from .yeep_core import layoutcheck
    problems = []
    for owner_mode in (True, False):
        hub, root_dir = demo.make(owner_mode=owner_mode)
        try:
            for scale in scales:
                root, win = tk.Tk(), None
                try:
                    root.tk.call("tk", "scaling", scale * 96 / 72)
                    win = HubWindow(root, hub)
                    for card in win.cards.values():       # 有一張展開說明，看展開後也不會被切
                        card.notes_open = True
                        card.refresh(hub.view(card.app))
                        break
                    for w, h in SIZES:
                        root.geometry(f"{w}x{h}")
                        for _ in range(3):
                            root.update()
                        where = f"{'擁有者' if owner_mode else '使用者'} {int(scale * 100)}% {w}x{h}"
                        found, _boxes = layoutcheck.audit(root, where)
                        problems += found
                        # 換資料夾時的搜尋：打字後游標在最後
                        if shot_dir:
                            _shot(root, os.path.join(shot_dir, f"{'owner' if owner_mode else 'user'}-"
                                                               f"{int(scale * 100)}-{w}x{h}.png"))
                    win.search.set("magpie")
                    root.update()
                    shown = [c for c in win.cards.values() if c.winfo_ismapped()]
                    if len(shown) != 1:
                        problems.append(f"搜尋 magpie 應該只剩 1 張卡片，結果 {len(shown)} 張")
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
    os.makedirs(os.path.dirname(path), exist_ok=True)
    x, y = root.winfo_rootx(), root.winfo_rooty()
    try:
        ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(path)
    except Exception:  # noqa: BLE001
        pass


def selftest_main(argv):
    shot_dir = argv[0] if argv else None
    problems = selftest(shot_dir)
    for p in problems:
        print("✗", p)
    print("自我測試：" + ("全部通過" if not problems else f"{len(problems)} 個排版問題"))
    return 1 if problems else 0
