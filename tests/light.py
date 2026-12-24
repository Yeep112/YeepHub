"""收更新時在使用者電腦上跑的「輕量測試」（v0.52.0，使用者 2026-12-24）。

使用者電腦上全部測試要 39 分鐘（2342 秒），雲端 Windows 約 7～9 分鐘：開視窗的測試在那台電腦特別慢，光排版自我測試就 986 秒（v0.51.0 已經改成只測這台螢幕的縮放）。
同一個 commit 在雲端的 Windows、Windows Python 3.9、Mac、Linux 都要全部通過，收更新才會走到這一步，所以這裡只留「跟這台電腦有關」的：
- 不開視窗的測試全部跑（安裝、還原、簽章、收更新、git、路徑、程式是不是開著…）；
- 開視窗的只跑 KEEP：主視窗開得起來、卡片的按鈕、排版自我測試的縮小版。
雲端永遠跑全部（GITHUB_ACTIONS），平常自己在資料夾跑也是全部。

什麼時候是輕量：環境變數 YEEPHUB_TEST_LIGHT=1（tools/receive.py 設的），或這個資料夾正在收更新
（`.git/yeep-receive.json` 寫著 running：v0.50.0 以前的收更新程式還不會設環境變數，收這一版時跑的是舊的那支）。=0 一律全部跑。
"""
import inspect
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# 開視窗、但在使用者電腦上還是要跑的：模組名，或「模組.類別.測試」
KEEP = ("test_cards_open", "test_gui.GuiTest.test_layout_selftest")
OPENS_WINDOW = re.compile(r"\btk\.Tk\(|\bHubWindow\(|\bgui\.main\(")


def is_light(env=os.environ, root=ROOT):
    want = env.get("YEEPHUB_TEST_LIGHT")
    if want is not None:
        return want == "1"
    if env.get("GITHUB_ACTIONS") or env.get("CI"):
        return False
    from yeephub.yeep_core import receivemark
    return bool(receivemark.busy(str(root)))


LIGHT = is_light()
_SRC = {}


def opens_window(cls):
    """這個測試類別會不會開視窗：看它（和它在 tests 裡的上層類別）的程式有沒有建主視窗。"""
    if cls not in _SRC:
        hit = False
        for c in cls.__mro__:
            if not c.__module__.startswith("tests"):
                continue
            try:
                hit = hit or bool(OPENS_WINDOW.search(inspect.getsource(c)))
            except (OSError, TypeError):
                pass
        _SRC[cls] = hit
    return _SRC[cls]


def keep(test):
    name = test.id().replace("tests.", "", 1)
    if any(name == k or name.startswith(k + ".") for k in KEEP):
        return True
    return not opens_window(type(test))
