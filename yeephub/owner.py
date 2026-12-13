"""擁有者模式：只在有開發資料夾的電腦上出現（例如 D:\\MagicTool 是 GitHub Desktop 的資料夾、旁邊有收更新.bat）。

判斷方式：apps.json 的 owner.clone 資料夾存在、裡面有 .git 和收更新的 bat；有寫 signing_key 的軟體
（Tallomi、LowTempAnalysis）還要那個簽章金鑰檔在這台電腦上。只看檔案在不在，不讀內容、不要密碼。
「收更新」按鈕：在新視窗執行那個資料夾的收更新 bat（跟你自己雙擊一樣），Yeep Hub 等它結束、記下花了多久。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

from . import config


def detect(app, exists=os.path.exists):
    """這台電腦是不是這個軟體的擁有者 → {clone, receive, key} 或 None。"""
    own = app.get("owner") or {}
    clone = config.expand(own.get("clone", ""))
    if not clone or not exists(os.path.join(clone, ".git")):
        return None
    receive = os.path.join(clone, own.get("receive", "收更新.bat"))
    if not exists(receive):
        return None
    key = own.get("signing_key")
    if key and not exists(config.expand(key)):
        return None
    return {"clone": clone, "receive": receive, "key": bool(key)}


def can_receive(pend):
    """(可以按嗎, 原因)。雲端測試沒過 → 不能按。"""
    if not pend:
        return False, "沒有待收的更新"
    if pend.get("same_as_main"):
        return False, "這一版已經發佈過了"
    state = pend.get("ci_state")
    if state == "failure":
        return False, "雲端測試沒有通過，不能收"
    if state == "running":
        return True, "雲端測試還在跑：收更新會等它跑完（最多 15 分鐘）"
    if state == "none":
        return True, "還沒有雲端測試紀錄：收更新會等，沒有紀錄就不發佈"
    if state == "no_cloud":
        return True, "雲端額度用完：收更新會在你電腦上完整測試，要你按 Y 才發佈"
    return True, ""


def run_receive(info, popen=None):
    """在新的視窗執行收更新 bat，等它結束。回傳 (結束代碼, 秒)。"""
    popen = popen or subprocess.Popen
    t0 = time.monotonic()
    bat = info["receive"]
    if sys.platform.startswith("win"):
        proc = popen(["cmd", "/c", "start", "收更新", "/wait", "cmd", "/c", bat], cwd=info["clone"])
    elif sys.platform == "darwin":
        proc = popen(["open", "-W", "-a", "Terminal", bat], cwd=info["clone"])
    else:
        proc = popen(["bash", bat], cwd=info["clone"])
    code = proc.wait()
    return code, time.monotonic() - t0
