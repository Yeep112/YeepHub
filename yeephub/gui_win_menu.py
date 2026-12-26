"""主視窗裡和「⋯」選單、設定、外觀、專注／展示模式、設定備份有關的方法。

v0.36.0 從 gui.py 的 HubWindow 拆出來（mixin）。只 import gui_base、gui_dialogs、gui_cards，不能 import gui。"""
from __future__ import annotations

import os
import time
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from . import ROOT, __version__, config, estimate, procs, sources, textfix
from .gui_base import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403
from .gui_welcome import *  # noqa: F401,F403
from .gui_cards import *  # noqa: F401,F403

__all__ = ["MenuMixin"]


class MenuMixin:
    """主視窗裡和「⋯」選單、設定、外觀、專注／展示模式、設定備份有關的方法。
    HubWindow 會繼承這個類別；這裡的方法照舊用 self.hub、self.cards…（v0.36.0 從 gui.py 搬出來，內容沒改）。"""

    def view_mode(self):
        if self.home == "wall":
            return "fridge" if self.wall_style == "fridge" else "wall"
        return "list" if self.list_mode else "compact" if self.compact else "normal"

    def set_view_mode(self, mode):
        """首頁的樣子：封面牆、冰箱，或三種卡片排法（卡片、精簡、列表＝一行一個）。"""
        if mode not in dict(self.VIEW_MODES):
            return
        was, walls = (self.home, self.wall_style), ("wall", "fridge")
        self.home = "wall" if mode in walls else "cards"
        self.hub.ui_set("home", self.home)
        if mode in walls:
            self.wall_style = "fridge" if mode == "fridge" else "covers"
            self.hub.ui_set("wall_style", self.wall_style)
        else:                                    # 封面牆、冰箱不動卡片的排法：換回來還是原本那種
            self.hub.ui_set("compact", mode != "normal")
            self.hub.ui_set("list", mode == "list")
        self.list_mode, self.compact = mode == "list", mode in ("compact", "list")
        if (self.home, self.wall_style if self.home == "wall" else was[1]) != was:       # 整個骨架不一樣：重建（開著的小視窗會先關掉）
            self.side_aid = None
            self.build(first_screen=True)
            return
        if mode in walls:
            return
        with self.still(), self.hub.same_moment():      # 整頁換好才畫（v0.62.0）
            self._switch_view()

    def _switch_view(self):
        self._hdr_labels()
        self._cols = None
        old = list(self.cards.values())
        for card in old:
            card.tile_open = False
            card.act_h = 0
        self.layout()
        for card in self.cards.values():
            if card in old:             # 分組換了、剛剛才新做的不用再畫一次（v0.62.0）
                card.refresh(self.hub.view(card.app))
        self.draw_dock()                 # 換了排法，「一個畫面放不放得下」可能不一樣（v0.61.0）

    def toggle_motion(self):
        on = not self.hub.ui_get("reduce_motion", False)
        self.hub.ui_set("reduce_motion", on)
        if on:
            self._stop_header_anim()
            for card in self.cards.values():
                if card._anim is not None:
                    card._anim.stop()
                    card._anim = None
        else:
            self._draw_header()
            for card in self.cards.values():
                card.queue_fit()
        self.show_flash("減少動畫：會動的圖片、卡片淡入都先停" if on else "動畫恢復", force=True)
        return on

    def toggle_share_look(self):
        on = self.hub.set_share_look(not self.hub.share_look_on(), dark=self.theme == "dark")
        self.show_flash("LowTempAnalysis、Magic Tool 下次回到前面時跟著 Yeep Hub 的外觀" if on
                        else "其他軟體回到自己的外觀設定")
        return on

    def set_share_font(self, val):
        if self.hub.set_share_font(val, dark=self.theme == "dark"):
            name = dict(self.hub.FONT_CHOICES).get(val, "")
            self.show_flash(f"其他軟體的字大小：{name}")

    def toggle_shelf(self, key):
        self.hub.ui_set(key, not self.hub.ui_get(key, True))
        self.draw_dock()

    def focus_active(self):
        return self.hub.focus_until() is not None

    def focus_text(self):
        until = self.hub.focus_until()
        if until is None:
            return ""
        if until < 0:
            return "專注中"
        return f"專注到 {time.strftime('%H:%M', time.localtime(until))}"

    def focus_on(self, hours=None):
        self.hub.focus_on(hours)
        self.flash = None
        self._schedule_focus_end()
        self._after_focus_change()

    def focus_off(self):
        self.hub.focus_off()
        self._schedule_focus_end()
        self._after_focus_change()

    # ---- 「⋯」設定選單 ----
    def send_feedback(self):
        """回報問題、提建議（v0.40.0）：環境那幾行先複製到剪貼簿，再用瀏覽器開 GitHub 的新 issue 頁（內容已填好）。
        Yeep Hub 自己不送任何東西：使用者在瀏覽器裡看、改、按送出。離線模式不開瀏覽器，只複製。"""
        text = self.hub.feedback_text()
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except Exception:  # noqa: BLE001 — 剪貼簿用不了也照常開網頁
            pass
        url = self.hub.feedback_url(text)
        if not url or self.hub.offline_mode():
            self.show_flash("版本資訊已經複製好了（沒有路徑、帳號）。現在是離線模式：有網路時貼到 GitHub 的 Issues，或直接傳給作者。")
            return None
        webbrowser.open(url)
        self.show_flash("瀏覽器開了 GitHub 的回報頁，內容已經填好（也複製到剪貼簿了）；要有 GitHub 帳號，按送出前看得到全部內容。")
        return url

    def settings_items(self):
        """「⋯」的全部項目攤成一層（[(文字, 動作)]，None 是分隔線；("sub", 文字, [項目]) 是子選單）。
        畫面上的選單是 menu_items()：同樣的項目，只是分好類。"""
        out = []
        for it in self.menu_items():
            if it and it[0] == "sub" and it[1] in self.MENU_GROUPS:
                out += [None] + list(it[2])
            else:
                out.append(it)
        return out

    MENU_GROUPS = ("更新和通知", "開機和背景", "搬家、備份、整理空間", "進階")

    def menu_items(self):
        """標題列「⋯」：第一層只放常用的 9 項，其他收進四個子選單（v0.52.0；以前一長串 25 項，要從頭讀到尾才找得到）。"""
        hub = self.hub

        def tick(on, text):
            return ("✓ " if on else "　") + text
        focus = [(f"專注 {name}" if h else "專注（到我關掉為止）", lambda h=h: self.focus_on(h))
                 for h, name in self.FOCUS_CHOICES]
        if self.focus_active():
            focus = [("結束專注", self.focus_off), None] + focus
        data_on = bool(hub.ui_get("card_data", True))
        from . import portable
        move = [("改回放在這台電腦…", self.on_leave_portable)] if portable.is_portable() else \
            [("把資料放進 Yeep Hub 資料夾（整個資料夾帶著走）…", self.on_make_portable)]
        updates = [
            ("sub", "自動檢查更新（" + self.check_label(self.check_every()) + "）",
             [(("● " if self.check_every() == k else "○ ") + self.check_label(k), lambda k=k: self.set_check_every(k))
              for k, _text in self.CHECK_CHOICES]
             + [None, (f"改每天檢查的時間（現在 {self.check_time()}）…", self.ask_check_time)]),
            ("sub", "有新版馬上通知（" + self.quick_label() + "）",
             [(("● " if hub.quick_on() and hub.quick_every() == k else "○ ") + text, lambda k=k: self.set_quick_every(k))
              for k, text in hub.QUICK_CHOICES]
             + [(("● " if not hub.quick_on() else "○ ") + "不要（照「自動檢查更新」的時間查）", lambda: self.set_quick_every("off")),
                None, ("　用電池時自動放慢（2 倍、至少 5 分鐘）", None)]),
            (tick(hub.auto_update_on(), "有新版就自動更新（不用按；開著的等你關掉才裝）"), self.toggle_auto_update)]
        if hub.owner_mode:
            updates += [(tick(hub.ui_get("receive_bg", True), "收更新在背景跑（不開視窗；要按 Y 的照舊開）"),
                         lambda: self.toggle_ui("receive_bg", True, "收更新在背景跑", "收更新開視窗"))]
        back = [
            (tick(_autostart_on(), "開機時在背景開 Yeep Hub" + _autostart_note(hub)), self.toggle_autostart),
            (tick(hub.ui_get("autostart_delay", True), "開機後等 1 分半再開（不跟其他開機程式搶）"), self.toggle_autostart_delay),
            ("sub", "按 ✕ 的時候", [(("● " if self.close_mode() == k else "○ ") + text.replace("按 ✕：", ""),
                                   lambda k=k: self.set_close_mode(k)) for k, text in self.CLOSE_MODES
                                  if k != "tray" or self.tray_ok()])]
        care = [("整理空間（清掉更新用完的暫存）", self.do_housekeep), None,
                ("匯出設定…（換電腦用）", self.on_export), ("匯入設定…", self.on_import)] + move + [None]
        if hub.show_owner:
            care.append(("準備換電腦（做加密的搬家檔）…", self.open_move))
        care.append(("從搬家檔還原…", self.open_restore))
        adv = [("AI 連線（讓 Claude 看這裡的軟體狀態）…", self.on_ai),
               (tick(hub.ui_get("ai_auto", False), "AI 連線跟著 Yeep Hub 一起開"), self.toggle_ai_auto),
               (tick(bool(hub.stall_share_until()), "讓 Claude 讀畫面停頓（怎麼開、給什麼）…"), self.open_stall_share), None,
               ("加入既有資料夾…（yeep.json）", self.on_add_folder), ("外掛…", self.open_plugins),
               ("說明：yeep.json、即時數據、外掛", self.open_dev_help),
               ("打開 Yeep Hub 的資料夾", lambda: open_path(hub.data_dir)), None,
               ("隱藏卡片上的即時數據" if data_on else "顯示卡片上的即時數據", self.toggle_all_card_data),
               (tick(hub.present, "展示模式（投影、給別人看：藏起路徑、即時數據、擁有者按鈕）"), self.toggle_present),
               (tick(hub.ui_get("reduce_motion", False), "減少動畫"), self.toggle_motion)]
        return [("設定…", self.open_settings),
                ("換樣子（首頁、顏色）…", self.on_looks),
                ("迷你列（貼在螢幕邊緣）", self.open_minibar),
                ("sub", "專注模式" + ("（" + self.focus_text() + "）" if self.focus_active() else ""), focus),
                None,
                ("最近做過的事（這週打開、更新了什麼）", self.open_activity),
                ("版本紀錄（每個軟體改了什麼）", self.open_versions),
                ("體檢（哪裡有問題、怎麼修）", self.open_health),
                ] + ([("收更新前檢查（GitHub ＋ 這台電腦）", self.open_receive_check)] if hub.show_owner else []) + [
                None,
                ("sub", "更新和通知", updates), ("sub", "開機和背景", back), ("sub", "搬家、備份、整理空間", care), ("sub", "進階", adv),
                None,
                ("第一次使用的引導", self.open_welcome),
                ("回報問題、提建議…（開 GitHub，送出前看得到全部內容）", self.send_feedback),
                ("結束 Yeep Hub", self.quit_app)]

    def toggle_card_data(self, aid, show):
        self.hub.hide_card_data(aid, not show)
        card = self.cards.get(aid)
        if card is not None:
            self.after_change(card)

    def toggle_present(self):
        """展示模式（v0.26.0，改善建議「整合：展示模式」）：投影或給別人看時，卡片只寫資料夾名稱（不寫整條路徑）、
        不顯示即時數據（例如 Tallomi 的金額）、不顯示擁有者的收更新按鈕和待收的版本。只改畫面，背景的檢查照常。"""
        on = not self.hub.present
        self.hub.ui_set("present", on)
        self.build()
        self.show_flash("展示模式：路徑、即時數據、擁有者按鈕都藏起來了（標題旁的「展示模式 ✕」按一下結束）" if on
                        else "結束展示模式")

    def toggle_all_card_data(self):
        self.hub.ui_set("card_data", not self.hub.ui_get("card_data", True))
        self.refresh_cards()

    def should_welcome(self):
        """要不要跳「第一次用 Yeep Hub」（v0.35.0）：不是擁有者的電腦、沒看過、而且一個軟體都還沒裝。"""
        if self.hub.owner_mode or getattr(self.hub, "demo_root", None) or self.hub.ui_get("welcomed", False):
            return False
        return not any((c.v or {}).get("is_installed") for c in self.cards.values() if c.app.get("role") != "hub")

    def open_welcome(self, folds=None):
        if getattr(self, "welcome_dlg", None) is not None:
            self.welcome_dlg.top.lift()
            return self.welcome_dlg
        self.welcome_dlg = WelcomeDialog(self, folds)
        return self.welcome_dlg

    def maybe_welcome(self):
        if self._closed or self.hidden() or not self.should_welcome():
            return None
        return self.open_welcome()

    def open_settings(self):
        if getattr(self, "settings_dlg", None) is not None:
            self.settings_dlg.top.lift()
            return self.settings_dlg
        self.settings_dlg = SettingsDialog(self)
        return self.settings_dlg

    def switch_stall_share(self, on):
        """設定裡的開關：關掉馬上關；要開先看說明那一頁，在那裡開。"""
        if on:
            self.open_stall_share()
        else:
            self.set_stall_share(False)
        return bool(self.hub.stall_share_until())

    def switch_rows(self):
        """設定視窗的開關：[(key, 標題, 說明, 現在開著嗎, 切換的函式)]。和「⋯」裡打勾的是同一批設定。"""
        hub = self.hub
        rows = [
            ("autostart", "開機時在背景開 Yeep Hub", "開好就藏在右下角。" + _autostart_note(hub), _autostart_on(),
             lambda on: (self.toggle_autostart(), _autostart_on())[1]),
            ("autostart_delay", "開機後等 1 分半再開", "不跟其他開機程式搶。", bool(hub.ui_get("autostart_delay", True)),
             lambda on: self.toggle_autostart_delay()),
            ("quick_check", "有新版馬上通知", "Yeep Hub 開著（藏在右下角也算）時，出新版幾分鐘內就跳通知。很省網路，用電池時會自動放慢；"
             "多久看一次在「⋯」→「更新和通知」選。", hub.quick_on(), lambda on: self.toggle_quick()),
            ("auto_update", "有新版就自動更新", "自己下載、檢查、裝好，你不用按。正在用的軟體等你關掉才裝，不會打斷你；裝了不喜歡可以一鍵還原。",
             hub.auto_update_on(), lambda on: self.toggle_auto_update()),
        ] + ([("receive_bg", "收更新在背景跑", "不開視窗；要你按 Y 的照舊開視窗。", bool(hub.ui_get("receive_bg", True)),
               lambda on: self.toggle_ui("receive_bg", True, "收更新在背景跑", "收更新開視窗"))] if hub.owner_mode else []) + [
            ("ai_auto", "AI 連線跟著 Yeep Hub 一起開", "讓 Claude 看得到這裡的軟體狀態。只連這台電腦；沒在用 Claude 就不用開。", bool(hub.ui_get("ai_auto", False)),
             lambda on: (self.toggle_ai_auto(), bool(hub.ui_get("ai_auto", False)))[1]),
            ("stall_share", "讓 Claude 讀畫面停頓", "只有動作名稱、次數、毫秒。預設關，開了 24 小時後自動關；打開時會先告訴你怎麼用、會給什麼。（AI）",
             bool(hub.stall_share_until()), self.switch_stall_share),
            ("share_look", "其他軟體跟著 Yeep Hub 的外觀", "LowTempAnalysis、Magic Tool 的深色／淺色、字大小跟這裡一樣（字大小在「換樣子」選）。",
             self.hub.share_look_on(), lambda on: self.toggle_share_look()),
            ("reduce_motion", "減少動畫", "會動的圖片、卡片淡入都先停；舊電腦比較不卡。",
             bool(hub.ui_get("reduce_motion", False)), lambda on: self.toggle_motion()),
            ("shelf_updates", "上面顯示「有新版」的軟體", "", bool(hub.ui_get("shelf_updates", True)),
             lambda on: (self.toggle_shelf("shelf_updates"), bool(hub.ui_get("shelf_updates", True)))[1]),
            ("shelf_recent", "上面顯示「最近開過」的軟體", "", bool(hub.ui_get("shelf_recent", True)),
             lambda on: (self.toggle_shelf("shelf_recent"), bool(hub.ui_get("shelf_recent", True)))[1]),
        ]
        return [r for r in rows if self.home != "wall" or not r[0].startswith("shelf_")]     # 封面牆上面沒有那兩列

    def on_focus_out(self, e=None):
        if (e is not None and e.widget is not self.root) or self._closed:
            return
        self._later(self.STALL_AWAY_MS, self.stalls_pause)      # 等一下再看：焦點只是到了自己的小視窗就不算離開
        if self._idle_job:
            return
        self._idle_job = self.root.after(self.IDLE_MS, self.sleep)

    def _fill_menu(self, m, items):
        for it in items:
            if it is None:
                m.add_separator()
            elif it[0] == "sub":
                sub = tk.Menu(m, tearoff=0)
                self._fill_menu(sub, it[2])
                m.add_cascade(label=it[1], menu=sub)
            elif it[1] is None:                       # 只是說明（v0.22.0）：灰字、按不了
                m.add_command(label=it[0], state="disabled")
            else:
                m.add_command(label=it[0], command=it[1])

    def backup_text(self):
        """整理空間、設定視窗用：留著的備份各佔多少（v0.16.0）。"""
        rows = self.hub.backup_summary()
        keep = self.hub.inst.keep_count()
        if not rows:
            return f"還沒有備份（更新後會留最近 {keep} 版，還原用）。"
        parts = [f"{name} {n} 版 {estimate.fmt_bytes(b)}" for name, n, b, _v in rows[:6]]
        total = sum(r[2] for r in rows)
        return (f"留著的備份（最多 {keep} 版，還原用）：" + "、".join(parts) + ("…" if len(rows) > 6 else "")
                + f"，一共 {estimate.fmt_bytes(total)}。")

    def set_rollback_keep(self, n):
        freed = self.hub.set_rollback_keep(n)
        self.show_flash(f"更新後留最近 {self.hub.inst.keep_count()} 版"
                        + (f"，丟掉多的備份空出 {estimate.fmt_bytes(freed)}" if freed else ""), force=True)
        for card in self.cards.values():
            card.refresh(self.hub.view(card.app))
        return freed

    # ---- 搬家檔（v0.65.0）----
    def open_move(self):
        if not self.hub.show_owner:
            return None
        if self.move_dlg is not None:
            self.move_dlg.close()
        self.move_dlg = MoveDialog(self)
        return self.move_dlg

    def open_restore(self):
        if self.restore_dlg is not None:
            self.restore_dlg.close()
        self.restore_dlg = RestoreDialog(self)
        return self.restore_dlg

    # ---- 設定備份（v0.6.0）----
    def on_export(self):
        from . import prefs
        path = filedialog.asksaveasfilename(title="匯出 Yeep Hub 的設定", defaultextension=".json",
                                            initialfile=f"YeepHub 設定 {time.strftime('%Y%m%d')}.yeephub.json",
                                            filetypes=[("Yeep Hub 設定", "*.json"), ("全部檔案", "*.*")])
        if not path:
            return None
        try:
            res = prefs.export(self.hub, path)
        except Exception as e:  # noqa: BLE001
            messagebox.showwarning(self.hub.name, f"沒有匯出：{e}", parent=self.root)
            return None
        msg = f"已匯出到：\n{path}\n\n裡面有釘選、外觀、排序、自己取的名字和圖片、啟動參數。換電腦時按「⋯」→「匯入設定」。"
        if res["skipped"]:
            msg += "\n\n" + "\n".join(res["skipped"])
        messagebox.showinfo(self.hub.name, msg, parent=self.root)
        return res

    def on_import(self, path=None):
        from . import prefs
        path = path or filedialog.askopenfilename(title="匯入 Yeep Hub 的設定",
                                                  filetypes=[("Yeep Hub 設定", "*.json"), ("全部檔案", "*.*")])
        if not path:
            return None
        try:
            res = prefs.import_(self.hub, path)
        except prefs.PrefsError as e:
            messagebox.showwarning(self.hub.name, str(e), parent=self.root)
            return None
        self._load_view_prefs()
        self.sort = self.hub.ui_get("sort", "used")
        self.pins = self.hub.pins()
        self.rebuild()
        lines = ["已匯入" + (f"（{res['from']} 匯出的）" if res["from"] else "") + "："] + \
                ["・" + x for x in res["done"] or ["沒有可以匯入的東西"]]
        if res["skipped"]:
            lines += ["", "跳過："] + ["・" + x for x in res["skipped"]]
        self.set_notice("\n".join(lines), [("知道了", lambda: self.set_notice(None), "secondary")])
        return res

    def sync_text(self):
        from . import prefs
        d = prefs.sync_dir(self.hub)
        if not d:
            return ("沒有設定：設定只存在這台電腦。選一個會同步的資料夾（例如 Synology Drive），"
                    "Yeep Hub 會把釘選、外觀、排序、名字和圖片存在那裡，另一台電腦打開時問你要不要套用。沒網路時照樣存在本機。")
        if not os.path.isdir(d):
            return f"{d}\n找不到這個資料夾（隨身碟沒插、或同步軟體還沒建好）：先不存，找到了再存。"
        return f"{d}\n每 20 分鐘和結束 Yeep Hub 時存一次（設定沒變就不寫）。不放安裝資料夾、AI 權限、擁有者的東西。"

    def choose_sync_dir(self):
        d = filedialog.askdirectory(title="設定要同步到哪個資料夾", parent=self.root)
        if d:
            return self.set_sync_dir(d)
        return None

    def set_sync_dir(self, d):
        from . import prefs
        inc = prefs.set_sync_dir(self.hub, d)
        if not d:
            self.show_flash("設定不同步了：只存在這台電腦", force=True)
            return None
        if inc:
            self.ask_sync(inc)
        else:
            self.sync_now()
        self.schedule_sync()
        return inc

    def sync_now(self, quiet=False):
        from . import prefs
        try:
            res = prefs.sync_save(self.hub)
        except Exception:  # noqa: BLE001 — 存不了不能讓畫面壞掉
            res = "error"
        if not quiet:
            msg = {"saved": "設定存到同步資料夾了", "same": "同步資料夾裡已經是一樣的設定",
                   "missing": "找不到同步資料夾：先不存", "error": "同步資料夾寫不進去",
                   "waiting": "另一台電腦存了不一樣的設定，先決定要不要套用"}.get(res)
            if msg:
                self.show_flash(msg, force=True)
        if res == "waiting" and not quiet:
            from . import prefs as P
            inc = P.sync_incoming(self.hub)
            if inc:
                self.ask_sync(inc)
        return res

    def ask_sync(self, inc):
        """另一台電腦存了不一樣的設定：問要不要套用（不問不會蓋掉任何一邊）。"""
        from . import prefs

        def apply():
            self.set_notice(None)
            res = self.on_import(inc["path"])
            if res is not None:
                prefs.sync_seen(self.hub, inc["digest"])

        def keep():
            self.set_notice(None)
            prefs.sync_seen(self.hub, inc["digest"])
            self.sync_now()

        self.set_notice(f"{inc['machine']} 在 {inc['at'][5:16] if inc.get('at') else '之前'} 把不一樣的設定存到同步資料夾了"
                        f"（釘選、外觀、排序、名字、圖片）：要套用到這台嗎？",
                        [("套用", apply, "primary"), ("不要，用這台的", keep, "secondary")])

    def sync_check(self):
        """打開 Yeep Hub 時：同步資料夾裡有別台存的就問；沒有就把這台的存上去。"""
        from . import prefs
        if not prefs.sync_dir(self.hub):
            return None
        try:
            inc = prefs.sync_incoming(self.hub)
        except Exception:  # noqa: BLE001
            inc = None
        if inc:
            self.ask_sync(inc)
        else:
            self.sync_now(quiet=True)
        self.schedule_sync()
        return inc

    def schedule_sync(self):
        if getattr(self, "_sync_job", None) is not None:
            return

        def tick():
            self._sync_job = None
            from . import prefs
            if prefs.sync_dir(self.hub):
                self._safely(lambda: self.sync_now(quiet=True))
                self.schedule_sync()
        try:
            self._sync_job = self.root.after(self.SYNC_EVERY_MS, tick)
        except tk.TclError:
            self._sync_job = None

    def set_theme(self, key):
        if key not in THEMES and key != "auto":
            return
        self.theme_pref = key
        self.theme = self.resolve_theme()
        self.hub.ui_set("theme", key)
        self.img = Images()
        self.build(first_screen=True)

    def toggle_group(self, gid):
        closed = list(self.hub.ui_get("groups_closed", []) or [])
        if gid in closed:
            closed.remove(gid)
        else:
            closed.append(gid)
        self.hub.ui_set("groups_closed", closed)
        self.layout()
        return "break"

    def toggle_sort(self):
        keys = [k for k, _n in self.SORTS]
        self.sort = keys[(keys.index(self.sort) + 1) % len(keys)] if self.sort in keys else "used"
        self.hub.ui_set("sort", self.sort)
        self.layout()

    def toggle_view(self):
        keys = [k for k, _n in self.VIEW_MODES]
        self.set_view_mode(keys[(keys.index(self.view_mode()) + 1) % len(keys)])

    def toggle_theme(self):
        self.set_theme("dark" if self.theme != "dark" else "light")

    def close_mode(self):
        """✕ 要做什麼。右下角有圖示（Windows）時預設藏到那裡，不然縮到工作列。"""
        default = "tray" if self.tray_ok() else "minimize"
        m = self.hub.ui_get("close_mode", default)
        if m == "tray" and not self.tray_ok():
            m = "minimize"            # 沒有圖示（Mac、或放不上去）就縮到工作列，不然叫不回來
        return m if m in dict(self.CLOSE_MODES) else default

    def toggle_ui(self, key, default, on_text, off_text):
        on = not self.hub.ui_get(key, default)
        self.hub.ui_set(key, on)
        self.show_flash(on_text if on else off_text, force=True)
        if key == "auto_check":
            self.schedule_auto_check()
        return on

    def toggle_ai_auto(self):
        on = not self.hub.ui_get("ai_auto", False)
        self.hub.ui_set("ai_auto", on)
        if on and self.ai is None:
            self.ai_start()
        self.show_flash("打開 Yeep Hub 時會自動開 AI 連線" if on else "AI 連線不再自動開", force=True)

    def set_close_mode(self, mode):
        self.hub.ui_set("close_mode", mode)
        self.show_flash(dict(self.CLOSE_MODES).get(mode, ""), force=True)
