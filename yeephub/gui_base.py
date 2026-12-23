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
from tkinter import filedialog, messagebox, ttk
from . import ROOT, __version__, config, estimate, procs, sources, textfix
from . import jumplist, looks, media, shortcuts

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
    "has_pending",
    "FAMILIES",
    "pick_family",
    "Fonts",
    "Images",
    "scale_fraction",
    "_call",
    "chip_colors",
    "letter_icon",
    "parse_geometry",
    "fit_geometry",
    "Tip",
    "Switch",
    "Btn",
    "Flow",
    "tall_bg",
    "ScrollFrame",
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


MIN_ROW = 520           # 精簡排法一列最窄


MAX_COLS = 4


RESIZE_SETTLE_MS = 160   # 拖曳改大小：停下來這麼久才重排卡片、換行（v0.10.0；之前每一下都整個重排，很卡）


RESIZE_AGAIN_MS = 1000   # 離上一次改大小不到這麼久 → 還在拖曳（v0.48.0；以前用 160：電腦忙、一格就超過 160 毫秒時每一格都被當成第一下，全部重排）


RESIZE_HOLD_MS = 400     # 滑鼠還按著邊框：停住這麼久才重排（v0.48.0）


LIVE_AFTER_MS = 1500     # 剛打開的這段時間不算拖曳（開視窗時會連續改好幾次大小）


_WINDOWS = []            # 開著的 HubWindow（自我測試量排版前先 settle；close() 拿掉）


THEMES = {
    "light": {
        "bg": "#f3f5fa", "surface": "#ffffff", "surface2": "#eef1f8", "border": "#e1e6f0",
        "text": "#1c2333", "sub": "#4d566b", "muted": "#6f7a8f", "accent": "#4f6bed", "accent2": "#3d57d6",
        "on_accent": "#ffffff", "good": "#13865a", "good_bg": "#e3f6ec", "warn": "#a65c00", "warn_bg": "#fff1dc",
        "bad": "#c93636", "bad_bg": "#fde8e8", "owner": "#7448d8", "owner_bg": "#f1ebff",
        "info_bg": "#edf1ff", "grad": ("#4f6bed", "#8b5cf6"), "on_grad": "#ffffff", "on_grad2": "#e4e8ff",
        "glass": "#ffffff", "glass_fg": "#3d57d6", "glass_hover": "#eef1ff",
        "band": "#8b5cf6", "deco": "orbs",
    },
    "dark": {
        "bg": "#11141b", "surface": "#1a1f2b", "surface2": "#232a38", "border": "#2c3445",
        "text": "#e8ecf4", "sub": "#b3bbcc", "muted": "#8f9ab0", "accent": "#7b93ff", "accent2": "#94a8ff",
        "on_accent": "#0f1320", "good": "#49d18f", "good_bg": "#173326", "warn": "#f2b45a", "warn_bg": "#3a2b14",
        "bad": "#ff7a7a", "bad_bg": "#3a1c1f", "owner": "#b79bff", "owner_bg": "#2a2240",
        "info_bg": "#1f2742", "grad": ("#3046b8", "#6a3fc9"), "on_grad": "#ffffff", "on_grad2": "#d6dcff",
        # 標題列的按鈕和搜尋框也是深色底（v0.24.0，以前是亮白色，很刺眼）
        "glass": "#1a1f2b", "glass_fg": "#d6dcff", "glass_hover": "#2a3347",
        "field": "#1a1f2b", "field_fg": "#e8ecf4", "field_hint": "#8f9ab0",
        "band": "#6a3fc9", "deco": "orbs",
    },
    # 日系動漫：櫻花粉到天空藍，標題列有星星
    "anime": {
        "bg": "#fff5f9", "surface": "#ffffff", "surface2": "#fdedf4", "border": "#f5d3e3",
        "text": "#3a2232", "sub": "#694558", "muted": "#8c6a7d", "accent": "#d63f86", "accent2": "#bb2e70",
        "on_accent": "#ffffff", "good": "#13865a", "good_bg": "#e3f6ec", "warn": "#a65c00", "warn_bg": "#fff0dc",
        "bad": "#c9314a", "bad_bg": "#fde6ea", "owner": "#7448d8", "owner_bg": "#f1ebff",
        "info_bg": "#fff0f6", "grad": ("#e9579c", "#5b8def"), "on_grad": "#ffffff", "on_grad2": "#fff3f9",
        "glass": "#ffffff", "glass_fg": "#c23779", "glass_hover": "#fff0f6",
        "band": "#8fd3ff", "deco": "sparkle",
    },
    # 韓系：奶茶米色、鼠尾草綠，簡單乾淨
    "korean": {
        "bg": "#f7f3ee", "surface": "#fffdf9", "surface2": "#f1ebe3", "border": "#e6ddd1",
        "text": "#2f2a25", "sub": "#5c544b", "muted": "#7b7166", "accent": "#5f7550", "accent2": "#4f6342",
        "on_accent": "#ffffff", "good": "#2f7a4f", "good_bg": "#e6f1e6", "warn": "#97560a", "warn_bg": "#fbefdc",
        "bad": "#b23a3a", "bad_bg": "#f9e5e2", "owner": "#6d4fb5", "owner_bg": "#efe9f8",
        "info_bg": "#eef2ea", "grad": ("#eadccd", "#d5e0cc"), "on_grad": "#2f2a25", "on_grad2": "#4a433b",
        "glass": "#fffdf9", "glass_fg": "#4f6342", "glass_hover": "#f1ebe3",
        "band": "#b5c7a8", "deco": "soft",
    },
}


THEME_ORDER = [("light", "清爽"), ("dark", "深色"), ("anime", "日系動漫"), ("korean", "韓系")]


BAND = 6                # 卡片上緣漸層的高度（下載時就是進度條）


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


def _spawn_background():
    """開一個新的 Yeep Hub（藏在背景），不跳黑色視窗、不跟著這個結束。"""
    import subprocess as sp
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if sys.platform.startswith("win") and os.path.isfile(cand):
        exe = cand
    flags = 0x00000008 | 0x00000200 if sys.platform.startswith("win") else 0     # DETACHED_PROCESS | NEW_PROCESS_GROUP
    sp.Popen([exe, os.path.join(ROOT, "YeepHub.pyw"), "--background"], cwd=ROOT, creationflags=flags,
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
        if v.get("can_receive"):
            return "receive"
        if pend.get("ci_state") != "running" and not v.get("receive_busy"):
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


class Tip:
    """灰掉的按鈕旁邊浮出來的一行原因。"""

    def __init__(self, root, t, f):
        self.root, self.t, self.f = root, t, f
        self.top = self.owner = self.job = None
        self.text = ""

    def show(self, widget, text, secs=None):
        self.hide()
        try:
            top = tk.Toplevel(self.root, bg=self.t["text"])
            top.wm_overrideredirect(True)
            tk.Label(top, text=text, font=self.f.small, fg=self.t["surface"], bg=self.t["text"], padx=8, pady=4,
                     justify="left", wraplength=320).pack()
            x = widget.winfo_rootx()
            y = widget.winfo_rooty() + widget.winfo_height() + 4
            top.update_idletasks()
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


class Switch(tk.Canvas):
    """左右滑的開關（設定視窗用，v0.15.0）。點一下、空白鍵、Enter 都可以切。"""

    W, H = 40, 22

    def __init__(self, master, win, on=False, command=None, bg=None):
        self.win, self.on, self.command = win, bool(on), command
        super().__init__(master, width=self.W, height=self.H, bg=bg or master.cget("bg"), highlightthickness=1,
                         highlightbackground=bg or master.cget("bg"), highlightcolor=win.t["accent"], bd=0,
                         cursor="hand2", takefocus=1)
        self.wrap = False
        self.bind("<ButtonRelease-1>", lambda e: self.toggle())
        self.bind("<space>", lambda e: self.toggle())
        self.bind("<Return>", lambda e: self.toggle())
        self.draw()

    def draw(self):
        t, w, h = self.win.t, self.W, self.H
        self.delete("all")
        col = t["accent"] if self.on else t["border"]
        self.create_oval(1, 1, h - 1, h - 1, fill=col, outline=col)
        self.create_oval(w - h + 1, 1, w - 1, h - 1, fill=col, outline=col)
        self.create_rectangle(h / 2, 1, w - h / 2, h - 1, fill=col, outline=col)
        x = w - h + 3 if self.on else 3
        self.create_oval(x, 3, x + h - 6, h - 3, fill="#ffffff", outline="#ffffff")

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


class Btn(tk.Label):
    """平面按鈕（顏色跟著主題走，滑過去會變色，可以用 Tab 移過來按 Enter／空白鍵）。
    state()／instate() 和 ttk 的按鈕一樣用。"""

    def __init__(self, master, win, text, command=None, kind="secondary", font=None, **kw):
        self.win, self.kind, self.command = win, kind, command
        self._disabled = False
        self.reason = ""            # 不能按的原因：滑鼠移上來、點一下時浮出來（v0.15.0）
        self._bar = None            # 按鈕自己顯示進度（v0.15.0）
        self._plain_text = None
        self._ring = False
        f = font or (win.f.bold if kind in ("primary", "glass", "owner") else
                     win.f.chip if kind.startswith("chip") else win.f.body)
        padx, pady = (10, 3) if kind.startswith("chip") else (14, 5)
        self._pad = (padx, pady)
        super().__init__(master, text=text, font=f, cursor="hand2", padx=padx, pady=pady, bd=0,
                         highlightthickness=1, takefocus=1, **kw)
        self._paint(False)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Return>", self._click)
        self.bind("<space>", self._click)
        self.bind("<FocusIn>", lambda e: self.ring(True))
        self.bind("<FocusOut>", lambda e: self.ring(False))

    def _enter(self, _e=None):
        self._paint(True)
        if self._disabled and self.reason:
            _call(self.win, "show_tip", self, self.reason)

    def _leave(self, _e=None):
        self._paint(False)
        _call(self.win, "hide_tip", self)

    def ring(self, on):
        """鍵盤焦點（Tab 移過來）：外面一圈 2 px 的框，留白少 1 px 所以按鈕大小不變（v0.15.0）。"""
        self._ring = bool(on)
        px, py = self._pad
        try:
            if on:
                self.configure(highlightthickness=2, padx=max(0, px - 1), pady=max(0, py - 1))
            else:
                self.configure(highlightthickness=1, padx=px, pady=py)
            self._paint(False)
        except tk.TclError:
            pass

    def ring_color(self):
        """焦點框的顏色：實心按鈕上用字的顏色（和底色差最多），其他用主題色。"""
        t = self.win.t
        if self.kind == "glass":
            return t.get("glass_fg", "#ffffff")
        if self.kind in ("primary", "owner", "chip_on"):
            return t["text"]
        return t["accent"]

    def set_progress(self, pct=None, text=None):
        """按鈕自己變成進度條（v0.15.0）：底下一條從左填到右、字換成進度；pct=None 變回原樣。"""
        try:
            if pct is None:
                if self._bar is not None:
                    self._bar.destroy()
                    self._bar = None
                if self._plain_text is not None:
                    self.configure(text=self._plain_text)
                    self._plain_text = None
                return
            if self._plain_text is None:
                self._plain_text = self.cget("text")
            if text:
                self.configure(text=text)
            if self._bar is None:
                self._bar = tk.Frame(self, bg=self.win.t["accent"], height=4, bd=0)
            self.progress_pct = max(0.0, min(100.0, float(pct)))
            self._bar.place(relx=0, rely=1.0, anchor="sw", relwidth=max(0.02, self.progress_pct / 100), height=4)
        except tk.TclError:
            pass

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
            return (t["surface2"] if hover else t["surface"]), getattr(self, "fg_override", None) or t["sub"], t["border"]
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
        self.configure(bg=bg, fg=fg, activebackground=bg, highlightbackground=border, highlightcolor=self.ring_color(),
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


class ScrollFrame(tk.Frame):
    """直的放不下就能捲動（滑鼠滾輪也可以）。"""

    def __init__(self, master, win):
        super().__init__(master, bg=win.t["bg"])
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, bg=win.t["bg"])
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Hub.Vertical.TScrollbar")
        self.inner = tk.Frame(self.canvas, bg=tall_bg(self.canvas, win.t["bg"]))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.on_view = None             # 捲動、內容變了都叫一次（v0.26.0：截圖捲進畫面才讀）
        self.canvas.configure(yscrollcommand=self._yset)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.bar.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.on_width = None            # 寬度變了：有的話交給它決定什麼時候 fit_width（v0.48.0：拖曳中先不動）
        self.canvas.bind("<Configure>", self._on_width)
        # 整個視窗只有這一塊會捲：滑鼠在哪裡滾都捲它（游標在卡片上也可以）
        # 只有游標在主視窗裡才捲（v0.23.1，使用者 2026-12-17 影片：在「上次收更新的紀錄」小視窗裡滾，後面的主視窗也一起動）
        self.canvas.bind_all("<MouseWheel>", lambda e: self._mine(e) and self._on_wheel(e))
        self.canvas.bind_all("<Button-4>", lambda e: self._mine(e) and self._scroll(-3))
        self.canvas.bind_all("<Button-5>", lambda e: self._mine(e) and self._scroll(3))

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


class DockTile(tk.Frame):
    """「常用」列的一格：左邊一條軟體顏色、圖示、名字、狀態點。點一下打開；右鍵可以排順序、取消釘選。"""

    def __init__(self, master, win, app, name_px=200, sub="", shelf="pins", note="", resume=None):
        t = win.t
        self.resume = dict(resume or {})      # 上次做到哪（v0.37.0）：點了帶著它打開
        self.resume_tip = ""
        sub_px = name_px
        if self.resume:
            keys = sorted(self.resume, key=lambda k: k != "sample")       # 樣品排最前面（格子窄，後面的會被截掉）
            ago = sub
            sub = "、".join(str(self.resume[k]) for k in keys[:2]) + (f" · {sub}" if sub else "")
            sub_px = int(name_px * 1.6)       # v0.39.0：有資料的格子小字放寬一點；完整的在滑鼠停留時
            self.resume_tip = ("上次做到：" + "、".join(f"{k} {self.resume[k]}" for k in keys)
                               + (f"（{ago}）" if ago else "") + "。點一下帶著它打開；右鍵可以不帶資料打開。")
        super().__init__(master, bg=t["surface"], highlightthickness=1, highlightbackground=t["border"],
                         cursor="hand2")
        self.win, self.app, self.shelf, self.sub = win, app, shelf, sub
        tk.Frame(self, bg=app.get("color") or t["accent"], width=4).grid(row=0, column=0, rowspan=3, sticky="ns")
        icon = win.img.fit(icon_of(app), 28)
        if icon is not None:
            ic = tk.Label(self, image=icon, bg=t["surface"], bd=0)
        else:
            ic = letter_icon(self, app["name"], app.get("color") or t["accent"], int(28 * win.ui_scale()),
                             t["surface"])
        ic.grid(row=0, column=1, rowspan=2, padx=(10, 8), pady=8)
        # 名字太長就截短（常用列要放得下很多個；完整的名字在卡片上）
        name = looks.clip_text(win.f.bold, app["name"], name_px)
        self.name_lbl = tk.Label(self, text=name, font=win.f.bold, fg=t["text"], bg=t["surface"], anchor="w")
        self.name_lbl.grid(row=0, rowspan=1 if sub else 2, column=2, sticky="sw" if sub else "w",
                           padx=(0, 6), pady=(6, 0) if sub else 0)
        self.sub_lbl = None
        if sub:
            self.sub_lbl = tk.Label(self, text=looks.clip_text(win.f.small, sub, sub_px), font=win.f.small,
                                    fg=t["muted"], bg=t["surface"], anchor="w")
            self.sub_lbl.grid(row=1, column=2, sticky="nw", padx=(0, 6), pady=(0, 0 if note else 6))
        self.note_lbl = None
        if note:             # 「有新版」列：這次更新的一句話重點（v0.10.0）
            self.note_lbl = tk.Label(self, text=looks.clip_text(win.f.small, note, int(name_px * 1.7)),
                                     font=win.f.small, fg=t["sub"], bg=t["surface"], anchor="w")
            self.note_lbl.grid(row=2, column=1, columnspan=3, sticky="nw", padx=(10, 10), pady=(0, 6))
            self.note_lbl.wrap = False
        v = win.hub.view(app)
        st = card_status(v)
        dot = {"update": t["warn"], "missing": t["muted"]}.get(st)
        if has_pending(v) and win.hub.show_owner:
            dot = t["owner"]
        self.dot = tk.Canvas(self, width=8, height=8, bg=t["surface"], highlightthickness=0, bd=0)
        if dot:
            self.dot.create_oval(0, 0, 7, 7, fill=dot, outline=dot)
        self.dot.grid(row=0, column=3, rowspan=2, padx=(0, 10))
        self.icon_w = ic
        tip = {"update": "有新版", "missing": "還沒裝"}.get(st, "")
        self.tip = tip
        for w in [self] + self.winfo_children():
            w.bind("<ButtonRelease-1>", lambda e: self.on_click())
            w.bind("<Button-3>", self.on_menu)
            w.bind("<Button-2>", self.on_menu)        # Mac 的右鍵
            w.bind("<Enter>", self.on_enter)
            w.bind("<Leave>", self.on_leave)

    def on_enter(self, e=None):
        self.configure(highlightbackground=self.win.t["accent"])
        if self.resume_tip:
            self.win.show_tip(self, self.resume_tip)

    def on_leave(self, e=None):
        self.configure(highlightbackground=self.win.t["border"])
        if self.resume_tip:
            self.win.hide_tip(self)

    def est_width(self):
        """不用等 Tk 排版就算得出來的寬度（v0.10.0）：各個子元件自己要的寬度＋間距。
        以前用 update_idletasks 等整個視窗排完才量，最大化一下要 0.2 秒。"""
        text = max(self.name_lbl.winfo_reqwidth(), self.sub_lbl.winfo_reqwidth() if self.sub_lbl else 0)
        w = 4 + 10 + self.icon_w.winfo_reqwidth() + 8 + text + 6 + 8 + 10 + 2
        if self.note_lbl is not None:
            w = max(w, 4 + 10 + self.note_lbl.winfo_reqwidth() + 10 + 2)
        return w

    def on_click(self):
        if self.shelf == "updates":            # 「有新版」列：跳到卡片（更新、收更新的按鈕在卡片上）
            self.win.jump_to(self.app["id"])
        else:
            self.win.dock_open(self.app["id"], resume=self.resume)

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
            m.add_command(label="往前移", command=lambda: self.win.move_pin(aid, -1))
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
    n_recv = sum(1 for a in apps if has_pending(views[a["id"]])) if owner else 0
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
                "receive_update": "收更新", "get_health": "看體檢", "get_activity": "看動態"}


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
    tk.Label(top, text=title, font=f.h2, fg=t["text"], bg=t["surface"], anchor="w", justify="left",
             wraplength=460).grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 4))
    tk.Label(top, text=desc, font=f.small, fg=t["sub"], bg=t["surface"], anchor="w", justify="left",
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
    tk.Label(top, text="「你關掉時自動更新」現在先在背景下載好，你用完關掉它之後 Yeep Hub 自己裝好、跳通知（不用盯著）。\n"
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
