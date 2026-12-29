"""Yeep Hub 的視窗（tkinter，標準函式庫，Python 3.9 可以跑，不用裝任何套件）。

設計（v0.2.0）
  ‧ 上方漸層標題列：名字、一句話總覽（幾個有新版、幾個等你收）、搜尋（Ctrl+F，Enter 直接開第一個）。
  ‧ 篩選小標籤：全部／有新版／等你收／已安裝／還沒裝；排序：常用（開最多次的在前）或名稱；
    釘選 ☆ 的軟體排在最前面。軟體按 apps.json 的 group 分組。
  ‧ 卡片：截圖、圖示、版本和狀態小標籤、說明、更新區（更新／稍後／略過這一版，下載中可以取消）、
    擁有者區（Claude 準備好的版本＋雲端測試＋收更新）、按鈕（開啟、更多 ⋯）。
  ‧ 兩種排法：卡片（有截圖，視窗寬就多欄）和精簡（沒有截圖，軟體很多時一眼看完）。
  ‧ 淺色／深色：跟著 Windows 的設定，也可以自己切換（會記住）。
  v0.4.0：
  ‧ 外觀選單：清爽、深色、日系動漫、韓系四種風格；標題列和卡片可以換成自己的圖片（會動的 GIF 也可以）。
  ‧ 最上面一列「常用」：釘選 ☆ 的軟體排成一列小圖示，點一下就打開（軟體多的時候最好找）。
  ‧ 卡片上緣是軟體顏色的漸層；下載、安裝時這條漸層就是進度條。
  ‧ 動態島：標題列中間的黑色膠囊，平常是總覽，有事在跑時會伸長顯示進度（滑過去看全部）。
  ‧ 畫面由上到下：0 標題列、1 提醒（舊捷徑）、2 常用、3 篩選、4 起是各組的卡片。
  ‧ 軟體變多也不擠：欄數跟著視窗寬度走，按鈕放不下會換行，內容超出可以捲動；自我測試會用 40 個假軟體檢查。
花時間的事（查版本、下載、安裝、收更新）都在背景執行緒做，畫面不會卡住；結果用 queue 傳回畫面。
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import traceback
import webbrowser
from tkinter import filedialog, messagebox, ttk

from . import ROOT, __version__, config, estimate, procs, sources, textfix
from . import hotkey as HK
from . import jumplist, looks, paint, media, shortcuts, stalls, stillpaint
from .taskbar import set_app_id, set_dpi_aware, window_dpi
from .hub import Hub

# ---- 拆檔（v0.33.0）：小元件在 gui_base、小視窗在 gui_dialogs、卡片在 gui_cards；名字全部帶進來，對外照舊用 yeephub.gui ----
from . import gui_ai, gui_base, gui_cards, gui_coverpick, gui_dialogs, gui_fridge, gui_notes, gui_preview, gui_progress, gui_wall, gui_welcome  # noqa: E402
from .gui_base import *  # noqa: E402,F401,F403
from .gui_preview import *  # noqa: E402,F401,F403
from .gui_dialogs import *  # noqa: E402,F401,F403
from .gui_progress import *  # noqa: E402,F401,F403
from .gui_ai import *  # noqa: E402,F401,F403
from .gui_welcome import *  # noqa: E402,F401,F403
from .gui_notes import *  # noqa: E402,F401,F403
from .gui_coverpick import *  # noqa: E402,F401,F403
from .gui_cards import *  # noqa: E402,F401,F403
from .gui_wall import *  # noqa: E402,F401,F403
from .gui_fridge import *  # noqa: E402,F401,F403
from . import gui_win_background, gui_win_menu, gui_win_receive  # noqa: E402
from .gui_win_receive import ReceiveMixin  # noqa: E402
from .gui_win_background import BackgroundMixin  # noqa: E402
from .gui_win_menu import MenuMixin  # noqa: E402
from . import gui_win_keys, gui_win_layout, gui_win_wall  # noqa: E402
from .gui_win_layout import LayoutMixin  # noqa: E402
from .gui_win_keys import KeysMixin, Palette  # noqa: E402
from .gui_win_wall import WallMixin  # noqa: E402

_PARTS = (gui_base, gui_preview, gui_dialogs, gui_progress, gui_ai, gui_welcome, gui_notes, gui_coverpick, gui_cards, gui_wall, gui_fridge, gui_win_receive, gui_win_background, gui_win_menu,
          gui_win_layout, gui_win_keys, gui_win_wall)


# ---------------------------------------------------------------------------
# 主視窗
# ---------------------------------------------------------------------------
def _gone(fn):
    """排著的工作是某個元件自己的方法，那個元件已經不在了（中途換了首頁、顏色，整個畫面重做）：不要做（v0.73.0；以前會寫進錯誤紀錄）。"""
    w = getattr(fn, "__self__", None)
    if not isinstance(w, tk.Misc):
        return False
    try:
        return not int(w.tk.call("winfo", "exists", w._w))
    except tk.TclError:
        return True


class HubWindow(ReceiveMixin, BackgroundMixin, MenuMixin, LayoutMixin, KeysMixin, WallMixin):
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
        geo, self.open_zoomed = self._start_geometry()       # 上次的大小、位置；上次是放到最大的嗎
        self._asked = tuple(int(n) for n in re.match(r"(\d+)x(\d+)", geo).groups())
        root.geometry(geo)
        root.minsize(560, 420)
        self._geo_job = None
        textfix.install(root)
        stalls.install()                          # 之後建立的按鈕、綁定都會計時（v0.61.0）；沒有在記的時候幾乎不花時間
        self.stalls = stalls.Recorder(root, hub.note_stall)
        self.f = Fonts(root)
        self.dark_probe = system_dark             # 測試可以換掉
        self._tip = None
        self.settings_dlg = None
        self.looks_dlg = None
        self.rollback_dlg = None
        self._shown = None
        self.wall_notes = {}          # 封面牆：打不開、更新失敗…要讓你看到的訊息（v0.67.0）
        self._load_view_prefs()
        self.sort = hub.ui_get("sort", "used")
        self.filter = "all"
        self.pins = hub.pins()
        self.kb_aid = None                         # 方向鍵選到的卡片（v0.32.0）
        self.search = tk.StringVar(root)
        self.search.trace_add("write", lambda *a: (self._search_placeholder(), self.layout()))
        self.notice_state = None      # 畫面上方的提醒（舊捷徑）：{"text", "buttons": [(文字, 函式, 樣式)]}
        self.pictures = {}            # 使用者的圖片：{路徑: looks.Picture}
        self.flash = None             # 動態島上短暫顯示的一句話：(文字, 到什麼時候)
        self._flash_job = None
        self._hdr_anim = None
        self.island = None
        self._closed = False
        self.ai = None                  # AI 連線（ai/bridge.py）；預設關閉，按標題列的「AI」開
        self.ai_events = []             # 最近 AI 做了什麼：[(時間, 文字)]
        self.ai_dlg = None
        self.palette = self.versions_dlg = self.notes_dlg = None
        self.hotkey = None              # Ctrl+Alt+Y（只有 Windows、只在 Yeep Hub 開著時；hotkey.py）
        self._focus_job = None          # 專注模式到時間自動結束（只排一次，不輪詢）
        self.log_dlgs = []
        self._idle_job = self._data_job = None     # 閒置休眠、視窗回到前面時讀即時數據（v0.7.0）
        self._job_chain = None                     # 一個一個收：收完一個、稍等再接下一個（v0.9.0）
        self._batch, self._batch_total = [], 0     # 一次選好要收的（v0.9.0）
        self.receive_dlg = None
        self.busy_dlg = None
        self._dpi_job = None                       # 換螢幕查縮放（v0.8.0）
        self._mark_job = None                      # 另一邊正在收更新時，每 10 秒看一次紀錄檔（收完就停，v0.9.0）
        self._pub_job = None                       # 剛發佈：2、5、10 分鐘後再查一次網站（v0.20.0）
        self.dpi_finder = window_dpi
        self._receive_chain = False
        self.sleeping = False
        self.minibar = self.plugins_dlg = self.activity_dlg = self.health_dlg = self.stall_dlg = None
        self.move_dlg = self.restore_dlg = None
        self.check_dlg = None                      # 收更新前檢查（v0.9.1）
        self.summary_dlg = None                    # 一個一個收的總結（v0.10.0）
        self.on_quit = None                        # 真的結束時（main 停掉「只開一個」的伺服器）
        self.tray = None                           # 右下角的小圖示（v0.11.0，Windows；main 放上去）
        self._last_note = None                     # 最近一個通知說的是哪個軟體（點了通知就跳過去，v0.13.0）
        self.call_me = set()                      # 收更新進度按了「好了再叫我」的：收完一定跳通知（v0.68.0）
        self.recv_done = {}                       # 剛收完的：寫在「待收」的位置，一分鐘後收掉（v0.58.0）
        self.progress_dlgs = []                    # 背景收更新的「看進度」（v0.13.0）
        self._bg_job = None                        # 藏在背景時看收更新紀錄（v0.11.0）
        self._auto_job = self._close_job = None    # 自動檢查更新、關掉時自動更新（v0.12.0）
        self._quick_job, self._quick_busy = None, False   # 新版一發佈就通知（v0.21.0）
        self._later_jobs = set()
        self._recv_pending, self._recv_job, self._recv_last = {}, None, 0.0    # v0.19.0：背景收更新的進度併在一起更新
        self._refresh_t = None
        self._batch_results, self._batch_t0 = [], None
        # 拖曳改大小（v0.10.0）：連續改大小時，重排卡片、換行、標題列等停下來再做一次（settle）
        self.resizing = False
        self._deferred = {}
        self._settle_job = self._live_job = None
        self._last_size, self._last_resize_t, self._live = None, 0.0, False
        self._hdr_w = 0
        _WINDOWS.append(self)
        self.build()
        self._live_job = root.after(LIVE_AFTER_MS, self._go_live)
        self._desk_job = root.after(2500, self.check_desktop_config)   # Claude Desktop 的設定被蓋掉了嗎（v0.10.0）
        root.bind("<FocusIn>", self.on_focus_in, add="+")
        root.bind("<FocusOut>", self.on_focus_out, add="+")
        root.bind("<Control-f>", lambda e: self.focus_search())
        root.bind("<Control-k>", lambda e: self.open_palette())
        if sys.platform == "darwin":
            root.bind("<Command-k>", lambda e: self.open_palette())
        root.bind("<KeyPress>", self.on_key, add="+")
        if HK.GlobalHotkey.supported() and not getattr(hub, "demo_root", None) and hub.ui_get("hotkey", True):
            self.hotkey = HK.GlobalHotkey(lambda: self.q.put(("hotkey",)))
            self.hotkey.start()
        root.bind("<F5>", lambda e: self.start_refresh(auto=False))
        self._after = root.after(100, self._poll)

    # ---- 建畫面（換主題時整個重建） ----
    DIALOGS = ("palette", "versions_dlg", "settings_dlg", "looks_dlg", "welcome_dlg", "rollback_dlg", "plugins_dlg", "activity_dlg",
               "health_dlg", "receive_dlg", "check_dlg", "summary_dlg", "busy_dlg", "stall_dlg", "move_dlg", "restore_dlg", "ai_dlg", "cover_dlg", "notes_dlg")

    def build(self, first_screen=False):
        """整個畫面重建。first_screen（v0.53.0，換外觀、換排法用）：先畫看得到的卡片，其他的一次幾張接著畫，不用等全部好。"""
        with self.hub.same_moment(), self._swap():
            self._build(first_screen)

    # ---- 換外觀、換首頁：整個一次換過去（v0.88.0）----
    _whole = _whole_at = None

    @contextlib.contextmanager
    def _swap(self):
        """整個視窗先蓋著原本的樣子，新的排好、看得到的都畫好了才拿掉（stillpaint）。
        以前是全部拆掉 → 一片空白 → 標題列 → 封面或卡片一塊一塊補：在 Windows 上拍下來，中間有兩到四個畫到一半的樣子。
        剛打開、藏在右下角時沒有畫面可以蓋，照原本的順序排：這時候先趕著排的話，封面會排兩三次，軟體多的時候打開慢三成（v0.90.0）。"""
        if not self.root.winfo_viewable():
            yield
            return
        if self._whole is None:
            self._whole = stillpaint.Hold(self.root, self.root, ready=self._painted)
        self._whole_at = self._spot()
        with self._whole:
            yield
            if self._whole.depth == 1:
                self._flush_layout()

    def _spot(self):
        r = self.root
        return r.winfo_rootx(), r.winfo_rooty(), r.winfo_width(), r.winfo_height()

    def _painted(self):
        """看得到的都放上去、畫好了沒。封面的圖一定等（一次畫一小步）；元件看還少幾個（Settled）。"""
        wall = self.wall
        if wall is not None and wall.winfo_manager() and any(not t.drawn and wall._on_screen(t) for t in wall.tiles.values()):
            return False
        if self._settled is None:
            self._settled = Settled(self._missing)
        return self._settled()

    _settled = None

    def _missing(self):
        """看得到的地方還有幾個沒出現。"""
        if self.wall is not None:
            side = self.side
            return 0 if not side.winfo_manager() else unmapped(side) if side.winfo_ismapped() else 1
        if not self.inner.winfo_viewable():
            return 1
        n, top, h = 0, self.root.winfo_rooty(), self.root.winfo_height()
        for aid in self._shown or ():
            card = self.cards.get(aid)
            if card is None or not card.winfo_manager():
                continue
            if not card.winfo_viewable():
                n += 1
                continue
            y = card.winfo_rooty() - top
            if y < h and y + card.winfo_height() > 0:                    # 要捲才看得到的不等
                n += unmapped(card) + bool(card.unfilled)
        return n

    spare_top = None                # 小視窗換樣子時先留著的那個視窗，下一個小視窗接著用（v0.89.0）

    def _build(self, first_screen):
        self.t = t = THEMES[self.theme]
        try:                                     # v0.18.0：開著「其他軟體跟著 Yeep Hub 的外觀」→ 換外觀時一起寫共用設定（一樣就不寫）
            self.hub.push_look(self.theme == "dark")
        except Exception:  # noqa: BLE001
            pass
        forget_widths()
        self._scale = None
        self._dock_drawn = self._filters_drawn = None      # 整個重建：上面幾列、篩選都要重畫
        self.paint = paint.Painter(self.root)      # 按鈕、圓角的圖：換外觀、換縮放時全部重做（v0.50.0）
        self._stop_header_anim()
        if self.island is not None:
            self.island.stop()
        for name in self.DIALOGS:                  # 開著的小視窗會跟著被拆掉：先好好關掉，不然下次按「設定」是空的（v0.52.0）
            dlg = getattr(self, name, None)
            if dlg is not None:
                dlg.close()
                setattr(self, name, None)
        try:                                        # 重建前捲動區多寬（v0.53.0）：新的還沒排版時先照這個排，不用做兩次
            w = self.scroll.canvas.winfo_width() if getattr(self, "scroll", None) is not None else 0
            self._known_w = w if w > 1 else 0
        except tk.TclError:
            self._known_w = 0
        if self._hold is not None:                  # 蓋著的那張是舊畫面的（v0.87.0）：先拿掉，不然新畫面會被它蓋住
            self._hold.lift()
            self._hold = None
        for w in self.root.winfo_children():
            if w is not self.spare_top:             # 換樣子的小視窗留在原地，等一下在裡面重做（_Dialog.redo）
                remove(w)
        drop_timers(self.root)
        self._was, self.cards, self.sections = self.cards, {}, {}
        self.wall = self.side = None
        self._fill_job = False
        self._hdr_w = 0
        self._style()
        if self.home == "wall":                    # 封面牆（v0.67.0）：標題列、提醒固定在上面，下面左邊封面、右邊要處理的事
            top, chips_in = self._wall_shell()
        else:
            self.root.configure(bg=t["bg"])
            # 整個畫面（標題列、篩選、卡片）都在可以捲動的區域裡：視窗再矮也不會把卡片擠不見
            self.scroll = ScrollFrame(self.root, self)
            self.scroll.grid(row=0, column=0, sticky="nsew")
            self.scroll.on_view = self._lazy_shots_soon
            if self._known_w:
                self.scroll.canvas.itemconfigure(self.scroll._win, width=self._known_w)
            self.inner = top = chips_in = self.scroll.inner
            self.inner.columnconfigure(0, weight=1)
            for r in range(4):
                self.root.rowconfigure(r, weight=1 if r == 0 else 0)
        flat = self.wall is not None
        page = t["wall"] if flat else t["bg"]
        glass = "flat" if flat else "glass"
        # 漸層標題列（封面牆是平的）
        self.header = tk.Canvas(top, highlightthickness=0, bd=0, width=1, height=px(self, 78) if flat else 150, bg=page if flat else t["grad"][0])
        self.header.grid(row=0, column=0, sticky="ew")
        self.header.bind("<Configure>", lambda e: self._queue_header())
        self.island = looks.Island(self.header, self.f.bold, self.f.small, on_resize=self._queue_header)
        if flat:
            self.island.BG, self.island.FG, self.island.SUB = t["side"], t["side_fg"], t["side_sub"]
            self.island.TRACK = t["side_line"]
        elif t.get("clear"):                  # 清爽、深色：動態島比標題列深一點，不搶按鈕（v0.50.0；以前是整塊白的）
            self.island.BG, self.island.FG = _mix(t["grad"][0], "#000000", 0.30), "#ffffff"
            self.island.SUB, self.island.TRACK = "#c3cdf0", _mix(t["grad"][1], "#ffffff", 0.15)
        elif int(t["bg"][1:3], 16) > 128:     # 其他淺色外觀：白底強調色字（v0.24.0，以前黑底對比太重）
            self.island.BG, self.island.FG = t["glass"], t["glass_fg"]
            self.island.SUB, self.island.TRACK = t["muted"], t["border"]
        self.island.lines = self.island_lines()
        self.hdr_icon = self.img.fit(asset("icons/yeephub.png"), px(self, 34))
        # 標題列的按鈕：一顆一顆直接放在 Canvas 上（後面是漸層，每顆的圓角要配自己那裡的顏色）
        self.check_btn = Btn(self.header, self, "⟳ 檢查更新", command=lambda: self.start_refresh(auto=False), kind=glass)
        self.view_btn = Btn(self.header, self, self._view_text(), command=self.toggle_view, kind=glass,
                            tip="換一種排法：封面牆、卡片、精簡、列表")
        self.looks_btn = Btn(self.header, self, "✿ 換樣子", command=self.on_looks, kind=glass)
        self.ai_btn = Btn(self.header, self, self._ai_btn_text(), command=self.on_ai, kind=glass)
        self.more_btn = Btn(self.header, self, "⋯", command=self.on_settings, kind=glass, tip="設定和其他功能")
        self.side_btn = Btn(self.header, self, "更新", command=self.toggle_side, kind="flat", color=t["accent"])   # 封面牆、窄的視窗才用得到
        self.hdr_btns = [self.check_btn, self.view_btn, self.looks_btn, self.ai_btn, self.more_btn]
        if flat:
            self.hdr_btns.remove(self.view_btn)        # 「換樣子」裡就有
        if not self.hub.owner_mode and self.ai is None and not self.hub.ui_get("ai_auto", False):
            self.hdr_btns.remove(self.ai_btn)          # 一般使用者沒在用 AI 連線就不放上面（v0.52.0）；在「⋯」→「進階」
            self.ai_btn.place_forget()
        # 收更新的地方（v0.15.0，使用者：「除了幫各個軟體更新外，也要有地方可以收更新」）：擁有者的電腦上，標題列第一顆
        self.recv_btn = None
        if self.hub.show_owner:
            self.recv_btn = Btn(self.header, self, "⇩ 收更新", command=self.open_receive_batch, kind=glass)
            if not flat:                               # 封面牆：右邊那一塊就是收更新的地方
                self.hdr_btns.insert(0, self.recv_btn)
        self.badge = None
        if self.hub.show_owner:
            self.badge = Pill(self.header, self, "擁有者模式", t["owner"] if flat else t["on_grad"],
                              t["owner_bg"] if flat else _mix(t["grad"][0], "#ffffff", 0.22),
                              outer=page if flat else _mix(t["grad"][0], t["grad"][1], 0.15))
        elif self.hub.present and flat:
            self.badge = self.wall_mark("展示模式 ✕", self.toggle_present, "#7c3aed")
        elif self.hub.present:     # 展示模式（v0.26.0）：標題旁一個小標籤，點一下結束
            self.badge = tk.Label(self.header, text="展示模式 ✕", font=self.f.chip, fg="#ffffff", bg="#7c3aed",
                                  padx=8, pady=1, cursor="hand2")
            self.badge.bind("<ButtonRelease-1>", lambda e: self.toggle_present())
        # 專注中：標題旁邊一個小標籤，點一下結束
        self.focus_badge = tk.Label(self.header, text="", font=self.f.chip, fg="#ffffff", bg="#1f2937",
                                    padx=8, pady=1, cursor="hand2")
        self.focus_badge.bind("<ButtonRelease-1>", lambda e: self.focus_off())
        if flat:
            self.focus_badge = self.wall_mark("", self.focus_off, "#1f2937")
        self._schedule_focus_end()
        fbg, ffg, fhint = t.get("field", "#ffffff"), t.get("field_fg", "#111827"), t.get("field_hint", "#8a92a0")
        if flat:
            fbg, ffg, fhint = t["pill"], t["text"], paint.readable(t["muted"], t["pill"], 4.5)
        self.search_box = RoundFrame(self.header, self, r=21 if flat else 10, fill=fbg, outer=page if flat else t["grad"][0])
        self.search_box.columnconfigure(1, weight=1)
        mag = self.paint.icon("search", px(self, 16), fhint, fbg)
        ml = tk.Label(self.search_box, image=mag, bg=fbg, bd=0)
        ml.image = mag
        ml.grid(row=0, column=0, padx=(px(self, 18 if flat else 12), px(self, 8)))
        self.search_entry = tk.Entry(self.search_box, textvariable=self.search, font=self.f.body, bd=0,
                                     relief="flat", bg=fbg, fg=ffg, insertbackground=ffg,
                                     highlightthickness=0)
        self.search_entry.grid(row=0, column=1, sticky="ew", ipady=px(self, 8 if flat else 6), pady=px(self, 3 if flat else 2))
        # 沒打字時告訴你可以打什麼（v0.50.0：以前是空白一條，第一次用不知道能幹嘛）
        self.search_ph = tk.Label(self.search_box, text=self.SEARCH_PH, font=self.f.body, fg=fhint, bg=fbg, bd=0,
                                  cursor="xterm")
        self.search_ph.wrap = False
        self.search_ph.bind("<Button-1>", lambda e: self.search_entry.focus_set())
        self.search_hint = tk.Label(self.search_box, text="Ctrl+K 指令", font=self.f.small, fg=fhint, bg=fbg)
        self.search_hint.grid(row=0, column=2, padx=(6, px(self, 18 if flat else 12)))
        self.search_box.lift_corners()
        self._search_placeholder()
        self.search_entry.bind("<Return>", lambda e: self.open_first())
        self.search_entry.bind("<Escape>", lambda e: self.search.set(""))
        # 提醒（舊捷徑）
        self.notice = tk.Frame(top, bg=t["wall"] if flat else t["warn_bg"], highlightthickness=0 if flat else 1, highlightbackground=t["border"])
        self.notice.columnconfigure(0, weight=1)
        # 常用（釘選的軟體排成一列）
        self.dock = tk.Frame(self.inner, bg=t["bg"])
        self.dock.columnconfigure(0, weight=1)
        # 篩選
        self.filters = Flow(chips_in, page, hgap=6)
        if not flat:
            self.filters.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(12, 4))
            self.scroll.on_width = self._on_width
        # 空白狀態（v0.15.0）：一句話＋下一步的按鈕，不是空白一片
        self.empty = tk.Frame(self.inner, bg=t["bg"], pady=28)
        self.empty.columnconfigure(0, weight=1)
        self.empty_lbl = Para(self.empty, font=self.f.h3, fg=t["sub"], bg=t["bg"], justify="center")
        self.empty_lbl.grid(row=0, column=0)
        self.empty_sub = Para(self.empty, font=self.f.body, fg=t["muted"], bg=t["bg"], justify="center")
        self.empty_sub.grid(row=1, column=0, pady=(4, 10))
        self.empty_btns = tk.Frame(self.empty, bg=t["bg"])
        self.empty_btns.grid(row=2, column=0)
        # 最下面一行：檢查時間
        self.status = tk.Label(self.root, text="", font=self.f.small, fg=t["muted"], bg=page, anchor="w",
                               justify="left", padx=px(self, 24) if flat else PAD, pady=6)
        if not flat:
            self.status.grid(row=1, column=0, sticky="ew")
        self.root.columnconfigure(0, weight=1)
        # 只聽視窗本身的改大小、移動：root.bind 的話每個子元件改大小都會叫一次 Python（拖曳時幾千次，v0.10.0）
        if getattr(self, "_root_conf_cmd", None) is None:
            self._root_conf_cmd = self.root.register(self._root_conf_cb)
        self.root.tk.call("bind", self.root._w, "<Configure>",
                          'if {"%%W" eq "%s"} {%s %%w %%h}' % (self.root._w, self._root_conf_cmd))
        # 縮到工作列（自己按 _ 也算）：開始看收更新紀錄、收完跳通知（v0.11.0）
        if getattr(self, "_unmap_cmd", None) is None:
            self._unmap_cmd = self.root.register(lambda: self.bg_watch())
        self.root.tk.call("bind", self.root._w, "<Unmap>",
                          'if {"%%W" eq "%s"} {%s}' % (self.root._w, self._unmap_cmd))
        self._cols = None
        self.draw_notice()
        self.draw_dock()
        self.layout(first_screen=first_screen)
        self.show_status(self.errors)
        self._draw_header()

    def _root_conf_cb(self, w, h):
        try:
            w, h = int(w), int(h)
        except ValueError:
            return
        self._on_root_conf(_Ev(self.root, w, h))

    def _on_root_conf(self, e):
        if e.widget is self.root:
            if self._whole is not None and self._whole.top is not None and not self._whole.depth and self._spot() != self._whole_at:
                self._whole.lift()             # 換到一半視窗被拖走：蓋著的那張不會跟著走
            self._note_resize(e.width, getattr(e, "height", 0))
            self._wrap_status()
            if self._dpi_job is None and not getattr(self, "_closed", False):
                self._dpi_job = self.root.after(400, self._dpi_tick)   # 移動、改大小停下來之後才查一次

    def _wrap_status(self):
        if self.defer("status", self._wrap_status):
            return
        try:
            side = int(str(self.status.cget("padx")))
            self.status.configure(wraplength=max(200, self.root.winfo_width() - 2 * side - 12))
        except tk.TclError:
            pass

    # ---- Claude Desktop 的設定（v0.10.0）----
    def check_desktop_config(self, has=None):
        """打開時看一次：以前加進 Claude Desktop 過、現在設定裡卻沒有 Yeep Hub（被 Claude Desktop 存回去蓋掉）→ 上面提醒。
        只讀這台電腦的一個小檔。設定裡有的話記下來（以後被蓋掉才知道要提醒）。回傳有沒有提醒。"""
        self._desk_job = None
        if self._closed or getattr(self.hub, "demo_root", None):
            return False
        from .ai import mcp_server as MS
        try:
            has = MS.desktop_has_us() if has is None else has
        except Exception:  # noqa: BLE001
            return False
        if has:
            if not self.hub.ui_get("ai_desktop_added", False):
                self.hub.ui_set("ai_desktop_added", True)
            return False
        if not self.hub.ui_get("ai_desktop_added", False) or self.notice_state:
            return False
        self.set_notice("Claude Desktop 的設定裡沒有 Yeep Hub 了（Claude Desktop 開著的時候可能把設定存回去、蓋掉了）。"
                        "要用 Claude 看 Yeep Hub 的話：先完全結束 Claude Desktop，再加一次。",
                        [("再加一次…", self.readd_desktop, "primary"),
                         ("不用了", self.forget_desktop, "ghost")])
        return True

    def readd_desktop(self):
        self.set_notice(None)
        self.on_ai()
        if self.ai_dlg is not None:
            self.ai_dlg.on_desktop()

    def forget_desktop(self):
        self.hub.ui_set("ai_desktop_added", False)
        self.set_notice(None)

    # ---- 拖曳改大小不卡（v0.10.0） ----
    def _go_live(self):
        self._live_job = None
        self._live = True
        self.stalls_start()

    def stalls_start(self):
        """開始記「畫面停住」（v0.61.0）：剛打開那一下不算（打開速度另外有記）；視窗在前面才記，藏起來、閒置就停（sleep）。"""
        if self._closed or not self._live or self.hidden():
            return
        try:
            if self.root.focus_displayof() is not None:
                self.stalls.start()
        except tk.TclError:
            pass

    STALL_AWAY_MS = 200

    def stalls_pause(self):
        """視窗不在前面了（v0.61.0）：不記，也不再每 50 毫秒醒來一次。焦點在自己的小視窗（設定、體檢）不算離開。"""
        if self._closed:
            return
        try:
            away = self.hidden() or self.root.focus_displayof() is None
        except tk.TclError:
            away = True
        if away:
            self.stalls.stop()

    def _note_resize(self, w, h):
        """視窗大小變了。第一下馬上照常重排（最大化、還原只有一下）；接著 RESIZE_AGAIN_MS 內又變、或滑鼠按著邊框 → 拖曳中：
        裡面的內容先整塊不動（_on_width），貴的工作（卡片換行、重排欄數、常用列、標題列）記著，停下來再一次做完。
        剛打開的前 1.5 秒不算（開視窗時會連續改好幾次）。"""
        if (w, h) == self._last_size or self._closed:
            return
        self._last_size = (w, h)
        now = time.monotonic()
        if self._live and (now - self._last_resize_t < RESIZE_AGAIN_MS / 1000 or mouse_down()):
            self.resizing = True
        self._last_resize_t = now
        self._settle_later(RESIZE_SETTLE_MS)

    def _settle_later(self, ms):
        if self._settle_job is not None:
            try:
                self.root.after_cancel(self._settle_job)
            except tk.TclError:
                pass
        self._settle_job = self.root.after(ms, self._settle_tick)

    def _settle_tick(self):
        """停了 RESIZE_SETTLE_MS：放開滑鼠了就重排；還按著的話多等一下（慢慢拖的時候中間停一下很常見，每停一次就重排會一頓一頓）。"""
        if self.resizing and time.monotonic() - self._last_resize_t < RESIZE_HOLD_MS / 1000 and mouse_down():
            self._settle_later(60)
            return
        self.settle()

    # ---- 排好了才畫（v0.62.0）----
    _hold = None

    @contextlib.contextmanager
    def still(self):
        """這一段的重排、重畫做完才一次出現（stillpaint.Hold）；出來之前把排著的換行、對齊、標題列也一起做完，
        不要畫好了又跳一下。可以一層包一層，只有最外面那層做。"""
        hold, canvas = self._whole, self.scroll.canvas
        if hold is None or not (hold.depth or hold.top is not None):      # 換外觀那張還蓋著就接著用同一張：底下還沒畫好，再拍一張拍到的是舊的
            if self._hold is None or self._hold.widget is not canvas:
                self._hold = stillpaint.Hold(canvas, self.root)
            hold = self._hold
        with hold:
            yield
            if hold.depth == 1:
                self._flush_layout()

    FLUSH_MAX = 8               # 對齊一列高度要看兩三次才穩定；最多看幾次

    def _flush_layout(self):
        """排著的（換行、按鈕換排、對齊一列高度、標題列）現在就做完。"""
        try:
            for _ in range(self.FLUSH_MAX):
                if self._closed:
                    return
                self.root.update_idletasks()
                if not self._even_job and not self._header_job:
                    return
                if self._header_job:                # 先讓寬度確定再畫標題列：先畫的話寬度一變又要再畫一次
                    self._draw_header()
                if self._even_job:
                    self.even_rows()
        except (AttributeError, tk.TclError):
            pass

    def _on_width(self):
        """捲動區的寬度變了：拖曳中先不動；不然先算好幾欄、再改寬度，卡片只重排一次（以前先用舊的欄數排一次、再換欄數排一次）。
        v0.62.0：最大化、還原（只變一下）也等這一輪事件處理完，整個排好才畫。"""
        if self._closed or self.defer("width", self._on_width):
            return
        if self._live:
            if self._width_job is None:
                self._width_job = self.root.after(0, self._width_tick)
            return
        self._apply_width()

    _width_job = None

    def _width_tick(self):
        self._width_job = None
        if self._closed or self.defer("width", self._on_width):
            return
        with self.still():
            self._apply_width()

    def _apply_width(self):
        if self._cols is not None:
            if self._layout_job:
                try:
                    self.root.after_cancel(self._layout_job)
                except tk.TclError:
                    pass
            self._relayout_cols()
        self.scroll.fit_width()

    def defer(self, key, fn):
        """拖曳中：把 fn 記下來（同一個 key 只留一個），回傳 True；不是拖曳中回傳 False（呼叫的人照常做）。"""
        if not self.resizing:
            return False
        self._deferred[key] = fn
        return True

    def settle(self):
        """拖曳停下來了（或測試要馬上看結果）：把記著的工作做一次。"""
        if self._settle_job is not None:
            try:
                self.root.after_cancel(self._settle_job)
            except tk.TclError:
                pass
        self._settle_job = None
        self.resizing = False
        jobs, self._deferred = self._deferred, {}
        if self._closed:
            return
        if jobs.pop("width", None) is not None:         # 寬度一起排，不要另外排一輪（v0.62.0）
            jobs = {"width": self._apply_width, **jobs}  # 不能用 dict(…, **jobs)：有的 key 是 ("card", 名字)，會整個失敗、停下來以後沒有重排（v0.73.0 修）
        try:
            with self.still():
                for fn in jobs.values():
                    try:
                        fn()
                    except tk.TclError:
                        pass            # 元件已經被換掉（例如中途換了外觀）
                if self.cards:
                    self.draw_dock()    # 視窗高矮變了，「今天」要不要畫可能不一樣（v0.61.0）；一樣就什麼都不做
        except (AttributeError, tk.TclError):
            pass

    # ---- 換螢幕（v0.8.0）：兩個螢幕縮放不同時，拖過去就用那個螢幕的解析度重排 ----
    def _dpi_tick(self):
        self._dpi_job = None
        self.check_dpi()
        if self._geo_job is not None:                         # 移動、改大小真的停下來了才記（拖曳中不寫檔）
            self.root.after_cancel(self._geo_job)
        self._geo_job = self.root.after(1500, self._geo_tick)

    # ---- 主視窗的大小和位置（v0.73.0）----
    def _start_geometry(self):
        """→ (主視窗要開多大, 上次是不是放到最大)。沒有上次：1100×760，放大的螢幕跟著放大（字也放大，不然一開就很擠）。"""
        root, saved = self.root, self.hub.ui_get("win_geo") or {}
        if not isinstance(saved, dict) or getattr(self.hub, "demo_root", None) and not saved:
            return "1100x760", False
        geo = fit_window(saved.get("geo"), (root.winfo_vrootx(), root.winfo_vrooty(), root.winfo_vrootwidth(), root.winfo_vrootheight()))
        if geo is None:
            k = max(1.0, float(root.tk.call("tk", "scaling")) * 72 / 96)
            geo = f"{int(min(1100 * k, max(1100, root.winfo_screenwidth() * 0.9)))}x{int(min(760 * k, max(760, root.winfo_screenheight() * 0.82)))}"
        return geo, bool(saved.get("zoomed"))

    def win_size(self):
        """視窗現在多大；還沒畫出來時用要開的大小（上次放到最大的用整個螢幕），第一次就排對。"""
        w, h = self.root.winfo_width(), self.root.winfo_height()
        if w > 1 and h > 1:
            return w, h
        if self.open_zoomed:
            return tuple(int(n) for n in self.root.maxsize())
        g = parse_geometry(self.root.geometry())
        return g[:2] if g and g[0] > 1 else self._asked         # 還沒畫出來時 Tk 說自己是 1×1

    def zoom_like_last_time(self):
        """上次是放到最大的：第一次看得到時就放到最大。藏在背景時先不要，不然視窗會自己跳出來。"""
        if not self.open_zoomed:
            return False
        self.open_zoomed = False
        try:
            self.root.state("zoomed")
        except tk.TclError:                                    # Linux 沒有這種狀態
            return False
        return True

    def _geo_tick(self):
        self._geo_job = None
        self.remember_window()

    def remember_window(self):
        """記住主視窗的大小、位置、有沒有放到最大，只存在這台電腦；藏起來、縮在工作列時不記。示範資料不記。"""
        if getattr(self.hub, "demo_root", None) and not getattr(self, "remember_in_demo", False) or self.open_zoomed:
            return None
        try:
            state, geo = self.root.state(), self.root.geometry()
        except tk.TclError:
            return None
        old = self.hub.ui_get("win_geo") or {}
        if state == "zoomed":                                  # 放到最大時不要蓋掉原本的大小：還原回去才會是那個樣子
            new = dict(old if isinstance(old, dict) else {}, zoomed=True)
        elif state == "normal" and (parse_geometry(geo) or (0,))[0] > 200:
            new = {"geo": geo, "zoomed": False}
        else:
            return None
        if new != old:
            self.hub.ui_set("win_geo", new)
        return new

    def check_dpi(self, dpi=None):
        """視窗所在螢幕的 DPI 和現在用的不一樣 → 改 tk scaling、字重算、整個重排。回傳有沒有換。"""
        dpi = dpi if dpi is not None else self.dpi_finder(self.root)
        if not dpi:
            return False
        want = dpi / 72.0
        try:
            cur = float(self.root.tk.call("tk", "scaling"))
        except (tk.TclError, ValueError):
            return False
        if abs(want - cur) < 0.02:
            return False
        self.root.tk.call("tk", "scaling", want)
        for fnt in vars(self.f).values():
            if isinstance(fnt, tkfont.Font):
                fnt.configure(size=fnt.cget("size"))           # 字的大小是「點」：重設一次就用新的 scaling 算像素
        self.rebuild()
        self.show_flash(f"換到另一個螢幕：用 {round(dpi / 96 * 100)}% 重新排版", secs=4)
        return True

    VIEW_MODES = (("wall", "◧ 封面牆"), ("fridge", "❄ 冰箱"), ("normal", "▦ 卡片"), ("compact", "☰ 精簡"), ("list", "≡ 列表"))

    def _load_view_prefs(self):
        """外觀（auto＝跟著系統深淺色）和排法（卡片／精簡／列表）從設定讀出來。"""
        pref = self.hub.ui_get("theme") or "auto"
        self.theme_pref = pref if pref in THEMES or pref == "auto" else "light"
        self.theme = self.resolve_theme()
        self.list_mode = bool(self.hub.ui_get("list", False))
        self.compact = bool(self.hub.ui_get("compact", False)) or self.list_mode
        self._load_home()
        if self.home == "wall":              # 封面牆右邊那張卡片永遠是完整的
            self.list_mode = self.compact = False

    def resolve_theme(self):
        if self.theme_pref != "auto":
            return self.theme_pref
        try:
            return "dark" if self.dark_probe() else "light"
        except Exception:  # noqa: BLE001
            return "light"

    def follow_system_theme(self):
        """「跟著系統」：Windows 換了深／淺色 → 跟著換（視窗回到前面時看一次，不輪詢）。回傳有沒有換。"""
        if self.theme_pref != "auto" or self._closed:
            return False
        want = self.resolve_theme()
        if want == self.theme:
            return False
        self.theme = want
        self.img = Images()
        self.build(first_screen=True)
        return True

    def _view_text(self):
        """按鈕上寫的是「按下去會變成什麼」。"""
        keys = [k for k, _n in self.VIEW_MODES]
        nxt = keys[(keys.index(self.view_mode()) + 1) % len(keys)]
        return dict(self.VIEW_MODES)[nxt]

    # ---- 灰掉的按鈕為什麼不能按、動畫要不要跑（v0.15.0）----
    def show_tip(self, widget, text, secs=None, delay=0, above=False, at=None):
        if self._closed or not text:
            return None
        if self._tip is None:
            self._tip = Tip(self.root, self.t, self.f)
        self._tip.t, self._tip.f = self.t, self.f
        self._tip.show(widget, text, secs, delay=delay, above=above, at=at)
        return self._tip

    def hide_tip(self, widget=None):
        if self._tip is not None:
            self._tip.hide(widget)

    def motion_ok(self):
        """動畫可以跑嗎：「減少動畫」打勾、閒置休眠、專注模式時都不跑。"""
        return not (self.hub.ui_get("reduce_motion", False) or self.sleeping or self.focus_active() or self._closed)

    HDR_LABELS = (("check_btn", "⟳ 檢查更新", "⟳"), ("looks_btn", "✿ 換樣子", "✿"), ("more_btn", "⋯", "⋯"))

    def _hdr_labels(self, short=None):
        """標題列的按鈕：視窗很窄、一排放不下時只留符號（v0.15.0）。"""
        if short is None:
            short = getattr(self, "_hdr_short", False)
        self._hdr_short = short          # True＝只留符號、"mid"＝只收掉「（N 個要修）」（v0.50.0）、False＝全部
        mid, short = short == "mid", short is True
        try:
            for attr, full, small in self.HDR_LABELS:
                getattr(self, attr).configure(text=small if short else full)
            if self.wall is not None:                          # 封面牆：右邊那一塊有寫著字的「檢查更新」，這裡只留圖示
                self.check_btn.configure(text="⟳")
                self.check_btn.tip = "檢查更新"
            self.view_btn.configure(text=self._view_text()[:1] if short else self._view_text())
            self.ai_btn.configure(text=self._ai_btn_text())      # AI 那顆不縮：連著沒要一直看得到
            if self.recv_btn is not None:
                n, fix = self.ready_count()                    # v0.31.0：數字只算真的收得了的；收不了的另外寫
                # v0.61.0：只寫按下去會收幾個。「幾個要修」不寫在按鈕上了（篩選、體檢都有），滑鼠停著看得到
                self.recv_btn.configure(text=("⇩" if short else "⇩ 收更新") + (f" {n}" if n else ""))
                self.recv_btn.tip = f"另外有 {fix} 個現在收不了，要那個對話修" if fix else ""
        except (AttributeError, tk.TclError):
            pass

    def _hdr_btn_width(self):
        return sum(b.winfo_reqwidth() for b in self.hdr_btns) + 6 * max(0, len(self.hdr_btns) - 1)

    SEARCH_PH = "找軟體，Enter 打開；也可以打「有新版」"

    def _search_placeholder(self):
        """搜尋框裡淡淡的提示：有字就藏起來。"""
        try:
            if self.search.get():
                self.search_ph.place_forget()
            else:
                self.search_ph.place(in_=self.search_entry, x=2, rely=0.5, anchor="w")
        except (AttributeError, tk.TclError):
            pass

    # ---- 收更新排時間（v0.16.0，「今晚 23:00 開始一個一個收」）：到時間只提醒，等你按開始 ----
    REMIND_LATE_S = 12 * 3600          # Yeep Hub 那時候沒開：12 小時內打開還會提醒，太久就算了

    def pending_count(self):
        """等你收的有幾個（看卡片上現成的資料，不另外查）。"""
        return sum(1 for c in self.cards.values() if c.v and has_pending(c.v))

    def ready_count(self):
        """(真的可以收的, 有待收但現在收不了、要那個對話修的)。雲端測試還在跑的兩邊都不算（等一下就好）。"""
        ok = fix = 0
        for c in self.cards.values():
            if not (c.v and has_pending(c.v)):
                continue
            if c.v.get("can_receive"):
                ok += not c.v.get("rules_only")          # 只改規則的可以晚點收：不算在數字裡（v0.55.0）
            elif (c.v.get("pending") or {}).get("ci_state") != "running" and not c.v.get("receive_busy"):
                fix += 1
        return ok, fix

    def _style(self):
        t = self.t
        s = ttk.Style(self.root)
        if "clam" in s.theme_names():
            s.theme_use("clam")
        s.configure("Hub.Horizontal.TProgressbar", troughcolor=t["border"], background=t["accent"],
                    bordercolor=t["border"], lightcolor=t["accent"], darkcolor=t["accent"], thickness=8)
        # 捲軸：細細一條、沒有上下箭頭（v0.50.0）
        s.layout("Hub.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
        thumb = _mix(t["border"], t["muted"], 0.35)
        s.configure("Hub.Vertical.TScrollbar", troughcolor=t["bg"], background=thumb, bordercolor=t["bg"], relief="flat",
                    lightcolor=thumb, darkcolor=thumb, arrowsize=px(self, 11), gripcount=0, borderwidth=0)
        s.map("Hub.Vertical.TScrollbar", background=[("active", t["muted"]), ("disabled", t["bg"])],
              lightcolor=[("active", t["muted"]), ("disabled", t["bg"])], darkcolor=[("active", t["muted"]), ("disabled", t["bg"])])
        # 封面牆（v0.67.0）：封面旁邊的、右邊深色那一塊裡面的
        for name, bg, col in (("Wall", t["wall"], _mix(t["wall"], t["muted"], 0.42)), ("Side", t["side"], _mix(t["side"], t["side_sub"], 0.38))):
            st = name + ".Vertical.TScrollbar"
            s.layout(st, [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
                ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
            s.configure(st, troughcolor=bg, background=col, bordercolor=bg, relief="flat", lightcolor=col, darkcolor=col, arrowsize=px(self, 9),
                        gripcount=0, borderwidth=0)
            hot = _mix(col, t["text"] if name == "Wall" else t["side_fg"], 0.3)
            s.map(st, background=[("active", hot), ("disabled", bg)], lightcolor=[("active", hot), ("disabled", bg)],
                  darkcolor=[("active", hot), ("disabled", bg)])
        # 選單（「⋯」、右鍵）：字和顏色跟著外觀
        for k, v in (("font", self.f.body), ("background", t["surface"]), ("foreground", t["text"]),
                     ("activeBackground", _mix(t["surface"], t["accent"], 0.16)), ("activeForeground", t["text"]),
                     ("disabledForeground", t["muted"]), ("selectColor", t["accent"]), ("relief", "flat"),
                     ("borderWidth", 1), ("activeBorderWidth", 0)):
            self.root.option_add(f"*Menu.{k}", v)

    def _header_tick(self):
        self._header_job = None
        self._draw_header()

    def _draw_header(self):
        # 直接畫的時候（換外觀、換圖片），排著的那一次就不用了；不取消的話，視窗關掉後它還會跑（v0.6.0 修）
        if self._header_job:
            try:
                self.root.after_cancel(self._header_job)
            except tk.TclError:
                pass
            self._header_job = None
        c = self.header
        try:
            if not c.winfo_exists():
                return
        except tk.TclError:
            return
        if self.wall is not None:
            return self._draw_header_wall()
        t = self.t
        w = max(c.winfo_width(), 300)
        self._hdr_w = w
        c.delete("all")
        x0, y = PAD + 4, PAD
        tx = x0
        if self.hdr_icon is not None:
            tx = x0 + self.hdr_icon.width() + 12
        title_w = self.f.h1.measure(self.hub.name)
        focus = self.focus_active()
        if focus:
            self.focus_badge.configure(text=self.focus_text() + "　✕")
        badge_w = ((self.badge.winfo_reqwidth() + 10) if self.badge else 0) + \
                  ((self.focus_badge.winfo_reqwidth() + 10) if focus else 0)
        # 很窄：按鈕一排放不下 → 只留符號。寬度用每顆按鈕自己要的寬度加起來算（Label 改字馬上就知道要多寬）：
        # 不能在這裡 update_idletasks——會把還沒處理的改大小先做掉，這一輪讀到的 w 就是舊的（雲端 Linux 動態島跑出標題列）
        self._hdr_labels(False)
        room = w - PAD - (tx + title_w + badge_w + 24)
        if self._hdr_btn_width() > room:                    # 先試著收掉一點字，和名字同一排就不用多佔一排
            self._hdr_labels("mid")
            if self._hdr_btn_width() > room:
                self._hdr_labels(False)
        if self._hdr_btn_width() > w - 2 * x0:
            self._hdr_labels(True)
        btn_w = self._hdr_btn_width()
        btn_h = max([b.winfo_reqheight() for b in self.hdr_btns] or [1])
        same_row = tx + title_w + badge_w + btn_w + 24 <= w - PAD
        line_h = self.f.h1.metrics("linespace")
        pic = self.header_picture()

        def under(x):                       # 漸層在 x 這裡是什麼顏色（圓角外面要配得上）
            return _mix(t["grad"][0], t["grad"][1], x / w)
        row_h = max(line_h, self.hdr_icon.height() if self.hdr_icon else 0, btn_h if same_row else 0)
        mid = y + row_h // 2
        if self.hdr_icon is not None:
            c.create_image(x0, mid, image=self.hdr_icon, anchor="w")
        c.create_text(tx, mid, text=self.hub.name, font=self.f.h1, fill=t["on_grad"], anchor="w")
        bx = tx + title_w + 10
        if self.badge:
            if isinstance(self.badge, Pill):
                self.badge.set_outer(under(bx + self.badge.winfo_reqwidth() / 2))
            c.create_window(bx, mid, window=self.badge, anchor="w")
            bx += self.badge.winfo_reqwidth() + 8
        if focus:
            c.create_window(bx, mid, window=self.focus_badge, anchor="w")
        y_text = y + row_h + 12
        bx = w - PAD - btn_w if same_row else x0
        by = mid if same_row else y_text + btn_h // 2
        for b in self.hdr_btns:
            bw = b.winfo_reqwidth()
            b.set_under(t["glass"] if pic is not None else under(bx + bw / 2))
            c.create_window(bx, by, window=b, anchor="w")
            bx += bw + 6
        if not same_row:
            y_text += btn_h + 10
        # 搜尋框和動態島（平常是總覽，有軟體在下載、安裝、打開時會伸長顯示進度）：
        # 寬的視窗放同一排（v0.50.0，標題列矮了三分之一，卡片早點出現），窄的島在上面
        self.island.painter, self.island.under = (None, None) if pic is not None else (self.paint, under)
        full = w - 2 * x0
        sh = self._search_h()
        room = min(int(full * 0.52), self.island.natural_w())
        self.island.room = None
        self.island.hidden = False
        # 沒有新的話要說（v0.61.0）：不畫，搜尋框用整排。只在「不管之後要說什麼，膠囊都放得進搜尋框右邊」的寬度這樣做
        # （看的是視窗寬度，不是現在那句話多長）；窄的視窗膠囊自己佔一列，藏起來的話一有事整頁會往下跳，所以照舊畫。
        beside = full * 0.48 - 12 >= int(300 * self.ui_scale())
        if self.island.quiet() and beside:
            self.island.hide()
            sw, y_search = full, y_text
            y_text = y_search + max(0, self.island.height() - sh)       # 高度照留：出現的時候標題列不會變高
        elif full - room - 12 >= int(300 * self.ui_scale()) and not self.island.expanded:
            self.island.align, self.island.room = "right", room
            self.island.place(w - x0, y_text + max(0, (sh - self.island.height()) // 2), int(full * 0.52))
            sw, y_search = full - room - 12, y_text
            y_text = y_search + max(0, self.island.height() - sh)
        elif full * 0.48 - 12 >= int(300 * self.ui_scale()):            # 展開中（好幾件事）：島往下長，搜尋框不動
            self.island.align = "right"
            self.island.place(w - x0, y_text, int(full * 0.52))
            sw, y_search = int(full * 0.48) - 12, y_text
            y_text = y_search + max(0, self.island.height() - sh)
        else:
            self.island.align = "center"
            self.island.place(w / 2, y_text, full)
            sw, y_search = full, y_text + self.island.height() + 10
            y_text = y_search
        self.search_box.set_outer(*((t["glass"],) * 2 if pic is not None else (under(x0), under(x0 + sw))))
        c.create_window(x0, y_search, window=self.search_box, anchor="nw", width=sw)
        if sw > int(430 * self.ui_scale()):
            self.search_hint.grid()
        else:
            self.search_hint.grid_remove()
        h = max(y_search, y_text) + sh + PAD
        steps = 96
        for i in range(steps):
            col = _mix(t["grad"][0], t["grad"][1], i / (steps - 1))
            c.create_rectangle(w * i / steps, 0, w * (i + 1) / steps + 1, h, fill=col, outline=col, tags="bg")
        self._stop_header_anim()
        if pic is not None:
            # 自己的圖片蓋滿標題列（會動的 GIF 一格一格換）；字加一點陰影才看得清楚
            frames = pic.cover(w, h)
            c.create_image(w / 2, h / 2, image=frames[0], anchor="center", tags=("bg", "hdrpic"))
            if self.motion_ok() and len(frames) > 1:
                self._hdr_anim = looks.Anim(c, frames, pic.delays, lambda f: c.itemconfigure("hdrpic", image=f))
            else:
                self._hdr_still = frames[0]
            shadow = c.create_text(tx + 1, mid + 1, text=self.hub.name, font=self.f.h1, fill="#000000", anchor="w")
            c.tag_lower(shadow)
        else:
            looks.draw_deco(c, t.get("deco", "orbs"), w, h, t["grad"])
        c.tag_lower("bg")
        if int(c.cget("height")) != h:
            c.configure(height=h)

    def _stretch_header(self):
        """拖曳中便宜的做法：背景（漸層、裝飾）照新寬度橫向拉長，一次 Tcl 呼叫。"""
        try:
            w = self.header.winfo_width()
            if self._hdr_w > 1 and w > 1 and w != self._hdr_w:
                self.header.scale("bg", 0, 0, w / self._hdr_w, 1)
                self._hdr_w = w
        except tk.TclError:
            pass

    def _stop_header_anim(self):
        if self._hdr_anim is not None:
            self._hdr_anim.stop()
            self._hdr_anim = None

    # ---- 動態島 ----
    def activities(self):
        """正在做的事：[(種類, 文字, 進度 0~1 或 None)]，下載、安裝的在前面。"""
        out = []
        for card in self.cards.values():
            if not card.busy:
                continue
            name = card.app["name"]
            if card.stage:
                out.append(("busy", f"{name}　{card.stage_text or '準備中…'}", (card.stage_pct or 0) / 100))
            else:
                text = card.activity or card.msg.cget("text") or "處理中…"
                out.append(("busy", f"{name}　{text}", None))
        out.sort(key=lambda x: x[2] is None)
        if self.flash and self.flash[1] > time.time():
            out.append(("done", self.flash[0], None))
        return out

    def island_lines(self):
        acts = self.activities()
        if acts:
            return acts
        if self.focus_active():
            return [("ok", self.focus_text() + "：有新版先不提醒，打開軟體照常", None)]
        views = [self.hub.view(a) for a in self.hub.apps()]
        n_up = sum(1 for v in views if card_status(v) == "update")
        n_recv = sum(1 for v in views if wants_receive(v)) if self.hub.show_owner else 0
        # v0.61.0：有新版、等你收的數字下面的篩選標籤就有，不再寫第二次（"quiet"：視窗夠寬時不畫這顆膠囊，搜尋框用整排；
        # 窄的視窗照舊畫，見 _draw_header）。都是最新、沒有等你收的時候才說；下載、收更新、剛做完的事照舊會出現
        return [("quiet" if n_up and (n_recv or not self.hub.show_owner) else "update" if n_up else "ok", self.summary(), None)]

    def island_changed(self):
        if self.island is not None:
            try:
                self.island.set(self.island_lines())
            except tk.TclError:
                pass

    # ---- AI 連線 ----
    def _ai_btn_text(self):
        return "AI 已連線" if self.ai is not None else "AI 連線"

    def ai_run_on_main(self, fn, timeout=60):
        """AI 連線的執行緒要動畫面時：交給畫面執行緒做，等它做完（Tk 只能在主執行緒動）。"""
        if threading.current_thread() is threading.main_thread():
            return fn()
        box, ev = {}, threading.Event()
        self.q.put(("ai", fn, box, ev))
        if not ev.wait(timeout):
            raise TimeoutError("Yeep Hub 沒有回應（畫面可能正在等你回答別的視窗）")
        if "err" in box:
            raise box["err"]
        return box.get("val")

    def _ai_call(self, fn, box, ev):
        try:
            box["val"] = fn()
        except Exception as e:  # noqa: BLE001 — 交回給 AI 連線的執行緒
            box["err"] = e
        finally:
            ev.set()

    def ai_start(self):
        from .ai import bridge as AB
        if self.ai is not None:
            return self.ai.port
        self.ai = AB.Bridge(self, self.ai_run_on_main, perm=self.hub.ui_get("ai_perm", "read"),
                            owner=self.hub.ai_owner, data_dir=self.hub.data_dir, version=__version__,
                            on_event=lambda *a: self.q.put(("aievent",) + a), confirm=self.ai_confirm)
        port = self.ai.start()
        self._ai_note(f"開啟 AI 連線（{PERM_TEXT.get(self.ai.perm, '只能看')}）")
        self._ai_refresh_ui()
        return port

    def ai_stop(self):
        if self.ai is None:
            return
        self.ai.stop()
        self.ai = None
        if not self._closed:
            self._ai_note("中斷 AI 連線")
            self._ai_refresh_ui()

    def ai_set_perm(self, perm):
        if not self.hub.ai_owner:
            perm = "read"
        self.hub.ui_set("ai_perm", perm)
        if self.ai is not None:
            self.ai.set_perm(perm)
        self._ai_refresh_ui()

    def ai_confirm(self, name, args):
        """「每次先問我」：AI 要按按鈕前問你。"""
        from .ai import tools as AT
        what = AT.TOOLS.get(name, {}).get("desc", name).split("（")[0]
        target = args.get("app_id")
        return messagebox.askyesno(self.hub.name, f"AI 想要：{what}" + (f"\n軟體：{target}" if target else "")
                                   + "\n\n同意嗎？", parent=self.root)

    def _ai_note(self, text):
        self.ai_events.append((time.time(), text))
        del self.ai_events[:-30]

    def _ai_show_event(self, kind, name, args, result):
        from .ai import tools as AT
        target = (args or {}).get("app_id")
        label = AI_TOOL_TEXT.get(name, name) + (f"：{target}" if target else "")
        if kind == "denied":
            self._ai_note(f"擋下 {label}（{result}）")
        else:
            self._ai_note(f"{label}" + ("" if result == "ok" else f"（{result}）"))
            if AT.TOOLS.get(name, {}).get("perm") == "write" and result == "ok":
                self.show_flash(f"AI 按了 {label}")
        self._ai_refresh_ui()

    def _ai_refresh_ui(self):
        try:
            self.ai_btn.configure(text=self._ai_btn_text())
            if self.ai is not None and self.ai_btn not in self.hdr_btns:      # 連上了就一直看得到（一般使用者平常不放）
                self.hdr_btns.insert(len(self.hdr_btns) - 1, self.ai_btn)
                self._queue_header()
        except (AttributeError, tk.TclError):
            pass
        if self.ai_dlg is not None:
            self.ai_dlg.refresh()

    def on_ai(self):
        if self.ai_dlg is not None and self.ai_dlg.top.winfo_exists():
            self.ai_dlg.top.lift()
            return
        self.ai_dlg = AiDialog(self)

    def show_flash(self, text, secs=6, force=False):
        """在動態島上顯示一句話幾秒（例如「Tallomi 已在背景打開」）。專注模式時不跳（force=True 例外）。"""
        if self.focus_active() and not force:
            return
        self.flash = (text, time.time() + secs)
        self.island_changed()
        if self._flash_job:
            try:
                self.root.after_cancel(self._flash_job)
            except tk.TclError:
                pass
        self._flash_job = self.root.after(int(secs * 1000) + 50, self._end_flash)

    def _end_flash(self):
        if self._flash_job:
            try:
                self.root.after_cancel(self._flash_job)
            except tk.TclError:
                pass
        self._flash_job = None
        self.flash = None
        self.island_changed()

    # ---- 外觀：風格、自己的圖片 ----
    def on_looks(self):
        """外觀：有預覽圖的小視窗（v0.52.0；以前是一張只有字的選單）。"""
        if self.looks_dlg is not None:
            self.looks_dlg.top.lift()
            return self.looks_dlg
        self.looks_dlg = LooksDialog(self)
        return self.looks_dlg

    def rebuild(self):
        """改名、換圖示之後整個畫面重畫（卡片、常用列、指令面板都用新的名字）。"""
        self.img = Images()
        self.build()

    # ---- 專注模式（v0.6.0）：動態島不跳提示、「有新版」列收起來、卡片上的更新說明只留一行 ----
    FOCUS_CHOICES = ((1, "1 小時"), (2, "2 小時"), (4, "4 小時"), (None, "到我關掉為止"))

    def _after_focus_change(self):
        for card in self.cards.values():
            card.refresh(self.hub.view(card.app))
        self.draw_dock()
        self.island_changed()
        self._draw_header()

    def _schedule_focus_end(self):
        """到時間自動結束：只排一次（沒有輪詢）；最多排 24 小時後，到了再看一次。"""
        if self._focus_job:
            try:
                self.root.after_cancel(self._focus_job)
            except tk.TclError:
                pass
            self._focus_job = None
        until = self.hub.focus_until()
        if until is None or until < 0 or self._closed:
            return
        ms = int(max(0.5, min(until - time.time(), 86400)) * 1000) + 200
        self._focus_job = self.root.after(ms, self._focus_tick)

    def _focus_tick(self):
        self._focus_job = None
        if self._closed:
            return
        if not self.focus_active():
            self._after_focus_change()
            self.show_flash("專注時間到了：有新版的提醒恢復了")
        else:
            self._schedule_focus_end()

    # ---- v0.7.0：yeep.json、外掛、即時數據、動態、體檢、迷你列、整包搬家、閒置休眠 ----
    DEV_HELP = "https://github.com/Yeep112/YeepHub/blob/main/docs/integration.md"

    def open_dev_help(self):
        local = os.path.join(ROOT, "docs", "integration.md")
        open_path(local) if os.path.isfile(local) else webbrowser.open(self.DEV_HELP)

    def run_action(self, card, a, ask=None):
        """卡片上 yeep.json／外掛的按鈕：只打開網址、資料夾、文件（不執行程式，見 plugins.py）。
        有 {sample} 這種：用軟體即時數據的 context（例如 Magic Tool 現在選的樣品），沒有就問你（記住）。"""
        card = self.live_card(card)
        from . import plugins
        keys = plugins.placeholders(a)
        if keys:
            ctx = self.hub.live_context(card.app)        # 軟體自己說的（例如 Magic Tool 現在選的樣品）直接用
            asked = {}
            for k in keys:
                if not ctx.get(k):
                    # 軟體沒說：問你，下拉有最近填過的 5 個（v0.8.0；以前只記一個、之後就不再問，想換也換不了）
                    name = CTX_NAMES.get(k, k)
                    hist = self.hub.context_history(k)
                    v = (ask or ask_text)(self, f"{name}？",
                                          f"「{a['label']}」要用{name}（例如 P038）。" + ("下拉可以選最近用過的。" if hist else "下次會記住。"),
                                          hist[0] if hist else "", max_len=80, choices=hist)
                    if not v or not v.strip():
                        return False
                    asked[k] = v.strip()
            ctx.update(asked)
            try:
                a, missing = plugins.fill(a, ctx)
            except plugins.PluginError as e:
                card.say(str(e), error=True)
                return False
            if missing:
                return False
            if asked:
                self.hub.remember_context(asked)
        if a.get("url"):
            webbrowser.open(a["url"])
            return True
        path, why = plugins.resolve_open(a, a.get("base"))
        if not path:
            card.say(why, error=True)
            return False
        open_path(path)
        return True

    # ---- 截圖捲進畫面才讀（v0.26.0） ----
    def shot_in_view(self, card):
        """這張卡片在畫面上（或差半個畫面就到）嗎？量不出來的時候當作在（直接讀圖，不會少）。"""
        try:
            c = self.scroll.canvas
            ch = c.winfo_height()
            if ch <= 1 or not card.winfo_ismapped():
                return True
            top, y = c.winfo_rooty(), card.winfo_rooty()
            return y < top + ch + ch // 2 and y + card.winfo_height() > top - ch // 2
        except (tk.TclError, AttributeError):
            return True

    def _lazy_shots_soon(self):
        if getattr(self, "_lazy_job", None) is None and not getattr(self, "_closed", False):
            try:
                self._lazy_job = self.root.after(80, self._lazy_fire)
            except tk.TclError:
                self._lazy_job = None

    def _lazy_fire(self):
        self._lazy_job = None
        if not self.defer("shots", self._lazy_shots_soon):     # 拖曳改大小中：停下來再讀（v0.48.0）
            self._lazy_shots()

    def _lazy_shots(self):
        job, self._lazy_job = getattr(self, "_lazy_job", None), None
        if job:                                      # 直接叫的（測試）：排著的那個取消，免得視窗關了還跑
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
        for card in list(self.cards.values()):
            try:
                if getattr(card, "_shot_waiting", False) and card.winfo_exists() and self.shot_in_view(card):
                    card._shot_waiting = False
                    card.fit_top()
            except tk.TclError:
                continue

    def on_add_folder(self, path=None):
        path = path or filedialog.askdirectory(title="選一個資料夾（裡面有 yeep.json，或是已經裝好的 Yeep 軟體）",
                                               mustexist=True)
        if not path:
            return None
        try:
            kind, aid = self.hub.add_folder(path)
        except Exception as e:  # noqa: BLE001 — 給使用者看原因
            messagebox.showinfo(self.hub.name, str(e), parent=self.root)
            return None
        self.rebuild()
        name = self.hub.app(aid)["name"]
        self.show_flash(f"已加入 {name}" if kind == "local" else f"{name} 裝在這裡：已記住", force=True)
        self.jump_to(aid)
        return kind, aid

    def open_plugins(self):
        if getattr(self, "plugins_dlg", None) is not None:
            self.plugins_dlg.close()
        self.plugins_dlg = PluginsDialog(self)
        return self.plugins_dlg

    def open_activity(self, aid=None):
        if getattr(self, "activity_dlg", None) is not None:
            self.activity_dlg.close()
        self.activity_dlg = ActivityDialog(self, aid)
        return self.activity_dlg

    def open_error_log(self):
        """體檢的「看錯誤紀錄」（v0.14.0）：打開 logs/error.log，這之前的錯體檢就不再說。"""
        p = self.hub.error_log_path()
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                text = f.read()[-200000:]
        except OSError:
            text = ""
        self.hub.errors_seen()
        self.health_issues(fresh=True)
        self.draw_filters()
        say = {"head": "Yeep Hub 自己出過的錯", "tone": "bad", "next": "Yeep Hub 照常開著，不用做什麼。想修好的話，把這一段貼給 Claude。"} if text.strip() else {"head": "沒有錯誤紀錄", "tone": "good"}
        hub_app = next((a for a in self.hub.apps(include_hub=True) if a.get("role") == "hub"), {"id": "", "role": "hub"})
        return LogDialog(self, dict(hub_app, name=self.hub.name), {"path": p, "text": text, "info": "最新的在最下面" if text.strip() else " ", "say": say}, kind="error")            # " "：不寫時間

    def dialog_geometry(self, key):
        """小視窗上次的大小和位置（放得進現在的螢幕才用）。自我測試、示範資料不記。"""
        if getattr(self.hub, "demo_root", None) and not getattr(self, "remember_in_demo", False):
            return None
        geo = (self.hub.ui_get("dlg_geo", {}) or {}).get(key)
        try:
            return fit_geometry(geo, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        except tk.TclError:
            return None

    def remember_dialog(self, key, top, height=None):
        """height：這次自己縮矮的（說明不多），記原本的高度，下一次說明多的才不會也那麼矮（v0.84.0）。"""
        if getattr(self.hub, "demo_root", None) and not getattr(self, "remember_in_demo", False):
            return
        try:
            geo = top.geometry()
        except tk.TclError:
            return
        if height and parse_geometry(geo):
            geo = re.sub(r"^(\d+)x\d+", lambda m: f"{m.group(1)}x{int(height)}", geo)
        if not parse_geometry(geo) or parse_geometry(geo)[0] < 50:
            return
        saved = dict(self.hub.ui_get("dlg_geo", {}) or {})
        if saved.get(key) != geo:
            saved[key] = geo
            self.hub.ui_set("dlg_geo", saved)

    def open_stall_share(self):
        """讓 Claude 讀「畫面停頓」：怎麼開、給什麼（v0.63.0）。"""
        if self.stall_dlg is not None:
            self.stall_dlg.close()
        self.stall_dlg = StallShareDialog(self)
        return self.stall_dlg

    def set_stall_share(self, on):
        until = self.hub.set_stall_share(on)
        self._ai_note(f"你讓 Claude 讀畫面停頓（{_when(until)} 自動關）" if until else "你關掉了：Claude 讀不到畫面停頓")
        self._ai_refresh_ui()
        self.show_flash("開了：24 小時後自動關" if until else "關了：Claude 讀不到畫面停頓", force=True)
        return until

    def open_health(self):
        if getattr(self, "health_dlg", None) is not None:
            self.health_dlg.close()
        self.health_dlg = HealthDialog(self)
        return self.health_dlg

    def open_minibar(self):
        if getattr(self, "minibar", None) is not None:
            self.minibar.top.lift()
            return self.minibar
        self.minibar = MiniBar(self)
        self.root.withdraw()
        return self.minibar

    def close_minibar(self):
        mb = getattr(self, "minibar", None)
        self.minibar = None
        if mb is not None:
            mb.close()
        try:
            self.root.deiconify()
            self.root.lift()
        except tk.TclError:
            pass

    def on_make_portable(self):
        from . import portable
        if not messagebox.askokcancel(self.hub.name, "把 Yeep Hub 的資料（設定、釘選、圖片、上一版的備份、紀錄）複製進\n"
                                      f"{config.portable_dir()}\n\n之後整個 Yeep Hub 資料夾複製到別的磁碟或電腦，打開就是原本的樣子。"
                                      "\n要重新打開 Yeep Hub 才會用新的位置。", parent=self.root):
            return None
        try:
            dst = portable.make_portable(self.hub.data_dir)
        except portable.PortableError as e:
            messagebox.showinfo(self.hub.name, str(e), parent=self.root)
            return None
        self.hub.log_event("portable", None, f"資料放進 {dst}")
        self.set_notice(f"好了：資料已經複製進 {dst}。請關掉 Yeep Hub 再打開一次，之後就用這裡的資料。",
                        [("知道了", lambda: self.set_notice(None), "secondary")])
        return dst

    def on_leave_portable(self):
        from . import portable
        if not messagebox.askokcancel(self.hub.name, "把資料複製回這台電腦平常的位置，YeepHubData 改名成「停用」（確認沒問題再自己刪）？",
                                      parent=self.root):
            return None
        try:
            target, old = portable.leave_portable()
        except portable.PortableError as e:
            messagebox.showinfo(self.hub.name, str(e), parent=self.root)
            return None
        self.set_notice(f"好了：資料在 {target}；舊的改名成 {old}。請關掉 Yeep Hub 再打開一次。",
                        [("知道了", lambda: self.set_notice(None), "secondary")])
        return target

    # 閒置休眠：視窗不在前面 5 分鐘 → 停掉會動的圖片和動畫（省電、省 CPU）；回到前面再繼續。不關任何軟體。
    IDLE_MS = 5 * 60 * 1000

    def on_focus_in(self, e=None):
        if e is not None and e.widget is not self.root:
            return
        if self._idle_job:
            try:
                self.root.after_cancel(self._idle_job)
            except tk.TclError:
                pass
            self._idle_job = None
        if self.sleeping:
            self.wake()
        self.stalls_start()
        self.sky_now()                           # 電腦睡過、藏在背景很久：天黑了、換一天了（v0.74.0）
        self.check_outdated()                    # 在資料夾雙擊收了 Yeep Hub 的新版（v0.52.0）
        if self.follow_system_theme():           # 外觀「跟著系統」：Windows 換了深淺色（v0.15.0）
            return
        # 一直在背景開著（v0.10.0）：叫出來時離上次檢查更新很久了就再查一次（不是輪詢：你叫它出來才查）
        last = getattr(self, "_refresh_t", None)
        if last and time.time() - last > self.REFRESH_AFTER_S and not self._closed:
            self._refresh_t = time.time()
            self._later(500, lambda: self.start_refresh(auto=True))
            if self.hub.housekeep_due():          # 整理空間也是「離上次超過一天」才做
                self._later(1500, lambda: self.do_housekeep(auto=True))
        if not self._data_job and not self._closed:
            self._data_job = self.root.after(300, self._data_tick)

    def sleep(self):
        self._idle_job = None
        if self._closed:
            return
        self.sleeping = True
        self.stalls.stop()
        self._stop_header_anim()
        for card in self.cards.values():
            if card._anim is not None:
                card._anim.stop()
                card._anim = None

    def wake(self):
        self.sleeping = False
        self._draw_header()
        for aid, card in self.cards.items():
            if self.card_picture(aid) is not None:
                card.queue_fit()

    def _data_tick(self):
        self._data_job = None
        self.refresh_data()

    def refresh_data(self):
        """視窗回到前面：即時數據檔有變的卡片才重畫（各軟體剛剛可能寫了新的數據）。"""
        if self._data_job:              # 直接呼叫時，排著的那次就不用了（同標題列的做法，第 13 條）
            try:
                self.root.after_cancel(self._data_job)
            except tk.TclError:
                pass
            self._data_job = None
        changed = 0
        news = self.hub.receive_news() if self.hub.owner_mode else []   # 資料夾那邊剛收完（v0.9.0）
        marks = set(self.hub.receive_marks_changed()) if self.hub.owner_mode else set()   # 開始收／收完：卡片跟著變
        for aid, card in list(self.cards.items()):
            try:
                if self.hub.card_data_changed(card.app) or aid in marks or any(a == aid for a, _t in news):
                    # 只差數字、幾分鐘前的只改字（v0.62.0）：以前每次切回視窗，數據有變的卡片都整張拆掉重做
                    card.refresh_if_changed(self.hub.view(card.app))
                    changed += 1
            except tk.TclError:
                pass
        if changed and (self.wall is not None or self.hub.big_tiles()):
            self.draw_dock()                       # 大磚上的數據、封面上的「上次做到哪」也跟著換（v0.52.0）
        if news:
            self.show_flash("　".join(t for _a, t in news), secs=8, force=True)
            ids = {a for a, _t in news}
            # 背景重新看那幾個的 pending（已經發佈就不再顯示待收）；離線模式時 refresh 自己不連網，沒網路就只是查不到
            self.run_bg(None, lambda: self.hub.refresh(auto=True, only=ids), lambda *_a: self.refresh_cards(changed_only=True))
        self.watch_receiving()
        return changed

    MARK_WATCH_MS = 10000

    def on_settings(self):
        m = tk.Menu(self.root, tearoff=0)
        self._fill_menu(m, self.menu_items())
        try:
            m.tk_popup(self.more_btn.winfo_rootx(), self.more_btn.winfo_rooty() + self.more_btn.winfo_height())
        finally:
            m.grab_release()

    # ---- 整理空間（v0.6.0）----
    def do_housekeep(self, auto=False):
        """auto=True：打開 Yeep Hub 時自己清（離上次超過一天才做）；清到東西才在動態島說一聲。"""
        from . import housekeep

        def done(_card, res, err):
            if err:
                if not auto:
                    self.set_notice(f"整理空間沒有完成：{err}", [("知道了", lambda: self.set_notice(None), "secondary")])
                return
            text = housekeep.describe(res, estimate.fmt_bytes)
            if auto:
                if res["files"]:
                    self.show_flash(text, secs=8)
            else:
                total = self.hub.store.section("housekeep").get("total", 0)
                self.set_notice(text + (f"。到現在一共幫你空出 {estimate.fmt_bytes(total)}" if total else "")
                                + "。" + self.backup_text(),
                                [("知道了", lambda: self.set_notice(None), "secondary"),
                                 ("留幾版…", self.open_settings, "ghost")])

        self.run_bg(None, self.hub.housekeep, done)

    # ---- 設定同步資料夾（v0.25.0）----
    SYNC_EVERY_MS = 20 * 60 * 1000

    def health_issues(self, fresh=False):
        """體檢結果（篩選列常常重畫：3 秒內用同一份）。"""
        hit = getattr(self, "_health_cache", None)
        if not fresh and hit and time.time() - hit[0] < 3:
            return hit[1]
        try:
            issues = self.hub.health()
        except Exception:  # noqa: BLE001 — 體檢壞掉不能讓畫面壞掉
            issues = []
        self._health_cache = (time.time(), issues)
        return issues

    def weekly_hello(self, now=None):
        """新的一週第一次打開 Yeep Hub：動態島顯示上週回顧（一週一次；專注模式不跳）。"""
        start = self.hub.week_start(now)
        if float(self.hub.ui_get("week_seen", 0) or 0) >= start:
            return None
        self.hub.ui_set("week_seen", start)
        text = self.hub.weekly_text(now, weeks_ago=1)
        waiting = self.receive_text()
        if text or waiting:
            self.show_flash("；".join(x for x in ("上週回顧：" + text if text else "", waiting) if x), secs=10)
        return text

    def _chain_next(self, ok):
        """收完一個：有發佈、還有下一個 → 再問一次（不會自己收）；沒發佈就停。"""
        if not getattr(self, "_receive_chain", False):
            return
        if not ok:
            self._receive_chain = False
            return
        if self.receive_cards():
            self._job_chain = self.root.after(600, self._chain_tick)
        else:
            self._receive_chain = False
            self.show_flash("全部收完了", force=True)

    def _chain_tick(self):
        self._job_chain = None
        if self._batch:
            self._batch_next()
        else:
            self.receive_next(chain=True)

    def discover(self):
        def done(_c, added, err):
            if err or not added:
                return
            self.rebuild()
            names = "、".join(self.hub.app(a)["name"] for a in added)
            self.show_flash(f"找到新軟體，已加進來：{names}", secs=8, force=True)
        self.run_bg(None, self.hub.discover, done)

    # ---- 離線時排隊的收更新（v0.6.0）----
    def check_queue(self):
        """連得上網路時：有排隊的收更新就在上面提醒，一次一個（收完再提醒下一個）。"""
        q = self.hub.receive_queue()
        if not q or self.hub.last_offline:
            if self.notice_state and self.notice_state.get("queue"):
                self.set_notice(None)
            return None
        first = q[0]
        app = self.hub.app(first["app"])
        more = f"（還有 {len(q) - 1} 個在排隊，收完這個再提醒下一個）" if len(q) > 1 else ""
        text = (f"你離線時排了收更新：{app['name']}" + (f" v{first['version']}" if first.get("version") else "")
                + f"（{_when(first.get('at'))}）。現在連上網路了。" + more)
        buttons = [(f"收 {app['name']}", lambda a=app["id"]: a in self.cards and self.start_receive(self.cards[a], from_queue=True), "owner"),
                   ("取消排隊", lambda a=app["id"]: (self.hub.unqueue_receive(a), self.refresh_cards(),
                                                  self.check_queue()), "secondary"),
                   ("稍後", lambda: self.set_notice(None), "ghost")]
        self.set_notice(text, buttons)
        self.notice_state["queue"] = True
        return first

    def picture(self, path):
        if not path or not os.path.isfile(path):
            return None
        if path not in self.pictures:
            self.pictures[path] = looks.Picture(path)
        pic = self.pictures[path]
        return pic if pic.ok else None

    def header_picture(self):
        return self.picture(self.hub.ui_get("header_pic"))

    def card_picture(self, aid):
        return self.picture((self.hub.ui_get("card_pics") or {}).get(aid))

    def on_choose_header(self):
        path = filedialog.askopenfilename(title="標題列的圖片", filetypes=media.FILETYPES)
        if path:
            err = self.set_header_picture(path)
            if err:
                messagebox.showinfo(self.hub.name, err, parent=self.root)

    def set_header_picture(self, src):
        """換標題列的圖片（None 是拿掉）。回傳給使用者看的錯誤訊息，成功是 None。"""
        if src is None:
            media.forget(self.hub.data_dir, "header")
            self.hub.ui_set("header_pic", None)
        else:
            try:
                dest = media.import_picture(src, self.hub.data_dir, "header")
            except media.MediaError as e:
                return str(e)
            self.hub.ui_set("header_pic", dest)
        self._draw_header()
        return None

    def set_card_picture(self, aid, src):
        """換某張卡片的圖片（None 是用回軟體截圖）。回傳錯誤訊息，成功是 None。"""
        pics = dict(self.hub.ui_get("card_pics") or {})
        if src is None:
            media.forget(self.hub.data_dir, f"card-{aid}")
            pics.pop(aid, None)
        else:
            try:
                pics[aid] = media.import_picture(src, self.hub.data_dir, f"card-{aid}")
            except media.MediaError as e:
                return str(e)
        self.hub.ui_set("card_pics", pics)
        card = self.cards.get(aid)
        if card is not None:
            card.queue_fit()
        return None

    # ---- 常用（最上面一列） ----
    SHELVES = (("updates", "↑ 有新版"), ("recent", "◷ 最近開過"), ("pins", "★ 常用"))

    PIN_HINT = ("按卡片右上角的 ☆，常用的軟體會排在這一列，點一下就打開；"
                "鍵盤按 1 到 9 打開第幾個（軟體多的時候最好找）。")

    SET_GAP_MS = 1500

    # ---- 上方的提醒 ----
    def set_notice(self, text=None, buttons=()):
        self.notice_state = {"text": text, "buttons": list(buttons)} if text else None
        self.draw_notice()
        self._queue_layout()

    def draw_notice(self):
        n = self.notice
        try:
            for w in n.winfo_children():
                w.destroy()
        except tk.TclError:
            return
        st = self.notice_state
        if not st:
            n.grid_remove()
            return
        t = self.t
        if self.home == "wall":
            self.draw_notice_wall(n, st)
            return
        lbl = Para(n, text=st["text"], font=self.f.body, fg=t["text"], bg=t["warn_bg"], anchor="w",
                   justify="left", padx=14, pady=10, wraplength=600)
        lbl.grid(row=0, column=0, sticky="ew")
        n.bind("<Configure>", lambda e: _wrap(lbl, e.width - 40))
        if st["buttons"]:
            fl = Flow(n, t["warn_bg"])
            fl.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 10))
            for text, fn, kind in st["buttons"]:
                fl.add(Btn(fl, self, text, command=fn, kind=kind))
        n.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(12, 0))

    def check_shortcuts(self, result=None, platform=None):
        """Windows：桌面、開始功能表或工作列上的 Yeep Hub 捷徑是舊的（沒有工作列身分）就提醒。"""
        if not (platform or sys.platform).startswith("win") or self.hub.ui_get("shortcut_nag") == "off":
            return None
        try:
            result = result if result is not None else shortcuts.check()
            msg = shortcuts.message(result)
        except Exception:  # noqa: BLE001  — 讀不到捷徑就算了，不影響開軟體
            return None
        if not msg:
            return None
        text, can_rebuild = msg
        buttons = []
        if can_rebuild:
            buttons.append(("重建捷徑", lambda: self.rebuild_shortcuts(result), "primary"))
        else:
            buttons.append(("知道了", lambda: self.set_notice(None), "secondary"))
        buttons.append(("不再提醒", self.stop_shortcut_nag, "ghost"))
        self.set_notice(text, buttons)
        return result

    def stop_shortcut_nag(self):
        self.hub.ui_set("shortcut_nag", "off")
        self.set_notice(None)

    def rebuild_shortcuts(self, result, make=None, check=None):
        self.set_notice("重建捷徑中…")

        def work():
            errors = shortcuts.rebuild(result, make=make)
            return errors, (check or shortcuts.check)()

        def done(_card, res, err):
            if err:
                self.set_notice(f"重建不了捷徑：{err}。可以雙擊 Yeep Hub 資料夾裡的「安裝捷徑.bat」。",
                                [("知道了", lambda: self.set_notice(None), "secondary")])
                return
            errors, after = res
            text = shortcuts.after_rebuild(after)
            if errors:
                text += "（" + "；".join(errors[:2]) + "）"
            self.set_notice(text, [("知道了", lambda: self.set_notice(None), "secondary")])

        self.run_bg(None, work, done)

    SORTS = (("used", "排序：常用的在前"), ("name", "排序：名稱"), ("custom", "排序：自訂（拖曳卡片）"))

    # ---- 指令面板、數字鍵、全域快捷鍵、版本紀錄 ----
    KB_KEYS = ("Left", "Right", "Up", "Down", "Return", "Escape", "u", "r")

    def _later(self, ms, fn):
        """排一次性的工作，close() 時一起取消（第 13 條；v0.10.0）。"""
        box = {}

        def run():
            self._later_jobs.discard(box.get("id"))
            if not self._closed and not _gone(fn):
                fn()
        run.__wrapped__ = fn            # stalls 要知道真的是哪個工作
        try:
            box["id"] = self.root.after(ms, run)
            self._later_jobs.add(box["id"])
        except tk.TclError:
            pass

    # ---- 一直在背景開著（v0.10.0）----
    CLOSE_MODES = (("tray", "按 ✕：藏到右下角的小圖示（不佔工作列）"),
                   ("minimize", "按 ✕：縮到工作列（繼續在背景開著）"),
                   ("hide", "按 ✕：藏起來（Ctrl+Alt+Y 或再點捷徑叫出來）"),
                   ("quit", "按 ✕：結束 Yeep Hub（以前的做法）"))
    REFRESH_AFTER_S = 6 * 3600       # 在背景開著很久：叫出來時離上次檢查超過 6 小時就再檢查一次

    BG_WATCH_MS = 30000              # 藏在背景時：每 30 秒看一下這台電腦的收更新紀錄（只讀小檔、不連網），收完跳通知

    # ---- 在背景自動檢查更新、關掉時自動更新（v0.12.0）----
    AUTO_CHECK_S = 4 * 3600          # 預設；「⋯」→「自動檢查更新」可以改（v0.13.0）
    CLOSE_WATCH_MS = 30000
    CHECK_CHOICES = (("1", "每 1 小時"), ("4", "每 4 小時"), ("12", "每 12 小時"), ("morning", "每天"),
                     ("off", "不自動檢查"))
    CHECK_TIME = "08:30"             # 「每天」的時間，預設早上 8:30；可以自己填（v0.14.0）

    def _close_tick(self):
        self._close_job = None
        if self._closed:
            return
        self._safely(self._install_closed)
        self.start_close_watch()

    def _install_closed(self):
        for aid in self.hub.install_on_close():
            card = self.cards.get(aid)
            if card is not None and card.busy:
                continue

            def done(card, ver, err, aid=aid):
                if err:
                    if card is not None:
                        card.say(f"關掉後自動更新沒有成功：{err}", error=True)
                    self.notify("更新", f"{self.hub._name(aid)} 自動更新沒有成功：{err}", app=aid)
                    self.hub.clear_install_on_close(aid)
                elif ver:
                    if card is not None:
                        card.say(f"{card.app['name']} 關掉了，已在背景更新到 v{ver}；上一版留著，可以一鍵還原")
                    self.notify("更新", f"{self.hub._name(aid)} 已更新到 v{ver}（下次打開就是新版）", app=aid)
                if card is not None:
                    self.after_change(card)
            self.run_bg(card, lambda aid=aid: self.hub.install_when_closed(aid), done)

    # ---- 長久在背景開著（v0.13.0，使用者：「像 Tallomi 一樣可以長久在背景執行」）----
    def log_error(self, exc, val, tb):
        """畫面裡的工作出錯：寫進 logs/error.log、動態島說一聲，Yeep Hub 繼續開著（不要因為一個按鈕出錯整個掉）。"""
        import traceback
        try:
            self.hub.write_error("".join(traceback.format_exception(exc, val, tb)))   # 體檢會列出來（v0.14.0）
        except Exception:  # noqa: BLE001
            pass
        try:
            self.show_flash(f"出了一個錯（{getattr(exc, '__name__', exc)}），已記在 logs\\error.log；Yeep Hub 照常開著",
                            secs=8, force=True)
        except Exception:  # noqa: BLE001
            pass

    start_trouble = ""           # 這次打開時，記住的畫面設定讓它開不起來：錯誤的內容（_open_window）

    def tell_start_trouble(self):
        """打開時碰到的事說一聲（v0.86.0）：設定檔壞了、或有一個設定讓它開不起來。沒事 → 什麼都不說。"""
        ok = ("知道了", lambda: self.set_notice(None), "ghost")
        if self.start_trouble:
            def copy():
                from . import scrub
                self.root.clipboard_clear()
                self.root.clipboard_append(scrub.text(f"Yeep Hub v{__version__} 用我記住的設定開不起來：\n{self.start_trouble}"))
                self.set_notice(None)
                self.show_flash("已複製：貼給 Claude 就好" if self.hub.owner_mode else "已複製：傳給作者就好", force=True)
            self.set_notice("有一個記住的設定讓 Yeep Hub 開不起來，所以先用原本的樣子打開。你的設定還留著，換一版會再試一次。" if self.hub.store.section("ui_aside") else
                            "存下來的紀錄裡有一筆讓 Yeep Hub 開不起來，所以紀錄重新開始。你的設定和軟體都沒有動。",
                            [("複製給 Claude" if self.hub.owner_mode else "複製給作者", copy, "primary"), ok])
            return True
        how = getattr(self.hub.store, "recovered", None)
        if how:
            self.set_notice("記住設定的檔案壞了（多半是突然斷電），" + ("已經換回前一天的那一份。" if how == "bak" else "又沒有備份，所以設定從頭開始；軟體和你的檔案都沒有動。"), [ok])
        return bool(how)

    def self_outdated(self):
        """硬碟上的 Yeep Hub 比正在跑的新（收更新、更新完）→ 新的版本號；不然 None。"""
        # 看「重新打開時會跑的那一份」（這個程式資料夾的 release.json）：新開的一定就是這個版本，不會一直重開
        disk = _disk_version()
        return disk if disk and sources.newer(disk, __version__) else None

    def busy_anything(self):
        return any(c.busy for c in self.cards.values()) or bool(self._batch) or bool(self.hub.install_on_close())

    def ai_asked(self):
        """Claude 想連進來，但 AI 連線沒開（v0.15.0）：上面提醒一行、藏在背景時跳通知；要不要開由你按，AI 不能自己開。"""
        if self.ai is not None or self._closed:
            return False
        self.set_notice("Claude 想連線，但 AI 連線沒有開。", [
            ("開啟 AI 連線", lambda: (self.set_notice(None), self.ai_start(), self.hub.ui_set("ai_auto", True),
                                   self.show_flash("AI 連線開了；以後打開 Yeep Hub 會自動開", force=True)), "primary"),
            ("只開這一次", lambda: (self.set_notice(None), self.ai_start()), "secondary"),
            ("不用", lambda: self.set_notice(None), "ghost")])
        if self.hidden():
            self.notify("AI 連線", "Claude 想連線，但 AI 連線沒有開：點這裡打開 Yeep Hub")
        return True

    def restore_ai(self):
        """上次 AI 連線是開著的（或設了「跟著一起開」）→ 打開 Yeep Hub 時自動開。回傳有沒有開。"""
        if self.ai is None and self.hub.ui_get("ai_auto", False):
            self.ai_start()
            return True
        return False

    def on_close_button(self, tell=None):
        """視窗的 ✕：預設縮到工作列、繼續在背景開著（AI 連線、快捷鍵、別的軟體收更新的提醒都還在）；
        「⋯」→「結束 Yeep Hub」才真的結束。第一次說一聲怎麼真的結束。回傳做了什麼。"""
        mode = self.close_mode()
        if mode == "quit":
            self.quit_app()
            return "quit"
        where = {"minimize": "縮在工作列，點一下就回來。", "tray": "藏在右下角的小圖示，點一下就回來（右鍵有選單）。",
                 "hide": "Ctrl+Alt+Y 或再點一次捷徑就回來。"}[mode]
        if not self.hub.ui_get("bg_told", False):
            self.hub.ui_set("bg_told", True)
            (tell or (lambda text: messagebox.showinfo(self.hub.name, text, parent=self.root)))(
                f"{self.hub.name} 會繼續在背景開著（AI 連線、Ctrl+Alt+Y 都還在），" + where
                + "\n\n要真的結束：標題列「⋯」→「結束 Yeep Hub」" + ("（或右下角圖示按右鍵）" if mode == "tray" else "")
                + "。\n"
                  "不想要在背景：「⋯」→「按 ✕ 的時候」→「結束 Yeep Hub」。")
        self.hide_to_background(mode)
        return mode

    def quit_app(self):
        """真的結束 Yeep Hub（關掉 AI 連線、全域快捷鍵、背景開著的位置）。"""
        try:
            if self.hub.ui_get("sync_dir"):
                self.sync_now(quiet=True)      # 設定存到同步資料夾（v0.25.0；沒變就不寫）
        except Exception:  # noqa: BLE001
            pass
        try:
            self.close()
        finally:
            if self.on_quit is not None:
                try:
                    self.on_quit()
                except Exception:  # noqa: BLE001
                    pass
            remove(self.root)               # 一定要關得掉：停在一半的話程式不會結束（v0.87.0）

    def open_versions(self, tab="released"):
        if self.versions_dlg is not None:
            self.versions_dlg.close()
        self.versions_dlg = VersionsDialog(self, tab)

    def open_notes(self, aid, ver=None):
        """「改了什麼」（v0.78.0）：這次多了什麼，一版一段（ver：只看那一版）。沒有說明可以看的 → 打開那張卡片。"""
        app = self.hub.app(aid)
        if not notes_for(self.hub, app, self.hub.view(app), ver)[2]:
            self.jump_to(aid)
            return None
        if self.notes_dlg is not None:
            self.notes_dlg.close()
        self.notes_dlg = NotesDialog(self, aid, ver)
        return self.notes_dlg

    SAMPLE_RE = re.compile(r"^[A-Za-z]{0,8}[-_]?\d[A-Za-z0-9_\-]{0,23}$")
    SAMPLE_WHERE = {"magictool": "樣品頁", "lowtempanalysis": "資料庫裡這顆的量測", "notebook": "這顆的 Notebook",
                    "daybook": "有這個編號的日誌"}

    def visible_cards(self):
        return [c for c in self.cards.values() if c.winfo_ismapped()]

    def after_change(self, card):
        card.refresh_if_changed(self.hub.view(card.app))
        self.draw_filters()
        self.draw_dock()                # 有新版、最近開過、常用三列都可能變
        self.island_changed()
        self._queue_header()
        dlg = getattr(self, "welcome_dlg", None)
        if dlg is not None:
            dlg.refresh_installed()     # 引導裡按了安裝：裝好了那一列變成「✓ 裝好了」（v0.52.0）
        self.check_outdated()           # 剛收完／更新完 Yeep Hub 自己（v0.52.0）

    def close(self):
        if not self._closed:
            self.remember_window()
        self._closed = True
        for hold in (self._hold, self._whole):
            if hold is not None:
                hold.lift()
        self.stalls.stop()
        self.ai_stop()
        if self.hotkey is not None:
            self.hotkey.stop()
            self.hotkey = None
        for dlg in (self.palette, self.versions_dlg):
            if dlg is not None:
                dlg.close()
        self._stop_header_anim()
        if self.island is not None:
            self.island.stop()
        for card in self.cards.values():
            if card._anim is not None:
                card._anim.stop()
        self.hide_tip()
        for dlg in list(self.log_dlgs) + [self.settings_dlg, self.looks_dlg, self.rollback_dlg, self.plugins_dlg, self.activity_dlg, self.health_dlg, self.minibar,
                                           self.receive_dlg, self.check_dlg, self.summary_dlg, self.stall_dlg, self.move_dlg, self.restore_dlg]:
            if dlg is not None:
                dlg.close()
        self.plugins_dlg = self.activity_dlg = self.health_dlg = self.minibar = self.receive_dlg = None
        self.check_dlg = self.summary_dlg = self.stall_dlg = None
        for job in (self._after, self._wall_job, self._layout_job, self._header_job, self._flash_job, self._focus_job,
                    self._idle_job, self._data_job, self._job_chain, self._dpi_job, self._geo_job, self._mark_job,
                    self._settle_job, self._live_job, self._desk_job, self._bg_job, self._auto_job,
                    self._close_job, getattr(self, "_remind_job", None), getattr(self, "_quick_job", None),
                    getattr(self, "_lazy_job", None)):
            if job:
                try:
                    self.root.after_cancel(job)
                except Exception:  # noqa: BLE001
                    pass
        self._after = self._layout_job = self._header_job = self._flash_job = self._focus_job = self._wall_job = None
        self._idle_job = self._data_job = self._job_chain = self._dpi_job = self._geo_job = self._mark_job = None
        self._settle_job = self._live_job = self._desk_job = self._bg_job = self._lazy_job = None
        self._auto_job = self._close_job = self._remind_job = self._quick_job = None
        self._deferred = {}
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:  # noqa: BLE001
                pass
            self.tray = None
        for job in list(self._later_jobs):
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
        self._later_jobs.clear()
        drop_timers(self.root, everything=True)         # 上面沒列到的（例如寬度變了等著重排的）也一起停（v0.87.0）
        if self in _WINDOWS:
            _WINDOWS.remove(self)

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
        self._wrap_status()                 # 換外觀、換首頁之後這一行是新的，還不知道視窗多寬（v0.90.0）
        self.wall_status()

    # ---- 背景工作 ----
    # ---- 換外觀、換首頁之後，卡片整張是新的（v0.86.0）----
    _was = {}                    # 重建前的那些卡片：新的接著寫（Card.take_over）

    def old_card(self, aid):
        """同一個軟體、快要被換掉的那張卡片（沒有 → None）。"""
        return self.cards.get(aid) or self._was.get(aid)

    def live_card(self, card):
        """拿著舊卡片的（背景跑完的結果、排著的動作、小視窗的按鈕）→ 現在畫面上的那一張。"""
        return self.cards.get(card.app["id"], card) if card is not None else None

    def run_bg(self, card, fn, done, busy_text=""):
        card = self.live_card(card)
        if card:
            card.set_busy(True, busy_text)

        def work():
            try:
                self.q.put((card, done, fn(), None))
            except Exception as e:  # noqa: BLE001 — 錯誤顯示在卡片上
                self.q.put((card, done, None, e))

        threading.Thread(target=work, daemon=True).start()

    RECV_UI_MS = 400     # v0.19.0：背景收更新的進度（卡片、動態島、右下角圖示）最多 0.4 秒更新一次

    def _apply_progress(self, progs, card=None):
        """下載／安裝進度：每個軟體只畫最後一筆（v0.19.0）。card = 只畫這一個（它的結果要先處理了）。"""
        for c in ([card] if card is not None else list(progs)):
            item = progs.pop(c, None)
            if item is None:
                continue
            _, cd, stage, d, total = item
            cd = self.live_card(cd)
            try:
                if cd.winfo_exists():
                    cd.progress(stage, d, total)
            except tk.TclError:
                pass

    def _poll(self):
        """背景跑完的結果、進度、右下角圖示、快捷鍵、AI 連線都從這裡進來，0.1 秒看一次。
        一件出錯只記下來、接著做下一件，也一定會再排下一次（v0.86.0）：以前排下一次寫在最後面，中間出了沒想到的錯就不再排，
        之後進度、結果、右下角的圖示全部沒有反應，要整個重開才好。"""
        progs = {}                                       # v0.19.0：這一輪每個軟體最後一筆下載進度
        try:
            while True:
                try:
                    item = self.q.get_nowait()
                except queue.Empty:
                    break
                self._safely(lambda: self._take(item, progs))
            self._safely(lambda: self._apply_progress(progs))
            if self._recv_pending:
                self._safely(self._flush_recv)
        finally:
            try:
                self._after = self.root.after(100, self._poll)
            except tk.TclError:
                pass

    def _safely(self, fn):
        """做一件事，回傳它的結果；元件剛好不見了就算了，其他的錯寫進 logs/error.log，不往外丟（→ None）。
        會自己再排下一次的（檢查更新、看有沒有收完…）都用這個包：一次出錯不能讓它從此不再跑。"""
        try:
            return fn()
        except tk.TclError:
            pass
        except Exception:  # noqa: BLE001
            self.log_error(*sys.exc_info())

    def _take(self, item, progs):
        """佇列裡的一件：進度先收著（progs），其他的當場做。"""
        if item[0] == "progress":
            progs[self.live_card(item[1])] = item
        elif item[0] == "ai":
            _, fn, box, ev = item
            self.root.after(0, lambda: self._ai_call(fn, box, ev))
        elif item[0] == "aievent":
            self._ai_show_event(*item[1:])
        elif item[0] == "hotkey":
            self.summon()
        elif item[0] == "instance":
            self.on_instance(item[1], item[2] if len(item) > 2 else None)
        elif item[0] == "tray":
            self.on_tray(item[1])
        elif item[0] == "recvline":            # 背景收更新的進度（v0.12.0）：先記著，v0.19.0 起併在一起更新
            _, card, text = item
            card = self.live_card(card)
            self._recv_pending[card] = text
            if text.lstrip()[:1].isdigit():
                card.recv_step(text)               # 「3/4 …」後面緊接著一堆點點：併在一起畫時不要漏掉第幾步
        elif item[0] == "openfail":
            _, card, code, log = item
            card = self.live_card(card)
            self.hub.mark_open_failed(card.app["id"], code)
            if card.winfo_exists():
                card.opening = False
                card.fail = {"code": code, "log": log, "tail": procs.tail(log) if log else ""}
                card.say(f"{card.app['name']} 沒有開起來", error=True)
                card.refresh(self.hub.view(card.app))
        else:
            card, done, res, err = item
            card = self.live_card(card)
            if card is not None:
                self._apply_progress(progs, card)     # 它的結果之前的進度先畫（不會在完成之後又跳回進度）
                self._recv_pending.pop(card, None)
            if card is not None and card.winfo_exists():
                card.set_busy(False)
            done(card, res, err)

    def progress_cb(self, card):
        return lambda stage, d, total: self.q.put(("progress", card, stage, d, total))

    def card_sig(self, card, v):
        """這張卡片畫出來會不會不一樣（v0.32.0）：資料、排法、釘選、展示／專注、正在忙的狀態都一樣就不用重畫。
        只差幾個字的（雲端跑到第幾項、數據的值、幾分鐘前）不放在這裡，放在 Card.soft_state：改字就好（v0.62.0；
        以前雲端每跑完一項那張就整張重做，而且每 10 分鐘全部的卡片一起重做一次）。"""
        try:
            data = json.dumps(card.hard_view(v), sort_keys=True, default=str, ensure_ascii=False)
        except (TypeError, ValueError):
            return None
        aid = card.app["id"]
        return (data, self.list_mode, self.compact, self.theme, aid in self.pins, card.busy and not card.opening, card.stage,
                card.bg_receiving, self.hub.present, self.focus_active(), json.dumps(card.app, sort_keys=True, default=str),
                self.hub.last_offline, self.hub.owner_mode, card.notes_open, card.owner_notes_open, card.tile_open,
                repr(card.fail), repr(self.recv_done.get(aid)), aid in self.hub.install_on_close(),
                json.dumps(self.hub.actions(card.app), sort_keys=True, default=str))

    def refresh_cards(self, changed_only=False):
        """重畫卡片：畫出來會一樣的就不重畫（v0.56.0 起一律這樣，使用者 2026-12-24「頁面刷新的時候會卡頓」；
        以前按「檢查更新」時每張都拆掉重做）。會影響卡片的東西都要放進 card_sig。changed_only 留著給舊的呼叫。"""
        with self.hub.same_moment():
            # 只改幾個字的直接改；有卡片要整張重做才「排好再畫」（那要把整頁重畫一次）
            again = any(c.needs_redraw(self.hub.view(c.app)) for c in self.cards.values())
            with self.still() if again else contextlib.nullcontext():
                self._refresh_cards()
        self.watch_receiving()
        self.schedule_publish_recheck()

    def _refresh_cards(self):
        for app in self.hub.apps():
            card = self.cards.get(app["id"])
            if card is not None:
                card.refresh_if_changed(self.hub.view(app))
        self.draw_dock()
        self.island_changed()
        self.layout()

    def schedule_publish_recheck(self):
        """剛發佈的軟體、網站還沒跟上（v0.20.0）：在 2、5、10 分鐘後背景再查一次那個軟體（只查它，一次一個 after；跟上了、
        或 30 分鐘到了就不再排）。以前收完馬上查，讀到 GitHub 快取的舊版，卡片就說「比網站新・還沒發佈」。"""
        if self._closed or self._pub_job is not None:
            return None
        due = self.hub.publish_recheck_due()
        if due is None:
            return None
        self._pub_job = True                        # 佔位：_later 是一次性的，close 時一起取消
        self._later(int(due * 1000) + 50, self._publish_recheck_tick)
        return due

    def _publish_recheck_tick(self):
        self._pub_job = None
        if self._closed:
            return
        ids = self.hub.publish_recheck_ids()
        if not ids:
            self.schedule_publish_recheck()
            return

        def done(*_a):
            self.refresh_cards(changed_only=True)
            self._safely(self.after_publish_news)
        self.run_bg(None, lambda: self.hub.refresh(auto=True, only=ids), done)

    def start_refresh(self, auto=True):
        self._refresh_t = time.time()
        self.check_btn.state(["disabled"])
        self.status.configure(text="檢查更新中…")
        self.wall_status()

        def done(_card, res, err):
            try:
                self.check_btn.state(["!disabled"])
            except tk.TclError:
                pass
            self.refresh_cards()
            self.show_status(res if not err else {"*": f"檢查失敗：{err}"})
            if not err and not (res or {}).get("*"):
                self.check_queue()         # 連上網路了：離線時排的收更新提醒你
                self.tell_news()           # 新出現的版本：藏在背景時跳通知（v0.12.0）
                self._safely(self.after_publish_news)      # 推上去了卻沒有安裝檔、收完要接著更新裝著的那一份（v0.92.0）
                self.offer_auto_update()   # 好幾個在等更新：問一次要不要自動（v0.53.0）

        self.run_bg(None, lambda: self.hub.refresh(auto=auto), done)

    OPENING_MS = 6000            # 叫起來之後，按鈕再寫幾秒「打開中…」（不輪詢；開得更慢的軟體，過了這幾秒才能再按一次）

    def _opened(self, aid):
        """「打開中…」結束：用 id 找卡片（中間換過外觀的話，卡片是新的）。"""
        card = self.cards.get(aid)
        if card is not None and card.opening:
            card.opening = False
            card.refresh_if_changed(self.hub.view(card.app))
            self.draw_dock()

    def open_app(self, card):
        card = self.live_card(card)
        aid = card.app["id"]
        if card.opening:                       # 連按兩次只開一次（v0.53.0）
            self.show_flash(f"{card.app['name']} 正在打開，視窗幾秒內會出現")
            return
        card.fail = None
        card.opening = True

        def go():
            staged = self.hub.apply_staged(aid, progress=lambda d, total: self.q.put(("progress", card, "install",
                                                                                      d, total)))
            return staged, self.hub.open(aid)

        card.activity = "打開中…"

        def done(card, res, err):
            if err:
                card.opening = False
                card.say(f"打不開：{err}", error=True)
            else:
                self._later(self.OPENING_MS, lambda: self._opened(aid))
                staged, info = res
                if staged:                      # 平常不在卡片上多寫一行（v0.56.0）：按鈕已經寫「打開中…」，多一行會把整頁往下推
                    card.say(f"已先更新到 v{staged}，已在背景打開，視窗幾秒內會出現")
                self.show_flash(f"{card.app['name']} 已在背景打開，視窗幾秒內會出現")
                self.watch_open(card, info)
                if not getattr(self.hub, "demo_root", None):
                    jumplist.update_in_background(self.hub)   # 工作列右鍵的「最近用過」跟著更新
            self.after_change(card)

        self.run_bg(card, go, done)
        self.draw_dock()                       # 啟動磚上也寫「打開中…」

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
        card = self.live_card(card)
        aid = card.app["id"]

        def download(fn, done_cb, text):
            ev = threading.Event()
            self.run_bg(card, lambda: fn(ev.is_set), done_cb, text)
            self.live_card(card).start_stage("download", ev)

        def after_check(card, pf, err):
            if err:
                card.say(f"檢查失敗：{err}", error=True)
                return
            if not pf["ok"]:
                messagebox.showwarning(self.hub.name, "\n".join(pf["problems"]), parent=self.root)
                return
            if pf["running"] is True:
                choice = ask_running(self, card.app["name"])
                if choice == "onclose":           # v0.12.0：先下載，關掉時在背景裝
                    download(lambda c: self.hub.stage(aid, progress=self.progress_cb(card), cancel=c), onclose_done,
                             "在背景下載中…")
                elif choice == "next":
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

        def onclose_done(card, ver, err):
            if err:
                card.say("已取消下載，什麼都沒有改" if cancelled(err) else f"下載失敗：{err}", error=not cancelled(err))
            else:
                self.hub.set_install_on_close(aid, ver)
                card.say(f"v{ver} 已經下載並驗證好；你關掉 {card.app['name']} 之後會在背景自動裝好、跳通知")
                self.start_close_watch()
            self.after_change(card)

        def update_done(card, res, err):
            if not err and self.hidden():           # 藏在背景時裝好：跳通知（v0.12.0）
                self.notify("更新", f"{card.app['name']} 已更新到 v{res['version']}", app=card.app["id"])
            if err:
                card.say("已取消下載，什麼都沒有改" if cancelled(err) else f"沒有更新：{err}", error=not cancelled(err))
            else:
                extra = ("　「⋯」→「結束 Yeep Hub」再打開後生效（按 ✕ 只會縮到工作列）"
                         if card.app.get("role") == "hub" else "")
                if new and not self.pins and not self.hub.ui_get("pin_hinted", False):
                    # 裝好第一個軟體（v0.37.0）：說一次可以釘選
                    self.hub.ui_set("pin_hinted", True)
                    extra += "　按這張卡片右上角的 ☆，它會排到最上面的「常用」，點一下就打開"
                if new and card.app.get("role") != "hub":      # 第一次裝（v0.52.0）：說接下來做什麼，不說幾個檔案
                    card.say(f"裝好了！按「開啟」就能用{'。' + extra.strip() if extra else ''}")
                    self.show_flash(f"{card.app['name']} 裝好了，按「開啟」就能用", force=True)
                else:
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

    def start_rollback(self, card, steps=None, ask=None):
        """還原。留了好幾版 → 先問要回到哪一版（RollbackDialog）；只有一版 → 照舊問一次就還原。"""
        card = self.live_card(card)
        backs = card.v.get("backups") or ([card.v["rollback"]] if card.v.get("rollback") else [])
        if steps is None and len(backs) > 1:
            return RollbackDialog(self, card, backs)
        steps = steps or 1
        target = backs[steps - 1] if 0 < steps <= len(backs) else {}
        what = "上一版" if steps == 1 else f"{steps} 版前"
        ask = ask or (lambda text: messagebox.askokcancel(self.hub.name, text, parent=self.root))
        if not ask(f"把 {card.app['name']} 還原成{what}{(' v' + target['version']) if target.get('version') else ''}？\n請先關掉它。"):
            return None

        def done(card, ver, err):
            card.say(f"沒有還原：{err}" if err else f"已還原到{what}{(' v' + ver) if ver else ''}", error=bool(err))
            self.after_change(card)

        self.run_bg(card, lambda: self.hub.rollback(card.app["id"], steps=steps), done, "還原中…")
        return True




# 開不起來時還是要留著的（使用者自己選的、裝在哪裡）；其他的（查到的版本、紀錄、時間）再查、再記就有
KEEP_SECTIONS = ("ui", "ui_aside", "dirs", "skip", "custom", "launch_args", "installed", "local_apps", "local_updates", "local_ignored")


def _throw_away(root):
    """開到一半的視窗：排著的取消、整個拿掉（留著的話，之後的圖都會畫到它那裡去）。"""
    try:
        drop_timers(root, everything=True)
    except tk.TclError:                 # 視窗早就沒了
        return
    remove(root)


def _open_window(hub, make_root):
    """開主視窗 → (root, win)。記住的東西裡有一樣讓它開不起來 → 一步一步拿掉再開（v0.86.0）：先不用畫面設定，再不用查到的版本和紀錄。
    以前一開就出錯的話什麼都看不到（pythonw 沒有黑色視窗），連收下一版把它修好都沒辦法。畫面設定留在 ui_aside，換一版再試一次。"""
    store = hub.store
    aside = store.section("ui_aside")
    if aside.get("ui") and aside.get("version") != __version__:             # 換了一版：你原本的設定再試一次
        store.data["ui"] = {**aside["ui"], **store.section("ui")}
        aside.clear()
    whole, ui = dict(store.data), dict(store.section("ui"))
    plain = {k: v for k, v in ui.items() if isinstance(v, bool)}             # 開關留著；樣子、排法、圖片先不用
    trouble = ""
    for look, records in ((True, True), (False, True), (True, False), (False, False)):
        store.data = {k: v for k, v in whole.items() if records or k in KEEP_SECTIONS}
        store.data["ui"] = dict(ui if look else plain)
        root = make_root()
        try:
            win = HubWindow(root, hub)
            break
        except Exception:  # noqa: BLE001
            trouble = trouble or traceback.format_exc()
            _throw_away(root)
            if not look and not records:                                     # 都拿掉了還是不行：YeepHub.pyw 會說怎麼辦
                store.data = whole
                raise
    if trouble:
        hub.write_error(trouble)
        if not look:
            store.data["ui_aside"] = {"version": __version__, "ui": ui}
        if not records:
            store.set_aside()
        store.save()
        win.start_trouble = trouble
    return root, win


def main(argv=None, hub=None):
    argv = argv or []
    if "--shot" in argv:
        return shot_main(argv[argv.index("--shot") + 1:])
    open_error = None
    if "--open" in argv and argv.index("--open") + 1 < len(argv):
        aid = argv[argv.index("--open") + 1]
        hub = hub or Hub()
        err = open_from_jumplist(aid, hub)
        if err is None:
            return 0
        open_error = (aid, err)       # 打不開：開 Yeep Hub 的視窗，卡片上寫原因
    background = "--background" in argv          # 開機自動啟動（v0.11.0）：開好就藏在背景
    if background and hub is None:                # 開機後等一下再開（v0.14.0，--delay 90）：不跟其他開機程式搶
        from . import autostart as _AS
        wait = _AS.parse_delay(argv)
        if wait:
            time.sleep(wait)
    t_start = time.monotonic()          # 打開花多久（v0.16.0，體檢看得到；開機延後等的那段不算）
    hub = hub or Hub()
    # 一直在背景開著（v0.10.0）：已經有一個 Yeep Hub 開著 → 叫它出來就好，不多開一個（開機那次已經開著就什麼都不做）
    from . import instance, tray as TR
    from .yeep_core import receivemark as RM
    if not getattr(hub, "demo_root", None) and instance.hand_over(hub.data_dir, "ping" if background else "show",
                                                                  pid_alive=RM.pid_alive):
        return 0
    set_app_id()
    set_dpi_aware()                    # 高解析度螢幕：字用真的解析度畫（不然 Windows 會把整個視窗放大，字會糊）

    def make_root():
        root = tk.Tk()
        ico = icon_path()
        if ico and sys.platform.startswith("win"):
            try:
                root.iconbitmap(default=ico)
            except tk.TclError:
                pass
        return root
    root, win = _open_window(hub, make_root)
    root.report_callback_exception = win.log_error      # 長久開著：一個按鈕出錯不要整個掉（v0.13.0）
    server = watch = None
    if not getattr(hub, "demo_root", None):
        from .yeep_core import hang
        watch = hang.Watch(root, os.path.join(hub.data_dir, "logs"), hub.write_error, name=hub.name).start()      # 整個沒有反應的時候記下停在哪裡（v0.87.0）
        try:
            server = instance.Server(hub.data_dir, lambda a, arg: win.q.put(("instance", a, arg))).start()
            win.on_quit = server.stop
        except OSError:
            server = None              # 開不了也沒關係：只是再點捷徑時會多開一個
    if not getattr(hub, "demo_root", None) and TR.Tray.supported() and hub.ui_get("tray", True):
        t = TR.Tray(lambda a: win.q.put(("tray", a)), tip=hub.name, icon_path=icon_path(), owner=hub.owner_mode)
        if t.start():
            win.tray = t
    root.protocol("WM_DELETE_WINDOW", win.on_close_button)
    if background:
        win.hide_to_background("tray" if win.tray_ok() else "minimize")
    else:
        win.zoom_like_last_time()
    _setup_autostart(win, hub, background)
    root.after(1200, win.restore_ai)       # 上次 AI 連線開著 → 自動開（v0.11.0）
    win._later(900, win.maybe_welcome)     # 第一次用（一個都還沒裝）：帶你做三件事（v0.35.0）
    win.schedule_auto_check()              # 開著的時候每 4 小時檢查一次更新（v0.12.0）
    win.schedule_quick_check()             # 新版一發佈就通知：每 2 分鐘看一下分支清單（v0.21.0）
    root.after(2000, win.schedule_receive_remind)   # 收更新排的提醒（v0.16.0）
    root.after(3000, win.start_close_watch)  # 上次說「關掉時自動更新」的還沒裝（v0.12.0）
    if sys.platform == "darwin":       # Mac：點 Dock 的圖示叫回來
        try:
            root.createcommand("::tk::mac::ReopenApplication", win.show_window)
        except tk.TclError:
            pass
    if open_error:
        card = win.cards.get(open_error[0])
        if card is not None:
            card.say(f"從工作列打不開：{open_error[1]}", error=True)
    win.check_shortcuts()
    if not getattr(hub, "demo_root", None):
        jumplist.update_in_background(hub)
    # 先畫出上次存的畫面（上面都只讀這台電腦的檔），畫好才在背景連網檢查更新
    root.after_idle(lambda: hub.note_startup(time.monotonic() - t_start, background=background))
    root.after(300, lambda: win.start_refresh(auto=True))
    if hub.housekeep_due():              # 定期整理空間：打開時、離上次超過一天才做（v0.6.0）
        root.after(1500, lambda: win.do_housekeep(auto=True))
    root.after(2500, win.discover)          # 旁邊有新的 yeep.json 軟體就自動加進來（v0.7.0；只看一層，很快）
    root.after(4000, win.weekly_hello)      # 新的一週第一次打開：動態島說一句上週回顧（v0.8.0）
    root.after(3000, win.sync_check)        # 設定同步資料夾：另一台存了不一樣的就問（v0.25.0）
    win._later(1200, win.tell_start_trouble)   # 記住的設定壞了、或讓它開不起來：說一聲（v0.86.0）
    win.watch_sky()                          # 天亮、天黑、換一天：封面跟著變（v0.74.0）
    win._later(1600, win.tell_new_home)     # 換了新首頁的第一次：說一聲怎麼用、怎麼換回去（v0.67.0）
    try:
        root.mainloop()
    finally:
        if watch is not None:
            watch.stop()
        if server is not None:
            server.stop()
    return 0


def screen_scale():
    """這台電腦的縮放（Windows 登錄檔的 AppliedDPI）→ 自我測試有的那幾種裡最接近的一個。讀不到就是 1.0。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop\WindowMetrics") as k:
            dpi = int(winreg.QueryValueEx(k, "AppliedDPI")[0])
    except (ImportError, OSError, ValueError, TypeError):
        dpi = 96
    return min((1.0, 1.25, 1.5), key=lambda s: abs(s - dpi / 96))


def tk_scaling(value=None):
    """Tk 的螢幕縮放（點 → 像素；100% 是 96/72）。給 value 就改掉、回傳原本的。
    這個值整個行程共用：改了以後開的每個視窗都跟著變，所以排版自我測試、放大螢幕的測試用完要設回去。"""
    try:
        r = tk.Tk()
    except tk.TclError:
        return None
    try:
        r.withdraw()
        old = float(r.tk.call("tk", "scaling"))
        if value:
            r.tk.call("tk", "scaling", value)
        return old
    finally:
        r.destroy()


def selftest(shot_dir=None, scales=(1.0, 1.25, 1.5), many=40, light=False):
    """排版自我測試。light（v0.51.0）：使用者電腦收更新時只測這台螢幕的縮放、一種大小；全部的組合由雲端測。"""
    keep = tk_scaling()
    try:
        return selftest_run(shot_dir, scales, many, light)
    finally:
        # v0.61.0：以前測完留在最後測的那個縮放，同一次跑、排在後面的測試全都變成 125% 或 100%（和這台螢幕真的縮放不一樣）
        tk_scaling(keep)


def selftest_run(shot_dir, scales, many, light):
    from . import demo
    problems = []
    sizes, many_scales, many_kinds, many_sizes = SIZES, (1.0, 1.5), (False, True, "list"), ((560, 420), (1366, 768), (1920, 1040))
    if light:
        scales = many_scales = (screen_scale(),)
        sizes, many_kinds, many_sizes = SIZES[1:2], (False,), ((1366, 768),)
    styles = {1.0: (("light", False), ("dark", True), ("anime", False), ("korean", True)),
              1.25: (("light", False), ("dark", True), ("anime", True)),
              1.5: (("light", False), ("dark", True), ("korean", False))}
    if light:
        styles = {scales[0]: (("light", False),)}
    for owner_mode in (True, False):
        hub, root_dir = demo.make(owner_mode=owner_mode)
        gif = demo.demo_gif(os.path.join(root_dir, "pics", "demo.gif"))
        if owner_mode:
            # v0.10.0：一張卡片上次收更新沒發佈（原因、下一步、看紀錄、再收一次），排版也不能被切
            from . import receivelog as RL
            for a in hub.apps():
                pend, _ = hub.store.get_cache(a["id"], "pending")
                if pend and pend.get("ci_state") == "success":
                    tail = ["跑測試中…", "FAILED tests/test_很長的名字.py::test_收更新 - AssertionError", "1 failed, 300 passed",
                            "⚠ 測試沒有全部通過，所以沒有發佈，網站沒有更新。"]
                    hub.store.section("receive_log").setdefault("items", []).append(
                        {"app": a["id"], "version": pend["version"], "at": time.time() - 600, "done": False, "secs": 44.6,
                         "still_pending": True, "why": RL.diagnose(tail), "tail": tail})
                    break
        try:
            # 常用列：釘三個（其中一個名字最長的），看排起來不會超出
            for aid in [a["id"] for a in hub.apps()][:3]:
                if aid not in hub.pins():
                    hub.toggle_pin(aid)
            for scale in scales:
                for theme, compact in styles.get(scale, (("light", False), ("dark", True))):
                    root, win = tk.Tk(), None
                    try:
                        root.tk.call("tk", "scaling", scale * 96 / 72)
                        hub.ui_set("theme", theme)
                        hub.ui_set("compact", compact)
                        win = HubWindow(root, hub)
                        win.dpi_finder = lambda root: None         # 測的是假裝的縮放：不要發現「螢幕其實是 100%」又排回去
                        if theme == "anime" and not owner_mode:
                            # 自己的圖片（會動的 GIF）放在標題列和一張卡片上
                            for err in (win.set_header_picture(gif),
                                        win.set_card_picture(next(iter(win.cards)), gif)):
                                if err:
                                    problems.append(f"放圖片失敗：{err}")
                        first = next(c for c in win.cards.values() if card_status(c.v) == "update")
                        first.notes_open = True            # 有一張展開說明，看展開後也不會被切
                        first.refresh(hub.view(first.app))
                        if theme in ("anime", "korean"):
                            # 動態島：一張卡片下載到一半、另一張在打開
                            first.busy, first.stage, first.stage_pct = True, "download", 45
                            first.stage_text = "下載中 4.5 MB / 10 MB"
                            other = [c for c in win.cards.values() if c is not first][0]
                            other.busy, other.activity = True, "打開中…"
                            win.island.expanded = True
                            win.island_changed()
                            win._draw_header()
                        if scale == 1.25:
                            # v0.6.0：專注模式（標題旁的小標籤、更新只留一行）＋離線排隊的提醒，排版也不能被切
                            win.focus_on(2)
                            if owner_mode:
                                hub.queue_receive(first.app["id"], "9.9.9")
                                hub.last_offline = False
                                win.check_queue()
                        for w, h in sizes:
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
                        if scale == 1.0:
                            # 指令面板、版本紀錄：開得起來、有東西、關得掉
                            win.open_palette()
                            _pump(root)
                            if not win.palette or not win.palette.shown:
                                problems.append(f"{theme}：指令面板沒有東西")
                            elif shot_dir:
                                _shot(root, os.path.join(shot_dir, f"{'owner' if owner_mode else 'user'}-{theme}"
                                                                   "-palette.png"), win.palette.top)
                            if win.palette:
                                win.palette.close()
                            win.open_versions("pending" if owner_mode else "released")
                            _pump(root)
                            if not win.versions_dlg.txt.get("1.0", "end").strip():
                                problems.append(f"{theme}：版本紀錄是空的")
                            win.versions_dlg.close()
                            # v0.6.0：看完整的開啟紀錄
                            card = next(c for c in win.cards.values() if c.app.get("role") != "hub")
                            hub.open(card.app["id"], opener=lambda path, folder: None)
                            dlg = card.on_show_log()
                            _pump(root)
                            if dlg is None or not dlg.words.cget("text"):
                                problems.append(f"{theme}：開啟紀錄打不開")
                            elif shot_dir:
                                _shot(root, os.path.join(shot_dir, f"{'owner' if owner_mode else 'user'}-{theme}"
                                                                   "-log.png"), dlg.top)
                            if dlg is not None:
                                dlg.close()
                            # v0.78.0：改了什麼（一次好幾版的、一版的）：字不能被切掉
                            from .yeep_core import layoutcheck as _LC
                            for aid in ("magictool", "magpie"):
                                dn = win.open_notes(aid)
                                _pump(root)
                                if dn is None:
                                    problems.append(f"{theme}：「改了什麼」打不開（{aid}）")
                                    continue
                                if shot_dir:
                                    _shot(root, os.path.join(shot_dir, f"{'owner' if owner_mode else 'user'}-{theme}-notes-{aid}.png"), dn.top)
                                problems += _LC.audit(dn.top, f"{theme} 改了什麼")[0]
                                dn.close()
                            # v0.7.0：動態、體檢、外掛、迷你列都打得開、關得掉
                            for opener in (win.open_activity, win.open_health, win.open_plugins, win.open_stall_share):
                                d2 = opener()
                                _pump(root)
                                if shot_dir:
                                    _shot(root, os.path.join(shot_dir, f"{'owner' if owner_mode else 'user'}-{theme}-"
                                                                       f"{opener.__name__}.png"), d2.top)
                                d2.close()
                            if owner_mode:                     # v0.9.0：一個一個收的勾選視窗
                                d3 = win.open_receive_batch()
                                _pump(root)
                                if d3 is None:
                                    problems.append(f"{theme}：擁有者打不開「一個一個收」")
                                else:
                                    if shot_dir:
                                        _shot(root, os.path.join(shot_dir, f"owner-{theme}-receive_batch.png"), d3.top)
                                    b = d3.start_btn
                                    if (b.winfo_rootx() + b.winfo_width() > d3.top.winfo_rootx() + d3.top.winfo_width() + 1
                                            or b.winfo_rooty() + b.winfo_height() > d3.top.winfo_rooty() + d3.top.winfo_height() + 1):
                                        problems.append(f"{theme}：「一個一個收」的開始按鈕被切掉")
                                    d3.close()
                                d4 = ReceiveCheckDialog(win, run=False)        # v0.9.1：收更新前檢查（不連網：給它假的結果）
                                d4.show([{"id": a["id"], "name": a["name"], "state": st,
                                          "text": "v1.2.3：雲端測試 全部通過（6 項）" if st == "ready" else
                                          "v1.2.3：雲端測試 全部通過\n但是這台電腦：D:\\很長很長的資料夾名稱\\收更新.bat 找不到"}
                                         for a, st in zip(hub.apps(include_hub=True)[:7],
                                                          ["ready", "bad", "wait", "none", "ready", "offline", "ready"])])
                                _pump(root)
                                if shot_dir:
                                    _shot(root, os.path.join(shot_dir, f"owner-{theme}-receive_check.png"), d4.top)
                                b = d4.batch_btn
                                if b.winfo_rootx() + b.winfo_width() > d4.top.winfo_rootx() + d4.top.winfo_width() + 1:
                                    problems.append(f"{theme}：「收更新前檢查」的按鈕被切掉")
                                d4.close()
                                # v0.10.0：一個一個收的總結
                                apps7 = hub.apps(include_hub=True)
                                win._batch_results = [
                                    {"app": apps7[0]["id"], "name": apps7[0]["name"], "state": "ok", "version": "1.2.3",
                                     "secs": 95},
                                    {"app": apps7[1]["id"], "name": apps7[1]["name"], "state": "fail", "version": "2.0.0",
                                     "text": "這台電腦上的測試沒過",
                                     "next": "把紀錄給 Claude 看（AI 連線開著的話，它自己讀得到）；修好會推新的 pending"},
                                    {"app": apps7[2]["id"], "name": apps7[2]["name"], "state": "stop", "version": "0.5.4",
                                     "text": f"沒有收：{apps7[1]['name']} 沒發佈，後面的先停下來"}]
                                win._batch_t0 = time.time() - 300
                                d5 = win.batch_summary()
                                _pump(root)
                                if shot_dir:
                                    _shot(root, os.path.join(shot_dir, f"owner-{theme}-batch_summary.png"), d5.top)
                                found5, _b = _LC.audit(d5.top, f"{theme} 一個一個收的總結")
                                problems += found5
                                d5.close()
                                # v0.10.0：收更新的紀錄（沒發佈的那張卡片）
                                fc = next((c for c in win.cards.values() if c.v.get("receive_fail")), None)
                                if fc is None:
                                    problems.append(f"{theme}：沒發佈的卡片沒有顯示原因")
                                else:
                                    d6 = fc.on_receive_log()
                                    _pump(root)
                                    if "測試沒有全部通過" not in d6.txt.get("1.0", "end"):
                                        problems.append(f"{theme}：收更新紀錄沒有內容")
                                    elif shot_dir:
                                        _shot(root, os.path.join(shot_dir, f"owner-{theme}-receive_log.png"), d6.top)
                                    problems += _LC.audit(d6.top, f"{theme} 收更新的紀錄")[0]
                                    d6.close()
                            mb = win.open_minibar()
                            _pump(root)
                            if not mb.tiles and hub.pins():
                                problems.append(f"{theme}：迷你列沒有常用的軟體")
                            win.close_minibar()
                            _pump(root)
                        if scale == 1.25:
                            win.focus_off()
                            hub.unqueue_receive(first.app["id"])
                        if hub.pins():
                            n_tiles = len(win.dock_tiles.items) if win.dock_tiles else 0
                            if n_tiles != len(hub.pins()):
                                problems.append(f"常用列應該有 {len(hub.pins())} 個，結果是 {n_tiles}")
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
            hub.ui_set("header_pic", None)
            hub.ui_set("card_pics", {})
        finally:
            demo.cleanup(root_dir)
    if many:
        hub, root_dir = demo.make(owner_mode=True, extra=many)
        try:
            for scale in many_scales:
                for compact in many_kinds:           # 卡片、精簡、列表（v0.15.0）三種排法
                    root, win = tk.Tk(), None
                    try:
                        root.tk.call("tk", "scaling", scale * 96 / 72)
                        hub.ui_set("compact", bool(compact))
                        hub.ui_set("list", compact == "list")
                        hub.ui_set("theme", "light")
                        for aid in [a["id"] for a in hub.apps()][-9:]:   # 釘很多個：常用列要會換行
                            if aid not in hub.pins():
                                hub.toggle_pin(aid)
                        if not hub.app_sets():           # 一鍵組合（v0.16.0）：名字長、軟體多也不能被切掉
                            for aid in [a["id"] for a in hub.apps()][:6]:
                                hub.add_to_set("量測和分析用的一整組", aid)
                            for aid in [a["id"] for a in hub.apps()][6:8]:
                                hub.add_to_set("記帳", aid)
                        win = HubWindow(root, hub)
                        for w, h in many_sizes:
                            root.geometry(f"{w}x{h}")
                            _pump(root, 6)
                            kind = "列表" if compact == "list" else "精簡" if compact else "卡片"
                            where = f"{many} 個假軟體 {kind} {int(scale * 100)}% {w}x{h}"
                            check_window(root, win, where, problems)
                            n = len(win.visible_cards())
                            if n != len(hub.apps()):
                                problems.append(f"{where}：只看到 {n} 張卡片（應該 {len(hub.apps())}）")
                            if shot_dir and scale == 1.0:
                                _shot(root, os.path.join(shot_dir,
                                                         f"many-{'list' if compact == 'list' else 'compact' if compact else 'cards'}-{w}x{h}.png"))
                    finally:
                        if win:
                            win.close()
                        root.destroy()
        finally:
            demo.cleanup(root_dir)
    from . import wallcheck                # 首頁是封面牆的時候（v0.67.0）：畫在 Canvas 上的字要另外量
    return problems + wallcheck.run(HubWindow, shot_dir, light=light, scale_now=scales[0])


def shot_main(argv):
    """網站和卡片用的 Yeep Hub 截圖（假資料、不連網）：python YeepHub.pyw --shot 資料夾"""
    from . import covers, demo
    out = argv[0] if argv else "shots"
    covers.NIGHT = False                         # 網站上的圖一律白天的樣子，不跟著雲端幾點拍的變
    hub, root_dir = demo.make(owner_mode=False, home="wall")
    hub.folder_alias = demo.short_paths(hub)     # 卡片上顯示 D:\MagicTool 這種平常的位置，不是暫存資料夾
    try:
        for aid in ("tallomi", "magictool", "lowtempanalysis"):     # 常用列放三個
            if hub.app(aid) and aid not in hub.pins():
                hub.toggle_pin(aid)
        for app in hub.apps():                       # 平常的樣子：只有兩個有新版，不是每個都等著更新
            pub, _at = hub.store.get_cache(app["id"], "published")
            if app["id"] not in ("magictool", "magpie"):
                pub = dict(pub, version="0.9.0")
            hub.store.put_cache(app["id"], "published", dict(pub, notes=["示範：畫面更順，修好一個小問題"]))
        for theme in [k for k, _name in THEME_ORDER]:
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
    # 冰箱、詳細、小視窗（擁有者的示範資料）：Claude 看真的 Windows 上長什麼樣子用，不放到網站
    hub, root_dir = demo.make(owner_mode=True, home="fridge")
    hub.folder_alias = demo.short_paths(hub)
    root, win = tk.Tk(), None

    def take(name, dlg=None):
        _pump(root, 6)
        time.sleep(0.3)
        if dlg is not None:
            dlg.top.geometry("+260+40")
        _shot(root, os.path.join(out, f"hub-{name}.png"), dlg.top if dlg is not None else None)
        if dlg is not None:
            dlg.close()
    try:
        win = HubWindow(root, hub)
        root.geometry("1280x800+0+0")
        take("fridge")
        win.set_view_mode("wall")
        win.show_detail("notebook")
        take("detail")
        win.hide_detail()
        def broken():
            """一打開就關掉的軟體（示範）：看紀錄。"""
            c, path = win.cards["inspectr"], hub.log_path("inspectr")
            with open(path, "w", encoding="utf-8") as f:
                f.write("Traceback (most recent call last):\n  File \"launcher.py\", line 12, in <module>\n    import qcodes\nModuleNotFoundError: No module named 'qcodes'\n")
            c.fail = {"code": 1, "log": path, "tail": procs.tail(path)}
            return c.on_show_log()
        for name, fn in (("health", win.open_health), ("receive", win.open_receive_batch), ("settings", win.open_settings), ("looks", win.on_looks),
                         ("welcome", lambda: WelcomeDialog(win)), ("ai", lambda: win.on_ai() or win.ai_dlg), ("activity", win.open_activity),
                         ("log", broken),
                         ("cover", lambda: win.open_cover("magpie")), ("versions", lambda: win.open_versions("pending") or win.versions_dlg), ("notes", lambda: win.open_notes("notebook")), ("palette", lambda: win.open_palette() and win.palette)):
            try:
                take(name, fn())
            except (tk.TclError, AttributeError, StopIteration) as e:        # 一張拍不到不影響其他的
                print(f"{name} 沒拍到：{e}")
        demo.calm(hub)
        win.refresh_cards()
        take("calm")
        take("activity-week", win.open_activity())
        covers.NIGHT = True
        win.set_theme("dark")
        take("night")
        covers.NIGHT = False
    finally:
        if win:
            win.close()
        root.destroy()
        demo.cleanup(root_dir)
    return 0


def selftest_main(argv):
    shot_dir = argv[0] if argv else None
    problems = selftest(shot_dir)
    for p in problems:
        print("✗", p)
    print("自我測試：" + ("全部通過" if not problems else f"{len(problems)} 個排版問題"))
    return 1 if problems else 0


class _Facade(type(sys)):
    """`yeephub.gui` 是對外的門面：在這裡換掉一個名字（測試的 patch.object(gui, "open_path", …)），各個拆出去的模組也跟著換。"""

    def __setattr__(self, key, val):
        super().__setattr__(key, val)
        for mod in _PARTS:
            if key in mod.__dict__:
                setattr(mod, key, val)


sys.modules[__name__].__class__ = _Facade
