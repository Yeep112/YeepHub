"""hub.py 和它拆出去的幾個檔共用的小東西（v0.40.0 從 hub.py 搬出來，內容沒改）：HubError 和三個小函式。"""
from __future__ import annotations

import os
import time
from . import config, estimate, fsutil, installer, localapps, owner, plugins, procs, receivecheck, sources, status

__all__ = ["HubError", "_fmt_at", "_remove", "_find_python"]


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
