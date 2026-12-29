"""主視窗裡和「收更新」有關的方法（擁有者的電腦）：收一個、一個一個收、排隊、兩邊互相提醒。

v0.36.0 從 gui.py 的 HubWindow 拆出來（mixin）。只 import gui_base、gui_dialogs、gui_cards，不能 import gui。"""
from __future__ import annotations

import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from . import ROOT, __version__, config, estimate, procs, sources, textfix
from .hub_util import PUSHED
from .gui_base import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403
from .gui_cards import *  # noqa: F401,F403

__all__ = ["ReceiveMixin"]


class ReceiveMixin:
    """主視窗裡和「收更新」有關的方法（擁有者的電腦）：收一個、一個一個收、排隊、兩邊互相提醒。
    HubWindow 會繼承這個類別；這裡的方法照舊用 self.hub、self.cards…（v0.36.0 從 gui.py 搬出來，內容沒改）。"""

    def receive_remind_at(self):
        try:
            return float(self.hub.ui_get("receive_remind_at") or 0) or None
        except (TypeError, ValueError):
            return None

    def set_receive_remind(self, at):
        self.hub.ui_set("receive_remind_at", at)
        self.schedule_receive_remind()
        if at:
            self.show_flash(time.strftime("%m/%d %H:%M", time.localtime(at)) + " 提醒你收更新（到時間只提醒，按開始才收）",
                            force=True)
        else:
            self.show_flash("收更新的提醒取消了", force=True)

    def ask_receive_remind(self, answer=None, now=None):
        text = ask_text(self, "幾點提醒你收更新？", "例如 23:00（今天已經過了就是明天）。到時間 Yeep Hub 只會提醒你、"
                                               "打開「收更新」讓你勾，按「開始」才收；不會自己收、不會自己發佈。",
                        "23:00", max_len=8, answer=answer)
        hhmm = parse_hhmm(text) if text else None
        if not hhmm:
            if text and answer is None:          # 測試直接給答案時不跳視窗
                messagebox.showinfo(self.hub.name, f"看不懂「{text}」：請寫成 23:00 這樣", parent=self.root)
            return None
        at = next_time(hhmm, now)
        self.set_receive_remind(at)
        return at

    def schedule_receive_remind(self, now=None):
        """排一次 after 到提醒的時間（不輪詢）。已經過了：12 小時內就馬上提醒，太久就清掉。"""
        job = getattr(self, "_remind_job", None)
        if job is not None:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
            self._remind_job = None
        at = self.receive_remind_at()
        if not at or self._closed or not self.hub.owner_mode:
            return None
        left = at - (now or time.time())
        if left <= -self.REMIND_LATE_S:
            self.hub.ui_set("receive_remind_at", None)
            return None
        self._remind_job = self.root.after(int(max(0, left) * 1000), self.receive_remind)
        return max(0, left)

    def receive_remind(self):
        self._remind_job = None
        self.hub.ui_set("receive_remind_at", None)
        n = self.pending_count()
        if not n:
            self.show_flash("到了排好的收更新時間，但現在沒有等你收的版本", force=True)
            return False
        text = f"到了排好的收更新時間：{n} 個等你收。"
        self.set_notice(text, [("開始收…", lambda: (self.set_notice(None), self.show_window(),
                                                 self.open_receive_batch()), "owner"),
                               ("晚 1 小時", lambda: (self.set_notice(None),
                                                    self.set_receive_remind(time.time() + 3600)), "secondary"),
                               ("不用", lambda: self.set_notice(None), "ghost")])
        if self.hidden():
            self.notify("收更新", text + "點這裡打開 Yeep Hub")
        return True

    # ---- 標題列 ----
    def _queue_header(self):
        if self._closed:
            return
        if self.resizing:
            self._stretch_header()           # 拖曳中：漸層先拉長蓋滿，停下來再整個重畫
            self.defer("header", self._queue_header)
            return
        if self._header_job:
            return
        self._header_job = self.root.after(30, self._header_tick)

    def open_receive_check(self):
        """收更新前檢查（v0.9.1，擁有者）：GitHub ＋ 這台電腦，和 Claude 跑的 tools/check_receive.py 同一套判斷。"""
        if not self.hub.show_owner:
            return None
        if getattr(self, "check_dlg", None) is not None:
            self.check_dlg.close()
        self.check_dlg = ReceiveCheckDialog(self)
        return self.check_dlg

    def watch_receiving(self):
        """另一邊正在收更新：10 秒後再看一次紀錄檔（只讀這台電腦的一個小檔，不連網）；收完那次會重畫卡片、說一聲，然後就不再看。
        沒有人在收就什麼都不排（不常駐、不輪詢）。"""
        if self._mark_job or self._closed or not self.hub.owner_mode:
            return
        if self.hub.receiving_now():
            self._mark_job = self.root.after(self.MARK_WATCH_MS, self._mark_tick)

    def _mark_tick(self):
        self._mark_job = None
        self.refresh_data()

    # ---- 一個一個收（v0.8.0）：還沒收的新版照卡片順序，收完一個問要不要收下一個 ----
    def receive_cards(self):
        """等你收的卡片：等最久的排前面（v0.10.0，免得某個軟體的 pending 一直卡著），一樣久的照畫面上的順序；只改規則的排最後（v0.55.0）；
        不是擁有者 → []。"""
        if not self.hub.show_owner:
            return []
        order = [a["id"] for _g, _l, apps in self.groups()[0] for a in apps]
        order += [aid for aid in self.cards if aid not in order]
        cards = [self.cards[aid] for aid in order if aid in self.cards and has_pending(self.cards[aid].v)]
        now = time.time()
        return sorted(cards, key=lambda c: (bool(c.v.get("rules_only")), -(now - (c.v.get("pending_since") or now))))

    def receive_text(self):
        cards = self.receive_cards()
        if not cards:
            return ""
        names = "、".join(f"{c.app['name']} v{(c.v.get('pending') or {}).get('version')}" for c in cards[:4])
        return f"還有 {len(cards)} 個新版沒收：{names}" + ("…" if len(cards) > 4 else "")

    def receive_next(self, chain=True):
        """「一個一個收」：找第一個雲端測試過了、可以收的，捲過去、照常問你要不要收（一樣一次一個）。
        回傳那張卡片；沒有可以收的回傳 None（雲端還沒過的會說原因）。"""
        cards = self.receive_cards()
        ready = [c for c in cards if c.v.get("can_receive") and not c.busy]
        if not ready:
            if cards:
                c = cards[0]
                self.show_flash(f"{c.app['name']} 還不能收：{c.v.get('receive_note') or '雲端測試還沒通過'}", force=True)
            else:
                self.show_flash("沒有等你收的新版", force=True)
            return None
        card = ready[0]
        self._receive_chain = bool(chain)
        self.jump_to(card.app["id"])
        self.start_receive(card)
        return card

    # ---- 一次選好、照順序收（v0.9.0）：開始前勾一次，之後只在有一個沒發佈時停下來 ----
    def open_receive_batch(self):
        """「一個一個收」：先列出要收哪幾個、各要多久，勾好按一次開始。不是擁有者 → None。"""
        if not self.hub.show_owner:
            return None
        if self.receive_dlg is not None:
            self.receive_dlg.top.lift()
            return self.receive_dlg
        self.receive_dlg = ReceiveBatchDialog(self)
        return self.receive_dlg

    def start_batch(self, ids, probe=None):
        """照順序收 ids（你在小視窗勾的；那一次就是確認）：一次一個，每個跑完視窗 20 秒自己關、接著下一個；
        有一個沒發佈就停，後面的不收。先問一次有沒有網路。"""
        ready = [aid for aid in ids if aid in self.cards and self.cards[aid].v.get("can_receive")
                 and not self.cards[aid].busy]
        if not ready:
            return False
        self._batch, self._batch_total, self._receive_chain = list(ready), len(ready), True
        self._batch_results, self._batch_t0 = [], time.time()       # 跑完給總結（v0.10.0）

        def after_probe(_card, res, _err):
            online, testing = res or (False, False)
            if online and testing:
                def stop():
                    self._batch, self._receive_chain, self._batch_results = [], False, []
                dlg = self.ask_busy_pc(ready, self._batch_next)
                dlg.on_leave = stop               # 沒有選「現在就收」：這一批先不收
                return
            if online:
                self._batch_next()
                return
            self._batch, self._receive_chain, self._batch_results = [], False, []
            self.show_flash("現在連不上網路，收不了：連上網路後再按一次「一個一個收」", force=True)
        self.run_bg(None, lambda: self._before_receive(ready, probe), after_probe)
        return True

    def _batch_next(self):
        while self._batch:
            aid = self._batch.pop(0)
            card = self.cards.get(aid)
            if card is None or not card.v.get("can_receive"):
                if card is not None:
                    self._batch_results.append({"app": aid, "name": card.app["name"], "state": "skip",
                                                "version": (card.v.get("pending") or {}).get("version"),
                                                "text": card.v.get("receive_note") or "現在收不了，跳過"})
                continue
            n = self._batch_total - len(self._batch)
            if self.wall is None:
                self.jump_to(aid)
            elif self.side_aid is not None:                # 封面牆：看總覽，正在收的、下一個、收好的都在同一塊（v0.75.0；以前每收一個就跳去那個軟體的詳細）
                self.hide_detail()
            self.show_flash(f"收第 {n}／{self._batch_total} 個：{card.app['name']}", force=True)
            self._run_receive(card, batch=True)
            return card
        self._receive_chain = False
        self.show_flash(f"選的 {self._batch_total} 個都收好了", force=True)
        self.batch_summary()
        return None

    def _batch_done(self, card, ok):
        if not ok:
            left = list(self._batch)
            self._batch, self._receive_chain = [], False
            for aid in left:
                c = self.cards.get(aid)
                self._batch_results.append({"app": aid, "name": c.app["name"] if c else aid, "state": "stop",
                                            "version": ((c.v.get("pending") if c else None) or {}).get("version"),
                                            "text": f"沒有收：{card.app['name']} 沒發佈，後面的先停下來"})
            self.show_flash(f"{card.app['name']} 沒有發佈，" + (f"後面的 {len(left)} 個先不收" if left else "停下來了")
                            + ("：原因在右邊" if self.wall is not None else "：原因寫在那張卡片上"), secs=12, force=True)
            self.batch_summary()
            return
        if self._batch:
            self._job_chain = self.root.after(800, self._chain_tick)
        else:
            self._receive_chain = False
            self.show_flash(f"選的 {self._batch_total} 個都收好了", force=True)
            self.batch_summary()

    def batch_summary(self):
        """「一個一個收」跑完（或中途停下來）：一個畫面看完哪幾個發佈了、哪個停在哪、花多久（v0.10.0）。"""
        results = list(getattr(self, "_batch_results", None) or [])
        self._batch_results = []
        if not results:
            return None
        total = time.time() - (getattr(self, "_batch_t0", None) or time.time())
        if self.hidden():                  # 整批在背景收完：只跳一個總結通知，點了打開 Yeep Hub（v0.14.0）
            self.notify("一個一個收", batch_note(results, total), app=batch_note_app(results),
                        open_log=any(r["state"] == "fail" for r in results))
        if self.summary_dlg is not None:
            self.summary_dlg.close()
        self.summary_dlg = BatchSummaryDialog(self, results, total)
        return self.summary_dlg

    # ---- 篩選、排序、分組、排版 ----
    def _queue_layout(self):
        if self._layout_job or self._closed:
            return
        if self.defer("layout", self._queue_layout):
            return
        self._layout_job = self.root.after(60, self._relayout_cols)

    def _flush_recv(self, timer=False):
        """背景收更新的進度（v0.19.0）：測試一秒印好幾百行，每一行都改卡片的字、重畫動態島，視窗就來不及捲動（2026-12-15 影片：捲動一頓一頓）。
        所以每個軟體只留最後一行、最多 RECV_UI_MS 更新一次；字沒變就不動畫面。"""
        if timer:
            self._recv_job = None
        elif self._recv_job is not None:
            return                                         # 已經排了一次：到時間一起更新
        wait = self.RECV_UI_MS / 1000 - (time.monotonic() - self._recv_last)
        if wait > 0 and self._recv_pending:
            self._recv_job = True                          # 排的時候先佔位（_later 是一次性的）
            self._later(int(wait * 1000) + 1, lambda: self._flush_recv(timer=True))
            return
        pending, self._recv_pending = self._recv_pending, {}
        if not pending:
            return
        self._recv_last = time.monotonic()
        island = False
        for card, text in pending.items():
            card = self.live_card(card)
            try:
                if not (card.winfo_exists() and card.busy):
                    continue
            except tk.TclError:
                continue
            text = plain_progress(text, card.recv_step(text))
            if text == card.recv_line:
                continue
            card.recv_line = text
            act = "收更新：" + text[:60]
            if act != card.activity:
                card.activity, island = act, True
            card.show_receiving()                           # 「收更新」那顆、「待收」那一行、上緣那條（v0.57.0：不再多一行把下面的卡片往下推）
        self.update_tray_tip()                              # 一樣的字 tray 自己不送（v0.14.0）
        if island:
            self.island_changed()

    def start_receive(self, card, from_queue=False, probe=None, by_ai=False):
        card = self.live_card(card)
        pend = card.v.get("pending") or {}
        aid = card.app["id"]
        bg, why_not = self.hub.receive_in_background(aid, confirmed=not by_ai)
        how = ("會在背景收（不開視窗；和雙擊收更新.bat 一樣：確認雲端測試、在這台電腦測試、發佈），"
               "進度寫在卡片上，跑完跳通知。" if bg else
               "會開一個新視窗跑收更新（和雙擊收更新.bat 一樣：確認雲端測試、在這台電腦測試、發佈）。"
               + (f"\n（{why_not}）" if why_not and sys.platform.startswith("win") else ""))
        if pend.get("ci_state") == "no_cloud":     # v0.29.0：先講清楚這一版會怎麼收，視窗才不會突然跳出來
            lo, hi, _b = card.v.get("receive_time") or (None, None, "")
            how += ("\n\n這一版沒有跑雲端測試：收更新會開視窗、在這台電腦跑完整測試"
                    + (f"（{estimate.fmt_range(lo, hi)}）" if lo is not None else "（Tallomi 約 20 分鐘）")
                    + "，開始前要你在視窗裡按 Y。")
        if not messagebox.askokcancel(self.hub.name, f"收 {card.app['name']} v{pend.get('version')}？\n" + how,
                                      parent=self.root):
            return
        if from_queue and self.notice_state and self.notice_state.get("queue"):
            self.set_notice(None)

        def after_probe(card, res, _err):
            online, testing = res or (False, False)
            card.recv_note = ""
            card.show_receiving()
            if not online or testing:
                card.hold_h = 0                         # 這次先不收：下次開始再量
            if online and testing:                      # 這台電腦正在跑別的測試（v0.57.0）
                self.ask_busy_pc([aid], lambda: self._run_receive(card, by_ai=by_ai))
                return
            if online:
                self._run_receive(card, by_ai=by_ai)
                return
            # 沒有網路：收更新要連 GitHub，先排隊（v0.6.0）
            if messagebox.askyesno(self.hub.name, f"現在連不上網路，收不了 {card.app['name']}。\n\n"
                                   "要先排隊嗎？連上網路後打開 Yeep Hub（或按「檢查更新」），上面會提醒你一鍵收。\n"
                                   "（不會在背景自己收：發佈前一定要你自己確認。）", parent=self.root):
                self.hub.queue_receive(aid, pend.get("version"))
                card.say("已排隊：連上網路後會提醒你")
                self.after_change(card)

        card.hold_h = card.measure_pend()       # 按下去那一刻「待收」那一塊多高：收的時候不比它矮（v0.61.0）
        self._recv_note(card, "先看看網路…")
        self.run_bg(card, lambda: self._before_receive([aid], probe), after_probe)

    # ---- 這台電腦正在跑別的測試（v0.57.0）----
    # 2026-12-24：Magic Tool 沒收成，因為同一段時間 Tallomi 的測試在同一台電腦上跑，量到的速度慢 5.4 倍
    PAUSES_RUNNER = ("tallomi",)          # 它自己的收更新會先請那個測試暫停（tools/receive_update.py 的 RunnerAside）：不用問
    RUNNER_EVERY_MS = 60 * 1000           # 你按了「等它跑完再提醒我」才開始看，跑完、關掉、超過 3 小時就停
    RUNNER_GIVE_UP_S = 3 * 3600
    _runner_wait = None

    @staticmethod
    def _recv_note(card, text):
        """收更新開始：字寫在「待收」那一行；上一次的訊息清掉但留著那一行，卡片不變高。"""
        if card.pend_lbl is not None and not card.receiving_text():
            card._pend_lines = max(card._pend_lines, str(tk.Label.cget(card.pend_lbl, "text")).count("\n") + 1)
        card.recv_note, card._step = text, None
        if str(card.msg.cget("text")).strip():
            card.msg.configure(text="\u3000")        # 全形空白：和中文字一樣高

    def _before_receive(self, ids, probe=None):
        """(連得上網路嗎, 這台電腦正在跑別的測試嗎)。在背景執行緒跑。"""
        online = self.hub.online(probe)
        return online, bool(online and any(i not in self.PAUSES_RUNNER for i in ids) and procs.tests_running())

    def ask_busy_pc(self, ids, go):
        if self.busy_dlg is not None:
            self.busy_dlg.close()
        self.busy_dlg = BusyPcDialog(self, "、".join(self.hub._name(i) for i in ids), go, lambda: self.wait_for_tests(ids))
        return self.busy_dlg

    def wait_for_tests(self, ids, quiet=False):
        started = self._runner_wait is None
        self._runner_wait = {"ids": list(ids), "t": time.time()}
        if not quiet:
            self.show_flash("好，那邊的測試跑完會提醒你", secs=8, force=True)
        if started:
            self._later(self.RUNNER_EVERY_MS, self._runner_tick)

    def _runner_tick(self):
        if self._closed or self._runner_wait is None:
            return

        def done(_card, running, err):
            st = self._runner_wait
            if self._closed or st is None:
                return
            if running and not err and time.time() - st["t"] < self.RUNNER_GIVE_UP_S:
                self._later(self.RUNNER_EVERY_MS, self._runner_tick)
                return
            late = time.time() - st["t"] >= self.RUNNER_GIVE_UP_S
            if not late and self._not_yet(st["ids"]):          # 正在收別的、那一版的雲端還在跑：等都好了才說「可以收」
                self._later(self.RUNNER_EVERY_MS, self._runner_tick)
                return
            self._runner_wait = None
            self.tests_finished(st["ids"], still=bool(running))
        self.run_bg(None, procs.tests_running, done)

    def _not_yet(self, ids):
        """現在說「可以收」會跟畫面上別的字矛盾嗎（v0.66.0）：一次只收一個，所以有任何一個正在收就還不行。"""
        if any(c.busy and (c.bg_receiving or c.recv_note) for c in self.cards.values()) or self.hub.receiving_now():
            return True
        return any(((self.cards[i].v or {}).get("pending") or {}).get("ci_state") == "running" for i in ids if i in self.cards)

    def _hide_ready(self):
        """開始收任何一個：上面那條「現在可以收 …」先拿掉，收完再提醒（v0.66.0）。"""
        st = self.notice_state or {}
        if not st.get("ready"):
            return
        self.set_notice(None)
        return st["ready"]

    def tests_finished(self, ids, still=False):
        """只提醒，不自己收（第 26 條）。"""
        ids = [i for i in ids if i in self.cards and self.cards[i].v.get("can_receive") and not self.cards[i].busy]
        if not ids:
            return None
        names = "、".join(self.hub._name(i) for i in ids)
        text = (f"別的測試跑了 3 小時還沒完，先不等了。要收 {names} 的話可以直接按" if still
                else f"這台電腦上的測試跑完了，現在可以收 {names}")

        def go():
            self.set_notice(None)
            self.start_receive(self.cards[ids[0]]) if len(ids) == 1 else self.open_receive_batch()
        self.set_notice(text, [("收更新", go, "primary"), ("稍後", lambda: self.set_notice(None), "ghost")])
        self.notice_state["ready"] = list(ids)
        if self.hidden():
            self.notify("收更新", text, app=ids[0])
        return text

    # ---- 剛收完（v0.58.0）：寫在原本「待收」的位置，過一會兒再收掉 ----
    FINISHED_MS = 60 * 1000
    FINISHED_MAX_S = 300              # 滑鼠一直在動也最多留這麼久
    FINISHED_HOLD = 170               # 那一塊本來就很高（展開重點）：不硬撐，照自己的高度（× 螢幕縮放）

    def show_finished(self, card, version, secs, panel_h=0, window=False):
        if panel_h > self.FINISHED_HOLD * self.ui_scale():
            panel_h = 0
        d = self.recv_done[card.app["id"]] = {"version": version, "secs": secs, "h": panel_h, "window": window, "t": time.time()}
        self._later(self.FINISHED_MS, lambda: self._finished_tick(card.app["id"], d))

    def _finished_tick(self, aid, d, at=None):
        """收掉的時候卡片會變矮：你正在這個視窗裡動滑鼠就先等一下，不要剛好在你要按的時候跳。"""
        if self._closed or self.recv_done.get(aid) is not d:
            return
        now = self._pointer_inside()
        if now is not None and now != at and time.time() - d["t"] < self.FINISHED_MAX_S:
            self._later(3000, lambda: self._finished_tick(aid, d, now))
            return
        self.clear_finished(aid)

    def _pointer_inside(self):
        """滑鼠在視窗裡的哪裡；不在、或視窗藏起來 → None。"""
        try:
            if self.hidden():
                return None
            x, y = self.root.winfo_pointerxy()
            x0, y0 = self.root.winfo_rootx(), self.root.winfo_rooty()
            return (x, y) if 0 <= x - x0 < self.root.winfo_width() and 0 <= y - y0 < self.root.winfo_height() else None
        except tk.TclError:
            return None

    def clear_finished(self, aid):
        if self.recv_done.pop(aid, None) is None:
            return
        card = self.cards.get(aid)
        if card is not None:
            if not str(card.msg.cget("text")).strip():        # 收的時候留著撐高度的空白行
                card.say("")
            card.refresh_if_changed(self.hub.view(card.app))

    def _run_receive(self, card, batch=False, by_ai=False):
        card = self.live_card(card)
        pend = card.v.get("pending") or {}
        gained = [notes[0] for _v, _d, notes in sources.pending_versions(pend, (card.v.get("published") or {}).get("version")) if notes]      # 總結要寫這次多了什麼
        gained = [sources.pending_line(pend)] + gained[1:] if gained else []

        def done(card, res, err):
            card.bg_receiving = False
            card.recv_line = card.recv_note = ""
            card.recv_t0 = None
            card._pend_lines = 1
            panel_h = card.measure_pend()
            card.hold_h = 0
            self.update_tray_tip()
            if err:
                card.say(f"收更新沒有完成：{err}", error=True)
            else:
                ok, secs = res
                why = ((self.hub.last_receive(card.app["id"]) or {}).get("why") or {}) if not ok else {}
                window = card.app["id"] in self.hub.window_left
                if ok:
                    self.show_finished(card, pend.get("version"), secs, panel_h, window)
                else:
                    card.fail_ver = pend.get("version")
                    card.say(f"v{pend.get('version')} 沒有發佈：{why.get('title') or '原因在收更新視窗最後幾行'}"
                             + ("　（按「看紀錄」看最後幾行）" if why else "")
                             + ("　（收更新視窗還開著，看完可以關掉）" if window else ""), error=True)
                asked = card.app["id"] in self.call_me      # 進度視窗按了「好了再叫我」（v0.68.0）
                self.call_me.discard(card.app["id"])
                if asked or self.hidden() and not batch:    # 藏在背景時：跳 Windows 通知（v0.11.0）；整批收的最後只跳一個總結（v0.14.0）
                    self.notify("收更新", f"{card.app['name']} v{pend.get('version')} "
                                + ((PUSHED if (self.hub.last_receive(card.app["id"]) or {}).get("pushed") else "已發佈") + (f"：{gained[0]}" if gained else "") if ok else f"沒有發佈：{why.get('title') or '看卡片'}"),
                                app=card.app["id"], open_log=not ok, notes=ok)             # 收好了：點了看這次多了什麼（v0.81.0）
                self.hub.unqueue_receive(card.app["id"])
            self.after_change(card)
            self._safely(self.after_publish_news)       # 兩個 launcher：打開的是另外裝的那一份，接著更新它（v0.92.0）
            self.check_queue()
            if batch:
                ok = bool(not err and res and res[0])
                why = ((self.hub.last_receive(card.app["id"]) or {}).get("why") or {}) if not ok else {}
                self._batch_results.append({
                    "app": card.app["id"], "name": card.app["name"], "state": "ok" if ok else "fail",
                    "version": pend.get("version"), "secs": (res[1] if res else None), "gained": gained if ok else [],
                    "text": (f"沒有完成：{err}" if err else why.get("title") or "沒有發佈"),
                    "next": why.get("next", "")})
                self._batch_done(card, ok)
            else:
                self._chain_next(not err and res and res[0])

        aid = card.app["id"]
        self.recv_done.pop(aid, None)
        bg, _why = self.hub.receive_in_background(aid, confirmed=not by_ai)
        on_line = (lambda text: self.q.put(("recvline", card, text))) if bg else None
        kw = {"auto_close": True} if batch else {}
        if bg:
            kw.update(background=True, on_line=on_line)
        if not by_ai:
            kw["confirmed"] = True          # 你在 Yeep Hub 按了確定（或「一個一個收」的開始）：收更新程式不用再問（v0.13.0）
        if not card.hold_h:                     # 一個一個收、排隊的：沒有經過 start_receive
            card.hold_h = card.measure_pend()
        card.bg_receiving = bool(bg)
        card.recv_t0 = time.time()
        left = [i for i in self._hide_ready() or [] if i != aid]
        if left:
            self.wait_for_tests(left, quiet=True)
        self._recv_note(card, "在背景跑，跑完跳通知" if bg else "在收更新視窗裡跑，跑完這裡會更新")
        self.run_bg(card, lambda: self.hub.receive(aid, **kw), done)
