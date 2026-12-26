"""Yeep Hub 的小視窗（設定、動態、體檢、版本紀錄、收更新、紀錄、AI 連線、外掛…）和迷你列。

v0.33.0 從 gui.py 拆出來。只 import gui_base、gui_preview；要用主視窗的東西一律走傳進來的 `win`。對外還是用 `yeephub.gui`。"""
from __future__ import annotations

import os
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from tkinter import filedialog, messagebox, ttk
from . import ROOT, __version__, bundled, config, estimate, localapps, moving, procs, sources, textfix
from .gui_base import *  # noqa: F401,F403
from .gui_preview import *  # noqa: F401,F403

__all__ = [
    "WelcomeDialog",
    "_all_text",
    "AiDialog",
    "VersionsDialog",
    "LogDialog",
    "_Dialog",
    "SettingsDialog",
    "LooksDialog",
    "RollbackDialog",
    "ReceiveBatchDialog",
    "ReceiveCheckDialog",
    "BusyPcDialog",
    "BatchSummaryDialog",
    "ActivityDialog",
    "HealthDialog",
    "StallShareDialog",
    "MoveDialog",
    "RestoreDialog",
    "PluginsDialog",
    "MiniBar",
]


class AiDialog:
    """標題列「AI 連線」：開／關、權限、怎麼讓 Claude 連上、最近 AI 做了什麼。"""

    def __init__(self, win):
        self.win = win
        root, t, f = win.root, win.t, win.f
        self.top = top = tk.Toplevel(root, bg=t["surface"])
        top.title(f"{win.hub.name}：AI 連線")
        top.transient(root)
        top.resizable(False, False)
        top.columnconfigure(0, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)
        lab = lambda text, fg="sub", font=f.body: Para(top, text=text, font=font, fg=t[fg], bg=t["surface"],
                                                           wraplength=460, justify="left", anchor="w")
        lab("AI 連線", "text", f.h2).grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 4))
        lab("讓 Claude Desktop 或 Claude Code 看得到 Yeep Hub：每個軟體的版本、有沒有更新、"
            "Claude 準備好的版本、收更新和開啟的紀錄。只連這台電腦，關掉 Yeep Hub 就斷。").grid(
            row=1, column=0, sticky="ew", padx=20)
        if win.hub.ai_owner:
            who = ("這台是擁有者的電腦：可以讓 AI 打開軟體、收更新。AI 按的都是同一個按鈕，"
                   "收更新一樣先跳確認視窗，發佈前還要你在收更新視窗按 Y。")
        else:
            who = "這台不是擁有者的電腦：AI 只能看，不能打開軟體、不能收更新。更新只有擁有者本人能收。"
        lab(who, "owner" if win.hub.ai_owner else "muted").grid(row=2, column=0, sticky="ew", padx=20, pady=(8, 0))
        self.perm = tk.StringVar(value=win.hub.ui_get("ai_perm", "read") if win.hub.ai_owner else "read")
        box = tk.Frame(top, bg=t["surface"])
        box.grid(row=3, column=0, sticky="w", padx=16, pady=(8, 0))
        self.radios = []
        for i, key in enumerate(("read", "ask", "write")):   # 一行一個：字大、視窗窄也放得下
            rb = Check(box, win, PERM_TEXT[key], self.perm, value=key, command=lambda: win.ai_set_perm(self.perm.get()))
            rb.grid(row=i, column=0, sticky="w")
            if key != "read" and not win.hub.ai_owner:
                rb.configure(state="disabled")
            self.radios.append(rb)
        self.state = lab("")
        self.state.grid(row=4, column=0, sticky="ew", padx=20, pady=(10, 0))
        # Claude 最後一次連進來、Claude Desktop 的設定裡有沒有 Yeep Hub（v0.10.0）
        self.seen = lab("", "muted", f.small)
        self.seen.grid(row=9, column=0, sticky="ew", padx=20, pady=(0, 2))
        fl = tk.Frame(top, bg=t["surface"])
        fl.grid(row=5, column=0, sticky="w", padx=20, pady=(8, 0))
        self.toggle = Btn(fl, win, "開啟", command=self.on_toggle, kind="primary")
        self.toggle.grid(row=0, column=0, sticky="w")
        Para(fl, text="第一次用：讓 Claude 知道怎麼連到 Yeep Hub（擇一，做一次就好）", font=f.small, fg=t["muted"],
                 bg=t["surface"], wraplength=460, justify="left").grid(row=1, column=0, sticky="w", pady=(8, 2))
        fl2 = tk.Frame(fl, bg=t["surface"])
        fl2.grid(row=2, column=0, sticky="w")
        Btn(fl2, win, "加進 Claude Desktop", command=self.on_desktop).grid(row=0, column=0, padx=(0, 6))
        Btn(fl2, win, "複製 Claude Code 指令", command=self.on_code).grid(row=0, column=1)
        self.note = lab("", "muted", f.small)
        self.note.grid(row=6, column=0, sticky="ew", padx=20, pady=(6, 0))
        lab("最近 AI 做了什麼", "text", f.bold).grid(row=7, column=0, sticky="ew", padx=20, pady=(12, 2))
        self.log = lab("", "muted", f.small)
        self.log.grid(row=8, column=0, sticky="ew", padx=20, pady=(0, 6))
        self.desk = lab("", "muted", f.small)
        self.desk.grid(row=10, column=0, sticky="ew", padx=20, pady=(0, 18))
        self._seen_job = None
        self.refresh()
        center_on(win, top)

    def refresh(self):
        win = self.win
        try:
            if not self.top.winfo_exists():
                return
            if win.ai is not None:
                self.state.configure(text=f"已開啟（{PERM_TEXT.get(win.ai.perm, '只能看')}）。在 Claude 裡問 Yeep Hub "
                                          "的事就會用到；按「中斷」或關掉 Yeep Hub 就斷。")
                self.toggle.configure(text="中斷")
            else:
                self.state.configure(text="關閉中：Claude 現在看不到 Yeep Hub。")
                self.toggle.configure(text="開啟")
            rows = [f"{time.strftime('%H:%M', time.localtime(ts))}　{text}" for ts, text in win.ai_events[-8:]]
            self.log.configure(text="\n".join(rows) or "還沒有")
            self.seen.configure(text=self.seen_text())
            self.desk.configure(text=self.desk_text())
            # 「幾秒前」跟著走：視窗開著時每 15 秒更新一次這一行（關掉就停）
            if self._seen_job is None:
                self._seen_job = self.top.after(15000, self._seen_tick)
        except tk.TclError:
            pass

    def _seen_tick(self):
        self._seen_job = None
        self.refresh()

    def seen_text(self):
        """「Claude 最後一次連進來：3 分鐘前（get_state）」；沒開或還沒人來問也說清楚。"""
        ai = self.win.ai
        if ai is None:
            return ""
        ts = getattr(ai, "last_seen", None)
        if not ts:
            return ("還沒有 Claude 連進來。Claude Desktop：完全結束再打開，然後開一個新對話問 Yeep Hub 的事；"
                    "Claude Code：重開一次。")
        return f"Claude 最後一次連進來：{_ago(ts) or '剛剛'}" + (f"（{ai.last_what}）" if ai.last_what else "")

    def desk_text(self):
        from .ai import mcp_server as MS
        try:
            if MS.desktop_has_us():
                return "Claude Desktop 的設定：有 Yeep Hub ✓"
            if self.win.hub.ui_get("ai_desktop_added", False):
                return "Claude Desktop 的設定：沒有 Yeep Hub 了（可能被 Claude Desktop 蓋掉）——按「加進 Claude Desktop」再加一次"
            return "Claude Desktop 的設定：還沒有 Yeep Hub（要用 Claude Desktop 的話按「加進 Claude Desktop」）"
        except Exception:  # noqa: BLE001 — 讀不到設定不影響這個視窗
            return ""

    def on_toggle(self):
        # 記住你上次是開著還是關著（v0.11.0）：開著的話，下次打開 Yeep Hub 自動開
        if self.win.ai is not None:
            self.win.ai_stop()
            self.win.hub.ui_set("ai_auto", False)
        else:
            self.win.ai_start()
            self.win.hub.ui_set("ai_auto", True)

    def on_desktop(self, running=None):
        """加進 Claude Desktop（v0.10.0）：Claude Desktop 開著的時候會把設定存回去、蓋掉剛加的，
        所以先看它是不是開著；開著就請你先完全結束它。寫完再讀一次確認。"""
        from .yeep_core import mcpconfig as MC
        self.note.configure(text="先看看 Claude Desktop 是不是開著…")
        if running is not None:          # 測試直接給答案
            self._desktop_checked(None, running, None)
            return
        self.win.run_bg(None, MC.claude_running, self._desktop_checked)

    def _desktop_checked(self, _card, running, _err, ask=None):
        from .yeep_core import mcpconfig as MC
        ask = ask or (lambda text: messagebox.askokcancel(self.win.hub.name, text, parent=self.top))
        if running:
            if not ask("Claude Desktop 現在開著。\n\n它開著的時候會把設定存回去，剛加進去的 Yeep Hub 會被蓋掉"
                       "（2026-12-14 就是這樣）。\n\n請先完全結束 Claude Desktop：\n" + MC.quit_hint() +
                       "\n\n結束之後按「確定」就加進去；開著的其實是 Claude Code（終端機）的話，也可以直接按「確定」。"):
                self.note.configure(text="沒有加：先完全結束 Claude Desktop，再按一次「加進 Claude Desktop」。")
                return False
        return self._desktop_add()

    def _desktop_add(self):
        from .ai import mcp_server as MS
        try:
            path = MS.add_to_desktop_config()
        except Exception as e:  # noqa: BLE001
            self.note.configure(text=f"沒有加進去：{e}")
            return False
        self.win.hub.ui_set("ai_desktop_added", True)
        self.note.configure(text=f"已加進 {path}，也再讀了一次確認在裡面 ✓（原本的設定備份成 .bak）。\n"
                                 "現在打開 Claude Desktop：設定 → 桌面應用程式 會看到 yeep-hub「執行中」，"
                                 "開一個新對話問 Yeep Hub 的事就好。")
        self.refresh()
        return True

    def on_code(self):
        from .ai import mcp_server as MS
        try:
            self.win.root.clipboard_clear()
            self.win.root.clipboard_append(MS.claude_code_command())
            self.note.configure(text="已複製：貼到終端機執行一次，Claude Code 就會看到 Yeep Hub。")
        except tk.TclError as e:
            self.note.configure(text=f"沒有複製：{e}")

    def close(self):
        self.win.ai_dlg = None
        if getattr(self, "_seen_job", None) is not None:
            try:
                self.top.after_cancel(self._seen_job)
            except tk.TclError:
                pass
            self._seen_job = None
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        self.perm = None        # 在畫面執行緒放掉（Tk 的變數不能在別的執行緒被回收）


class VersionsDialog:
    """版本紀錄：「已發佈」和「待收」兩個分頁；每個軟體這一版的重點（已發佈看 release notes，待收看 worklog 那一段）。"""

    def __init__(self, win, tab="released"):
        self.win = win
        root, t, f = win.root, win.t, win.f
        self.top = top = tk.Toplevel(root, bg=t["surface"])
        top.title(f"{win.hub.name}：版本紀錄")
        top.transient(root)
        center_on(win, top, "680x560")
        top.minsize(420, 300)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(1, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: self.close())
        self.tabs = tk.Frame(top, bg=t["surface"])
        self.tabs.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        body = tk.Frame(top, bg=t["surface"])
        body.grid(row=1, column=0, sticky="nsew", padx=(16, 6), pady=(0, 14))
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.txt = tk.Text(body, wrap="word", bd=0, highlightthickness=0, bg=t["surface"], fg=t["text"],
                           font=f.body, padx=4, pady=4, cursor="arrow", spacing1=2, spacing3=2)
        bar = ttk.Scrollbar(body, orient="vertical", command=self.txt.yview, style="Hub.Vertical.TScrollbar")
        self.txt.configure(yscrollcommand=bar.set)
        self.txt.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        pad = px(win, 46)                        # 圖示右邊：說明跟名字對齊（v0.52.0）
        self.txt.tag_configure("app", font=f.h3, foreground=t["text"], spacing1=px(win, 14), spacing3=px(win, 4))
        self.txt.tag_configure("title", font=f.bold, foreground=t["sub"], lmargin1=pad, lmargin2=pad)
        self.txt.tag_configure("muted", font=f.small, foreground=t["muted"], lmargin1=pad, lmargin2=pad)
        self.txt.tag_configure("point", lmargin1=pad, lmargin2=pad + px(win, 14))
        self.txt.tag_configure("line", font=("TkDefaultFont", 2), spacing1=px(win, 10), background=t["surface"])
        self.show(tab if tab == "released" or win.hub.show_owner else "released")

    def show(self, tab):
        self.tab = tab
        win, t = self.win, self.win.t
        for w in self.tabs.winfo_children():
            w.destroy()
        rel, pend = self.rows()
        Btn(self.tabs, win, f"已發佈　{len(rel)}", kind="chip_on" if tab == "released" else "chip",
            command=lambda: self.show("released")).grid(row=0, column=0)
        if win.hub.show_owner:
            Btn(self.tabs, win, f"待收　{len(pend)}", kind="chip_on" if tab == "pending" else "chip",
                command=lambda: self.show("pending")).grid(row=0, column=1, padx=(6, 0))
        tx = self.txt
        tx.configure(state="normal")
        tx.delete("1.0", "end")
        rows = rel if tab == "released" else pend
        if not rows:
            tx.insert("end", "沒有等你收的版本。Claude 推好新版時，這裡會列出每一版的重點。" if tab == "pending" else
                      "還沒有資料：按「檢查更新」。", "muted")
        for i, r in enumerate(rows):
            tag = f"go{i}"
            if i:                                         # 兩個軟體中間一條細線
                ln = tk.Frame(tx, bg=t["border"], height=1, width=px(win, 610))
                tx.window_create("end", window=ln)
                tx.insert("end", "\n", ("line",))
            app = win.hub.app(r["id"])
            tx.window_create("end", window=app_badge(tx, win, app, 32), padx=0, pady=px(win, 4))
            tx.insert("end", "　" + r["name"] + "　", ("app", tag))
            tone = ("owner", "owner_bg") if tab == "pending" else ("accent", "info_bg")
            tx.window_create("end", window=Pill(tx, win, r["version"], t[tone[0]], t[tone[1]]))
            if r.get("date"):
                tx.insert("end", "　" + r["date"], ("muted",))
            tx.insert("end", "　")
            tx.window_create("end", window=Btn(tx, win, "看詳細", kind="ghost", command=lambda a=r["id"]: self.go(a)))
            tx.insert("end", "\n")
            tx.tag_bind(tag, "<ButtonRelease-1>", lambda e, a=r["id"]: self.go(a))
            if r.get("title"):
                tx.insert("end", r["title"] + "\n", ("title",))
            for p in r.get("points", []):
                tx.insert("end", "・" + p + "\n", ("point",))
            if r.get("extra"):
                tx.insert("end", r["extra"] + "\n", ("muted",))
        tx.configure(state="disabled")

    def rows(self):
        """(已發佈, 待收)：[{id, name, version, date, title, points, extra}]。"""
        rel, pend = [], []
        hub = self.win.hub
        for a in hub.apps():
            v = hub.view(a)
            pub = v.get("published") or {}
            if pub.get("version"):
                extra = f"你裝的是 v{v['installed']}" if v.get("installed") and v["installed"] != pub["version"] else ""
                rel.append({"id": a["id"], "name": a["name"], "version": "v" + pub["version"],
                            "date": pub.get("date", ""), "points": list(pub.get("notes") or [])[:8], "extra": extra})
            if has_pending(v):
                p = v["pending"]
                wl = p.get("worklog") or {}
                pend.append({"id": a["id"], "name": a["name"], "version": "v" + p["version"],
                             "title": wl.get("title", ""), "points": list(wl.get("points") or []),
                             "extra": "　".join(x for x in (p.get("ci_text"), "" if wl else
                                                            "（worklog 裡沒有找到這一版的說明）") if x)})
        return rel, pend

    def go(self, aid):
        self.close()
        self.win.jump_to(aid)

    def close(self):
        self.win.versions_dlg = None
        try:
            self.top.destroy()
        except tk.TclError:
            pass


class LogDialog:
    """看完整的開啟紀錄（v0.6.0）：怎麼開的（啟動檔、參數、資料夾）＋軟體印出來的全部文字，可以複製、找字。"""

    LIVE_MS = 1000
    GEO = None                   # 大小和位置記在哪個名字下面；None＝"log_"＋哪一種紀錄

    def __init__(self, win, app, info, kind="open", live=False):
        self.win, self.app, self.info, self.kind = win, app, info, kind
        self.live, self._live_job, self._live_size = live, None, -1
        root, t, f = win.root, win.t, win.f
        what = {"receive": "收更新", "error": "錯誤"}.get(kind, "開啟")    # 收更新（v0.10.0）、錯誤紀錄（v0.14.0）也用這個視窗
        self.top = top = tk.Toplevel(root, bg=t["surface"])
        title = f"{app['name']}：錯誤紀錄" if kind == "error" else f"{app['name']}：上次{what}的紀錄"
        top.title(title)
        top.transient(root)
        self.geo_key = self.GEO or "log_" + kind
        geo = win.dialog_geometry(self.geo_key)
        top.geometry(geo) if geo else center_on(win, top, "760x520")
        top.minsize(420, 280)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: self.close())
        # v0.52.0：跟其他小視窗一樣——軟體圖示＋名字當標題，下面一行小字；紀錄放在圓角的框裡
        hd = self.hd = tk.Frame(top, bg=t["surface"])
        hd.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 2))
        hd.columnconfigure(1, weight=1)
        app_badge(hd, win, app, 34).grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, px(win, 12)))
        Para(hd, text=app["name"], font=f.h2, fg=t["text"], bg=t["surface"], anchor="w").grid(row=0, column=1, sticky="ew")
        self.what_lbl = Para(hd, text=title.split("：", 1)[-1], font=f.body, fg=t["sub"], bg=t["surface"], anchor="w")
        self.what_lbl.grid(row=1, column=1, sticky="ew")
        head = info.get("info") or f"{_when(info.get('at'))}（沒有記到怎麼開的：是 v0.6.0 以前的紀錄）"
        self.head_lbl = Para(top, text=head, font=f.small, fg=t["muted"], bg=t["surface"], anchor="w", justify="left", wraplength=700)
        self.head_lbl.grid(row=1, column=0, sticky="ew", padx=18, pady=(6, 0))
        top.bind("<Configure>", lambda e: e.widget is top and self.head_lbl.configure(wraplength=max(200, e.width - 40)), add="+")
        body = self.box = RoundFrame(top, win, r=10, fill=t["surface2"], border=t["border"], padx=px(win, 6), pady=px(win, 6))
        body.grid(row=2, column=0, sticky="nsew", padx=18, pady=(10, 0))
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        mono = tkfont.Font(root, family="Consolas" if sys.platform.startswith("win") else "Menlo"
                           if sys.platform == "darwin" else "DejaVu Sans Mono", size=9)
        self.txt = tk.Text(body, wrap="char", bd=0, highlightthickness=0, bg=t["surface2"], fg=t["text"], font=mono,
                           padx=8, pady=6, insertbackground=t["text"])
        bar = ttk.Scrollbar(body, orient="vertical", command=self.txt.yview, style="Hub.Vertical.TScrollbar")
        self.txt.configure(yscrollcommand=bar.set)
        self.txt.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        body.lift_corners()
        self.txt.tag_configure("err", foreground=t["bad"], background=t["bad_bg"])
        self.txt.tag_configure("hit", background=t["warn_bg"])
        text = info.get("text") or (f"（這次{what}沒有印出任何文字）" if kind == "open"
                                    else "（沒有錯誤紀錄）" if kind == "error"
                                    else "（這次沒有存到收更新視窗的內容：Mac、或收更新視窗被提早關掉時存不到）")
        for line in text.splitlines(True):
            low = line.lower()
            bad = any(k in low for k in ("error", "traceback", "exception", "錯誤", "失敗", "沒過", "沒有發佈", "failed"))
            self.txt.insert("end", line, ("err",) if bad else ())
        self.txt.configure(state="disabled")
        self.txt.see("end")
        fl = self.tools = Flow(top, t["surface"])
        fl.grid(row=3, column=0, sticky="ew", padx=18, pady=12)
        self.find = tk.StringVar(top)
        find_box = RoundFrame(fl, win, r=9, fill=t["surface2"], border=t["border"])
        mag = painter(win).icon("search", px(win, 15), t["muted"], t["surface2"])
        ml = tk.Label(find_box, image=mag, bg=t["surface2"], bd=0)
        ml.image = mag
        ml.grid(row=0, column=0, padx=(px(win, 10), 4))
        fe = tk.Entry(find_box, textvariable=self.find, font=f.body, bd=0, bg=t["surface2"], fg=t["text"],
                      insertbackground=t["text"], highlightthickness=0, width=16)
        fe.grid(row=0, column=1, ipady=px(win, 5), padx=(0, 8), pady=1)
        fl.add(find_box)
        self.find.trace_add("write", lambda *a: self.highlight())
        fl.add(Btn(fl, win, "複製全部", command=self.copy))
        fl.add(Btn(fl, win, "打開紀錄資料夾", command=lambda: open_path(os.path.dirname(info["path"]))))
        if kind == "receive" and not live:
            fl.add(Btn(fl, win, "複製給 Claude", command=self.copy_for_claude))
        if kind == "receive" and not live:
            card = win.cards.get(app["id"])
            if card is not None and card.receive_btn is not None and not card.receive_btn.instate(["disabled"]):
                fl.add(Btn(fl, win, "再收一次", kind="owner", command=lambda: (self.close(), card.on_receive())))
            elif card is not None and (card.v or {}).get("receive_blocked") and not card.busy:
                # 同一版上次沒收成、卡片上的按鈕不給按（v0.31.0）；你覺得是偶發的，這裡還是可以再試一次
                fl.add(Btn(fl, win, "還是再收一次", command=lambda: (self.close(), card.on_receive())))
        elif app.get("role") != "hub" and kind == "open":
            fl.add(Btn(fl, win, "用一般視窗開", command=lambda: win.cards[app["id"]].on_open_visible()
                       if app["id"] in win.cards else None))
        if not live:                 # 看進度的視窗上面已經有了
            fl.add(Btn(fl, win, "關閉", command=self.close, kind="ghost"))
        self.note = Para(top, text="", font=f.small, fg=t["muted"], bg=t["surface"], anchor="w")
        self.note.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 10))
        win.log_dlgs.append(self)
        if live:                 # 背景收更新的「看進度」（v0.13.0）：每秒讀一次紀錄檔，有新的就接上、捲到最下面
            top.title(f"{app['name']}：收更新進度")
            self.what_lbl.configure(text="收更新進度")
            self.note.configure(text="收更新在背景跑，這裡跟著更新（關掉這個視窗不會停下收更新）")
            self._live_tick()

    def _live_tick(self):
        self._live_job = None
        path = self.info.get("path")
        try:
            size = os.path.getsize(path) if path and os.path.isfile(path) else -1
        except OSError:
            size = -1
        if size != self._live_size:
            self._live_size = size
            try:
                with open(path, encoding="utf-8", errors="replace") as f_:
                    text = f_.read()[-200000:]
            except (OSError, TypeError):
                text = ""
            self.info["text"] = text
            try:
                at_end = self.txt.yview()[1] > 0.98
                self.txt.configure(state="normal")
                self.txt.delete("1.0", "end")
                for line in text.splitlines(True):
                    low = line.lower()
                    bad = any(k in low for k in ("error", "traceback", "錯誤", "失敗", "沒過", "沒有發佈", "failed"))
                    self.txt.insert("end", line, ("err",) if bad else ())
                self.txt.configure(state="disabled")
                if at_end:
                    self.txt.see("end")
            except tk.TclError:
                return
        card = self.win.cards.get(self.app["id"])
        if card is not None and card.busy:
            try:
                self._live_job = self.top.after(self.LIVE_MS, self._live_tick)
            except tk.TclError:
                pass
        else:
            try:
                self.note.configure(text="收更新跑完了（結果寫在卡片上）")
            except tk.TclError:
                pass

    def highlight(self):
        try:
            q = self.find.get()
        except (tk.TclError, AttributeError):
            return 0
        tx = self.txt
        tx.tag_remove("hit", "1.0", "end")
        if not q:
            self.note.configure(text="")
            return 0
        n, start = 0, "1.0"
        first = None
        while True:
            pos = tx.search(q, start, stopindex="end", nocase=True)
            if not pos:
                break
            end = f"{pos}+{len(q)}c"
            tx.tag_add("hit", pos, end)
            first = first or pos
            start, n = end, n + 1
        if first:
            tx.see(first)
        self.note.configure(text=f"找到 {n} 處" if n else "找不到")
        return n

    def copy(self):
        try:
            self.win.root.clipboard_clear()
            self.win.root.clipboard_append(((self.info.get("info") or "") + "\n\n" + (self.info.get("text") or "")).strip())
            self.note.configure(text="已複製：可以貼給 Claude 看是什麼問題")
        except tk.TclError:
            pass

    def copy_for_claude(self):
        """收更新沒過時貼給 Claude 的一段：軟體、版本、原因、最後 40 行（v0.29.0）。"""
        from . import receivelog as RL
        hub, aid = self.win.hub, self.app["id"]
        fail = hub.receive_fail(aid) or {}
        it = hub.last_receive(aid) or {}
        text = RL.for_claude(self.app["name"], fail.get("version") or it.get("version") or "?", fail.get("why"),
                             (self.info.get("text") or "").splitlines())
        try:
            self.win.root.clipboard_clear()
            self.win.root.clipboard_append(text)
            self.note.configure(text=f"已複製 {text.count(chr(10)) - 1} 行：貼給 Claude 就好")
        except tk.TclError:
            pass
        return text

    def close(self):
        if self in self.win.log_dlgs:
            self.win.log_dlgs.remove(self)
        self.win.remember_dialog(self.geo_key, self.top)
        if getattr(self, "_live_job", None) is not None:
            try:
                self.top.after_cancel(self._live_job)
            except tk.TclError:
                pass
            self._live_job = None
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        self.find = None


class _Dialog:
    """小視窗的共同部分：標題、說明、可以捲動的內容、底下一排按鈕。
    v0.68.0 起先講一個重點（hero），細節收起來（fold）——使用者 2026-12-26「小視窗一起換，先講一個重點、細節收起來」。"""

    def __init__(self, win, title, size="640x520", attr=None):
        self.win, self.attr = win, attr
        self._hero, self.folds, self._fold_bodies = None, {}, []
        root, t, f = win.root, win.t, win.f
        self.t, self.f = t, f
        self.top = top = tk.Toplevel(root, bg=t["surface"])
        top.title(f"{win.hub.name}：{title}")
        top.transient(root)
        self.geo_key = attr or type(self).__name__
        geo = win.dialog_geometry(self.geo_key)     # 記住上次的大小和位置（v0.15.0）；第一次開在主視窗中間（v0.50.0）
        top.geometry(geo) if geo else center_on(win, top, size)
        top.minsize(380, 260)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: self.close())
        self.title_lbl = Para(top, text=title, font=f.h1, fg=t["text"], bg=t["surface"], anchor="w", justify="left", bd=0, padx=0, wraplength=560)
        self.title_lbl.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 2))
        self.sub = Para(top, text="", font=f.small, fg=t["muted"], bg=t["surface"], anchor="w", justify="left",
                            wraplength=560)
        self.sub.grid(row=1, column=0, sticky="ew", padx=18)
        # 說明跟著視窗寬度換行（v0.16.0：以前固定 560，視窗窄一點右邊就被切掉）
        top.bind("<Configure>", lambda e: e.widget is top and (self.sub.configure(wraplength=max(200, e.width - 40)),
                                                              self.title_lbl.configure(wraplength=max(200, e.width - 44))), add="+")
        # 自己的捲動區（不用 ScrollFrame：它的滾輪是 bind_all，會搶走主視窗的滾輪）
        box = tk.Frame(top, bg=t["surface"])
        box.grid(row=2, column=0, sticky="nsew", padx=(12, 4), pady=(8, 0))
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(box, highlightthickness=0, bd=0, bg=t["surface"])
        bar = ttk.Scrollbar(box, orient="vertical", command=self.canvas.yview, style="Hub.Vertical.TScrollbar")
        self.inner = tk.Frame(self.canvas, bg=t["surface"])
        self._win_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        self.inner.columnconfigure(0, weight=1)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfigure(self._win_id, width=e.width),
                                                   self.fit_rows(e.width)))
        self._fit_job = None
        top.bind("<MouseWheel>", lambda e: self._wheel(-1 if e.delta > 0 else 1))
        top.bind("<Button-4>", lambda e: self._wheel(-1))
        top.bind("<Button-5>", lambda e: self._wheel(1))
        self.foot = Flow(top, t["surface"])
        self.foot.grid(row=3, column=0, sticky="ew", padx=18, pady=12)

    def redo(self, fn, again):
        """fn 會把整個主視窗重建（換首頁、換顏色），小視窗會跟著被拆掉：記住大小、位置、捲到哪，做完用 again() 打開一樣的。"""
        geo, y = None, 0.0
        try:
            geo, y = self.top.geometry(), self.canvas.yview()[0]
        except tk.TclError:
            pass
        self.close()
        fn()
        new = again()
        if geo and parse_geometry(geo):
            new.top.geometry(geo)
        if y:
            new.top.update_idletasks()
            new.canvas.yview_moveto(y)
        return new

    # ---- 先講一個重點、細節收起來（v0.68.0）----
    def hero(self, number="", words="", tone="text"):
        """最上面：大大的數字＋一句話；沒有數字的就是一句大字。視窗叫什麼在標題列上，裡面不用再寫一次。"""
        t, f = self.t, self.f
        if self._hero is None:
            self.title_lbl.grid_remove()
            fr = self._hero = tk.Frame(self.top, bg=t["surface"])
            fr.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 2))
            fr.columnconfigure(1, weight=1)
            self.num = tk.Label(fr, font=f.big, bg=t["surface"], bd=0, padx=0, pady=0)
            self.num.wrap = False
            self.words = Para(fr, font=f.h1, fg=t["text"], bg=t["surface"], anchor="w", justify="left", bd=0, padx=0, pady=0, wraplength=400)
            self.words.grid(row=0, column=1, sticky="ew")
            fr.bind("<Configure>", lambda e: self._fit_hero(e.width))
        self.num.configure(text=str(number), fg=t[tone])
        self.words.configure(text=words, fg=t["text"] if str(number) else t[tone])
        if str(number):
            self.num.grid(row=0, column=0, sticky="w", padx=(0, px(self.win, 12)))
        else:
            self.num.grid_remove()
        self._fit_hero(self._hero.winfo_width())

    def _fit_hero(self, width):
        side = self.num.winfo_reqwidth() + px(self.win, 12) if self.num.cget("text") else 0
        if width > 1:
            self.words.configure(wraplength=max(120, width - side - 8))

    def fold(self, row, text, key):
        """收起來的細節：點整列（或 Tab 過來按 Enter、空白鍵）打開，再點收起；重新整理後維持原樣。
        佔 row 和 row+1 兩列，回傳裡面的框（row_frame(i, host=框) 往裡面放）。"""
        t, f, win = self.t, self.f, self.win
        head = tk.Frame(self.inner, bg=t["surface"], cursor="hand2", takefocus=1, highlightthickness=2, highlightbackground=t["surface"],
                        highlightcolor=t["accent"], padx=6, pady=7)
        head.grid(row=row, column=0, sticky="ew", padx=4, pady=(8, 0))
        head.columnconfigure(1, weight=1)
        arrow = tk.Label(head, bg=t["surface"], bd=0)
        arrow.wrap = False
        arrow.grid(row=0, column=0, padx=(2, px(win, 8)))
        lbl = Para(head, text=text, font=f.bold, fg=t["sub"], bg=t["surface"], anchor="w", justify="left", wraplength=400)
        lbl.grid(row=0, column=1, sticky="ew")
        body = tk.Frame(self.inner, bg=t["surface"])
        body.columnconfigure(0, weight=1)
        self._fold_bodies.append(body)

        def show(opened):
            self.folds[key] = bool(opened)
            img = painter(win).icon("up" if opened else "down", px(win, 16), t["sub"], t["surface"])
            arrow.configure(image=img)
            arrow.image = img
            if opened:
                body.grid(row=row + 1, column=0, sticky="ew")
                self._queue_fit()
            else:
                body.grid_remove()

        def flip(_e=None):
            show(not self.folds.get(key))
            return "break"
        for w in (head, arrow, lbl):
            w.bind("<ButtonRelease-1>", flip)
        for seq in ("<Return>", "<space>"):
            head.bind(seq, flip)
        body.flip, body.head = flip, head
        show(self.folds.get(key, False))
        return body

    def _queue_fit(self):
        if self._fit_job is None:
            self._fit_job = self.top.after_idle(self.fit_rows)

    def _wheel(self, step):
        try:
            if self.canvas.yview() != (0.0, 1.0):
                self.canvas.yview_scroll(step * 3, "units")
        except tk.TclError:
            pass
        return "break"

    def clear(self):
        self._fold_bodies = []
        for w in self.inner.winfo_children():
            w.destroy()

    def fit_rows(self, width=None):
        """每一列中間那一欄的字照真的寬度換行（v0.50.0）：以前寫死 380、480，視窗窄一點右邊就被切掉、寬了又空一大塊。"""
        self._fit_job = None
        try:
            width = width or self.canvas.winfo_width()
            if width <= 1:
                return
            for fr in [w for host in (self.inner, *self._fold_bodies) for w in host.winfo_children()]:
                pad = int(str(fr.cget("padx"))) if fr.winfo_class() == "Frame" else 0
                side, texts = 0, []
                for w in fr.winfo_children():
                    if w.winfo_manager() != "grid":
                        continue
                    info = w.grid_info()
                    if int(info["column"]) == 1:
                        if isinstance(w, Para) and w.cget("text"):
                            texts.append(w)
                    else:
                        gap = info.get("padx", 0)
                        side = max(side, 0) + (0 if int(info["row"]) else
                                               w.winfo_reqwidth() + (sum(gap) if isinstance(gap, tuple) else 2 * int(gap)))
                for w in texts:
                    w.configure(wraplength=max(140, width - 8 - 2 * pad - side - 10), justify="left")
        except (tk.TclError, ValueError):
            pass

    def row_frame(self, r, bg=None, host=None):
        host = host or self.inner
        if bg and bg != self.t["surface"]:
            fr = RoundFrame(host, self.win, r=14, fill=bg, padx=px(self.win, 16), pady=px(self.win, 12))
        else:
            fr = tk.Frame(host, bg=self.t["surface"], padx=10, pady=8)
        fr.grid(row=r, column=0, sticky="ew", padx=4, pady=4)
        fr.columnconfigure(1, weight=1)
        self._queue_fit()
        return fr

    def app_icon(self, fr, app, column=0, size=30):
        """列的最前面放軟體的圖示（v0.50.0）：找東西時認圖比認字快。"""
        icon = self.win.img.fit(icon_of(app), px(self.win, size))
        if icon is None:
            w = letter_icon(fr, app["name"], app.get("color") or self.t["accent"], px(self.win, size), fr.cget("bg"))
        else:
            w = tk.Label(fr, image=icon, bg=fr.cget("bg"), bd=0)
        w.wrap = False
        w.grid(row=0, column=column, rowspan=2, padx=(0, px(self.win, 12)), sticky="n", pady=2)
        return w

    def close(self):
        if self.attr and getattr(self.win, self.attr, None) is self:
            setattr(self.win, self.attr, None)
        self.win.remember_dialog(self.geo_key, self.top)
        try:
            if self._fit_job is not None:
                self.top.after_cancel(self._fit_job)
                self._fit_job = None
            self.top.destroy()
        except tk.TclError:
            pass


class SettingsDialog(_Dialog):
    """設定（v0.15.0）：「⋯」裡打勾的項目用左右滑的開關，一眼看出開或關；點整列都可以切。"""

    def __init__(self, win):
        super().__init__(win, "設定", "560x520", attr="settings_dlg")
        self.sub.configure(text="和「⋯」裡的是同一批設定；只存在這台電腦。")
        self.switches = {}
        self.tab = ""                                        # v0.35.0：分頁（全部／更新／收更新／外觀／背景／AI）
        self.tabs = Flow(self.top, self.t["surface"])
        self.tabs.grid(row=1, column=0, sticky="ew", padx=18, pady=(4, 0))
        self.sub.grid_remove()
        self.query = tk.StringVar(self.top)                  # v0.34.0：找設定（打幾個字，只留有那幾個字的項目）
        box = RoundFrame(self.foot, win, r=9, fill=self.t["surface2"], border=self.t["border"])
        mag = painter(win).icon("search", px(win, 15), self.t["muted"], self.t["surface2"])
        ml = Para(box, text="", image=mag, bg=self.t["surface2"])
        ml.image = mag
        ml.grid(row=0, column=0, padx=(px(win, 10), 4))
        self.find_entry = tk.Entry(box, textvariable=self.query, font=self.f.body, bd=0, bg=self.t["surface2"],
                                   fg=self.t["text"], insertbackground=self.t["text"], highlightthickness=0, width=12)
        self.find_entry.grid(row=0, column=1, ipady=px(win, 5), padx=(0, 8), pady=1)
        self.foot.add(box)
        self.query.trace_add("write", lambda *a: self.apply_query())
        self.reset_btn = self.foot.add(Btn(self.foot, win, "還原預設", command=self.reset_defaults))
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self.show()

    def _view(self, mode):
        """換首頁的排法：封面牆和卡片之間換會重建主視窗，這個視窗開回原本那一頁。"""
        win, tab, words = self.win, self.tab, self.query.get()
        if win.view_mode() == mode:
            return

        def again():
            new = win.open_settings()
            new.tab = tab
            new.query.set(words)
            new.show()
            return new
        self.redo(lambda: win.set_view_mode(mode), again)

    # 開關的預設值（v0.32.0）。沒列在這裡的（開機啟動、AI 跟著開、共用外觀）跟電腦或你的選擇有關，不標「已改」。
    DEFAULTS = {"autostart_delay": True, "quick_check": True, "auto_update": False, "receive_bg": True,
                "reduce_motion": False, "shelf_updates": True, "shelf_recent": True}

    def changed_rows(self, rows=None):
        rows = rows if rows is not None else self.win.switch_rows()
        return [key for key, _t, _d, on, _fn in rows if key in self.DEFAULTS and bool(on) != self.DEFAULTS[key]]

    def reset_defaults(self):
        """把改過的開關切回預設值（每個開關的函式本來就是「切換」，所以各叫一次）。"""
        rows = self.win.switch_rows()
        todo = self.changed_rows(rows)
        for key, _t, _d, on, fn in rows:
            if key in todo:
                fn(not on)
        self.show()
        return todo

    def show(self):
        win, t, f = self.win, self.t, self.f
        self.clear()
        self.switches = {}
        rows = win.switch_rows()
        changed = self.changed_rows(rows)
        if self.reset_btn is not None:                 # v0.32.0：改過的標出來、可以一次還原
            self.reset_btn.configure(text=f"還原預設（{len(changed)} 項）" if changed else "都是預設值")
            self.reset_btn.off("沒有改過的開關") if not changed else self.reset_btn.state(["!disabled"])
        for i, (key, title, desc, on, fn) in enumerate(rows):
            if key in changed:
                title += "　・已改"
            fr = self.row_frame(i, t["surface2"])
            sw = Switch(fr, win, on, command=fn, bg=t["surface2"])
            sw.grid(row=0, column=2, rowspan=2, sticky="e", padx=(10, 0))
            self.switches[key] = sw
            a = Para(fr, text=title, font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w", justify="left",
                         wraplength=int(380 * win.ui_scale()))
            a.grid(row=0, column=1, sticky="w")
            parts = [a, fr]
            if desc:
                b = Para(fr, text=desc, font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w",
                             justify="left", wraplength=int(380 * win.ui_scale()))
                b.grid(row=1, column=1, sticky="w")
                parts.append(b)
            for w in parts:
                w.bind("<ButtonRelease-1>", lambda e, sw=sw: sw.toggle())
        r = len(rows)
        fr = self.row_frame(r, t["surface2"])
        Para(fr, text="自動檢查更新", font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
            row=0, column=1, sticky="w")
        fl = Flow(fr, t["surface2"])
        fl.grid(row=1, column=1, sticky="ew", pady=(6, 0))
        for k, _text in win.CHECK_CHOICES:
            fl.add(Btn(fl, win, win.check_label(k), kind="chip_on" if win.check_every() == k else "chip",
                       command=lambda k=k: (win.set_check_every(k), self.show())))
        fl.add(Btn(fl, win, "改時間…", kind="chip", command=lambda: (win.ask_check_time(), self.show())))
        fr = self.row_frame(r + 2, t["surface2"])
        Para(fr, text="更新後留幾版備份（還原用）", font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
            row=0, column=1, sticky="w")
        self.backup_lbl = Para(fr, text=win.backup_text(), font=f.small, fg=t["muted"], bg=t["surface2"],
                                   anchor="w", justify="left", wraplength=int(440 * win.ui_scale()))
        self.backup_lbl.grid(row=1, column=1, sticky="w")
        fl = Flow(fr, t["surface2"])
        fl.grid(row=2, column=1, sticky="ew", pady=(6, 0))
        for n in (1, 2, 3):
            fl.add(Btn(fl, win, f"{n} 版", kind="chip_on" if win.hub.inst.keep_count() == n else "chip",
                       command=lambda n=n: (win.set_rollback_keep(n), self.show())))
        fr = self.row_frame(r + 1, t["surface2"])
        Para(fr, text="首頁的排法", font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
            row=0, column=1, sticky="w")
        fl = Flow(fr, t["surface2"])
        fl.grid(row=1, column=1, sticky="ew", pady=(6, 0))
        for k, text in win.VIEW_MODES:
            fl.add(Btn(fl, win, text, kind="chip_on" if win.view_mode() == k else "chip", command=lambda k=k: self._view(k)))
        fl.add(Btn(fl, win, "看預覽…", kind="chip", command=win.on_looks))
        fr = self.row_frame(r + 3, t["surface2"])
        Para(fr, text="設定同步資料夾（換電腦也一樣）", font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
            row=0, column=1, sticky="w")
        self.sync_lbl = Para(fr, text=win.sync_text(), font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w",
                                 justify="left", wraplength=int(440 * win.ui_scale()))
        self.sync_lbl.grid(row=1, column=1, sticky="w")
        fl = Flow(fr, t["surface2"])
        fl.grid(row=2, column=1, sticky="ew", pady=(6, 0))
        fl.add(Btn(fl, win, "選資料夾…", kind="chip", command=lambda: (win.choose_sync_dir(), self.show())))
        if win.hub.ui_get("sync_dir"):
            fl.add(Btn(fl, win, "現在存一次", kind="chip", command=lambda: (win.sync_now(), self.show())))
            fl.add(Btn(fl, win, "不同步", kind="chip", command=lambda: (win.set_sync_dir(""), self.show())))
        self.apply_query()

    # 分頁：看每一列的字裡有沒有這些詞（新加的設定寫了這些詞就會自己歸到對的分頁；都沒有的只在「全部」）
    TABS = (("", "全部", ()), ("update", "更新", ("新版", "自動更新", "檢查更新", "備份")),
            ("receive", "收更新", ("收更新",)), ("look", "外觀", ("外觀", "動畫", "排法", "上面顯示")),
            ("bg", "背景執行", ("開機", "背景開", "同步資料夾")), ("ai", "AI", ("AI",)))

    def set_tab(self, key):
        self.tab = key if key in [k for k, _l, _w in self.TABS] else ""
        self.draw_tabs()
        return self.apply_query()

    def draw_tabs(self):
        self.tabs.clear()
        for key, label, _words in self.TABS:
            if key == "receive" and not self.win.hub.owner_mode:       # 只有收更新的人用得到（v0.52.0）
                continue
            self.tabs.add(Btn(self.tabs, self.win, label, kind="chip_on" if self.tab == key else "chip",
                              command=lambda k=key: self.set_tab(k)))

    def apply_query(self):
        """只留這個分頁、而且有那幾個字的項目（看每一列裡所有的字）。有打字時不管分頁，全部找。回傳顯示了幾列。"""
        q = self.query.get().strip().lower() if getattr(self, "query", None) is not None else ""
        words = () if q else next((w for k, _l, w in self.TABS if k == getattr(self, "tab", "")), ())
        if not self.tabs.winfo_children():
            self.draw_tabs()
        shown = 0
        for fr in self.inner.winfo_children():
            raw = " ".join(_all_text(fr))
            text = raw.lower()
            if (not q or q in text) and (not words or any(w in raw for w in words)):
                fr.grid()
                shown += 1
            else:
                fr.grid_remove()
        return shown


class LooksDialog(_Dialog):
    """換樣子（v0.67.0；v0.52.0 叫「外觀」）：上面選首頁長什麼樣子（封面牆、卡片、精簡、列表），下面選顏色，都有縮小的圖。
    點了馬上換，這個視窗留著可以再換。再下面是跟樣子有關的其他選項。"""

    def __init__(self, win):
        super().__init__(win, "換樣子", "664x720", attr="looks_dlg")
        self.sub.configure(text="點了馬上換，不喜歡再點別的；軟體和設定都不會變。")
        self.tiles, self.homes = {}, {}
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self.show()

    def _head(self, r, text):
        Para(self.inner, text=text, font=self.f.h3, fg=self.t["text"], bg=self.t["surface"], anchor="w").grid(
            row=r, column=0, sticky="ew", padx=6, pady=(px(self.win, 4 if r == 0 else 14), px(self.win, 4)))

    def show(self):
        win, t, f, hub = self.win, self.t, self.f, self.win.hub
        wall = win.home == "wall"
        self.clear()
        self.tiles, self.homes = {}, {}
        self._head(0, "首頁")
        fl = Flow(self.inner, t["surface"], hgap=px(win, 12), vgap=px(win, 12))
        fl.grid(row=1, column=0, sticky="ew", padx=6, pady=(2, 4))
        for key, name in win.VIEW_MODES:
            self.homes[key] = fl.add(home_tile(fl, win, key, name.split(" ", 1)[1], self.pick_home))
        self._head(2, "顏色")
        fl = Flow(self.inner, t["surface"], hgap=px(win, 12), vgap=px(win, 12))
        fl.grid(row=3, column=0, sticky="ew", padx=6, pady=(2, 8))
        for key, name in [("auto", "跟著 Windows")] + THEME_ORDER:
            self.tiles[key] = fl.add(look_tile(fl, win, key, name, self.pick))
        fr = self.row_frame(4, t["surface2"])
        if wall:
            self._text(fr, "想放自己的圖片", "在封面上按右鍵（或封面右上角的「⋯」）→「換封面圖片」。PNG、GIF 都可以，圖只存在這台電腦。")
        else:
            self._text(fr, "標題列的圖片", "可以放自己的圖（PNG、GIF，會動的也可以）。卡片的圖在卡片的「更多」裡換。")
            b = Flow(fr, t["surface2"])
            b.grid(row=2, column=1, sticky="ew", pady=(6, 0))
            b.add(Btn(b, win, "選圖片…", command=lambda: self._then(win.on_choose_header), kind="chip"))
            if hub.ui_get("header_pic"):
                b.add(Btn(b, win, "拿掉圖片", command=lambda: self._then(lambda: win.set_header_picture(None)), kind="chip"))
        rows = [] if wall else [
            ("shelf_updates", "首頁上面顯示「有新版」的軟體", "", bool(hub.ui_get("shelf_updates", True)),
             lambda on: win.toggle_shelf("shelf_updates")),
            ("shelf_recent", "首頁上面顯示「最近開過」的軟體", "", bool(hub.ui_get("shelf_recent", True)),
             lambda on: win.toggle_shelf("shelf_recent"))]
        rows += [("share_look", "其他軟體也跟著換深色／淺色", "Magic Tool、LowTempAnalysis 下次打開時一起換。", hub.share_look_on(),
                  lambda on: self._then(win.toggle_share_look))]
        self.switches = {}
        for i, (key, title, desc, on, fn) in enumerate(rows):
            fr = self.row_frame(5 + i, t["surface2"])
            sw = self.switches[key] = Switch(fr, win, on, command=fn, bg=t["surface2"])
            sw.grid(row=0, column=2, rowspan=2, sticky="e", padx=(10, 0))
            for w in self._text(fr, title, desc) + [fr]:
                w.bind("<ButtonRelease-1>", lambda e, sw=sw: sw.toggle())
        if hub.share_look_on():
            fr = self.row_frame(8, t["surface2"])
            self._text(fr, "其他軟體的字大小", "")
            b = Flow(fr, t["surface2"])
            b.grid(row=2, column=1, sticky="ew", pady=(6, 0))
            for val, name in hub.FONT_CHOICES:
                b.add(Btn(b, win, name, kind="chip_on" if abs(hub.share_font() - val) < 0.001 else "chip",
                          command=lambda v=val: self._then(lambda: win.set_share_font(v))))

    def _text(self, fr, title, desc):
        bg = fr.cget("bg")
        out = [Para(fr, text=title, font=self.f.bold, fg=self.t["text"], bg=bg, anchor="w", justify="left")]
        if desc:
            out.append(Para(fr, text=desc, font=self.f.small, fg=self.t["muted"], bg=bg, anchor="w", justify="left"))
        for i, w in enumerate(out):
            w.grid(row=i, column=1, sticky="w")
        return out

    def _then(self, fn):
        """做完重畫這個視窗；動作把整個主視窗重畫了（換圖片）的話，這個視窗已經不在，就再開一次。"""
        fn()
        try:
            if self.top.winfo_exists():
                self.show()
                return
        except tk.TclError:
            pass
        self.win.on_looks()

    def pick(self, key):
        if self.win.theme_pref != key:
            self.redo(lambda: self.win.set_theme(key), self.win.on_looks)

    def pick_home(self, key):
        if self.win.view_mode() != key:
            self.redo(lambda: self.win.set_view_mode(key), self.win.on_looks)


class WelcomeDialog(_Dialog):
    """第一次用 Yeep Hub（v0.35.0；v0.52.0 改成給沒有技術背景的人看）：先問「主要用在哪」，只列那一類的軟體，
    按「安裝」就裝到平常的位置；再來要不要自動更新、要不要跟著開機、選外觀（有預覽圖）。
    每一顆都是畫面上本來就有的動作（安裝＝卡片的「安裝」，開關＝設定裡那幾個，外觀＝「外觀」視窗），這裡只是擺在一起。"""

    USES = (("life", "生活", "記帳、待辦、存照片和影片"), ("lab", "實驗室", "量測、分析、樣品紀錄"), ("", "都會用到", "全部列出來"))

    def __init__(self, win):
        super().__init__(win, "歡迎！三分鐘就能開始用", "620x640", attr="welcome_dlg")
        self.sub.configure(text="Yeep Hub 把這些軟體放在同一個地方：從這裡打開，有新版也從這裡更新。下面選好就可以開始，之後都能改。")
        self.start_btn = self.foot.add(Btn(self.foot, win, "開始使用", command=self.done, kind="primary"))
        self.show_all = False
        self.show()

    def apps(self):
        """可以從 Yeep Hub 裝的軟體：[(card, 裝了嗎)]。Yeep Hub 自己、只有網站的不列。"""
        out = []
        for card in self.win.cards.values():
            v = card.v or {}
            if card.app.get("role") == "hub" or v.get("website_only") or v.get("local") or v.get("dev_folder"):
                continue
            out.append((card, bool(v.get("is_installed"))))
        return out

    def _head(self, r, n, words):
        win, t, f = self.win, self.t, self.f
        hd = tk.Frame(self.inner, bg=t["surface"])
        hd.grid(row=r, column=0, sticky="ew", padx=6, pady=(px(win, 14), 4))
        Pill(hd, win, str(n), t["on_accent"], t["accent"], font=f.bold, padx=8, pady=3).grid(row=0, column=0, padx=(0, 8))
        Para(hd, text=words, font=f.h3, fg=t["text"], bg=t["surface"], anchor="w").grid(row=0, column=1, sticky="w")

    def show(self):
        win, t, f, hub = self.win, self.t, self.f, self.win.hub
        self.clear()
        self.switches, self.install_btns, self.use_btns = {}, {}, {}
        use = hub.ui_get("use_for")                      # None＝還沒選
        self._head(0, 1, "你主要會用在哪？")
        fl = Flow(self.inner, t["surface"], hgap=px(win, 10), vgap=px(win, 10))
        fl.grid(row=1, column=0, sticky="ew", padx=6, pady=(2, 2))
        for key, name, desc in self.USES:
            self.use_btns[key] = fl.add(self._use_tile(fl, key, name, desc, use == key))
        r = 2
        self._head(r, 2, "挑幾個來裝" if use is not None else "挑幾個來裝（上面先選，這裡就只列用得到的）")
        r += 1
        rest = 0
        for card, installed in self.apps():
            if use and card.app.get("group") != use and not self.show_all:
                rest += 1
                continue
            fr = self.row_frame(r, t["surface2"])
            self.app_icon(fr, card.app)
            Para(fr, text=card.app["name"], font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
                row=0, column=1, sticky="w")
            Para(fr, text=localapps.one_line(card.app), font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w",
                     justify="left", wraplength=int(340 * win.ui_scale())).grid(row=1, column=1, sticky="w")
            if installed:
                Para(fr, text="✓ 裝好了", font=f.bold, fg=t["good"], bg=t["surface2"]).grid(
                    row=0, column=2, rowspan=2, sticky="e")
            else:
                b = Btn(fr, win, "安裝中…" if card.busy else "安裝", kind="soft", command=lambda c=card: self.install(c))
                b.grid(row=0, column=2, rowspan=2, sticky="e")
                if card.busy:
                    b.off("正在安裝，進度在主視窗的卡片上")
                self.install_btns[card.app["id"]] = b
            r += 1
        if rest:
            fr = tk.Frame(self.inner, bg=t["surface"], padx=6)
            fr.grid(row=r, column=0, sticky="w")
            Btn(fr, win, f"▾ 看其他 {rest} 個", kind="ghost", command=self.more).grid(row=0, column=0)
            r += 1
        rows = {k: (title, desc, on, fn) for k, title, desc, on, fn in win.switch_rows()}
        for n, key, title in ((3, "auto_update", "有新版時自動更新"), (4, "autostart", "開機後在背景待命，有新版才通知得到你")):
            if key not in rows:
                continue
            self._head(r, n, title)
            _t, desc, on, fn = rows[key]
            fr = self.row_frame(r + 1, t["surface2"])
            tx = Para(fr, text=desc or _t, font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w", justify="left",
                     wraplength=int(400 * win.ui_scale()))
            tx.grid(row=0, column=1, sticky="w")
            sw = Switch(fr, win, on, command=fn, bg=t["surface2"])
            sw.grid(row=0, column=2, sticky="e", padx=(10, 0))
            for w in (fr, tx):
                w.bind("<ButtonRelease-1>", lambda e, sw=sw: sw.toggle())
            self.switches[key] = sw
            r += 2
        self._head(r, 5, "選一個喜歡的樣子")                       # v0.37.0：和「外觀」同一個動作
        fl = Flow(self.inner, t["surface"], hgap=px(win, 10), vgap=px(win, 10))
        fl.grid(row=r + 1, column=0, sticky="ew", padx=6, pady=(2, 8))
        self.theme_btns = {}
        for key, name in [("auto", "跟著 Windows")] + list(THEME_ORDER):
            self.theme_btns[key] = fl.add(look_tile(fl, win, key, name, self.pick_theme))
        return r + 2

    def _use_tile(self, master, key, name, desc, on):
        win, t = self.win, self.t
        fr = RoundFrame(master, win, r=12, fill=t["info_bg"] if on else t["surface2"], border=t["accent"] if on else t["border"],
                        padx=px(win, 14), pady=px(win, 10), cursor="hand2", takefocus=1)
        for i, (text, font, fg) in enumerate(((("✓ " if on else "") + name, self.f.h3, t["accent"] if on else t["text"]),
                                              (desc, self.f.small, t["muted"]))):
            lb = tk.Label(fr, text=text, font=font, fg=fg, bg=fr.cget("bg"), anchor="w", bd=0, cursor="hand2")
            lb.wrap = False
            lb.grid(row=i, column=0, sticky="w")
        press_all(fr, lambda k=key: self.pick_use(k))
        return fr

    def pick_use(self, key):
        """主要用在哪：那一類的軟體排前面，另一類先收起來（點標題就展開）。隨時可以再改。"""
        win, hub = self.win, self.win.hub
        hub.ui_set("use_for", key)
        ids = [g["id"] for g in hub.cfg.get("hub", {}).get("groups", [])]
        hub.ui_set("groups_closed", [g for g in ids if key and g in ("lab", "life") and g != key])
        self.show_all = False
        win.layout()
        self.show()

    def more(self):
        self.show_all = True
        self.show()

    def install(self, card):
        card.on_install_default()
        self.refresh_installed()

    def refresh_installed(self):
        """裝好了、開始裝：重畫這個視窗，捲動的位置不動。"""
        try:
            y = self.canvas.yview()[0]
            self.show()
            self.top.update_idletasks()
            self.canvas.yview_moveto(y)
        except tk.TclError:
            pass

    def pick_theme(self, key):
        """換外觀會整個重畫主視窗（卡片是新的），所以這個視窗關掉再開一次，捲到剛才的位置。"""
        win = self.win
        y, geo = self.canvas.yview()[0], self.top.geometry()
        super().close()
        win.set_theme(key)
        new = win.open_welcome()
        if parse_geometry(geo):
            new.top.geometry(geo)
        new.top.update_idletasks()
        new.canvas.yview_moveto(y)
        return new

    def done(self):
        self.win.hub.ui_set("welcomed", True)
        self.close()

    def close(self):
        self.win.hub.ui_set("welcomed", True)                # 關掉也算看過：不會每次打開都跳
        super().close()


def _all_text(w):
    out = []
    try:
        t = w.cget("text")
        if t:
            out.append(str(t))
    except tk.TclError:
        pass
    for c in w.winfo_children():
        out += _all_text(c)
    return out


class RollbackDialog(_Dialog):
    """還原到哪一版（v0.16.0）：留著的備份一版一列，越下面越舊；選一版 → 照舊再問一次、請你先關掉軟體。"""

    def __init__(self, win, card, backs):
        super().__init__(win, f"{card.app['name']}：還原到哪一版", "560x420", attr="rollback_dlg")
        t, f = self.t, self.f
        self.card, self.btns = card, []
        now = card.v.get("installed")
        self.sub.configure(text=(f"現在是 v{now}。" if now else "") + "越下面越舊；還原到兩版前會先回到上一版、再回到更早那一版。"
                                "還原後就不能再「往前」回到新的版本，要的話再按一次更新。")
        for i, b in enumerate(backs):
            fr = self.row_frame(i, t["surface2"])
            when = time.strftime("%m/%d %H:%M", time.localtime(b["at"])) if b.get("at") else ""
            title = ("上一版" if i == 0 else f"{i + 1} 版前") + (f"　v{b['version']}" if b.get("version") else "")
            Para(fr, text=title, font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
                row=0, column=1, sticky="w")
            Para(fr, text=f"{when} 更新前留下的備份\n{estimate.fmt_bytes(b.get('bytes', 0))}", font=f.small,
                     fg=t["muted"], bg=t["surface2"], anchor="w", justify="left",
                     wraplength=int(260 * win.ui_scale())).grid(row=1, column=1, sticky="w")
            btn = Btn(fr, win, "還原到這一版", kind="danger" if i else "secondary",
                      command=lambda s=i + 1: self.pick(s))
            btn.grid(row=0, column=2, rowspan=2, sticky="e", padx=(8, 0))
            self.btns.append(btn)
        self.foot.add(Btn(self.foot, win, "留幾版…", command=lambda: (self.close(), win.open_settings())))
        self.foot.add(Btn(self.foot, win, "取消", kind="ghost", command=self.close))

    def pick(self, steps, ask=None):
        self.close()
        return self.win.start_rollback(self.card, steps=steps, ask=ask)


class ReceiveBatchDialog(_Dialog):
    """一個一個收（v0.9.0）：列出待收的版本，可以收的預設勾好；最上面跟著勾選說「幾個要收、大約多久」（v0.68.0）。
    按一次「開始」就照順序收，中間不再一個一個問（有一個沒發佈就停）。收不了的（雲端沒過、pending 分岔）列出來但不能勾。"""

    def __init__(self, win):
        super().__init__(win, "收更新", "640x560", attr="receive_dlg")
        t, f = self.t, self.f
        self.vars, self.one_btns = {}, {}
        cards = win.receive_cards()
        self.sub.configure(text="勾好按「開始」，照順序一個一個收；有一個沒發佈就停下來，跑完跳總結。這段時間可以照常用電腦。" if cards else "")
        for r, card in enumerate(cards):
            v, pend = card.v, card.v.get("pending") or {}
            ok = bool(v.get("can_receive"))
            fr = self.row_frame(r, t["surface2"])
            var = tk.BooleanVar(self.top, value=ok and not v.get("rules_only"))       # 只改規則的先不勾（v0.55.0）
            self.vars[card.app["id"]] = var
            pick = tk.Frame(fr, bg=t["surface2"])
            pick.grid(row=0, column=0, rowspan=3, sticky="n")
            cb = Check(pick, win, "", var, command=self.update_total)
            cb.grid(row=0, column=0, rowspan=2, padx=(0, 10))
            self.app_icon(pick, card.app, column=1)
            if not ok:
                cb.configure(state="disabled")
            Para(fr, text=f"{card.app['name']}  v{pend.get('version')}", font=f.h3, fg=t["text"], bg=t["surface2"], anchor="w").grid(
                row=0, column=1, sticky="w")
            said = sources.pending_line(pend)                      # 這版多了什麼，一句話（v0.68.0；以前只有時間和雲端結果）
            if ok and said:
                Para(fr, text=said, font=f.body, fg=t["text"], bg=t["surface2"], anchor="w", justify="left", wraplength=380).grid(row=1, column=1, sticky="w")
            Para(fr, text=self.small_print(card, ok), font=f.small if ok else f.body, fg=t["muted"] if ok else t["bad"], bg=t["surface2"], anchor="w",
                 justify="left", wraplength=380).grid(row=2, column=1, sticky="w", pady=(2, 0))
            for w in (fr,) + tuple(fr.winfo_children()):          # 點整列都可以勾（使用者的固定規則）
                if w is not cb and w is not pick and ok:
                    w.bind("<Button-1>", lambda e, var=var: (var.set(not var.get()), self.update_total()))
            # 收更新的地方（v0.15.0）：每一列也可以只收這一個、看上次沒發佈的紀錄
            side = tk.Frame(fr, bg=t["surface2"])
            side.grid(row=0, column=2, rowspan=3, sticky="ne", padx=(8, 0))
            one = Btn(side, win, "只收這個", kind="soft", color=t["owner"], command=lambda c=card: self.only(c))
            one.grid(row=0, column=0, sticky="e")
            if card.busy:
                one.off("正在忙：等這個動作做完")
            elif not ok:
                one.off(card.receive_reason(v))
            self.one_btns[card.app["id"]] = one
            if v.get("receive_fail"):
                Btn(side, win, "看紀錄", command=card.on_receive_log).grid(row=1, column=0, sticky="e", pady=(4, 0))
        self.start_btn = Btn(self.foot, win, "開始", kind="owner", command=self.start)
        self.foot.add(self.start_btn)
        self.foot.add(Btn(self.foot, win, "收更新前檢查", command=lambda: (self.close(), win.open_receive_check())))
        at = win.receive_remind_at()
        self.foot.add(Btn(self.foot, win, f"取消 {time.strftime('%H:%M', time.localtime(at))} 的提醒" if at
                          else "排時間提醒…", command=(lambda: (win.set_receive_remind(None), self.close())) if at
                          else self.schedule))
        self.foot.add(Btn(self.foot, win, "取消", kind="ghost", command=self.close))
        self.update_total()

    def small_print(self, card, ok):
        """每一列最下面的小字：多久、等了多久、會不會開視窗；收不了的寫原因。"""
        v, pend = card.v, card.v.get("pending") or {}
        if not ok:
            return f"現在收不了：{v.get('receive_note') or '雲端測試沒有通過'}"
        lo, hi, _basis = v.get("receive_time") or (None, None, "")
        bg_ok, bg_why = self.win.hub.receive_in_background(card.app["id"])
        bits = [estimate.fmt_range(lo, hi) if lo else "時間還不知道", _waited(v.get("pending_since")),
                "在背景收，不開視窗" if bg_ok else "會開視窗：" + bg_why if bg_why and sys.platform.startswith("win") else ""]
        # 中文沒有空格，Tk 只會在空格斷行：雲端狀態另外一行，才不會斷在「11 / 分鐘」中間
        cloud = pend.get("ci_text") or ""
        lines = ["　".join(x for x in bits if x), "雲端：" + cloud if cloud and "雲端" not in cloud else cloud, sources.QUIET_TEXT if v.get("rules_only") else "", v.get("receive_note") or ""]
        return "\n".join(x for x in lines if x)

    def schedule(self, answer=None):
        """排時間提醒（v0.16.0）：到時間只提醒你、等你按開始，不會自己收、不會自己發佈。"""
        at = self.win.ask_receive_remind(answer=answer)
        if at:
            self.close()
        return at

    def only(self, card):
        """只收這一個：和卡片上的「收更新」同一個按鈕（一樣先問你）。"""
        self.close()
        return card.on_receive()

    def chosen(self):
        return [aid for aid, var in self.vars.items() if var.get() and self.win.cards[aid].v.get("can_receive")]

    def update_total(self):
        ids = self.chosen()
        lo = hi = 0
        known = True
        for aid in ids:
            a, b, _ = self.win.cards[aid].v.get("receive_time") or (None, None, "")
            if a is None:
                known = False
            else:
                lo, hi = lo + a, hi + (b or a)
        when = "，" + estimate.fmt_range(lo, hi) if ids and known else ""
        if ids:
            self.hero(len(ids), "個要收" + when)
        else:
            self.hero("", "先勾要收的" if self.vars else "沒有等你收的新版", tone="text" if self.vars else "good")
        self.start_btn.state(["!disabled"] if ids else ["disabled"])
        self.start_btn.reason = "" if ids else "先勾要收的軟體"
        return ids

    def start(self, probe=None):
        ids = self.chosen()
        self.close()
        return self.win.start_batch(ids, probe=probe)


class BusyPcDialog(_Dialog):
    """按了收更新，但這台電腦正在跑別的測試（v0.57.0）：等它跑完再提醒，或現在就收。"""

    def __init__(self, win, names, go, wait):
        super().__init__(win, "這台電腦正在跑別的測試", "560x190", attr="busy_dlg")
        self.top.minsize(380, 170)             # 只有兩行字，沒有清單
        self.canvas.master.grid_remove()
        self.on_leave = None
        self.sub.configure(text=f"例如 Tallomi 的自動測試。兩邊一起跑都會變慢，{names} 也可能只因為電腦太忙而沒收成。\n"
                                "建議等它跑完：Yeep Hub 會看著，跑完提醒你（不會自己收）。")

        def pick(what, leave=True):
            if not leave:
                self.on_leave = None
            self.close()
            what()
        self.wait_btn = self.foot.add(Btn(self.foot, win, "等它跑完再提醒我", kind="primary", command=lambda: pick(wait)))
        self.now_btn = self.foot.add(Btn(self.foot, win, "現在就收", command=lambda: pick(go, leave=False)))
        self.foot.add(Btn(self.foot, win, "取消", kind="ghost", command=self.close))

    def close(self):
        leave, self.on_leave = self.on_leave, None
        super().close()
        if leave:
            leave()


class ReceiveCheckDialog(_Dialog):
    """收更新前檢查（v0.9.1）：每個軟體現在收不收得了——GitHub（版本、雲端測試、pending 接在 main 後面、pending 上有收更新 bat）
    ＋ 這台電腦（卡片上有沒有收更新按鈕、缺什麼、另一邊是不是正在收）。在背景查，不卡畫面；只讀，不改任何東西。"""

    TONE = {"ready": "good", "wait": "warn", "none": "muted", "bad": "bad", "offline": "warn", "unknown": "warn"}
    MARK = {"ready": "✓ 可以收", "wait": "… 等雲端", "none": "－ 不用收", "bad": "✗ 不能收", "offline": "？ 沒網路", "unknown": "？ 查不到"}

    def __init__(self, win, run=True):
        super().__init__(win, "收更新前檢查", "620x480", attr="check_dlg")
        self.sub.configure(text="和 Claude 在雲端跑的檢查同一套判斷，另外看這台電腦：有沒有收更新、另一邊是不是正在收。只讀，不改任何東西。")
        self.rows = []
        self.again_btn = Btn(self.foot, win, "重新檢查", command=self.run)
        self.foot.add(self.again_btn)
        self.batch_btn = Btn(self.foot, win, "一個一個收…", command=self.to_batch, kind="owner")
        self.foot.add(self.batch_btn)
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self.batch_btn.state(["disabled"])
        if run:
            self.run()

    def run(self):
        self.clear()
        self.hero("", "檢查中…")
        Para(self.inner, text="在查 GitHub，大約 10～30 秒。", font=self.f.body, fg=self.t["muted"],
                 bg=self.t["surface"]).grid(row=0, column=0, sticky="w", padx=8, pady=12)
        self.again_btn.state(["disabled"])
        self.win.run_bg(None, self.win.hub.receive_check, self._done)

    def _done(self, _card, rows, err):
        try:
            if self.top is None or not self.top.winfo_exists():
                return
        except tk.TclError:                      # 檢查還沒回來就關掉了 Yeep Hub
            return
        self.again_btn.state(["!disabled"])
        self.show(rows or [], err)

    def show(self, rows, err=None):
        t, f = self.t, self.f
        self.clear()
        self.rows = rows
        if err:
            self.hero("", "這次沒查成", tone="bad")
            Para(self.inner, text=f"檢查失敗：{err}", font=f.body, fg=t["bad"], bg=t["surface"]).grid(
                row=0, column=0, sticky="w", padx=8, pady=12)
            return
        for i, r in enumerate(rows):
            tone = self.TONE.get(r["state"], "muted")
            fr = self.row_frame(i, t["surface2"])
            Para(fr, text=self.MARK.get(r["state"], r["state"]), font=f.bold, fg=t[tone], bg=fr.cget("bg"),
                     width=9, anchor="w").grid(row=0, column=0, rowspan=2, sticky="nw")
            Para(fr, text=r["name"], font=f.bold, fg=t["text"], bg=fr.cget("bg"), anchor="w").grid(
                row=0, column=1, sticky="w")
            Para(fr, text=r["text"], font=f.small, fg=t["sub"], bg=fr.cget("bg"), anchor="w", justify="left",
                     wraplength=int(440 * self.win.ui_scale())).grid(row=1, column=1, sticky="w")
        ready = [r for r in rows if r["state"] == "ready"]
        bad = [r for r in rows if r["state"] == "bad"]
        rest = f"{len(bad)} 個不能收，原因在下面" if bad else ""
        self.hero(len(ready) or "", ("個可以收" + ("，" + rest if rest else "")) if ready else rest or "現在沒有要收的", tone="text")
        self.batch_btn.state(["!disabled"] if ready else ["disabled"])

    def to_batch(self):
        self.close()
        self.win.open_receive_batch()


class BatchSummaryDialog(_Dialog):
    """一個一個收跑完的總結（v0.10.0）：每個軟體一行——已發佈、沒發佈（原因、下一步）、沒收（前面停下來）、跳過。"""

    MARK = {"ok": ("✓ 已發佈", "good"), "fail": ("✗ 沒發佈", "bad"), "stop": ("－ 沒收", "muted"),
            "skip": ("－ 跳過", "muted")}

    def __init__(self, win, results, total_secs=None):
        super().__init__(win, "一個一個收：結果", "620x460", attr="summary_dlg")
        t, f = self.t, self.f
        self.results = results
        done = [r for r in results if r["state"] == "ok"]
        bad = [r for r in results if r["state"] == "fail"]
        self.hero(len(done), "個發佈了" + (f"，{len(bad)} 個沒發佈" if bad else ""), tone="good" if done and not bad else "text")
        self.sub.configure(text=(f"一共花了 {estimate.fmt_seconds(total_secs)}。" if total_secs else "")
                           + ("沒發佈的原因和下一步也寫在那張卡片上。" if bad else ""))
        for i, r in enumerate(results):
            mark, tone = self.MARK.get(r["state"], (r["state"], "muted"))
            fr = self.row_frame(i, t["surface2"])
            Para(fr, text=mark, font=f.bold, fg=t[tone], bg=fr.cget("bg"), width=9, anchor="w").grid(
                row=0, column=0, rowspan=2, sticky="nw")
            title = r["name"] + (f"　v{r['version']}" if r.get("version") else "")
            if r.get("secs") and r["state"] == "ok":
                title += f"　（{estimate.fmt_seconds(r['secs'])}）"
            Para(fr, text=title, font=f.bold, fg=t["text"], bg=fr.cget("bg"), anchor="w").grid(
                row=0, column=1, sticky="w")
            detail = "" if r["state"] == "ok" else (r.get("text") or "")
            if r.get("next"):
                detail += f"\n下一步：{r['next']}"
            if detail:
                btn_room = 110 if r["state"] == "fail" else 0        # 右邊有「看紀錄」按鈕
                Para(fr, text=detail, font=f.small, fg=t["sub"], bg=fr.cget("bg"), anchor="w", justify="left",
                         wraplength=int((420 - btn_room) * win.ui_scale())).grid(row=1, column=1, sticky="w")
            if r["state"] == "fail" and r["app"] in win.cards:
                Btn(fr, win, "看紀錄", command=lambda a=r["app"]: win.cards[a].on_receive_log()).grid(
                    row=0, column=2, rowspan=2, sticky="e", padx=(8, 0))
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="primary"))


class ActivityDialog(_Dialog):
    """動態（v0.7.0）：所有軟體發生過的事（打開、更新、還原、收更新、整理空間、加軟體），依日子分組；可以只看一個軟體。"""

    KIND_ICON = {"open": "▶", "update": "↑", "rollback": "↶", "receive": "✦", "clean": "♻", "add": "＋",
                 "remove": "－", "folder": "▤", "openfail": "!", "portable": "⇄", "set": "▶", "msg": "✉"}

    def __init__(self, win, aid=None):
        super().__init__(win, "動態", "620x560", attr="activity_dlg")
        self.aid = aid
        self.chips = Flow(self.top, self.t["surface"])
        self.chips.grid(row=1, column=0, sticky="ew", padx=18, pady=(4, 0))
        self.sub.grid_remove()
        # 匯出（v0.16.0）：動態、收更新紀錄、體檢一起存成文字檔，或直接複製（貼給 Claude 看）
        self.foot.add(Btn(self.foot, win, "複製全部（貼給 Claude）", command=self.copy, kind="primary"))
        self.foot.add(Btn(self.foot, win, "存成文字檔…", command=self.export))
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self.show(aid)

    def copy(self):
        text = self.win.hub.report_text()
        try:
            self.top.clipboard_clear()
            self.top.clipboard_append(text)
        except tk.TclError:
            return None
        self.win.show_flash(f"已複製（{text.count(chr(10))} 行）：動態、收更新紀錄、體檢、各軟體版本", force=True)
        return text


    def export(self, path=None):
        if path is None:
            path = filedialog.asksaveasfilename(parent=self.top, title="存成文字檔", defaultextension=".txt",
                                                initialfile=time.strftime("YeepHub-紀錄-%Y%m%d-%H%M.txt"),
                                                filetypes=[("文字檔", "*.txt")])
        if not path:
            return None
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.win.hub.report_text())
        except OSError as e:
            messagebox.showerror(self.win.hub.name, f"存不了：{e}", parent=self.top)
            return None
        self.win.show_flash(f"已存成 {os.path.basename(path)}", force=True)
        return path

    def show_msgs(self):
        """軟體之間的傳送紀錄（v0.17.0）：誰傳了什麼給誰、對方收到沒（卡住時知道斷在哪）。"""
        win, t, f = self.win, self.t, self.f
        self.aid = "_msgs"
        self._chips("_msgs")
        self.clear()
        rows = win.hub.msg_log()
        if not rows:
            Para(self.inner, text="還沒有軟體之間的訊息。從卡片「⋯」→「用 … 打開」帶資料過去、或收完更新跟開著的軟體說一聲，"
                                      "這裡就會記下來（只存在這台電腦）。", font=f.body, fg=t["muted"], bg=t["surface"],
                     wraplength=520, justify="left").grid(row=0, column=0, sticky="ew", padx=8, pady=12)
            return 0
        what = {"open": "帶資料打開", "updated": "新版發佈", "prefs": "外觀設定", "note": "一句話"}
        # v0.18.0：「清掉已拿走的」（還沒人拿的留著）
        n_taken = sum(1 for m in rows if m.get("taken"))
        top = tk.Frame(self.inner, bg=t["surface"])
        top.grid(row=0, column=0, sticky="ew", padx=4, pady=(2, 4))
        top.columnconfigure(0, weight=1)
        n_exp = sum(1 for m in rows if m.get("expired"))
        Para(top, text=f"{len(rows)} 筆：已收到 {n_taken}、還沒拿 {len(rows) - n_taken - n_exp}"
                           + (f"、過期 {n_exp}" if n_exp else ""), font=f.small, fg=t["muted"], bg=t["surface"],
                 anchor="w").grid(row=0, column=0, sticky="w")
        self.clear_btn = Btn(top, win, f"清掉已拿走的（{n_taken}）", kind="secondary", command=self.forget_taken)
        self.clear_btn.grid(row=0, column=1, sticky="e")
        if not n_taken:
            self.clear_btn.off("沒有已經拿走的訊息")
        for i, m in enumerate(rows, start=1):
            fr = self.row_frame(i, t["surface2"])
            when = time.strftime("%m/%d %H:%M", time.localtime(float(m.get("sent") or 0)))
            Para(fr, text=f"{when}　{m['from_name']} → {m['to_name']}：{what.get(m['kind'], m['kind'])}",
                     font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(row=0, column=1, sticky="w")
            if m.get("taken"):
                state, color = f"已收到（{time.strftime('%H:%M', time.localtime(float(m['taken'])))}）", t["good"]
            elif m.get("expired"):          # v0.18.0：7 天沒人拿，收件匣已經丟掉：灰色
                state, color = f"過期了：{m['to_name']} 7 天都沒打開，這封已經丟掉", t["muted"]
                for w in fr.winfo_children():
                    w.configure(fg=t["muted"])
            else:
                state, color = f"{m['to_name']} 還沒拿（它打開或回到前面時才會收）", t["sub"]
            Para(fr, text=(m.get("text") + "　·　" if m.get("text") else "") + state, font=f.small,
                     fg=color, bg=t["surface2"], anchor="w", justify="left",
                     wraplength=int(480 * win.ui_scale())).grid(row=1, column=1, sticky="w")
        return len(rows)

    def forget_taken(self):
        n = self.win.hub.forget_taken_msgs()
        self.show_msgs()
        return n

    def _chips(self, aid):
        win = self.win
        self.chips.clear()
        self.chips.add(Btn(self.chips, win, "全部", kind="chip_on" if not aid else "chip", command=lambda: self.show(None)))
        self.chips.add(Btn(self.chips, win, "軟體間", kind="chip_on" if aid == "_msgs" else "chip",
                           command=self.show_msgs))
        if aid != "_msgs":                         # v0.30.0：只看收更新／只看沒成功的（和「哪個軟體」可以一起用）
            only = getattr(self, "only", None)
            for key, text in (("receive", "只看收更新"), ("failed", "只看沒成功的")):
                self.chips.add(Btn(self.chips, win, text, kind="chip_on" if only == key else "chip",
                                   command=lambda k=key: self.set_only(k)))
        return aid

    FAILED_WORDS = ("沒有發佈", "沒有還原", "開啟失敗", "沒開起來", "失敗", "沒有更新", "沒有自動更新")

    def set_only(self, key):
        self.only = None if getattr(self, "only", None) == key else key
        self.show(self.aid if self.aid != "_msgs" else None)

    def pick(self, evs):
        only = getattr(self, "only", None)
        if only == "receive":
            return [e for e in evs if e.get("kind") == "receive"]
        if only == "failed":
            return [e for e in evs if e.get("kind") == "openfail" or any(w in e.get("text", "") for w in self.FAILED_WORDS)]
        return evs

    def show(self, aid=None):
        if aid == "_msgs":
            return self.show_msgs()
        self.aid = aid
        win, t, f = self.win, self.t, self.f
        self._chips(aid)
        seen = []
        for e in win.hub.events():
            if e.get("app") and e["app"] not in seen:
                seen.append(e["app"])
        for a in seen[:8]:
            try:
                nm = win.hub.app(a)["name"]
            except KeyError:
                continue
            self.chips.add(Btn(self.chips, win, nm, kind="chip_on" if aid == a else "chip",
                               command=lambda a=a: self.show(a)))
        self.clear()
        evs = self.pick(win.hub.events(aid))
        r0 = 0
        if not aid and not getattr(self, "only", None):
            # 每週回顧（v0.8.0）
            box = tk.Frame(self.inner, bg=t["info_bg"], padx=12, pady=10)
            box.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 6))
            box.columnconfigure(0, weight=1)
            Para(box, text="這週小結", font=f.h3, fg=t["accent"], bg=t["info_bg"], anchor="w").grid(
                row=0, column=0, sticky="w")
            this, last = win.hub.weekly_text(), win.hub.weekly_text(weeks_ago=1)
            self.week_lbl = Para(box, text=this or "這週還沒有用過任何軟體", font=f.body, fg=t["text"],
                                     bg=t["info_bg"], anchor="w", justify="left", wraplength=520)
            self.week_lbl.grid(row=1, column=0, sticky="w", pady=(2, 0))
            # 收了哪些版本、打開了哪些軟體（v0.10.0）
            det = tk.Frame(box, bg=t["info_bg"])
            det.grid(row=2, column=0, sticky="ew", pady=(4, 0))
            det.columnconfigure(1, weight=1)
            self.week_rows = win.hub.weekly_lines()
            for i, (title, text) in enumerate(self.week_rows):
                Para(det, text=title, font=f.bold, fg=t["sub"], bg=t["info_bg"], anchor="nw").grid(
                    row=i, column=0, sticky="nw", padx=(0, 10), pady=(2, 0))
                Para(det, text=text, font=f.small, fg=t["text"], bg=t["info_bg"], anchor="w", justify="left",
                         wraplength=int(440 * win.ui_scale())).grid(row=i, column=1, sticky="w", pady=(2, 0))
            if last:
                Para(box, text="上週：" + last, font=f.small, fg=t["muted"], bg=t["info_bg"], anchor="w",
                         justify="left", wraplength=520).grid(row=2 + 1, column=0, sticky="w", pady=(4, 0))
            waiting = win.receive_text()
            self.receive_lbl = None
            if waiting:
                self.receive_lbl = Para(box, text=waiting, font=f.body, fg=t["owner"], bg=t["info_bg"], anchor="w",
                                            justify="left", wraplength=520)
                self.receive_lbl.grid(row=4, column=0, sticky="w", pady=(6, 0))
                Btn(box, win, "✦ 一個一個收…", kind="owner",
                    command=lambda: (self.close(), win.open_receive_batch())).grid(row=5, column=0, sticky="w", pady=(6, 0))
            r0 = 1
        if not evs:
            Para(self.inner, text="還沒有動態。打開、更新、收更新、整理空間之後，這裡會一天一天記下來（只存在這台電腦）。",
                     font=f.body, fg=t["muted"], bg=t["surface"], wraplength=520, justify="left").grid(
                row=r0, column=0, sticky="ew", padx=8, pady=12)
            return 0
        r, day = r0, None
        for e in evs[:200]:
            d = _day(e.get("t"))
            if d != day:
                day = d
                today = _day(time.time())
                Para(self.inner, text="今天" if d == today else d, font=f.h3, fg=t["sub"], bg=t["surface"],
                         anchor="w").grid(row=r, column=0, sticky="ew", padx=8, pady=(10 if r > r0 else 2, 2))
                r += 1
            fr = tk.Frame(self.inner, bg=t["surface"])
            fr.grid(row=r, column=0, sticky="ew", padx=8)
            fr.columnconfigure(2, weight=1)
            Para(fr, text=time.strftime("%H:%M", time.localtime(float(e.get("t", 0)))), font=f.small,
                     fg=t["muted"], bg=t["surface"], width=6, anchor="w").grid(row=0, column=0, sticky="nw")
            kind = e.get("kind", "")
            col = {"openfail": t["bad"], "update": t["good"], "receive": t["owner"], "rollback": t["warn"]}.get(
                kind, t["accent"])
            Para(fr, text=self.KIND_ICON.get(kind, "•"), font=f.bold, fg=col, bg=t["surface"], width=2).grid(
                row=0, column=1, sticky="nw")
            name = ""
            if e.get("app"):
                try:
                    name = win.hub.app(e["app"])["name"] + "　"
                except KeyError:
                    name = e["app"] + "　"
            Para(fr, text=name + e.get("text", ""), font=f.body, fg=t["text"], bg=t["surface"], anchor="w",
                     justify="left", wraplength=470).grid(row=0, column=2, sticky="ew", pady=2)
            r += 1
        return len(evs)


class StallShareDialog(_Dialog):
    """要不要讓 Claude 讀「畫面停頓」（v0.63.0）：怎麼開、給什麼、不給什麼、什麼時候關，都在這一頁。預設關，只有這裡的開關能開。"""

    def __init__(self, win):
        super().__init__(win, "讓 Claude 讀畫面停頓", "620x640", attr="stall_dlg")
        self._tick_job = None
        self.foot.add(Btn(self.foot, win, "複製（不開也可以，自己貼給 Claude）", command=self.copy))
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self.show()

    GIVES = "給：動作名稱（例如「畫面重排」）、停了幾次、最久幾毫秒、Yeep Hub 的版本。"
    NEVER = "不給：什麼時候、在用哪個軟體、檔案和資料夾、卡片上的內容、帳本、日誌。"
    WHO = "開著的時候，每一個連到這台 Yeep Hub 的 Claude 對話都讀得到，不只一個。"
    KEEPS = "關掉只擋之後的：已經讀走的會留在那個對話裡，收不回來。"

    def show(self):
        win, t, f, hub = self.win, self.t, self.f, self.win.hub
        until, ai = hub.stall_share_until(), win.ai is not None
        self.clear()
        self.sub.configure(text="Yeep Hub 卡的時候，讓 Claude 自己看是哪個動作慢。平常關著就好；要不要開由你決定。")
        fr = self.row_frame(0, t["warn_bg"] if until else t["surface2"])
        self.state = Para(fr, text=f"開著：{_when(until)} 自動關" if until else "關著：Claude 讀不到", font=f.h3,
                          fg=t["text"], bg=fr.cget("bg"), anchor="w")
        self.state.grid(row=0, column=1, sticky="w")
        note = "開了 24 小時後自動關，也可以隨時提早關。"
        if until:
            note = f"Claude 讀過 {hub.stall_read[1]} 次，最後一次 {_when(hub.stall_read[0])}。" if hub.stall_read else "Claude 還沒有讀過。"
        Para(fr, text=note, font=f.small, fg=t["muted"], bg=fr.cget("bg"), anchor="w", justify="left").grid(row=1, column=1, sticky="w")
        self.switch = Switch(fr, win, bool(until), command=self.turn, bg=fr.cget("bg"))
        self.switch.grid(row=0, column=2, rowspan=2, sticky="e", padx=(10, 0))

        # 會給什麼放在開關正下面：要按之前一定看得到，不用捲
        self.head(1, "開之前先知道")
        fr = self.row_frame(2, t["surface2"])
        for i, text in enumerate((self.GIVES, self.NEVER, self.WHO, self.KEEPS)):
            Para(fr, text="・", font=f.body, fg=t["muted"], bg=fr.cget("bg"), width=2).grid(row=i, column=0, sticky="n", pady=2)
            Para(fr, text=text, font=f.body, fg=t["text"], bg=fr.cget("bg"), anchor="w", justify="left").grid(
                row=i, column=1, sticky="w", pady=2)
        self.head(3, "怎麼用")
        steps = [("打開 AI 連線", "已經開著。" if ai else "Claude 要先連得到 Yeep Hub。第一次用要在那裡選「加進 Claude Desktop」，做一次就好。",
                  None if ai else ("打開 AI 連線…", win.on_ai), ai),
                 ("把最上面的開關打開", "已經開著。" if until else "在這一頁最上面的右邊。", None, bool(until)),
                 ("照平常用，等它卡幾次", "Yeep Hub 在最前面才會記；停超過 0.1 秒才算。", None, bool(hub.stall_stats())),
                 ("跟 Claude 說一句話", "「看一下 Yeep Hub 的畫面停頓紀錄，找出哪裡慢」", None, bool(until and hub.stall_read)),
                 ("看完就關", "按同一個開關；忘了也沒關係，24 小時後自動關。", None, False)]
        self.steps = []
        for i, (title, text, btn, done) in enumerate(steps):
            fr = self.row_frame(4 + i, t["surface2"])
            Para(fr, text="✓" if done else str(i + 1), font=f.h3, fg=t["good"] if done else t["accent"], bg=fr.cget("bg"), width=2).grid(
                row=0, column=0, rowspan=2, sticky="n")
            Para(fr, text=title, font=f.bold, fg=t["text"], bg=fr.cget("bg"), anchor="w").grid(row=0, column=1, sticky="w")
            Para(fr, text=text, font=f.body, fg=t["sub"], bg=fr.cget("bg"), anchor="w", justify="left").grid(row=1, column=1, sticky="w")
            if btn:
                Btn(fr, win, btn[0], command=btn[1]).grid(row=0, column=2, rowspan=2, sticky="e", padx=(8, 0))
            self.steps.append(done)
        self._again()

    def head(self, row, text):
        Para(self.inner, text=text, font=self.f.bold, fg=self.t["text"], bg=self.t["surface"], anchor="w").grid(
            row=row, column=0, sticky="w", padx=8, pady=(12, 2))

    def _again(self):
        """開著這個視窗時每 5 秒看一次有沒有變（AI 連線開了、Claude 讀了、時間到了）；沒變就不重畫。"""
        self._seen = self._now()
        if self._tick_job is None:
            self._tick_job = self.top.after(5000, self._tick)

    def _now(self):
        hub = self.win.hub
        return hub.stall_share_until(), self.win.ai is not None, hub.stall_read, bool(hub.stall_stats())

    def _tick(self):
        self._tick_job = None
        if self._now() != self._seen:
            self.show()
        else:
            self._again()

    def turn(self, on=None):
        on = bool(self.win.set_stall_share(on))
        self.top.after_idle(self.show)
        return on

    def copy(self):
        text = self.win.hub.stall_text()
        if not text:
            self.win.show_flash("這一版還沒有記到畫面停頓", force=True)
            return ""
        return HealthDialog.copy_text(self, text)

    def close(self):
        if self._tick_job is not None:
            try:
                self.top.after_cancel(self._tick_job)
            except tk.TclError:
                pass
            self._tick_job = None
        super().close()


class _MoveBase(_Dialog):
    """準備換電腦、從搬家檔還原共用的：標題、一條一條的說明、輸入密語的框。密語只在這個視窗的變數裡，關掉就沒了。"""

    def head(self, row, text):
        Para(self.inner, text=text, font=self.f.bold, fg=self.t["text"], bg=self.t["surface"], anchor="w").grid(
            row=row, column=0, sticky="w", padx=8, pady=(12, 2))

    def fixed(self, like):
        """等寬字：0 和 1、8 和 B 比較不會看錯。大小照 like。"""
        font = tkfont.Font(root=self.top, name="TkFixedFont", exists=True).copy()
        font.configure(size=tkfont.Font(root=self.top, font=like).cget("size"))
        self._fonts = getattr(self, "_fonts", []) + [font]           # 留著：沒人用的 Font 會被 tk 收走
        return font

    def points(self, row, lines, marks=None):
        t, f = self.t, self.f
        fr = self.row_frame(row, t["surface2"])
        for i, text in enumerate(lines):
            mark = marks[i] if marks else "・"
            Para(fr, text=mark, font=f.body, fg=t["good"] if mark == "✓" else t["muted"], bg=fr.cget("bg"), width=2).grid(
                row=i, column=0, sticky="n", pady=2)
            Para(fr, text=text, font=f.body, fg=t["text"], bg=fr.cget("bg"), anchor="w", justify="left").grid(
                row=i, column=1, sticky="w", pady=2)
        return fr

    def entry_row(self, row, label, var, width=36):
        t, f = self.t, self.f
        fr = self.row_frame(row, t["surface2"])
        Para(fr, text=label, font=f.body, fg=t["text"], bg=fr.cget("bg"), anchor="w", justify="left").grid(row=0, column=1, sticky="w")
        box = tk.Frame(fr, bg=t["surface"], highlightthickness=1, highlightbackground=t["border"], highlightcolor=t["accent"])
        box.grid(row=1, column=1, sticky="ew", pady=(6, 0))
        box.columnconfigure(0, weight=1)
        e = tk.Entry(box, textvariable=var, font=self.fixed(f.body), bd=0, relief="flat", bg=t["surface"], fg=t["text"],
                     insertbackground=t["text"], highlightthickness=0, width=width)
        e.grid(row=0, column=0, sticky="ew", ipady=6, padx=10)
        self.note = Para(fr, text="", font=f.small, fg=t["bad"], bg=fr.cget("bg"), anchor="w", justify="left")
        self.note.grid(row=2, column=1, sticky="w")
        return e

    def buttons(self, *btns):
        self.foot.clear()
        for text, fn, kind in btns:
            self.foot.add(Btn(self.foot, self.win, text, command=fn, kind=kind))


class MoveDialog(_MoveBase):
    """準備換電腦（v0.65.0）：先產生救援密語、確定使用者抄好了，才選位置存檔。只有擁有者的電腦有。"""

    WHAT = "放進去的：Tallomi 的私人設定檔（發佈私鑰、試算表 ID、初始金額、持股），LowTempAnalysis 的發佈私鑰。"
    NOT = "不放的：帳本、日誌、量測資料，要另外搬。Tallomi 的帳本在 %APPDATA%\\Pennyworth，不在 D:\\pennyworth。"
    WHERE = "只存到你選的位置，存之前就加密。不上傳，不寫紀錄，AI 連線讀不到。"
    BOTH = "要打開，檔案和密語缺一個都不行。兩個都不見就救不回來；兩個放在一起被拿走，對方就能冒充你發佈。請分開放。"

    def __init__(self, win):
        super().__init__(win, "準備換電腦", "620x620", attr="move_dlg")
        self.phrase = None
        self.typed = tk.StringVar(self.top)
        self.intro()

    def intro(self):
        self.clear()
        last = self.win.hub.ui_get("move_made", None)
        self.sub.configure(text="做一份加密的搬家檔。電腦壞掉、換新的，都能用它把擁有者的身分救回來。"
                                + (f"上次做：{last}。" if last else ""))
        self.head(0, "開始之前先知道")
        self.points(1, (self.WHAT, self.NOT, self.WHERE, self.BOTH))
        self.head(2, "會怎麼做")
        self.points(3, ("畫面顯示一組 28 個字的救援密語，你存進手機的密碼 App，再抄一份在紙上",
                        "輸入最後兩組，確定你抄好了", "選隨身碟存搬家檔"), ("1", "2", "3"))
        self.buttons(("產生救援密語", self.ask_phrase, "primary"), ("關閉", self.close, "ghost"))

    def ask_phrase(self):
        """每按一次都是新的一組；舊的搬家檔要用它自己那一組。"""
        win, t, f = self.win, self.t, self.f
        self.phrase = moving.new_phrase()
        self.typed.set("")
        self.clear()
        hide_from_capture(self.top)
        self.sub.configure(text="只會顯示這一次，關掉就看不到了。不要截圖，不要貼到聊天軟體或 AI 對話。")
        groups = self.phrase.split("-")
        self.head(0, "你的救援密語")
        fr = self.row_frame(1, t["warn_bg"])
        self.shown = Para(fr, text="-".join(groups[:4]) + "-\n" + "-".join(groups[4:]), font=self.fixed(f.h2), fg=t["text"], bg=fr.cget("bg"),
                          anchor="w", justify="left")
        self.shown.grid(row=0, column=1, sticky="w")
        Para(fr, text="沒有英文字母 O、I、L、U：看起來像的都是數字 0 和 1。大小寫沒關係。", font=f.small, fg=t["sub"], bg=fr.cget("bg"),
             anchor="w", justify="left").grid(row=1, column=1, sticky="w", pady=(6, 0))
        self.head(2, "放在哪裡")
        self.points(3, ("手機：密碼 App 新增一筆，名稱寫「Yeep Hub 救援密語」，密語打在密碼那一格",
                        "紙本：抄一份，收在跟隨身碟不同的地方"))
        self.entry = self.entry_row(4, "抄好之後，看著手機或紙上的，輸入最後兩組（8 個字）", self.typed, 14)
        self.entry.bind("<Return>", lambda e: self.save())
        self.buttons(("選位置，存搬家檔…", self.save, "primary"), ("取消", self.close, "ghost"))

    def typed_ok(self):
        want = "".join(self.phrase.split("-")[-2:])
        got = "".join(c for c in self.typed.get().upper() if c.isalnum()).translate(str.maketrans("OIL", "011"))
        return got == want

    def save(self, path=None):
        win = self.win
        if not self.typed_ok():
            self.note.configure(text="最後兩組不一樣：跟手機或紙上的再對一次")
            self.entry.focus_set()
            return None
        path = path or filedialog.asksaveasfilename(parent=self.top, title="搬家檔存在哪裡（建議隨身碟）", defaultextension=moving.SUFFIX,
                                                    initialfile=moving.file_name(), filetypes=[("Yeep Hub 搬家檔", "*" + moving.SUFFIX)])
        if not path:
            return None
        bad = moving.place_problem(path)
        if bad and (bad[0] or not messagebox.askyesno(win.hub.name, bad[1] + "。\n\n還是要存在這裡嗎？", parent=self.top)):
            self.note.configure(text=bad[1] if bad[0] else "還沒存：換一個位置再試")
            return None
        try:
            res = win.hub.move_make(path, self.phrase)
        except moving.MoveError as e:
            self.note.configure(text=str(e))
            return None
        self.phrase = None                                  # 存好了就不留
        self.typed.set("")
        self.clear()
        self.sub.configure(text="存好了，也讀回來打開過一次，確定救得回來。")
        self.head(0, "放進去的")
        self.points(1, res["apps"], ["✓"] * len(res["apps"]))
        self.head(2, "接下來")
        self.points(3, ("把隨身碟拔下來收好，跟抄密語的紙分開放",
                        "換電腦時：新電腦裝好 Yeep Hub，按「⋯」→「搬家、備份、整理空間」→「從搬家檔還原」",
                        "換了發佈金鑰，或改了 Tallomi 的私人設定檔，要重做一份。其他時候不用管"))
        self.buttons(("關閉", self.close, "primary"))
        return res

    def close(self):
        self.phrase = None
        super().close()


class RestoreDialog(_MoveBase):
    """從搬家檔還原（v0.65.0）。每台電腦都有這一項：沒有檔案和密語，按了也沒有東西。"""

    MARK = {moving.PUT: "✓", moving.HAVE: "✓", moving.KEPT: "!", moving.WAIT: "…", moving.WRONG: "✕"}

    def __init__(self, win, path=None):
        super().__init__(win, "從搬家檔還原", "620x600", attr="restore_dlg")
        self.path, self.typed = path, tk.StringVar(self.top)
        self.show()

    def show(self):
        t, f = self.t, self.f
        self.clear()
        self.sub.configure(text="換了電腦，用以前存的搬家檔和救援密語，把發佈私鑰放回來。也可以拿來檢查搬家檔還打不打得開。")
        self.head(0, "搬家檔")
        fr = self.row_frame(1, t["surface2"])
        self.file_text = Para(fr, text=os.path.basename(self.path) if self.path else "還沒選", font=f.body, fg=t["text"], bg=fr.cget("bg"),
                              anchor="w", justify="left")
        self.file_text.grid(row=0, column=1, sticky="w")
        Btn(fr, self.win, "選檔案…", command=self.pick).grid(row=0, column=2, sticky="e", padx=(8, 0))
        self.head(2, "救援密語")
        self.entry = self.entry_row(3, "看著手機或紙上的輸入，28 個字。大小寫、有沒有短線都可以", self.typed)
        self.entry.bind("<Return>", lambda e: self.go())
        self.head(4, "不會做的事")
        self.points(5, ("已經在這台電腦的檔不會被蓋掉", "私鑰對不上的不會放", "帳本不在搬家檔裡，要另外搬"))
        self.buttons(("還原", self.go, "primary"), ("關閉", self.close, "ghost"))

    def pick(self, path=None):
        path = path or filedialog.askopenfilename(parent=self.top, title="選搬家檔", filetypes=[("Yeep Hub 搬家檔", "*" + moving.SUFFIX), ("全部檔案", "*.*")])
        if path:
            self.path = path
            self.file_text.configure(text=os.path.basename(path))
            self.note.configure(text="")
            self.entry.focus_set()
        return path

    def go(self):
        if not self.path:
            self.note.configure(text="先選搬家檔")
            return None
        try:
            res = self.win.hub.move_restore(self.path, self.typed.get())
        except moving.MoveError as e:
            self.note.configure(text=str(e))
            return None
        self.typed.set("")
        self.clear()
        self.sub.configure(text=f"檔案和密語都對。這份是 {res['made']} 做的。")
        self.head(0, "結果")
        self.points(1, [f"{name}：{text}" for name, _k, text in res["rows"]], [self.MARK[k] for _n, k, _t in res["rows"]])
        if res["put"]:
            self.head(2, "接下來")
            self.points(3, ("結束 Yeep Hub 再打開，就會是擁有者的畫面", "舊電腦還在的話，確定新的都正常之後，把舊電腦上的私鑰和帳本清掉"))
        self.buttons(("關閉", self.close, "primary"))
        return res

    def close(self):
        try:
            self.typed.set("")
        except tk.TclError:
            pass
        super().close()


class HealthDialog(_Dialog):
    """體檢（v0.7.0）：先說有幾件事要你看（v0.68.0），每件旁邊直接給修的按鈕；正常的、收更新的紀錄、整理空間都收在「看細節」。"""

    def __init__(self, win):
        super().__init__(win, "體檢", "600x500", attr="health_dlg")
        self.foot.add(Btn(self.foot, win, "重新檢查", command=self.show))
        self.fix_btn = self.foot.add(Btn(self.foot, win, "能自動修的一次修好", command=self.fix_all))
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self.show()

    def show(self):
        win, t, f = self.win, self.t, self.f
        self.issues = issues = win.health_issues(fresh=True)
        if getattr(self, "fix_btn", None) is not None:
            n = len(self.auto_fixable(issues))
            self.fix_btn.configure(text=f"能自動修的一次修好（{n} 項）" if n else "沒有能自動修的")
            self.fix_btn.state(["!disabled"]) if n else self.fix_btn.off("剩下的要你自己選資料夾或看紀錄")
            if not n and self.fix_btn in self.foot.items:          # 一顆永遠灰著的按鈕只會讓人疑惑（v0.52.0）
                self.foot.items.remove(self.fix_btn)
                self.fix_btn.place_forget()
            elif n and self.fix_btn not in self.foot.items:
                self.foot.items.insert(0, self.fix_btn)
            self.foot.reflow()
        self.clear()
        n_apps = len([a for a in win.hub.apps(include_hub=False)])
        try:
            oks = win.hub.health_ok()
        except Exception:  # noqa: BLE001 — 體檢壞掉不能讓畫面壞掉
            oks = []
        later = [i for i, ok in enumerate(oks) if not ok.get("all") and ok.get("button")]      # 沒壞，但有空做一下比較好（例如還沒有搬家檔）
        self.hero(len(issues) or "", "件事要你看" + ("" if len(issues) >= n_apps else "，其他都好") if issues else "都好，沒有要你處理的",
                  tone="text" if issues else "good")
        self.sub.configure(text=f"看了 {n_apps} 個軟體。只看這台電腦上的檔案，不連網。")
        r = 0
        for it in issues:
            self._issue(r, it, solid=len(issues) == 1)
            r += 1
        labels = {}
        if later:
            Para(self.inner, text="有空的時候", font=f.bold, fg=t["sub"], bg=t["surface"], anchor="w").grid(
                row=r, column=0, sticky="w", padx=10, pady=(12, 2))
            r += 1
        for i in later:
            fr = self.row_frame(r, t["surface2"])
            labels[i] = self._words(fr, oks[i]["text"])
            Btn(fr, win, oks[i]["button"][0], command=getattr(win, oks[i]["button"][1])).grid(row=0, column=2, sticky="e", padx=(10, 0))
            r += 1
        box = self.fold(r, "看細節：哪些是正常的" + ("、收更新的紀錄" if win.hub.show_owner else ""), "more")
        k = 0
        for i, ok in enumerate(oks):                # 正常的那幾行（v0.9.1）：例如「收更新按鈕：7 個軟體都有 ✓」
            if i in later:
                continue
            fr = self.row_frame(k, t["surface2"], host=box)
            labels[i] = self._words(fr, ok["text"], mark=("check", t["good"]) if ok.get("all") else ("more", t["warn"]))
            if ok.get("copy"):                  # 畫面停頓（v0.61.0）：要不要給 Claude 由你按
                side = tk.Frame(fr, bg=fr.cget("bg"))
                side.grid(row=0, column=2, sticky="ne", padx=(8, 0))
                Btn(side, win, "複製", command=lambda text=ok["copy"]: self.copy_text(text)).pack(side="left")
                Btn(side, win, "清掉", kind="ghost", command=self.clear_stalls).pack(side="left", padx=(4, 0))
            k += 1
        self.ok_rows = [labels[i] for i in sorted(labels)]
        k, self.receive_rows = self.show_receive_stats(k, box)
        tools = Flow(box, t["surface"])
        tools.grid(row=k, column=0, sticky="ew", padx=4, pady=(8, 6))
        tools.add(Btn(tools, win, "整理空間", command=win.do_housekeep))
        tools.add(Btn(tools, win, "讓 Claude 讀畫面停頓…", command=win.open_stall_share))
        win.draw_filters()
        return issues

    def _words(self, fr, text, mark=None):
        """一列的字（中間那一欄）；mark：（圖示, 顏色）。"""
        if mark:
            img = painter(self.win).icon(mark[0], px(self.win, 18), mark[1], str(fr.cget("bg")))
            m = tk.Label(fr, image=img, bg=fr.cget("bg"), bd=0)
            m.image, m.wrap = img, False
            m.grid(row=0, column=0, sticky="n", padx=(0, px(self.win, 10)), pady=1)
        lbl = Para(fr, text=text, font=self.f.body, fg=self.t["text"], bg=fr.cget("bg"), anchor="w", justify="left", wraplength=int(420 * self.win.ui_scale()))
        lbl.grid(row=0, column=1, sticky="ew")
        return lbl

    def _issue(self, r, it, solid=False):
        """要你看的一件事：哪個軟體、怎麼了、旁邊就是修的按鈕。"""
        win, t, f = self.win, self.t, self.f
        bad = it["level"] == "bad"
        fr = self.row_frame(r, t["bad_bg"] if bad else t["warn_bg"])
        card = win.cards.get(it.get("app"))
        if card is not None:
            self.app_icon(fr, card.app)
        else:
            img = painter(win).icon("health", px(win, 24), t["bad"] if bad else t["warn"], str(fr.cget("bg")))
            m = tk.Label(fr, image=img, bg=fr.cget("bg"), bd=0)
            m.image, m.wrap = img, False
            m.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, px(win, 12)), pady=2)
        Para(fr, text=it["name"], font=f.h3, fg=t["text"], bg=fr.cget("bg"), anchor="w").grid(row=0, column=1, sticky="w")
        Para(fr, text=it["text"], font=f.body, fg=t["text"], bg=fr.cget("bg"), anchor="w", justify="left", wraplength=380).grid(row=1, column=1, sticky="w")
        label, fn = self.fix(it)
        if label:
            Btn(fr, win, label, command=fn, kind="primary" if solid else "secondary").grid(row=0, column=2, rowspan=2, sticky="e", padx=(10, 0))

    def copy_text(self, text):
        try:
            self.win.root.clipboard_clear()
            self.win.root.clipboard_append(text)
            self.win.show_flash("已複製：貼給 Claude 就好", force=True)
        except tk.TclError:
            pass
        return text

    def clear_stalls(self):
        self.win.hub.clear_stalls()
        self.show()

    def show_receive_stats(self, row, host):
        """收更新健康度（v0.25.0，擁有者）：每個軟體最近 10 次收更新，成功幾次、沒過的原因分類、平均花多久，沒過多的排前面。
        回傳（下一列, 那幾行字）。"""
        win, t, f = self.win, self.t, self.f
        if not win.hub.show_owner:
            return row, []
        try:
            stats = win.hub.receive_stats()
        except Exception:  # noqa: BLE001 — 體檢壞掉不能讓畫面壞掉
            stats = []
        if not stats:
            return row, []
        Para(host, text="收更新（每個軟體最近 10 次，從 Yeep Hub 收的）", font=f.bold, fg=t["text"],
                 bg=t["surface"], anchor="w").grid(row=row, column=0, sticky="w", padx=8, pady=(14, 2))
        out = []
        for i, r in enumerate(stats):
            bad = r["n"] - r["ok"]
            fr = self.row_frame(row + 1 + i, t["warn_bg"] if bad * 2 > r["n"] else t["surface2"], host=host)
            Para(fr, text=f"{r['ok']}/{r['n']}", font=f.bold, fg=t["warn"] if bad else t["good"], bg=fr.cget("bg"),
                     width=5, anchor="w").grid(row=0, column=0, sticky="nw")
            lbl = Para(fr, text=win.hub.receive_stats_line(r), font=f.body, fg=t["text"], bg=fr.cget("bg"),
                           anchor="w", justify="left", wraplength=int(470 * win.ui_scale()))
            lbl.grid(row=0, column=1, sticky="w")
            out.append(lbl)
        return row + 1 + len(out), out

    AUTO_FIX = ("housekeep", "errorlog")      # 不用你決定、做了也沒有壞處的：整理空間、把看過的錯誤標成已讀（v0.34.0）

    def auto_fixable(self, issues=None):
        return [it for it in (self.issues if issues is None else issues) if it.get("fix") in self.AUTO_FIX]

    def fix_all(self):
        """一次做完能自動修的（v0.34.0）；要你選資料夾、看紀錄的那些照舊一項一項按。回傳做了哪幾種。"""
        kinds = sorted({it["fix"] for it in self.auto_fixable()})
        if "housekeep" in kinds:
            self.win.do_housekeep()
        if "errorlog" in kinds:
            self.win.hub.errors_seen()
        self.show()
        left = len(self.issues)
        self.win.show_flash(("已經修好能自動修的" if kinds else "沒有能自動修的")
                            + (f"；還有 {left} 項要你自己看（選資料夾、看紀錄…）" if left else "；現在都沒問題"), force=True)
        return kinds

    def fix(self, it):
        win, aid = self.win, it.get("app")
        card = win.cards.get(aid) if aid else None
        if it["fix"] == "folder" and card is not None:
            return "選資料夾…", lambda: (card.on_choose_folder(), self.show())
        if it["fix"] == "log" and card is not None:
            return "看紀錄", card.on_show_log
        if it["fix"] == "yeepjson":
            return "說明", win.open_dev_help
        if it["fix"] == "check":                  # v0.17.0：Yeep Hub 自己比較舊
            return "檢查更新", lambda: (self.close(), win.start_refresh(auto=False))
        if it["fix"] == "housekeep":              # v0.16.0：打開變慢
            return "整理空間", win.do_housekeep
        if it["fix"] == "portable":               # v0.49.0：免安裝版的 Python 舊了
            return "下載", lambda: webbrowser.open(bundled.DOWNLOAD)
        if it["fix"] == "errorlog":               # v0.14.0：看過就不再列
            return "看錯誤紀錄", lambda: (win.open_error_log(), self.show())
        if card is not None:
            return "看詳細", lambda: (self.close(), win.jump_to(aid))
        return None, None


class PluginsDialog(_Dialog):
    """外掛（v0.7.0）：plugins 資料夾裡的 JSON；只能加按鈕（網址、資料夾、文件）和指定即時數據檔，不能執行程式。"""

    def __init__(self, win):
        super().__init__(win, "外掛", "640x480", attr="plugins_dlg")
        self.sub.configure(text="外掛是 Yeep Hub 資料夾裡 plugins\\ 的 JSON 檔：幫卡片加按鈕（打開網址、資料夾、文件）、"
                                "指定即時數據從哪個檔讀。外掛不能執行程式，也不能刪檔。")
        self.foot.add(Btn(self.foot, win, "打開外掛資料夾", command=self.open_folder, kind="primary"))
        self.foot.add(Btn(self.foot, win, "放一個範例", command=self.example))
        self.foot.add(Btn(self.foot, win, "重新讀取", command=self.reload))
        self.foot.add(Btn(self.foot, win, "說明", command=win.open_dev_help, kind="ghost"))
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self.show()

    def show(self):
        win, t, f = self.win, self.t, self.f
        self.clear()
        off = set(win.hub.ui_get("plugins_off", []))
        rows = win.hub.plugins_all
        if not rows:
            Para(self.inner, text="還沒有外掛。按「放一個範例」看看長什麼樣子，改成你自己的連結後按「重新讀取」。",
                     font=f.body, fg=t["muted"], bg=t["surface"], wraplength=520, justify="left").grid(
                row=0, column=0, sticky="ew", padx=8, pady=12)
        self.vars = {}
        for i, (name, p, err) in enumerate(rows):
            fr = self.row_frame(i, t["surface2"])
            var = tk.BooleanVar(self.top, value=name not in off and p is not None)
            self.vars[name] = var
            cb = Check(fr, win, "", var, command=lambda n=name, v=var: self.toggle(n, v.get()))
            cb.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 10))
            if p is None:
                cb.configure(state="disabled")
            title = (p or {}).get("name") or name
            Para(fr, text=title, font=f.bold, fg=t["text"], bg=fr.cget("bg"), anchor="w").grid(
                row=0, column=1, sticky="w")
            if p is None:
                desc = f"{name}：{err}"
            else:
                target = "每個軟體" if p["for"] == "*" else "、".join(p["for"])
                desc = f"{name}　·　給 {target}　·　{len(p['actions'])} 個按鈕" + \
                       (f"　·　即時數據 {len(p['status'])} 個" if p["status"] else "") + \
                       (f"\n{p['about']}" if p.get("about") else "")
            Para(fr, text=desc, font=f.small, fg=t["bad"] if p is None else t["muted"], bg=fr.cget("bg"),
                     anchor="w", justify="left", wraplength=480).grid(row=1, column=1, sticky="w")
        return len(rows)

    def toggle(self, name, on):
        self.win.hub.set_plugin(name, on)
        self.win.refresh_cards()

    def reload(self):
        self.win.hub.reload_plugins()
        self.win.refresh_cards()
        self.show()

    def example(self):
        path = self.win.hub.make_example_plugin()
        self.reload()
        open_path(os.path.dirname(path))

    def open_folder(self):
        from . import plugins
        d = plugins.folder(self.win.hub.data_dir)
        os.makedirs(d, exist_ok=True)
        open_path(d)


class MiniBar:
    """迷你列（v0.7.0，學 Command Palette 的 Dock）：主視窗收起來，螢幕邊一條細細的工具列，只放常用的軟體和狀態。
    滑鼠碰到才展開，離開就縮回一條線；點圖示打開軟體，點最上面的 ▣ 回到完整的 Yeep Hub。
    v0.8.0：可以貼左邊或右邊（右鍵選單）、拖上面的 ⋮⋮ 上下移、拖下面的 ═ 改高度；位置記在 ui.minibar，下次打開還在原處。"""

    THIN = 6
    WIDE = 64
    MIN_H = 160

    def __init__(self, win, side=None):
        self.win = win
        t = win.t
        saved = dict(win.hub.ui_get("minibar") or {})
        self.side = side or (saved.get("side") if saved.get("side") in ("left", "right") else "right")
        self.y, self.h = saved.get("y"), saved.get("h")
        self.top = top = tk.Toplevel(win.root, bg=t["grad"][0])
        top.title(f"{win.hub.name} 迷你列")
        try:
            top.overrideredirect(True)
            top.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.expanded = True
        self._job = None
        self._drag = None
        self.frame = tk.Frame(top, bg=t["surface"], highlightthickness=1, highlightbackground=t["border"])
        self.frame.pack(fill="both", expand=True)
        self.strip = tk.Frame(top, bg=t["accent"], width=self.THIN)
        top.bind("<Enter>", lambda e: self.expand())
        top.bind("<Leave>", self._on_leave)
        top.bind("<Button-3>", self.on_menu)
        top.bind("<Button-2>", self.on_menu)
        self.build()
        self.expand()
        self._job = top.after(2500, self.collapse)          # 一開始展開給你看，2.5 秒後縮成一條線

    def items(self):
        hub = self.win.hub
        pins = [p for p in self.win.pins if self._has(p)]
        rest = [a for a in hub.recent(6) if a not in pins and self._has(a)]
        return (pins + rest)[:12]

    def _has(self, aid):
        try:
            self.win.hub.app(aid)
            return True
        except KeyError:
            return False

    def build(self):
        """上到下：拖曳的把手、回到主視窗、軟體、「有幾個新版」、改高度的把手（v0.52.0 重畫：圓角底、滑過去變亮、名字浮在旁邊）。"""
        win, t = self.win, self.win.t
        for w in self.frame.winfo_children():
            w.destroy()
        grip = self._handle("fleur", "move")
        grip.pack(fill="x", pady=(px(win, 6), 0))
        home = self._cell(painter(win).icon("cards", px(win, 20), t["accent"], t["surface"]),
                          painter(win).icon("cards", px(win, 20), t["accent"], t["info_bg"]), f"回到完整的 {win.hub.name}",
                          win.close_minibar)
        home.pack(pady=(px(win, 4), px(win, 2)))
        tk.Frame(self.frame, bg=t["border"], height=1).pack(fill="x", padx=px(win, 12), pady=px(win, 4))
        self.tiles = []
        for aid in self.items():
            app = win.hub.app(aid)
            v = win.hub.view(app)
            st = card_status(v)
            icon = win.img.fit(icon_of(app), px(win, 32))
            if icon is None:
                icon = letter_image(win, app, px(win, 32))
            new = t["owner"] if has_pending(v) and win.hub.show_owner else t["accent"] if st == "update" else None
            pics = [painter(win).dotted(icon, px(win, 10), new, bg, bg) if new else icon for bg in (t["surface"], t["info_bg"])]
            tip = f"打開 {app['name']}" + ("（等你收更新）" if new == t["owner"] else "（有新版）" if new else "")
            lbl = self._cell(pics[0], pics[1], tip, lambda a=aid: self.open(a))
            lbl.pack(pady=px(win, 1))
            self.tiles.append((aid, lbl))
        n_up = sum(1 for a in win.hub.apps() if card_status(win.hub.view(a)) == "update")
        self.dot = Pill(self.frame, win, f"{n_up} 個新版" if n_up else "✓", t["warn"] if n_up else t["good"],
                        t["warn_bg"] if n_up else t["good_bg"], font=win.f.small, padx=6)
        self.dot.pack(pady=(px(win, 8), px(win, 4)))
        self.tip = Para(self.frame, text="", font=win.f.small, fg=t["muted"], bg=t["surface"], wraplength=self.wide() - 6)
        size = self._handle("sb_v_double_arrow", "size")
        size.pack(side="bottom", fill="x", pady=(0, px(win, 5)))
        self.place()

    def wide(self):
        return px(self.win, self.WIDE)

    def _handle(self, cursor, kind):
        """拖曳的把手：一條短短的圓頭線。"""
        win, t = self.win, self.win.t
        w, h = px(win, 24), px(win, 4)
        img = painter(win).rounded(w, h, h // 2, _mix(t["surface"], t["muted"], 0.45), t["surface"])
        lb = tk.Label(self.frame, image=img, bg=t["surface"], bd=0, cursor=cursor, pady=px(win, 3))
        lb.image, lb.wrap = img, False
        lb.bind("<ButtonPress-1>", lambda e: self.drag_start(e, kind))
        lb.bind("<B1-Motion>", self.drag_move)
        lb.bind("<ButtonRelease-1>", self.drag_end)
        return lb

    def _cell(self, icon, icon_on, tip, fn):
        """一格：圖示放中間，滑過去出現圓角底色、旁邊浮出名字。"""
        win, t = self.win, self.win.t
        n = px(win, 48)

        def pic(ic, fill):
            img = tk.PhotoImage(master=win.root, width=n, height=n)
            img.tk.call(img, "copy", painter(win).rounded(n, n, n // 4, fill, t["surface"]))
            img.tk.call(img, "copy", ic, "-to", max(0, (n - ic.width()) // 2), max(0, (n - ic.height()) // 2))
            return img
        off, on = pic(icon, t["surface"]), pic(icon_on, t["info_bg"])
        lb = tk.Label(self.frame, image=off, bg=t["surface"], bd=0, cursor="hand2")
        lb.pics, lb.wrap = (off, on), False

        def enter(_e):
            lb.configure(image=on)
            shown = win.show_tip(lb, tip)
            if shown is not None and shown.top is not None:           # 浮在迷你列旁邊，不要蓋住下面那一個
                x = self.top.winfo_rootx()
                x = x - shown.top.winfo_reqwidth() - 6 if self.side == "right" else x + self.top.winfo_width() + 6
                shown.top.wm_geometry(f"+{max(0, x)}+{lb.winfo_rooty() + (n - shown.top.winfo_reqheight()) // 2}")
                try:
                    shown.top.attributes("-topmost", True)
                except tk.TclError:
                    pass

        def leave(_e):
            lb.configure(image=off)
            win.hide_tip(lb)
        lb.bind("<Enter>", enter)
        lb.bind("<Leave>", leave)
        lb.bind("<ButtonRelease-1>", lambda e: (win.hide_tip(lb), fn()))
        return lb

    def geometry(self):
        """(寬, 高, x, y)：高度、位置不會超出螢幕。"""
        top = self.top
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        need = max(self.MIN_H, self.frame.winfo_reqheight())
        h = int(self.h) if self.h else min(sh - 80, need)
        h = max(self.MIN_H, min(sh - 20, h))
        y = int(self.y) if self.y is not None else (sh - h) // 2
        y = max(0, min(sh - h, y))
        w = self.wide() if self.expanded else self.THIN
        x = sw - w if self.side == "right" else 0
        return w, h, x, y

    def place(self):
        self.top.update_idletasks()
        w, h, x, y = self.geometry()
        self.top.geometry(f"{w}x{h}+{x}+{y}")

    def save(self):
        _w, h, _x, y = self.geometry()
        self.win.hub.ui_set("minibar", {"side": self.side, "y": y, "h": h})

    def set_side(self, side):
        self.side = side
        self.place()
        self.save()

    def drag_start(self, e, kind):
        self._cancel()
        _w, h, _x, y = self.geometry()
        self.y, self.h = y, h            # 從現在的位置開始改（改高度時上緣不動）
        self._drag = (kind, e.y_root, y, h)

    def drag_move(self, e):
        if not self._drag:
            return
        kind, y0, top0, h0 = self._drag
        dy = e.y_root - y0
        if kind == "move":
            self.y = top0 + dy
        else:
            self.h = max(self.MIN_H, h0 + dy)
        self.place()

    def drag_end(self, e=None):
        if self._drag:
            self._drag = None
            self.save()

    def on_menu(self, e=None):
        m = tk.Menu(self.top, tearoff=0)
        m.add_command(label="貼在右邊" if self.side == "left" else "貼在左邊",
                      command=lambda: self.set_side("right" if self.side == "left" else "left"))
        m.add_command(label="高度和位置回到預設", command=self.reset)
        m.add_separator()
        m.add_command(label="回到完整的 Yeep Hub", command=self.win.close_minibar)
        try:
            m.tk_popup(e.x_root if e else self.top.winfo_rootx(), e.y_root if e else self.top.winfo_rooty())
        finally:
            m.grab_release()
        return "break"

    def reset(self):
        self.y = self.h = None
        self.place()
        self.win.hub.ui_set("minibar", {"side": self.side})

    def expand(self):
        self._cancel()
        if not self.expanded:
            self.expanded = True
            self.strip.pack_forget()
            self.frame.pack(fill="both", expand=True)
            self.place()

    def collapse(self):
        self._cancel()                  # 直接呼叫時把排著的那次也取消（第 13 條）
        if self._drag:
            return
        if self.expanded:
            self.expanded = False
            self.frame.pack_forget()
            self.strip.pack(fill="both", expand=True)
            self.place()

    def _on_leave(self, e=None):
        self._cancel()
        if self._drag:
            return
        try:
            self._job = self.top.after(700, self.collapse)
        except tk.TclError:
            pass

    def _cancel(self):
        if self._job:
            try:
                self.top.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def open(self, aid):
        self.win.dock_open(aid)
        self.tip.configure(text="打開中…")
        self.tip.pack(pady=(0, 2))

    def close(self):
        self._cancel()
        try:
            self.top.destroy()
        except tk.TclError:
            pass
