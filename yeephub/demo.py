"""假資料：自我測試和單元測試用。全部放在暫存資料夾，用完 cleanup() 刪掉；不連網、不碰真的軟體。"""
from __future__ import annotations

import json
import os
import tempfile
import time

from . import config, fsutil
from .hub import Hub
from .installer import Installer
from .net import NetError
from .store import Store


class OfflineNet:
    """一連網就說沒網路（自我測試不能真的連 GitHub）。"""
    api_calls = 0

    def __getattr__(self, name):
        def fail(*a, **k):
            raise NetError("沒有網路（測試）", offline=True)
        return fail


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


NAMES = ["量測排程器", "光譜小幫手", "晶片相簿", "溫度記錄", "樣品清單", "AFM 看圖", "報帳助手", "論文書架",
         "Raman 分析", "磁場掃描", "電阻量測", "共用行事曆"]


COLORS = ["#2f6fdb", "#c2410c", "#0f766e", "#9d174d", "#6d28d9", "#a16207", "#1d4ed8", "#15803d", "#be123c", "#475569"]


def extra_apps(cfg, n):
    """n 個假軟體（測試「以後軟體很多」時的排版）：名字長短不一、分在不同組、有的沒有組。"""
    base = [a for a in cfg["apps"] if a.get("role") != "hub" and a["published"]["kind"] != "tallomi_manifest"][0]
    groups = [g["id"] for g in cfg["hub"].get("groups", [])] + [None]
    out = []
    for i in range(n):
        a = json.loads(json.dumps(base))
        a["id"] = f"dummy{i:02d}"
        name = NAMES[i % len(NAMES)]
        a["name"] = name + (f" {i}" if i >= len(NAMES) else "") + ("（名字特別長的實驗室共用工具）" if i % 7 == 3 else "")
        a["tagline"] = "測試用的假軟體：" + "說明可長可短。" * (1 + i % 4)
        a["group"] = groups[i % len(groups)]
        a["repo"] = f"Yeep112/dummy{i:02d}"
        a.pop("owner", None)
        a.pop("screenshot", None) if i % 2 else None
        a.pop("icon", None) if i % 3 else None
        a.pop("entries", None)
        a.pop("unofficial", None)
        a["color"] = COLORS[i % len(COLORS)]
        out.append(a)
    return out


def make(owner_mode=True, root=None, extra=0, home="cards"):
    """回傳 (hub, 暫存資料夾)。每個軟體都「裝好了舊版」、GitHub 上有新版；擁有者模式時也有 pending。
    extra=N：多加 N 個假軟體（看軟體很多時的排版）。home：首頁的樣子（"cards" 卡片、"wall" 封面牆、"fridge" 冰箱；v0.67.0 起真的預設是封面牆）。"""
    root = root or tempfile.mkdtemp(prefix="yeephub-demo-")
    cfg = config.load()
    for a in cfg["apps"]:
        a.pop("added", None)          # 「新加入」照今天的日期算：示範資料、截圖、測試不能跟著日期變
    if extra:
        cfg["apps"] = cfg["apps"] + extra_apps(cfg, extra)
    store = Store(os.path.join(root, "data", "state.json"))
    now = time.time() - 3600
    for i, app in enumerate(config.apps(cfg, include_hub=True)):
        aid = app["id"]
        folder = os.path.join(root, "apps", aid)
        launch = app["install"].get("launch", [])
        if launch:
            _write(os.path.join(folder, *launch[0].split("/")), "echo demo\n")
        for spec in app["install"].get("version_probe", [])[:1]:
            path = os.path.join(folder, *spec["file"].split("/"))
            if "json" in spec:
                _write(path, json.dumps({"version": "0.9.0"}))
            else:
                _write(path, 'VERSION = "0.9.0"\n__version__ = "0.9.0"\nversion = "0.9.0"\n')
        store.section("dirs")[aid] = folder
        kind = app["published"]["kind"]
        dl = {"kind": "website", "url": app["published"].get("website")} if kind == "tallomi_manifest" else \
            {"kind": "zip", "url": "https://example.invalid/x.zip", "size": 3_400_000 if i % 2 else None,
             "size_estimate": 2_000_000, "sha": "abc"}
        store.put_cache(aid, "published", {
            "version": "1.0.%d" % i, "date": "2026-12-13",
            "notes": ["第一條說明：修好一個很長很長的問題，讓畫面在窄的視窗裡也要能換行而不是被切掉"] +
                     ["第 %d 條說明" % n for n in range(2, 6)],
            "history": [], "download": dl, "unpacked_size": 9_000_000}, now=now)
        if owner_mode:
            store.put_cache(aid, "pending", {"version": "1.1.%d" % i, "sha": "def",
                                             "ci_state": ["success", "failure", "running"][i % 3],
                                             "ci_text": ["全部通過", "Windows 沒過", "還在跑（2/3）"][i % 3],
                                             "ci_seconds": 300, "same_as_main": False,
                                             # 兩個軟體疊了三版（v0.77.0）：一次收，每一版多了什麼都列得出來
                                             "history": [["1.1.%d" % (i - 1), "2026-12-12", ["停在小圖上就看得到大圖，不用一張一張打開", "按空白鍵也可以"]],
                                                         ["1.1.%d" % (i - 2), "2026-12-11", ["搜尋打想做的事就找得到"]]] if aid in ("magictool", "notebook") else [],
                                             "worklog": {"title": "示範：卡片換新樣子、修好一個問題",
                                                         "points": ["卡片加上漸層和進度條",
                                                                    "修好窄視窗時按鈕被切掉",
                                                                    "收更新前先自動備份"]}}, now=time.time() - 60)
    # 「最近開過」列：示範兩個（n=0：不影響「常用的在前」的排序）
    for k, aid in enumerate(("tallomi", "magictool")):
        store.section("opens")[aid] = {"n": 0, "at": time.time() - 600 - k * 7200}
    store.save()
    owners_clone = {config.expand((a.get("owner") or {}).get("clone", "")) for a in config.apps(cfg)}

    def exists(p):
        if not owner_mode:
            return False
        return any(p.startswith(c) for c in owners_clone if c)

    # 卡片上的即時數據（v0.7.0）：示範三個軟體
    from . import status
    sdir = os.path.join(root, "status")
    status.write("tallomi", [("上次備份", "今天 09:10", "good")], base=sdir)
    status.write("magictool", [("樣品", "18 片"), ("本週蝕刻", "3 次")], "最近：P038 蝕刻速率 2.1 nm/min", base=sdir)
    status.write("lowtempanalysis", [("最近分析", "P038_RT.db")], "1D：R–T，2 K～300 K", base=sdir)
    hub = Hub(cfg=cfg, store=store, net=OfflineNet(), inst=Installer(os.path.join(root, "data")),
              exists=exists, offline_mode=True, proc_runner=lambda *a, **k: None, status_dir=sdir,
              owner_check=lambda apps, exists: owner_mode)          # 示範資料沒有真的私鑰
    hub.demo_root = root
    home = os.environ.get("YEEPHUB_DEMO_HOME") or home
    hub.ui_set("home", "wall" if home == "fridge" else home)
    hub.ui_set("wall_style", "fridge" if home == "fridge" else "covers")
    hub.marks = False          # 示範的開發資料夾是真的路徑（D:\\YeepHub…）：不讀寫那裡的收更新紀錄（使用者電腦上收更新時跑測試，v0.9.1）
    hub.ui_set("receive_bg", False)   # 示範資料：收更新照舊「開視窗」那條路（背景的另外測，v0.12.0）
    return hub, root


def short_paths(hub):
    """截圖用：卡片上不顯示暫存資料夾，改顯示每個軟體平常裝的位置（apps.json 的第一個 default_dirs）。"""
    out = {}
    for app in hub.apps(include_hub=True):
        folder = hub.store.section("dirs").get(app["id"])
        if not folder:
            continue
        dirs = app["install"].get("default_dirs") or ["D:\\Yeep\\" + app["name"].replace(" ", "")]
        out[os.path.normcase(os.path.abspath(folder))] = dirs[0]
    return out


def calm(hub, now=None):
    """平常最常看到的樣子：每一個都是最新的、沒有等著收的，這一週用過幾次、換過幾個新版（編的）。"""
    now = now or time.time()
    said = ("磁場的單位可以自己選，mT、µT 都行", "手機離線記的帳，電腦打開會自己接上", "搜尋打想做的事就找得到", "圖存檔時自動取名字")
    for i, app in enumerate(hub.apps()):
        pub, _at = hub.store.get_cache(app["id"], "published")
        have = (hub.view(app) or {}).get("installed") or "0.9.0"
        hub.store.put_cache(app["id"], "published", dict(pub or {}, version=have, notes=[said[i % len(said)], "修好幾個小問題"]))
        hub.store.put_cache(app["id"], "pending", None)
    pub, _at = hub.store.get_cache("magictool", "published")            # 這個一次換了三版（v0.77.0）
    if pub:
        hub.store.put_cache("magictool", "published", dict(pub, history=[["0.8.0", "2026-12-12", ["停在小圖上就看得到大圖", "按空白鍵也可以"]],
                                                                         ["0.7.0", "2026-12-11", ["樣品可以加照片"]], ["0.6.0", "2026-12-10", ["第一版"]]]))
        hub.note_jump("magictool", "0.6.0", pub["version"])
    apps = [a["id"] for a in hub.apps(include_hub=False)]
    items = hub.store.section("events").setdefault("items", [])
    items += [{"t": now - 86400 * d - 1800 * k, "kind": "open", "app": apps[(d + k) % len(apps)], "text": "打開"}
              for d, n in enumerate((3, 6, 2, 9, 5, 0, 4)) for k in range(n)]
    items += [{"t": now - 86400 * d - 600, "kind": "receive", "app": apps[i % len(apps)], "text": "收更新 v0.9.0：已發佈"} for i, d in enumerate((0, 0, 1, 1, 3, 4))]
    items.sort(key=lambda e: e["t"])


def cleanup(root):
    fsutil.rmtree(root)


def demo_gif(path, width=48, height=24, frames=3, delay=12):
    """自己做一張會動的小 GIF（彩色橫條往右移）：測試「放自己的圖片」用，不需要 Pillow，也沒有著作權問題。
    每個像素前面都送一次 clear code，LZW 的碼長一直是 3 位元，寫起來最簡單（每個看圖程式都讀得懂）。"""
    palette = [(255, 156, 199), (143, 211, 255), (255, 255, 255), (91, 141, 239)]
    out = bytearray(b"GIF89a")
    out += width.to_bytes(2, "little") + height.to_bytes(2, "little") + bytes([0xF1, 0, 0])
    for r, g, b in palette:
        out += bytes([r, g, b])
    out += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"        # 一直重播
    for k in range(frames):
        out += b"\x21\xf9\x04\x00" + delay.to_bytes(2, "little") + b"\x00\x00"
        out += b"\x2c\x00\x00\x00\x00" + width.to_bytes(2, "little") + height.to_bytes(2, "little") + b"\x00"
        pixels = [((x * 4 // width) + k) % 4 for _y in range(height) for x in range(width)]
        bits, nbits, data = 0, 0, bytearray()
        for code in [c for p in pixels for c in (4, p)] + [5]:
            bits |= code << nbits
            nbits += 3
            while nbits >= 8:
                data.append(bits & 0xFF)
                bits >>= 8
                nbits -= 8
        if nbits:
            data.append(bits & 0xFF)
        out += b"\x02"
        for i in range(0, len(data), 255):
            chunk = data[i:i + 255]
            out += bytes([len(chunk)]) + chunk
        out += b"\x00"
    out += b"\x3b"
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(bytes(out))
    return path
