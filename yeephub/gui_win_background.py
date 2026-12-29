"""主視窗裡和「在背景開著」有關的方法：右下角圖示、通知、自動檢查、新版一發佈就通知、自動更新、關掉時更新。

v0.36.0 從 gui.py 的 HubWindow 拆出來（mixin）。只 import gui_base、gui_dialogs、gui_cards，不能 import gui。"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from . import ROOT, __version__, sources
from .yeep_core import receivemark as RM
from .gui_base import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403
from .gui_cards import *  # noqa: F401,F403

__all__ = ["BackgroundMixin"]


class BackgroundMixin:
    """主視窗裡和「在背景開著」有關的方法：右下角圖示、通知、自動檢查、新版一發佈就通知、自動更新、關掉時更新。
    HubWindow 會繼承這個類別；這裡的方法照舊用 self.hub、self.cards…（v0.36.0 從 gui.py 搬出來，內容沒改）。"""

    def summon(self):
        """全域快捷鍵：把 Yeep Hub 叫到前面，打開指令面板。"""
        if not self.show_window():
            return
        self.open_palette()

    def show_window(self):
        """叫出視窗（縮在工作列、藏起來、被別的視窗蓋住都一樣）。回傳成功了嗎。"""
        try:
            if self.minibar is not None:
                self.close_minibar()
            self.root.deiconify()
            self.zoom_like_last_time()                     # 開機時藏在背景：第一次叫出來才放到最大（v0.73.0）
            self.root.lift()
            self.root.attributes("-topmost", True)
            self._later(300, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
            self._later(600, self.tell_auto_updated)       # 你不在的時候自動更新了什麼（v0.34.0）
            self._later(900, self.tell_new_apps)           # 清單多了什麼軟體（v0.44.0）
            self._later(700, self.maybe_welcome)           # 開機那次藏在背景：第一次叫出來才帶你做（v0.35.0）
            return True
        except tk.TclError:
            return False

    def tell_auto_updated(self):
        """自動更新裝好之後，你第一次看到 Yeep Hub 時：那張卡片寫「這版改了什麼」，動態島說一句。每一版只說一次。"""
        if self._closed or self.hidden():
            return []
        done = self.hub.auto_updated_unseen()
        if done and self.wall is not None and not self.notice_state:
            self._auto_notice(done)
            return done
        for aid, _name, ver, notes in done:
            card = self.cards.get(aid)
            if card is not None and not card.busy:
                card.say(f"已自動更新到 v{ver}" + ("，這版改了：\n" + "\n".join("・" + n for n in notes[:3]) if notes else ""))
        if done:
            self.show_flash("已自動更新：" + "、".join(f"{n} v{v}" for _a, n, v, _x in done) + "（卡片上有這版改了什麼）",
                            secs=10, force=True)
        return done

    def _auto_notice(self, done):
        """首頁是封面牆（v0.83.0）：上面一條寫自動換了哪幾個，旁邊就看得到各多了什麼（以前說「卡片上有」，封面牆上沒有卡片）。"""
        bye = lambda: self.set_notice(None)
        if len(done) == 1:
            aid, name, ver, notes = done[0]
            self.set_notice(f"{name} 自動更新到 v{ver} 了" + (f"：{sources.brief(notes[0], 40)}。" if notes else "。"),
                            ([("多了什麼", lambda: (bye(), self.open_notes(aid)), "primary")] if notes else []) + [("知道了", bye, "flat" if notes else "primary")])
            return
        names = "、".join(n for _a, n, _v, _x in done[:4]) + (f" 等 {len(done)} 個" if len(done) > 4 else "")
        self.set_notice(f"不在的時候自動更新好了：{names}。點名字看多了什麼。",
                        [(n, lambda a=a: self.open_notes(a), "flat") for a, n, _v, notes in done[:3] if notes] + [("知道了", bye, "primary")])

    def tell_new_apps(self):
        """清單多了新的軟體（v0.44.0）：動態島說一次它是做什麼的。第一次使用（引導會列全部軟體）只記下來、不說。"""
        if self._closed or self.hidden():
            return []
        got = self.hub.new_apps_untold()
        if got and not self.should_welcome():
            name, line = got[0][1], got[0][2]
            more = f"（另外還有 {len(got) - 1} 個）" if len(got) > 1 else ""
            self.show_flash(f"清單多了新軟體：{name}　{line}{more}", secs=10, force=True)
        return got

    def tray_ok(self):
        return bool(self.tray is not None and self.tray.ok)

    def hidden(self):
        """視窗現在看不到（藏起來、縮在工作列）。"""
        try:
            return self.root.state() in ("withdrawn", "iconic")
        except tk.TclError:
            return False

    def hide_to_background(self, mode=None):
        mode = mode or self.close_mode()
        try:
            if self.palette is not None:
                self.palette.close()
            self.remember_window()
            if mode in ("hide", "tray"):
                self.root.withdraw()
            else:
                self.root.iconify()
        except tk.TclError:
            pass
        self.stalls.stop()                  # 藏起來了：不記畫面停頓，也不再定時醒來（v0.61.0）
        self.bg_watch()

    def bg_watch(self):
        """藏在背景時才排：看一下收更新紀錄，另一邊收完就跳 Windows 通知（v0.11.0，使用者要求）。叫出來就停。
        v0.13.0：不是擁有者也排（硬碟上的 Yeep Hub 更新了就在背景換成新版）。"""
        if self._bg_job is None and not self._closed:
            self._bg_job = self.root.after(self.BG_WATCH_MS, self._bg_tick)

    def _bg_tick(self):
        self._bg_job = None
        if self._closed or not self.hidden():
            return
        if self._safely(self.maybe_restart_self):               # 收了 Yeep Hub 自己的更新：在背景換成新版（v0.13.0）
            return
        self._safely(self._bg_news)
        self.bg_watch()

    def _bg_news(self):
        """另一邊收完了什麼：跳通知，再查一次那幾個。"""
        news = self.hub.receive_news() if self.hub.owner_mode else []
        for aid, text in news:
            self.notify("收更新", text, app=aid, open_log="沒有發佈" in text)
            card = self.cards.get(aid)
            if card is not None:
                card.refresh(self.hub.view(card.app))
        if news:
            ids = {a for a, _t in news}
            self.run_bg(None, lambda: self.hub.refresh(auto=True, only=ids), lambda *_a: self.refresh_cards(changed_only=True))

    def update_tray_tip(self):
        """右下角圖示的提示字（v0.14.0）：背景收更新時是「正在收 X 3/4」，沒在收就是名字。回傳現在的字。"""
        from . import tray as TR
        jobs = [(c.app["name"], getattr(c, "recv_line", "")) for c in self.cards.values()
                if c.busy and getattr(c, "bg_receiving", False)]
        if self._batch_total and getattr(self, "_receive_chain", False) and jobs:
            n = self._batch_total - len(self._batch)
            jobs = [(f"第 {n}／{self._batch_total} 個 {name}", line) for name, line in jobs]
        tip = TR.progress_tip(self.hub.name, jobs)
        if self.tray is not None:
            try:
                self.tray.set_tip(tip)
            except Exception:  # noqa: BLE001 — 提示字改不了不影響收更新
                pass
        return tip

    def notify(self, title, text, app=None, open_log=False, update=False, notes=False):
        """Windows 通知（右下角圖示的氣球）；沒有圖示就在動態島說。回傳有沒有跳通知。
        app／open_log（v0.13.0）：點了通知就打開 Yeep Hub、跳到那張卡片（沒發佈的直接打開「看紀錄」）。
        update（v0.22.0）：點了通知就直接開始更新那個軟體（Windows 的氣球通知放不了按鈕，所以點通知本身＝按「更新」）。
        notes（v0.81.0）：點了通知就打開「改了什麼」，看完那裡就能收。"""
        self._last_note = {"app": app, "log": bool(open_log), "update": bool(update), "notes": bool(notes)}
        if self.tray_ok() and self.tray.notify(f"{self.hub.name}：{title}", text):
            return True
        self.show_flash(text, secs=10, force=True)
        return False

    def on_tray(self, action):
        if action == "balloon":                 # 點了通知（v0.13.0）
            note = self._last_note or {}
            self.show_window()
            aid = note.get("app")
            if aid and aid in self.cards and note.get("notes"):
                self.open_notes(aid)
            elif aid and aid in self.cards:
                self.jump_to(aid)
                card = self.cards[aid]
                if note.get("log"):
                    card.on_receive_log()
                elif note.get("update") and card.v.get("update") and not card.busy:
                    self.start_update(card)          # v0.22.0：點通知＝按「更新」（開著的照舊先問）
            return
        if action == "show":
            self.show_window()
        elif action == "check" and self.hub.owner_mode:
            self.show_window()
            self.open_receive_check()
        elif action == "batch" and self.hub.owner_mode:
            self.show_window()
            self.open_receive_batch()
        elif action == "refresh":
            self.start_refresh(auto=False)
        elif action == "quiet":                    # v0.30.0：右下角圖示 →「1 小時內不要通知新版」＝專注模式 1 小時
            self.focus_off() if self.focus_active() else self.focus_on(1)
        elif action == "quit":
            self.quit_app()

    def check_time(self):
        return parse_hhmm(self.hub.ui_get("auto_check_time", self.CHECK_TIME)) or self.CHECK_TIME

    def check_label(self, key):
        return f"每天 {self.check_time()}" if key == "morning" else dict(self.CHECK_CHOICES).get(key, "")

    def set_check_time(self, text):
        """存每天檢查的時間（12:00、1200、12 都可以）；看不懂 → None，不改。存好就改成「每天」。"""
        hhmm = parse_hhmm(text)
        if not hhmm:
            return None
        self.hub.ui_set("auto_check_time", hhmm)
        self.set_check_every("morning")
        return hhmm

    def ask_check_time(self):
        cur = self.check_time()
        while True:
            text = ask_text(self, "每天幾點檢查更新？", "例如 12:00、8:30、21:15（24 小時制）。Yeep Hub 開著（包括藏在背景）的時候，"
                                                  "每天這個時間檢查一次。", cur, max_len=8)
            if text is None:
                return None
            if self.set_check_time(text):
                return self.check_time()
            messagebox.showinfo(self.hub.name, f"看不懂「{text}」：請寫成 12:00 這樣（0:00～23:59）", parent=self.root)
            cur = text

    def check_every(self):
        """自動檢查更新的設定：1／4／12（小時）、morning、off。舊的 auto_check=False 算 off。"""
        if not self.hub.ui_get("auto_check", True):
            return "off"
        v = str(self.hub.ui_get("auto_check_every", "4"))
        return v if v in dict(self.CHECK_CHOICES) else "4"

    def set_check_every(self, key):
        self.hub.ui_set("auto_check", key != "off")
        if key != "off":
            self.hub.ui_set("auto_check_every", key)
        self.show_flash("自動檢查更新：" + self.check_label(key), force=True)
        self.schedule_auto_check()

    def next_check_secs(self, now=None):
        """離下一次自動檢查還有幾秒；不自動檢查 → None。"""
        key = self.check_every()
        if key == "off":
            return None
        if key == "morning":
            t = time.localtime(now or time.time())
            hh, mm = (int(x) for x in self.check_time().split(":"))
            today = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, hh, mm, 0, 0, 0, -1))
            nxt = today if (now or time.time()) < today else today + 86400
            return max(60, int(nxt - (now or time.time())))
        return int(key) * 3600

    def quick_label(self):
        if not self.hub.quick_on():
            return "不要"
        return dict(self.hub.QUICK_CHOICES)[self.hub.quick_every()]

    def toggle_quick(self):
        on = not self.hub.quick_on()
        self.hub.ui_set("quick_check", on)
        self.show_flash(f"新版一發佈就通知（{self.quick_label()}看一下）" if on else "不再一直看（照「自動檢查更新」的時間查）",
                        force=True)
        self.schedule_quick_check()
        return on

    def set_quick_every(self, key):
        """「⋯」→「新版一發佈就通知」：60／120／300 秒，或 off（v0.22.0）。"""
        if key == "off":
            self.hub.ui_set("quick_check", False)
        else:
            self.hub.ui_set("quick_check", True)
            self.hub.ui_set("quick_every", key)
        self.show_flash("新版一發佈就通知：" + self.quick_label(), force=True)
        self.schedule_quick_check()

    def toggle_auto_update(self):
        on = not self.hub.auto_update_on()
        self.hub.ui_set("auto_update", on)
        self.show_flash("發佈後自動更新：有新版就自己裝（開著的等你關掉時裝）" if on else "發佈後不自動更新：有新版會通知你，點通知就更新",
                        force=True)
        if on:
            self.tell_news_pending_updates()
        return on

    OFFER_AT = 3

    def waiting_updates(self):
        """要自己按「更新」的有幾個（開發資料夾、暫停的、先不要的、已經設自動的不算）。"""
        return [aid for aid, c in self.cards.items()
                if c.v and c.v.get("update") and not c.v.get("hidden") and not c.v.get("dev_folder")
                and not c.v.get("website_only") and self.hub.auto_update_mode(aid) == "follow"]

    def offer_auto_update(self):
        """好幾個軟體等更新時，在最上面問一次「以後自動更新？」（v0.53.0）：以前要一個一個按，自動更新的開關藏在設定裡。
        只問一次，選哪個都不再問；開關隨時在「⋯」→「更新和通知」。不蓋掉別的提醒，專注、展示模式、第一次的引導開著時不問。"""
        hub = self.hub
        if (self._closed or hub.auto_update_on() or hub.ui_get("auto_offered", False) or self.notice_state
                or self.focus_active() or hub.present or getattr(self, "welcome_dlg", None) is not None):
            return False
        n = len(self.waiting_updates())
        if n < self.OFFER_AT:
            return False
        self.set_notice(f"有 {n} 個軟體有新版。以後要讓它們自己更新嗎？正在用的會等你關掉才裝，裝了不喜歡可以一鍵還原。",
                        [("好，自動更新", lambda: self.answer_auto_offer(True), "primary"),
                         ("不用，我自己按", lambda: self.answer_auto_offer(False), "ghost")])
        return True

    def answer_auto_offer(self, yes):
        self.hub.ui_set("auto_offered", True)
        self.set_notice(None)
        if yes and not self.hub.auto_update_on():
            self.toggle_auto_update()          # 和設定裡同一個開關：現在有新版的也一起開始
        elif not yes:
            self.show_flash("好，有新版會通知你。想改的話在「⋯」→「更新和通知」", force=True)

    def tell_news_pending_updates(self):
        """剛打開「自動更新」：現在就有新版的那幾個也一起自動更新。"""
        n = 0
        for aid, card in list(self.cards.items()):
            if (card.v.get("update") and not card.v.get("hidden") and self.hub.auto_update_for(aid)
                    and self.auto_update(aid)):
                n += 1
        return n

    def schedule_auto_check(self):
        """開著（包括藏在背景）的時候每 4 小時檢查一次更新；關掉這個選項、離線模式時不查。"""
        if self._auto_job is not None:
            try:
                self.root.after_cancel(self._auto_job)
            except tk.TclError:
                pass
            self._auto_job = None
        secs = self.next_check_secs()
        if self._closed or getattr(self.hub, "demo_root", None) or secs is None:
            return False
        self._auto_job = self.root.after(secs * 1000, self._auto_tick)
        return True

    def _auto_tick(self):
        self._auto_job = None
        if self._closed:
            return
        if not self._safely(self.hub.offline_mode):
            self._safely(lambda: self.start_refresh(auto=True))
        self.schedule_auto_check()

    def schedule_quick_check(self):
        """新版一發佈就通知（v0.21.0）：開著（包括藏在背景）時每 QUICK_EVERY_S 看一下 GitHub 的分支／標籤清單（info/refs，不算 API 額度、
        沒有變就什麼都不做）。關掉這個選項、離線模式、示範資料不查。只排一個 after。"""
        if self._quick_job is not None:
            try:
                self.root.after_cancel(self._quick_job)
            except tk.TclError:
                pass
            self._quick_job = None
        if self._closed or getattr(self.hub, "demo_root", None) or not self.hub.quick_on():
            return False
        try:
            from . import power
            battery = power.on_battery()
        except Exception:  # noqa: BLE001
            battery = None
        secs = self.hub.quick_interval(battery)              # 選的間隔；用電池時放慢（v0.22.0）
        self._quick_job = self.root.after(secs * 1000, self._quick_tick)
        return secs

    def _quick_tick(self):
        self._quick_job = None
        if self._closed:
            return
        if self._safely(self.hub.offline_mode) or self._quick_busy:
            self.schedule_quick_check()
            return
        self._quick_busy = True

        def work():
            changed = self.hub.quick_check()                  # 只讀分支／標籤清單
            if changed:
                self.hub.refresh(auto=True, only=changed)       # 有變的才完整查那幾個
                self.hub.quick_after(changed)
            return changed

        def done(_card, changed, err):
            self._quick_busy = False
            if not self._closed:
                if changed:
                    self._safely(lambda: self.refresh_cards(changed_only=True))
                    self._safely(self.tell_news)
                    self._safely(self.after_publish_news)
                self.schedule_quick_check()
        self.run_bg(None, work, done)

    def tell_news(self):
        """檢查更新後新出現的版本：藏在背景時跳一個通知（一次說完）；視窗開著時在動態島說一句（v0.21.0；以前只記下來）。"""
        try:
            new = self.hub.news_to_tell()
        except Exception:  # noqa: BLE001
            return None
        if not new:
            return None
        # v0.22.0：發佈後自動更新 → 不說「有新版」，自己裝好再說（v0.34.0：每個軟體可以自己設 auto_update_for）
        started = [a for k, a, _v in new if k == "update" and self.hub.auto_update_for(a) and self.auto_update(a)]
        if started:
            new = [it for it in new if not (it[0] == "update" and it[1] in started)]
            if not new:
                return None
        if not self.hidden():
            name = lambda aid: self.hub._name(aid)
            ups = [f"{name(a)} v{v}" for k, a, v in new if k == "update"]
            rec = [f"{name(a)} v{v}" for k, a, v in new if k == "receive"]
            text = "；".join(([("有新版：" + "、".join(ups))] if ups else []) + ([("可以收：" + "、".join(rec))] if rec else []))
            self.show_flash(text, secs=10)
            return text
        name = lambda aid: self.hub._name(aid)
        ups = [f"{name(a)} v{v}" for k, a, v in new if k == "update"]
        rec = [f"{name(a)} v{v}" for k, a, v in new if k == "receive"]
        parts = []
        if ups:
            parts.append("有新版：" + "、".join(ups))
        if rec:
            parts.append("可以收：" + "、".join(rec))
        text = "；".join(parts)
        if self.focus_active():                        # 專注模式：新版不跳通知（卡片上照樣看得到）
            return text
        if len(new) > 3:                               # v0.29.0：很多個一起來時只說幾個、點了看「今天」那一列
            text = "；".join(([f"{len(ups)} 個軟體有新版"] if ups else []) + ([f"{len(rec)} 個可以收"] if rec else []))
        if len(new) == 1:                              # 只有一個：直接說這一版多了什麼（v0.81.0；以前只有版本號，要打開來看才知道）
            kind, aid, ver = new[0]
            v = self.cards[aid].v if aid in self.cards else {}
            pub = v.get("published") or {}
            if kind == "receive":
                self.notify(f"{name(aid)} v{ver} 可以收了", sources.pending_line(v.get("pending"), pub.get("version")) or text, app=aid, notes=True)
                return text
            text += "（點這裡就更新）"
            said = sources.brief((pub.get("notes") or [""])[0], 48)
            self.notify(f"{name(aid)} 有新版 v{ver}", (said + "　" if said else "") + "點這裡就更新", app=aid, update=True)
            return text
        self.notify("有新版" if ups and not rec else "可以收更新了" if rec and not ups else "有新版、有可以收的", text, app=new[0][1])
        return text

    def after_publish_news(self):
        """檢查完叫（v0.92.0）：推上去了、GitHub 卻沒做出安裝檔 → 跳通知（同一版、同一個原因只說一次）；收完的那幾個，這台電腦裝的那一份接著更新。"""
        if not (self.focus_active() or self.hub.present):            # 專注、展示：不跳（右邊照樣看得到），結束後下一次檢查再說
            for aid, name, text in self.hub.unreleased_to_tell():
                self.notify("還沒有真的發佈", f"{name} {text}", app=aid)
        for aid in self.hub.own_copies():
            card = self.cards.get(aid)
            if card is None or card.busy:                            # 正在忙：下一次檢查再試
                continue
            self.auto_update(aid)                                    # 沒有要更新的（已經是新的、暫停、先不要這一版）就什麼都不做
            self.hub.own_copy_done(aid)

    def auto_update(self, aid):
        """發佈後自動更新（v0.22.0）：沒開著 → 直接裝；開著 → 先下載驗證好、你關掉時裝；看不出來 → 下次從 Yeep Hub 打開時先更新。
        簽章、版本、空間照舊檢查（和按「更新」同一條路），不會替你關掉軟體。開始了回傳 True。"""
        card = self.cards.get(aid)
        if card is None or card.busy or not card.v.get("update") or card.v.get("dev_folder"):
            return False
        name, ver = card.app["name"], (card.v.get("published") or {}).get("version")
        notes = list((card.v.get("published") or {}).get("notes") or [])

        def after_check(card, pf, err):
            if err or not pf["ok"]:
                why = str(err) if err else "；".join(pf["problems"])
                card.say(f"沒有自動更新：{why}", error=True)
                self.notify("自動更新", f"{name} v{ver} 沒有自動更新：{why}（點這裡再試一次）", app=aid, update=True)
                return
            if pf["running"] is True:
                self.run_bg(card, lambda: self.hub.stage(aid, progress=self.progress_cb(card)), staged_close,
                            "自動更新：在背景下載中…")
            elif pf["running"] is None and card.app.get("role") != "hub":
                self.run_bg(card, lambda: self.hub.stage(aid, progress=self.progress_cb(card)), staged_next,
                            "自動更新：在背景下載中…")
            else:
                self.run_bg(card, lambda: self.hub.update(aid, None, progress=self.progress_cb(card)), updated,
                            "自動更新中…")

        def staged_close(card, v, err):
            if err:
                card.say(f"沒有自動更新：{err}", error=True)
            else:
                self.hub.set_install_on_close(aid, v)
                self.start_close_watch()
                card.say(f"v{v} 已經下載並驗證好；你關掉 {name} 之後會在背景自動裝好")
                self.notify("自動更新", f"{name} v{v} 下載好了：你關掉它之後自動裝好", app=aid)
            self.after_change(card)

        def staged_next(card, v, err):
            if err:
                card.say(f"沒有自動更新：{err}", error=True)
            else:
                card.say(f"v{v} 已經下載並驗證好；下次從這裡按「開啟」時會先更新再打開")
                self.notify("自動更新", f"{name} v{v} 下載好了：下次從 Yeep Hub 打開時先更新", app=aid)
            self.after_change(card)

        def updated(card, res, err):
            if err:
                card.say(f"沒有自動更新：{err}", error=True)
                self.notify("自動更新", f"{name} 沒有自動更新：{err}（點這裡再試一次）", app=aid, update=True)
            else:
                extra = "；「⋯」→「結束 Yeep Hub」再打開後生效" if card.app.get("role") == "hub" else ""
                card.say(f"已自動更新到 v{res['version']}（{res['files']} 個檔案）；上一版留著，可以一鍵還原{extra}")
                self.notify("自動更新", f"{name} 已自動更新到 v{res['version']}", app=aid)
                self.hub.log_event("update", aid, f"自動更新到 v{res['version']}")
                self.hub.note_auto_updated(aid, res["version"], notes)
                if not self.hidden():
                    self.tell_auto_updated()
            self.after_change(card)

        self.run_bg(card, lambda: self.hub.preflight(card.app, None), after_check, "自動更新：檢查空間和是不是開著…")
        return True

    def start_close_watch(self):
        """有「關掉時自動更新」的軟體：每 30 秒看一下關了沒（在背景執行緒看，不卡畫面），關了就裝、跳通知。"""
        if self._close_job is not None or self._closed or not self.hub.install_on_close():
            return False
        self._close_job = self.root.after(self.CLOSE_WATCH_MS, self._close_tick)
        return True

    def maybe_restart_self(self, spawn=None):
        """藏在背景、沒在忙、硬碟上已經是新版 → 自己換成新版（開一個新的 Yeep Hub 在背景，再結束這個）。回傳有沒有換。
        在前面開著的時候不換（卡片會說「開著的是 v…」），免得你正在用的視窗突然不見。"""
        new = self.self_outdated()
        if not new or not self.hidden() or self.busy_anything() or getattr(self.hub, "demo_root", None):
            return False
        if not self._spawn_new(spawn or _spawn_background):
            return False
        self.notify("更新", f"Yeep Hub 已換成新版 v{new}（在背景重新開好了）")
        self.hub.log_event("update", "yeephub", f"在背景換成新版 v{new}")
        self.quit_app()
        return True

    def _spawn_new(self, spawn):
        """開一個新的 Yeep Hub。先放掉「只開一個」：新的那個才不會以為已經有一個開著。開不起來 → False。"""
        try:
            if self.on_quit is not None:
                self.on_quit()
                self.on_quit = None
            spawn()
        except OSError:
            return False
        return True

    def _self_receiving(self):
        """Yeep Hub 自己正在收更新嗎（從這裡收，或在資料夾雙擊）：檔案已經換了、但測試沒過會換回去，先不要叫人重開。"""
        card = self.cards.get("yeephub")
        if (card is not None and card.busy) or self._batch:
            return True
        return bool(self.hub.marks and RM.busy(ROOT))

    def check_outdated(self):
        """開著的這個比電腦上的檔案舊（v0.52.0）：最上面提醒「重新打開才會用到新版」，附一顆重開。
        以前只在 Yeep Hub 卡片裡寫一行，使用者收了 v0.49、v0.50，開著的還是 v0.46。
        只在收完、更新完、切回這個視窗時看一次 release.json，不輪詢；按了「稍後」這一版就不再提醒。"""
        if self._closed:
            return False
        st = self.notice_state
        mine = st.get("restart") if st else None
        new = self.self_outdated()
        if not new or self._self_receiving():
            if mine:
                self.set_notice(None)
            return False
        if mine == new:
            return True
        if (st and not mine) or getattr(self, "_restart_later", None) == new:     # 上面正在說別的：下次再說
            return False
        self.set_notice(f"Yeep Hub v{new} 已經在這台電腦上了，現在開著的還是 v{__version__}：重新打開才會用到新版。",
                        [("⟳ 重新打開", self.restart_now, "primary"), ("稍後", self._restart_not_now, "ghost")])
        self.notice_state["restart"] = new
        return True

    def _restart_not_now(self):
        self._restart_later = self.self_outdated()
        self.set_notice(None)

    def restart_now(self, spawn=None):
        """結束這個、開新的（視窗照樣開在前面）。有事情在跑就先不重開，說是哪一個。AI 連線開著的話，新的那個會自己開回來。"""
        busy = [c.app["name"] for c in self.cards.values() if c.busy]
        if busy or self._batch:
            self.show_flash(f"{'、'.join(busy) or '收更新'}還在跑，跑完再重新打開", force=True)
            return False
        if not self._spawn_new(spawn or (lambda: _spawn_background(hidden=False))):
            self.show_flash("開不起新的 Yeep Hub：請自己從「⋯」→「結束 Yeep Hub」再打開", force=True)
            return False
        self.quit_app()
        return True

    # ---- 開機自動啟動、AI 連線跟著開（v0.11.0）----
    def toggle_autostart(self):
        from . import autostart
        try:
            self.hub.ui_set("autostart_set", True)     # 你自己決定過了：之後不再自動幫你打開
            if autostart.enabled():
                autostart.disable()
                self.show_flash("開機時不再自動開 Yeep Hub", force=True)
            else:
                autostart.enable(delay=_autostart_delay(self.hub))
                self.show_flash("開機時會在背景開好 Yeep Hub" + ("（右下角）" if self.tray_ok() else ""), force=True)
        except OSError as e:
            messagebox.showerror(self.hub.name, f"沒有設定好：{e}", parent=self.root)

    def toggle_autostart_delay(self):
        """開機後等 1 分半再開 Yeep Hub（v0.14.0）：改了馬上寫回開機的指令（只改指令，不動工作管理員那邊的開／關）。"""
        from . import autostart
        on = not self.hub.ui_get("autostart_delay", True)
        self.hub.ui_set("autostart_delay", on)
        try:
            autostart.refresh_if_enabled(delay=_autostart_delay(self.hub))
        except OSError:
            pass
        self.show_flash(f"開機後等 {autostart.DELAY_S} 秒再開 Yeep Hub（不跟其他開機程式搶）" if on
                        else "開機後馬上開 Yeep Hub", force=True)
        return on

    def on_instance(self, action, arg=None):
        """又從捷徑打開了一次（instance.py 交過來的）：叫出這個視窗；open 就順便打開那個軟體。"""
        if action == "ai_ask":
            self.ai_asked()
            return
        self.show_window()
        if action == "open" and arg and arg in self.cards:
            self.dock_open(arg)
