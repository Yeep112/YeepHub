"""這台電腦上 Yeep Hub 記住的東西（%LOCALAPPDATA%\\YeepHub\\state.json）。

  cache      上次從 GitHub 讀到的資料（離線時顯示，旁邊寫是什麼時候的）
  skip       「略過這一版」：{軟體: 版本}
  dirs       使用者自己選的安裝資料夾：{軟體: 路徑}
  installed  Yeep Hub 裝的版本：{軟體: {version, sha, at}}（讀不到軟體自己的版本號時用）
  timings    這台電腦過去的速度：{軟體: {download_bps: [...], install_s: [...], receive_s: [...]}}
  staged     「下次開啟時更新」：{軟體: {version, zip, sha}}
寫檔先寫暫存檔再換名，當機也不會留下一半的檔案；畫面和背景同時存也不會撞在一起（v0.86.0）。
每天第一次存之前把好的那一份留成 state.bak.json：突然斷電把 state.json 弄壞時用它，不會整個從頭來（以前讀不懂就當作第一次用，釘選、資料夾、封面全部沒了）。
"""
from __future__ import annotations

import itertools
import json
import os
import shutil
import threading
import time

from . import config

KEEP_TIMINGS = 8
BACKUP_EVERY_S = 86400


class Store:
    def __init__(self, path=None):
        self.path = path or os.path.join(config.data_dir(), "state.json")
        self.recovered = None               # state.json 壞了："bak"＝用了備份、"lost"＝沒有備份，從頭開始
        self._lock, self._turn, self._last = threading.Lock(), itertools.count(1), 0
        self._kept, self._good = 0.0, False
        self.data = self._read()

    def beside(self, name):
        """旁邊的檔：state.json → state.bak.json（name="bak"）、state.broken.json（name="broken"）。"""
        return os.path.splitext(self.path)[0] + f".{name}.json"

    @staticmethod
    def _load(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("不是一份設定")
        return data

    def _read(self):
        try:
            data = self._load(self.path)
            self._good = True
            return data
        except OSError:                     # 第一次用、或自己刪掉要重來
            return {}
        except ValueError:
            pass
        self.set_aside()
        try:
            data = self._load(self.beside("bak"))
            self.recovered = "bak"
            return data
        except (OSError, ValueError):
            self.recovered = "lost"
            return {}

    def set_aside(self):
        """硬碟上這一份抄一份留著（state.broken.json，下次存檔會蓋掉原本的）：要看是哪裡壞了才有得看。"""
        try:
            shutil.copyfile(self.path, self.beside("broken"))
        except OSError:
            pass

    def _keep(self):
        """硬碟上那一份是好的（讀得懂、或是自己寫的）才留，一天一次；壞掉的不能蓋過備份。"""
        if not self._good or time.time() - self._kept < BACKUP_EVERY_S:
            return
        self._kept = time.time()
        try:
            if os.path.getsize(self.path) > 2:
                tmp = self.beside("bak") + ".tmp"
                shutil.copyfile(self.path, tmp)
                os.replace(tmp, self.beside("bak"))
        except OSError:
            pass

    def _text(self):
        for i in range(6):
            try:
                return json.dumps(self.data, ensure_ascii=False, indent=1) + "\n"
            except RuntimeError:             # 背景正好在改（dictionary changed size during iteration）：等一下再排一次
                if i == 5:
                    raise
                time.sleep(0.005)

    LOCK_S = 2.0

    def save(self):
        """畫面和背景會同時存：各寫各的暫存檔，換過去的那一下才排隊；後面存的已經寫好了，前面慢的就不蓋回去。
        **排隊一定要有期限**：背景那邊拿著鎖的時候，Python 可能剛好在收垃圾、要畫面那邊幫忙刪一張圖，畫面這邊又在等鎖，兩邊就永遠等下去
        （整個視窗當掉；v0.86.0 做到一半測試抓到的）。所以鎖裡面只放最少的事，等太久就不等了。"""
        n = next(self._turn)
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        text, tmp = self._text(), f"{self.path}.{os.getpid()}-{n}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            got = self._lock.acquire(timeout=self.LOCK_S)
            try:
                if n > self._last:
                    self._keep()
                    self._swap(tmp)
                    self._last, self._good = n, True
            finally:
                if got:
                    self._lock.release()
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def _swap(self, tmp):
        for i in range(6):
            try:
                return os.replace(tmp, self.path)
            except PermissionError:          # Windows：防毒或另一個程式剛好在讀，等一下就好
                if i == 5:
                    raise
                time.sleep(0.02 * (i + 1))

    def section(self, name):
        """state.json 裡的一節（dict）。檔案被改成別的樣子也給一個空的，不要整個打不開（v0.86.0）。"""
        got = self.data.get(name)
        if not isinstance(got, dict):
            got = self.data[name] = {}
        return got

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
