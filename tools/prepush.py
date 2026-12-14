"""推 pending 之前的檢查（v0.9.1）：Claude 每次推 Yeep Hub 的 pending 之前跑一次。

    python tools/prepush.py            # 先 git fetch，再檢查；有問題就印 ✗ 並回傳 1（不要推）

檢查的內容在 yeep-core 的 `prepush`（每個 Yeep 軟體都一樣）：版本號（release.json）要比 GitHub 上 main 的新
（收過的版號不再推）、要接在 GitHub 上最新的 pending 和 main 後面。只讀 git，不改任何東西。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from yeephub.yeep_core import prepush as _P  # noqa: E402

parse_version = _P.parse_version


def check(root=ROOT, fetch=True, log=print):
    return _P.check(root, fetch=fetch, log=log)


if __name__ == "__main__":
    sys.exit(_P.main(ROOT))
