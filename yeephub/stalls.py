"""畫面停住的紀錄（v0.61.0，使用者 2026-12-25）：哪個動作讓畫面停了超過 0.1 秒。

為什麼：說「卡」的時候以前只能猜；我這邊量得到 Linux，量不到使用者的 Windows。
怎麼量：視窗在前面的時候每 BEAT_MS 排一次很小的工作（Recorder._beat），比預定的晚很多＝中間畫面動不了。
        同時把 tkinter 叫每個函式的地方包一層計時（install），知道那段時間裡最久的是哪個函式。
        只算「這段時間主程式真的在忙」的（比 CPU 時間）：電腦睡著、跳出系統的對話框那種等待不算。
記什麼：動作的名字（程式裡的函式名、檔名:行號——Yeep Hub 自己的程式，不是使用者的東西）、幾次、最久幾毫秒，這一版的。
        不記時間、不記是哪個軟體、不記畫面上的字。換版本就重新算。
誰看得到：只存在這台電腦（state.json 的 stalls），體檢裡看；**AI 連線的回答裡沒有**（docs/隱私.md；要給要先問使用者）。
輕不輕：視窗藏起來、不在前面、閒置時完全不跑（HubWindow.stalls_start／stalls_pause／sleep）。沒有人在記的時候，每個函式只多一次比較。
"""
from __future__ import annotations

import functools
import os
import time

LIMIT = 0.1               # 秒：停超過這麼久才記
BEAT_MS = 50
TOO_LONG = 8.0            # 停這麼久多半不是程式（電腦睡著、被暫停）：不記
BUSY_SHARE = 0.5          # 這段時間主程式至少有一半在忙才算
NAMED = 0.02              # 最久的那個函式至少跑了這麼久才寫它的名字，不然是「畫面重排」
MAX_KINDS = 30
OTHER, REDRAW = "其他", "畫面重排"

_state = {"sink": None, "depth": 0, "top": (0.0, None)}

# 給人看的名字（體檢那一行）；沒有的就寫程式裡的名字
FRIENDLY = (("_settle_tick", "拖視窗後重排"), ("settle", "拖視窗後重排"), ("_on_width", "拖視窗後重排"), ("_root_conf", "拖視窗"),
            ("set_theme", "換外觀"), ("toggle_theme", "換外觀"), ("rebuild", "換外觀"), ("set_view_mode", "換排法"),
            ("toggle_view", "換排法"), ("_fill_tick", "畫還沒畫的卡片"), ("even_rows", "對齊同一列的卡片"), ("_fit", "卡片換行"),
            ("_lazy_fire", "載入截圖"), ("_poll", "更新進度和結果"), ("start_refresh", "檢查更新"), ("_refresh_cards", "重畫卡片"),
            ("_header_tick", "畫標題列"), ("_draw_header", "畫標題列"), ("draw_dock", "畫上面那一列"), ("on_settings", "打開設定"),
            ("open_settings", "打開設定"), ("open_health", "打開體檢"), ("open_activity", "打開動態"), ("open_versions", "打開版本紀錄"),
            ("open_palette", "打開指令面板"), ("on_looks", "打開外觀"), ("on_more", "打開「更多」"), ("on_open", "按開啟"),
            ("toggle_tile", "展開、收起一格"), ("toggle_notes", "展開、收起說明"), ("toggle_owner_notes", "展開、收起說明"),
            ("filter", "搜尋"), ("_on_search", "搜尋"), ("layout", "排卡片"), ("_wheel", "捲動"), ("_on_wheel", "捲動"))


def friendly(kind):
    name = kind.split("（")[0].rsplit(".", 1)[-1]
    for key, text in FRIENDLY:
        if name == key:
            return text
    return kind


def name_of(f, depth=0):
    """函式的名字：Card.fit、HubWindow.on_settings、「Card.__init__（gui_cards.py:116）」。只有程式裡的名字，沒有資料。"""
    if f is None or depth > 5:
        return ""
    inner = getattr(f, "__wrapped__", None)             # HubWindow._later 包的那一層
    if inner is not None:
        return name_of(inner, depth + 1)
    if isinstance(f, functools.partial):
        return name_of(f.func, depth + 1)
    owner, fname = getattr(f, "__self__", None), getattr(f, "__name__", "")
    cmd = getattr(owner, "command", None)
    if callable(cmd) and fname in ("_release", "_click"):      # 按鈕：寫它做的事，不是「按了按鈕」
        return name_of(cmd, depth + 1)
    code = getattr(f, "__code__", None)
    if code is not None and getattr(f, "__closure__", None) and "tkinter" in code.co_filename.replace("\\", "/").split("/")[-2:][0]:
        for cell in f.__closure__:                       # tkinter 的 after 自己又包了一層：裡面那個才是我們的
            try:
                v = cell.cell_contents
            except ValueError:
                continue
            if callable(v) and not hasattr(v, "winfo_exists"):
                return name_of(v, depth + 1)
    qual = (getattr(f, "__qualname__", "") or type(f).__name__).replace(".<locals>", "")
    if "<lambda>" in qual and code is not None:
        qual = qual.replace(".<lambda>", "").replace("<lambda>", "") + f"（{os.path.basename(code.co_filename)}:{code.co_firstlineno}）"
    return qual[:80]


def install():
    """把 tkinter 叫函式的那一層換成會計時的（之後建立的按鈕、綁定、after 都算）。叫幾次都一樣。"""
    import tkinter
    base = tkinter.CallWrapper
    if getattr(base, "yeep_timed", False):
        return

    class Timed(base):
        yeep_timed = True

        def __call__(self, *args):
            st = _state
            if st["sink"] is None:
                return base.__call__(self, *args)
            st["depth"] += 1
            t = time.perf_counter()
            try:
                return base.__call__(self, *args)
            finally:
                st["depth"] -= 1
                if st["depth"] <= 0:                    # 只算最外面那一層（裡面又叫 update() 的不重複算）
                    st["depth"] = 0
                    dt = time.perf_counter() - t
                    if dt > st["top"][0]:
                        st["top"] = (dt, self.func)

    tkinter.CallWrapper = Timed


def _busy_clock():
    return getattr(time, "thread_time", time.process_time)()


class Recorder:
    def __init__(self, root, note, limit=LIMIT, beat=BEAT_MS, clock=time.perf_counter, busy=_busy_clock):
        self.root, self.note, self.limit, self.beat = root, note, limit, beat
        self.clock, self.busy = clock, busy
        self.job = None
        self.last = self.last_busy = 0.0

    @property
    def running(self):
        return self.job is not None

    def start(self):
        if self.job is not None:
            return
        _state.update(sink=self, depth=0, top=(0.0, None))
        self.last, self.last_busy = self.clock(), self.busy()
        try:
            self.job = self.root.after(self.beat, self._beat)
        except Exception:  # noqa: BLE001 — 視窗已經關了
            self.job = None

    def stop(self):
        if self.job is not None:
            try:
                self.root.after_cancel(self.job)
            except Exception:  # noqa: BLE001
                pass
            self.job = None
        if _state["sink"] is self:
            _state.update(sink=None, depth=0, top=(0.0, None))

    def check(self):
        """離上一次多久了：比預定的晚超過 limit、而且那段時間主程式在忙 → 記一筆。回傳記了什麼（沒有 → None）。"""
        now, busy = self.clock(), self.busy()
        gap, worked = now - self.last - self.beat / 1000.0, busy - self.last_busy
        top, _state["top"] = _state["top"], (0.0, None)
        self.last, self.last_busy = now, busy
        if not self.limit <= gap < TOO_LONG or worked < gap * BUSY_SHARE:
            return None
        kind = (name_of(top[1]) if top[0] >= NAMED else "") or REDRAW
        try:
            self.note(kind, int(round(gap * 1000)))
        except Exception:  # noqa: BLE001 — 記不下來不能讓畫面壞掉
            pass
        return kind, gap

    def _beat(self):
        self.job = None
        self.check()
        try:
            self.job = self.root.after(self.beat, self._beat)
        except Exception:  # noqa: BLE001
            self.job = None


def add(data, version, kind, ms):
    """記進 {"version", "kinds": {名字: [次數, 最久毫秒]}}；換版本就清掉重來。種類太多就併進「其他」。"""
    if data.get("version") != version:
        data.clear()
        data.update(version=version, kinds={})
    kinds = data.setdefault("kinds", {})
    if kind not in kinds and len(kinds) >= MAX_KINDS:
        kind = OTHER
    row = kinds.setdefault(kind, [0, 0])
    row[0], row[1] = int(row[0]) + 1, max(int(row[1]), int(ms))
    return data


def stats(data, version):
    """→ {"n", "worst", "rows": [(名字, 次數, 最久毫秒)]}（最久的在前）；這一版沒有紀錄 → None。"""
    if not isinstance(data, dict) or data.get("version") != version:
        return None
    rows = []
    for kind, row in (data.get("kinds") or {}).items():
        try:
            rows.append((str(kind), int(row[0]), int(row[1])))
        except (TypeError, ValueError, IndexError):
            continue
    if not rows:
        return None
    rows.sort(key=lambda r: (-r[2], -r[1], r[0]))
    return {"n": sum(r[1] for r in rows), "worst": rows[0][2], "rows": rows}


def text_for_claude(name, version, st):
    lines = [f"{name} v{version} 畫面停頓紀錄（超過 {int(LIMIT * 1000)} 毫秒才記；只有動作名稱、次數、最久幾毫秒）"]
    lines += [f"- {kind}：{n} 次，最久 {ms} 毫秒" for kind, n, ms in st["rows"]]
    return "\n".join(lines)
