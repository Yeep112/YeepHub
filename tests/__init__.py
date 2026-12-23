"""測試一律不碰這台電腦真的 Yeep Hub 資料（%LOCALAPPDATA%\\YeepHub）：先把資料夾指到暫存，跑完刪掉。"""
import atexit
import json
import os
import tempfile
import time
import unittest

_DATA = tempfile.mkdtemp(prefix="yeephub-testdata-")
os.environ["YEEPHUB_DATA"] = _DATA
os.environ["YEEPHUB_TEST_START"] = os.environ.get("YEEPHUB_TEST_RUN_START") or str(time.time())                  # 這一輪測試幾點開始（清理測試只算這一輪留下的，v0.9.1）
os.environ["YEEPHUB_TEST_NO_NETWORK"] = "1"
os.environ["YEEP_NO_GH_TOKEN"] = "1"                               # 測試不借用 GitHub 登入（v0.9.0）
os.environ["YEEPHUB_STATUS_DIR"] = os.path.join(_DATA, "status")     # 即時數據也不碰真的（v0.7.0）
os.environ["YEEPHUB_AUTOSTART_DIR"] = os.path.join(_DATA, "autostart")   # 不碰真的開機設定（v0.11.0）
os.environ["YEEP_CLAUDE_CONFIG"] = os.path.join(_DATA, "claude", "claude_desktop_config.json")  # 不碰真的 Claude Desktop 設定（v0.10.0）
os.environ["YEEP_MSG_DIR"] = os.path.join(_DATA, "inbox")              # 軟體之間的訊息不碰真的收件匣（v0.17.0）
os.environ["YEEP_PEER_LTA_INFO"] = os.path.join(_DATA, "peer", "lta_ai_bridge.json")   # 不連真的 LowTempAnalysis（v0.17.0）
os.environ["YEEP_PEER_MT_INFO"] = os.path.join(_DATA, "peer", "mt_ai_link.json")       # 不連真的 Magic Tool（v0.24.0）

os.environ.pop("YEEP_RECEIVE_BY", None)                              # 收更新的紀錄：測試一律當成「資料夾」

from yeephub import fsutil  # noqa: E402  (要在設好資料夾之後才 import)

atexit.register(fsutil.rmtree, _DATA)


# 每個測試花多久（v0.47.0）：使用者電腦收更新比雲端慢五倍，要看得到慢在哪。
# tools/run_tests.py 跑時寫進它給的檔；直接跑全部（unittest discover）時最後印最花時間的 8 項。
_TIMES = {}
_real_run = unittest.TestCase.run


def _timed_run(self, result=None):
    t0 = time.perf_counter()
    try:
        return _real_run(self, result)
    finally:
        _TIMES[self.id().replace("tests.", "", 1)] = time.perf_counter() - t0


def _report_times():
    out = os.environ.get("YEEPHUB_TEST_TIMES")
    try:
        if out:
            with open(out, "w", encoding="utf-8") as f:
                json.dump({k: round(v, 2) for k, v in _TIMES.items() if v >= 0.5}, f)
        elif len(_TIMES) > 300:
            top = sorted(_TIMES.items(), key=lambda kv: -kv[1])[:8]
            print("最花時間的：" + "、".join(f"{k.split('.', 1)[-1]} {v:.0f} 秒" for k, v in top), flush=True)
    except (OSError, ValueError):
        pass


unittest.TestCase.run = _timed_run
atexit.register(_report_times)


# 收更新紀錄（yeep-core receivemark）只能讀寫暫存資料夾裡的（v0.23.1）：示範資料的開發資料夾是使用者電腦上真的 D:\\…，
# 讀到真的紀錄，測試結果就跟著那台電腦最近收了什麼變（v0.23.0 在使用者電腦 5 個沒過）。在雲端那些資料夾不存在、測試會過，
# 所以這裡直接擋：碰到暫存以外的就失敗，在雲端也抓得到。
from yeephub.yeep_core import receivemark as _RM  # noqa: E402
from yeephub.yeep_core import testguard as _TG  # noqa: E402  （v0.38.0：防護本身搬到 yeep-core 1.13.0，各軟體共用）

_TG.guard_receivemark(_RM, hint="打開 hub.marks 之前先用 tests.helpers.isolate_marks")


# 收更新程式認不認得 YEEP_RECEIVE_CONFIRMED（owner.honors_confirm）也一樣（v0.28.0）：暫存以外的開發資料夾一律當「不認得」，
# 和雲端（那些資料夾不存在）一樣；不然使用者電腦上的 Tallomi／LowTempAnalysis 一更新，測試結果就跟著變。
from yeephub import owner as _owner  # noqa: E402

_TG.guard(_owner, "honors_confirm", mode="quiet", default=False)
