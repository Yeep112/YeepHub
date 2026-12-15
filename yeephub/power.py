"""電腦是不是用電池（v0.22.0）：筆電拔掉電源時「新版一發佈就通知」自動放慢。

只用標準函式庫：Windows 用 GetSystemPowerStatus（ctypes）。看不出來（桌機、Mac、Linux、出錯）→ None，當作插著電。
"""
from __future__ import annotations

import ctypes
import sys


class _Status(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def on_battery():
    """True = 用電池；False = 插著電；None = 看不出來。"""
    if not sys.platform.startswith("win"):
        return None
    try:
        st = _Status()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            return None
        if st.BatteryFlag == 128:                 # 沒有電池（桌機）
            return False
        return {0: True, 1: False}.get(st.ACLineStatus)
    except Exception:  # noqa: BLE001
        return None
