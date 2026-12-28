"""hub.py 和它拆出去的幾個檔共用的小東西（v0.40.0 從 hub.py 搬出來，內容沒改）：HubError 和三個小函式。"""
from __future__ import annotations

import os
import re
import time
from . import config, estimate, fsutil, installer, localapps, owner, plugins, procs, receivecheck, sources, status
from .sources import brief

__all__ = ["HubError", "FAILED_WORDS", "PUSHED", "was_sent", "brief", "_fmt_at", "_remove", "_find_python"]


# 動態裡這幾種字＝那一次沒成功（動態視窗、這七天的長條、「剛換好的」都看這個）
FAILED_WORDS = ("沒有發佈", "沒有還原", "開啟失敗", "沒開起來", "失敗", "沒有更新", "沒有自動更新")


# 收更新推上去了、GitHub 還沒做出安裝檔（兩個 launcher）：不能寫「已發佈」（v0.91.0）
PUSHED = "推上去了，GitHub 還沒做好安裝檔"


def was_sent(text):
    """動態裡收更新的那一筆：這台電腦要做的都做完了（已發佈，或推上去、等 GitHub 做安裝檔）。"""
    return "已發佈" in str(text) or PUSHED in str(text)


class HubError(Exception):
    pass


def _fmt_at(ts):
    try:
        return time.strftime("%m/%d %H:%M", time.localtime(float(ts)))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def _remove(path):
    if not path:
        return
    try:
        os.remove(path)
    except OSError:
        fsutil.rmtree(path) if os.path.isdir(path) else None


def _find_python():
    """這台電腦有沒有 Python 或 Anaconda（PATH、py 啟動器、常見的 Anaconda／Miniconda 位置）。"""
    import shutil
    if shutil.which("python") or shutil.which("py") or shutil.which("conda"):
        return True
    home = os.path.expanduser("~")
    roots = [home, os.environ.get("ProgramData", ""), os.environ.get("LOCALAPPDATA", "")]
    for r in roots:
        for n in ("anaconda3", "miniconda3", "Anaconda3", "Miniconda3", os.path.join("Programs", "Python")):
            if r and os.path.isdir(os.path.join(r, n)):
                return True
    return False
