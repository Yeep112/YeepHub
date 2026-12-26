"""hub.py 和它拆出去的幾個檔共用的小東西（v0.40.0 從 hub.py 搬出來，內容沒改）：HubError 和三個小函式。"""
from __future__ import annotations

import os
import re
import time
from . import config, estimate, fsutil, installer, localapps, owner, plugins, procs, receivecheck, sources, status

__all__ = ["HubError", "FAILED_WORDS", "brief", "_fmt_at", "_remove", "_find_python"]


# 動態裡這幾種字＝那一次沒成功（動態視窗、這七天的長條、「剛換好的」都看這個）
FAILED_WORDS = ("沒有發佈", "沒有還原", "開啟失敗", "沒開起來", "失敗", "沒有更新", "沒有自動更新")


class HubError(Exception):
    pass


def brief(text, most=30):
    """一條更新說明的開頭：清單裡一條一小段（v0.73.0）。在句號、分號斷；還是太長就斷在逗號，不會切在字的中間。"""
    said = re.split(r"[。；]", str(text or "").strip())[0].strip()
    if len(said) <= most:
        return said
    out = ""
    for part in re.split(r"(?<=[，、：])", said):
        if out and len(out + part) > most:
            break
        out += part
    out = out.rstrip("，、：")
    return out if len(out) <= most + 8 else out[:most] + "…"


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
