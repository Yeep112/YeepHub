"""測試一律不碰這台電腦真的 Yeep Hub 資料（%LOCALAPPDATA%\\YeepHub）：先把資料夾指到暫存，跑完刪掉。"""
import atexit
import os
import sys
import tempfile
import time
import unittest

_DATA = tempfile.mkdtemp(prefix="yeephub-testdata-")
os.environ["YEEPHUB_DATA"] = _DATA
os.environ["YEEPHUB_TEST_START"] = str(time.time())                  # 這一輪測試幾點開始（清理測試只算這一輪留下的，v0.9.1）
os.environ["YEEPHUB_TEST_NO_NETWORK"] = "1"
os.environ["YEEPHUB_NO_RUNNER_CHECK"] = "1"                         # 雲端、使用者電腦上可能真的有 runner 在跑（v0.57.0）
os.environ["YEEP_NO_GH_TOKEN"] = "1"                               # 測試不借用 GitHub 登入（v0.9.0）
os.environ["YEEPHUB_STATUS_DIR"] = os.path.join(_DATA, "status")     # 即時數據也不碰真的（v0.7.0）
os.environ["YEEPHUB_AUTOSTART_DIR"] = os.path.join(_DATA, "autostart")   # 不碰真的開機設定（v0.11.0）
os.environ["YEEP_CLAUDE_CONFIG"] = os.path.join(_DATA, "claude", "claude_desktop_config.json")  # 不碰真的 Claude Desktop 設定（v0.10.0）
os.environ["YEEP_MSG_DIR"] = os.path.join(_DATA, "inbox")              # 軟體之間的訊息不碰真的收件匣（v0.17.0）
os.environ["YEEP_PEER_LTA_INFO"] = os.path.join(_DATA, "peer", "lta_ai_bridge.json")   # 不連真的 LowTempAnalysis（v0.17.0）
os.environ["YEEP_PEER_MT_INFO"] = os.path.join(_DATA, "peer", "mt_ai_link.json")       # 不連真的 Magic Tool（v0.24.0）

os.environ.pop("YEEP_RECEIVE_BY", None)                              # 收更新的紀錄：測試一律當成「資料夾」

from yeephub import covers, fsutil  # noqa: E402  (要在設好資料夾之後才 import)

covers.NIGHT = False                                                 # 封面固定白天的樣子：測試不跟著現在幾點變（v0.74.0；要測晚上的自己設）

atexit.register(fsutil.rmtree, _DATA)


# 每個測試花多久（v0.47.0）：使用者電腦收更新比雲端 Windows 慢五倍，要看得到慢在哪。
# 跑全部測試時最後印最花時間的 8 項；收更新視窗最後幾行會存下來（Yeep Hub 的 get_receive_tail 看得到）。
_TIMES = {}
_real_run = unittest.TestCase.run

from tests import light as _light  # noqa: E402  （v0.52.0：收更新時在使用者電腦上跑輕量測試）
_SKIPPED = []


def _timed_run(self, result=None):
    if _light.LIGHT and result is not None and not _light.keep(self):
        _SKIPPED.append(self.id())
        return result                                                # 整個不跑也不算略過：最後印一行就好
    t0 = time.perf_counter()
    try:
        return _real_run(self, result)
    finally:
        _TIMES[self.id().replace("tests.", "", 1)] = time.perf_counter() - t0


def _slowest(times, n=8):
    top = sorted(times.items(), key=lambda kv: -kv[1])[:n]
    return "最花時間的：" + "、".join(f"{k.split('.')[-1]} {v:.0f} 秒" for k, v in top)


def _report_times():
    if _light.LIGHT and _SKIPPED:
        try:
            print(f"輕量測試：跑了 {len(_TIMES)} 個；另外 {len(_SKIPPED)} 個開視窗的測試雲端已經跑過，這台電腦不重跑"
                  "（要全部跑：設定環境變數 YEEPHUB_TEST_LIGHT=0）", flush=True)
        except (OSError, ValueError):
            pass
    if len(_TIMES) > 100:                                            # 只跑幾個測試時不用印
        try:
            print(_slowest(_TIMES), flush=True)
        except (OSError, ValueError):
            pass


unittest.TestCase.run = _timed_run


# 背景執行緒做記憶體回收時碰到舊的 tkinter 圖片／變數，Python 會印「main thread is not in main loop」（v0.51.0）：
# 它自己就標成「忽略」，不影響結果，但收更新的卡片會把最後一行當進度顯示，看起來像出錯。只略過這一種，其他照印。
def quiet_tk_gc(info, _orig=sys.unraisablehook):
    owner = getattr(info.object, "__qualname__", "")
    if (isinstance(info.exc_value, RuntimeError) and "main thread is not in main loop" in str(info.exc_value)
            and owner in ("Image.__del__", "Variable.__del__")):
        return
    _orig(info)


sys.unraisablehook = quiet_tk_gc

if sys.platform.startswith("win") and not os.environ.get("YEEPHUB_SHOTS") and os.environ.get("YEEPHUB_TEST_HIDDEN") != "0":      # 視窗開在看不見的桌面（v0.49.0）；要截圖的照舊開在畫面上
    from tests import hidden_desktop  # noqa: E402
    print("測試的視窗：" + ("開在看不見的桌面" if hidden_desktop.enter() else "開在畫面上"), flush=True)
atexit.register(_report_times)


# 主視窗拆到一半出錯時整個拿掉（v0.87.0）：留著的話，後面每個測試的圖都會畫到那個壞掉的視窗，
# 一個錯變成一百多個「image doesn't exist」，看不出是哪一個先壞的（v0.86.0 的 Windows 雲端測試就是這樣）。那一個錯照樣算。
def _no_half_windows():
    try:
        import tkinter
    except ImportError:
        return
    real = tkinter.Tk.destroy

    def destroy(self):
        try:
            real(self)
        except tkinter.TclError:
            if tkinter._default_root is self:
                try:
                    self.tk.call("destroy", self._w)
                except tkinter.TclError:
                    pass
                tkinter._default_root = None
            raise
    tkinter.Tk.destroy = destroy


_no_half_windows()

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
