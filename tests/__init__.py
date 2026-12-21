"""測試一律不碰這台電腦真的 Yeep Hub 資料（%LOCALAPPDATA%\\YeepHub）：先把資料夾指到暫存，跑完刪掉。"""
import atexit
import os
import tempfile
import time

_DATA = tempfile.mkdtemp(prefix="yeephub-testdata-")
os.environ["YEEPHUB_DATA"] = _DATA
os.environ["YEEPHUB_TEST_START"] = str(time.time())                  # 這一輪測試幾點開始（清理測試只算這一輪留下的，v0.9.1）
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


# 收更新紀錄（yeep-core receivemark）只能讀寫暫存資料夾裡的（v0.23.1）：示範資料的開發資料夾是使用者電腦上真的 D:\\…，
# 讀到真的紀錄，測試結果就跟著那台電腦最近收了什麼變（v0.23.0 在使用者電腦 5 個沒過）。在雲端那些資料夾不存在、測試會過，
# 所以這裡直接擋：碰到暫存以外的就失敗，在雲端也抓得到。
from yeephub.yeep_core import receivemark as _RM  # noqa: E402

_TMP = os.path.realpath(tempfile.gettempdir())


def _only_temp(fn):
    def guarded(folder):
        real = os.path.realpath(folder)
        try:
            inside = os.path.commonpath([real, _TMP]) == _TMP
        except ValueError:                     # Windows：不同磁碟（D:\\ 對 C:\\）
            inside = False
        if not inside:
            raise AssertionError(f"測試碰到真的收更新紀錄：{folder}（打開 hub.marks 之前先用 tests.helpers.isolate_marks）")
        return fn(folder)
    return guarded


_RM.path = _only_temp(_RM.path)
_RM._hub_mark_path = _only_temp(_RM._hub_mark_path)


# 收更新程式認不認得 YEEP_RECEIVE_CONFIRMED（owner.honors_confirm）也一樣（v0.28.0）：暫存以外的開發資料夾一律當「不認得」，
# 和雲端（那些資料夾不存在）一樣；不然使用者電腦上的 Tallomi／LowTempAnalysis 一更新，測試結果就跟著變。
from yeephub import owner as _owner  # noqa: E402

_real_honors = _owner.honors_confirm


def _honors_only_temp(clone, marker):
    if not clone:
        return False
    try:
        inside = os.path.commonpath([os.path.realpath(clone), _TMP]) == _TMP
    except ValueError:
        inside = False
    return _real_honors(clone, marker) if inside else False


_owner.honors_confirm = _honors_only_temp
