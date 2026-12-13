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
        out.append(a)
    return out


def make(owner_mode=True, root=None, extra=0):
    """回傳 (hub, 暫存資料夾)。每個軟體都「裝好了舊版」、GitHub 上有新版；擁有者模式時也有 pending。
    extra=N：多加 N 個假軟體（看軟體很多時的排版）。"""
    root = root or tempfile.mkdtemp(prefix="yeephub-demo-")
    cfg = config.load()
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
                                             "ci_seconds": 300, "same_as_main": False}, now=now)
    store.save()
    owners_clone = {config.expand((a.get("owner") or {}).get("clone", "")) for a in config.apps(cfg)}

    def exists(p):
        if not owner_mode:
            return False
        return any(p.startswith(c) for c in owners_clone if c)

    hub = Hub(cfg=cfg, store=store, net=OfflineNet(), inst=Installer(os.path.join(root, "data")),
              exists=exists, offline_mode=True, proc_runner=lambda *a, **k: None)
    hub.demo_root = root
    return hub, root


def cleanup(root):
    fsutil.rmtree(root)
