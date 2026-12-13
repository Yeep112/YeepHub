"""這台電腦上 Yeep Hub 記住的東西（%LOCALAPPDATA%\\YeepHub\\state.json）。

  cache      上次從 GitHub 讀到的資料（離線時顯示，旁邊寫是什麼時候的）
  skip       「略過這一版」：{軟體: 版本}
  dirs       使用者自己選的安裝資料夾：{軟體: 路徑}
  installed  Yeep Hub 裝的版本：{軟體: {version, sha, at}}（讀不到軟體自己的版本號時用）
  timings    這台電腦過去的速度：{軟體: {download_bps: [...], install_s: [...], receive_s: [...]}}
  staged     「下次開啟時更新」：{軟體: {version, zip, sha}}
寫檔先寫暫存檔再換名，當機也不會留下一半的檔案。
"""
from __future__ import annotations

import json
import os
import time

from . import config

KEEP_TIMINGS = 8


class Store:
    def __init__(self, path=None):
        self.path = path or os.path.join(config.data_dir(), "state.json")
        self.data = self._read()

    def _read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, self.path)

    def section(self, name):
        return self.data.setdefault(name, {})

    # ---- 快取 ----
    def put_cache(self, app_id, kind, value, now=None):
        self.section("cache").setdefault(app_id, {})[kind] = {"at": now or time.time(), "value": value}

    def get_cache(self, app_id, kind):
        """回傳 (value, 存下來的時間) 或 (None, None)。"""
        item = self.section("cache").get(app_id, {}).get(kind)
        if not item:
            return None, None
        return item.get("value"), item.get("at")

    # ---- 計時 ----
    def add_timing(self, app_id, kind, value):
        lst = self.section("timings").setdefault(app_id, {}).setdefault(kind, [])
        lst.append(float(value))
        del lst[:-KEEP_TIMINGS]

    def timings(self, app_id, kind):
        return list(self.section("timings").get(app_id, {}).get(kind, []))

    def all_timings(self, kind):
        out = []
        for per in self.section("timings").values():
            out += per.get(kind, [])
        return out
