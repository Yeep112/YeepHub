"""Windows 免安裝版：Yeep Hub 資料夾裡帶著一份 Python（python/，有 numpy、scipy、pandas、matplotlib）。

使用者電腦上沒有 Python 時，LowTempAnalysis、Magic Tool 這些軟體也用得到這一份：它們的啟動檔會自己找 Python，
最後會看 PATH，所以這裡把自己的 python/ 放進 PATH 就好，不用改那些軟體。已經有 Anaconda 的電腦照舊先用自己的
（它們先找 Anaconda、登錄檔，最後才看 PATH）。只改這個程式自己和它打開的軟體，不改電腦的設定、不寫登錄檔。
"""
from __future__ import annotations

import os
import sys

from . import ROOT

FOLDER = "python"


def folder(root=None, exe=None) -> str:
    """正在用自己帶的 Python 跑 → 那個資料夾；不是免安裝版 → ""。"""
    d = os.path.join(root or ROOT, FOLDER)
    here = os.path.dirname(os.path.abspath(exe or sys.executable))
    return d if os.path.normcase(here) == os.path.normcase(os.path.abspath(d)) else ""


def use(env=None, root=None, exe=None) -> bool:
    """把帶著的 Python 放到 PATH 最前面（做過就不重複）。回傳是不是免安裝版。"""
    env = os.environ if env is None else env
    d = folder(root, exe)
    if not d:
        return False
    parts = [p for p in env.get("PATH", "").split(os.pathsep) if p]
    want = [d, os.path.join(d, "Scripts")]
    env["PATH"] = os.pathsep.join(want + [p for p in parts if p not in want])
    return True
