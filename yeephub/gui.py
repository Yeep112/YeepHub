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
import webbrowser
from tkinter import filedialog, messagebox, ttk

from . import ROOT, __version__, config, estimate, procs, sources, textfix
from . import hotkey as HK
from . import jumplist, looks, media, shortcuts
from .taskbar import set_app_id, set_dpi_aware, window_dpi
from .hub import Hub

PAD = 16
GAP = 14
MIN_CARD = 330          # 卡片最窄（欄數 = 可用寬度 ÷ 這個）
MIN_ROW = 520           # 精簡排法一列最窄
MAX_COLS = 4
RESIZE_SETTLE_MS = 160   # 拖曳改大小：停下來這麼久才重排卡片、換行（v0.10.0；之前每一下都整個重排，很卡）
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
    if v.get("local") and not v["dev_folder"]:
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
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        # 整個視窗只有這一塊會捲：滑鼠在哪裡滾都捲它（游標在卡片上也可以）
        # 只有游標在主視窗裡才捲（v0.23.1，使用者 2026-12-17 影片：在「上次收更新的紀錄」小視窗裡滾，後面的主視窗也一起動）
        self.canvas.bind_all("<MouseWheel>", lambda e: self._mine(e) and self._on_wheel(e))
        self.canvas.bind_all("<Button-4>", lambda e: self._mine(e) and self._scroll(-3))
        self.canvas.bind_all("<Button-5>", lambda e: self._mine(e) and self._scroll(3))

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


# ---------------------------------------------------------------------------
# 一個軟體的卡片
# ---------------------------------------------------------------------------
class Card(tk.Frame):
    def __init__(self, master, win, app):
        self.win, self.app, self.t, self.f = win, app, win.t, win.f
        super().__init__(master, bg=self.t["surface"], highlightthickness=1, highlightbackground=self.t["border"],
                         highlightcolor=self.t["accent"])
        self.busy = False
        self.notes_open = False
        self.owner_notes_open = False   # 待收那一版的重點（worklog）展開了嗎
        self.cancel = None
        self.stage = None
        self.stage_pct, self.stage_text = 0, ""
        self.v = None
        self.fail = None           # 一開就結束：{"code", "log", "tail"}
        self.open_btn = None
        self.prog = self.prog_lbl = None
        self._width = 0
        self._band_key, self._band_w = None, 0
        self._fit_job = None
        self._anim = None          # 卡片圖片是會動的 GIF 時
        self.activity = None       # 正在做什麼（動態島顯示用）：打開中、收更新中…
        self.columnconfigure(0, weight=1)
        S = self.t["surface"]
        # 上緣：軟體顏色的漸層（下載、安裝時是進度條）＋截圖或自己的圖片
        self.top = tk.Frame(self, bg=S)
        self.top.grid(row=0, column=0, sticky="ew")
        self.top.columnconfigure(0, weight=1)
        self.band = tk.Canvas(self.top, height=BAND, highlightthickness=0, bd=0, bg=S)
        self.band.grid(row=0, column=0, sticky="ew")
        self.band.bind("<Configure>", lambda e: self.draw_band())
        # 截圖（精簡排法時藏起來；沒有截圖就用它的顏色畫一塊）
        self.shot_path = asset(app.get("screenshot"))
        self.thumb = tk.Label(self.top, bg=self.t["surface2"], bd=0, cursor="hand2")
        self.thumb.wrap = False
        self.thumb.bind("<Double-Button-1>", lambda e: self.on_open())
        # 標題列
        head = tk.Frame(self, bg=S)
        head.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(PAD - 4, 0))
        head.columnconfigure(1, weight=1)
        self.head = head
        icon = win.img.fit(icon_of(app), 36)
        if icon is not None:
            self.icon_lbl = tk.Label(head, bg=S, bd=0, image=icon)
        else:                      # 沒有圖示：名字第一個字＋它的顏色的圓角方塊（v0.15.0）
            self.icon_lbl = letter_icon(head, app["name"], app.get("color") or self.t["accent"],
                                        int(36 * win.ui_scale()), S)
        self.icon_lbl.wrap = False
        self.icon_lbl.grid(row=0, column=0, rowspan=2, sticky="nw", padx=(0, 10), pady=(2, 0))
        # 狀態點（v0.32.0）：疊在圖示右下角，不佔位置。綠＝最新、藍＝有新版、紫＝可以收、橘＝要修
        d = max(10, int(11 * win.ui_scale()))
        self.dot = tk.Canvas(head, width=d, height=d, bg=S, bd=0, highlightthickness=0)
        self.dot_id = self.dot.create_oval(1, 1, d - 1, d - 1, outline=S, width=1, fill=S)
        self.dot_state = None
        title = app["name"] + ("（本身）" if app.get("role") == "hub" else "")
        self.title_lbl = tk.Label(head, text=title, font=self.f.h2, bg=S, fg=self.t["text"], anchor="w",
                                  justify="left")
        self.title_lbl.grid(row=0, column=1, sticky="w")
        for w in (head, self.title_lbl, self.icon_lbl):          # 按住名字拖到別張卡片上：換位置（v0.8.0）
            w.bind("<ButtonPress-1>", lambda e: win.drag_start(self, e), add="+")
            w.bind("<B1-Motion>", win.drag_move, add="+")
            w.bind("<ButtonRelease-1>", win.drag_end, add="+")
        self.title_lbl.configure(cursor="fleur")
        self.pin_btn = Btn(head, win, "☆", command=self.on_pin, kind="ghost", font=self.f.h3)
        self.pin_btn.configure(padx=6, pady=0)
        self.pin_btn.grid(row=0, column=2, sticky="ne")
        self.side = tk.Frame(head, bg=S)         # 列表排法：主要按鈕放在名字右邊（v0.15.0）
        self.side.grid(row=0, column=3, rowspan=2, sticky="e")
        self.chips = Flow(head, S, hgap=5, vgap=4)
        self.chips.grid(row=1, column=1, columnspan=2, sticky="ew", pady=(3, 0))
        self.tag_lbl = tk.Label(self, text=app.get("tagline", ""), font=self.f.body, bg=S, fg=self.t["sub"],
                                anchor="w", justify="left")
        self.tag_lbl.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(8, 0))
        extra = []
        if app.get("requires"):
            extra.append("需要：" + app["requires"])
        if app.get("disclaimer"):
            extra.append(app["disclaimer"])
        self.extra_lbl = tk.Label(self, text="\n".join(extra), font=self.f.small, bg=S, fg=self.t["muted"],
                                  anchor="w", justify="left")
        if extra:
            self.extra_lbl.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(4, 0))
        self.body = tk.Frame(self, bg=S)
        self.body.grid(row=4, column=0, sticky="ew", padx=PAD, pady=(8, 0))
        self.body.columnconfigure(0, weight=1)
        # 同一列的卡片一樣高：多出來的空間放在說明和按鈕中間，按鈕都貼在卡片底部（v0.15.0）
        self.rowconfigure(5, weight=1)
        self.actions = Flow(self, S)
        self.actions.grid(row=6, column=0, sticky="ew", padx=PAD, pady=(10, 0))
        self.msg = tk.Label(self, text="", font=self.f.small, bg=S, fg=self.t["muted"], anchor="w", justify="left")
        self.msg.grid(row=7, column=0, sticky="ew", padx=PAD, pady=(6, PAD - 4))
        self.recv_line, self.bg_receiving, self.update_btn = "", False, None
        self._fade_job = None
        self.bind("<Configure>", self._on_resize)
        self.bind("<Enter>", lambda e: self.configure(highlightbackground=self.t["accent"]))
        self.bind("<Leave>", lambda e: self.configure(highlightbackground=self.edge()))

    # ---- 尺寸 ----
    def _on_resize(self, e):
        if abs(e.width - self._width) > 2:
            self._width = e.width
            self.queue_fit()

    def queue_fit(self):
        if self.win.defer(("fit", id(self)), self.queue_fit):   # 拖曳改大小中：停下來再換行、換截圖（v0.10.0）
            return
        if self._fit_job is None:
            self._fit_job = self.after_idle(self.fit)

    def destroy(self):
        if self._fit_job is not None:
            try:
                self.after_cancel(self._fit_job)
            except tk.TclError:
                pass
            self._fit_job = None
        if getattr(self, "_msg_job", None) is not None:
            try:
                self.after_cancel(self._msg_job)
            except tk.TclError:
                pass
            self._msg_job = None
        if getattr(self, "_fade_job", None) is not None:
            try:
                self.after_cancel(self._fade_job)
            except tk.TclError:
                pass
            self._fade_job = None
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        super().destroy()

    def draw_band(self):
        """上緣的漸層：軟體的顏色 → 這個風格的顏色。下載、安裝時：已完成的部分是漸層，其餘是淡灰。"""
        c = self.band
        try:
            w = c.winfo_width()
        except tk.TclError:
            return
        if w <= 1:
            return
        t = self.t
        a = self.app.get("color") or t["accent"]
        b = _mix(a, t.get("band", t["accent2"]), 0.75)
        key = (a, b, self.busy, self.stage, self.stage_pct)
        if key == self._band_key and self._band_w > 1:
            if w != self._band_w:            # 只是寬度變了：整條橫向拉長（一次呼叫），不用重畫 32 格（v0.10.0）
                c.scale("all", 0, 0, w / self._band_w, 1)
                self._band_w = w
            return
        self._band_key, self._band_w = key, w
        c.delete("all")
        end = w
        if self.busy:
            end = max(int(w * 0.04), int(w * min(100, self.stage_pct or 0) / 100)) if self.stage else w
            c.create_rectangle(0, 0, w, BAND, fill=t["surface2"], outline=t["surface2"])
        steps = 32
        for i in range(steps):
            x0, x1 = end * i / steps, end * (i + 1) / steps + 1
            col = _mix(a, b, i / (steps - 1)) if not (self.busy and not self.stage) else t["accent"]
            c.create_rectangle(x0, 0, x1, BAND, fill=col, outline=col)

    def fit(self):
        """截圖和文字寬度跟著卡片走：視窗變窄時換行，不會被切掉。"""
        self._fit_job = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        width = self.winfo_width()
        if width <= 1:
            return
        width = min(width, self.win.card_width())   # 卡片被撐寬時，照欄寬重算，下一輪就縮回來
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        pic = self.win.card_picture(self.app["id"])
        if self.win.compact:
            self.thumb.grid_remove()
        elif pic is not None:
            frames = pic.fit(width - 2, int(width * 0.62))
            self.thumb.configure(text="", height=0)
            if self.win.motion_ok() and len(frames) > 1:
                self._anim = looks.Anim(self.thumb, frames, pic.delays,
                                        lambda f: self.thumb.configure(image=f))
            else:                          # 「減少動畫」：只放第一格
                self.thumb.configure(image=frames[0])
                self.thumb.image = frames[0]
            self.thumb.grid(row=1, column=0, sticky="ew")
        elif self.shot_path:
            size = self.win.img.best_size(self.shot_path, width - 2, int(width * 0.63))
            self._shot_waiting = bool(size) and not self.win.shot_in_view(self)
            # 截圖捲進畫面才讀（v0.26.0，改善建議「流暢度」）：還沒看到的先放一樣大的空白，捲到了 HubWindow 再叫 fit()
            img = self.win.img.blank(*size) if self._shot_waiting else \
                self.win.img.best(self.shot_path, width - 2, int(width * 0.63))
            if img is not None:
                self.thumb.configure(image=img, text="")
                self.thumb.grid(row=1, column=0, sticky="ew")
        else:
            self.thumb.configure(image="", text=self.app["name"], font=self.f.h1, fg="#ffffff",
                                 bg=self.app.get("color") or self.t["accent"], height=3,
                                 wraplength=max(120, width - 60))
            self.thumb.grid(row=1, column=0, sticky="ew")
        left = self.winfo_rootx()
        side = self.icon_lbl.winfo_reqwidth() + 10 + self.pin_btn.winfo_reqwidth() + 8
        if self.side.winfo_children():
            # 列表排法：按鈕在名字右邊；很窄、名字會被擠到放不下時，按鈕改放到名字下面一行
            sw = self.side.winfo_reqwidth()
            stacked = width - 2 * PAD - side - sw - 6 < int(200 * self.win.ui_scale())
            if stacked != getattr(self, "_side_stacked", None):
                self._side_stacked = stacked
                if stacked:
                    self.side.grid(row=2, column=0, columnspan=4, rowspan=1, sticky="w", pady=(4, 0))
                else:
                    self.side.grid(row=0, column=3, columnspan=1, rowspan=2, sticky="e", pady=0)
            if not stacked:
                side += sw + 6
        self.title_lbl.configure(wraplength=max(80, width - 2 * PAD - side - 12))
        for w in _descendants(self):
            if w.winfo_class() != "Label" or isinstance(w, Btn) or not getattr(w, "wrap", True) \
                    or w is self.title_lbl:
                continue
            # 區塊左右的留白一樣寬：可用寬度 = 卡片寬 − 2 × 左邊的距離（再留一點邊）
            # 卡片一時被撐得比欄寬還寬時（剛打開、還沒排好），量到的 x 會比欄寬還大 → 換行寬度變 100、整張卡片變成一條很高的字
            # （v0.18.0：150% 時捲動區超過 X 視窗的上限 32767，Linux 直接 BadAlloc）：x 不合理就用預設的留白
            x = (w.winfo_rootx() - left) if w.winfo_ismapped() else PAD + 12
            if not 0 <= x <= width // 3:
                x = PAD + 12
            w.configure(wraplength=max(100, width - 2 * x - 12))
        for fl in [self.chips, self.actions] + [w for w in _descendants(self.body) if isinstance(w, Flow)]:
            fl.reflow()

    # ---- 內容 ----
    def chip(self, text, tone="muted"):
        fg, bg = chip_colors(self.t, tone)
        lbl = tk.Label(self.chips, text=text, font=self.f.chip, fg=fg, bg=bg, padx=8, pady=1)
        lbl.wrap = False
        return self.chips.add(lbl)

    def label(self, parent, text, kind="body", **kw):
        t = self.t
        fg = {"body": t["text"], "sub": t["sub"], "muted": t["muted"], "accent": t["accent"], "warn": t["warn"],
              "owner": t["owner"], "bad": t["bad"], "good": t["good"]}[kind]
        font = kw.pop("font", self.f.small if kind == "muted" else self.f.body)
        return tk.Label(parent, text=text, font=font, fg=fg, bg=parent.cget("bg"), anchor="w", justify="left", **kw)

    def link(self, parent, text, command):
        lbl = self.label(parent, text, "accent", cursor="hand2")
        lbl.bind("<Button-1>", lambda e: command())
        return lbl

    def flow_link(self, parent, text, command):
        """放在一排按鈕裡的連結：不換行、和按鈕垂直置中。"""
        lbl = self.link(parent, text, command)
        lbl.wrap = False
        lbl.configure(pady=6)
        return lbl

    def panel(self, row, tone):
        """有底色的區塊（更新、擁有者、下載中、開啟失敗）。"""
        bg = {"info": self.t["info_bg"], "owner": self.t["owner_bg"], "plain": self.t["surface2"],
              "bad": self.t["bad_bg"]}[tone]
        f = tk.Frame(self.body, bg=bg, padx=12, pady=10)
        f.grid(row=row, column=0, sticky="ew", pady=(6, 2))
        f.columnconfigure(0, weight=1)
        return f

    def refresh(self, v):
        self.v = v
        app = self.app
        for w in self.body.winfo_children():
            w.destroy()
        self.chips.clear()
        self.actions.clear()
        for w in self.side.winfo_children():
            w.destroy()
        self.update_btn = None
        lst = self.win.list_mode                # 列表排法：一行一個（v0.15.0）
        if lst:
            self.tag_lbl.grid_remove()
            self.actions.grid_remove()
            self.msg.grid_configure(pady=(0, 4))
        else:
            self.tag_lbl.grid()
            self.actions.grid()
            self.msg.grid_configure(pady=(6, PAD - 4))
        self.prog = self.prog_lbl = None
        self.pin_btn.configure(text="★" if app["id"] in self.win.pins else "☆")
        pub = v.get("published") or {}
        status = card_status(v)
        self.set_dot(dot_state(v, status))
        compact = self.win.compact          # 精簡排法：只留名字、狀態和按鈕（軟體很多時一眼看完）
        if compact:
            self.extra_lbl.grid_remove()
        elif self.extra_lbl.cget("text"):
            self.extra_lbl.grid()
        # 小標籤
        # 在網站更新的（Tallomi）：Yeep Hub 讀的是這台電腦硬碟上的檔案；比網站上新 = 收更新套用了但還沒發佈（v0.9.1，
        # 使用者看到卡片 v1.81.24、Tallomi 裡 1.81.23、網站 1.81.23 以為互相矛盾）
        # v0.10.0 起每個軟體都看（以前只有 Tallomi）：這台電腦的檔案比已發佈的新 = 收更新套用了、還沒發佈
        ahead = bool(v["installed"] and pub.get("version") and v["is_installed"]
                     and sources.newer(v["installed"], pub["version"])) and not v.get("just_published")
        if v["installed"]:
            self.chip(f"這台電腦 v{v['installed']}" if v["website_only"] else f"v{v['installed']}")
        tone, text = {"update": ("warn", f"有新版 v{pub.get('version')}"), "latest": ("good", "最新"),
                      "missing": ("muted", "還沒裝"), "skipped": ("muted", f"已略過 v{pub.get('version')}"),
                      "paused": ("muted", f"暫停到 {_day(v.get('paused_until'))}"),
                      "dev": ("info", "開發資料夾"), "website": ("info", "在網站更新"),
                      "unknown": ("muted", "還沒檢查"), "local": ("info", "自己加的")}[status]
        if ahead:
            tone, text = "warn", "比網站新・還沒發佈"
        elif v.get("just_published"):              # v0.20.0：剛發佈，網站（GitHub）幾分鐘後才看得到
            tone, text = "info", "剛發佈・網站更新中"
        self.chip(text, tone)
        if has_pending(v):
            self.chip(f"待收 v{v['pending']['version']}", "owner")
        if v.get("queued"):
            self.chip("排隊等網路", "owner")
        if app.get("unofficial"):
            self.chip("非官方", "warn")
        if self.fail:
            self.chip("開啟失敗", "bad")
        if v.get("running"):
            self.chip("開著", "good")
        if self.win.hub.last_offline:
            self.chip("離線", "muted")
        if lst and not (self.busy or self.fail):     # 列表：平常只有一行，忙的時候、開不起來才展開
            self.body.grid_remove()
        else:
            self.body.grid()

        r = 0
        # 下載中（可以取消）
        if self.busy and self.stage:
            p = self.panel(r, "plain")
            r += 1
            self.prog_lbl = self.label(p, self.stage_text or "準備中…", "sub")
            self.prog_lbl.grid(row=0, column=0, sticky="ew")
            self.prog = ttk.Progressbar(p, mode="determinate", maximum=100, style="Hub.Horizontal.TProgressbar")
            self.prog.grid(row=1, column=0, sticky="ew", pady=(6, 0))
            self.prog.configure(value=self.stage_pct or 0)
            if self.cancel is not None and self.stage == "download":
                self.cancel_btn = Btn(p, self.win, "取消下載", command=self.on_cancel, kind="danger")
                self.cancel_btn.grid(row=0, column=1, rowspan=2, sticky="e", padx=(10, 0))
        # 一打開就結束
        if self.fail:
            p = self.panel(r, "bad")
            r += 1
            self.label(p, f"{app['name']} 一打開就結束了（代碼 {self.fail['code']}）", "bad",
                       font=self.f.bold).grid(row=0, column=0, sticky="ew")
            if self.fail.get("tail"):
                self.label(p, self.fail["tail"][-400:], "muted").grid(row=1, column=0, sticky="ew", pady=(4, 0))
            fl = Flow(p, p.cget("bg"))
            fl.grid(row=2, column=0, sticky="ew", pady=(8, 0))
            fl.add(Btn(fl, self.win, "用一般視窗開", command=self.on_open_visible))
            fl.add(Btn(fl, self.win, "看紀錄", command=self.on_show_log))
            fl.add(Btn(fl, self.win, "知道了", command=self.on_clear_fail, kind="ghost"))
        # 即時數據（v0.7.0）：軟體自己在本機寫的小檔（本月支出、最近分析的檔名…），離線也看得到
        data = v.get("data")
        if data:
            r = self.draw_data(r, data, compact)
        # 開著的還是舊的（v0.9.1）：軟體在即時數據寫了正在跑的版本（pid 還活著）、又和硬碟上的檔案不一樣
        # Yeep Hub 自己：一直在背景開著（v0.10.0），收更新／更新後硬碟上的檔案比正在跑的新 → 要真的結束再打開
        if app.get("role") == "hub" and v["installed"] and sources.newer(v["installed"], __version__):
            self.label(self.body, f"開著的 Yeep Hub 是 v{__version__}，這台電腦的檔案已經是 v{v['installed']}："
                                  "「⋯」→「結束 Yeep Hub」再打開才是新版", "warn").grid(row=r, column=0, sticky="ew",
                                                                               pady=(0, 4))
            r += 1
        if v.get("running_old") and not compact:
            self.label(self.body, f"{app['name']} 開著的是 v{v['running_old']}，這台電腦的檔案已經是 v{v['installed']}："
                                  f"關掉 {app['name']} 再打開才會用新的", "warn").grid(row=r, column=0, sticky="ew", pady=(0, 4))
            r += 1
        # 位置
        loc = self.win.hub.display_folder(v["folder"]) or ""
        if compact:
            pass
        elif v["website_only"]:
            cur = "下載和更新在 Tallomi 的網站" + (f"　·　網站上最新 v{pub['version']}（{pub.get('date', '')}）"
                                               if pub.get("version") else "")
            if ahead:
                cur += (f"\n這台電腦有新版 v{v['installed']}，但還沒發佈（網站還是 v{pub.get('version')}），"
                        "同事拿不到：收更新套用了、發佈沒有完成。")
                if not v.get("running_old"):
                    cur += f"{app['name']} 開著的話，裡面顯示的是打開那時候的版本，重開才會換。"
            self.label(self.body, cur, "muted").grid(row=r, column=0, sticky="ew")
            r += 1
            if loc and v["is_installed"]:
                self.label(self.body, loc, "muted").grid(row=r, column=0, sticky="ew")
                r += 1
        elif v["is_installed"]:
            self.label(self.body, loc + ("　·　開發資料夾" if v["dev_folder"] else ""), "muted").grid(
                row=r, column=0, sticky="ew")
            r += 1
            if ahead and not compact:
                self.label(self.body, f"這台電腦有新版 v{v['installed']}，但還沒發佈（main 上還是 v{pub.get('version')}），"
                                      "同事拿不到。", "warn").grid(row=r, column=0, sticky="ew", pady=(2, 0))
                r += 1
        else:
            self.label(self.body, "這台電腦還沒安裝（裝在別的資料夾的話：按「⋯」選資料夾）", "muted").grid(
                row=r, column=0, sticky="ew")
            r += 1
        # 更新
        if v["update"] and v["dev_folder"]:
            self.label(self.body, f"main 上已發佈 v{pub['version']}：開發資料夾用 GitHub Desktop 的 Fetch／Pull",
                       "accent").grid(row=r, column=0, sticky="ew", pady=(6, 0))
            r += 1
        elif status == "update" and not (self.busy and self.stage) and self.win.focus_active():
            # 專注模式：只留一行，不展開更新說明（結束專注後恢復）
            row = tk.Frame(self.body, bg=self.t["surface"])
            row.grid(row=r, column=0, sticky="ew", pady=(4, 0))
            self.label(row, f"有新版 v{pub['version']}（專注中，先不打擾）", "muted").grid(row=0, column=0, sticky="w")
            self.link(row, "現在更新", self.on_update).grid(row=0, column=1, sticky="w", padx=(8, 0))
            r += 1
        elif status == "update" and not (self.busy and self.stage):
            p = self.panel(r, "info")
            r += 1
            # v0.24.0：預設收成一行「有新版 v… → v…　[更新] [▾]　▾ N 條說明」；說明、下載大小、時間點開才展開，
            # 「稍後／先不要這一版／暫停更新 1 週」收進 ▾ 選單（展開時照舊排出來）
            vers = [] if compact else sources.notes_between(pub, v["installed"])
            lines = []
            for ver, _date, ns in vers:
                if len(vers) > 1:
                    lines.append(("head", f"v{ver}"))
                lines += [("item", n) for n in ns]
            n_items = sum(1 for k, _t in lines if k == "item")
            opened = self.notes_open and not compact
            head = tk.Frame(p, bg=p.cget("bg"))
            head.grid(row=0, column=0, sticky="ew")
            head.columnconfigure(0, weight=1)
            self.label(head, f"有新版　v{v['installed'] or '?'} → v{pub['version']}"
                             + (f"　{pub.get('date', '')}" if opened else ""), "accent",
                       font=self.f.h3).grid(row=0, column=0, sticky="ew")
            rr = 1
            if opened:
                if len(vers) > 1:
                    self.label(p, f"這次會跳過 {len(vers) - 1} 版，一起更新到 v{pub['version']}：", "sub").grid(
                        row=rr, column=0, sticky="ew", pady=(4, 0))
                    rr += 1
                # 項目符號後面不放空白：tk 只在空白斷行，中文長句會讓符號自己留在一行
                if lines:
                    text = "\n".join(("　" + t if k == "head" else "・" + t) for k, t in lines)
                    self.label(p, text, "body").grid(row=rr, column=0, sticky="ew", pady=(4, 0))
                    rr += 1
                size = estimate.fmt_bytes(v["download_size"]) if v["download_size"] else "?"
                if v["download_size"] and not v["download_size_exact"]:
                    size = "約 " + size
                lo, hi, basis = v["time"]
                facts = [f"下載 {size}"]
                if v["unpacked_size"]:
                    facts.append(f"裝好約 {estimate.fmt_bytes(v['unpacked_size'])}")
                facts.append(f"時間：{estimate.fmt_range(lo, hi)}")
                self.label(p, "　·　".join(facts), "sub").grid(row=rr, column=0, sticky="ew", pady=(6, 0))
                self.label(p, basis, "muted").grid(row=rr + 1, column=0, sticky="ew")
                rr += 2
            if v["staged"]:
                waiting = self.app["id"] in self.win.hub.install_on_close()
                self.label(p, f"v{v['staged'].get('version')} 已經下載好："
                              + (f"你關掉 {self.app['name']} 之後會在背景自動裝好" if waiting
                                 else "下次從這裡按「開啟」時先更新再開"), "muted").grid(row=rr, column=0, sticky="ew")
                rr += 1
            fl = Flow(p, p.cget("bg"))
            fl.grid(row=rr, column=0, sticky="ew", pady=(6 if not opened else 8, 0))
            self.update_btn = fl.add(Btn(fl, self.win, "更新", command=self.on_update, kind="primary"))
            if self.busy:
                self.update_btn.off("正在忙：等這個動作做完")
            if opened:
                fl.add(Btn(fl, self.win, "稍後", command=self.on_later))
                fl.add(Btn(fl, self.win, "先不要這一版", command=self.on_skip))
                fl.add(Btn(fl, self.win, "暫停更新 1 週", command=self.on_pause))
                fl.add(self.flow_link(fl, "▴ 收起", self.toggle_notes))
            else:
                self.later_btn = fl.add(Btn(fl, self.win, "▾", command=self.update_menu))
                if not compact:
                    fl.add(self.flow_link(fl, f"▾ {n_items} 條說明" if n_items else "▾ 看大小和時間", self.toggle_notes))
        elif status in ("skipped", "paused"):
            row = tk.Frame(self.body, bg=self.t["surface"])
            row.grid(row=r, column=0, sticky="ew", pady=(4, 0))
            if status == "skipped":
                self.label(row, f"先不要 v{pub['version']}", "muted").grid(row=0, column=0, sticky="w")
                self.link(row, "取消", self.on_unskip).grid(row=0, column=1, sticky="w", padx=(8, 0))
            else:
                self.label(row, f"v{pub['version']} 暫停到 {_day(v['paused_until'])}", "muted").grid(
                    row=0, column=0, sticky="w")
                self.link(row, "恢復更新", self.on_unpause).grid(row=0, column=1, sticky="w", padx=(8, 0))
            r += 1
        rb = v.get("rollback")
        if rb and not v["dev_folder"] and not compact:
            backs = v.get("backups") or [rb]
            if len(backs) > 1:         # 留了好幾版（v0.16.0）：選要回到哪一版
                vers = "、".join("v" + b["version"] for b in backs if b.get("version"))
                text = (f"↶ 還原到以前的版本（留了 {len(backs)} 版{('：' + vers) if vers else ''}，"
                        f"多佔 {estimate.fmt_bytes(sum(b.get('bytes', 0) for b in backs))}）")
            else:
                text = (f"↶ 還原上一版{(' v' + rb['version']) if rb.get('version') else ''}"
                        f"（保留上一版多佔 {estimate.fmt_bytes(rb.get('bytes', 0))}）")
            self.link(self.body, text, self.on_rollback).grid(row=r, column=0, sticky="ew", pady=(4, 0))
            r += 1
        # 擁有者
        self.receive_btn = None
        self.receive_log_btn = None
        self.ask_btn = None
        if v.get("owner"):
            pend = v.get("pending")
            if has_pending(v):
                p = self.panel(r, "owner")
                r += 1
                ci = {"success": "✓", "failure": "✗", "running": "…", "none": "？", "no_cloud": "!"}.get(
                    pend.get("ci_state"), "？")
                stack = v.get("pending_stack") or []
                many = f"（疊了 {len(stack)} 版：v{stack[0]} → v{stack[-1]}，收一次就好）" if len(stack) > 1 else ""
                self.label(p, f"Claude 準備好 v{pend['version']}{many}　雲端測試 {ci} {pend.get('ci_text', '')}", "owner",
                           font=self.f.bold).grid(row=0, column=0, sticky="ew")
                lo, hi, basis = v.get("receive_time") or (None, None, "")
                note = v.get("receive_note") or ""
                if lo is not None:
                    note = (note + "　" if note else "") + f"時間：{estimate.fmt_range(lo, hi)}（{basis}）"
                if v.get("receive_last") and not v.get("receive_busy"):
                    note = (note + "\n" if note else "") + "上次收更新：" + v["receive_last"]
                if note and not compact:
                    self.label(p, note, "muted").grid(row=1, column=0, sticky="ew", pady=(4, 0))
                # 這一版改了什麼（worklog 那一段）：直接在卡片上看，不用另外開「版本紀錄」（v0.6.0）
                wl = pend.get("worklog") or {}
                pts = [] if compact else list(wl.get("points") or [])
                rr = 2
                if wl.get("title") and not compact:
                    self.label(p, wl["title"], "body", font=self.f.bold).grid(row=rr, column=0, sticky="ew",
                                                                             pady=(6, 0))
                    rr += 1
                if pts:
                    shown = pts if self.owner_notes_open else pts[:3]
                    self.label(p, "\n".join("・" + x for x in shown), "body").grid(row=rr, column=0, sticky="ew",
                                                                                 pady=(2, 0))
                    rr += 1
                    if len(pts) > 3:
                        self.link(p, "▴ 收起" if self.owner_notes_open else f"▾ 還有 {len(pts) - 3} 點",
                                  self.toggle_owner_notes).grid(row=rr, column=0, sticky="w")
                        rr += 1
                q = v.get("queued")
                if q:
                    qr = tk.Frame(p, bg=p.cget("bg"))
                    qr.grid(row=rr, column=0, sticky="ew", pady=(6, 0))
                    self.label(qr, f"已排隊（{_when(q.get('at'))}）：連上網路後打開 Yeep Hub 會提醒你一鍵收", "owner").grid(
                        row=0, column=0, sticky="w")
                    self.link(qr, "取消排隊", self.on_unqueue).grid(row=0, column=1, sticky="w", padx=(8, 0))
                    rr += 1
                fail = v.get("receive_fail")
                if fail and not v.get("receive_busy"):
                    # 上次收這一版沒發佈（v0.10.0）：原因和下一步直接寫在卡片上，不用再截圖
                    why = fail.get("why") or {}
                    self.label(p, f"上次收更新（{fail.get('when') or '?'}）沒有發佈：{why.get('title', '原因不明')}", "bad",
                               font=self.f.bold).grid(row=rr, column=0, sticky="ew", pady=(8, 0))
                    rr += 1
                    if why.get("next"):
                        self.label(p, "下一步：" + why["next"], "body").grid(row=rr, column=0, sticky="ew", pady=(2, 0))
                        rr += 1
                fl = Flow(p, p.cget("bg"))
                fl.grid(row=rr, column=0, sticky="ew", pady=(8, 0))
                self.receive_btn = fl.add(Btn(fl, self.win, "再收一次" if fail else "收更新", command=self.on_receive,
                                              kind="owner"))
                self.ask_btn = None
                if not v.get("can_receive") and not self.busy and pend.get("ci_state") != "running":
                    # v0.31.0：收不了 → 一鍵把原因（和紀錄）複製起來，貼到那個軟體的對話
                    self.ask_btn = fl.add(Btn(fl, self.win, "複製給那個對話", command=self.on_copy_ask))
                if self.busy:
                    self.receive_btn.off("正在收更新" if self.bg_receiving else "正在忙：等這個動作做完")
                elif not v.get("can_receive"):
                    self.receive_btn.off(self.receive_reason(v))
                self.receive_log_btn = None
                if fail and not self.busy:
                    self.receive_log_btn = fl.add(Btn(fl, self.win, "看紀錄", command=self.on_receive_log))
                if self.busy and getattr(self, "bg_receiving", False):     # 背景收更新中（v0.13.0）
                    fl.add(Btn(fl, self.win, "看進度", command=self.on_receive_progress))
            elif not compact:
                when = _when(v.get("pending_at"))
                txt = "擁有者：目前沒有 Claude 準備好、還沒收的版本" + (f"（{when} 查的）" if when else "")
                if v.get("receive_busy") or v.get("receive_last"):       # 兩邊收更新互相提醒（v0.9.0）
                    txt += "\n" + (v["receive_busy"] or "上次收更新：" + v["receive_last"])
                self.label(self.body, txt, "muted").grid(row=r, column=0, sticky="ew", pady=(4, 0))
                r += 1
        entry_notes = [f"{e['label']}：{e['note']}" for e in app.get("entries", []) if e.get("note")]
        if entry_notes and not compact:
            self.label(self.body, "\n".join(entry_notes), "muted").grid(row=r, column=0, sticky="ew", pady=(4, 0))
            r += 1
        # 按鈕。每張卡片只有一顆主要按鈕（實心色）：有新版時是「更新」，「開啟」就變成外框（v0.15.0）
        self.open_btn = None
        main = self.main_action(v)
        host = self.side if lst else self.actions
        put = (lambda b: (b.pack(side="left", padx=(6, 0)), b)[1]) if lst else self.actions.add
        if lst:
            if main == "update":
                self.update_btn = put(Btn(host, self.win, "更新", command=self.on_update, kind="primary"))
                if self.busy:
                    self.update_btn.off("正在忙：等這個動作做完")
            elif main == "receive":
                self.receive_btn = put(Btn(host, self.win, "收更新", command=self.on_receive, kind="owner"))
                if self.busy:
                    self.receive_btn.off("正在收更新" if self.bg_receiving else "正在忙：等這個動作做完")
                elif not v.get("can_receive"):
                    self.receive_btn.off(self.receive_reason(v))
            elif main == "install":
                b = put(Btn(host, self.win, "安裝到…", command=self.on_install_new, kind="primary"))
                if not pub:
                    b.off("還沒查到已發佈的版本：先按上面的「檢查更新」")
                elif self.busy:
                    b.off("正在忙：等這個動作做完")
            elif main == "website":
                put(Btn(host, self.win, "前往網站", kind="primary",
                        command=lambda: webbrowser.open(app["published"]["website"])))
        if app.get("role") != "hub" and (not lst or main in ("open", "update", "receive")):
            self.open_btn = put(Btn(host, self.win, "開啟", command=self.on_open,
                                    kind="primary" if main == "open" else "secondary"))
            if self.busy:
                self.open_btn.off("正在忙：等這個動作做完")
            elif not v["is_installed"]:
                self.open_btn.off("這台電腦還沒安裝")
            if not lst and not v["is_installed"] and not v["website_only"]:
                b = self.actions.add(Btn(self.actions, self.win, "安裝到…", command=self.on_install_new,
                                         kind="primary" if main == "install" else "secondary"))
                if not pub:
                    b.off("還沒查到已發佈的版本：先按上面的「檢查更新」")
                elif self.busy:
                    b.off("正在忙：等這個動作做完")
        if lst:
            self.more_btn = put(Btn(host, self.win, "⋯", command=self.on_more, kind="ghost"))
            self.update_btn_progress()
            self.draw_band()
            self.queue_fit()
            return
        ctx = None
        for a in self.win.hub.actions(app):            # yeep.json 和外掛加的按鈕（v0.7.0）
            label = a["label"]
            if "{" in label:                            # {sample} 這種：顯示現在的值（v0.8.0）
                from . import plugins as PL
                ctx = ctx if ctx is not None else self.win.hub.action_context(app)
                try:
                    shown, miss = PL.fill({"label": label}, ctx)
                    label = shown["label"] if not miss else PL.PLACEHOLDER.sub(
                        lambda m: CTX_NAMES.get(m.group(1), m.group(1)), label)
                except PL.PluginError:
                    pass
            b = Btn(self.actions, self.win, ("↗ " if a.get("url") else "▤ ") + label, kind="chip",
                    command=lambda a=a: self.win.run_action(self, a))
            self.actions.add(b)
        if v["website_only"]:
            self.actions.add(Btn(self.actions, self.win, "前往 Tallomi 網站",
                                 command=lambda: webbrowser.open(app["published"]["website"])))
        for e in app.get("entries", []):
            if e.get("url"):
                self.actions.add(Btn(self.actions, self.win, e["label"], command=lambda u=e["url"]: webbrowser.open(u)))
        self.more_btn = self.actions.add(Btn(self.actions, self.win, "⋯ 更多", command=self.on_more, kind="ghost"))
        self.update_btn_progress()
        self.draw_band()
        self.queue_fit()

    def main_action(self, v=None):
        """這張卡片現在的主要按鈕：update／receive／install／website／open（v0.15.0）。"""
        v = v or self.v
        app = self.app
        if card_status(v) == "update" and not v["dev_folder"]:
            return "update"
        if v.get("owner") and has_pending(v):
            return "receive" if self.win.list_mode else "open"
        if not v["is_installed"]:
            if v["website_only"]:
                return "website"
            return "install" if app.get("role") != "hub" else "open"
        return "open"

    def on_copy_ask(self):
        text = self.win.hub.ask_text(self.app["id"])
        if not text:
            return ""
        try:
            self.win.root.clipboard_clear()
            self.win.root.clipboard_append(text)
        except tk.TclError:
            return ""
        self.say(f"已複製：貼到 {self.app['name']} 的對話就好")
        return text

    def receive_reason(self, v=None):
        """收更新按鈕為什麼不能按（滑鼠移上去看得到，v0.15.0）。"""
        v = v or self.v or {}
        pend = v.get("pending") or {}
        return (v.get("receive_busy") or v.get("receive_note")
                or ("雲端測試還在跑，跑完就能收" if pend.get("ci_state") == "running" else "")
                or ("雲端測試沒有通過：" + (pend.get("ci_text") or "") if pend.get("ci_state") == "failure" else "")
                or "現在收不了：按「⋯」→「收更新前檢查」看原因")

    def receive_left(self, now=None):
        """收更新大約還要多久（v0.16.0）：用這台電腦最近 5 次的中位數，沒有紀錄就用雲端測試的時間估。"""
        t0 = getattr(self, "recv_t0", None)
        if not t0:
            return ""
        hist = self.win.hub.store.timings(self.app["id"], "receive_s")
        lo, hi, _basis = (self.v or {}).get("receive_time") or (None, None, "")
        exp = estimate.expected(hist, ((lo + hi) / 2) if lo and hi else None)
        return estimate.remaining_text(exp, (now or time.time()) - t0)

    def update_btn_progress(self):
        """按鈕自己顯示進度（v0.15.0）：下載、安裝時是「開啟」那顆，背景收更新時是「收更新」那顆。"""
        if self.busy and self.stage and self.open_btn is not None:
            word = "下載中" if self.stage == "download" else "安裝中"
            self.open_btn.set_progress(self.stage_pct, f"{word} {int(self.stage_pct or 0)}%")
        elif self.open_btn is not None:
            self.open_btn.set_progress(None)
        if self.busy and self.bg_receiving and self.receive_btn is not None:
            m = re.search(r"(?<![\d/])(\d{1,2})\s*[/／]\s*(\d{1,2})(?![\d/])", self.recv_line or "")
            if m and int(m.group(2)):
                a, b = int(m.group(1)), int(m.group(2))
                self.receive_btn.set_progress(100.0 * min(a, b) / b, f"收更新中 {a}/{b}")
            else:
                self.receive_btn.set_progress(3, "收更新中…")

    def fade_in(self, steps=6, ms=40):
        """新出現的卡片：外框從主題色淡回平常的顏色（Tk 沒有半透明，只能做到這樣；v0.15.0）。「減少動畫」、休眠、專注時不跑。"""
        if not self.win.motion_ok():
            return False
        if self._fade_job is not None:
            try:
                self.after_cancel(self._fade_job)
            except tk.TclError:
                pass
        a, b = self.t["accent"], self.t["border"]

        def step(i):
            self._fade_job = None
            try:
                if not self.winfo_exists():
                    return
                self.configure(highlightbackground=_mix(a, b, i / steps))
                if i < steps:
                    self._fade_job = self.after(ms, lambda: step(i + 1))
            except tk.TclError:
                pass
        step(0)
        return True

    def status(self, v=None):
        return card_status(v or self.v)

    def draw_data(self, r, data, compact=False):
        """即時數據那一塊：幾個「標籤 值」小方塊＋一行說明＋多久以前。"""
        t = self.t
        box = tk.Frame(self.body, bg=t["surface"])
        box.grid(row=r, column=0, sticky="ew", pady=(2, 4))
        box.columnconfigure(0, weight=1)
        fl = Flow(box, t["surface"], hgap=6, vgap=6)
        fl.grid(row=0, column=0, sticky="ew")
        tones = {"good": (t["good"], t["good_bg"]), "warn": (t["warn"], t["warn_bg"]), "bad": (t["bad"], t["bad_bg"]),
                 "info": (t["accent"], t["info_bg"])}
        for label, value, tone in data["items"]:
            fg, bg = tones.get(tone, (t["text"], t["surface2"]))
            cell = tk.Frame(fl, bg=bg, padx=10, pady=4)
            lb = tk.Label(cell, text=label, font=self.f.small, fg=t["muted"] if not tone else fg, bg=bg, anchor="w")
            lb.wrap = False
            lb.grid(row=0, column=0, sticky="w")
            vl = tk.Label(cell, text=value, font=self.f.h3, fg=fg, bg=bg, anchor="w")
            vl.wrap = False
            vl.grid(row=1, column=0, sticky="w")
            fl.add(cell)
        when = ("舊資料・" if data.get("stale") else "") + (_ago(data.get("updated")) or "")
        line = "　·　".join(x for x in (data.get("line") if not compact else "", when) if x)
        if line:
            self.label(box, line, "muted").grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.data_box = box
        return r + 1

    def toggle_notes(self):
        self.notes_open = not self.notes_open
        self.refresh(self.v)

    UPDATE_MENU = (("稍後", "on_later"), ("先不要這一版", "on_skip"), ("暫停更新 1 週", "on_pause"))

    def update_menu_items(self):
        """「更新」旁邊 ▾ 的選項（v0.24.0）：[(字, 動作)]。"""
        return [(text, getattr(self, fn)) for text, fn in self.UPDATE_MENU]

    def update_menu(self):
        m = tk.Menu(self, tearoff=0)
        for text, fn in self.update_menu_items():
            m.add_command(label=text, command=fn)
        w = getattr(self, "later_btn", None) or self
        try:
            m.tk_popup(w.winfo_rootx(), w.winfo_rooty() + w.winfo_height())
        finally:
            m.grab_release()

    def toggle_owner_notes(self):
        self.owner_notes_open = not self.owner_notes_open
        self.refresh(self.v)

    def on_unqueue(self):
        self.win.hub.unqueue_receive(self.app["id"])
        self.say("已取消排隊")
        self.win.after_change(self)
        self.win.check_queue()

    DOT_COLORS = {"ok": "good", "update": "accent", "receive": "owner", "fix": "warn"}

    def set_dot(self, state):
        self.dot_state = state
        try:
            if state is None:
                self.dot.place_forget()
                return
            self.dot.itemconfigure(self.dot_id, fill=self.t[self.DOT_COLORS[state]])
            self.dot.place(in_=self.icon_lbl, relx=1.0, rely=1.0, x=3, y=3, anchor="se")
            self.dot.lift()
        except tk.TclError:
            pass

    def edge(self):
        """外框的顏色：用方向鍵選到的那張是主題色（v0.32.0）。"""
        return self.t["accent"] if self.win.kb_aid == self.app["id"] else self.t["border"]

    MSG_SETTLE_MS = 10 * 60 * 1000

    def say(self, text, error=False):
        self.msg.configure(text=text, fg=self.t["bad"] if error else self.t["muted"])
        # v0.30.0：訊息放 10 分鐘後收成一行淡字（舊訊息不要一直佔位置）；一則訊息只排一次、卡片關掉時取消
        if getattr(self, "_msg_job", None) is not None:
            try:
                self.after_cancel(self._msg_job)
            except tk.TclError:
                pass
            self._msg_job = None
        if text:
            try:
                self._msg_job = self.after(self.MSG_SETTLE_MS, self.settle_msg)
            except tk.TclError:
                pass

    def settle_msg(self):
        self._msg_job = None
        if self.busy or self.bg_receiving:             # 還在跑的不動
            return False
        text = str(self.msg.cget("text"))
        first = text.splitlines()[0] if text else ""
        if len(first) > 40:
            first = first[:39] + "…"
        self.msg.configure(text=first, fg=self.t.get("faint", self.t["muted"]))
        return True

    def set_busy(self, on, text=""):
        self.busy = on
        if not on:
            self.stage, self.cancel, self.stage_pct, self.stage_text = None, None, 0, ""
            self.activity = None
        if text:
            self.say(text)
        self.refresh(self.win.hub.view(self.app))
        self.win.island_changed()

    def start_stage(self, stage, cancel=None):
        self.stage, self.cancel, self.stage_pct, self.stage_text = stage, cancel, 0, ""
        self.refresh(self.win.hub.view(self.app))
        self.win.island_changed()

    def progress(self, stage, done, total):
        if stage != self.stage:
            self.stage = stage
            self.refresh(self.win.hub.view(self.app))
        pct = (done / total * 100) if total else 0
        self.stage_pct = pct if stage == "install" else min(pct, 99)
        self.stage_text = (("下載中 " + estimate.fmt_bytes(done) + (f" / {estimate.fmt_bytes(total)}" if total else ""))
                           if stage == "download" else f"安裝中 {done}/{total} 個檔案（這一步很快，不能取消）")
        try:
            self.prog.configure(value=self.stage_pct)
            self.prog_lbl.configure(text=self.stage_text)
        except (AttributeError, tk.TclError):
            pass
        self.update_btn_progress()
        self.draw_band()
        self.win.island_changed()

    # ---- 按鈕 ----
    def on_open(self):
        if self.open_btn is not None and not self.open_btn.instate(["disabled"]):
            self.win.open_app(self)

    def on_open_visible(self):
        try:
            self.win.hub.open_visible(self.app["id"])
            self.say("已用一般視窗打開：錯誤訊息會留在那個視窗裡")
        except Exception as e:  # noqa: BLE001
            self.say(f"打不開：{e}", error=True)

    def on_show_log(self):
        info = self.win.hub.last_log(self.app["id"])
        if info is None:
            self.say("還沒有開啟紀錄（從 Yeep Hub 打開過一次之後才有）")
            return None
        return LogDialog(self.win, self.app, info)

    def on_rename(self):
        cur = self.app["name"]
        orig = self.app.get("orig_name", cur)
        name = ask_text(self.win, f"{orig} 要叫什麼？", "只改這台電腦上 Yeep Hub 顯示的名字（軟體本身不會變）；空白 = 用回原本的名字。",
                        cur, max_len=self.win.hub.NAME_MAX)
        if name is None:
            return
        self.win.hub.rename(self.app["id"], name)
        self.win.rebuild()

    def on_choose_icon(self):
        path = filedialog.askopenfilename(title=f"{self.app['name']} 的圖示（正方形的 PNG、GIF 最好看）",
                                          filetypes=media.FILETYPES)
        if not path:
            return
        try:
            dest = media.import_picture(path, self.win.hub.data_dir, f"icon-{self.app['id']}")
        except media.MediaError as e:
            messagebox.showinfo(self.win.hub.name, str(e), parent=self.win.root)
            return
        self.win.hub.set_icon(self.app["id"], dest)
        self.win.rebuild()

    def on_clear_icon(self):
        media.forget(self.win.hub.data_dir, f"icon-{self.app['id']}")
        self.win.hub.set_icon(self.app["id"], None)
        self.win.rebuild()

    def on_clear_name(self):
        self.win.hub.rename(self.app["id"], "")
        self.win.rebuild()

    def on_launch_args(self):
        hub = self.win.hub
        cur = hub.launch_args(self.app["id"])
        text = ask_text(self.win, f"{self.app['name']} 的啟動參數",
                        "從 Yeep Hub 打開時，接在啟動檔後面的參數（一行，用空白分開；有空白的參數用 \"雙引號\" 包起來）。"
                        "不知道要填什麼就留空。打不開時可以在「⋯」→「看完整的開啟紀錄」看原因。",
                        cur, max_len=hub.ARGS_MAX)
        if text is None:
            return
        try:
            saved = hub.set_launch_args(self.app["id"], text)
        except Exception as e:  # noqa: BLE001
            messagebox.showinfo(hub.name, str(e), parent=self.win.root)
            return
        self.say(f"啟動參數：{saved}" if saved else "不加啟動參數")
        self.win.after_change(self)

    def on_clear_fail(self):
        self.fail = None
        self.refresh(self.win.hub.view(self.app))

    def on_cancel(self):
        if self.cancel is not None:
            self.cancel.set()
            self.say("取消中…")

    def on_pin(self):
        self.win.hub.toggle_pin(self.app["id"])
        self.win.pins = self.win.hub.pins()
        self.pin_btn.configure(text="★" if self.app["id"] in self.win.pins else "☆")
        self.win.draw_dock()
        self.win.layout()

    def on_update(self):
        self.win.start_update(self)

    def on_later(self):
        self.win.hub.snooze(self.app["id"])
        self.say("這次先不更新；下次打開 Yeep Hub 會再提醒")
        self.win.after_change(self)

    def on_skip(self):
        ver = (self.v.get("published") or {}).get("version")
        self.win.hub.skip(self.app["id"], ver)
        self.say(f"先不要 v{ver}；有更新的版本時會再提醒")
        self.win.after_change(self)

    def on_pause(self):
        until = self.win.hub.pause(self.app["id"])
        self.say(f"暫停更新到 {_day(until)}；之後有新版會再提醒，想早點更新按「恢復更新」")
        self.win.after_change(self)

    def on_unpause(self):
        self.win.hub.unpause(self.app["id"])
        self.win.after_change(self)

    def on_unskip(self):
        self.win.hub.unskip(self.app["id"])
        self.win.after_change(self)

    def on_rollback(self):
        self.win.start_rollback(self)

    def on_receive(self):
        self.win.start_receive(self)

    def on_receive_progress(self):
        """背景收更新的進度：跟著更新的紀錄視窗（v0.13.0）。"""
        from . import receivelog as RL
        info = {"path": RL.tail_path(self.app["id"]), "text": "",
                "info": f"v{((self.v or {}).get('pending') or {}).get('version') or '?'}　背景收更新中"}
        return LogDialog(self.win, self.app, info, kind="receive", live=True)

    def on_receive_log(self):
        """收更新視窗最後幾行（v0.10.0）。"""
        hub = self.win.hub
        tail = hub.receive_tail(self.app["id"])
        fail = (self.v or {}).get("receive_fail") or hub.receive_fail(self.app["id"]) or {}
        why = fail.get("why") or {}
        head = (f"{fail.get('when') or ''}　v{fail.get('version') or '?'}　沒有發佈：{why.get('title', '')}"
                + (f"\n下一步：{why['next']}" if why.get("next") else "")) if fail else ""
        from . import receivelog as RL
        info = {"path": RL.tail_path(self.app["id"]), "text": "\n".join(tail), "info": head.strip()}
        return LogDialog(self.win, self.app, info, kind="receive")

    def more_items(self):
        """「⋯ 更多」選單的項目：[(文字, 動作)]，None 是分隔線。"""
        v = self.v or {}
        items = []
        if self.app.get("role") != "hub":
            items.append(("換資料夾…" if v.get("is_installed") else "已經裝了：選資料夾…", self.on_choose_folder))
        if v.get("folder") and os.path.isdir(v["folder"]):
            items.append(("打開資料夾", lambda: open_path(v["folder"])))
        if v.get("rollback") and not v.get("dev_folder"):
            items.append(("還原上一版…", self.on_rollback))
        if v.get("skipped"):
            items.append(("取消「先不要這一版」", self.on_unskip))
        if v.get("paused_until"):
            items.append((f"恢復更新（暫停到 {_day(v['paused_until'])}）", self.on_unpause))
        elif self.app.get("role") != "hub" and v.get("is_installed") and not v.get("dev_folder"):
            items.append(("暫停更新 1 週", self.on_pause))
        items += [None, ("改名字…", self.on_rename)]
        if self.app.get("orig_name"):
            items.append((f"用回原本的名字（{self.app['orig_name']}）", self.on_clear_name))
        items.append(("換圖示…（PNG、GIF）", self.on_choose_icon))
        if self.app.get("icon_file"):
            items.append(("用回原本的圖示", self.on_clear_icon))
        items.append(("換卡片圖片…（PNG、GIF）", self.on_choose_picture))
        if self.win.hub.ui_get("card_pics", {}).get(self.app["id"]):
            items.append(("用回軟體截圖", self.on_clear_picture))
        if self.app.get("role") != "hub":
            args = self.win.hub.launch_args(self.app["id"])
            items += [None, ("啟動參數…" + (f"（{args[:20]}{'…' if len(args) > 20 else ''}）" if args else ""),
                             self.on_launch_args),
                      ("看完整的開啟紀錄", self.on_show_log), ("用一般視窗開（看得到錯誤訊息）", self.on_open_visible)]
        hidden = self.app["id"] in (self.win.hub.ui_get("card_data_hidden") or [])
        if v.get("data") or hidden:
            items.append(("顯示卡片上的數據" if hidden else "隱藏卡片上的數據（例如分享螢幕時）",
                          lambda: self.win.toggle_card_data(self.app["id"], hidden)))
        if self.app.get("repo"):
            items += [None, ("在 GitHub 上看", lambda: webbrowser.open(f"https://github.com/{self.app['repo']}"))]
        items.append(("這個軟體的動態", lambda: self.win.open_activity(self.app["id"])))
        hand = self.win.hub.handoffs(self.app["id"])     # 帶著現在的資料打開別的軟體（v0.17.0）
        if hand:
            items.append(None)
            for to, name, ctx in hand:
                items.append((f"用 {name} 打開（{'、'.join(f'{k} {v}' for k, v in ctx.items())}）",
                              lambda to=to, ctx=ctx: self.win.handoff(self.app["id"], to, ctx)))
        if self.app.get("role") != "hub":               # 一鍵打開一組軟體（v0.16.0）
            items += [None, ("加入一鍵組合…", lambda: self.win.ask_add_to_set(self.app["id"]))]
            for name in self.win.hub.sets_of(self.app["id"]):
                items.append((f"從組合「{name}」拿掉", lambda n=name: (self.win.hub.remove_from_set(n, self.app["id"]),
                                                               self.win.draw_dock())))
        items += [None, ("往前移一格（自訂順序）", lambda: self.win.nudge_card(self.app["id"], -1)),
                  ("往後移一格（自訂順序）", lambda: self.win.nudge_card(self.app["id"], 1))]
        if self.app.get("local"):
            items += [None, ("拿掉這張卡片（資料夾裡的東西不動）", self.on_remove_local)]
        return items

    def on_remove_local(self):
        if messagebox.askokcancel(self.win.hub.name, f"拿掉「{self.app['name']}」這張卡片？\n"
                                  "只是不顯示在 Yeep Hub 裡，資料夾裡的東西都不會動。之後想加回來：「⋯」→「加入既有資料夾」。",
                                  parent=self.win.root):
            self.win.hub.remove_local(self.app["id"])
            self.win.rebuild()

    def on_more(self):
        m = tk.Menu(self, tearoff=0)
        for it in self.more_items():
            if it is None:
                m.add_separator()
            else:
                m.add_command(label=it[0], command=it[1])
        try:
            m.tk_popup(self.more_btn.winfo_rootx(), self.more_btn.winfo_rooty() + self.more_btn.winfo_height())
        finally:
            m.grab_release()

    def on_choose_picture(self):
        path = filedialog.askopenfilename(title=f"{self.app['name']} 的卡片圖片", filetypes=media.FILETYPES)
        if path:
            err = self.win.set_card_picture(self.app["id"], path)
            if err:
                messagebox.showinfo(self.win.hub.name, err, parent=self.win.root)

    def on_clear_picture(self):
        self.win.set_card_picture(self.app["id"], None)

    def on_choose_folder(self):
        d = filedialog.askdirectory(title=f"{self.app['name']} 裝在哪個資料夾？", mustexist=True)
        if d:
            self.win.hub.set_folder(self.app["id"], d)
            self.win.after_change(self)

    def on_install_new(self):
        parent = filedialog.askdirectory(title=f"要把 {self.app['name']} 裝在哪個資料夾裡？", mustexist=True)
        if not parent:
            return
        folder = self.win.hub.default_new_folder(self.app, parent)
        if not messagebox.askokcancel(self.win.hub.name, f"安裝到：\n{folder}", parent=self.win.root):
            return
        self.win.start_update(self, folder=folder, new=True)


class DockTile(tk.Frame):
    """「常用」列的一格：左邊一條軟體顏色、圖示、名字、狀態點。點一下打開；右鍵可以排順序、取消釘選。"""

    def __init__(self, master, win, app, name_px=200, sub="", shelf="pins", note=""):
        t = win.t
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
            self.sub_lbl = tk.Label(self, text=looks.clip_text(win.f.small, sub, name_px), font=win.f.small,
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
            w.bind("<Enter>", lambda e: self.configure(highlightbackground=self.win.t["accent"]))
            w.bind("<Leave>", lambda e: self.configure(highlightbackground=self.win.t["border"]))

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
            self.win.dock_open(self.app["id"])

    def on_menu(self, e=None):
        m = tk.Menu(self, tearoff=0)
        aid = self.app["id"]
        m.add_command(label="打開", command=lambda: self.win.dock_open(aid))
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


# ---------------------------------------------------------------------------
# 主視窗
# ---------------------------------------------------------------------------
class HubWindow:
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
        root.geometry("1100x760")
        root.minsize(560, 420)
        textfix.install(root)
        self.f = Fonts(root)
        self.dark_probe = system_dark             # 測試可以換掉
        self._tip = None
        self.settings_dlg = None
        self.rollback_dlg = None
        self._shown = None
        self._load_view_prefs()
        self.sort = hub.ui_get("sort", "used")
        self.filter = "all"
        self.pins = hub.pins()
        self.kb_aid = None                         # 方向鍵選到的卡片（v0.32.0）
        self.search = tk.StringVar(root)
        self.search.trace_add("write", lambda *a: self.layout())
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
        self.palette = self.versions_dlg = None
        self.hotkey = None              # Ctrl+Alt+Y（只有 Windows、只在 Yeep Hub 開著時；hotkey.py）
        self._focus_job = None          # 專注模式到時間自動結束（只排一次，不輪詢）
        self.log_dlgs = []
        self._idle_job = self._data_job = None     # 閒置休眠、視窗回到前面時讀即時數據（v0.7.0）
        self._job_chain = None                     # 一個一個收：收完一個、稍等再接下一個（v0.9.0）
        self._batch, self._batch_total = [], 0     # 一次選好要收的（v0.9.0）
        self.receive_dlg = None
        self._dpi_job = None                       # 換螢幕查縮放（v0.8.0）
        self._mark_job = None                      # 另一邊正在收更新時，每 10 秒看一次紀錄檔（收完就停，v0.9.0）
        self._pub_job = None                       # 剛發佈：2、5、10 分鐘後再查一次網站（v0.20.0）
        self.dpi_finder = window_dpi
        self._receive_chain = False
        self.sleeping = False
        self.minibar = self.plugins_dlg = self.activity_dlg = self.health_dlg = None
        self.check_dlg = None                      # 收更新前檢查（v0.9.1）
        self.summary_dlg = None                    # 一個一個收的總結（v0.10.0）
        self.on_quit = None                        # 真的結束時（main 停掉「只開一個」的伺服器）
        self.tray = None                           # 右下角的小圖示（v0.11.0，Windows；main 放上去）
        self._last_note = None                     # 最近一個通知說的是哪個軟體（點了通知就跳過去，v0.13.0）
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
    def build(self):
        self.t = t = THEMES[self.theme]
        try:                                     # v0.18.0：開著「其他軟體跟著 Yeep Hub 的外觀」→ 換外觀時一起寫共用設定（一樣就不寫）
            self.hub.push_look(self.theme == "dark")
        except Exception:  # noqa: BLE001
            pass
        self._stop_header_anim()
        if self.island is not None:
            self.island.stop()
        for w in self.root.winfo_children():
            w.destroy()
        self.cards, self.sections = {}, {}
        self.root.configure(bg=t["bg"])
        self._style()
        # 整個畫面（標題列、篩選、卡片）都在可以捲動的區域裡：視窗再矮也不會把卡片擠不見
        self.scroll = ScrollFrame(self.root, self)
        self.scroll.grid(row=0, column=0, sticky="nsew")
        self.scroll.on_view = self._lazy_shots_soon
        self.inner = self.scroll.inner
        self.inner.columnconfigure(0, weight=1)
        # 漸層標題列
        self.header = tk.Canvas(self.inner, highlightthickness=0, bd=0, width=1, height=150, bg=t["grad"][0])
        self.header.grid(row=0, column=0, sticky="ew")
        self.header.bind("<Configure>", lambda e: self._queue_header())
        self.island = looks.Island(self.header, self.f.bold, self.f.small, on_resize=self._queue_header)
        if int(t["bg"][1:3], 16) > 128:       # 淺色外觀：動態島改成白底強調色字（v0.24.0，以前黑底對比太重）
            self.island.BG, self.island.FG = t["glass"], t["glass_fg"]
            self.island.SUB, self.island.TRACK = t["muted"], t["border"]
        self.island.lines = self.island_lines()
        self.hdr_icon = self.img.fit(asset("icons/yeephub.png"), 44)
        self.hdr_btns = tk.Frame(self.header, bg=t["grad"][1])
        self.check_btn = Btn(self.hdr_btns, self, "⟳ 檢查更新", command=lambda: self.start_refresh(auto=False),
                             kind="glass")
        self.check_btn.grid(row=0, column=0)
        self.view_btn = Btn(self.hdr_btns, self, self._view_text(), command=self.toggle_view, kind="glass")
        self.view_btn.grid(row=0, column=1, padx=(6, 0))
        self.looks_btn = Btn(self.hdr_btns, self, "✿ 外觀", command=self.on_looks, kind="glass")
        self.looks_btn.grid(row=0, column=2, padx=(6, 0))
        self.ai_btn = Btn(self.hdr_btns, self, self._ai_btn_text(), command=self.on_ai, kind="glass")
        self.ai_btn.grid(row=0, column=3, padx=(6, 0))
        self.more_btn = Btn(self.hdr_btns, self, "⋯", command=self.on_settings, kind="glass")
        self.more_btn.grid(row=0, column=4, padx=(6, 0))
        # 收更新的地方（v0.15.0，使用者：「除了幫各個軟體更新外，也要有地方可以收更新」）：擁有者的電腦上，標題列第一顆
        self.recv_btn = None
        if self.hub.show_owner:
            for i, b in enumerate((self.check_btn, self.view_btn, self.looks_btn, self.ai_btn, self.more_btn)):
                b.grid_configure(column=i + 1, padx=(6, 0))
            self.recv_btn = Btn(self.hdr_btns, self, "⇩ 收更新", command=self.open_receive_batch, kind="glass")
            self.recv_btn.grid(row=0, column=0)
        self.badge = None
        if self.hub.show_owner:
            self.badge = tk.Label(self.header, text="擁有者模式", font=self.f.chip, fg=t["grad"][1], bg="#ffffff",
                                  padx=8, pady=1)
        elif self.hub.present:     # 展示模式（v0.26.0）：標題旁一個小標籤，點一下結束
            self.badge = tk.Label(self.header, text="展示模式 ✕", font=self.f.chip, fg="#ffffff", bg="#7c3aed",
                                  padx=8, pady=1, cursor="hand2")
            self.badge.bind("<ButtonRelease-1>", lambda e: self.toggle_present())
        # 專注中：標題旁邊一個小標籤，點一下結束
        self.focus_badge = tk.Label(self.header, text="", font=self.f.chip, fg="#ffffff", bg="#1f2937",
                                    padx=8, pady=1, cursor="hand2")
        self.focus_badge.bind("<ButtonRelease-1>", lambda e: self.focus_off())
        self._schedule_focus_end()
        fbg, ffg, fhint = t.get("field", "#ffffff"), t.get("field_fg", "#111827"), t.get("field_hint", "#8a92a0")
        self.search_box = tk.Frame(self.header, bg=fbg)
        self.search_box.columnconfigure(1, weight=1)
        tk.Label(self.search_box, text="⌕", font=self.f.h3, fg=fhint, bg=fbg).grid(row=0, column=0, padx=(10, 4))
        self.search_entry = tk.Entry(self.search_box, textvariable=self.search, font=self.f.body, bd=0,
                                     relief="flat", bg=fbg, fg=ffg, insertbackground=ffg,
                                     highlightthickness=0)
        self.search_entry.grid(row=0, column=1, sticky="ew", ipady=7)
        self.search_hint = tk.Label(self.search_box, text="Enter 開啟・Ctrl+K 指令", font=self.f.small,
                                    fg=fhint, bg=fbg)
        self.search_hint.grid(row=0, column=2, padx=(6, 10))
        self.search_entry.bind("<Return>", lambda e: self.open_first())
        self.search_entry.bind("<Escape>", lambda e: self.search.set(""))
        # 提醒（舊捷徑）
        self.notice = tk.Frame(self.inner, bg=t["warn_bg"], highlightthickness=1, highlightbackground=t["border"])
        self.notice.columnconfigure(0, weight=1)
        # 常用（釘選的軟體排成一列）
        self.dock = tk.Frame(self.inner, bg=t["bg"])
        self.dock.columnconfigure(0, weight=1)
        # 篩選
        self.filters = Flow(self.inner, t["bg"], hgap=6)
        self.filters.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(12, 4))
        self.scroll.canvas.bind("<Configure>", lambda e: self._queue_layout(), add="+")
        # 空白狀態（v0.15.0）：一句話＋下一步的按鈕，不是空白一片
        self.empty = tk.Frame(self.inner, bg=t["bg"], pady=28)
        self.empty.columnconfigure(0, weight=1)
        self.empty_lbl = tk.Label(self.empty, font=self.f.h3, fg=t["sub"], bg=t["bg"], justify="center")
        self.empty_lbl.grid(row=0, column=0)
        self.empty_sub = tk.Label(self.empty, font=self.f.body, fg=t["muted"], bg=t["bg"], justify="center")
        self.empty_sub.grid(row=1, column=0, pady=(4, 10))
        self.empty_btns = tk.Frame(self.empty, bg=t["bg"])
        self.empty_btns.grid(row=2, column=0)
        # 最下面一行：檢查時間
        self.status = tk.Label(self.root, text="", font=self.f.small, fg=t["muted"], bg=t["bg"], anchor="w",
                               justify="left", padx=PAD, pady=6)
        self.status.grid(row=1, column=0, sticky="ew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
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
        self.layout()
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
            self._note_resize(e.width, getattr(e, "height", 0))
            try:
                self.status.configure(wraplength=max(200, e.width - 2 * PAD - 12))
            except tk.TclError:
                pass
            if self._dpi_job is None and not getattr(self, "_closed", False):
                self._dpi_job = self.root.after(400, self._dpi_tick)   # 移動、改大小停下來之後才查一次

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

    def _note_resize(self, w, h):
        """視窗大小變了。第一下馬上照常重排（最大化、還原只有一下）；接著 RESIZE_SETTLE_MS 內又變 → 拖曳中：
        貴的工作（卡片換行、重排欄數、常用列、標題列）先記著，停下來再做一次。剛打開的前 1.5 秒不算（開視窗時會連續改好幾次）。"""
        if (w, h) == self._last_size or self._closed:
            return
        self._last_size = (w, h)
        now = time.monotonic()
        if self._live and now - self._last_resize_t < RESIZE_SETTLE_MS / 1000:
            self.resizing = True
        self._last_resize_t = now
        if self._settle_job is not None:
            try:
                self.root.after_cancel(self._settle_job)
            except tk.TclError:
                pass
        self._settle_job = self.root.after(RESIZE_SETTLE_MS, self.settle)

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
        for fn in jobs.values():
            try:
                fn()
            except tk.TclError:
                pass            # 元件已經被換掉（例如中途換了外觀）

    # ---- 換螢幕（v0.8.0）：兩個螢幕縮放不同時，拖過去就用那個螢幕的解析度重排 ----
    def _dpi_tick(self):
        self._dpi_job = None
        self.check_dpi()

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

    VIEW_MODES = (("normal", "▦ 卡片"), ("compact", "☰ 精簡"), ("list", "≡ 列表"))

    def _load_view_prefs(self):
        """外觀（auto＝跟著系統深淺色）和排法（卡片／精簡／列表）從設定讀出來。"""
        pref = self.hub.ui_get("theme") or "auto"
        self.theme_pref = pref if pref in THEMES or pref == "auto" else "light"
        self.theme = self.resolve_theme()
        self.list_mode = bool(self.hub.ui_get("list", False))
        self.compact = bool(self.hub.ui_get("compact", False)) or self.list_mode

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
        self.build()
        return True

    def view_mode(self):
        return "list" if self.list_mode else "compact" if self.compact else "normal"

    def set_view_mode(self, mode):
        """排法三段：卡片、精簡、列表（一行一個）。"""
        if mode not in dict(self.VIEW_MODES):
            return
        self.list_mode, self.compact = mode == "list", mode != "normal"
        self.hub.ui_set("compact", mode != "normal")
        self.hub.ui_set("list", mode == "list")
        self._hdr_labels()
        self._cols = None
        self.layout()
        for card in self.cards.values():
            card.refresh(self.hub.view(card.app))

    def _view_text(self):
        """按鈕上寫的是「按下去會變成什麼」。"""
        keys = [k for k, _n in self.VIEW_MODES]
        nxt = keys[(keys.index(self.view_mode()) + 1) % len(keys)]
        return dict(self.VIEW_MODES)[nxt]

    # ---- 灰掉的按鈕為什麼不能按、動畫要不要跑（v0.15.0）----
    def show_tip(self, widget, text, secs=None):
        if self._closed or not text:
            return None
        if self._tip is None:
            self._tip = Tip(self.root, self.t, self.f)
        self._tip.t, self._tip.f = self.t, self.f
        self._tip.show(widget, text, secs)
        return self._tip

    def hide_tip(self, widget=None):
        if self._tip is not None:
            self._tip.hide(widget)

    def motion_ok(self):
        """動畫可以跑嗎：「減少動畫」打勾、閒置休眠、專注模式時都不跑。"""
        return not (self.hub.ui_get("reduce_motion", False) or self.sleeping or self.focus_active() or self._closed)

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

    HDR_LABELS = (("check_btn", "⟳ 檢查更新", "⟳"), ("looks_btn", "✿ 外觀", "✿"), ("more_btn", "⋯", "⋯"))

    def _hdr_labels(self, short=None):
        """標題列的按鈕：視窗很窄、一排放不下時只留符號（v0.15.0）。"""
        if short is None:
            short = getattr(self, "_hdr_short", False)
        self._hdr_short = short
        try:
            for attr, full, small in self.HDR_LABELS:
                getattr(self, attr).configure(text=small if short else full)
            self.view_btn.configure(text=self._view_text()[:1] if short else self._view_text())
            self.ai_btn.configure(text=self._ai_btn_text())      # AI 那顆不縮：連著沒要一直看得到
            if self.recv_btn is not None:
                n, fix = self.ready_count()                    # v0.31.0：數字只算真的收得了的；收不了的另外寫
                self.recv_btn.configure(text=("⇩" if short else "⇩ 收更新") + (f" {n}" if n else "")
                                        + (f"（{fix} 個要修）" if fix and not short else ""))
        except (AttributeError, tk.TclError):
            pass

    def _hdr_btn_width(self):
        kids = self.hdr_btns.winfo_children()
        return sum(b.winfo_reqwidth() for b in kids) + 6 * max(0, len(kids) - 1)

    # ---- 收更新排時間（v0.16.0，「今晚 23:00 開始一個一個收」）：到時間只提醒，等你按開始 ----
    REMIND_LATE_S = 12 * 3600          # Yeep Hub 那時候沒開：12 小時內打開還會提醒，太久就算了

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
                ok += 1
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
        s.configure("Hub.Vertical.TScrollbar", troughcolor=t["bg"], background=t["surface2"], bordercolor=t["bg"],
                    arrowcolor=t["muted"], lightcolor=t["surface2"], darkcolor=t["surface2"])
        s.map("Hub.Vertical.TScrollbar", background=[("active", t["border"])])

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
        t = self.t
        w = max(c.winfo_width(), 300)
        self._hdr_w = w
        c.delete("all")
        x0, y = PAD + 4, PAD
        tx = x0
        if self.hdr_icon is not None:
            c.create_image(x0, y, image=self.hdr_icon, anchor="nw")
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
        if self._hdr_btn_width() > w - 2 * x0:
            self._hdr_labels(True)
        btn_w = self._hdr_btn_width()
        btn_h = max([b.winfo_reqheight() for b in self.hdr_btns.winfo_children()] or [1])
        same_row = tx + title_w + badge_w + btn_w + 24 <= w - PAD
        line_h = self.f.h1.metrics("linespace")
        c.create_text(tx, y + 2, text=self.hub.name, font=self.f.h1, fill=t["on_grad"], anchor="nw")
        bx = tx + title_w + 10
        if self.badge:
            c.create_window(bx, y + 2 + line_h // 2, window=self.badge, anchor="w")
            bx += self.badge.winfo_reqwidth() + 8
        if focus:
            c.create_window(bx, y + 2 + line_h // 2, window=self.focus_badge, anchor="w")
        y_text = y + max(line_h, self.hdr_icon.height() if self.hdr_icon else 0) + 6
        if same_row:
            c.create_window(w - PAD, y, window=self.hdr_btns, anchor="ne")
            self.hdr_btns.configure(bg=_mix(t["grad"][0], t["grad"][1], (w - PAD - btn_w / 2) / w))
        else:
            c.create_window(x0, y_text, window=self.hdr_btns, anchor="nw")
            self.hdr_btns.configure(bg=_mix(t["grad"][0], t["grad"][1], (x0 + btn_w / 2) / w))
            y_text += btn_h + 10
        # 動態島：平常是總覽，有軟體在下載、安裝、打開時會伸長顯示進度
        self.island.place(w / 2, y_text, w - 2 * x0)
        y_search = y_text + self.island.height() + 12
        c.create_window(x0, y_search, window=self.search_box, anchor="nw", width=w - 2 * x0)
        if w > 560:
            self.search_hint.grid()
        else:
            self.search_hint.grid_remove()
        h = y_search + self.search_box.winfo_reqheight() + PAD
        steps = 96
        for i in range(steps):
            col = _mix(t["grad"][0], t["grad"][1], i / (steps - 1))
            c.create_rectangle(w * i / steps, 0, w * (i + 1) / steps + 1, h, fill=col, outline=col, tags="bg")
        self._stop_header_anim()
        pic = self.header_picture()
        if pic is not None:
            # 自己的圖片蓋滿標題列（會動的 GIF 一格一格換）；字加一點陰影才看得清楚
            frames = pic.cover(w, h)
            c.create_image(w / 2, h / 2, image=frames[0], anchor="center", tags=("bg", "hdrpic"))
            if self.motion_ok() and len(frames) > 1:
                self._hdr_anim = looks.Anim(c, frames, pic.delays, lambda f: c.itemconfigure("hdrpic", image=f))
            else:
                self._hdr_still = frames[0]
            self.hdr_btns.configure(bg=t["glass"])      # 按鈕之間的縫：圖片上用按鈕的顏色比較整齊
            shadow = c.create_text(tx + 1, y + 3, text=self.hub.name, font=self.f.h1, fill="#000000", anchor="nw")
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
        return [("update" if n_up else "ok", self.summary(), None)]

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
        m = tk.Menu(self.root, tearoff=0)
        self._look_var = tk.StringVar(self.root, value=self.theme_pref)
        for key, name in [("auto", "跟著系統（深色／淺色）")] + THEME_ORDER:
            m.add_radiobutton(label=name, value=key, variable=self._look_var,
                              command=lambda k=key: self.set_theme(k))
        m.add_separator()
        m.add_command(label="標題列換成自己的圖片…（PNG、GIF，會動的也可以）", command=self.on_choose_header)
        if self.hub.ui_get("header_pic"):
            m.add_command(label="拿掉標題列的圖片", command=lambda: self.set_header_picture(None))
        m.add_command(label="卡片的圖片：在卡片的「⋯ 更多」裡換", state="disabled")
        m.add_separator()
        self._shelf_vars = {}
        for key, label in (("shelf_updates", "上面顯示「有新版」列"), ("shelf_recent", "上面顯示「最近開過」列")):
            var = self._shelf_vars[key] = tk.BooleanVar(self.root, value=bool(self.hub.ui_get(key, True)))
            m.add_checkbutton(label=label, variable=var, command=lambda k=key: self.toggle_shelf(k))
        # v0.18.0：其他軟體（LowTempAnalysis、Magic Tool）跟著 Yeep Hub 的深色／淺色、字大小
        m.add_separator()
        self._share_var = tk.BooleanVar(self.root, value=self.hub.share_look_on())
        m.add_checkbutton(label="其他軟體跟著 Yeep Hub 的深色／淺色", variable=self._share_var,
                          command=self.toggle_share_look)
        sub = tk.Menu(m, tearoff=0)
        self._font_var = tk.DoubleVar(self.root, value=self.hub.share_font())
        for val, name in self.hub.FONT_CHOICES:
            sub.add_radiobutton(label=name, value=val, variable=self._font_var,
                                command=lambda v=val: self.set_share_font(v))
        m.add_cascade(label="其他軟體的字大小", menu=sub, state="normal" if self.hub.share_look_on() else "disabled")
        try:
            m.tk_popup(self.looks_btn.winfo_rootx(), self.looks_btn.winfo_rooty() + self.looks_btn.winfo_height())
        finally:
            m.grab_release()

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

    def rebuild(self):
        """改名、換圖示之後整個畫面重畫（卡片、常用列、指令面板都用新的名字）。"""
        self.img = Images()
        self.build()

    # ---- 專注模式（v0.6.0）：動態島不跳提示、「有新版」列收起來、卡片上的更新說明只留一行 ----
    FOCUS_CHOICES = ((1, "1 小時"), (2, "2 小時"), (4, "4 小時"), (None, "到我關掉為止"))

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

    # ---- 「⋯」設定選單 ----
    def settings_items(self):
        """標題列「⋯」的項目：[(文字, 動作)]，None 是分隔線；("sub", 文字, [項目]) 是子選單。"""
        focus = [(f"專注 {name}" if h else "專注（到我關掉為止）", lambda h=h: self.focus_on(h))
                 for h, name in self.FOCUS_CHOICES]
        if self.focus_active():
            focus = [("結束專注", self.focus_off), None] + focus
        data_on = bool(self.hub.ui_get("card_data", True))
        from . import portable
        move = [("改回放在這台電腦…", self.on_leave_portable)] if portable.is_portable() else \
            [("把資料放進 Yeep Hub 資料夾（整個資料夾帶著走）…", self.on_make_portable)]
        move += [None, ("匯出設定…（換電腦用）", self.on_export), ("匯入設定…", self.on_import)]
        return [("sub", "專注模式" + ("（" + self.focus_text() + "）" if self.focus_active() else ""), focus),
                ("迷你列（貼在螢幕邊緣）", self.open_minibar),
                None,
                ("加入既有資料夾…（yeep.json）", self.on_add_folder),
                ("外掛…", self.open_plugins),
                ("隱藏卡片上的即時數據" if data_on else "顯示卡片上的即時數據", self.toggle_all_card_data),
                (("✓ " if self.hub.present else "　") + "展示模式（投影、給別人看：藏起路徑、即時數據、擁有者按鈕）",
                 self.toggle_present),
                None,
                ("這週小結（收了哪些版本、打開了哪些軟體）", self.open_activity),
                ("動態（所有軟體發生過的事）", self.open_activity),
                ("體檢", self.open_health),
            ] + ([("收更新前檢查（GitHub ＋ 這台電腦）", self.open_receive_check)] if self.hub.show_owner else []) + [
                ("整理空間（清掉更新用完的暫存）", self.do_housekeep),
                None,
                ("sub", "整包搬家、設定備份", move),
                ("版本紀錄", self.open_versions),
                ("打開 Yeep Hub 的資料夾", lambda: open_path(self.hub.data_dir)),
                ("說明：yeep.json、即時數據、外掛", self.open_dev_help),
                None,
                ("sub", "按 ✕ 的時候", [(("● " if self.close_mode() == k else "○ ") + text.replace("按 ✕：", ""),
                                       lambda k=k: self.set_close_mode(k)) for k, text in self.CLOSE_MODES
                                      if k != "tray" or self.tray_ok()]),
                (("✓ " if _autostart_on() else "　") + "開機時在背景開 Yeep Hub" + _autostart_note(self.hub),
                 self.toggle_autostart),
                (("✓ " if self.hub.ui_get("autostart_delay", True) else "　") + "　開機後等 1 分半再開（不跟其他開機程式搶）",
                 self.toggle_autostart_delay),
                ("sub", "自動檢查更新（" + self.check_label(self.check_every()) + "）",
                 [(("● " if self.check_every() == k else "○ ") + self.check_label(k), lambda k=k: self.set_check_every(k))
                  for k, _text in self.CHECK_CHOICES]
                 + [None, (f"改每天檢查的時間（現在 {self.check_time()}）…", self.ask_check_time)]),
                ("sub", "新版一發佈就通知（" + self.quick_label() + "）",
                 [(("● " if self.hub.quick_on() and self.hub.quick_every() == k else "○ ") + text, lambda k=k: self.set_quick_every(k))
                  for k, text in self.hub.QUICK_CHOICES]
                 + [(("● " if not self.hub.quick_on() else "○ ") + "不要（照「自動檢查更新」的時間查）", lambda: self.set_quick_every("off")),
                    None, ("　用電池時自動放慢（2 倍、至少 5 分鐘）", None)]),
                (("✓ " if self.hub.auto_update_on() else "　") + "發佈後自動更新（不用按；開著的等你關掉時裝）", self.toggle_auto_update),
                (("✓ " if self.hub.ui_get("receive_bg", True) else "　") + "收更新在背景跑（不開視窗；要按 Y 的照舊開）",
                 lambda: self.toggle_ui("receive_bg", True, "收更新在背景跑", "收更新開視窗")),
                (("✓ " if self.hub.ui_get("ai_auto", False) else "　") + "AI 連線跟著 Yeep Hub 一起開", self.toggle_ai_auto),
                (("✓ " if self.hub.ui_get("reduce_motion", False) else "　") + "減少動畫", self.toggle_motion),
                ("設定…（用開關看全部）", self.open_settings),
                ("結束 Yeep Hub", self.quit_app)]

    # ---- v0.7.0：yeep.json、外掛、即時數據、動態、體檢、迷你列、整包搬家、閒置休眠 ----
    DEV_HELP = "https://github.com/Yeep112/YeepHub/blob/main/docs/integration.md"

    def open_dev_help(self):
        local = os.path.join(ROOT, "docs", "integration.md")
        open_path(local) if os.path.isfile(local) else webbrowser.open(self.DEV_HELP)

    def run_action(self, card, a, ask=None):
        """卡片上 yeep.json／外掛的按鈕：只打開網址、資料夾、文件（不執行程式，見 plugins.py）。
        有 {sample} 這種：用軟體即時數據的 context（例如 Magic Tool 現在選的樣品），沒有就問你（記住）。"""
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

    def toggle_card_data(self, aid, show):
        self.hub.hide_card_data(aid, not show)
        card = self.cards.get(aid)
        if card is not None:
            self.after_change(card)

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
                    card.fit()
            except tk.TclError:
                continue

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
        return LogDialog(self, {"id": "", "name": self.hub.name, "role": "hub"},
                         {"path": p, "text": text, "info": "Yeep Hub 自己出的錯（照常開著）；最新的在最下面。"
                                                          "要回報給 Claude 的話按「複製全部」貼上。"}, kind="error")

    def dialog_geometry(self, key):
        """小視窗上次的大小和位置（放得進現在的螢幕才用）。自我測試、示範資料不記。"""
        if getattr(self.hub, "demo_root", None) and not getattr(self, "remember_in_demo", False):
            return None
        geo = (self.hub.ui_get("dlg_geo", {}) or {}).get(key)
        try:
            return fit_geometry(geo, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        except tk.TclError:
            return None

    def remember_dialog(self, key, top):
        if getattr(self.hub, "demo_root", None) and not getattr(self, "remember_in_demo", False):
            return
        try:
            geo = top.geometry()
        except tk.TclError:
            return
        if not parse_geometry(geo) or parse_geometry(geo)[0] < 50:
            return
        saved = dict(self.hub.ui_get("dlg_geo", {}) or {})
        if saved.get(key) != geo:
            saved[key] = geo
            self.hub.ui_set("dlg_geo", saved)

    def open_settings(self):
        if getattr(self, "settings_dlg", None) is not None:
            self.settings_dlg.top.lift()
            return self.settings_dlg
        self.settings_dlg = SettingsDialog(self)
        return self.settings_dlg

    def switch_rows(self):
        """設定視窗的開關：[(key, 標題, 說明, 現在開著嗎, 切換的函式)]。和「⋯」裡打勾的是同一批設定。"""
        hub = self.hub
        return [
            ("autostart", "開機時在背景開 Yeep Hub", "開好就藏在右下角。" + _autostart_note(hub), _autostart_on(),
             lambda on: (self.toggle_autostart(), _autostart_on())[1]),
            ("autostart_delay", "開機後等 1 分半再開", "不跟其他開機程式搶。", bool(hub.ui_get("autostart_delay", True)),
             lambda on: self.toggle_autostart_delay()),
            ("quick_check", "新版一發佈就通知", "開著（包括藏在背景）時每 1／2／5 分鐘看一下 GitHub 有沒有新的發佈（間隔在「⋯」選，用電池時自動放慢），"
             "有就馬上檢查、通知你（只讀分支清單，很省）。", hub.quick_on(), lambda on: self.toggle_quick()),
            ("auto_update", "發佈後自動更新", "有新版就自己下載、驗證、裝好（不用按「更新」）；開著的軟體等你關掉時才裝，不會替你關掉。",
             hub.auto_update_on(), lambda on: self.toggle_auto_update()),
            ("receive_bg", "收更新在背景跑", "不開視窗；要你按 Y 的照舊開視窗。", bool(hub.ui_get("receive_bg", True)),
             lambda on: self.toggle_ui("receive_bg", True, "收更新在背景跑", "收更新開視窗")),
            ("ai_auto", "AI 連線跟著 Yeep Hub 一起開", "只連這台電腦。", bool(hub.ui_get("ai_auto", False)),
             lambda on: (self.toggle_ai_auto(), bool(hub.ui_get("ai_auto", False)))[1]),
            ("share_look", "其他軟體跟著 Yeep Hub 的外觀", "LowTempAnalysis、Magic Tool 的深色／淺色、字大小跟這裡一樣（字大小在「外觀」選）。",
             self.hub.share_look_on(), lambda on: self.toggle_share_look()),
            ("reduce_motion", "減少動畫", "會動的圖片、卡片淡入都先停；舊電腦比較不卡。",
             bool(hub.ui_get("reduce_motion", False)), lambda on: self.toggle_motion()),
            ("shelf_updates", "上面顯示「有新版」列", "", bool(hub.ui_get("shelf_updates", True)),
             lambda on: (self.toggle_shelf("shelf_updates"), bool(hub.ui_get("shelf_updates", True)))[1]),
            ("shelf_recent", "上面顯示「最近開過」列", "", bool(hub.ui_get("shelf_recent", True)),
             lambda on: (self.toggle_shelf("shelf_recent"), bool(hub.ui_get("shelf_recent", True)))[1]),
        ]

    def open_health(self):
        if getattr(self, "health_dlg", None) is not None:
            self.health_dlg.close()
        self.health_dlg = HealthDialog(self)
        return self.health_dlg

    def open_receive_check(self):
        """收更新前檢查（v0.9.1，擁有者）：GitHub ＋ 這台電腦，和 Claude 跑的 tools/check_receive.py 同一套判斷。"""
        if not self.hub.show_owner:
            return None
        if getattr(self, "check_dlg", None) is not None:
            self.check_dlg.close()
        self.check_dlg = ReceiveCheckDialog(self)
        return self.check_dlg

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

    def on_focus_out(self, e=None):
        if (e is not None and e.widget is not self.root) or self._closed or self._idle_job:
            return
        self._idle_job = self.root.after(self.IDLE_MS, self.sleep)

    def sleep(self):
        self._idle_job = None
        if self._closed:
            return
        self.sleeping = True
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
                    card.refresh(self.hub.view(card.app))
                    changed += 1
            except tk.TclError:
                pass
        if news:
            self.show_flash("　".join(t for _a, t in news), secs=8, force=True)
            ids = {a for a, _t in news}
            # 背景重新看那幾個的 pending（已經發佈就不再顯示待收）；離線模式時 refresh 自己不連網，沒網路就只是查不到
            self.run_bg(None, lambda: self.hub.refresh(auto=True, only=ids), lambda *_a: self.refresh_cards(changed_only=True))
        self.watch_receiving()
        return changed

    MARK_WATCH_MS = 10000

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

    def on_settings(self):
        m = tk.Menu(self.root, tearoff=0)
        self._fill_menu(m, self.settings_items())
        try:
            m.tk_popup(self.more_btn.winfo_rootx(), self.more_btn.winfo_rooty() + self.more_btn.winfo_height())
        finally:
            m.grab_release()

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

    # ---- 設定同步資料夾（v0.25.0）----
    SYNC_EVERY_MS = 20 * 60 * 1000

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
                self.sync_now(quiet=True)
                self.schedule_sync()
        try:
            self._sync_job = self.root.after(self.SYNC_EVERY_MS, tick)
        except tk.TclError:
            self._sync_job = None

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

    # ---- 一個一個收（v0.8.0）：還沒收的新版照卡片順序，收完一個問要不要收下一個 ----
    def receive_cards(self):
        """等你收的卡片：等最久的排前面（v0.10.0，免得某個軟體的 pending 一直卡著），一樣久的照畫面上的順序；
        不是擁有者 → []。"""
        if not self.hub.show_owner:
            return []
        order = [a["id"] for _g, _l, apps in self.groups()[0] for a in apps]
        order += [aid for aid in self.cards if aid not in order]
        cards = [self.cards[aid] for aid in order if aid in self.cards and has_pending(self.cards[aid].v)]
        now = time.time()
        return sorted(cards, key=lambda c: -(now - (c.v.get("pending_since") or now)))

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

        def after_probe(_card, online, _err):
            if online:
                self._batch_next()
                return
            self._batch, self._receive_chain, self._batch_results = [], False, []
            self.show_flash("現在連不上網路，收不了：連上網路後再按一次「一個一個收」", force=True)
        self.run_bg(None, lambda: self.hub.online(probe), after_probe)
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
            self.jump_to(aid)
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
                            + "：原因寫在那張卡片上", secs=12, force=True)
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
        card = self.cards.get(app["id"])
        buttons = [(f"收 {app['name']}", lambda c=card: c and self.start_receive(c, from_queue=True), "owner"),
                   ("取消排隊", lambda a=app["id"]: (self.hub.unqueue_receive(a), self.refresh_cards(),
                                                  self.check_queue()), "secondary"),
                   ("稍後", lambda: self.set_notice(None), "ghost")]
        self.set_notice(text, buttons)
        self.notice_state["queue"] = True
        return first

    def set_theme(self, key):
        if key not in THEMES and key != "auto":
            return
        self.theme_pref = key
        self.theme = self.resolve_theme()
        self.hub.ui_set("theme", key)
        self.img = Images()
        self.build()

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

    def shelf_apps(self):
        """首頁上面的幾列：[(列的 id, 標題, [(軟體, 小字)])]。有新版（和等你收）的在最上面，再來最近開過，再來釘選。
        沒有東西的列不顯示（常用列例外：沒釘選時顯示怎麼釘選）。"""
        apps = {a["id"]: a for a in self.hub.apps()}
        out = []
        ups = []
        for a in self.hub.apps():
            v = self.hub.view(a)
            st = card_status(v)
            if has_pending(v) and self.hub.show_owner:
                ups.append((a, f"待收 v{v['pending']['version']}"))
            elif st == "update":
                ups.append((a, f"v{v['installed'] or '?'} → v{(v.get('published') or {}).get('version')}"))
        if ups and self.hub.ui_get("shelf_updates", True) and not self.focus_active():
            out.append(("updates", ups))
        rec = [(apps[i], _ago(self.hub.last_opened(i))) for i in self.hub.recent(6) if i in apps]
        if rec and self.hub.ui_get("shelf_recent", True):
            out.append(("recent", rec))
        out.append(("pins", [(apps[p], "") for p in self.pins if p in apps]))
        names = dict(self.SHELVES)
        return [(k, names[k], items) for k, items in out]

    def update_highlight(self, app):
        """「今天」裡有新版那格的小字（v0.24.0 起）：「3 條說明」，不放被切掉的第一句；點了跳到卡片看完整說明。
        待收的看 worklog 那一段有幾點，有新版的看更新說明有幾條。"""
        if not self.hub.ui_get("shelf_highlight", True):
            return ""
        v = self.hub.view(app)
        n = 0
        if has_pending(v) and self.hub.show_owner:
            wl = (v.get("pending") or {}).get("worklog") or {}
            n = len(wl.get("points") or []) or (1 if wl.get("title") else 0)
        elif card_status(v) == "update":
            n = len((v.get("published") or {}).get("notes") or [])
        return f"{n} 條說明" if n else ""

    PIN_HINT = ("按卡片右上角的 ☆，常用的軟體會排在這一列，點一下就打開；"
                "鍵盤按 1 到 9 打開第幾個（軟體多的時候最好找）。")

    def dock_rows(self):
        """首頁上面實際畫的列（v0.24.0）：「有新版」和「最近開過」合成一列「今天」，有新版的排前面，
        同一個軟體只出現一次；下面是「★ 常用」。每格 (軟體, 小字, 它原本是哪一列)。沒有東西的「今天」不顯示。"""
        rows, seen, today = [], set(), []
        pins = []
        for key, _title, items in self.shelf_apps():
            if key == "pins":
                pins = [(a, s, "pins") for a, s in items]
                continue
            for a, sub in items:
                if a["id"] in seen:
                    continue
                seen.add(a["id"])
                today.append((a, sub, key))
        if today:
            rows.append(("today", "今天", today))
        rows.append(("pins", "★ 常用", pins))
        return rows

    def empty_pin_hint(self, master):
        """常用列沒有東西時：一個虛線小格「＋ 按卡片的 ☆ 釘選」，滑鼠停在上面看完整說明。"""
        t = self.t
        text = "＋ 按卡片的 ☆ 釘選"
        w = self.f.small.measure(text) + 28
        h = self.f.small.metrics("linespace") + 18
        c = tk.Canvas(master, width=w, height=h, bg=t["bg"], highlightthickness=0, bd=0)
        c.create_rectangle(1, 1, w - 2, h - 2, outline=t["muted"], dash=(4, 3))
        c.create_text(w // 2, h // 2, text=text, font=self.f.small, fill=t["muted"])
        c.bind("<Enter>", lambda e: self.show_tip(c, self.PIN_HINT))
        c.bind("<Leave>", lambda e: self.hide_tip(c))
        self.pin_hint = c
        return c

    def draw_dock(self):
        d = self.dock
        try:
            for w in d.winfo_children():
                w.destroy()
        except tk.TclError:
            return
        t = self.t
        self._dock_w = self.scroll.canvas.winfo_width()
        avail = (self._dock_w if self._dock_w > 1 else self.root.winfo_width() - 20) - 2 * PAD
        name_px = max(60, min(self.f.bold.measure("字" * 9), avail - 120))
        self.dock_tiles = None
        self.shelf_tiles = {}
        self.shelf_more = {}
        r = 0
        shelves = self.dock_rows()
        side = avail >= 760            # 寬的視窗：標題放左邊、同一行接軟體（少佔高度）；窄的放上面
        title_w = max(self.f.h3.measure(f"{title}　99") for _k, title, _i in shelves) + 16
        d.columnconfigure(0, weight=0 if side else 1, minsize=title_w if side else 0)
        d.columnconfigure(1, weight=1 if side else 0)
        for key, title, items in shelves:
            gap = 0 if r == 0 else (10 if side else 12)
            tk.Label(d, text=f"{title}　{len(items)}" if items else title, font=self.f.h3, fg=t["sub"], bg=t["bg"],
                     anchor="w").grid(row=r, column=0, sticky="nw", pady=(gap + (12 if side and items else 0), 0))
            if not side:
                r += 1
            fl = Flow(d, t["bg"], hgap=10, vgap=10)
            fl.grid(row=r, column=1 if side else 0, sticky="ew", pady=(gap if side else 8, 0))
            if items:
                tiles = [DockTile(fl, self, app, name_px, sub=sub, shelf=kind,
                                  note=self.update_highlight(app) if kind == "updates" else "")
                         for app, sub, kind in items]
                if key != "pins" and self._dock_w > 1:      # 還不知道視窗多寬時先全部排（知道寬度後會重排）
                    # 「今天」只排一行（v0.7.0 起）：放不下的收成「＋N」，點了看全部（少佔高度，卡片早點出現）
                    row_w = (avail - (title_w if side else 0)) - 24
                    more_w = self.f.chip.measure("＋99 個") + 34
                    used, keep = 0, 0
                    for i, tile in enumerate(tiles):
                        w = tile.est_width() + 10      # 不等整個視窗排版（v0.10.0）
                        last = i == len(tiles) - 1
                        if used + w > row_w - (0 if last else more_w):
                            break
                        used += w
                        keep += 1
                    keep = max(1, keep)
                    for tile in tiles[keep:]:
                        tile.destroy()
                    tiles = tiles[:keep]
                for tile in tiles:
                    fl.add(tile)
                    self.shelf_tiles.setdefault(tile.shelf, []).append(tile)
                shown = {id(x) for x in tiles}
                hidden = [kind for (_a, _s, kind), tile in zip(items, tiles + [None] * len(items))
                          if tile is None or id(tile) not in shown]
                if hidden:
                    has_up = "updates" in hidden
                    go = (lambda: self.set_filter("receive" if self.hub.show_owner else "update")) \
                        if has_up else self.open_palette
                    more = Btn(fl, self, f"＋{len(hidden)} 個", kind="chip", command=go)
                    more.configure(pady=12)
                    fl.add(more)
                    for kind in set(hidden):
                        self.shelf_more[kind] = more
                    self.shelf_more[key] = more
                if key == "pins":
                    self.dock_tiles = fl
            else:
                # 常用列空的（v0.24.0）：一個虛線小格，完整說明在滑鼠停留時（以前一段兩行的字）
                hint = self.empty_pin_hint(fl)
                fl.add(hint)                    # dock_tiles 還是 None：沒有釘選的軟體
            r += 1
        self.set_btns = {}
        sets = [x for x in self.hub.app_sets() if x["apps"]]
        if sets:                              # 一鍵打開一組軟體（v0.16.0）
            gap = 10 if side else 12
            tk.Label(d, text=f"組合　{len(sets)}", font=self.f.h3, fg=t["sub"], bg=t["bg"], anchor="w").grid(
                row=r, column=0, sticky="nw", pady=(gap + (6 if side else 0), 0))
            if not side:
                r += 1
            fl = Flow(d, t["bg"], hgap=8, vgap=8)
            fl.grid(row=r, column=1 if side else 0, sticky="ew", pady=(gap if side else 8, 0))
            for x in sets:
                names = "＋".join(self.hub.app(a)["name"] for a in x["apps"])
                b = Btn(fl, self, looks.clip_text(self.f.chip, f"▶ {x['name']}（{names}）", max(160, avail - 80)),
                        kind="chip", command=lambda n=x["name"]: self.open_app_set(n))
                b.configure(pady=8)
                b.bind("<Button-3>", lambda e, n=x["name"]: self.set_menu(n, e))
                b.bind("<Button-2>", lambda e, n=x["name"]: self.set_menu(n, e))
                fl.add(b)
                self.set_btns[x["name"]] = b
            r += 1
        d.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(14, 0))

    def handoff(self, frm, to, ctx):
        """帶著資料打開另一個軟體（v0.17.0）：放一封「open」訊息到對方的收件匣；對方沒開就幫你打開，
        開著的話它回到前面時就會照著打開（Yeep Hub 叫不了別的軟體的視窗到前面）。"""
        mid = self.hub.open_with(to, ctx, frm=frm)
        if not mid:
            self.show_flash("傳不過去：這台電腦的收件匣寫不進去", force=True)
            return None
        card = self.cards.get(to)
        name = card.app["name"] if card else to
        running = bool(card and card.v and card.v.get("running"))
        if card is not None and not running and card.open_btn is not None and not card.open_btn.instate(["disabled"]):
            self.open_app(card)
            self.show_flash(f"打開 {name}，它會照著打開：{'、'.join(f'{k} {v}' for k, v in ctx.items())}", force=True)
        else:
            self.show_flash(f"已經傳給 {name}：切到 {name} 就會打開（{'、'.join(f'{k} {v}' for k, v in ctx.items())}）",
                            force=True)
        return mid

    SET_GAP_MS = 1500

    def open_app_set(self, name, later=None):
        """依序打開組合裡的軟體（一個一個、間隔 1.5 秒，不會同時搶）；打不開的（沒裝、正在忙）跳過並說是哪個。"""
        later = later or self._later
        hit = next((x for x in self.hub.app_sets() if x["name"] == name), None)
        if not hit:
            return []
        ok, skip = [], []
        for aid in hit["apps"]:
            card = self.cards.get(aid)
            if card is not None and card.open_btn is not None and not card.open_btn.instate(["disabled"]):
                ok.append(card)
            else:
                skip.append(self.hub.app(aid)["name"])
        for i, card in enumerate(ok):
            later(i * self.SET_GAP_MS, lambda c=card: self.open_app(c))
        msg = f"打開「{name}」：" + ("、".join(c.app["name"] for c in ok) if ok else "沒有可以打開的")
        if skip:
            msg += f"（{'、'.join(skip)} 現在打不開，跳過）"
        self.show_flash(msg, force=True)
        self.hub.log_event("set", None, msg, save=True)
        return [c.app["id"] for c in ok]

    def set_menu(self, name, e=None):
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label=f"打開「{name}」", command=lambda: self.open_app_set(name))
        m.add_separator()
        m.add_command(label=f"拿掉組合「{name}」（軟體不動）", command=lambda: (self.hub.remove_from_set(name),
                                                                         self.draw_dock()))
        try:
            m.tk_popup(e.x_root if e else self.root.winfo_pointerx(), e.y_root if e else self.root.winfo_pointery())
        finally:
            m.grab_release()

    def ask_add_to_set(self, aid, answer=None):
        """卡片「⋯」→「加入一鍵組合…」：打一個名字（已經有的組合在下拉裡）。"""
        names = [x["name"] for x in self.hub.app_sets()]
        name = ask_text(self, "加入哪個組合？", "同一組的軟體可以從上面的「組合」一鍵依序打開，例如「量測」＝LowTempAnalysis＋Inspectr。"
                                           "打新的名字就是新的組合。", names[0] if names else "", max_len=self.hub.SET_NAME_MAX,
                        answer=answer, choices=names or None)
        if not name or not name.strip():
            return None
        hit = self.hub.add_to_set(name.strip(), aid)
        self.draw_dock()
        self.show_flash(f"已加入「{hit['name']}」：" + "＋".join(self.hub.app(a)["name"] for a in hit["apps"]), force=True)
        return hit

    def jump_to(self, aid):
        """捲到軟體的卡片（看不到就先清掉搜尋和篩選）。"""
        card = self.cards.get(aid)
        if card is None or not card.winfo_ismapped():
            self.search.set("")
            self.filter = "all"
            gid = (card.app.get("group") if card is not None else None)
            closed = list(self.hub.ui_get("groups_closed", []) or [])
            if closed:                         # 收起來的分組：要跳過去就先展開那一組（v0.15.0）
                names = {g["id"] for g in self.hub.cfg.get("hub", {}).get("groups", [])}
                gid = gid if gid in names else GROUP_OTHER
                if gid in closed:
                    closed.remove(gid)
                    self.hub.ui_set("groups_closed", closed)
            self.layout()
            self.root.update_idletasks()
            card = self.cards.get(aid)
        if card is not None:
            self.scroll_to(card)
        return card

    def pin(self, aid):
        if aid not in self.pins:
            self.hub.toggle_pin(aid)
        self.pins = self.hub.pins()
        card = self.cards.get(aid)
        if card is not None:
            card.pin_btn.configure(text="★")
        self.draw_dock()

    def dock_open(self, aid):
        """點了常用列的軟體：可以開就打開，不然捲到它的卡片。"""
        card = self.cards.get(aid)
        if card is None or not card.winfo_ismapped():
            self.search.set("")
            self.filter = "all"
            self.layout()
            self.root.update_idletasks()
            card = self.cards.get(aid)
        if card is None:
            return
        if card.open_btn is not None and not card.open_btn.instate(["disabled"]):
            self.open_app(card)
        else:
            self.scroll_to(card)

    def scroll_to(self, card):
        try:
            self.root.update_idletasks()
            total = max(1, self.inner.winfo_height())
            y = card.winfo_rooty() - self.inner.winfo_rooty()
            self.scroll.canvas.yview_moveto(max(0.0, (y - PAD) / total))
            card.configure(highlightbackground=self.t["accent"])
        except tk.TclError:
            pass

    def move_pin(self, aid, delta):
        self.hub.move_pin(aid, delta)
        self.pins = self.hub.pins()
        self.draw_dock()

    def unpin(self, aid):
        if aid in self.pins:
            self.hub.toggle_pin(aid)
        self.pins = self.hub.pins()
        card = self.cards.get(aid)
        if card is not None:
            card.pin_btn.configure(text="☆")
        self.draw_dock()

    def summary(self):
        views = [self.hub.view(a) for a in self.hub.apps()]
        n_up = sum(1 for v in views if card_status(v) == "update")
        n_recv = sum(1 for v in views if has_pending(v))
        n_inst = sum(1 for v in views if v["is_installed"])
        parts = [f"{len(views)} 個軟體", f"{n_inst} 個已安裝", f"{n_up} 個有新版" if n_up else "都是最新版"]
        if self.hub.show_owner:
            parts.append(f"{n_recv} 個等你收" if n_recv else "沒有等你收的")
        return "　·　".join(parts)

    # ---- 篩選、排序、分組、排版 ----
    def _queue_layout(self):
        if self._layout_job or self._closed:
            return
        if self.defer("layout", self._queue_layout):
            return
        self._layout_job = self.root.after(60, self._relayout_cols)

    def _head_wrap(self):
        """分組標題、空白狀態最多可以多寬（視窗還沒排好時用視窗的寬度估）。"""
        width = self.scroll.canvas.winfo_width()
        if width <= 1:
            width = self.root.winfo_width() - 20
        return max(160, width - 2 * PAD - 12)

    def _relayout_cols(self):
        self._layout_job = None
        if self.columns() != self._cols:
            self.layout()
        else:
            wrap = self._head_wrap()             # 欄數沒變（例如列表排法永遠一欄）：分組標題的寬度還是要跟著視窗
            for sec in self.sections.values():
                try:
                    sec["head"].configure(wraplength=wrap)
                except tk.TclError:
                    pass
        if abs(self.scroll.canvas.winfo_width() - getattr(self, "_dock_w", 0)) > 40:
            self.draw_dock()            # 視窗寬度變很多：上面幾列的名字重新截、標題改放左邊或上面

    def columns(self):
        width = self.scroll.canvas.winfo_width()
        if width <= 1:
            width = self.root.winfo_width() - 20
        avail = width - 2 * PAD
        if self.list_mode:
            return 1
        return columns_for(avail, self.compact, self.ui_scale())

    def ui_scale(self):
        """螢幕縮放：Tk 的 scaling（點 → 像素）÷ 96 DPI 的值。100% = 1.0、150% = 1.5（自我測試用 tk scaling 模擬）。"""
        try:
            return max(1.0, float(self.root.tk.call("tk", "scaling")) * 72 / 96)
        except (tk.TclError, ValueError):
            return 1.0

    def card_width(self):
        """現在一張卡片該有多寬（照視窗寬度和欄數算）。"""
        width = self.scroll.canvas.winfo_width()
        if width <= 1:
            width = self.root.winfo_width() - 20
        if width < 100:
            # 視窗還沒排好（寬度是 1）：不能算成 120，字會換行成一條很高的字（v0.18.0；150% 時捲動區超過 32767，Linux BadAlloc）
            return int((MIN_ROW if self.compact else MIN_CARD) * self.ui_scale())
        cols = self._cols or self.columns()
        return max(120, (width - 2 * PAD - (cols - 1) * GAP) // cols)

    def matches(self, app, v):
        q = self.search.get().strip().lower()
        want = SEARCH_STATUS.get(q)                    # v0.30.0：搜尋框打「待收」「有新版」「沒裝」「已安裝」直接照狀態篩
        if want:
            st = card_status(v)
            ok = {"update": st == "update", "receive": has_pending(v), "missing": not v["is_installed"],
                  "installed": bool(v["is_installed"])}[want]
            if not ok:
                return False
        elif q:
            hay = " ".join([app["name"], app.get("tagline", ""), app["id"]]).lower()
            if q not in hay:
                return False
        st = card_status(v)
        return {"all": True, "update": st == "update", "receive": has_pending(v),
                "installed": v["is_installed"], "missing": not v["is_installed"]}[self.filter]

    def ordered(self):
        apps = self.hub.apps()
        order = {a["id"]: i for i, a in enumerate(apps)}
        if self.sort == "name":
            return sorted(apps, key=lambda a: a["name"].lower())
        if self.sort == "custom":
            custom = {aid: i for i, aid in enumerate(self.hub.custom_order())}
            return sorted(apps, key=lambda a: (custom.get(a["id"], len(custom) + order[a["id"]]),))
        return sorted(apps, key=lambda a: (-self.hub.open_count(a["id"]), order[a["id"]]))

    # ---- 卡片拖曳換位置（v0.8.0，學 Homarr）：按住卡片的名字拖到別張卡片上放開 ----
    def drag_start(self, card, e):
        self._drag = {"card": card, "x": e.x_root, "y": e.y_root, "moving": False, "target": None}

    def drag_move(self, e):
        d = getattr(self, "_drag", None)
        if not d:
            return
        if not d["moving"] and abs(e.x_root - d["x"]) + abs(e.y_root - d["y"]) < 10:
            return
        d["moving"] = True
        d["card"].configure(highlightbackground=self.t["owner"], highlightthickness=2)
        target = self.card_at(e.x_root, e.y_root)
        if d["target"] is not None and d["target"] is not target:
            try:
                d["target"].configure(highlightbackground=self.t["border"], highlightthickness=1)
            except tk.TclError:
                pass
        d["target"] = target if target is not d["card"] else None
        if d["target"] is not None:
            d["target"].configure(highlightbackground=self.t["accent"], highlightthickness=3)
        self.status.configure(text=f"放開就把 {d['card'].app['name']} 放到"
                                   + (f" {d['target'].app['name']} 前面" if d["target"] else "原處"))

    def drag_end(self, e):
        d, self._drag = getattr(self, "_drag", None), None
        if not d or not d["moving"]:
            return False
        for c in (d["card"], d["target"]):
            if c is not None:
                try:
                    c.configure(highlightbackground=self.t["border"], highlightthickness=1)
                except tk.TclError:
                    pass
        self.show_status(self.errors)
        target = d["target"] or self.card_at(e.x_root, e.y_root)
        if target is None or target is d["card"]:
            return False
        self.move_card(d["card"].app["id"], target.app["id"])
        return True

    def move_card(self, aid, before_id=None):
        self.hub.move_card(aid, before_id)
        self.sort = "custom"
        self.layout()
        self.show_flash("已改成自訂順序（篩選那一排的「排序」可以換回來）")

    def nudge_card(self, aid, delta):
        """鍵盤也能換位置：在現在看到的順序裡往前／往後一格。"""
        seq = [a["id"] for _g, _l, apps in self.groups()[0] for a in apps]
        if aid not in seq:
            return
        i = seq.index(aid)
        j = max(0, min(len(seq) - 1, i + delta))
        if i == j:
            return
        before = seq[j] if delta < 0 else (seq[j + 1] if j + 1 < len(seq) else None)
        self.move_card(aid, before)

    def card_at(self, x, y):
        w = self.root.winfo_containing(x, y)
        while w is not None and not isinstance(w, Card):
            w = getattr(w, "master", None)
        return w

    def groups(self):
        """[(組的 id, 組名, [軟體])]：照 apps.json 的 groups，沒分組的放「其他」（釘選的在最上面的「常用」列）。"""
        gl = self.hub.cfg.get("hub", {}).get("groups", [])
        names = {g["id"]: g["name"] for g in gl}
        out, views = {}, {}
        for app in self.ordered():
            v = views[app["id"]] = self.hub.view(app)
            if not self.matches(app, v):
                continue
            gid = app.get("group") if app.get("group") in names else GROUP_OTHER
            out.setdefault(gid, []).append(app)
        keys = [g["id"] for g in gl] + [GROUP_OTHER]
        label = dict(names, **{GROUP_OTHER: GROUP_OTHER})
        return [(k, label[k], out[k]) for k in keys if k in out], views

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
        lbl = tk.Label(n, text=st["text"], font=self.f.body, fg=t["text"], bg=t["warn_bg"], anchor="w",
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

    def layout(self):
        try:
            if not self.inner.winfo_exists():
                return
        except (AttributeError, tk.TclError):
            return
        t = self.t
        cols = self._cols = self.columns()
        self.draw_filters()
        groups, views = self.groups()
        for sec in self.sections.values():
            sec["frame"].grid_remove()
        visible = set()
        closed = set(self.hub.ui_get("groups_closed", []) or [])
        was_shown = getattr(self, "_shown", None)
        r = 4                   # 0 是標題列、1 是提醒、2 是常用、3 是篩選
        for gid, label, apps in groups:
            sec = self.sections.get(gid)
            if sec is None:
                frame = tk.Frame(self.inner, bg=tall_bg(self.inner, t["bg"]))
                frame.columnconfigure(0, weight=1)
                # 分組標題：點整列（或 Tab 過來按 Enter）收起／展開，記住上次的狀態（v0.15.0）
                head = tk.Label(frame, font=self.f.h3, fg=t["sub"], bg=t["bg"], anchor="w", cursor="hand2",
                                takefocus=1, highlightthickness=1, highlightbackground=t["bg"],
                                highlightcolor=t["accent"])
                head.grid(row=0, column=0, sticky="ew", pady=(6, 8))
                for seq in ("<ButtonRelease-1>", "<Return>", "<space>"):
                    head.bind(seq, lambda e, g=gid: self.toggle_group(g))
                grid = tk.Frame(frame, bg=tall_bg(frame, t["bg"]))
                grid.grid(row=1, column=0, sticky="ew")
                sec = self.sections[gid] = {"frame": frame, "head": head, "grid": grid}
            shut = gid in closed
            sec["head"].configure(text=group_title(label, apps, views, shut, self.hub.show_owner),
                                  wraplength=self._head_wrap(), justify="left")
            sec["frame"].grid(row=r, column=0, sticky="ew", padx=PAD, pady=(4, 6))
            r += 1
            grid = sec["grid"]
            if shut:                 # 收起：卡片照樣建好（收更新、跳到卡片都還找得到），只是整塊不顯示
                grid.grid_remove()
            else:
                grid.grid()
            for i in range(MAX_COLS):
                grid.columnconfigure(i, weight=1 if i < cols else 0, uniform="c" if i < cols else "")
            for i, app in enumerate(apps):
                card = self.cards.get(app["id"])
                if card is None or card.master is not grid:
                    if card is not None:
                        card.destroy()
                    card = self.cards[app["id"]] = Card(grid, self, app)
                    card.refresh(views[app["id"]])
                c = i % cols
                card.grid(row=i // cols, column=c, sticky="nsew",
                          padx=(0 if c == 0 else GAP // 2, 0 if c == cols - 1 else GAP // 2), pady=(0, GAP))
                visible.add(app["id"])
                if not shut and was_shown is not None and app["id"] not in was_shown:
                    card.fade_in()          # 搜尋、篩選、展開分組後新出現的卡片
        for aid, card in self.cards.items():
            if aid not in visible:
                card.grid_remove()
        self._shown = {aid for g, _l, apps in groups if g not in closed for aid in (a["id"] for a in apps)}
        if groups:
            self.empty.grid_remove()
        else:
            self.draw_empty()
            self.empty.grid(row=r, column=0, sticky="ew")
        self._queue_header()

    def toggle_group(self, gid):
        closed = list(self.hub.ui_get("groups_closed", []) or [])
        if gid in closed:
            closed.remove(gid)
        else:
            closed.append(gid)
        self.hub.ui_set("groups_closed", closed)
        self.layout()
        return "break"

    def empty_state(self):
        """沒有卡片可以顯示時：(一句話, 說明, [(按鈕字, 動作)])。"""
        q = self.search.get().strip()
        name = dict(self.FILTERS).get(self.filter, "")
        clear = ("清除搜尋", lambda: self.search.set(""))
        show_all = ("看全部", lambda: self.set_filter("all"))
        if q and self.filter != "all":
            return (f"「{name}」裡找不到「{q}」", "換個關鍵字，或在全部的軟體裡找。",
                    [clear, ("在全部裡找", lambda: self.set_filter("all"))])
        if q:
            return (f"找不到「{q}」", "可以打軟體的名字或簡介裡的字；指令（收更新、外觀…）在 Ctrl+K。",
                    [clear, ("打開指令面板", self.open_palette)])
        if self.filter == "receive":
            return "沒有等你收的新版", "Claude 推了新的版本到 pending，這裡才會有。", [("檢查更新", lambda: self.start_refresh(
                auto=False)), show_all]
        if self.filter == "update":
            return "都是最新版", "沒有要更新的軟體。", [("檢查更新", lambda: self.start_refresh(auto=False)), show_all]
        if self.filter != "all":
            return f"「{name}」裡沒有軟體", "", [show_all]
        return "還沒有軟體", "把有 yeep.json 的資料夾加進來，或看怎麼接上 Yeep Hub。", [
            ("加資料夾…", self.on_add_folder), ("說明", self.open_dev_help)]

    def draw_empty(self):
        title, sub, btns = self.empty_state()
        self.empty_lbl.configure(text=title, wraplength=max(200, self.scroll.canvas.winfo_width() - 4 * PAD))
        self.empty_sub.configure(text=sub, wraplength=max(200, self.scroll.canvas.winfo_width() - 4 * PAD))
        for w in self.empty_btns.winfo_children():
            w.destroy()
        for i, (text, fn) in enumerate(btns):
            Btn(self.empty_btns, self, text, command=fn, kind="primary" if i == 0 else "secondary").grid(
                row=0, column=i, padx=4)
        return title

    def draw_filters(self):
        self.filters.clear()
        views = [self.hub.view(a) for a in self.hub.apps()]
        counts = {"all": len(views),
                  "update": sum(1 for v in views if card_status(v) == "update"),
                  "receive": sum(1 for v in views if has_pending(v)),
                  "installed": sum(1 for v in views if v["is_installed"]),
                  "missing": sum(1 for v in views if not v["is_installed"])}
        for key, name in self.FILTERS:
            if key == "receive" and not self.hub.show_owner:
                continue
            if key not in ("all",) and not counts[key] and self.filter != key:
                continue        # 沒有東西的篩選不顯示，免得一排都是 0
            self.filters.add(Btn(self.filters, self, f"{name}　{counts[key]}",
                                 kind="chip_on" if self.filter == key else "chip",
                                 command=lambda k=key: self.set_filter(k)))
        self.filters.add(Btn(self.filters, self, dict(self.SORTS).get(self.sort, "排序：常用的在前"),
                             kind="chip", command=self.toggle_sort))
        # v0.24.0：左邊是篩選和排序（chip），一條細線之後是動作（沒有框的 ghost），一眼分得出來；
        # 體檢沒事時只是一顆淡淡的「♥ 體檢」，有要注意的才變橘色、寫幾個
        sep = tk.Frame(self.filters, bg=self.t["border"], width=1, height=self.f.chip.metrics("linespace") + 8)
        sep.wrap = False
        self.filters.add(sep)
        self.filters.add(Btn(self.filters, self, "☰ 版本紀錄", kind="ghost", command=self.open_versions))
        issues = self.health_issues()
        self.health_btn = Btn(self.filters, self, ("♥ 體檢" if not issues else f"♥ 體檢：{len(issues)} 個要注意"),
                              kind="ghost" if not issues else "chip", command=self.open_health)
        if issues:
            self.health_btn.configure(fg=self.t["warn"])
            self.health_btn.fg_override = self.t["warn"]        # 滑鼠移過去也維持橘色
        self.filters.add(self.health_btn)
        self.filters.add(Btn(self.filters, self, "⌘ 指令　Ctrl+K", kind="ghost", command=self.open_palette))

    def set_filter(self, key):
        self.filter = key
        self.layout()

    SORTS = (("used", "排序：常用的在前"), ("name", "排序：名稱"), ("custom", "排序：自訂（拖曳卡片）"))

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

    def focus_search(self):
        self.scroll.canvas.yview_moveto(0)
        self.search_entry.focus_set()
        return "break"

    def open_first(self):
        """搜尋框按 Enter：打開第一個看得到、可以開的軟體。"""
        for _gid, _label, apps in self.groups()[0]:
            for app in apps:
                card = self.cards.get(app["id"])
                if card is not None and card.open_btn is not None and not card.open_btn.instate(["disabled"]):
                    self.open_app(card)
                    return "break"
        return "break"

    # ---- 指令面板、數字鍵、全域快捷鍵、版本紀錄 ----
    KB_KEYS = ("Left", "Right", "Up", "Down", "Return", "Escape", "u", "r")

    def kb_cards(self):
        """畫面上看得到的卡片，照位置排（上到下、左到右）：[(y, x, card)]。"""
        out = []
        for c in self.cards.values():
            try:
                if c.winfo_ismapped():
                    out.append((c.winfo_rooty(), c.winfo_rootx(), c))
            except tk.TclError:
                pass
        return sorted(out, key=lambda t: (t[0], t[1]))

    def kb_select(self, aid):
        old, self.kb_aid = self.kb_aid, aid
        for a in (old, aid):
            c = self.cards.get(a) if a else None
            if c is not None:
                try:
                    c.configure(highlightbackground=c.edge())
                except tk.TclError:
                    pass
        if aid and aid in self.cards:
            self.scroll_to(self.cards[aid])
        return aid

    def kb_move(self, key):
        """方向鍵在卡片間移動（v0.32.0）：左右＝前一張／下一張；上下＝上一列／下一列裡最靠近的那張。"""
        rows = self.kb_cards()
        if not rows:
            return None
        ids = [c.app["id"] for _y, _x, c in rows]
        if self.kb_aid not in ids:
            return self.kb_select(ids[0])
        i = ids.index(self.kb_aid)
        if key in ("Left", "Right"):
            j = max(0, min(len(ids) - 1, i + (1 if key == "Right" else -1)))
            return self.kb_select(ids[j])
        y0, x0, _c = rows[i]
        cand = [(y, x, c) for y, x, c in rows if (y > y0 + 4 if key == "Down" else y < y0 - 4)]
        if not cand:
            return self.kb_aid
        y1 = min(y for y, _x, _c in cand) if key == "Down" else max(y for y, _x, _c in cand)
        best = min((t for t in cand if abs(t[0] - y1) <= 4), key=lambda t: abs(t[1] - x0))
        return self.kb_select(best[2].app["id"])

    def kb_act(self, key):
        card = self.cards.get(self.kb_aid) if self.kb_aid else None
        if key == "Escape":
            return self.kb_select(None)
        if card is None:
            return None
        btn = {"Return": card.open_btn, "u": card.update_btn, "r": card.receive_btn}.get(key)
        if btn is None:
            return None
        try:
            if btn.instate(["disabled"]):
                return None
            btn.invoke()
        except tk.TclError:
            return None
        return key

    def on_key(self, e):
        """數字鍵 1–9：打開常用列的第幾個（游標在輸入框裡時不算，才能打字）。
        方向鍵選卡片，Enter 開啟、U 更新、R 收更新（一樣會先問你）、Esc 取消選取（v0.32.0）。"""
        if getattr(e, "keysym", "") in self.KB_KEYS:
            try:
                cls = e.widget.winfo_class()
                ours = e.widget.winfo_toplevel() is self.root
            except (tk.TclError, AttributeError):
                return None
            if (not ours or cls in ("Entry", "TEntry", "Text", "Spinbox", "TCombobox") or int(e.state) & 0x0004
                    or self.palette is not None):
                return None
            if e.keysym in ("Left", "Right", "Up", "Down"):
                self.kb_move(e.keysym)
                return "break"
            if self.kb_aid and (e.keysym != "Return" or cls not in ("Button", "TButton")):
                return "break" if self.kb_act(e.keysym) is not None or e.keysym == "Escape" else None
            return None
        if e.char and e.char in "123456789" and len(e.char) == 1:
            try:
                cls = e.widget.winfo_class()
            except (tk.TclError, AttributeError):
                return None
            if cls in ("Entry", "TEntry", "Text", "Spinbox", "TCombobox"):
                return None
            if e.widget.winfo_toplevel() is not self.root:
                return None
            if int(e.state) & 0x0004:            # Ctrl 按著
                return None
            pins = [p for p in self.pins if self.hub.app(p)]
            i = int(e.char) - 1
            if i < len(pins):
                self.dock_open(pins[i])
                return "break"
        return None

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
            self.root.lift()
            self.root.attributes("-topmost", True)
            self._later(300, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
            return True
        except tk.TclError:
            return False

    def _later(self, ms, fn):
        """排一次性的工作，close() 時一起取消（第 13 條；v0.10.0）。"""
        box = {}

        def run():
            self._later_jobs.discard(box.get("id"))
            if not self._closed:
                fn()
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

    def tray_ok(self):
        return bool(self.tray is not None and self.tray.ok)

    def close_mode(self):
        """✕ 要做什麼。右下角有圖示（Windows）時預設藏到那裡，不然縮到工作列。"""
        default = "tray" if self.tray_ok() else "minimize"
        m = self.hub.ui_get("close_mode", default)
        if m == "tray" and not self.tray_ok():
            m = "minimize"            # 沒有圖示（Mac、或放不上去）就縮到工作列，不然叫不回來
        return m if m in dict(self.CLOSE_MODES) else default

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
            if mode in ("hide", "tray"):
                self.root.withdraw()
            else:
                self.root.iconify()
        except tk.TclError:
            pass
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
        if self.maybe_restart_self():               # 收了 Yeep Hub 自己的更新：在背景換成新版（v0.13.0）
            return
        try:
            news = self.hub.receive_news() if self.hub.owner_mode else []
        except Exception:  # noqa: BLE001
            news = []
        for aid, text in news:
            self.notify("收更新", text, app=aid, open_log="沒有發佈" in text)
            card = self.cards.get(aid)
            if card is not None:
                card.refresh(self.hub.view(card.app))
        if news:
            ids = {a for a, _t in news}
            self.run_bg(None, lambda: self.hub.refresh(auto=True, only=ids), lambda *_a: self.refresh_cards(changed_only=True))
        self.bg_watch()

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

    def notify(self, title, text, app=None, open_log=False, update=False):
        """Windows 通知（右下角圖示的氣球）；沒有圖示就在動態島說。回傳有沒有跳通知。
        app／open_log（v0.13.0）：點了通知就打開 Yeep Hub、跳到那張卡片（沒發佈的直接打開「看紀錄」）。
        update（v0.22.0）：點了通知就直接開始更新那個軟體（Windows 的氣球通知放不了按鈕，所以點通知本身＝按「更新」）。"""
        self._last_note = {"app": app, "log": bool(open_log), "update": bool(update)}
        if self.tray_ok() and self.tray.notify(f"{self.hub.name}：{title}", text):
            return True
        self.show_flash(text, secs=10, force=True)
        return False

    def on_tray(self, action):
        if action == "balloon":                 # 點了通知（v0.13.0）
            note = self._last_note or {}
            self.show_window()
            aid = note.get("app")
            if aid and aid in self.cards:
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

    # ---- 在背景自動檢查更新、關掉時自動更新（v0.12.0）----
    AUTO_CHECK_S = 4 * 3600          # 預設；「⋯」→「自動檢查更新」可以改（v0.13.0）
    CLOSE_WATCH_MS = 30000
    CHECK_CHOICES = (("1", "每 1 小時"), ("4", "每 4 小時"), ("12", "每 12 小時"), ("morning", "每天"),
                     ("off", "不自動檢查"))
    CHECK_TIME = "08:30"             # 「每天」的時間，預設早上 8:30；可以自己填（v0.14.0）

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

    def toggle_ui(self, key, default, on_text, off_text):
        on = not self.hub.ui_get(key, default)
        self.hub.ui_set(key, on)
        self.show_flash(on_text if on else off_text, force=True)
        if key == "auto_check":
            self.schedule_auto_check()
        return on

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

    def tell_news_pending_updates(self):
        """剛打開「自動更新」：現在就有新版的那幾個也一起自動更新。"""
        n = 0
        for aid, card in list(self.cards.items()):
            if card.v.get("update") and not card.v.get("hidden") and self.auto_update(aid):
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
        try:
            offline = self.hub.offline_mode()
        except Exception:  # noqa: BLE001
            offline = False
        if not offline:
            self.start_refresh(auto=True)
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
        try:
            offline = self.hub.offline_mode()
        except Exception:  # noqa: BLE001
            offline = False
        if offline or self._quick_busy:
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
                    self.refresh_cards(changed_only=True)
                    self.tell_news()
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
        if self.hub.auto_update_on():                  # v0.22.0：發佈後自動更新 → 不說「有新版」，自己裝好再說
            started = [a for k, a, _v in new if k == "update" and self.auto_update(a)]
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
        one_update = len(new) == 1 and new[0][0] == "update"
        if one_update:
            text += "（點這裡就更新）"
        self.notify("檢查更新", text, app=new[0][1], update=one_update)
        return text

    def auto_update(self, aid):
        """發佈後自動更新（v0.22.0）：沒開著 → 直接裝；開著 → 先下載驗證好、你關掉時裝；看不出來 → 下次從 Yeep Hub 打開時先更新。
        簽章、版本、空間照舊檢查（和按「更新」同一條路），不會替你關掉軟體。開始了回傳 True。"""
        card = self.cards.get(aid)
        if card is None or card.busy or not card.v.get("update") or card.v.get("dev_folder"):
            return False
        name, ver = card.app["name"], (card.v.get("published") or {}).get("version")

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
            self.after_change(card)

        self.run_bg(card, lambda: self.hub.preflight(card.app, None), after_check, "自動更新：檢查空間和是不是開著…")
        return True

    def start_close_watch(self):
        """有「關掉時自動更新」的軟體：每 30 秒看一下關了沒（在背景執行緒看，不卡畫面），關了就裝、跳通知。"""
        if self._close_job is not None or self._closed or not self.hub.install_on_close():
            return False
        self._close_job = self.root.after(self.CLOSE_WATCH_MS, self._close_tick)
        return True

    def _close_tick(self):
        self._close_job = None
        if self._closed:
            return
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
        self.start_close_watch()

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

    def self_outdated(self):
        """硬碟上的 Yeep Hub 比正在跑的新（收更新、更新完）→ 新的版本號；不然 None。"""
        # 看「重新打開時會跑的那一份」（這個程式資料夾的 release.json）：新開的一定就是這個版本，不會一直重開
        disk = _disk_version()
        return disk if disk and sources.newer(disk, __version__) else None

    def busy_anything(self):
        return any(c.busy for c in self.cards.values()) or bool(self._batch) or bool(self.hub.install_on_close())

    def maybe_restart_self(self, spawn=None):
        """藏在背景、沒在忙、硬碟上已經是新版 → 自己換成新版（開一個新的 Yeep Hub 在背景，再結束這個）。回傳有沒有換。
        在前面開著的時候不換（卡片會說「開著的是 v…」），免得你正在用的視窗突然不見。"""
        new = self.self_outdated()
        if not new or not self.hidden() or self.busy_anything() or getattr(self.hub, "demo_root", None):
            return False
        try:
            if self.on_quit is not None:             # 先放掉「只開一個」：新的那個才不會以為已經有一個開著
                self.on_quit()
                self.on_quit = None
            (spawn or _spawn_background)()
        except OSError:
            return False
        self.notify("更新", f"Yeep Hub 已換成新版 v{new}（在背景重新開好了）")
        self.hub.log_event("update", "yeephub", f"在背景換成新版 v{new}")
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

    def toggle_ai_auto(self):
        on = not self.hub.ui_get("ai_auto", False)
        self.hub.ui_set("ai_auto", on)
        if on and self.ai is None:
            self.ai_start()
        self.show_flash("打開 Yeep Hub 時會自動開 AI 連線" if on else "AI 連線不再自動開", force=True)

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

    def set_close_mode(self, mode):
        self.hub.ui_set("close_mode", mode)
        self.show_flash(dict(self.CLOSE_MODES).get(mode, ""), force=True)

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
            try:
                self.root.destroy()
            except tk.TclError:
                pass

    def on_instance(self, action, arg=None):
        """又從捷徑打開了一次（instance.py 交過來的）：叫出這個視窗；open 就順便打開那個軟體。"""
        if action == "ai_ask":
            self.ai_asked()
            return
        self.show_window()
        if action == "open" and arg and arg in self.cards:
            self.dock_open(arg)

    def open_palette(self):
        if self.palette is not None:
            try:
                self.palette.top.lift()
                self.palette.entry.focus_force()
                return "break"
            except tk.TclError:
                self.palette = None
        self.palette = Palette(self)
        return "break"

    def open_versions(self, tab="released"):
        if self.versions_dlg is not None:
            self.versions_dlg.close()
        self.versions_dlg = VersionsDialog(self, tab)

    def _card_do(self, aid, fn):
        """指令面板要對某張卡片做事：先讓卡片出現（捲過去），再按它的按鈕。"""
        def go():
            card = self.jump_to(aid)
            if card is not None:
                fn(card)
        return go

    def palette_items(self):
        """指令面板的項目：[{text, hint, keys, run}]。最近開過的、釘選的軟體排前面。"""
        items, acts = [], []
        apps = self.hub.apps()
        first = self.hub.recent(9) + [p for p in self.pins if p not in self.hub.recent(9)]
        order = {aid: i for i, aid in enumerate(first)}
        apps = sorted(apps, key=lambda a: (order.get(a["id"], 99), apps.index(a)))
        for a in apps:
            aid, name = a["id"], a["name"]
            v = self.hub.view(a)
            st = card_status(v)
            keys = f"{aid} {a.get('orig_name', '')} {a.get('tagline', '')} open 開"
            if v["is_installed"] and not v["website_only"] or a.get("role") == "hub":
                pin = self.pins.index(aid) + 1 if aid in self.pins and self.pins.index(aid) < 9 else None
                items.append({"text": f"打開 {name}", "keys": keys,
                              "hint": f"按 {pin}" if pin else (_ago(self.hub.last_opened(aid)) or ""),
                              "run": lambda i=aid: self.dock_open(i)})
            else:
                items.append({"text": f"看 {name}", "keys": keys, "hint": "還沒裝" if st == "missing" else "",
                              "run": lambda i=aid: self.jump_to(i)})
            pub = (v.get("published") or {}).get("version")
            if st == "update":
                acts.append({"text": f"更新 {name} 到 v{pub}", "keys": f"{aid} update 更新", "hint": "有新版",
                             "run": self._card_do(aid, lambda c: self.start_update(c))})
                acts.append({"text": f"暫停更新 {name} 1 週", "keys": f"{aid} pause 暫停 略過", "hint": "",
                             "run": self._card_do(aid, lambda c: c.on_pause())})
            if has_pending(v) and self.hub.show_owner and v.get("owner"):
                acts.append({"text": f"收更新 {name} v{v['pending']['version']}", "keys": f"{aid} receive 收",
                             "hint": "擁有者・會先確認", "run": self._card_do(aid, lambda c: c.on_receive())})
        acts += [
            {"text": "檢查更新", "keys": "check refresh F5 查", "hint": "F5", "run": lambda: self.start_refresh(auto=False)},
            {"text": "版本紀錄：已發佈", "keys": "versions notes worklog 版本 紀錄", "hint": "",
             "run": lambda: self.open_versions("released")},
        ]
        if self.hub.show_owner:
            acts.append({"text": "版本紀錄：待收", "keys": "versions pending worklog 版本 待收", "hint": "擁有者",
                         "run": lambda: self.open_versions("pending")})
            if self.receive_cards():
                acts.append({"text": "一個一個收…", "keys": "receive all one by one 一個一個 收更新 依序", "hint": "擁有者・先勾要收的",
                             "run": self.open_receive_batch})
        acts += [{"text": f"外觀：{nm}", "keys": f"theme look {k} 外觀 主題", "hint": "現在用的" if k == self.theme else "",
                  "run": lambda k=k: self.set_theme(k)} for k, nm in THEME_ORDER]
        acts += [
            {"text": "結束專注" if self.focus_active() else "專注模式（2 小時）",
             "keys": "focus 專注 安靜 勿擾 quiet", "hint": self.focus_text(),
             "run": self.focus_off if self.focus_active() else (lambda: self.focus_on(2))},
            {"text": "整理空間", "keys": "clean 清理 暫存 空間 cleanup", "hint": "", "run": self.do_housekeep},
            {"text": "加入既有資料夾…", "keys": "add folder yeep.json 加入 資料夾 locate", "hint": "", "run": self.on_add_folder},
            {"text": "動態", "keys": "activity history timeline 動態 紀錄 發生", "hint": "", "run": self.open_activity},
            {"text": "這週小結", "keys": "weekly review week 週 回顧 統計 小結 summary", "hint": "", "run": self.open_activity},
            {"text": "結束展示模式" if self.hub.present else "展示模式（藏起路徑、即時數據、擁有者按鈕）",
             "keys": "present demo projector 展示 投影 簡報 隱私 藏", "hint": "", "run": self.toggle_present},
            {"text": "結束 Yeep Hub", "keys": "quit exit close 結束 關閉 離開", "hint": "（按 ✕ 只會縮到工作列）",
             "run": self.quit_app},
            {"text": "體檢", "keys": "health doctor check 體檢 問題 健康", "hint": "", "run": self.open_health},
        ] + ([{"text": "收更新前檢查", "keys": "receive check 收更新 檢查 能不能收", "hint": "擁有者",
               "run": self.open_receive_check}] if self.hub.show_owner else []) + [
            {"text": "迷你列", "keys": "mini dock bar 迷你 邊緣 小工具列", "hint": "", "run": self.open_minibar},
            {"text": "外掛…", "keys": "plugin extension 外掛 擴充", "hint": "", "run": self.open_plugins},
            {"text": "匯出設定…", "keys": "export backup 匯出 備份 設定", "hint": "", "run": self.on_export},
            {"text": "匯入設定…", "keys": "import restore 匯入 還原 設定", "hint": "", "run": self.on_import},
            {"text": "排法：換成" + self._view_text()[2:], "keys": "compact view list 排法 精簡 完整 列表 卡片", "hint": "",
             "run": self.toggle_view},
            {"text": "設定…", "keys": "settings preferences 設定 開關 選項", "hint": "", "run": self.open_settings},
            {"text": "AI 連線…", "keys": "ai mcp claude 連線", "hint": "", "run": self.on_ai},
            {"text": "搜尋卡片", "keys": "search find 找", "hint": "Ctrl+F", "run": self.focus_search},
        ]
        for app in self.hub.apps():                    # 帶資料打開（v0.17.0）
            for to, name, ctx in self.hub.handoffs(app["id"]):
                acts.append({"text": f"用 {name} 打開 {app['name']} 現在的 {'、'.join(f'{k} {v}' for k, v in ctx.items())}",
                             "keys": f"handoff 帶 打開 {name} {app['name']} " + " ".join(ctx.values()), "hint": "帶資料",
                             "run": lambda f_=app["id"], to=to, ctx=ctx: self.handoff(f_, to, ctx)})
        for x in self.hub.app_sets():
            if x["apps"]:
                acts.append({"text": f"打開組合：{x['name']}", "keys": "set group 組合 一起 " + x["name"],
                             "hint": "＋".join(self.hub.app(a)["name"] for a in x["apps"]),
                             "run": lambda n=x["name"]: self.open_app_set(n)})
        for key, nm in self.FILTERS:
            if key == "receive" and not self.hub.show_owner:
                continue
            acts.append({"text": f"只看：{nm}" if key != "all" else "看全部", "keys": f"filter 篩選 {key}", "hint": "",
                         "run": lambda k=key: self.set_filter(k)})
        # 有東西要處理時，動作排在前面
        urgent = [x for x in acts if x["hint"] in ("有新版", "擁有者・會先確認")]
        rest = [x for x in acts if x not in urgent]
        return urgent + items + rest

    SAMPLE_RE = re.compile(r"^[A-Za-z]{0,8}[-_]?\d[A-Za-z0-9_\-]{0,23}$")
    SAMPLE_WHERE = {"magictool": "樣品頁", "lowtempanalysis": "資料庫裡這顆的量測", "notebook": "這顆的 Notebook"}

    def palette_sample_items(self, q):
        """指令面板打樣品編號（例如 901、P038）→ 每個認得 sample 的軟體一列「用 X 打開」（v0.25.0）。
        只放一封帶 sample 的訊息（和卡片的「帶資料打開」一樣），對方沒開就幫你打開。"""
        q = (q or "").strip()
        if len(q) < 3 or " " in q or not self.SAMPLE_RE.match(q):
            return []
        out = []
        for b in self.hub.apps():
            if "sample" in (b.get("accepts") or []):
                where = self.SAMPLE_WHERE.get(b["id"], "")
                out.append({"text": f"樣品 {q}：用 {b['name']} 打開" + (f"（{where}）" if where else ""),
                            "keys": "", "hint": "樣品編號",
                            "run": lambda to=b["id"]: self.handoff(None, to, {"sample": q})})
        return out

    def palette_deep_items(self):
        """指令面板找得到的「更新說明」和「動態」（v0.16.0，例如打「背景」找到哪一版加了背景收更新）。只讀這台電腦存的資料。"""
        out = []
        for app in self.hub.apps():
            pub, _ = self.hub.store.get_cache(app["id"], "published")
            pend, _ = self.hub.store.get_cache(app["id"], "pending")
            rows = []
            if pend and self.hub.show_owner:
                pts = (pend.get("worklog") or {}).get("points") or []
                rows.append((pend.get("version"), "待收", pts))
            if pub:
                rows.append((pub.get("version"), "", pub.get("notes") or []))
                rows += [(h[0], "", h[2] if len(h) > 2 else []) for h in (pub.get("history") or []) if h]
            for ver, tag, notes in rows:
                for n in notes:
                    n = one_line(n, 80)
                    if not n:
                        continue
                    out.append({"text": f"{app['name']} v{ver}：{n}", "hint": "待收的重點" if tag else "更新說明",
                                "keys": f"{app['name']} {ver} {n} 更新說明 版本",
                                "run": lambda a=app["id"]: self.jump_to(a)})
        for e in self.hub.events()[:200]:
            try:
                name = self.hub.app(e["app"])["name"] if e.get("app") else ""
            except KeyError:
                name = e.get("app") or ""
            when = time.strftime("%m/%d %H:%M", time.localtime(float(e.get("t", 0))))
            out.append({"text": f"{when} {name}{'：' if name else ''}{e.get('text', '')}"[:90], "hint": "動態",
                        "keys": f"{name} {e.get('text', '')} {e.get('kind', '')} 動態",
                        "run": lambda a=e.get("app"): self.open_activity(a)})
        return out

    def visible_cards(self):
        return [c for c in self.cards.values() if c.winfo_ismapped()]

    def after_change(self, card):
        card.refresh(self.hub.view(card.app))
        self.draw_filters()
        self.draw_dock()                # 有新版、最近開過、常用三列都可能變
        self.island_changed()
        self._queue_header()

    def close(self):
        self._closed = True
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
        for dlg in list(self.log_dlgs) + [self.settings_dlg, self.rollback_dlg, self.plugins_dlg, self.activity_dlg, self.health_dlg, self.minibar,
                                           self.receive_dlg, self.check_dlg, self.summary_dlg]:
            if dlg is not None:
                dlg.close()
        self.plugins_dlg = self.activity_dlg = self.health_dlg = self.minibar = self.receive_dlg = None
        self.check_dlg = self.summary_dlg = None
        for job in (self._after, self._layout_job, self._header_job, self._flash_job, self._focus_job,
                    self._idle_job, self._data_job, self._job_chain, self._dpi_job, self._mark_job,
                    self._settle_job, self._live_job, self._desk_job, self._bg_job, self._auto_job,
                    self._close_job, getattr(self, "_remind_job", None), getattr(self, "_quick_job", None),
                    getattr(self, "_lazy_job", None)):
            if job:
                try:
                    self.root.after_cancel(job)
                except Exception:  # noqa: BLE001
                    pass
        self._after = self._layout_job = self._header_job = self._flash_job = self._focus_job = None
        self._idle_job = self._data_job = self._job_chain = self._dpi_job = self._mark_job = None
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

    # ---- 背景工作 ----
    def run_bg(self, card, fn, done, busy_text=""):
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
            try:
                if cd.winfo_exists():
                    cd.progress(stage, d, total)
            except tk.TclError:
                pass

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
            try:
                if not (card.winfo_exists() and card.busy):
                    continue
            except tk.TclError:
                continue
            text = text.strip()
            if text == card.recv_line:
                continue
            card.recv_line = text
            card.update_btn_progress()                      # 「收更新」那顆自己顯示 3/4（v0.15.0）
            act = "收更新：" + text[:60]
            if act != card.activity:
                card.activity, island = act, True
            left = card.receive_left()                      # 大約還要多久（v0.16.0，最近 5 次的中位數）
            card.say("背景收更新：" + text[:120] + (f"　·　{left}" if left else ""))
        self.update_tray_tip()                              # 一樣的字 tray 自己不送（v0.14.0）
        if island:
            self.island_changed()

    def _poll(self):
        progs = {}                                       # v0.19.0：這一輪每個軟體最後一筆下載進度
        try:
            while True:
                item = self.q.get_nowait()
                if item[0] == "progress":
                    progs[item[1]] = item
                    continue
                if item[0] == "ai":
                    _, fn, box, ev = item
                    self.root.after(0, lambda f=fn, b=box, e=ev: self._ai_call(f, b, e))
                    continue
                if item[0] == "aievent":
                    self._ai_show_event(*item[1:])
                    continue
                if item[0] == "hotkey":
                    self.summon()
                    continue
                if item[0] == "instance":
                    self.on_instance(item[1], item[2] if len(item) > 2 else None)
                    continue
                if item[0] == "tray":
                    self.on_tray(item[1])
                    continue
                if item[0] == "recvline":            # 背景收更新的進度（v0.12.0）：先記著，v0.19.0 起併在一起更新
                    _, card, text = item
                    self._recv_pending[card] = text
                    continue
                if item[0] == "openfail":
                    _, card, code, log = item
                    self.hub.mark_open_failed(card.app["id"], code)
                    if card.winfo_exists():
                        card.fail = {"code": code, "log": log, "tail": procs.tail(log) if log else ""}
                        card.say(f"{card.app['name']} 沒有開起來", error=True)
                        card.refresh(self.hub.view(card.app))
                    continue
                card, done, res, err = item
                if card is not None:
                    self._apply_progress(progs, card)     # 它的結果之前的進度先畫（不會在完成之後又跳回進度）
                    self._recv_pending.pop(card, None)
                if card is not None and card.winfo_exists():
                    card.set_busy(False)
                done(card, res, err)
        except queue.Empty:
            pass
        except tk.TclError:
            pass
        self._apply_progress(progs)
        if self._recv_pending:
            self._flush_recv()
        try:
            self._after = self.root.after(100, self._poll)
        except tk.TclError:
            pass

    def progress_cb(self, card):
        return lambda stage, d, total: self.q.put(("progress", card, stage, d, total))

    def card_sig(self, card, v):
        """這張卡片畫出來會不會不一樣（v0.32.0）：資料、排法、釘選、展示／專注、正在忙的狀態都一樣就不用重畫。
        卡片上有「幾分鐘前」這種字，所以每 10 分鐘算一次不一樣。"""
        try:
            data = json.dumps(v, sort_keys=True, default=str, ensure_ascii=False)
        except (TypeError, ValueError):
            return None
        return (data, self.list_mode, self.compact, self.theme, card.app["id"] in self.pins, card.busy, card.stage,
                card.bg_receiving, self.hub.present, self.focus_active(), json.dumps(card.app, sort_keys=True, default=str),
                int(time.time() // 600))

    def refresh_cards(self, changed_only=False):
        """重畫卡片。changed_only（v0.32.0）：只查了幾個軟體的時候用（新版一發佈就通知、剛發佈再查一次）——
        資料沒變的卡片不重畫。其他時候照舊全部重畫（卡片還會讀設定、即時數據，那些不在 view 裡）。"""
        for app in self.hub.apps():
            card = self.cards.get(app["id"])
            if card is not None:
                v = self.hub.view(app)
                sig = self.card_sig(card, v)
                if changed_only and sig is not None and sig == getattr(card, "_sig", None):
                    card.v = v
                    continue
                card.refresh(v)
                card._sig = sig
        self.draw_dock()
        self.island_changed()
        self.layout()
        self.watch_receiving()
        self.schedule_publish_recheck()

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
        self.run_bg(None, lambda: self.hub.refresh(auto=True, only=ids), lambda *_a: self.refresh_cards(changed_only=True))

    def start_refresh(self, auto=True):
        self._refresh_t = time.time()
        self.check_btn.state(["disabled"])
        self.status.configure(text="檢查更新中…")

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

        self.run_bg(None, lambda: self.hub.refresh(auto=auto), done)

    def open_app(self, card):
        aid = card.app["id"]
        card.fail = None

        def go():
            staged = self.hub.apply_staged(aid, progress=lambda d, total: self.q.put(("progress", card, "install",
                                                                                      d, total)))
            return staged, self.hub.open(aid)

        card.activity = "打開中…"

        def done(card, res, err):
            if err:
                card.say(f"打不開：{err}", error=True)
            else:
                staged, info = res
                card.say((f"已先更新到 v{staged}，" if staged else "") + "已在背景打開，視窗幾秒內會出現")
                self.show_flash(f"{card.app['name']} 已在背景打開，視窗幾秒內會出現")
                self.watch_open(card, info)
                if not getattr(self.hub, "demo_root", None):
                    jumplist.update_in_background(self.hub)   # 工作列右鍵的「最近用過」跟著更新
            self.after_change(card)

        self.run_bg(card, go, done)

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
        aid = card.app["id"]

        def download(fn, done_cb, text):
            ev = threading.Event()
            self.run_bg(card, lambda: fn(ev.is_set), done_cb, text)
            card.start_stage("download", ev)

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

    def start_receive(self, card, from_queue=False, probe=None, by_ai=False):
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

        def after_probe(card, online, _err):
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

        self.run_bg(card, lambda: self.hub.online(probe), after_probe, "先看看連不連得上網路…")

    def _run_receive(self, card, batch=False, by_ai=False):
        pend = card.v.get("pending") or {}

        def done(card, res, err):
            card.bg_receiving = False
            card.recv_line = ""
            card.recv_t0 = None
            self.update_tray_tip()
            if err:
                card.say(f"收更新沒有完成：{err}", error=True)
            else:
                ok, secs = res
                why = ((self.hub.last_receive(card.app["id"]) or {}).get("why") or {}) if not ok else {}
                left = ("　（收更新視窗還開著，看完可以關掉）" if card.app["id"] in self.hub.window_left else "")
                card.say((f"收更新完成，花了 {estimate.fmt_seconds(secs)}" if ok
                          else f"收更新沒有發佈：{why.get('title') or '原因在收更新視窗最後幾行'}"
                          + ("　（按「看紀錄」看最後幾行）" if why else "")) + left, error=not ok)
                if self.hidden() and not batch:    # 藏在背景時：跳 Windows 通知（v0.11.0）；整批收的最後只跳一個總結（v0.14.0）
                    self.notify("收更新", f"{card.app['name']} v{pend.get('version')} "
                                + ("已發佈" if ok else f"沒有發佈：{why.get('title') or '看卡片'}"),
                                app=card.app["id"], open_log=not ok)
                self.hub.unqueue_receive(card.app["id"])
            self.after_change(card)
            self.check_queue()
            if batch:
                ok = bool(not err and res and res[0])
                why = ((self.hub.last_receive(card.app["id"]) or {}).get("why") or {}) if not ok else {}
                self._batch_results.append({
                    "app": card.app["id"], "name": card.app["name"], "state": "ok" if ok else "fail",
                    "version": pend.get("version"), "secs": (res[1] if res else None),
                    "text": (f"沒有完成：{err}" if err else why.get("title") or "沒有發佈"),
                    "next": why.get("next", "")})
                self._batch_done(card, ok)
            else:
                self._chain_next(not err and res and res[0])

        aid = card.app["id"]
        bg, _why = self.hub.receive_in_background(aid, confirmed=not by_ai)
        on_line = (lambda text: self.q.put(("recvline", card, text))) if bg else None
        kw = {"auto_close": True} if batch else {}
        if bg:
            kw.update(background=True, on_line=on_line)
        if not by_ai:
            kw["confirmed"] = True          # 你在 Yeep Hub 按了確定（或「一個一個收」的開始）：收更新程式不用再問（v0.13.0）
        card.bg_receiving = bool(bg)
        card.recv_t0 = time.time()
        self.run_bg(card, lambda: self.hub.receive(aid, **kw), done,
                    "在背景收更新…（不開視窗，跑完跳通知）" if bg else "收更新視窗執行中…（跑完會自動更新這張卡片）")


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
        lab = lambda text, fg="sub", font=f.body: tk.Label(top, text=text, font=font, fg=t[fg], bg=t["surface"],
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
            rb = tk.Radiobutton(box, text=PERM_TEXT[key], value=key, variable=self.perm, font=f.body,
                                fg=t["text"], bg=t["surface"], activebackground=t["surface"],
                                selectcolor=t["surface2"], command=lambda: win.ai_set_perm(self.perm.get()))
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
        tk.Label(fl, text="第一次用：讓 Claude 知道怎麼連到 Yeep Hub（擇一，做一次就好）", font=f.small, fg=t["muted"],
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


SEARCH_STATUS = {"有新版": "update", "新版": "update", "要更新": "update", "update": "update",
                 "待收": "receive", "收更新": "receive", "等你收": "receive", "pending": "receive",
                 "沒裝": "missing", "還沒裝": "missing", "未安裝": "missing",
                 "已安裝": "installed", "裝了": "installed", "installed": "installed"}


class Palette:
    """指令面板（Ctrl+K；Windows 在任何地方按 Ctrl+Alt+Y）：打字找軟體或動作，Enter 執行。
    動作都是畫面上本來就有的按鈕（收更新一樣先跳確認、擁有者才有），面板只是更快找到它。"""

    ROWS = 9

    def __init__(self, win):
        self.win = win
        root, t, f = win.root, win.t, win.f
        self.items = win.palette_items()
        self.shown, self.sel = [], 0
        self.top = top = tk.Toplevel(root, bg=t["surface"], highlightthickness=1, highlightbackground=t["accent"])
        top.title(f"{win.hub.name}：指令")
        top.transient(root)
        top.resizable(False, False)
        top.columnconfigure(0, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)
        box = tk.Frame(top, bg=t["surface2"])
        box.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 8))
        box.columnconfigure(1, weight=1)
        tk.Label(box, text="⌘", font=f.h3, fg=t["accent"], bg=t["surface2"]).grid(row=0, column=0, padx=(10, 6))
        self.text = tk.StringVar(top)
        self.entry = tk.Entry(box, textvariable=self.text, font=f.h3, bd=0, relief="flat", bg=t["surface2"],
                              fg=t["text"], insertbackground=t["text"], highlightthickness=0, width=34)
        self.entry.grid(row=0, column=1, sticky="ew", ipady=8, padx=(0, 10))
        self.list = tk.Frame(top, bg=t["surface"])
        self.list.grid(row=1, column=0, sticky="ew", padx=10)
        self.list.columnconfigure(0, weight=1)
        self.rows = []
        for i in range(self.ROWS):
            fr = tk.Frame(self.list, bg=t["surface"], cursor="hand2")
            fr.columnconfigure(1, weight=1)
            num = tk.Label(fr, font=f.small, fg=t["muted"], bg=t["surface"], width=2)
            num.grid(row=0, column=0, padx=(6, 2), pady=5)
            main = tk.Label(fr, font=f.body, fg=t["text"], bg=t["surface"], anchor="w")
            main.grid(row=0, column=1, sticky="w")
            hint = tk.Label(fr, font=f.small, fg=t["muted"], bg=t["surface"], anchor="e")
            hint.grid(row=0, column=2, sticky="e", padx=(8, 8))
            for w in (fr, num, main, hint):
                w.bind("<ButtonRelease-1>", lambda e, k=i: self.run(k))
                w.bind("<Enter>", lambda e, k=i: self.select(k))
            self.rows.append((fr, num, main, hint))
        self.empty = tk.Label(self.list, text="找不到。可以打軟體名字、樣品編號，或「收更新」「更新」「外觀」「版本」「AI」。",
                              font=f.small, fg=t["muted"], bg=t["surface"], wraplength=420, justify="left")
        foot = "↑↓ 選・Enter 執行・Esc 關"
        hk = win.hotkey
        if hk is not None and hk.ok:
            foot += f"・在任何地方按 {HK.KEY_TEXT} 叫出來"
        elif hk is not None and hk.error and HK.GlobalHotkey.supported():
            foot += f"・{hk.error}"
        tk.Label(top, text=foot, font=f.small, fg=t["muted"], bg=t["surface"], anchor="w").grid(
            row=2, column=0, sticky="ew", padx=16, pady=(6, 12))
        self.text.trace_add("write", lambda *a: self.filter())
        self.entry.bind("<Down>", lambda e: self.move(1))
        self.entry.bind("<Up>", lambda e: self.move(-1))
        self.entry.bind("<Return>", lambda e: self.run(self.sel))
        top.bind("<Escape>", lambda e: self.close())
        self.filter()
        top.update_idletasks()
        x = root.winfo_rootx() + max(0, (root.winfo_width() - top.winfo_reqwidth()) // 2)
        y = root.winfo_rooty() + 80
        top.geometry(f"+{x}+{y}")
        top.lift()
        self.entry.focus_force()

    def matches(self, q):
        raw = q.strip()
        q = raw.lower()
        if q in ("?", "？"):                       # v0.30.0：打「？」只列動作（不列每個軟體），當成快速說明
            return [it for it in self.items if not it["text"].startswith(("打開 ", "看 "))]
        if not q:                                 # 沒打字：最近用過的指令排最前面（v0.30.0）
            rec = self.win.hub.ui_get("palette_recent", []) if getattr(self, "win", None) is not None else []
            rec = [r for r in rec if isinstance(r, str)] if isinstance(rec, list) else []
            first = [it for r in rec for it in self.items if it["text"] == r]
            return first + [it for it in self.items if it not in first]
        words = q.split()
        out = []
        for it in self.items:
            hay = (it["text"] + " " + it.get("keys", "")).lower()
            if all(w in hay for w in words):
                out.append((0 if it["text"].lower().startswith(words[0]) or
                            (" " + words[0]) in (" " + it["text"].lower()) else 1, it))
        # 樣品編號（v0.25.0）：打得像樣品編號就列出「用 Magic Tool／LowTempAnalysis／Notebook 打開」
        if getattr(self, "win", None) is not None and hasattr(self.win, "palette_sample_items"):
            out += [(1, it) for it in self.win.palette_sample_items(raw)]
        # 打了字才找更新說明和動態（v0.16.0）：排在軟體和動作後面，最多 20 筆
        if len(q) >= 2 and getattr(self, "win", None) is not None:
            if getattr(self, "deep", None) is None:
                self.deep = self.win.palette_deep_items()
            n = 0
            for it in self.deep:
                if all(w in it["keys"].lower() for w in words):
                    out.append((2, it))
                    n += 1
                    if n >= 20:
                        break
        return [it for _r, it in sorted(out, key=lambda x: x[0])]

    def filter(self):
        try:
            self.shown = self.matches(self.text.get())[:self.ROWS]
        except tk.TclError:
            return
        self.sel = 0
        for i, (fr, num, main, hint) in enumerate(self.rows):
            if i < len(self.shown):
                it = self.shown[i]
                num.configure(text=str(i + 1))
                main.configure(text=it["text"])
                hint.configure(text=it.get("hint", ""))
                fr.grid(row=i, column=0, sticky="ew")
            else:
                fr.grid_remove()
        if self.shown:
            self.empty.grid_remove()
        else:
            self.empty.grid(row=self.ROWS, column=0, sticky="ew", padx=8, pady=10)
        self.select(0)

    def select(self, k):
        t = self.win.t
        self.sel = k
        for i, (fr, num, main, hint) in enumerate(self.rows):
            bg = t["accent"] if i == k and i < len(self.shown) else t["surface"]
            fg = t["on_accent"] if i == k else None
            for w in (fr, num, main, hint):
                w.configure(bg=bg)
            main.configure(fg=fg or t["text"])
            num.configure(fg=fg or t["muted"])
            hint.configure(fg=fg or t["muted"])

    def move(self, d):
        if self.shown:
            self.select((self.sel + d) % len(self.shown))
        return "break"

    def run(self, k):
        if not (0 <= k < len(self.shown)):
            return "break"
        fn = self.shown[k]["run"]
        text = self.shown[k]["text"]
        if not text.startswith(("打開 ", "看 ")):   # 軟體本來就照最近開過的排；這裡只記動作，最多 5 個
            rec = self.win.hub.ui_get("palette_recent", [])
            rec = [r for r in rec if isinstance(r, str) and r != text] if isinstance(rec, list) else []
            self.win.hub.ui_set("palette_recent", ([text] + rec)[:5])
        self.close()
        self.win.root.after(10, fn)
        return "break"

    def close(self):
        self.win.palette = None
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        self.text = None        # 在畫面執行緒放掉


class VersionsDialog:
    """版本紀錄：「已發佈」和「待收」兩個分頁；每個軟體這一版的重點（已發佈看 release notes，待收看 worklog 那一段）。"""

    def __init__(self, win, tab="released"):
        self.win = win
        root, t, f = win.root, win.t, win.f
        self.top = top = tk.Toplevel(root, bg=t["surface"])
        top.title(f"{win.hub.name}：版本紀錄")
        top.transient(root)
        top.geometry("680x560")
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
        self.txt.tag_configure("app", font=f.h3, foreground=t["text"], spacing1=12)
        self.txt.tag_configure("ver", font=f.bold, foreground=t["accent"])
        self.txt.tag_configure("owner", font=f.bold, foreground=t["owner"])
        self.txt.tag_configure("title", font=f.bold, foreground=t["sub"])
        self.txt.tag_configure("muted", font=f.small, foreground=t["muted"])
        self.txt.tag_configure("point", lmargin1=14, lmargin2=28)
        self.txt.tag_configure("link", foreground=t["accent"], underline=True)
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
            tx.insert("end", r["name"] + "　", ("app", tag))
            tx.insert("end", r["version"], ("owner" if tab == "pending" else "ver",))
            if r.get("date"):
                tx.insert("end", "　" + r["date"], ("muted",))
            tx.insert("end", "　")                       # 空白不畫底線（v0.24.0：以前看起來像多一截線）
            tx.insert("end", "跳到卡片", ("link", tag))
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


class LogDialog:
    """看完整的開啟紀錄（v0.6.0）：怎麼開的（啟動檔、參數、資料夾）＋軟體印出來的全部文字，可以複製、找字。"""

    LIVE_MS = 1000

    def __init__(self, win, app, info, kind="open", live=False):
        self.win, self.app, self.info, self.kind = win, app, info, kind
        self.live, self._live_job, self._live_size = live, None, -1
        root, t, f = win.root, win.t, win.f
        what = {"receive": "收更新", "error": "錯誤"}.get(kind, "開啟")    # 收更新（v0.10.0）、錯誤紀錄（v0.14.0）也用這個視窗
        self.top = top = tk.Toplevel(root, bg=t["surface"])
        title = f"{app['name']}：錯誤紀錄" if kind == "error" else f"{app['name']}：上次{what}的紀錄"
        top.title(title)
        top.transient(root)
        self.geo_key = "log_" + kind
        top.geometry(win.dialog_geometry(self.geo_key) or "760x520")
        top.minsize(420, 280)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: self.close())
        tk.Label(top, text=title.replace("：", " "), font=f.h2, fg=t["text"], bg=t["surface"], anchor="w").grid(
            row=0, column=0, sticky="ew", padx=16, pady=(14, 2))
        head = info.get("info") or f"{_when(info.get('at'))}（沒有記到怎麼開的：是 v0.6.0 以前的紀錄）"
        tk.Label(top, text=head, font=f.small, fg=t["muted"], bg=t["surface"], anchor="w", justify="left",
                 wraplength=700).grid(row=1, column=0, sticky="ew", padx=16)
        body = tk.Frame(top, bg=t["border"])
        body.grid(row=2, column=0, sticky="nsew", padx=16, pady=(8, 0))
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        mono = tkfont.Font(root, family="Consolas" if sys.platform.startswith("win") else "Menlo"
                           if sys.platform == "darwin" else "DejaVu Sans Mono", size=9)
        self.txt = tk.Text(body, wrap="char", bd=0, highlightthickness=0, bg=t["surface2"], fg=t["text"], font=mono,
                           padx=8, pady=6, insertbackground=t["text"])
        bar = ttk.Scrollbar(body, orient="vertical", command=self.txt.yview, style="Hub.Vertical.TScrollbar")
        self.txt.configure(yscrollcommand=bar.set)
        self.txt.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        bar.grid(row=0, column=1, sticky="ns")
        self.txt.tag_configure("err", foreground=t["bad"])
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
        fl = Flow(top, t["surface"])
        fl.grid(row=3, column=0, sticky="ew", padx=16, pady=12)
        self.find = tk.StringVar(top)
        find_box = tk.Frame(fl, bg=t["surface2"], highlightthickness=1, highlightbackground=t["border"])
        tk.Label(find_box, text="找", font=f.small, fg=t["muted"], bg=t["surface2"]).grid(row=0, column=0, padx=(8, 2))
        fe = tk.Entry(find_box, textvariable=self.find, font=f.body, bd=0, bg=t["surface2"], fg=t["text"],
                      insertbackground=t["text"], highlightthickness=0, width=16)
        fe.grid(row=0, column=1, ipady=4, padx=(0, 8))
        fl.add(find_box)
        self.find.trace_add("write", lambda *a: self.highlight())
        fl.add(Btn(fl, win, "複製全部", command=self.copy))
        fl.add(Btn(fl, win, "打開紀錄資料夾", command=lambda: open_path(os.path.dirname(info["path"]))))
        if kind == "receive" and not live:
            fl.add(Btn(fl, win, "複製給 Claude", command=self.copy_for_claude))
        if kind == "receive":
            card = win.cards.get(app["id"])
            if card is not None and card.receive_btn is not None and not card.receive_btn.instate(["disabled"]):
                fl.add(Btn(fl, win, "再收一次", kind="owner", command=lambda: (self.close(), card.on_receive())))
            elif card is not None and (card.v or {}).get("receive_blocked") and not card.busy:
                # 同一版上次沒收成、卡片上的按鈕不給按（v0.31.0）；你覺得是偶發的，這裡還是可以再試一次
                fl.add(Btn(fl, win, "還是再收一次", command=lambda: (self.close(), card.on_receive())))
        elif app.get("role") != "hub" and kind == "open":
            fl.add(Btn(fl, win, "用一般視窗開", command=lambda: win.cards[app["id"]].on_open_visible()
                       if app["id"] in win.cards else None))
        fl.add(Btn(fl, win, "關閉", command=self.close, kind="ghost"))
        self.note = tk.Label(top, text="", font=f.small, fg=t["muted"], bg=t["surface"], anchor="w")
        self.note.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 10))
        win.log_dlgs.append(self)
        if live:                 # 背景收更新的「看進度」（v0.13.0）：每秒讀一次紀錄檔，有新的就接上、捲到最下面
            top.title(f"{app['name']}：收更新進度")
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
    """小視窗的共同部分：標題、說明、可以捲動的內容、底下一排按鈕。"""

    def __init__(self, win, title, size="640x520", attr=None):
        self.win, self.attr = win, attr
        root, t, f = win.root, win.t, win.f
        self.t, self.f = t, f
        self.top = top = tk.Toplevel(root, bg=t["surface"])
        top.title(f"{win.hub.name}：{title}")
        top.transient(root)
        self.geo_key = attr or type(self).__name__
        top.geometry(win.dialog_geometry(self.geo_key) or size)     # 記住上次的大小和位置（v0.15.0）
        top.minsize(380, 260)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: self.close())
        tk.Label(top, text=title, font=f.h2, fg=t["text"], bg=t["surface"], anchor="w").grid(
            row=0, column=0, sticky="ew", padx=18, pady=(16, 2))
        self.sub = tk.Label(top, text="", font=f.small, fg=t["muted"], bg=t["surface"], anchor="w", justify="left",
                            wraplength=560)
        self.sub.grid(row=1, column=0, sticky="ew", padx=18)
        # 說明跟著視窗寬度換行（v0.16.0：以前固定 560，視窗窄一點右邊就被切掉）
        top.bind("<Configure>", lambda e: e.widget is top and self.sub.configure(wraplength=max(200, e.width - 40)),
                 add="+")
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
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win_id, width=e.width))
        top.bind("<MouseWheel>", lambda e: self._wheel(-1 if e.delta > 0 else 1))
        top.bind("<Button-4>", lambda e: self._wheel(-1))
        top.bind("<Button-5>", lambda e: self._wheel(1))
        self.foot = Flow(top, t["surface"])
        self.foot.grid(row=3, column=0, sticky="ew", padx=18, pady=12)

    def _wheel(self, step):
        try:
            if self.canvas.yview() != (0.0, 1.0):
                self.canvas.yview_scroll(step * 3, "units")
        except tk.TclError:
            pass
        return "break"

    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()

    def row_frame(self, r, bg=None):
        fr = tk.Frame(self.inner, bg=bg or self.t["surface"], padx=10, pady=8)
        fr.grid(row=r, column=0, sticky="ew", padx=4, pady=2)
        fr.columnconfigure(1, weight=1)
        return fr

    def close(self):
        if self.attr and getattr(self.win, self.attr, None) is self:
            setattr(self.win, self.attr, None)
        self.win.remember_dialog(self.geo_key, self.top)
        try:
            self.top.destroy()
        except tk.TclError:
            pass


class SettingsDialog(_Dialog):
    """設定（v0.15.0）：「⋯」裡打勾的項目用左右滑的開關，一眼看出開或關；點整列都可以切。"""

    def __init__(self, win):
        super().__init__(win, "設定", "560x520", attr="settings_dlg")
        self.sub.configure(text="和「⋯」裡的是同一批設定；只存在這台電腦。")
        self.switches = {}
        self.reset_btn = self.foot.add(Btn(self.foot, win, "還原預設", command=self.reset_defaults))
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self.show()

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
            a = tk.Label(fr, text=title, font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w", justify="left",
                         wraplength=int(380 * win.ui_scale()))
            a.grid(row=0, column=1, sticky="w")
            parts = [a, fr]
            if desc:
                b = tk.Label(fr, text=desc, font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w",
                             justify="left", wraplength=int(380 * win.ui_scale()))
                b.grid(row=1, column=1, sticky="w")
                parts.append(b)
            for w in parts:
                w.bind("<ButtonRelease-1>", lambda e, sw=sw: sw.toggle())
        r = len(rows)
        fr = self.row_frame(r, t["surface2"])
        tk.Label(fr, text="自動檢查更新", font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
            row=0, column=1, sticky="w")
        fl = Flow(fr, t["surface2"])
        fl.grid(row=1, column=1, sticky="ew", pady=(6, 0))
        for k, _text in win.CHECK_CHOICES:
            fl.add(Btn(fl, win, win.check_label(k), kind="chip_on" if win.check_every() == k else "chip",
                       command=lambda k=k: (win.set_check_every(k), self.show())))
        fl.add(Btn(fl, win, "改時間…", kind="chip", command=lambda: (win.ask_check_time(), self.show())))
        fr = self.row_frame(r + 2, t["surface2"])
        tk.Label(fr, text="更新後留幾版備份（還原用）", font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
            row=0, column=1, sticky="w")
        self.backup_lbl = tk.Label(fr, text=win.backup_text(), font=f.small, fg=t["muted"], bg=t["surface2"],
                                   anchor="w", justify="left", wraplength=int(440 * win.ui_scale()))
        self.backup_lbl.grid(row=1, column=1, sticky="w")
        fl = Flow(fr, t["surface2"])
        fl.grid(row=2, column=1, sticky="ew", pady=(6, 0))
        for n in (1, 2, 3):
            fl.add(Btn(fl, win, f"{n} 版", kind="chip_on" if win.hub.inst.keep_count() == n else "chip",
                       command=lambda n=n: (win.set_rollback_keep(n), self.show())))
        fr = self.row_frame(r + 1, t["surface2"])
        tk.Label(fr, text="排法", font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
            row=0, column=1, sticky="w")
        fl = Flow(fr, t["surface2"])
        fl.grid(row=1, column=1, sticky="ew", pady=(6, 0))
        for k, text in win.VIEW_MODES:
            fl.add(Btn(fl, win, text, kind="chip_on" if win.view_mode() == k else "chip",
                       command=lambda k=k: (win.set_view_mode(k), self.show())))
        fr = self.row_frame(r + 3, t["surface2"])
        tk.Label(fr, text="設定同步資料夾（換電腦也一樣）", font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
            row=0, column=1, sticky="w")
        self.sync_lbl = tk.Label(fr, text=win.sync_text(), font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w",
                                 justify="left", wraplength=int(440 * win.ui_scale()))
        self.sync_lbl.grid(row=1, column=1, sticky="w")
        fl = Flow(fr, t["surface2"])
        fl.grid(row=2, column=1, sticky="ew", pady=(6, 0))
        fl.add(Btn(fl, win, "選資料夾…", kind="chip", command=lambda: (win.choose_sync_dir(), self.show())))
        if win.hub.ui_get("sync_dir"):
            fl.add(Btn(fl, win, "現在存一次", kind="chip", command=lambda: (win.sync_now(), self.show())))
            fl.add(Btn(fl, win, "不同步", kind="chip", command=lambda: (win.set_sync_dir(""), self.show())))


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
            tk.Label(fr, text=title, font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
                row=0, column=1, sticky="w")
            tk.Label(fr, text=f"{when} 更新前留下的備份\n{estimate.fmt_bytes(b.get('bytes', 0))}", font=f.small,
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
    """一個一個收（v0.9.0）：列出待收的版本，可以收的預設勾好、旁邊寫大約要多久；按一次「開始」就照順序收，
    中間不再一個一個問（有一個沒發佈就停）。收不了的（雲端沒過、pending 分岔）列出來但不能勾。"""

    def __init__(self, win):
        super().__init__(win, "收更新", "660x540", attr="receive_dlg")
        t, f = self.t, self.f
        self.vars, self.one_btns = {}, {}
        cards = win.receive_cards()
        self.sub.configure(text="Claude 準備好、等你收的版本都在這裡。可以「只收這個」，或勾好按「開始」照順序一個一個收"
                                "（一次只收一個；等最久的排前面）。\n"
                                "能在背景收的不開視窗；開視窗的跑完 20 秒自己關。有一個沒發佈就停下來，全部跑完跳一個總結。")
        for r, card in enumerate(cards):
            v, pend = card.v, card.v.get("pending") or {}
            ok = bool(v.get("can_receive"))
            fr = self.row_frame(r, t["surface2"])
            var = tk.BooleanVar(self.top, value=ok)
            self.vars[card.app["id"]] = var
            cb = tk.Checkbutton(fr, variable=var, bg=t["surface2"], activebackground=t["surface2"],
                                fg=t["text"], selectcolor=t["surface"], command=self.update_total)
            cb.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 6))
            if not ok:
                cb.configure(state="disabled")
            name = f"{card.app['name']}  v{pend.get('version')}"
            tk.Label(fr, text=name, font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(
                row=0, column=1, sticky="w")
            lo, hi, _basis = v.get("receive_time") or (None, None, "")
            when = estimate.fmt_range(lo, hi) if lo else "時間還不知道"
            # 中文沒有空格，Tk 只會在空格斷行：時間、雲端狀態各一行，才不會斷在「11 / 分鐘」中間
            waited = _waited(v.get("pending_since"))
            bg_ok, bg_why = win.hub.receive_in_background(card.app["id"])
            how = "在背景收（不開視窗）" if bg_ok else ("會開視窗：" + bg_why if sys.platform.startswith("win") else "")
            lines = ([f"時間：{when}" + (f"　·　{waited}" if waited else ""), pend.get("ci_text") or "",
                      v.get("receive_note") or "", how] if ok
                     else [f"現在收不了：{v.get('receive_note') or '雲端測試沒有通過'}"])
            text = "\n".join(x for x in lines if x)
            tk.Label(fr, text=text, font=f.small, fg=t["sub"] if ok else t["bad"], bg=t["surface2"], anchor="w",
                     justify="left", wraplength=int(480 * win.ui_scale())).grid(row=1, column=1, sticky="w")
            for w in (fr,) + tuple(fr.winfo_children()):          # 點整列都可以勾（使用者的固定規則）
                if w is not cb and ok:
                    w.bind("<Button-1>", lambda e, var=var: (var.set(not var.get()), self.update_total()))
            # 收更新的地方（v0.15.0）：每一列也可以只收這一個、看上次沒發佈的紀錄
            side = tk.Frame(fr, bg=t["surface2"])
            side.grid(row=0, column=2, rowspan=2, sticky="ne", padx=(8, 0))
            one = Btn(side, win, "只收這個", kind="owner", command=lambda c=card: self.only(c))
            one.grid(row=0, column=0, sticky="e")
            if card.busy:
                one.off("正在忙：等這個動作做完")
            elif not ok:
                one.off(card.receive_reason(v))
            self.one_btns[card.app["id"]] = one
            if v.get("receive_fail"):
                Btn(side, win, "看紀錄", command=card.on_receive_log).grid(row=1, column=0, sticky="e", pady=(4, 0))
        if not cards:
            tk.Label(self.inner, text="沒有等你收的新版。", font=f.body, fg=t["muted"], bg=t["surface"]).grid(
                row=0, column=0, sticky="w", padx=8, pady=12)
        self.total = tk.Label(self.foot, text="", font=f.small, fg=t["muted"], bg=t["surface"])
        self.start_btn = Btn(self.foot, win, "開始", kind="owner", command=self.start)
        self.foot.add(self.start_btn)
        self.foot.add(Btn(self.foot, win, "收更新前檢查", command=lambda: (self.close(), win.open_receive_check())))
        at = win.receive_remind_at()
        self.foot.add(Btn(self.foot, win, f"取消 {time.strftime('%H:%M', time.localtime(at))} 的提醒" if at
                          else "排時間提醒…", command=(lambda: (win.set_receive_remind(None), self.close())) if at
                          else self.schedule))
        self.foot.add(Btn(self.foot, win, "取消", kind="ghost", command=self.close))
        self.foot.add(self.total)
        self.update_total()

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
        txt = f"選了 {len(ids)} 個" + (f"，合計{estimate.fmt_range(lo, hi)}" if ids and known else "")
        self.total.configure(text=txt)
        self.start_btn.state(["!disabled"] if ids else ["disabled"])
        self.start_btn.reason = "" if ids else "先勾要收的軟體"
        return ids

    def start(self, probe=None):
        ids = self.chosen()
        self.close()
        return self.win.start_batch(ids, probe=probe)


class ReceiveCheckDialog(_Dialog):
    """收更新前檢查（v0.9.1）：每個軟體現在收不收得了——GitHub（版本、雲端測試、pending 接在 main 後面、pending 上有收更新 bat）
    ＋ 這台電腦（卡片上有沒有收更新按鈕、缺什麼、另一邊是不是正在收）。在背景查，不卡畫面；只讀，不改任何東西。"""

    TONE = {"ready": "good", "wait": "warn", "none": "muted", "bad": "bad", "offline": "warn"}
    MARK = {"ready": "✓ 可以收", "wait": "… 等雲端", "none": "－ 不用收", "bad": "✗ 不能收", "offline": "？ 沒網路"}

    def __init__(self, win, run=True):
        super().__init__(win, "收更新前檢查", "640x480", attr="check_dlg")
        self.sub.configure(text="和 Claude 在雲端跑的檢查同一套判斷，另外看這台電腦：卡片上有沒有收更新、另一邊是不是正在收。只讀，不改任何東西。")
        self.rows = []
        self.again_btn = Btn(self.foot, win, "重新檢查", command=self.run, kind="primary")
        self.foot.add(self.again_btn)
        self.batch_btn = Btn(self.foot, win, "一個一個收…", command=self.to_batch, kind="owner")
        self.foot.add(self.batch_btn)
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self.batch_btn.state(["disabled"])
        if run:
            self.run()

    def run(self):
        self.clear()
        tk.Label(self.inner, text="檢查中…（查 GitHub，大約 10～30 秒）", font=self.f.body, fg=self.t["muted"],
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
            tk.Label(self.inner, text=f"檢查失敗：{err}", font=f.body, fg=t["bad"], bg=t["surface"]).grid(
                row=0, column=0, sticky="w", padx=8, pady=12)
            return
        for i, r in enumerate(rows):
            tone = self.TONE.get(r["state"], "muted")
            fr = self.row_frame(i, t["surface2"])
            tk.Label(fr, text=self.MARK.get(r["state"], r["state"]), font=f.bold, fg=t[tone], bg=fr.cget("bg"),
                     width=9, anchor="w").grid(row=0, column=0, rowspan=2, sticky="nw")
            tk.Label(fr, text=r["name"], font=f.bold, fg=t["text"], bg=fr.cget("bg"), anchor="w").grid(
                row=0, column=1, sticky="w")
            tk.Label(fr, text=r["text"], font=f.small, fg=t["sub"], bg=fr.cget("bg"), anchor="w", justify="left",
                     wraplength=int(440 * self.win.ui_scale())).grid(row=1, column=1, sticky="w")
        ready = [r for r in rows if r["state"] == "ready"]
        bad = [r for r in rows if r["state"] == "bad"]
        self.sub.configure(text=(f"{len(ready)} 個可以收" + (f"、{len(bad)} 個不能收（看原因）" if bad else "")
                                 + "。和 Claude 在雲端跑的檢查同一套判斷，另外看這台電腦。"))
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
        head = f"{len(done)} 個發佈了" + (f"、{len(bad)} 個沒發佈" if bad else "")
        if total_secs:
            head += f"　·　一共花了 {estimate.fmt_seconds(total_secs)}"
        self.sub.configure(text=head + ("。沒發佈的原因和下一步也寫在那張卡片上。" if bad else "。"))
        for i, r in enumerate(results):
            mark, tone = self.MARK.get(r["state"], (r["state"], "muted"))
            fr = self.row_frame(i, t["surface2"])
            tk.Label(fr, text=mark, font=f.bold, fg=t[tone], bg=fr.cget("bg"), width=9, anchor="w").grid(
                row=0, column=0, rowspan=2, sticky="nw")
            title = r["name"] + (f"　v{r['version']}" if r.get("version") else "")
            if r.get("secs") and r["state"] == "ok":
                title += f"　（{estimate.fmt_seconds(r['secs'])}）"
            tk.Label(fr, text=title, font=f.bold, fg=t["text"], bg=fr.cget("bg"), anchor="w").grid(
                row=0, column=1, sticky="w")
            detail = "" if r["state"] == "ok" else (r.get("text") or "")
            if r.get("next"):
                detail += f"\n下一步：{r['next']}"
            if detail:
                btn_room = 110 if r["state"] == "fail" else 0        # 右邊有「看紀錄」按鈕
                tk.Label(fr, text=detail, font=f.small, fg=t["sub"], bg=fr.cget("bg"), anchor="w", justify="left",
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
            tk.Label(self.inner, text="還沒有軟體之間的訊息。從卡片「⋯」→「用 … 打開」帶資料過去、或收完更新跟開著的軟體說一聲，"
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
        tk.Label(top, text=f"{len(rows)} 筆：已收到 {n_taken}、還沒拿 {len(rows) - n_taken - n_exp}"
                           + (f"、過期 {n_exp}" if n_exp else ""), font=f.small, fg=t["muted"], bg=t["surface"],
                 anchor="w").grid(row=0, column=0, sticky="w")
        self.clear_btn = Btn(top, win, f"清掉已拿走的（{n_taken}）", kind="secondary", command=self.forget_taken)
        self.clear_btn.grid(row=0, column=1, sticky="e")
        if not n_taken:
            self.clear_btn.off("沒有已經拿走的訊息")
        for i, m in enumerate(rows, start=1):
            fr = self.row_frame(i, t["surface2"])
            when = time.strftime("%m/%d %H:%M", time.localtime(float(m.get("sent") or 0)))
            tk.Label(fr, text=f"{when}　{m['from_name']} → {m['to_name']}：{what.get(m['kind'], m['kind'])}",
                     font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w").grid(row=0, column=1, sticky="w")
            if m.get("taken"):
                state, color = f"已收到（{time.strftime('%H:%M', time.localtime(float(m['taken'])))}）", t["good"]
            elif m.get("expired"):          # v0.18.0：7 天沒人拿，收件匣已經丟掉：灰色
                state, color = f"過期了：{m['to_name']} 7 天都沒打開，這封已經丟掉", t["muted"]
                for w in fr.winfo_children():
                    w.configure(fg=t["muted"])
            else:
                state, color = f"{m['to_name']} 還沒拿（它打開或回到前面時才會收）", t["sub"]
            tk.Label(fr, text=(m.get("text") + "　·　" if m.get("text") else "") + state, font=f.small,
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
            tk.Label(box, text="這週小結", font=f.h3, fg=t["accent"], bg=t["info_bg"], anchor="w").grid(
                row=0, column=0, sticky="w")
            this, last = win.hub.weekly_text(), win.hub.weekly_text(weeks_ago=1)
            self.week_lbl = tk.Label(box, text=this or "這週還沒有用過任何軟體", font=f.body, fg=t["text"],
                                     bg=t["info_bg"], anchor="w", justify="left", wraplength=520)
            self.week_lbl.grid(row=1, column=0, sticky="w", pady=(2, 0))
            # 收了哪些版本、打開了哪些軟體（v0.10.0）
            det = tk.Frame(box, bg=t["info_bg"])
            det.grid(row=2, column=0, sticky="ew", pady=(4, 0))
            det.columnconfigure(1, weight=1)
            self.week_rows = win.hub.weekly_lines()
            for i, (title, text) in enumerate(self.week_rows):
                tk.Label(det, text=title, font=f.bold, fg=t["sub"], bg=t["info_bg"], anchor="nw").grid(
                    row=i, column=0, sticky="nw", padx=(0, 10), pady=(2, 0))
                tk.Label(det, text=text, font=f.small, fg=t["text"], bg=t["info_bg"], anchor="w", justify="left",
                         wraplength=int(440 * win.ui_scale())).grid(row=i, column=1, sticky="w", pady=(2, 0))
            if last:
                tk.Label(box, text="上週：" + last, font=f.small, fg=t["muted"], bg=t["info_bg"], anchor="w",
                         justify="left", wraplength=520).grid(row=2 + 1, column=0, sticky="w", pady=(4, 0))
            waiting = win.receive_text()
            self.receive_lbl = None
            if waiting:
                self.receive_lbl = tk.Label(box, text=waiting, font=f.body, fg=t["owner"], bg=t["info_bg"], anchor="w",
                                            justify="left", wraplength=520)
                self.receive_lbl.grid(row=4, column=0, sticky="w", pady=(6, 0))
                Btn(box, win, "✦ 一個一個收…", kind="owner",
                    command=lambda: (self.close(), win.open_receive_batch())).grid(row=5, column=0, sticky="w", pady=(6, 0))
            r0 = 1
        if not evs:
            tk.Label(self.inner, text="還沒有動態。打開、更新、收更新、整理空間之後，這裡會一天一天記下來（只存在這台電腦）。",
                     font=f.body, fg=t["muted"], bg=t["surface"], wraplength=520, justify="left").grid(
                row=r0, column=0, sticky="ew", padx=8, pady=12)
            return 0
        r, day = r0, None
        for e in evs[:200]:
            d = _day(e.get("t"))
            if d != day:
                day = d
                today = _day(time.time())
                tk.Label(self.inner, text="今天" if d == today else d, font=f.h3, fg=t["sub"], bg=t["surface"],
                         anchor="w").grid(row=r, column=0, sticky="ew", padx=8, pady=(10 if r > r0 else 2, 2))
                r += 1
            fr = tk.Frame(self.inner, bg=t["surface"])
            fr.grid(row=r, column=0, sticky="ew", padx=8)
            fr.columnconfigure(2, weight=1)
            tk.Label(fr, text=time.strftime("%H:%M", time.localtime(float(e.get("t", 0)))), font=f.small,
                     fg=t["muted"], bg=t["surface"], width=6, anchor="w").grid(row=0, column=0, sticky="nw")
            kind = e.get("kind", "")
            col = {"openfail": t["bad"], "update": t["good"], "receive": t["owner"], "rollback": t["warn"]}.get(
                kind, t["accent"])
            tk.Label(fr, text=self.KIND_ICON.get(kind, "•"), font=f.bold, fg=col, bg=t["surface"], width=2).grid(
                row=0, column=1, sticky="nw")
            name = ""
            if e.get("app"):
                try:
                    name = win.hub.app(e["app"])["name"] + "　"
                except KeyError:
                    name = e["app"] + "　"
            tk.Label(fr, text=name + e.get("text", ""), font=f.body, fg=t["text"], bg=t["surface"], anchor="w",
                     justify="left", wraplength=470).grid(row=0, column=2, sticky="ew", pady=2)
            r += 1
        return len(evs)


class HealthDialog(_Dialog):
    """體檢（v0.7.0）：每個軟體現在有沒有要注意的地方（資料夾不見、找不到啟動檔、上次沒開起來、磁碟快滿…），旁邊直接給修的按鈕。"""

    def __init__(self, win):
        super().__init__(win, "體檢", "640x480", attr="health_dlg")
        self.foot.add(Btn(self.foot, win, "重新檢查", command=self.show, kind="primary"))
        self.foot.add(Btn(self.foot, win, "整理空間", command=win.do_housekeep))
        self.foot.add(Btn(self.foot, win, "關閉", command=self.close, kind="ghost"))
        self.show()

    def show(self):
        win, t, f = self.win, self.t, self.f
        self.issues = issues = win.health_issues(fresh=True)
        self.clear()
        n_apps = len([a for a in win.hub.apps(include_hub=False)])
        self.sub.configure(text=f"看了 {n_apps} 個軟體：" + ("都沒問題。" if not issues else f"{len(issues)} 個地方要注意。")
                           + "只看這台電腦上的檔案，不連網。")
        try:
            oks = win.hub.health_ok()
        except Exception:  # noqa: BLE001 — 體檢壞掉不能讓畫面壞掉
            oks = []
        self.ok_rows = []
        top = 0
        if not issues:
            tk.Label(self.inner, text="♥ 全部正常", font=f.h2, fg=t["good"], bg=t["surface"]).grid(
                row=0, column=0, sticky="w", padx=8, pady=16)
            top = 1
        for j, ok in enumerate(oks):                # 正常的那幾行（v0.9.1）：例如「收更新按鈕：7 個軟體都有 ✓」
            fr = self.row_frame(top + j, t["good_bg"] if ok.get("all") else t["warn_bg"])
            tk.Label(fr, text="✓" if ok.get("all") else "…", font=f.h3, fg=t["good"] if ok.get("all") else t["warn"],
                     bg=fr.cget("bg"), width=2).grid(row=0, column=0, sticky="n")
            lbl = tk.Label(fr, text=ok["text"], font=f.body, fg=t["text"], bg=fr.cget("bg"), anchor="w", justify="left",
                           wraplength=int(480 * win.ui_scale()))
            lbl.grid(row=0, column=1, sticky="w")
            self.ok_rows.append(lbl)
        top += len(oks)
        for i, it in enumerate(issues):
            bad = it["level"] == "bad"
            fr = self.row_frame(top + i, t["bad_bg"] if bad else t["warn_bg"])
            tk.Label(fr, text="✗" if bad else "!", font=f.h3, fg=t["bad"] if bad else t["warn"],
                     bg=fr.cget("bg"), width=2).grid(row=0, column=0, rowspan=2, sticky="n")
            tk.Label(fr, text=it["name"], font=f.bold, fg=t["text"], bg=fr.cget("bg"), anchor="w").grid(
                row=0, column=1, sticky="w")
            tk.Label(fr, text=it["text"], font=f.body, fg=t["sub"], bg=fr.cget("bg"), anchor="w", justify="left",
                     wraplength=380).grid(row=1, column=1, sticky="w")
            label, fn = self.fix(it)
            if label:
                Btn(fr, win, label, command=fn).grid(row=0, column=2, rowspan=2, sticky="e", padx=(8, 0))
        self.receive_rows = self.show_receive_stats(top + len(issues))
        win.draw_filters()
        return issues

    def show_receive_stats(self, row):
        """收更新健康度（v0.25.0，擁有者）：每個軟體最近 10 次收更新，成功幾次、沒過的原因分類、平均花多久，沒過多的排前面。"""
        win, t, f = self.win, self.t, self.f
        if not win.hub.show_owner:
            return []
        try:
            stats = win.hub.receive_stats()
        except Exception:  # noqa: BLE001 — 體檢壞掉不能讓畫面壞掉
            stats = []
        if not stats:
            return []
        tk.Label(self.inner, text="收更新（每個軟體最近 10 次，從 Yeep Hub 收的）", font=f.bold, fg=t["text"],
                 bg=t["surface"], anchor="w").grid(row=row, column=0, sticky="w", padx=8, pady=(14, 2))
        out = []
        for i, r in enumerate(stats):
            bad = r["n"] - r["ok"]
            fr = self.row_frame(row + 1 + i, t["warn_bg"] if bad * 2 > r["n"] else t["surface2"])
            tk.Label(fr, text=f"{r['ok']}/{r['n']}", font=f.bold, fg=t["warn"] if bad else t["good"], bg=fr.cget("bg"),
                     width=5, anchor="w").grid(row=0, column=0, sticky="nw")
            lbl = tk.Label(fr, text=win.hub.receive_stats_line(r), font=f.body, fg=t["text"], bg=fr.cget("bg"),
                           anchor="w", justify="left", wraplength=int(470 * win.ui_scale()))
            lbl.grid(row=0, column=1, sticky="w")
            out.append(lbl)
        return out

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
        if it["fix"] == "errorlog":               # v0.14.0：看過就不再列
            return "看錯誤紀錄", lambda: (win.open_error_log(), self.show())
        if card is not None:
            return "跳到卡片", lambda: (self.close(), win.jump_to(aid))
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
            tk.Label(self.inner, text="還沒有外掛。按「放一個範例」看看長什麼樣子，改成你自己的連結後按「重新讀取」。",
                     font=f.body, fg=t["muted"], bg=t["surface"], wraplength=520, justify="left").grid(
                row=0, column=0, sticky="ew", padx=8, pady=12)
        self.vars = {}
        for i, (name, p, err) in enumerate(rows):
            fr = self.row_frame(i, t["surface2"])
            var = tk.BooleanVar(self.top, value=name not in off and p is not None)
            self.vars[name] = var
            cb = tk.Checkbutton(fr, variable=var, bg=fr.cget("bg"), activebackground=fr.cget("bg"),
                                command=lambda n=name, v=var: self.toggle(n, v.get()))
            cb.grid(row=0, column=0, rowspan=2, sticky="n")
            if p is None:
                cb.configure(state="disabled")
            title = (p or {}).get("name") or name
            tk.Label(fr, text=title, font=f.bold, fg=t["text"], bg=fr.cget("bg"), anchor="w").grid(
                row=0, column=1, sticky="w")
            if p is None:
                desc = f"{name}：{err}"
            else:
                target = "每個軟體" if p["for"] == "*" else "、".join(p["for"])
                desc = f"{name}　·　給 {target}　·　{len(p['actions'])} 個按鈕" + \
                       (f"　·　即時數據 {len(p['status'])} 個" if p["status"] else "") + \
                       (f"\n{p['about']}" if p.get("about") else "")
            tk.Label(fr, text=desc, font=f.small, fg=t["bad"] if p is None else t["muted"], bg=fr.cget("bg"),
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
        win, t = self.win, self.win.t
        for w in self.frame.winfo_children():
            w.destroy()
        grip = tk.Label(self.frame, text="⋮⋮", font=win.f.small, fg=t["muted"], bg=t["surface"], cursor="fleur")
        grip.pack(fill="x", pady=(4, 0))
        grip.bind("<ButtonPress-1>", lambda e: self.drag_start(e, "move"))
        grip.bind("<B1-Motion>", self.drag_move)
        grip.bind("<ButtonRelease-1>", self.drag_end)
        home = tk.Label(self.frame, text="▣", font=win.f.h2, fg=t["accent"], bg=t["surface"], cursor="hand2")
        home.pack(pady=(2, 4))
        home.bind("<ButtonRelease-1>", lambda e: win.close_minibar())
        self.tiles = []
        for aid in self.items():
            app = win.hub.app(aid)
            icon = win.img.fit(icon_of(app), 32)
            lbl = tk.Label(self.frame, bg=t["surface"], cursor="hand2", bd=0)
            if icon is not None:
                lbl.configure(image=icon)
            else:
                lbl.configure(text=app["name"][:1], font=win.f.h3, fg="#ffffff", bg=app.get("color") or t["accent"],
                              width=2)
            lbl.pack(pady=4)
            lbl.bind("<ButtonRelease-1>", lambda e, a=aid: self.open(a))
            lbl.bind("<Enter>", lambda e, n=app["name"]: self.tip.configure(text=n))
            self.tiles.append((aid, lbl))
        n_up = sum(1 for a in win.hub.apps() if card_status(win.hub.view(a)) == "update")
        self.dot = tk.Label(self.frame, text=f"↑{n_up}" if n_up else "✓", font=win.f.chip,
                            fg=t["warn"] if n_up else t["good"], bg=t["surface"])
        self.dot.pack(pady=(6, 2))
        self.tip = tk.Label(self.frame, text="", font=win.f.small, fg=t["muted"], bg=t["surface"], wraplength=self.WIDE - 6)
        self.tip.pack(pady=(0, 2))
        size = tk.Label(self.frame, text="═", font=win.f.small, fg=t["muted"], bg=t["surface"], cursor="sb_v_double_arrow")
        size.pack(side="bottom", fill="x", pady=(0, 2))
        size.bind("<ButtonPress-1>", lambda e: self.drag_start(e, "size"))
        size.bind("<B1-Motion>", self.drag_move)
        size.bind("<ButtonRelease-1>", self.drag_end)
        self.place()

    def geometry(self):
        """(寬, 高, x, y)：高度、位置不會超出螢幕。"""
        top = self.top
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        need = max(self.MIN_H, self.frame.winfo_reqheight())
        h = int(self.h) if self.h else min(sh - 80, need)
        h = max(self.MIN_H, min(sh - 20, h))
        y = int(self.y) if self.y is not None else (sh - h) // 2
        y = max(0, min(sh - h, y))
        w = self.WIDE if self.expanded else self.THIN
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

    def close(self):
        self._cancel()
        try:
            self.top.destroy()
        except tk.TclError:
            pass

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
    root = tk.Tk()
    ico = icon_path()
    if ico and sys.platform.startswith("win"):
        try:
            root.iconbitmap(default=ico)
        except tk.TclError:
            pass
    win = HubWindow(root, hub)
    root.report_callback_exception = win.log_error      # 長久開著：一個按鈕出錯不要整個掉（v0.13.0）
    server = None
    if not getattr(hub, "demo_root", None):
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
    _setup_autostart(win, hub, background)
    root.after(1200, win.restore_ai)       # 上次 AI 連線開著 → 自動開（v0.11.0）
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
    try:
        root.mainloop()
    finally:
        if server is not None:
            server.stop()
    return 0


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


def selftest(shot_dir=None, scales=(1.0, 1.25, 1.5), many=40):
    from . import demo
    problems = []
    styles = {1.0: (("light", False), ("dark", True), ("anime", False), ("korean", True)),
              1.25: (("light", False), ("dark", True), ("anime", True)),
              1.5: (("light", False), ("dark", True), ("korean", False))}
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
                        for w, h in SIZES:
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
                            if dlg is None or not dlg.txt.get("1.0", "end").strip():
                                problems.append(f"{theme}：開啟紀錄打不開")
                            elif shot_dir:
                                _shot(root, os.path.join(shot_dir, f"{'owner' if owner_mode else 'user'}-{theme}"
                                                                   "-log.png"), dlg.top)
                            if dlg is not None:
                                dlg.close()
                            # v0.7.0：動態、體檢、外掛、迷你列都打得開、關得掉
                            for opener in (win.open_activity, win.open_health, win.open_plugins):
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
                                from .yeep_core import layoutcheck as _LC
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
            for scale in (1.0, 1.5):
                for compact in (False, True, "list"):           # 卡片、精簡、列表（v0.15.0）三種排法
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
                        for w, h in ((560, 420), (1366, 768), (1920, 1040)):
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
    return problems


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


def shot_main(argv):
    """網站和卡片用的 Yeep Hub 截圖（假資料、不連網）：python YeepHub.pyw --shot 資料夾"""
    from . import demo
    out = argv[0] if argv else "shots"
    hub, root_dir = demo.make(owner_mode=False)
    hub.folder_alias = demo.short_paths(hub)     # 卡片上顯示 D:\MagicTool 這種平常的位置，不是暫存資料夾
    try:
        for aid in ("tallomi", "magictool", "lowtempanalysis"):     # 常用列放三個
            if hub.app(aid) and aid not in hub.pins():
                hub.toggle_pin(aid)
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
    # 指令面板和版本紀錄（擁有者的示範資料：看得到「收更新」和「待收」）：只給回報看
    hub, root_dir = demo.make(owner_mode=True)
    hub.folder_alias = demo.short_paths(hub)
    root, win = tk.Tk(), None
    try:
        hub.ui_set("theme", "anime")
        win = HubWindow(root, hub)
        root.geometry("1280x800+0+0")
        _pump(root, 8)
        win.open_palette()
        _pump(root, 6)
        time.sleep(0.3)
        _shot(root, os.path.join(out, "hub-palette.png"), win.palette.top)
        win.palette.close()
        win.open_versions("pending")
        win.versions_dlg.top.geometry("+300+120")
        _pump(root, 6)
        time.sleep(0.3)
        _shot(root, os.path.join(out, "hub-versions.png"), win.versions_dlg.top)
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
