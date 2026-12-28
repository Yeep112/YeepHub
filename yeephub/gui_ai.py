"""「AI 連線」小視窗（v0.71.0 從 gui_dialogs 搬出來重做）：先說 Claude 現在看不看得到、一個開關；能做什麼、看得到什麼、怎麼連在下面。

開關只有使用者自己能按（AI 不能把連線打開，docs/rules.md 第 18、59 條）；這裡只是畫面，誰看得到什麼由 ai/tools.py 決定。
只 import gui_base、gui_dialogs 這幾層。"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import messagebox

from .gui_base import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403
from .gui_dialogs import _Dialog

__all__ = ["AiDialog"]


class AiDialog(_Dialog):
    """標題列「AI 連線」。"""

    CAN = {"read": "哪一版、有沒有更新、收更新的紀錄。看完你自己決定要不要做",
           "ask": "打開軟體、收更新。每一次都先跳視窗問你",
           "write": "一樣的事，不用每次問；要發佈的還是你自己確認"}
    SEES = "看得到：每個軟體是哪一版、有沒有更新、能不能收、收更新的紀錄。\n" \
           "看不到：卡片上的數字、最近一筆、你什麼時候打開過什麼。路徑、使用者名稱、信箱會先遮掉。\n" \
           "「畫面停頓」的紀錄平常也不給：要你在體檢裡自己打開才有，24 小時自動關。\n" \
           "只連這台電腦（127.0.0.1），每次打開都換一把新的鑰匙；關掉 Yeep Hub 就斷。"

    def __init__(self, win):
        super().__init__(win, "AI 連線", "600x620", attr="ai_dlg")
        self.top.minsize(px(win, 420), px(win, 320))
        t, f, owner = self.t, self.f, win.hub.ai_owner
        # 開關
        fr = self.row_frame(0, t["surface2"])
        Para(fr, text="讓 Claude 連上 Yeep Hub", font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(row=0, column=1, sticky="w")
        self.state = Para(fr, text="", font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w", justify="left", wraplength=400)
        self.state.grid(row=1, column=1, sticky="ew")
        self.toggle = Switch(fr, win, win.ai is not None, command=self.on_toggle, bg=t["surface2"])
        self.toggle.grid(row=0, column=2, rowspan=2, sticky="e", padx=(px(win, 12), 0))
        # 能做什麼
        self.perm = tk.StringVar(value=win.hub.ui_get("ai_perm", "read") if owner else "read")
        fr = self.row_frame(1, t["surface2"])
        Para(fr, text="可以做什麼", font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(row=0, column=1, sticky="w")
        self.radios = []
        for i, key in enumerate(("read", "ask", "write") if owner else ("read",)):        # 不是擁有者的電腦：只有「只能看」，不列不能選的
            rb = Check(fr, win, PERM_TEXT[key], self.perm, value=key, command=lambda: win.ai_set_perm(self.perm.get()), bg=t["surface2"])
            rb.grid(row=1 + 2 * i, column=1, sticky="w", pady=(px(win, 6), 0))
            Para(fr, text=self.CAN[key], font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w", justify="left", wraplength=400).grid(
                row=2 + 2 * i, column=1, sticky="ew", padx=(px(win, 30), 0))
            self.radios.append(rb)
        if not owner:
            Para(fr, text="這台不是擁有者的電腦：AI 不能打開軟體、不能收更新。", font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w",
                 justify="left", wraplength=400).grid(row=3, column=1, sticky="ew", pady=(px(win, 6), 0))
        # 怎麼連：連過的收起來
        known = self.desk_ok()
        self.folds.setdefault("how", not known)
        body = self.fold(2, "怎麼讓 Claude 認得 Yeep Hub（做一次就好）", "how")
        fr = self.row_frame(0, t["surface2"], host=body)
        Para(fr, text="用哪一個就按哪一個。", font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w").grid(row=0, column=1, sticky="w")
        fl = Flow(fr, t["surface2"], hgap=8, vgap=8)
        fl.grid(row=1, column=1, sticky="ew", pady=(px(win, 6), 0))
        fl.add(Btn(fl, win, "加進 Claude Desktop", command=self.on_desktop))
        fl.add(Btn(fl, win, "複製 Claude Code 指令", command=self.on_code))
        self.note = Para(fr, text="", font=f.small, fg=t["sub"], bg=t["surface2"], anchor="w", justify="left", wraplength=400)
        self.desk = Para(fr, text="", font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w", justify="left", wraplength=400)
        self.desk.grid(row=3, column=1, sticky="ew", pady=(px(win, 6), 0))
        # 看得到什麼
        body = self.fold(4, "Claude 看得到什麼、看不到什麼", "sees")
        fr = self.row_frame(0, t["surface2"], host=body)
        Para(fr, text=self.SEES, font=f.small, fg=t["sub"], bg=t["surface2"], anchor="w", justify="left", wraplength=400).grid(
            row=0, column=1, sticky="ew")
        # 最近做了什麼
        body = self.fold(6, "最近 AI 做了什麼", "log")
        fr = self.row_frame(0, t["surface2"], host=body)
        self.log = Para(fr, text="", font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w", justify="left", wraplength=400)
        self.log.grid(row=0, column=1, sticky="ew")
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self._seen_job = None
        self.refresh()

    def say(self, text):
        """按了「加進…」「複製…」之後的那一句：有字才佔一行。"""
        self.note.configure(text=text)
        self.note.grid(row=2, column=1, sticky="ew", pady=(px(self.win, 8), 0))
        if not self.folds.get("how"):
            self._fold_bodies[0].flip()
        self._queue_fit()

    def refresh(self):
        win = self.win
        try:
            if not self.top.winfo_exists():
                return
            on = win.ai is not None
            self.hero("", "Claude 看得到 Yeep Hub" if on else "Claude 看不到 Yeep Hub", "good" if on else "text")
            self.sub.configure(text=self.seen_text() if on else "打開以後，在 Claude 裡問「哪些可以更新」「上次為什麼沒收成」，它就看得到。")
            self.state.configure(text=f"已開啟（{PERM_TEXT.get(win.ai.perm, '只能看')}）。關掉 Yeep Hub 就斷，下次打開會自己接上。" if on else
                                 "關著。只有你能打開，Claude 不能自己開。")
            if self.toggle.on != on:
                self.toggle.on = on
                self.toggle.draw()
            rows = [f"{time.strftime('%H:%M', time.localtime(ts))}　{text}" for ts, text in win.ai_events[-8:]]
            self.log.configure(text="\n".join(rows) or "還沒有")
            self.desk.configure(text=self.desk_text())
            self._queue_fit()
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
            return ("還沒有 Claude 連進來。\nClaude Desktop：完全結束再打開，開一個新對話問 Yeep Hub 的事。Claude Code：重開一次。")
        return f"Claude 最後一次連進來：{_ago(ts) or '剛剛'}" + (f"（{AI_TOOL_TEXT.get(ai.last_what, ai.last_what)}）" if ai.last_what else "")

    @staticmethod
    def desk_ok():
        from .ai import mcp_server as MS
        try:
            return bool(MS.desktop_has_us())
        except Exception:  # noqa: BLE001 — 讀不到設定不影響這個視窗
            return False

    def desk_text(self):
        if self.desk_ok():
            return "Claude Desktop 的設定：有 Yeep Hub ✓"
        if self.win.hub.ui_get("ai_desktop_added", False):
            return "Claude Desktop 的設定：沒有 Yeep Hub 了（可能被 Claude Desktop 蓋掉）——按「加進 Claude Desktop」再加一次"
        return "Claude Desktop 的設定：還沒有 Yeep Hub（要用 Claude Desktop 的話按「加進 Claude Desktop」）"

    def on_toggle(self, _on=None):
        # 記住你上次是開著還是關著（v0.11.0）：開著的話，下次打開 Yeep Hub 自動開
        if self.win.ai is not None:
            self.win.ai_stop()
            self.win.hub.ui_set("ai_auto", False)
        else:
            self.win.ai_start()
            self.win.hub.ui_set("ai_auto", True)
        self.refresh()

    def on_desktop(self, running=None):
        """加進 Claude Desktop（v0.10.0）：Claude Desktop 開著的時候會把設定存回去、蓋掉剛加的，
        所以先看它是不是開著；開著就請你先完全結束它。寫完再讀一次確認。"""
        from .yeep_core import mcpconfig as MC
        self.say("先看看 Claude Desktop 是不是開著…")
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
                self.say("沒有加：先完全結束 Claude Desktop，再按一次「加進 Claude Desktop」。")
                return False
        return self._desktop_add()

    def _desktop_add(self):
        from .ai import mcp_server as MS
        try:
            path = MS.add_to_desktop_config()
        except Exception as e:  # noqa: BLE001
            self.say(f"沒有加進去：{e}")
            return False
        self.win.hub.ui_set("ai_desktop_added", True)
        self.say(f"已加進 {path}，也再讀了一次確認在裡面 ✓（原本的設定備份成 .bak）。\n"
                 "現在打開 Claude Desktop：設定 → 桌面應用程式 會看到 yeep-hub「執行中」，"
                 "開一個新對話問 Yeep Hub 的事就好。")
        self.refresh()
        return True

    def on_code(self):
        from .ai import mcp_server as MS
        try:
            self.win.root.clipboard_clear()
            self.win.root.clipboard_append(MS.claude_code_command())
            self.say("已複製：貼到終端機執行一次，Claude Code 就會看到 Yeep Hub。")
        except tk.TclError as e:
            self.say(f"沒有複製：{e}")

    def close(self):
        if getattr(self, "_seen_job", None) is not None:
            try:
                self.top.after_cancel(self._seen_job)
            except tk.TclError:
                pass
            self._seen_job = None
        super().close()
        self.perm = None        # 在畫面執行緒放掉（Tk 的變數不能在別的執行緒被回收）
