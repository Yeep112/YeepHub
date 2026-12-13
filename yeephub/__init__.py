"""Yeep Hub：Yeep 各軟體的入口（桌面版）。

版本號只寫在 release.json（和 Magic Tool 一樣），這裡讀出來。軟體的名字寫在 docs/apps.json 的 hub.name，
要改名只改那一個地方。
"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Windows 工作列用的「身分」（AppUserModelID）：Yeep Hub 視窗和捷徑都設這個，
# 工作列上就是自己一格、用自己的圖示，不會和其他用 pythonw 開的程式（Magpie、Magic Tool…）併在一起。
APP_ID = "Yeep112.YeepHub"


def _read_version():
    try:
        with open(os.path.join(ROOT, "release.json"), encoding="utf-8") as f:
            return str(json.load(f).get("version", "0"))
    except (OSError, ValueError):
        return "0"


__version__ = _read_version()
