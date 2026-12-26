"""整理空間：更新用完的暫存、太舊的紀錄、沒人用的圖片，定期清掉（使用者 2026-12-14 要求）。

什麼時候清
  · 打開 Yeep Hub 時：離上次整理超過 1 天才做一次（在背景執行緒，畫面不會卡；不常駐、不排程）。
  · 「⋯ 設定」→「整理空間」、指令面板「整理空間」：馬上做一次，並說清掉多少。

清哪些（只清 Yeep Hub 自己的東西）
  downloads/   下載用的暫存 zip：沒有被「下次開啟時更新」用到、超過 1 小時沒動的（正在下載的不會被清）。
  staged       「下次開啟時更新」排了 30 天還沒裝、或版本已經不比裝好的新：連 zip 一起刪。
  logs/        開啟紀錄超過 30 天的；被佔用時另開的舊紀錄（<軟體>-<時間>.log）超過 1 天的。
  rollback/    已經不在清單裡的軟體的備份、壞掉的備份（沒有 rollback.json）。**每個軟體的「上一版」一定留著**（還原要用；v0.16.0 起照設定留 1～3 版，多的才丟）。
  state.*.tmp  存設定存到一半當掉留下的，超過 1 天的；state.broken.json（壞掉時抄一份留著的）超過 30 天的。
  media/       換掉之後沒人用的圖片（標題列、卡片、自訂圖示都沒有指到它），超過 1 天的。
  軟體資料夾   更新當掉時留下的「*.yeephub-new」半成品（只看 Yeep Hub 裝的資料夾，開發資料夾不碰）。
  %TEMP%       Yeep Hub 留下的 yeephub-* 暫存資料夾（自我測試、示範資料），超過 2 天的。
"""
from __future__ import annotations

import os
import tempfile
import time

from . import fsutil, installer
from .yeep_core import tmpfiles

DAY = 86400
DOWNLOAD_AGE = 3600
STAGED_DAYS = 30
LOG_DAYS = 30
EVERY = DAY                 # 打開時：離上次整理超過這麼久才做
TEMP_PREFIX = "yeephub-"
NEW_SUFFIX = ".yeephub-new"


def _size(path):
    if os.path.isdir(path):
        return installer.folder_size(path)
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _age(path, now):
    try:
        return now - os.path.getmtime(path)
    except OSError:
        return 0


def _rm(path):
    """刪掉，回傳空出多少位元組（刪不掉回傳 0，例如檔案正在用）。"""
    size = _size(path)
    try:
        if os.path.isdir(path):
            fsutil.rmtree(path)
        else:
            os.remove(path)
    except OSError:
        pass
    return 0 if os.path.exists(path) else size


class Result:
    def __init__(self):
        self.parts = {}            # 類別 → [個數, 位元組]

    def add(self, kind, nbytes):
        p = self.parts.setdefault(kind, [0, 0])
        p[0] += 1
        p[1] += nbytes

    @property
    def files(self):
        return sum(p[0] for p in self.parts.values())

    @property
    def bytes(self):
        return sum(p[1] for p in self.parts.values())

    def as_dict(self):
        return {"files": self.files, "bytes": self.bytes,
                "parts": {k: {"files": v[0], "bytes": v[1]} for k, v in self.parts.items()}}


LABELS = {"downloads": "下載暫存", "staged": "過期的「下次開啟時更新」", "logs": "舊的開啟紀錄",
          "rollback": "用不到的備份", "media": "沒在用的圖片", "half": "更新留下的半成品", "temp": "系統暫存"}


def describe(res, fmt_bytes):
    """給使用者看的一句話。"""
    if not res["files"]:
        return "很乾淨，沒有要清的暫存"
    parts = [f"{LABELS.get(k, k)} {v['files']} 個" for k, v in res["parts"].items()]
    return f"清掉 {res['files']} 個暫存，空出 {fmt_bytes(res['bytes'])}（" + "、".join(parts) + "）"


def due(store, now=None):
    last = float(store.section("housekeep").get("at", 0) or 0)
    return (now or time.time()) - last >= EVERY


def sweep(hub, now=None, temp_root=None):
    """清一次。回傳 {files, bytes, parts}；記下時間和結果（state.json 的 housekeep）。"""
    now = time.time() if now is None else now
    res = Result()
    data = hub.data_dir
    store = hub.store
    staged = store.section("staged")
    # 「下次開啟時更新」：太久或已經不需要的
    for aid in list(staged):
        st = staged.get(aid) or {}
        try:
            app = hub.app(aid)
        except KeyError:
            app = None
        stale = app is None or now - float(st.get("at", now)) > STAGED_DAYS * DAY
        if not stale and app is not None:
            cur = hub.installed_version(app)
            from .sources import newer
            stale = bool(cur and st.get("version") and not newer(st["version"], cur))
        if not st.get("zip") or not os.path.isfile(st["zip"]):
            staged.pop(aid, None)
            continue
        if stale:
            res.add("staged", _rm(st["zip"]))
            staged.pop(aid, None)
    keep = {os.path.normcase(os.path.abspath(s["zip"])) for s in staged.values() if s.get("zip")}
    # 下載暫存
    dl = os.path.join(data, "downloads")
    for name in _ls(dl):
        p = os.path.join(dl, name)
        if os.path.normcase(os.path.abspath(p)) in keep or _age(p, now) < DOWNLOAD_AGE:
            continue
        res.add("downloads", _rm(p))
    # 紀錄
    logs = os.path.join(data, "logs")
    for name in _ls(logs):
        p = os.path.join(logs, name)
        if name == "hang.log":                          # 開著的時候一直用著（hang.py），結束時它自己刪
            continue
        base = name[:-4] if name.endswith(".log") else name
        extra = "-" in base and base.rsplit("-", 1)[1].isdigit()       # 被佔用時另開的
        if _age(p, now) > LOG_DAYS * DAY or (extra and _age(p, now) > DAY):
            res.add("logs", _rm(p))
    # 備份：每個軟體的上一版留著；不在清單裡的、壞掉的才清
    ids = {a["id"] for a in hub.apps(include_hub=True)}
    rb = os.path.join(data, "rollback")
    for name in _ls(rb):
        p = os.path.join(rb, name)
        if not os.path.isdir(p):
            continue
        broken = not os.path.isfile(os.path.join(p, "rollback.json"))
        if name not in ids or (broken and _age(p, now) > DAY):
            res.add("rollback", _rm(p))
    # 留幾版（v0.16.0，設定改小了）：多的丟掉
    inst = getattr(hub, "inst", None)
    if inst is not None and hasattr(inst, "trim"):
        for name in _ls(rb):
            if name in ids:
                freed = inst.trim(name)
                if freed:
                    res.add("rollback", freed)
    # 圖片
    used = set()
    pics = [c.get("icon") for c in store.section("custom").values() if isinstance(c, dict)]
    for ui in (store.section("ui"), store.section("ui_aside").get("ui") or {}):          # 先收著的設定（v0.86.0）裡的圖也算有在用
        pics += [ui.get("header_pic")] + list((ui.get("card_pics") or {}).values())
    for p in pics:
        if p and isinstance(p, str):
            used.add(os.path.normcase(os.path.abspath(p)))
    media_dir = os.path.join(data, "media")
    for name in _ls(media_dir):
        p = os.path.join(media_dir, name)
        if os.path.normcase(os.path.abspath(p)) in used or _age(p, now) < DAY:
            continue
        res.add("media", _rm(p))
    # 存設定存到一半當掉留下的、壞掉時抄一份留著的（v0.86.0）
    for name in _ls(data):
        p = os.path.join(data, name)
        if name.startswith("state.") and (name.endswith(".tmp") and _age(p, now) > DAY or name == "state.broken.json" and _age(p, now) > LOG_DAYS * DAY):
            res.add("temp", _rm(p))
    # 軟體資料夾裡更新當掉留下的半成品
    for app in hub.apps(include_hub=False):
        folder = hub.folder(app)
        if not folder or not os.path.isdir(folder) or installer.is_dev_folder(folder):
            continue
        for base, dirs, names in os.walk(folder):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".venv", "node_modules")]
            for n in names:
                if n.endswith(NEW_SUFFIX):
                    p = os.path.join(base, n)
                    if _age(p, now) > DOWNLOAD_AGE:
                        res.add("half", _rm(p))
    # 系統暫存（自我測試、示範資料留下的）
    try:
        tmp = tmpfiles.clean(TEMP_PREFIX, 2 * DAY, root=temp_root or tempfile.gettempdir(), now=now)
        for _ in range(tmp["deleted"]):
            res.add("temp", 0)
        if tmp["deleted"]:
            res.parts["temp"][1] = tmp["bytes"]
    except Exception:  # noqa: BLE001 — 系統暫存讀不到就算了
        pass
    out = res.as_dict()
    hk = store.section("housekeep")
    hk["at"] = now
    hk["last"] = out
    hk["total"] = int(hk.get("total", 0)) + out["bytes"]
    store.save()
    return out


def _ls(d):
    try:
        return sorted(os.listdir(d))
    except OSError:
        return []
