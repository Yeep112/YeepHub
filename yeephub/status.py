"""卡片上的即時數據（v0.7.0，學 Heimdall 的增強型 App、Homarr 的小工具）：每個軟體自己在本機寫一個小 JSON，
Yeep Hub 打開時、視窗回到前面時讀一次（不連網、不輪詢；離線也看得到）。

預設位置：%LOCALAPPDATA%\\Yeep\\status\\<軟體 id>.json（Mac：~/Library/Application Support/Yeep/status；
其他：~/.local/share/Yeep/status）。yeep.json 的 "status" 或外掛也可以指定別的檔。

  {
    "updated": "2026-12-14T09:30:00",          可省略（用檔案的修改時間）
    "items": [{"label": "樣品", "value": "18 片"},
              {"label": "上次備份", "value": "3 天前", "tone": "warn"}],     tone：good / warn / bad / info（可省略）
    "line": "最近一次分析：P038_RT.db（1D）",    一行說明（可省略）
    "context": {"sample": "P038"},              外掛按鈕的 {sample} 會換成這個（v0.8.0；可省略）
    "running": {"version": "1.81.23", "pid": 1234}   正在跑的那一份（v0.9.1；可省略）：pid 還活著、又和硬碟上的版本不一樣時，
                                                卡片寫「開著的是 v1.81.23，重開才會用新的」（收更新改了檔案，但開著的還是舊的）
  }

最多 6 個 items；label 12 字、value 24 字、line 80 字，超過截掉。7 天沒更新的會標「舊資料」。
各軟體要寫的話，用 status.write(app_id, items, line) 這種格式就好（不用 import Yeep Hub）。
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

MAX_BYTES = 64 * 1024
STALE_DAYS = 7
TONES = {"good", "warn", "bad", "info"}
# v0.56.0（使用者 2026-12-24「tallomi那邊不要顯示個人隱私」）：卡片誰走過去都看得到
MONEY = re.compile(r"NT\$|US\$|HK\$|[$＄€£¥￥]\s*[-+−]?\d|\d[\d,.]*\s*(?:元|塊|萬|TWD|NTD|USD|JPY|EUR|CNY|KRW|HKD|GBP|AUD|SGD)\b", re.I)
SHOW_ONLY = {"tallomi": ("上次備份",)}        # 記帳的只放行這幾個；要多放一種，先照 CLAUDE.md「會涉及使用者隱私的改動」問過
CTX_KEY = re.compile(r"^[a-z][a-z0-9_]{0,23}$")


def default_dir():
    env = os.environ.get("YEEPHUB_STATUS_DIR")
    if env:
        return env
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "Yeep", "status")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Yeep", "status")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share"),
                        "Yeep", "status")


def _ts(s):
    try:
        return time.mktime(time.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError, OverflowError):
        return None


def parse(data, mtime=None, now=None):
    """JSON → {updated, items:[(label, value, tone)], line, stale}；不合格回傳 None。"""
    if not isinstance(data, dict):
        return None
    items = []
    for it in data.get("items") or []:
        if not isinstance(it, dict):
            continue
        label, value = it.get("label"), it.get("value")
        if not isinstance(label, str) or value is None or isinstance(value, (dict, list)):
            continue
        tone = it.get("tone") if it.get("tone") in TONES else ""
        items.append((label.strip()[:12], str(value).strip()[:24], tone))
        if len(items) >= 6:
            break
    line = data.get("line") if isinstance(data.get("line"), str) else ""
    ctx = {}
    for k, v in (data.get("context") or {}).items() if isinstance(data.get("context"), dict) else []:
        if isinstance(k, str) and CTX_KEY.match(k) and isinstance(v, (str, int, float)) and not isinstance(v, bool):
            ctx[k] = str(v).strip()[:80]
        if len(ctx) >= 8:
            break
    running = None
    r = data.get("running")
    if isinstance(r, dict) and isinstance(r.get("version"), str) and isinstance(r.get("pid"), int) \
            and not isinstance(r.get("pid"), bool) and r["pid"] > 0:
        running = {"version": r["version"].strip()[:20], "pid": r["pid"]}
    if not items and not line and not ctx and not running:
        return None
    updated = _ts(data.get("updated")) or mtime
    now = now or time.time()
    return {"updated": updated, "items": items, "line": line.strip()[:80], "context": ctx, "running": running,
            "stale": bool(updated and now - updated > STALE_DAYS * 86400)}


def for_screen(app_id, data):
    """卡片、啟動磚可以顯示的部分：任何軟體的金額都不顯示；記帳軟體只留 SHOW_ONLY，也不寫「最近一筆」是什麼時候。"""
    if not data:
        return data
    only = SHOW_ONLY.get(app_id)
    items = [it for it in data["items"] if not MONEY.search(it[1]) and (only is None or it[0] in only)]
    line = "" if only is not None or MONEY.search(data["line"]) else data["line"]
    if not items and not line and data["items"]:
        return None
    return dict(data, items=items, line=line)


class Reader:
    """讀即時數據檔；同一個檔沒改過就用上次讀的（畫面常常重畫，不要一直讀檔）。"""

    def __init__(self, base=None):
        self.base = base or default_dir()
        self.cache = {}

    def path(self, app):
        return app.get("status_file") or os.path.join(self.base, f"{app['id']}.json")

    def read(self, app):
        p = self.path(app)
        try:
            st = os.stat(p)
        except OSError:
            self.cache.pop(p, None)
            return None
        key = (st.st_mtime, st.st_size)
        hit = self.cache.get(p)
        if hit and hit[0] == key:
            return hit[1]
        val = None
        if st.st_size <= MAX_BYTES:
            try:
                with open(p, encoding="utf-8-sig") as f:
                    val = parse(json.load(f), mtime=st.st_mtime)
            except (OSError, ValueError):
                val = None
        self.cache[p] = (key, val)
        return val

    def changed(self, app):
        """這個檔從上次讀之後改過嗎（視窗回到前面時，只重畫有變的卡片）。"""
        p = self.path(app)
        try:
            st = os.stat(p)
        except OSError:
            return p in self.cache
        hit = self.cache.get(p)
        return not hit or hit[0] != (st.st_mtime, st.st_size)


def _item(it):
    """(label, value) 或 (label, value, tone) → dict。"""
    out = {"label": it[0], "value": it[1]}
    if len(it) > 2 and it[2]:
        out["tone"] = it[2]
    return out


def write(app_id, items, line="", base=None, now=None, context=None):
    """給各軟體用的範例：寫一份即時數據（先寫暫存再換名，不會讀到寫一半的）。"""
    d = base or default_dir()
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{app_id}.json")
    data = {"updated": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now or time.time())),
            "items": [_item(it) for it in items],
            "line": line}
    if context:
        data["context"] = dict(context)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return path
