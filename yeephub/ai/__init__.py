"""AI 連線（MCP）：讓 Claude Desktop / Claude Code 等 AI 看得到 Yeep Hub（和 LowTempAnalysis 一樣的做法）。

  bridge.py      Yeep Hub 裡的本機連線（只接受 127.0.0.1 + 隨機金鑰；預設關閉，你按「開啟」才開）
  tools.py       AI 可以用的工具：看軟體清單、版本、Claude 準備好的更新、收更新和開啟的紀錄；
                 擁有者的電腦上（經過你同意）還可以打開軟體、收更新
  mcp_server.py  `python -m yeephub mcp`：給 Claude Desktop / Claude Code 啟動的 MCP 伺服器（stdio），
                 把 AI 的要求轉給開著的 Yeep Hub

規則（使用者 2026-12-13）：更新只有擁有者本人能收；別人的電腦上 AI 只能看，不能打開、不能收更新、不能改任何東西。
AI 按的每個按鈕都跟你自己按一樣，不會多做：收更新一樣先跳確認視窗、在收更新視窗要你自己按 Y 才發佈。
只用標準函式庫，Python 3.9 能跑。
"""
from __future__ import annotations

import json
import os

PERMS = ("read", "ask", "write")
PERM_LABELS = {"read": "只能看", "ask": "可以操作（每次先問我）", "write": "可以操作（不用問）"}
SERVER_NAME = "yeep-hub"
INFO_FILE = "ai_bridge.json"


def info_path(data_dir=None):
    """連線資訊（port、這次的隨機金鑰）放在 Yeep Hub 自己的資料夾；MCP 伺服器從同一個地方讀。"""
    if data_dir is None:
        from .. import config
        data_dir = config.data_dir()
    return os.path.join(data_dir, INFO_FILE)


def read_info(data_dir=None):
    try:
        with open(info_path(data_dir), encoding="utf-8") as f:
            info = json.load(f)
        return info if isinstance(info, dict) and info.get("port") else None
    except (OSError, ValueError):
        return None
