"""Yeep Hub 畫面的基礎：小元件（Btn、Flow、ScrollFrame、Switch、Tip…）和不靠主視窗的小函式。

v0.33.0 從 gui.py 拆出來（gui.py 原本 8,000 多行，好幾個對話同時改容易撞）。對外還是用 `yeephub.gui`：
gui.py 把這裡的名字全部帶進去，測試和其他程式不用改。這個檔不能 import gui／gui_dialogs／gui_cards。"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
import weakref
from tkinter import filedialog, messagebox, ttk
from . import ROOT, __version__, config, estimate, procs, sources, textfix
from . import covers, jumplist, looks, media, paint, shortcuts

__all__ = [
    "PAD",
    "GAP",
    "MIN_CARD",
    "MIN_ROW",
    "MAX_COLS",
    "RESIZE_SETTLE_MS",
    "RESIZE_AGAIN_MS",
    "RESIZE_HOLD_MS",
    "mouse_down",
    "LIVE_AFTER_MS",
    "_WINDOWS",
    "THEMES",
    "THEME_ORDER",
    "BAND",
    "GROUP_OTHER",
    "PINNED",
    "one_line",
    "batch_note",
    "batch_note_app",
    "next_time",
    "parse_hhmm",
    "_setup_autostart",
    "_autostart_delay",
    "_disk_version",
    "_spawn_background",
    "_autostart_note",
    "_autostart_on",
    "_waited",
    "_when",
    "system_dark",
    "_mix",
    "asset",
    "icon_of",
    "_ago",
    "_day",
    "dot_state",
    "card_status",
    "OPENING",
    "has_pending",
    "wants_receive",
    "FAMILIES",
    "pick_family",
    "Fonts",
    "Images",
    "scale_fraction",
    "_call",
    "chip_colors",
    "letter_icon",
    "letter_image",
    "app_badge",
    "app_image",
    "parse_geometry",
    "fit_geometry",
    "fit_window",
    "Tip",
    "Switch",
    "Btn",
    "Para",
    "Pill",
    "RoundFrame",
    "ThinBar",
    "Check",
    "center_on",
    "hide_from_capture",
    "plain_progress",
    "painter",
    "forget_widths",
    "px",
    "Flow",
    "tall_bg",
    "drop_timers",
    "remove",
    "_wheel_to",
    "scroll_with",
    "empty_top",
    "unmapped",
    "Settled",
    "ScrollEdge", "ScrollFrame",
    "_wrap",
    "_descendants",
    "open_path",
    "DockTile",
    "group_title",
    "columns_for",
    "CTX_NAMES",
    "PERM_TEXT",
    "AI_TOOL_TEXT",
    "SEARCH_STATUS",
    "ask_text",
    "ask_running",
    "icon_path",
    "open_from_jumplist",
    "SIZES",
    "_Ev",
    "settle_all",
    "_pump",
    "check_window",
    "_shot",
]


PAD = 16


GAP = 14


MIN_CARD = 330          # 卡片最窄（欄數 = 可用寬度 ÷ 這個）


MIN_ROW = 320           # 精簡排法一格最窄（v0.61.0：以前 520，預設的視窗只排得下一欄，比卡片排法還長）


MAX_COLS = 4


RESIZE_SETTLE_MS = 160   # 拖曳改大小：停下來這麼久才重排卡片、換行（v0.10.0；之前每一下都整個重排，很卡）


RESIZE_AGAIN_MS = 1000   # 離上一次改大小不到這麼久 → 還在拖曳（v0.48.0；以前用 160：電腦忙、一格就超過 160 毫秒時每一格都被當成第一下，全部重排）


RESIZE_HOLD_MS = 400     # 滑鼠還按著邊框：停住這麼久才重排（v0.48.0）


LIVE_AFTER_MS = 1500     # 剛打開的這段時間不算拖曳（開視窗時會連續改好幾次大小）


_WINDOWS = []            # 開著的 HubWindow（自我測試量排版前先 settle；close() 拿掉）


THEMES = {
    "light": {
        "bg": "#f3f5fa", "surface": "#ffffff", "surface2": "#eef1f8", "border": "#e1e6f0",
        "text": "#1c2333", "sub": "#4d566b", "muted": "#636d81", "accent": "#4963d7", "accent2": "#3d57d6",
        "on_accent": "#ffffff", "good": "#13865a", "good_bg": "#e3f6ec", "warn": "#a65c00", "warn_bg": "#fff1dc",
        "bad": "#c93636", "bad_bg": "#fde8e8", "owner": "#7448d8", "owner_bg": "#f1ebff",
        # 標題列是圖示的藍（v0.50.0，以前藍到紫的漸層跟每個 AI 網站都一樣）
        "info_bg": "#edf1ff", "grad": ("#1c3a9c", "#3459c9"), "on_grad": "#ffffff", "on_grad2": "#e4e8ff",
        "glass": "#ffffff", "glass_fg": "#3d57d6", "glass_hover": "#eef1ff",
        "band": "#3459c9", "deco": "plain", "clear": True,
        "wall": "#ffffff", "pill": "#eef0f6", "side": "#14213d", "side_fg": "#ffffff", "side_sub": "#c6d0ea", "side_line": "#33436a",
        "side_btn": "#2b3b63", "item": "#ffffff", "item_fg": "#14213d", "item_sub": "#414d6b",
    },
    "dark": {
        "bg": "#11141b", "surface": "#1a1f2b", "surface2": "#232a38", "border": "#2c3445",
        "text": "#e8ecf4", "sub": "#b3bbcc", "muted": "#8f9ab0", "accent": "#7b93ff", "accent2": "#94a8ff",
        "on_accent": "#0f1320", "good": "#49d18f", "good_bg": "#173326", "warn": "#f2b45a", "warn_bg": "#3a2b14",
        "bad": "#ff7a7a", "bad_bg": "#3a1c1f", "owner": "#b79bff", "owner_bg": "#2a2240",
        "info_bg": "#1f2742", "grad": ("#18224a", "#253a86"), "on_grad": "#ffffff", "on_grad2": "#d6dcff",
        # 標題列的按鈕和搜尋框也是深色底（v0.24.0，以前是亮白色，很刺眼）
        "glass": "#1a1f2b", "glass_fg": "#d6dcff", "glass_hover": "#2a3347",
        "field": "#1a1f2b", "field_fg": "#e8ecf4", "field_hint": "#8f9ab0",
        "band": "#253a86", "deco": "plain", "clear": True,
        "wall": "#11141b", "pill": "#232a38", "side": "#1a1f2b", "side_fg": "#e8ecf4", "side_sub": "#b3bbcc", "side_line": "#2f384a",
        "side_btn": "#2f394d", "item": "#252c3b", "item_fg": "#e8ecf4", "item_sub": "#b3bbcc", "cover_tone": ("#0b0d12", 0.16),
    },
    # 日系動漫：櫻花粉到天空藍，標題列有星星
    "anime": {
        "bg": "#fff5f9", "surface": "#ffffff", "surface2": "#fdedf4", "border": "#f5d3e3",
        "text": "#3a2232", "sub": "#694558", "muted": "#7e5e70", "accent": "#bc3a78", "accent2": "#bb2e70",
        "on_accent": "#ffffff", "good": "#13865a", "good_bg": "#e3f6ec", "warn": "#a65c00", "warn_bg": "#fff0dc",
        "bad": "#c9314a", "bad_bg": "#fde6ea", "owner": "#7448d8", "owner_bg": "#f1ebff",
        "info_bg": "#fff0f6", "grad": ("#e9579c", "#5b8def"), "on_grad": "#ffffff", "on_grad2": "#fff3f9",
        "glass": "#ffffff", "glass_fg": "#c23779", "glass_hover": "#fff0f6",
        "band": "#8fd3ff", "deco": "sparkle",
        "wall": "#fff5f9", "pill": "#fbe1ed", "side": "#5b2148", "side_fg": "#ffffff", "side_sub": "#f3cfe2", "side_line": "#7d3b67",
        "side_btn": "#7a3261", "item": "#ffffff", "item_fg": "#3a2232", "item_sub": "#694558",
    },
    # 韓系：奶茶米色、鼠尾草綠，簡單乾淨
    "korean": {
        "bg": "#f7f3ee", "surface": "#fffdf9", "surface2": "#f1ebe3", "border": "#e6ddd1",
        "text": "#2f2a25", "sub": "#5c544b", "muted": "#6d645a", "accent": "#5c704d", "accent2": "#4f6342",
        "on_accent": "#ffffff", "good": "#2f7a4f", "good_bg": "#e6f1e6", "warn": "#97560a", "warn_bg": "#fbefdc",
        "bad": "#b23a3a", "bad_bg": "#f9e5e2", "owner": "#6d4fb5", "owner_bg": "#efe9f8",
        "info_bg": "#eef2ea", "grad": ("#eadccd", "#d5e0cc"), "on_grad": "#2f2a25", "on_grad2": "#4a433b",
        "glass": "#fffdf9", "glass_fg": "#4f6342", "glass_hover": "#f1ebe3",
        "band": "#b5c7a8", "deco": "soft", "tile_tone": ("#7a6f5f", 0.38),
        "wall": "#f7f3ee", "pill": "#ebe4da", "side": "#3d4a37", "side_fg": "#fffdf9", "side_sub": "#d3dcc9", "side_line": "#59684f",
        "side_btn": "#52614a", "item": "#fffdf9", "item_fg": "#2f2a25", "item_sub": "#5c544b", "cover_tone": ("#8b7d6b", 0.24),
    },
}


THEME_ORDER = [("light", "清爽"), ("dark", "深色"), ("anime", "日系動漫"), ("korean", "韓系")]


BAND = 4                # 截圖下緣那條軟體顏色的線（下載時就是進度條）


GROUP_OTHER = "其他"


PINNED = "★"


def one_line(text, limit=60):
    """長的說明變成一句：去掉 markdown 符號、「HH:MM 追加：」這種前綴，到第一個句號、分號或換行為止。"""
    import re
    t = str(text or "").strip()
    t = re.sub(r"[*`#>]+", "", t)
    t = re.sub(r"^\s*[-・•]\s*", "", t)
    t = re.sub(r"^\d{1,2}:\d{2}\s*追加[：:]\s*", "", t)
    t = re.split(r"[。；;\n]", t, maxsplit=1)[0].strip(" ：:，,")
    return t[:limit] + ("…" if len(t) > limit else "")


def batch_note(results, total=None):
    """整批收完的一句話（通知用，v0.14.0）：「3 個都發佈了（12 分鐘）」「2 個發佈了；Magic Tool 沒有發佈：測試沒過；1 個沒收」。"""
    ok = [r for r in results if r["state"] == "ok"]
    fail = [r for r in results if r["state"] == "fail"]
    rest = [r for r in results if r["state"] in ("stop", "skip")]
    took = f"（{estimate.fmt_seconds(total)}）" if total and total >= 1 else ""
    if not fail and not rest:
        return f"{len(ok)} 個都發佈了{took}"
    parts = [f"{len(ok)} 個發佈了"] if ok else []
    parts += [f"{r['name']} 沒有發佈：{r.get('text') or '看卡片'}" for r in fail]
    if rest:
        parts.append(f"{len(rest)} 個沒收")
    return ("；".join(parts) + took)[:240]


def batch_note_app(results):
    """點總結通知要跳到哪張卡片：第一個沒發佈的，沒有就不跳。"""
    for r in results:
        if r["state"] == "fail":
            return r.get("app")
    return None


def next_time(hhmm, now=None):
    """"23:00" → 下一個 23:00 的時間戳（今天已經過了就是明天）。"""
    now = now or time.time()
    t = time.localtime(now)
    hh, mm = (int(x) for x in hhmm.split(":"))
    at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, hh, mm, 0, 0, 0, -1))
    if at <= now:
        t2 = time.localtime(at + 86400 + 3600)        # 跨過夏令時間也不會差一天
        at = time.mktime((t2.tm_year, t2.tm_mon, t2.tm_mday, hh, mm, 0, 0, 0, -1))
    return at


def parse_hhmm(text):
    """「12:00」「8:30」「1230」「12」「12：00」「12.00」→ "HH:MM"；看不懂 → None（v0.14.0，每天檢查的時間）。"""
    t = str(text or "").strip().replace("：", ":").replace(".", ":").replace(" ", "")
    m = re.fullmatch(r"(\d{1,2})(?::?(\d{2}))?", t)
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2) or 0)
    if hh > 23 or mm > 59:
        return None
    return f"{hh:02d}:{mm:02d}"


def _setup_autostart(win, hub, background=False):
    """長久在背景（v0.13.0，像 Tallomi）：Windows 第一次打開新版時就設好開機自動啟動（「⋯」可以關，只問這一次）；
    之後每次打開都確認登錄值指著現在的位置；開機那次記下時間（「⋯」看得到開機時有沒有真的開起來）。"""
    if getattr(hub, "demo_root", None):
        return
    from . import autostart
    try:
        if background:
            autostart.note_background_start(hub.data_dir)
        if not hub.ui_get("autostart_set", False) and sys.platform.startswith("win"):
            hub.ui_set("autostart_set", True)
            if not autostart.enabled():
                autostart.enable(delay=_autostart_delay(hub))
                win.root.after(3000, lambda: win.show_flash(
                    "已設定開機時在背景開好 Yeep Hub（右下角）；不要的話「⋯」→「開機時在背景開 Yeep Hub」", secs=12,
                    force=True))
        autostart.refresh_if_enabled(delay=_autostart_delay(hub))
    except OSError:
        pass


def _autostart_delay(hub):
    """開機後等幾秒再開（v0.14.0）：「⋯」→「開機後等一下再開」打勾＝90 秒（預設），不勾＝馬上。"""
    from . import autostart
    return autostart.DELAY_S if hub.ui_get("autostart_delay", True) else 0


def _disk_version(root=None):
    """這個程式資料夾裡 release.json 寫的版本（硬碟上的；正在跑的是 __version__）。讀不到 → None。"""
    import json as _json
    try:
        with open(os.path.join(root or ROOT, "release.json"), encoding="utf-8") as f:
            return str(_json.load(f).get("version") or "") or None
    except (OSError, ValueError, AttributeError):
        return None


def _spawn_background(hidden=True):
    """開一個新的 Yeep Hub（hidden＝藏在背景），不跳黑色視窗、不跟著這個結束。"""
    import subprocess as sp
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if sys.platform.startswith("win") and os.path.isfile(cand):
        exe = cand
    flags = 0x00000008 | 0x00000200 if sys.platform.startswith("win") else 0     # DETACHED_PROCESS | NEW_PROCESS_GROUP
    sp.Popen([exe, os.path.join(ROOT, "YeepHub.pyw")] + (["--background"] if hidden else []), cwd=ROOT, creationflags=flags,
             stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL, close_fds=True)


def _autostart_note(hub):
    """「⋯」那一行後面的小字：被工作管理員關掉了／上次開機時幾點開好。"""
    try:
        from . import autostart
        if not autostart.enabled():
            return ""
        if sys.platform.startswith("win") and not os.environ.get(autostart.ENV_DIR) and autostart.disabled_by_windows():
            return "（被工作管理員的「啟動應用程式」關掉了）"
        last = autostart.last_background_start(hub.data_dir)
        return f"（上次 {last[5:16]} 開好）" if last else ""
    except Exception:  # noqa: BLE001
        return ""


def _autostart_on():
    try:
        from . import autostart
        return autostart.enabled()
    except Exception:  # noqa: BLE001
        return False


def _waited(since, now=None):
    """待收的版本等了多久（「等了 2 天」）；不知道或不到一小時 → ""。"""
    if not since:
        return ""
    secs = (now or time.time()) - float(since)
    if secs < 3600:
        return ""
    if secs < 86400:
        return f"等了 {int(secs // 3600)} 小時"
    return f"等了 {int(secs // 86400)} 天"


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


def icon_of(app):
    """卡片和常用列用的圖示：自己換過的（media/ 裡的檔）優先，再來是 apps.json 的。"""
    own = app.get("icon_file")
    if own and os.path.isfile(own):
        return own
    return asset(app.get("icon"))


def _ago(ts, now=None):
    """多久以前：「剛剛」「5 分鐘前」「3 小時前」「昨天」「4 天前」。"""
    if not ts:
        return ""
    secs = max(0, (now or time.time()) - float(ts))
    if secs < 90:
        return "剛剛"
    if secs < 3600:
        return f"{int(secs // 60)} 分鐘前"
    if secs < 86400:
        return f"{int(secs // 3600)} 小時前"
    days = int(secs // 86400)
    return "昨天" if days == 1 else f"{days} 天前"


def _day(ts):
    """時間 → 「12/20（六）」。"""
    if not ts:
        return ""
    t = time.localtime(float(ts))
    return f"{t.tm_mon}/{t.tm_mday}（{'一二三四五六日'[t.tm_wday]}）"


def dot_state(v, status=None):
    """卡片的狀態點（v0.32.0）：fix（有待收但現在收不了、或這台比網站新卻沒發佈成功）／receive（可以收）／update（有新版）／
    ok（裝好了、是最新）／None（沒裝、只有網站：不畫）。雲端測試還在跑的待收不算要修。"""
    status = status or card_status(v)
    pend = v.get("pending") or {}
    if has_pending(v) and v.get("owner"):
        if v.get("can_receive") and not v.get("rules_only"):
            return "receive"
        if not v.get("can_receive") and pend.get("ci_state") != "running" and not v.get("receive_busy"):
            return "fix"
    if v.get("ahead") and not v.get("just_published"):
        return "fix"
    if status == "update":
        return "update"
    if status in ("missing", "website", "unknown"):
        return None
    return "ok"


def card_status(v):
    """卡片的狀態：update / skipped / paused / latest / missing / dev / website / unknown。"""
    pub = v.get("published") or {}
    if v.get("local") and not v["dev_folder"] and not (v.get("local_updates") and v["is_installed"]):
        return "local" if v["is_installed"] else "missing"
    if v["dev_folder"]:
        return "dev"
    if v["website_only"]:
        return "website"
    if not v["is_installed"]:
        return "missing"
    if v["update"]:
        if v["skipped"] == pub.get("version"):
            return "skipped"
        if v.get("paused_until"):
            return "paused"
        if v["hidden"]:
            return "latest"
        return "update"
    return "latest" if pub.get("version") else "unknown"


def has_pending(v):
    p = v.get("pending")
    return bool(p and p.get("version") and not p.get("same_as_main"))


def wants_receive(v):
    """等你收、而且有功能改變（v0.55.0）：上面那一列、數字、通知只算這種；只改規則的卡片上照樣能收。"""
    return has_pending(v) and not v.get("rules_only")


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
        self.big = tkfont.Font(root, family=fam, size=34, weight="bold")        # 小視窗最上面的大數字（v0.68.0）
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


    HD_WIDTHS = (480, 800, 960, 1280)

    def variants(self, path):
        """[(寬, 檔案)]：640 的那張＋旁邊有的高解析度版（<名字>-w480.png…，v0.8.0），小的在前。
        只認 PNG：960、1280 寬的是網站用的 WebP（v0.9.0），Tk 沒有 Pillow 讀不了，所以桌面版不會拿到。"""
        if not path:
            return []
        stem, ext = os.path.splitext(path)
        out = [(640, path)]
        for w in self.HD_WIDTHS:
            p = f"{stem}-w{w}{ext}"
            if os.path.isfile(p):
                out.append((w, p))
        return sorted(out)

    def best_size(self, path, max_w, max_h=None):
        """best() 會給多大的圖，不用讀檔（截圖都是 16:10：480×300、640×400、800×500）；要縮小（fit）的 → None。"""
        fits = [w for w, _p in self.variants(path) if w <= max_w and (not max_h or w * 400 // 640 <= max_h)]
        return (fits[-1], fits[-1] * 400 // 640) if fits else None

    def blank(self, w, h):
        """空白的圖（截圖還沒讀時先佔位，卡片高度不會跳），同樣大小只做一張。"""
        key = ("blank", w, h)
        if key not in self.small:
            self.small[key] = tk.PhotoImage(width=w, height=h)
        return self.small[key]

    COVER_MAX = 40

    def cover(self, path, w, h, bg):
        """剛好 w×h、從左上角裁的截圖（v0.50.0）：挑夠寬的那一張、原尺寸裁切，不縮放所以字不會糊，兩邊也不會留白。
        都不夠寬時用最大的那張置中，旁邊補底色。"""
        key = ("cover", path, w, h, bg)
        hit = self.small.get(key)
        if hit is not None:
            return hit
        have = self.variants(path)
        wide = [p for vw, p in have if vw >= w]
        src = self.load(wide[0] if wide else have[-1][1]) if have else None
        if src is None:
            return None
        old = [k for k in self.small if isinstance(k, tuple) and k[0] == "cover"]
        if len(old) >= self.COVER_MAX:                   # 一直改視窗大小：舊寬度的不用留
            for k in old[:self.COVER_MAX // 2]:
                del self.small[k]
        out = tk.PhotoImage(width=w, height=h)
        sw, sh = min(w, src.width()), min(h, src.height())
        if sw < w or sh < h:
            out.put(bg, to=(0, 0, w, h))
        out.tk.call(out, "copy", src, "-from", 0, 0, sw, sh, "-to", (w - sw) // 2, 0)
        self.small[key] = out
        return out

    def best(self, path, max_w, max_h=None):
        """挑放得進 max_w×max_h 的最大一張、原尺寸顯示（不用 tk 的 subsample：它只會跳著取點，字會糊）；
        全部都太大才退回 fit() 縮小。"""
        fits = [(w, p) for w, p in self.variants(path)
                if w <= max_w and (not max_h or w * 400 // 640 <= max_h)]
        if fits:
            img = self.load(fits[-1][1])
            if img is not None:
                return img
        return self.fit(path, max_w, max_h)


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


def _call(obj, name, *a, **kw):
    fn = getattr(obj, name, None)
    return fn(*a, **kw) if fn else None


def chip_colors(t, tone):
    """小標籤的（字, 底）顏色：卡片、列表、設定視窗都用同一套（v0.15.0）。"""
    return {"good": (t["good"], t["good_bg"]), "warn": (t["warn"], t["warn_bg"]),
            "bad": (t["bad"], t["bad_bg"]), "owner": (t["owner"], t["owner_bg"]),
            "info": (t["accent"], t["info_bg"])}.get(tone, (t["sub"], t["surface2"]))


def letter_icon(master, text, color, size, bg):
    """沒有圖示的軟體：名字第一個字＋它的顏色畫一個圓角方塊（v0.15.0）。"""
    c = tk.Canvas(master, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
    r = max(4, size // 4)
    pts = [r, 0, size - r, 0, size, 0, size, r, size, size - r, size, size, size - r, size, r, size,
           0, size, 0, size - r, 0, r, 0, 0]
    c.create_polygon(pts, smooth=True, fill=color, outline=color)
    lum = sum(int(color[i:i + 2], 16) * k for i, k in ((1, 0.299), (3, 0.587), (5, 0.114))) if len(color) == 7 else 0
    c.create_text(size / 2, size / 2, text=(str(text).strip()[:1] or "?").upper(),
                  fill="#1c2333" if lum > 170 else "#ffffff",
                  font=("TkDefaultFont", -max(10, int(size * 0.5)), "bold"))
    c.wrap = False
    c.letter = (str(text).strip()[:1] or "?").upper()
    return c


def letter_image(win, app, size):
    """沒有圖示的軟體：名字第一個字、它的顏色的圓角方塊，做成圖（可以再疊狀態點；v0.52.0）。"""
    p = painter(win)
    key = ("letter", app["id"], app["name"][:1], size, app.get("color"))
    img = p.cache.get(key)
    if img is None:
        color = app.get("color") or win.t["accent"]
        img = tk.PhotoImage(master=win.root, width=size, height=size)
        img.tk.call(img, "copy", p.rounded(size, size, size // 4, color, win.t["surface"]))
        k = int(size * 0.62)                         # 畫不了字（PhotoImage 不能寫字）：用星芒代替，名字在旁邊浮出來
        img.tk.call(img, "copy", p.icon("spark", k, paint.on_color(color)[1], color), "-to", (size - k) // 2, (size - k) // 2)
        p._keep(key, img)
    return img


def app_image(win, app, size, bg):
    """軟體的小圖示（size 是真的像素、bg 是後面的顏色）。沒有就是 None。
    首頁是封面牆、冰箱時是小小一張封面（v0.70.0）：清單、小視窗、指令面板和首頁是同一張圖，看顏色就認得；
    自己畫剛好那麼大，放大的螢幕也不會一格一格的（原本的圖示只能整數倍縮小）。自己換過圖示的照舊用自己的。"""
    if win.home != "wall" or app.get("own_icon"):
        return win.img.fit(icon_of(app), size)
    pic = win.card_picture(app["id"])
    if pic is not None:
        key = ("badge", id(pic), size, bg)
        if key not in win.img.small:
            win.img.small[key] = _picture_badge(win, pic, size, bg)
        return win.img.small[key]
    tone, tone_key = win._tone()
    cover, words, dark = covers.cover_for(app, win.t["accent"]), win.today_words(), covers.luminance(bg) < 0.18
    key = ("badge", cover.key, size, tone_key, dark, tuple(words.items()))
    if key not in win.img.small:
        rows = covers.badge(cover, size, words, tone, dark)
        win.img.small[key] = tk.PhotoImage(master=win.root, data=paint.alpha_png(size, size, rows), format="png")
    return win.img.small[key]


def _picture_badge(win, pic, size, bg):
    """使用者自己的圖片：切成方的，四個角照後面的顏色補圓。"""
    out = tk.PhotoImage(master=win.root, width=size, height=size)
    pic.paste(out, 0, size, size)
    r = max(3, int(size * 0.27))
    for which, x, y in (("nw", 0, 0), ("ne", size - r, 0), ("sw", 0, size - r), ("se", size - r, size - r)):
        out.tk.call(out, "copy", win.paint.corner_over(r, which, out, x, y, bg), "-to", x, y)
    return out


def app_badge(master, win, app, size=32):
    """標題、清單前面的軟體圖示（沒有圖示就是第一個字的色塊）。size 是 100% 的像素。"""
    bg = str(master.cget("bg"))
    icon = app_image(win, app, px(win, size), bg)
    if icon is None:
        return letter_icon(master, app["name"], app.get("color") or win.t["accent"], px(win, size), bg)
    w = tk.Label(master, image=icon, bg=bg, bd=0)
    w.image, w.wrap = icon, False
    return w


def parse_geometry(geo):
    """"640x480+100+80" → (w, h, x, y)；看不懂 → None。"""
    m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", str(geo or ""))
    return tuple(int(x) for x in m.groups()) if m else None


def fit_geometry(geo, screen_w, screen_h, min_w=380, min_h=260):
    """存下來的大小和位置放回現在的螢幕：太大就縮、跑到螢幕外就拉回來（換螢幕、拔掉外接螢幕時）。看不懂 → None。"""
    g = parse_geometry(geo)
    if not g:
        return None
    w, h, x, y = g
    w, h = max(min_w, min(w, screen_w)), max(min_h, min(h, screen_h - 40))
    x, y = max(0, min(x, screen_w - w)), max(0, min(y, screen_h - h - 40))
    return f"{w}x{h}+{x}+{y}"


def fit_window(geo, screen, min_w=560, min_h=420):
    """主視窗上次的大小和位置放回現在的螢幕（v0.73.0）。screen＝全部螢幕合起來的 (x, y, 寬, 高)：在第二個螢幕上的留在那裡；
    那個螢幕拔掉了、換了小的螢幕，就縮小、拉回看得到的地方。看不懂 → None。"""
    g = parse_geometry(geo)
    if not g or g[0] < 200 or g[1] < 200:
        return None
    (w, h, x, y), (sx, sy, sw, sh) = g, screen
    w, h = max(min_w, min(w, sw)), max(min_h, min(h, sh - 40))
    far = sx + sw - w
    if not sx - 8 <= x <= far + 8:                       # 差 8 格以內不動：Windows 的視窗外面有一圈看不到的邊，靠左貼齊時 x 是 -7
        x = max(sx, min(x, far))
    return f"{w}x{h}+{x}+{max(sy, min(y, sy + sh - h - 40))}"


class Tip:
    """灰掉的按鈕旁邊浮出來的一行原因。"""

    def __init__(self, root, t, f):
        self.root, self.t, self.f = root, t, f
        self.top = self.owner = self.job = self.wait = None
        self.text = ""

    def show(self, widget, text, secs=None, delay=0, above=False, at=None):
        """delay（毫秒）：滑鼠只是經過就不跳出來。above：放在上面，不蓋住下面要按的東西（v0.61.0）。at：螢幕上的 (x, y)（封面牆，v0.67.0）。"""
        self.hide()
        if delay:
            self.owner = widget
            try:
                self.wait = self.root.after(int(delay), lambda: self._show(widget, text, secs, above, at))
            except tk.TclError:
                self.wait = None
            return
        self._show(widget, text, secs, above, at)

    def _show(self, widget, text, secs, above, at=None):
        self.wait = None
        try:
            top = tk.Toplevel(self.root, bg=self.t["text"])
            top.wm_overrideredirect(True)
            Para(top, text=text, font=self.f.small, fg=self.t["surface"], bg=self.t["text"], padx=10, pady=6,
                 justify="left", wraplength=320).pack()
            x = widget.winfo_rootx()
            y = widget.winfo_rooty() + widget.winfo_height() + 4
            top.update_idletasks()
            if above and widget.winfo_rooty() - top.winfo_reqheight() - 4 >= 0:
                y = widget.winfo_rooty() - top.winfo_reqheight() - 4
            if at is not None:
                x, y = at
                y = min(y, self.root.winfo_screenheight() - top.winfo_reqheight() - 8)
            sw = self.root.winfo_screenwidth()
            x = max(4, min(x, sw - top.winfo_reqwidth() - 4))
            top.wm_geometry(f"+{x}+{y}")
            self.top, self.owner, self.text = top, widget, text
            if secs:
                self.job = self.root.after(int(secs * 1000), self.hide)
        except tk.TclError:
            self.top = None

    def hide(self, widget=None):
        if widget is not None and widget is not self.owner:
            return
        if self.wait is not None:
            try:
                self.root.after_cancel(self.wait)
            except tk.TclError:
                pass
            self.wait = None
        if self.job is not None:
            try:
                self.root.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.top is not None:
            try:
                self.top.destroy()
            except tk.TclError:
                pass
        self.top = self.owner = None


def painter(win):
    """這個視窗的畫圖工具（圖都記在裡面；換外觀、換螢幕縮放時 build() 會換一個新的）。"""
    p = getattr(win, "paint", None)
    if p is None:
        p = paint.Painter(getattr(win, "root", None))
        try:
            win.paint = p
        except AttributeError:
            pass
    return p


def px(win, n):
    """100% 的像素 → 現在螢幕縮放的像素（圓角、圖示、留白用）。"""
    fn = getattr(win, "ui_scale", None)
    return max(1, int(round(n * (fn() if fn else 1.0))))


_WIDTHS = {}               # 字型 → {字: 寬}。換外觀、換螢幕縮放（build）時清掉


def forget_widths():
    _WIDTHS.clear()


def _measurer(font):
    """量字寬（同一個字型的同一個字只問 Tk 一次；每問一次都要進出 Tcl，打開視窗時會問幾千次）。
    回傳的函式另外有 .line（一行多高）。font 不是 Font 物件 → None。"""
    if not isinstance(font, tkfont.Font):
        return None
    key = (id(getattr(font, "_tk", None)), str(font))
    hit = _WIDTHS.get(key)
    if hit is not None:
        return hit
    cache = {}

    def measure(text):
        w = cache.get(text)
        if w is None:
            w = font.measure(text)
            if len(cache) > 6000:
                cache.clear()
            if len(text) <= 60:
                cache[text] = w
        return w
    try:
        measure.line = font.metrics("linespace")
    except tk.TclError:
        return None
    _WIDTHS[key] = measure
    return measure


class Para(tk.Label):
    """會自己換行的文字（v0.50.0）：有 wraplength 時照中文的規則斷行（paint.break_text），不用 Tk 的（它只在空白斷）。
    用法跟 tk.Label 一樣；cget("text") 拿到的是原本的字（沒有插進去的換行）。"""

    def __init__(self, master=None, cnf=None, **kw):
        kw = dict(cnf or {}, **kw)
        self._raw, self._wrap_px, self._font_obj, self._shown_key = "", 0, None, None
        var = kw.get("textvariable")
        super().__init__(master, **{k: v for k, v in kw.items() if k not in ("text", "wraplength")})
        if var is None:
            self._font_obj = kw.get("font")
            self.configure(text=kw.get("text", ""), wraplength=kw.get("wraplength", 0))

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = dict(cnf, **kw)
        elif cnf is not None or not kw:
            return super().configure(cnf) if cnf is not None else super().configure()
        if "font" in kw:
            self._font_obj = kw["font"]
        if "text" in kw:
            self._raw = "" if kw["text"] is None else str(kw["text"])
        if "wraplength" in kw:
            try:
                self._wrap_px = int(float(kw["wraplength"]))
            except (TypeError, ValueError):
                self._wrap_px = 0
        if "text" in kw or "wraplength" in kw or "font" in kw:
            kw.pop("text", None)
            kw.pop("wraplength", None)
            m = _measurer(self._font_obj) if self._wrap_px > 0 and self._raw else None
            shown = paint.break_text(m, self._raw, self._wrap_px) if m else self._raw
            key = (shown, self._wrap_px)
            if key != self._shown_key:
                self._shown_key = key
                kw["text"] = shown
                kw["wraplength"] = self._wrap_px + 8 if self._wrap_px > 0 else 0       # 已經斷好了，留一點餘裕不要再斷一次
        return super().configure(**kw) if kw else None

    config = configure

    def cget(self, key):
        if key == "text":
            return self._raw or super().cget("text")
        if key == "wraplength":
            return self._wrap_px
        return super().cget(key)

    __getitem__ = cget


class ThinBar(tk.Label):
    """細細一條進度，兩頭圓的。"""

    def __init__(self, master, win, color, track, bg):
        super().__init__(master, bg=bg, bd=0, padx=0, pady=0, highlightthickness=0, anchor="w")
        self.win, self.color, self.track, self.under, self.pct, self.room = win, color, track, bg, 0, 0
        self.wrap = False
        self.bind("<Configure>", self._on_size)

    def _on_size(self, e):
        if e.width != self.room and e.width > 8:
            self.room = e.width
            self.draw()

    def set(self, pct):
        if round(pct) != round(self.pct):
            self.pct = pct
            self.draw()

    def draw(self):
        w, h = (self.room or px(self.win, 120)), px(self.win, 8)
        self.image = painter(self.win).rounded(w, h, h // 2, self.track, self.under, progress=(max(0.02, min(1.0, self.pct / 100)), self.color))
        self.configure(image=self.image)


class RoundFrame(tk.Frame):
    """圓角的框（v0.50.0）：四個角各貼一小張圖。外框、底色用 configure(highlightbackground=…, bg=…) 改，角會跟著換。
    outer：框外面的顏色（角落露出來的地方）；不給就用 master 的底色。"""

    def __init__(self, master, win, r=12, fill=None, border=None, outer=None, **kw):
        t = win.t
        self.win = win
        self._r = px(win, r)
        self._fill = fill or t["surface"]
        self._border = border
        out = outer or str(master.cget("bg")) or t["bg"]
        self._outer = out if out.startswith("#") and len(out) == 7 else t["bg"]
        super().__init__(master, bg=self._fill, highlightthickness=1 if border else 0,
                         highlightbackground=border or self._fill, highlightcolor=border or self._fill, bd=0, **kw)
        self._corners, self._outers = {}, {}
        for which, rx, ry in (("nw", 0, 0), ("ne", 1, 0), ("sw", 0, 1), ("se", 1, 1)):
            c = tk.Label(self, bd=0, highlightthickness=0, padx=0, pady=0)
            c.wrap = False
            c.corner = True
            c.place(relx=rx, rely=ry, anchor=which, bordermode="outside")
            self._corners[which] = c
        self.paint_corners()

    def corner_fill(self, which):
        return self._fill

    def paint_corners(self, only=None):
        p = painter(self.win)
        for which, c in self._corners.items():
            if only and which not in only:
                continue
            out = self._outers.get(which, self._outer)
            img = p.corner(self._r, which, self.corner_fill(which), out, self._border)
            if getattr(c, "image", None) is not img:
                tk.Label.configure(c, image=img, bg=out)
                c.image = img

    def lift_corners(self):
        """後來才放進來的東西會蓋住角：排好之後叫一次。"""
        for c in self._corners.values():
            c.lift()

    def set_outer(self, left, right=None):
        """框後面的顏色（標題列的漸層上，左右兩邊不一樣）。"""
        new = {"nw": left, "sw": left, "ne": right or left, "se": right or left}
        if new != self._outers:
            self._outers = new
            self.paint_corners()

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = dict(cnf, **kw)
            cnf = None
        out = super().configure(cnf, **kw)
        again = False
        if kw.get("highlightbackground") and getattr(self, "_corners", None) and self._border \
                and kw["highlightbackground"] != self._border:
            self._border = kw["highlightbackground"]
            again = True
        fill = kw.get("bg") or kw.get("background")
        if fill and getattr(self, "_corners", None) and fill != self._fill:
            self._fill = fill
            again = True
        if again:
            self.paint_corners()
        return out

    config = configure


class Pill(tk.Label):
    """小標籤（版本、狀態）：兩頭圓的，不能按（v0.50.0）。"""

    def __init__(self, master, win, text, fg, bg, font=None, padx=9, pady=2, outer=None):
        self._pill_text = str(text)
        f = font or win.f.chip
        m = _measurer(f)
        w, h = m(self._pill_text) + 2 * px(win, padx), m.line + 2 * px(win, pady)
        self._draw = lambda c: painter(win).rounded(w, h, h // 2, bg, c)
        out = outer or str(master.cget("bg")) or win.t["surface"]
        self.image = painter(win).rounded(w, h, h // 2, bg, out)
        super().__init__(master, text=self._pill_text, font=f, fg=fg, bg=out, image=self.image, compound="center",
                         bd=0, padx=0, pady=0, highlightthickness=0)
        self.wrap = False
        self.tone_bg = bg

    def set_outer(self, color):
        """後面的顏色變了（標題列的漸層上）。"""
        self.image = self._draw(color)
        self.configure(image=self.image, bg=color)


class Switch(tk.Label):
    """左右滑的開關（設定視窗用，v0.15.0）。點一下、空白鍵、Enter 都可以切。"""

    W, H = 42, 24

    def __init__(self, master, win, on=False, command=None, bg=None):
        self.win, self.on, self.command = win, bool(on), command
        self._under = bg or master.cget("bg")
        self._focus = False
        super().__init__(master, bg=self._under, bd=0, padx=0, pady=0, highlightthickness=0, cursor="hand2", takefocus=1)
        self.wrap = False
        self.bind("<ButtonRelease-1>", lambda e: self.toggle())
        self.bind("<space>", lambda e: self.toggle())
        self.bind("<Return>", lambda e: self.toggle())
        self.bind("<FocusIn>", lambda e: self._ring(True))
        self.bind("<FocusOut>", lambda e: self._ring(False))
        self.draw()

    def _ring(self, on):
        self._focus = on
        self.draw()

    def draw(self):
        t, win = self.win.t, self.win
        w, h = px(win, self.W), px(win, self.H)
        col = t["accent"] if self.on else paint.mix(t["border"], t["muted"], 0.45)
        p = painter(win)
        key = ("switch", w, h, self.on, col, self._under, self._focus)
        img = p.cache.get(key)
        if img is None:
            base = p.rounded(w, h, h // 2, col, self._under, border=t["text"] if self._focus else None)
            img = tk.PhotoImage(master=win.root, width=w, height=h)
            img.tk.call(img, "copy", base)
            pad = max(2, px(win, 3))
            d = h - 2 * pad
            knob = p.rounded(d, d, d // 2, "#ffffff", col)
            img.tk.call(img, "copy", knob, "-to", (w - d - pad) if self.on else pad, pad)
            p._keep(key, img)
        self.image = img
        tk.Label.configure(self, image=img)

    def set(self, on):
        self.on = bool(on)
        self.draw()

    def toggle(self):
        self.on = not self.on
        self.draw()
        if self.command:
            res = self.command(self.on)
            if res is not None and bool(res) != self.on:      # 沒設定成功：開關回到真正的狀態
                self.set(bool(res))
        return "break"


class Check(tk.Label):
    """勾選框、單選（v0.50.0）：取代系統原生的（Windows 上又小又跟外觀不合）。
    value=None 是勾選（variable 是 BooleanVar）；給 value 就是單選（variable 是 StringVar，選中＝值一樣）。"""

    def __init__(self, master, win, text="", variable=None, value=None, command=None, bg=None, font=None):
        self.win, self.var, self.value, self.command = win, variable, value, command
        self._under = bg or str(master.cget("bg"))
        self._off = self._hover = False
        super().__init__(master, text=("  " + text) if text else "", font=font or win.f.body, fg=win.t["text"], bg=self._under,
                         bd=0, padx=0, pady=px(win, 3), highlightthickness=0, compound="left", cursor="hand2", takefocus=1)
        self.wrap = False
        for ev in ("<ButtonRelease-1>", "<space>", "<Return>"):
            self.bind(ev, self._click)
        self.bind("<Enter>", lambda e: self._hot(True))
        self.bind("<Leave>", lambda e: self._hot(False))
        self.bind("<FocusIn>", lambda e: self._hot(True))
        self.bind("<FocusOut>", lambda e: self._hot(False))
        self._trace = variable.trace_add("write", lambda *a: self.draw())
        self.bind("<Destroy>", self._gone)
        self.draw()

    def _gone(self, _e=None):
        if self._trace is not None:
            try:
                self.var.trace_remove("write", self._trace)
            except (tk.TclError, ValueError):
                pass
            self._trace = None

    def _hot(self, on):
        self._hover = on
        self.draw()

    @property
    def on(self):
        v = self.var.get()
        return bool(v) if self.value is None else v == self.value

    def draw(self):
        t, win = self.win.t, self.win
        try:
            on = self.on
            size = px(win, 20)
            col = t["muted"] if self._off else t["accent"]
            r = px(win, 6) if self.value is None else size // 2
            line = col if on else paint.mix(t["border"], t["accent"] if self._hover and not self._off else t["muted"], 0.6)
            icon = None
            if on and self.value is None:
                k = int(size * 0.72)
                icon = ("check", t["on_accent"], k, (size - k) // 2)
            fill = col if on else (paint.mix(t["surface"], t["muted"], 0.18) if self._off else t["surface"])
            img = painter(win).rounded(size, size, r, fill, self._under, border=line, icon=icon)
            if on and self.value is not None:                    # 單選：中間一個點
                key = ("radio", size, col, self._under)
                hit = painter(win).cache.get(key)
                if hit is None:
                    hit = tk.PhotoImage(master=win.root, width=size, height=size)
                    hit.tk.call(hit, "copy", img)
                    d = max(4, int(size * 0.42))
                    d += (size - d) % 2
                    hit.tk.call(hit, "copy", painter(win).rounded(d, d, d // 2, t["on_accent"], col), "-to",
                                (size - d) // 2, (size - d) // 2)
                    painter(win)._keep(key, hit)
                img = hit
            self.image = img
            tk.Label.configure(self, image=img, fg=t["muted"] if self._off else t["text"],
                               cursor="arrow" if self._off else "hand2")
        except tk.TclError:
            pass

    def configure(self, cnf=None, **kw):
        if "state" in kw:
            self._off = kw.pop("state") == "disabled"
            self.draw()
        return super().configure(cnf, **kw) if (kw or cnf) else None

    def cget(self, key):
        if key == "state":
            return "disabled" if self._off else "normal"
        return super().cget(key)

    def invoke(self):
        self._click()

    def _click(self, _e=None):
        if self._off:
            return "break"
        self.var.set((not self.var.get()) if self.value is None else self.value)
        if self.command:
            self.command()
        return "break"


def center_on(win, top, size=None):
    """小視窗開在主視窗中間（v0.50.0；以前由 Windows 決定，常常在螢幕另一角）。size："600x640"（100% 的大小，會乘上縮放）。
    主視窗藏著的時候放螢幕中間。回傳用的位置字串。"""
    root = win.root
    try:
        k = win.ui_scale()
        if size:
            w, h = (int(int(n) * k) for n in size.split("x"))
        else:
            top.update_idletasks()
            w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = min(w, sw - 40), min(h, sh - 90)
        if root.winfo_viewable():
            x = root.winfo_rootx() + (root.winfo_width() - w) // 2
            y = root.winfo_rooty() + max(20, (root.winfo_height() - h) // 3)
        else:
            x, y = (sw - w) // 2, (sh - h) // 3
        if x > -sw and root.winfo_rootx() < sw:                # 主視窗在主螢幕上：不要跑出去；在別的螢幕就跟著它
            x, y = max(0, min(x, sw - w)) if root.winfo_rootx() >= 0 else x, max(0, min(y, sh - h - 50))
        geo = f"{w}x{h}+{x}+{y}" if size else f"+{x}+{y}"
        top.geometry(geo)
        return geo
    except (tk.TclError, ValueError, AttributeError):
        return None


class Btn(tk.Label):
    """按鈕（v0.50.0 重畫）：圓角、上緣亮一點、底下有一條深色邊（看得出可以按），滑過去變亮、按下去變暗。
    可以用 Tab 移過來按 Enter／空白鍵；state()／instate() 和 ttk 的按鈕一樣用。

    kind：primary（實心，color 可以給軟體自己的顏色）、owner（實心紫）、soft（淡底色字，第二重要）、secondary（白底外框）、
    ghost（沒有框）、danger、chip／chip_on（篩選用的小膠囊）、glass（標題列上半透明的）、
    flat（封面牆的標題列：淡底的膠囊）、solid（平的實心：封面牆右邊那幾格最重要的那一顆）、side／side_line（深色那一塊上的，v0.67.0）。
    文字開頭是 ⟳ ⇩ ⋯ 這些符號時畫成自己的圖示（paint.GLYPHS），cget("text") 還是原本的字。"""

    def __init__(self, master, win, text, command=None, kind="secondary", font=None, color=None, under=None, tip="", **kw):
        self.win, self.kind, self.command, self.color = win, kind, command, color
        self._disabled = self._hover = self._down = self._ring = False
        self.reason = ""            # 不能按的原因：滑鼠移上來、點一下時浮出來（v0.15.0）
        self.tip = tip              # 只有圖示的按鈕：滑鼠停著時說它是什麼
        self._bar = None            # 按鈕自己顯示進度（v0.15.0）：0～1；None＝沒有
        self._plain_text = None
        self.fg_override = None
        self._under = under
        self._img_key = None
        self.min_w = 0              # 至少這麼寬（v0.61.0）：字會變長的按鈕先留好位置，變的時候旁邊的不用換行
        self._text = str(text)
        chip = kind.startswith("chip")
        self._font = font or (win.f.bold if kind in ("primary", "glass", "owner", "soft", "flat", "side", "solid") else
                              win.f.chip if chip else win.f.body)
        self._pad = (px(win, 12), px(win, 4)) if chip else (px(win, 10), px(win, 5)) if kind == "ghost" else \
            (px(win, 16), px(win, 10)) if kind == "flat" else (px(win, 16), px(win, 8)) if kind == "solid" else (px(win, 15), px(win, 6))
        super().__init__(master, font=self._font, cursor="hand2", padx=0, pady=0, bd=0, highlightthickness=0,
                         compound="center", takefocus=1, **kw)
        self.wrap = False
        self._paint(False)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Return>", self._click)
        self.bind("<space>", self._click)
        self.bind("<FocusIn>", lambda e: self.ring(True))
        self.bind("<FocusOut>", lambda e: self.ring(False))

    # ---- 像 tk.Label 一樣用 ----
    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = dict(cnf, **kw)
        elif cnf is not None or not kw:
            return super().configure(cnf) if cnf is not None else super().configure()
        dirty = False
        if "text" in kw:
            text = str(kw.pop("text"))
            dirty = text != self._text
            self._text = text
        if "font" in kw:
            self._font, dirty = kw["font"], True
        if "padx" in kw or "pady" in kw:
            self._pad, dirty = (int(kw.pop("padx", self._pad[0])), int(kw.pop("pady", self._pad[1]))), True
        for k in ("fg", "foreground"):
            if k in kw:
                self.fg_override, dirty = kw.pop(k), True
        if kw:
            super().configure(**kw)
        if dirty:
            self._paint(self._hover)
        return None

    config = configure

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "image":               # 底圖不是內容：排版檢查照「有字的按鈕」量有沒有被切掉
            return ""
        if key in ("padx", "pady"):
            return self._pad[key == "pady"]
        return super().cget(key)

    __getitem__ = cget

    # ---- 滑鼠、鍵盤 ----
    def _enter(self, _e=None):
        self._paint(True)
        if self._disabled and self.reason:
            _call(self.win, "show_tip", self, self.reason)
        elif self.tip:
            _call(self.win, "show_tip", self, self.tip)

    def _leave(self, _e=None):
        self._down = False
        self._paint(False)
        _call(self.win, "hide_tip", self)

    def _press(self, _e=None):
        if not self._disabled:
            self._down = True
            self._paint(self._hover)

    def _release(self, e=None):
        self._down = False
        inside = e is None or (0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height())
        try:
            self._paint(self._hover)
        except tk.TclError:
            return "break"
        return self._click(e) if inside else "break"          # 按住之後移開再放：不算（跟一般按鈕一樣）

    def ring(self, on):
        """鍵盤焦點（Tab 移過來）：外框換成明顯的顏色，按鈕大小不變（v0.15.0）。滑鼠點的不畫。"""
        self._ring = bool(on)
        try:
            self._paint(self._hover)
        except tk.TclError:
            pass

    def ring_color(self):
        """焦點框的顏色：實心按鈕上用字的顏色（和底色差最多），其他用主題色。"""
        t = self.win.t
        if self.kind == "glass":
            return "#ffffff" if t.get("clear") else t["glass_fg"]
        if self.kind in ("primary", "owner", "chip_on", "solid"):
            return t["text"]
        if self.kind in ("side", "side_line"):
            return t["side_fg"]
        return t["accent"]

    def set_progress(self, pct=None, text=None):
        """按鈕自己變成進度條（v0.15.0）：從左邊填滿、字換成進度；pct=None 變回原樣。"""
        try:
            if pct is None:
                self._bar = None
                if self._plain_text is not None:
                    self._text, self._plain_text = self._plain_text, None
                self._paint(self._hover)
                return
            if self._plain_text is None:
                self._plain_text = self._text
            if text:
                self._text = text
            self.progress_pct = max(0.0, min(100.0, float(pct)))
            self._bar = max(0.02, self.progress_pct / 100)
            self._paint(self._hover)
        except tk.TclError:
            pass

    # ---- 畫 ----
    def under(self):
        """按鈕後面的顏色（圓角外面露出來的）。"""
        c = self._under or str(self.master.cget("bg"))
        return c if len(c) == 7 and c.startswith("#") else self.win.t["bg"]

    def set_under(self, color):
        """標題列的漸層上：每顆按鈕後面的顏色不一樣，由標題列告訴它。"""
        if color != self._under:
            self._under = color
            self._paint(self._hover)

    def solid(self):
        """實心按鈕的顏色（保證白字看得清楚）。"""
        t = self.win.t
        if self.kind == "owner":
            return paint.readable(t["owner"])
        if self.kind == "primary" and self.color:
            return paint.on_color(self.color)[0]
        return t["accent"]

    def plain(self):
        """首頁是封面牆時全部的按鈕都是平的：沒有外框、漸層、厚度，只有底色（v0.67.0）。小視窗裡的也一樣。"""
        return getattr(self.win, "home", "") == "wall"

    def look(self, hover, down):
        """→ (底色, 字, 外框, 上緣, 底邊)。外框 None＝沒有框。"""
        fill, fg, border, top, edge = self._look(hover, down)
        if not self.plain() or self.kind in ("side_line", "glass"):
            return fill, fg, border, top, edge
        if self.kind in ("secondary", "chip") and not self._disabled:
            t = self.win.t
            fill = paint.mix(self.under(), t["text"], 0.18 if down else 0.12 if hover else 0.065)
        return fill, fg, None, None, None

    def _look(self, hover, down):
        t, m, under = self.win.t, paint.mix, self.under()
        k = self.kind
        if self._disabled:
            return m(under, t["muted"], 0.10), m(t["muted"], under, 0.15), None, None, None
        if k in ("primary", "owner", "chip_on"):
            c = self.solid()
            fg = "#ffffff" if k == "owner" else paint.on_color(self.color)[1] if (k == "primary" and self.color) \
                else t["on_accent"]
            if down:
                return m(c, "#000000", 0.18), fg, m(c, "#000000", 0.30), None, None
            top = m(c, "#ffffff", 0.24 if hover else 0.13)
            fill = m(c, "#ffffff", 0.08) if hover else c
            if fg != "#ffffff":                         # 深色外觀的主題色是亮的、字是深的
                top, fill = m(c, "#ffffff", 0.35 if hover else 0.2), m(c, "#ffffff", 0.12) if hover else c
            if k == "chip_on":
                return fill, fg, None, None, None
            return fill, fg, m(c, "#000000", 0.10), top, m(c, "#000000", 0.34)
        if k == "soft":
            c = self.color or t["accent"]
            a = 0.30 if down else 0.22 if hover else 0.13
            fg = paint.readable(c, under, 4.5) if not self.fg_override else self.fg_override
            return m(under, c, a), fg, m(under, c, 0.30), None, m(under, c, 0.42)
        if k == "danger":
            return m(t["bad_bg"], t["bad"], 0.16 if hover else 0), t["bad"], m(t["bad_bg"], t["bad"], 0.35), None, None
        if k == "ghost":
            return m(under, t["accent"], 0.20 if down else 0.11 if hover else 0.0), t["accent"], None, None, None
        if k == "solid":
            c = self.solid()
            return m(c, "#000000", 0.16) if down else m(c, "#ffffff", 0.10) if hover else c, t["on_accent"], None, None, None
        if k == "flat" and self.color:                      # 標題列上要人注意的那一顆（窄的視窗：「2 個更新」）
            c, fg = paint.on_color(self.color)
            return m(c, "#000000", 0.16) if down else m(c, "#ffffff", 0.10) if hover else c, fg, None, None, None
        if k == "flat":
            return m(t["pill"], t["text"], 0.16 if down else 0.07 if hover else 0), t["text"], None, None, None
        if k == "side":
            return m(t["side_btn"], t["side_fg"], 0.20 if down else 0.10 if hover else 0), t["side_fg"], None, None, None
        if k == "side_line":
            return m(under, t["side_fg"], 0.14 if down else 0.07 if hover else 0), t["side_fg"], m(t["side_line"], t["side_fg"], 0.35), None, None
        if k == "chip":
            return m(t["surface"], t["accent"], 0.18 if down else 0.09 if hover else 0), t["sub"], \
                m(t["border"], t["accent"], 0.45 if hover else 0), None, None
        if k == "glass":
            if t.get("clear"):                          # 清爽、深色：半透明的玻璃
                a = 0.05 if down else 0.24 if hover else 0.12
                return m(under, "#ffffff", a), "#ffffff", m(under, "#ffffff", a + 0.14), None, None
            a = 0.80 if down else 1.0 if hover else 0.92  # 動漫、韓系：霧面白
            return m(under, "#ffffff", a), t["glass_fg"], None, None, m(under, t["glass_fg"], 0.22)
        edge = m(t["border"], t["text"], 0.14)
        if down:
            return m(t["surface"], t["text"], 0.09), t["text"], edge, None, None
        return m(t["surface"], t["accent"], 0.07 if hover else 0), t["text"], \
            m(t["border"], t["accent"], 0.5 if hover else 0), None, m(edge, t["accent"], 0.5 if hover else 0)

    def _paint(self, hover):
        self._hover = bool(hover)
        fill, fg, border, top, edge = self.look(self._hover, self._down)
        if self.fg_override and not self._disabled:
            fg = self.fg_override
        glyph, words = paint.split_glyph(self._text)
        f, (pad_x, pad_y) = self._font, self._pad
        try:
            m = _measurer(f)
            line = m.line
            lines = words.split("\n")
            text_w = max(m(x) for x in lines) if words else 0
            size = max(10, int(line * 0.74)) if glyph else 0
            size -= size % 2
            gap = max(4, line // 4) if glyph and words else 0
            pre = 0
            if glyph and words:                       # 字是置中畫的：前面補空白，讓出圖示的位置
                sp = max(1, m(" "))
                pre = -(-(size + gap) // sp)
                text_w += pre * sp
        except (AttributeError, tk.TclError):
            return
        w = (text_w if words else size) + 2 * pad_x
        if self.min_w > w:          # 圖示和字照樣一起置中
            w = int(self.min_w)
        h = line * len(lines) + 2 * pad_y
        chip = self.kind.startswith("chip")
        r = h // 2 if self.kind == "flat" or chip and self.plain() else min(h // 2, px(self.win, 16)) if chip else \
            px(self.win, 11) if self.plain() or self.kind in ("solid", "side", "side_line") else px(self.win, 9)
        if self._ring:
            border = self.ring_color()
            edge = border
        under = self.under()
        prog = (round(self._bar, 2), paint.mix(fill, paint.readable(fg, fill, 3) if self._disabled else fg, 0.28)) \
            if self._bar is not None else None
        icon = (glyph, fg, size, (w - (text_w if words else size)) // 2) if glyph else None      # 按鈕拉寬時圖示跟著字，不留在最左邊
        img = painter(self.win).rounded(w, h, r, fill, under, border=border, top=top, edge=edge, progress=prog, icon=icon)
        shown = " " * pre + words if glyph else words
        key = (str(img), shown, fg, under, self._disabled)
        if key == self._img_key:
            return
        self._img_key, self._img = key, img
        tk.Label.configure(self, image=img, text=shown, fg=fg, bg=under, activebackground=under,
                           cursor="arrow" if self._disabled else "hand2")

    def _click(self, _e=None):
        if self._disabled:
            if self.reason:                    # 手指點一下也看得到為什麼不能按
                _call(self.win, "show_tip", self, self.reason, secs=4)
        elif self.command:
            _call(self.win, "hide_tip")
            self.command()
        return "break"

    def off(self, reason=""):
        """灰掉，順便記原因。"""
        self.reason = reason or ""
        self.state(["disabled"])
        return self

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

    def __init__(self, master, bg, hgap=6, vgap=6, middle=False, share=False):
        super().__init__(master, bg=bg, height=1)
        self.items, self.hgap, self.vgap = [], hgap, vgap
        self.share = share              # 一樣大的一格一格：要換行時每一排差不多多，最後一排不會只剩一個（v0.76.0）
        self.middle = middle            # 同一排高矮不一樣的對齊中間（封面牆右邊：實心的按鈕旁邊接一顆沒有框的，v0.67.0）
        self._last_w = 0
        self._job = None
        self.bind("<Configure>", self._on_conf)

    def add(self, w):
        self.items.append(w)
        self.queue_reflow()
        return w

    def queue_reflow(self):
        """等裡面的東西算好自己要多寬再排（改了字之後馬上量還是舊的）。"""
        if self._job is None:
            self._job = self.after_idle(self._idle)

    def _idle(self):
        self._job = None
        self.reflow()

    def _forget_job(self):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def destroy(self):
        self._forget_job()
        super().destroy()

    def clear(self):
        for w in self.items:
            w.destroy()
        self.items = []

    def _on_conf(self, e):
        if e.width != self._last_w:
            self._last_w = e.width
            self.reflow()

    def reflow(self, guess=0):
        """guess：還沒排版、量不到寬度時用的。"""
        self._forget_job()                 # 現在就排：排隊等著的那次不用了（v0.70.0；以前視窗關掉以後它還會跑，印一行錯誤）
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        width = self.winfo_width()
        if width <= 1:
            width = max(1, guess, self.master.winfo_width() - 2 * PAD)
        x = y = row_h = 0
        tall = max([w.winfo_reqheight() for w in self.items if w.winfo_exists()] or [0]) if self.middle else 0
        if self.share and self.items:
            n, each = len(self.items), max(w.winfo_reqwidth() for w in self.items) + self.hgap
            fits = max(1, (width + self.hgap) // each)
            width = -(-n // -(-n // fits)) * each - self.hgap        # 要幾排 → 一排放幾個
        for w in self.items:
            if not w.winfo_exists():
                continue
            ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + ww > width:
                x, y, row_h = 0, y + row_h + self.vgap, 0
            at = (x, y + max(0, tall - wh) // 2)
            if getattr(w, "_flow_at", None) != at:      # 沒動的不要再放一次（v0.62.0）
                w._flow_at = at
                w.place(in_=self, x=at[0], y=at[1])
            x += ww + self.hgap
            row_h = max(row_h, wh, tall)
        h = max(1, y + row_h)
        if int(self.cget("height")) != h:
            self.configure(height=h)


def tall_bg(widget, color):
    """會長得很高的容器（捲動區裡面、分組）用的底色（v0.18.0）。
    Linux（X11）的 Tk 畫 Frame 的底色時先開一張跟 Frame 一樣大的 pixmap，X 規定最大 32767：
    軟體很多、150%、一欄時捲動區超過這個高度，整個程式就被 X 的 BadAlloc 關掉。X11 上改成不畫底色（看到的是後面同顏色的捲動區），
    Windows、Mac 照舊畫（它們沒有這個限制，不畫底色反而可能留下殘影）。"""
    try:
        if widget.tk.call("tk", "windowingsystem") == "x11":
            return ""
    except tk.TclError:
        pass
    return color


def mouse_down():
    """滑鼠左鍵現在按著嗎（Windows 才知道；其他系統回傳 False，只靠時間判斷）。拖曳視窗邊框時 Tk 收不到滑鼠事件，要問系統。"""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
    except Exception:  # noqa: BLE001
        return False


def plain_progress(line, step=None):
    """收更新程式印的一行 → 給人看的字（v0.66.0）：中文的照寫；一串點點、英文警告、檔案路徑（例如 ResourceWarning）換成現在在做什麼。"""
    line = line.strip()
    if re.search("[\u4e00-\u9fff]", line) and not re.search(r"Warning\b|Traceback|\.py[:\"]", line):
        return line
    pct = re.search(r"\[\s*(\d{1,3})%\]\s*$", line)
    where = f"第 {step[0]}／{step[1]} 步，" if step else ""
    return where + ("測試" + (f"跑到 {pct.group(1)}%" if pct else "中"))


def hide_from_capture(top):
    """這個小視窗不要出現在截圖、螢幕錄影、遠端畫面裡（Windows 10 2004 起；其他系統沒有作用）。給顯示救援密語的視窗用（v0.65.0）。"""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32")
        user32.GetAncestor.restype = wintypes.HWND
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        top.update_idletasks()
        return bool(user32.SetWindowDisplayAffinity(user32.GetAncestor(top.winfo_id(), 2), 0x11))        # GA_ROOT、WDA_EXCLUDEFROMCAPTURE
    except Exception:  # noqa: BLE001 — 藏不了就算了，畫面上已經寫「不要截圖」
        return False


def drop_timers(root, everything=False):
    """元件拆掉以後，它排的計時還留在 Tk 裡：一起取消（v0.87.0）。everything：視窗要關了，全部取消。
    為什麼：tkinter 用記憶體位址幫函式取名字，拆掉的那個名字很快會被新的按鈕用到，留著的計時（或之後去取消它）就動到別人的。
    這裡只取消「時間到要叫誰」，不刪那個名字：名字是誰的由誰刪。"""
    call, split = root.tk.call, root.tk.splitlist
    for job in split(call("after", "info")):
        try:
            name = split(split(call("after", "info", job))[0])[0]
            if everything or not split(call("info", "commands", name)):
                call("after", "cancel", job)
        except (tk.TclError, IndexError):
            pass


def remove(w):
    """拆掉一個元件（主視窗也可以）和裡面全部的。裡面有哪一個拆不掉也照樣拿掉（v0.87.0）：
    停在一半的話，換外觀會剩下半個舊畫面；結束的時候視窗關不掉、程式也不會結束。"""
    try:
        w.destroy()
        return
    except tk.TclError:
        pass
    try:
        w.tk.call("destroy", w._w)
    except tk.TclError:
        pass
    if w.master is not None:
        w.master.children.pop(w._name, None)
    elif getattr(tk, "_default_root", None) is w:
        tk._default_root = None


def empty_top(top):
    """把一個小視窗清成空的、留著接著用（v0.89.0）：裡面的東西、綁定、排著的計時都拿掉。視窗本身不動：不會消失再出現。"""
    for w in top.winfo_children():
        remove(w)
    for seq in top.bind():
        top.unbind(seq)
    for name in top._tclCommands or ():
        try:
            top.tk.deletecommand(name)
        except tk.TclError:
            pass
    top._tclCommands = []
    drop_timers(top._root())


def unmapped(w):
    """裡面沒有收起來、但還沒真的出現的有幾個（Windows 上是一層一層出現的）。"""
    return sum(unmapped(c) if c.winfo_ismapped() else 1 for c in w.winfo_children() if c.winfo_manager() in ("grid", "pack", "place"))


class Settled:
    """「看得到的都出現了沒」（stillpaint 的 ready）：count() 還少幾個。
    視窗太矮、被擠到沒有位置的永遠不會出現：一直少同樣幾個（連看 STILL 次都一樣）就不等了（v0.89.0）。"""
    STILL = 4

    def __init__(self, count):
        self.count, self.last, self.same = count, None, 0

    def __call__(self):
        n = self.count()
        self.same = self.same + 1 if n == self.last else 0
        self.last = n
        return not n or self.same >= self.STILL


def scroll_with(canvas, inner):
    """捲動的範圍跟著裡面的內容（inner）有多高。
    捲到很下面時內容忽然變短（都收完了、搜尋找不到、視窗放大變成好幾欄），整塊就跑到看得到的範圍上面：Tk 會把它藏起來，
    也不說「大小變了」，範圍一直是舊的 → 整塊空白，捲也捲不回來（v0.89.0；以前就有）。所以被藏起來時也重算一次，Tk 會自己捲回看得到的地方。"""
    def fit(_e=None):
        try:
            canvas.configure(scrollregion=canvas.bbox("all"))
        except tk.TclError:                      # 已經拆掉了
            pass
    inner.bind("<Configure>", fit)
    inner.bind("<Unmap>", lambda _e: canvas._root().after_idle(fit))


def _wheel_to(frame):
    """滾輪歸哪一塊捲動區：整個視窗只綁一次，之後只記「現在是哪一塊」（v0.87.0）。
    以前每次換外觀都再綁一次；tkinter 不會把舊的丟掉，舊的那一整塊（右邊每張卡片和它們的圖）就一直留在記憶體裡。"""
    root = frame._root()
    now = getattr(root, "_yeep_wheel", None)
    if now is not None:
        now[0] = weakref.ref(frame)
        return
    now = root._yeep_wheel = [weakref.ref(frame)]

    def to(do):
        def run(e):
            f = now[0]()
            if f is not None and f._mine(e):
                do(f, e)
        return run
    root.bind_all("<MouseWheel>", to(lambda f, e: f._on_wheel(e)))
    root.bind_all("<Button-4>", to(lambda f, e: f._turn(-3, e)))
    root.bind_all("<Button-5>", to(lambda f, e: f._turn(3, e)))


class ScrollEdge:
    """會捲的那一塊：上面、下面還有東西被切掉的那一邊，貼一條 1 像素的細線（v0.94.0）；捲到底就不見。
    切掉一半的格子才不會看起來像壞掉，沒看到捲軸的人也知道下面還有。放在捲動區上面，不佔位置、不會讓裡面重排。"""

    def __init__(self, canvas, color):
        self.lines = [tk.Frame(canvas.master, bg=color, height=1, bd=0, highlightthickness=0) for _ in range(2)]
        self.canvas, self.on = canvas, [False, False]

    def show(self, a, b):
        """a、b：yscrollcommand 給的，現在看到從哪裡到哪裡（0～1）。"""
        for i, on in enumerate((float(a) > 0.0005, float(b) < 0.9995)):
            if on == self.on[i]:
                continue
            self.on[i] = on
            if on:
                self.lines[i].place(in_=self.canvas, x=0, rely=float(i), y=-i, relwidth=1.0, height=1)
            else:
                self.lines[i].place_forget()


class ScrollFrame(tk.Frame):
    """直的放不下就能捲動（滑鼠滾輪也可以）。bg、style：封面牆右邊那一塊是深色的（v0.67.0）；thin：放得下就不畫捲軸（位置照留，不會跳）。"""

    def __init__(self, master, win, bg=None, style="Hub.Vertical.TScrollbar", thin=0, line=None):
        bg = bg or win.t["bg"]
        super().__init__(master, bg=bg)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, bg=bg)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style=style)
        self.thin, self._bar_on = thin, True
        self.other = None               # 主視窗裡還有另一塊會捲的（封面牆）：other(滑鼠下面的元件) → 那一塊的 canvas 或 None
        self.inner = tk.Frame(self.canvas, bg=tall_bg(self.canvas, bg))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.edge = ScrollEdge(self.canvas, line or win.t["border"])
        self.on_view = None             # 捲動、內容變了都叫一次（v0.26.0：截圖捲進畫面才讀）
        self.canvas.configure(yscrollcommand=self._yset)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.bar.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, minsize=thin)
        self.rowconfigure(0, weight=1)
        scroll_with(self.canvas, self.inner)
        self.on_width = None            # 寬度變了：有的話交給它決定什麼時候 fit_width（v0.48.0：拖曳中先不動）
        self.canvas.bind("<Configure>", self._on_width)
        # 整個視窗只有這一塊會捲：滑鼠在哪裡滾都捲它（游標在卡片上也可以）
        # 只有游標在主視窗裡才捲（v0.23.1，使用者 2026-12-17 影片：在「上次收更新的紀錄」小視窗裡滾，後面的主視窗也一起動）
        _wheel_to(self)

    def _on_width(self, _e=None):
        if self.on_width is not None:
            self.on_width()
        else:
            self.fit_width()

    def fit_width(self):
        """裡面的內容跟捲動區一樣寬（裡面每個元件都會跟著重排，是改大小時最貴的一步）。"""
        self.canvas.itemconfigure(self._win, width=self.canvas.winfo_width())

    def _yset(self, a, b):
        self.bar.set(a, b)
        self.edge.show(a, b)
        if self.thin:
            on = not (float(a) <= 0.0 and float(b) >= 1.0)
            if on != self._bar_on:
                self._bar_on = on
                self.bar.grid() if on else self.bar.grid_remove()
        if self.on_view is not None:
            self.on_view()

    def _mine(self, e):
        """滾輪事件是不是發生在主視窗裡（小視窗、選單、浮出的說明自己處理，不要連主視窗一起捲）。"""
        w = e.widget
        try:
            if isinstance(w, str):
                w = self.canvas.nametowidget(w)
            return w.winfo_toplevel() is self.canvas.winfo_toplevel()
        except (KeyError, tk.TclError, AttributeError):
            return False

    def _turn(self, n, e):
        """滾輪：滑鼠在哪一塊上面就捲哪一塊（封面牆左右兩塊各捲各的）。"""
        other = self.other(e.widget) if self.other is not None else None
        self._scroll(n) if other is None else self._scroll(n, other)

    def _scroll(self, n, canvas=None):
        c = canvas or self.canvas
        try:
            if c.yview() != (0.0, 1.0):
                c.yview_scroll(n, "units")
        except tk.TclError:
            pass

    def _on_wheel(self, e):
        step = -1 if e.delta > 0 else 1
        if sys.platform == "darwin":
            step = -e.delta
        self._turn(step * 3, e)


def _wrap(lbl, width):
    """跟著寬度換行（元件已經被換掉就不管）。"""
    try:
        if lbl.winfo_exists():
            lbl.configure(wraplength=max(200, width))
    except tk.TclError:
        pass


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


OPENING = "打開中…"            # 啟動磚的小字、卡片的按鈕（v0.53.0）


class DockTile(RoundFrame):
    """上面的「啟動磚」（v0.50.0 重畫）：整塊是軟體自己的顏色、圖示放在白底上、名字和一行小字。
    **點一下就打開**（以前「有新版」的格子點了是跳到卡片，跟旁邊的不一樣）；右鍵有跳到卡片、排順序、取消釘選。"""

    ICON = 30
    CELLS = 3                # 大磚最多放幾個數據
    _from, _dragging = None, False
    _text_w = 0              # set_sub 之後那一欄固定多寬

    def __init__(self, master, win, app, name_px=200, sub="", shelf="pins", note="", resume=None):
        t = win.t
        self.resume = dict(resume or {})      # 上次做到哪（v0.37.0）：點了帶著它打開
        self.name_px = name_px
        sub, sub_px, tip = self.sub_text(sub)
        v = win.hub.view(app)
        st = card_status(v)
        self.color, ink = paint.on_color(self.tone_color(t, app))
        self.lit = paint.mix(self.color, "#ffffff", 0.12)
        super().__init__(master, win, r=12, fill=self.color, cursor="hand2")
        self.app, self.shelf, self.sub, self.note = app, shelf, sub, note
        self.resume_tip = tip or self.full_tip(app, st, sub, note)
        plate = px(win, self.ICON + 10)
        icon = win.img.fit(icon_of(app), px(win, self.ICON))
        soft = self._soft = paint.mix(self.color, ink, 0.82)
        if icon is not None:
            ic = tk.Label(self, image=self._plate(icon, plate), bg=self.color, bd=0)
        else:
            ic = letter_icon(self, app["name"], "#ffffff", plate, self.color)
        ic.grid(row=0, column=0, rowspan=2, padx=(px(win, 10), px(win, 10)), pady=px(win, 10))
        # 名字太長就截短（要放得下很多個；完整的名字在卡片上）
        name = looks.clip_text(win.f.h3, app["name"], name_px)
        self.name_lbl = tk.Label(self, text=name, font=win.f.h3, fg=ink, bg=self.color, anchor="w", bd=0, pady=0)
        self.sub_lbl = None
        self.name_lbl.grid(row=0, rowspan=1 if sub else 2, column=1, sticky="sw" if sub else "w", padx=(0, px(win, 8)))
        if sub:
            self.sub_lbl = tk.Label(self, text=looks.clip_text(win.f.small, sub, sub_px), font=win.f.small,
                                    fg=soft, bg=self.color, anchor="w", bd=0, pady=0)
            self.sub_lbl.grid(row=1, column=1, sticky="nw", padx=(0, px(win, 8)))
        # 狀態點：有新版＝黃、等你收＝白；小字已經寫了（「待收 v…」）就不畫
        dot = None
        if shelf != "updates":
            dot = ink if has_pending(v) and win.hub.show_owner else {"update": "#ffd166"}.get(st)
        d = px(win, 9) if dot else 1
        self.dot = tk.Label(self, bg=self.color, bd=0, width=d, height=d)
        img = painter(win).rounded(d, d, d // 2, dot or self.color, self.color)
        self.dot.configure(image=img)
        self.dot.image = img
        self.dot.grid(row=0, column=2, rowspan=2, padx=(0, px(win, 12)))
        self.icon_w = ic
        # 大磚（v0.52.0）：名字右邊直接看得到即時數據。展示模式、關掉即時數據時 view 不給 data → 自動變回一般大小
        self.big = shelf == "pins" and app["id"] in win.hub.big_tiles()
        self.has_data = bool((v.get("data") or {}).get("items"))
        self.cells = []
        if self.big and self.has_data:
            for i, (label, value, _tone) in enumerate(v["data"]["items"][:self.CELLS]):
                col = 3 + i
                left = (px(win, 2) if i == 0 else px(win, 10), px(win, 14))
                la = tk.Label(self, text=looks.clip_text(win.f.small, label, px(win, 90)), font=win.f.small, fg=soft, bg=self.color,
                              anchor="w", bd=0, pady=0)
                va = tk.Label(self, text=looks.clip_text(win.f.h3, value, px(win, 130)), font=win.f.h3, fg=ink, bg=self.color,
                              anchor="w", bd=0, pady=0)
                la.grid(row=0, column=col, sticky="sw", padx=left)
                va.grid(row=1, column=col, sticky="nw", padx=left)
                self.cells += [la, va]
        self.tip = {"update": "有新版", "missing": "還沒裝"}.get(st, "")
        self.rowconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.lift_corners()
        self._bind_all([self] + self.winfo_children())

    def _bind_all(self, widgets):
        for w in widgets:
            w.wrap = False
            w.bind("<ButtonPress-1>", self.on_press)
            w.bind("<B1-Motion>", self.on_drag)
            w.bind("<ButtonRelease-1>", self.on_release)
            w.bind("<Button-3>", self.on_menu)
            w.bind("<Button-2>", self.on_menu)        # Mac 的右鍵
            w.bind("<Enter>", self.on_enter)
            w.bind("<Leave>", self.on_leave)

    def sub_text(self, sub):
        """→ (小字, 最多幾 px, 滑鼠停著時的說明)。"""
        if not self.resume:
            return sub, self.name_px, ""
        keys = sorted(self.resume, key=lambda k: k != "sample")       # 樣品排最前面（格子窄，後面的會被截掉）
        ago = sub
        sub = "、".join(str(self.resume[k]) for k in keys[:2]) + (f" · {sub}" if sub else "")
        # v0.39.0：有資料的格子小字放寬一點；完整的在滑鼠停留時
        return sub, int(self.name_px * 1.6), ("上次做到：" + "、".join(f"{k} {self.resume[k]}" for k in keys)
                                              + (f"（{ago}）" if ago else "") + "。點一下帶著它打開；右鍵可以不帶資料打開。")

    def set_sub(self, sub):
        """只換小字，磚不重做、大小不變（v0.56.0）。平常的字放不下（比現在寬）→ False，要整排重做；
        「打開中…」只出現幾秒，一定不重做：放不下就截短。"""
        temp = sub == OPENING
        sub, sub_px, tip = self.sub_text(sub) if not temp else (sub, self.name_px, "")
        f = self.win.f.small
        text = looks.clip_text(f, sub, sub_px) if sub else ""
        room = max(self.name_lbl.winfo_reqwidth(), self.sub_lbl.winfo_reqwidth() if self.sub_lbl else 0, self._text_w)
        if text and f.measure(text) + 2 > room:
            if not temp:
                return False
            text = looks.clip_text(f, text, room - 2)
        self._text_w = room
        self.columnconfigure(1, minsize=room + px(self.win, 8))
        if self.sub_lbl is None and text:             # 本來沒有小字的（釘選的）：名字往上、多一行，整塊一樣高
            self.sub_lbl = tk.Label(self, font=f, fg=self._soft, bg=self.name_lbl.cget("bg"), anchor="w", bd=0, pady=0)
            self.sub_lbl.wrap = False
            self._bind_all([self.sub_lbl])
        if self.sub_lbl is not None:
            self.sub_lbl.configure(text=text)
            if text:
                self.sub_lbl.grid(row=1, column=1, sticky="nw", padx=(0, px(self.win, 8)))
            else:
                self.sub_lbl.grid_remove()
        self.name_lbl.grid_configure(rowspan=1 if text else 2, sticky="sw" if text else "w")
        self.sub = sub
        self.resume_tip = tip or self.full_tip(self.app, card_status(self.win.hub.view(self.app)), sub, self.note)
        return True

    @staticmethod
    def tone_color(t, app):
        """軟體的顏色；韓系這種柔和的外觀混一點它的調子，不會跳出來。"""
        c = app.get("color") or t["accent"]
        tone = t.get("tile_tone")
        if tone:
            c = paint.mix(c, tone[0], tone[1])
        return c

    def _plate(self, icon, size):
        """圖示放在白色圓角方塊上（圖示自己也是彩色的，直接放在同色的磚上會看不見）。"""
        p = painter(self.win)
        key = ("plate", str(icon), size, self.color)
        img = p.cache.get(key)
        if img is None:
            img = tk.PhotoImage(master=self.win.root, width=size, height=size)
            img.tk.call(img, "copy", p.rounded(size, size, size // 4, "#ffffff", self.color))
            img.tk.call(img, "copy", icon, "-to", (size - icon.width()) // 2, (size - icon.height()) // 2)
            p._keep(key, img)
        self._plate_img = img
        return img

    @staticmethod
    def full_tip(app, st, sub, note):
        """滑鼠停著時的說明：點了會怎樣、有沒有新版。"""
        if st == "missing":
            return f"{app['name']} 還沒裝：點一下看卡片"
        bits = [f"點一下打開 {app['name']}"]
        if sub and note:
            bits.append(f"{sub}（{note}，在下面的卡片上）")
        return "；".join(bits)

    def _shade(self, color):
        for w in [self] + [c for c in self.winfo_children() if not getattr(c, "corner", False)]:
            if w is not self.icon_w and w is not self.dot:
                w.configure(bg=color)

    def on_enter(self, e=None):
        self._shade(self.lit)
        if self.resume_tip:
            self.win.show_tip(self, self.resume_tip)

    def on_leave(self, e=None):
        self._shade(self.color)
        if self.resume_tip:
            self.win.hide_tip(self)

    def est_width(self):
        """不用等 Tk 排版就算得出來的寬度（v0.10.0）：各個子元件自己要的寬度＋間距。
        以前用 update_idletasks 等整個視窗排完才量，最大化一下要 0.2 秒。"""
        text = max(self.name_lbl.winfo_reqwidth(), self.sub_lbl.winfo_reqwidth() if self.sub_lbl else 0)
        g = px(self.win, 10)
        cells = sum(max(a.winfo_reqwidth(), b.winfo_reqwidth()) + px(self.win, 24) for a, b in zip(self.cells[::2], self.cells[1::2]))
        cells -= px(self.win, 8) if cells else 0            # 第一個左邊的間距比較小
        return 2 * g + self.icon_w.winfo_reqwidth() + text + px(self.win, 8) + self.dot.winfo_reqwidth() + px(self.win, 12) + cells

    # ---- 拖著換位置（v0.52.0）：只有常用列；移動超過幾個像素才算拖，不然就是點一下 ----
    def on_press(self, e):
        self._from = (e.x_root, e.y_root)
        self._dragging = False

    def on_drag(self, e):
        if self.shelf != "pins" or self._from is None or len(self.win.pins) < 2:
            return
        if not self._dragging:
            if abs(e.x_root - self._from[0]) + abs(e.y_root - self._from[1]) < px(self.win, 8):
                return
            self._dragging = True
            self.win.hide_tip(self)
        self.win.tile_drag(self, e.x_root, e.y_root)

    def on_release(self, e=None):
        moved, self._dragging, self._from = self._dragging, False, None
        if moved:
            self.win.tile_drop(self, e.x_root, e.y_root)
        elif e is None or self._inside(e):
            self.on_click()

    def _inside(self, e):
        """放開時還在這塊磚上才算點了它（按下去才發現按錯，移開再放就不會打開）。"""
        try:
            x, y = e.x_root - self.winfo_rootx(), e.y_root - self.winfo_rooty()
            return 0 <= x < max(1, self.winfo_width()) and 0 <= y < max(1, self.winfo_height())
        except tk.TclError:
            return False

    def on_click(self):
        self.win.dock_open(self.app["id"], resume=self.resume)       # 打不開的（沒裝）會捲到它的卡片

    def on_menu(self, e=None):
        m = tk.Menu(self, tearoff=0)
        aid = self.app["id"]
        if self.resume:
            what = "、".join(f"{k} {v}" for k, v in self.resume.items())
            m.add_command(label=f"接著打開（{what}）", command=lambda: self.win.dock_open(aid, resume=self.resume))
        m.add_command(label="打開（不帶資料）" if self.resume else "打開", command=lambda: self.win.dock_open(aid))
        m.add_command(label="跳到卡片", command=lambda: self.win.jump_to(aid))
        m.add_separator()
        if self.shelf == "pins":
            if self.big or self.has_data:
                m.add_command(label="變回一般大小" if self.big else "放大：直接顯示數據", command=lambda: self.win.toggle_big_tile(aid))
            m.add_command(label="往前移（也可以直接拖）", command=lambda: self.win.move_pin(aid, -1))
            m.add_command(label="往後移", command=lambda: self.win.move_pin(aid, 1))
            m.add_command(label="取消釘選", command=lambda: self.win.unpin(aid))
        elif aid in self.win.pins:
            m.add_command(label="取消釘選", command=lambda: self.win.unpin(aid))
        else:
            m.add_command(label="釘選到常用", command=lambda: self.win.pin(aid))
        try:
            m.tk_popup(e.x_root if e else self.winfo_rootx(), e.y_root if e else self.winfo_rooty())
        finally:
            m.grab_release()
        return "break"


def group_title(label, apps, views, shut, owner=False):
    """分組標題：展開「▾ 量測　3」；收起「▸ 量測　3 個、1 個有新版、1 個等你收」。"""
    if not shut:
        return f"▾ {label}　{len(apps)}"
    n_up = sum(1 for a in apps if card_status(views[a["id"]]) == "update")
    n_recv = sum(1 for a in apps if wants_receive(views[a["id"]])) if owner else 0
    parts = [f"{len(apps)} 個"] + ([f"{n_up} 個有新版"] if n_up else []) + ([f"{n_recv} 個等你收"] if n_recv else [])
    return f"▸ {label}　" + "、".join(parts)


def columns_for(avail, compact, scale=1.0):
    """可用寬度能放幾欄（軟體再多也一樣：欄數只看寬度，超出的往下排、可以捲動）。
    scale：螢幕縮放（150% = 1.5）；字跟著變大，卡片最窄的寬度也跟著放大，一張卡片放得下的字才不會變少。"""
    min_w = int((MIN_ROW if compact else MIN_CARD) * max(1.0, scale))
    return max(1, min(MAX_COLS, (avail + GAP) // (min_w + GAP)))


CTX_NAMES = {"sample": "樣品編號", "run": "量測編號", "project": "專案", "date": "日期", "user": "使用者",
             "db": "資料庫", "notebook": "Notebook", "folder": "資料夾"}


PERM_TEXT = {"read": "只能看", "ask": "可以操作（每次先問我）", "write": "可以操作（不用問）"}


AI_TOOL_TEXT = {"get_state": "看畫面", "get_app": "看軟體詳細資料", "get_receive_log": "看收更新紀錄",
                "get_open_log": "看開啟紀錄", "check_updates": "檢查更新", "open_app": "開啟",
                "receive_update": "收更新", "get_health": "看體檢", "get_activity": "看動態", "get_stalls": "看畫面停頓"}


SEARCH_STATUS = {"有新版": "update", "新版": "update", "要更新": "update", "update": "update",
                 "待收": "receive", "收更新": "receive", "等你收": "receive", "pending": "receive",
                 "沒裝": "missing", "還沒裝": "missing", "未安裝": "missing",
                 "已安裝": "installed", "裝了": "installed", "installed": "installed"}


def ask_text(win, title, desc, value="", max_len=200, answer=None, choices=None, on_open=None):
    """問一行字（改名字、啟動參數、按鈕的 {sample}）。回傳輸入的字；按取消或關掉 → None。
    choices：給下拉選單（可以選，也可以自己打；v0.8.0 最近用過的樣品編號）。
    answer：測試用，不開視窗直接回傳（模擬使用者打的字）。on_open(top, entry)：測試用，視窗開好時呼叫。"""
    if answer is not None:
        return answer
    root, t, f = win.root, win.t, win.f
    top = tk.Toplevel(root, bg=t["surface"])
    top.title(win.hub.name)
    top.transient(root)
    top.resizable(False, False)
    top.columnconfigure(0, weight=1)
    out = {"v": None}
    Para(top, text=title, font=f.h2, fg=t["text"], bg=t["surface"], anchor="w", justify="left",
         wraplength=460).grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 4))
    Para(top, text=desc, font=f.small, fg=t["sub"], bg=t["surface"], anchor="w", justify="left",
             wraplength=460).grid(row=1, column=0, sticky="ew", padx=20)
    var = tk.StringVar(top, value=value)
    box = tk.Frame(top, bg=t["surface2"], highlightthickness=1, highlightbackground=t["border"],
                   highlightcolor=t["accent"])
    box.grid(row=2, column=0, sticky="ew", padx=20, pady=(12, 0))
    box.columnconfigure(0, weight=1)
    if choices:
        entry = ttk.Combobox(box, textvariable=var, values=list(choices), font=f.body, width=42, height=6)
        entry.grid(row=0, column=0, sticky="ew", ipady=4, padx=6, pady=4)
    else:
        entry = tk.Entry(box, textvariable=var, font=f.body, bd=0, relief="flat", bg=t["surface2"], fg=t["text"],
                         insertbackground=t["text"], highlightthickness=0, width=44)
        entry.grid(row=0, column=0, sticky="ew", ipady=7, padx=10)
    top.entry = entry
    count = tk.Label(top, text="", font=f.small, fg=t["muted"], bg=t["surface"], anchor="e")
    count.grid(row=3, column=0, sticky="e", padx=20)

    def on_change(*_a):
        n = len(var.get())
        count.configure(text=f"{n} / {max_len}", fg=t["bad"] if n > max_len else t["muted"])
    var.trace_add("write", on_change)
    on_change()
    fl = tk.Frame(top, bg=t["surface"])
    fl.grid(row=4, column=0, sticky="e", padx=20, pady=(8, 18))

    def ok(_e=None):
        if len(var.get()) > max_len:
            return "break"
        out["v"] = var.get()
        top.destroy()
        return "break"

    Btn(fl, win, "好", command=ok, kind="primary").grid(row=0, column=0, padx=(0, 6))
    Btn(fl, win, "取消", command=top.destroy, kind="ghost").grid(row=0, column=1)
    entry.bind("<Return>", ok)
    top.bind("<Escape>", lambda e: top.destroy())
    top.update_idletasks()
    top.geometry(f"+{root.winfo_rootx() + max(0, (root.winfo_width() - top.winfo_reqwidth()) // 2)}"
                 f"+{root.winfo_rooty() + 120}")
    entry.focus_set()               # 游標在最後（textfix）
    if on_open:
        top.after_idle(lambda: on_open(top, entry, ok))
    top.grab_set()
    root.wait_window(top)
    return out["v"]


def ask_running(win, name):
    """軟體正開著：你關掉時自動更新 / 現在關掉並更新 / 下次開啟時更新 / 取消。回傳 "onclose" / "close" / "next" / None。"""
    root, t, f = win.root, win.t, win.f
    top = tk.Toplevel(root, bg=t["surface"])
    top.title(win.hub.name)
    top.transient(root)
    top.resizable(False, False)
    out = {"v": None}
    tk.Label(top, text=f"{name} 正開著", font=f.h2, fg=t["text"], bg=t["surface"], anchor="w").grid(
        row=0, column=0, sticky="w", padx=20, pady=(18, 4))
    Para(top, text="「你關掉時自動更新」現在先在背景下載好，你用完關掉它之後 Yeep Hub 自己裝好、跳通知（不用盯著）。\n"
                       "「現在關掉並更新」會請它關閉（跟按視窗的 × 一樣，沒存的東西它會問你），關好之後更新。\n"
                       "「下次開啟時更新」現在先下載好，下次從 Yeep Hub 打開它時先更新。",
         font=f.body, fg=t["sub"], bg=t["surface"], wraplength=440, justify="left").grid(
        row=1, column=0, sticky="w", padx=20)
    fl = tk.Frame(top, bg=t["surface"])
    fl.grid(row=2, column=0, sticky="e", padx=20, pady=18)

    def pick(v):
        out["v"] = v
        top.destroy()

    Btn(fl, win, "你關掉時自動更新", command=lambda: pick("onclose"), kind="primary").grid(row=0, column=0, padx=(0, 6))
    Btn(fl, win, "現在關掉並更新", command=lambda: pick("close")).grid(row=0, column=1, padx=(0, 6))
    Btn(fl, win, "下次開啟時更新", command=lambda: pick("next")).grid(row=0, column=2, padx=(0, 6))
    Btn(fl, win, "取消", command=lambda: pick(None), kind="ghost").grid(row=0, column=3)
    top.grab_set()
    root.wait_window(top)
    return out["v"]


def icon_path():
    p = os.path.join(ROOT, "assets", "yeephub.ico")
    return p if os.path.exists(p) else None


def open_from_jumplist(aid, hub, refresh=None):
    """工作列右鍵選單點了某個軟體：在背景打開它，不開 Yeep Hub 的視窗。回傳錯誤訊息（成功是 None）。"""
    try:
        app = hub.app(aid)
    except Exception:  # noqa: BLE001
        app = None
    if not app:
        return f"找不到「{aid}」這個軟體"
    try:
        hub.apply_staged(aid)
        info = hub.open(aid)
    except Exception as e:  # noqa: BLE001
        return str(e)
    code = procs.wait_early_exit(info.get("proc"), 20) if info.get("proc") is not None else None
    if code:
        return f"一打開就結束了（代碼 {code}），可以在卡片上按「看紀錄」"
    if not getattr(hub, "demo_root", None):       # 示範資料（測試、截圖）不碰真的工作列選單
        (refresh or jumplist.update)(hub)
    return None


# ---------------------------------------------------------------------------
# 自我測試：python YeepHub.pyw --selftest [截圖資料夾]
# 用假資料（不連網、不碰真的軟體）開視窗，縮到最小、放大，各檢查一次有沒有東西被切掉；
# 卡片和精簡兩種排法、淺色和深色都看；另外用 40 個假軟體看「軟體很多」時也不會擠。
# ---------------------------------------------------------------------------
SIZES = [(560, 420), (900, 700), (1366, 768)]


class _Ev:
    """視窗改大小的事件（只有用到的欄位）。"""

    def __init__(self, widget, width, height):
        self.widget, self.width, self.height = widget, width, height


def settle_all():
    """拖曳改大小記著的工作全部馬上做（自我測試、測試量排版之前）。"""
    for w in list(_WINDOWS):
        if not w._closed:
            w.settle()


def _pump(root, n=4):
    for _ in range(n):
        root.update_idletasks()
        root.update()
        settle_all()


def check_window(root, win, where, problems):
    from .yeep_core import layoutcheck
    win.hide_tip()                                        # 滑鼠剛好停在測試的視窗上：浮出來的說明本來就在視窗外面，不算
    found, _boxes = layoutcheck.audit(root, where)
    problems += found
    width = win.scroll.canvas.winfo_width()
    edge = win.scroll.canvas.winfo_rootx() + width
    if win.scroll.canvas.winfo_height() < root.winfo_height() * 0.6:
        problems.append(f"{where}：可以捲動的區域太矮（{win.scroll.canvas.winfo_height()}）")
    min_ok = min(int((MIN_ROW if win.compact else MIN_CARD) * win.ui_scale()) - 30, width - 2 * PAD - 10)
    for card in win.visible_cards():
        if card.winfo_width() < min_ok:
            problems.append(f"{where}：{card.app['name']} 的卡片太窄（{card.winfo_width()}）")
        if card.winfo_rootx() + card.winfo_width() > edge + 2:
            problems.append(f"{where}：{card.app['name']} 的卡片超出右邊")
        for fl in [card.chips, card.actions]:
            for it in fl.items:
                if it.winfo_ismapped() and it.winfo_rootx() + it.winfo_width() > card.winfo_rootx() + card.winfo_width():
                    problems.append(f"{where}：{card.app['name']} 的「{it.cget('text')}」超出卡片")
    tiles = win.dock_tiles.items if getattr(win, "dock_tiles", None) else []
    for tile in tiles:
        if tile.winfo_ismapped() and tile.winfo_rootx() + tile.winfo_width() > edge + 2:
            problems.append(f"{where}：常用列的 {tile.app['name']} 超出右邊")
    box = win.island.box() if win.island else None
    if box and (box[0] < win.header.winfo_rootx() - win.header.winfo_rootx() or box[2] > win.header.winfo_width()):
        problems.append(f"{where}：動態島超出標題列（{box}）")


def _shot(root, path, top=None):
    """有 Pillow 才截圖（雲端 CI 才裝；使用者電腦不需要）。top：疊在上面的小視窗（指令面板等），也要拍進去。"""
    try:
        from PIL import ImageGrab
    except Exception:  # noqa: BLE001
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    root.lift()
    if top is not None:
        top.lift()
    _pump(root, 2)
    x, y = root.winfo_rootx(), root.winfo_rooty()
    try:
        ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(path)
    except Exception:  # noqa: BLE001
        pass
