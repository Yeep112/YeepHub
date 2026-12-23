"""雙擊打開 Yeep Hub（Windows 用 pythonw，不會跳黑色視窗）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from yeephub import bundled  # noqa: E402

bundled.use()                      # 免安裝版：打開的軟體也找得到帶著的 Python

from yeephub import gui  # noqa: E402

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(gui.selftest_main(sys.argv[sys.argv.index("--selftest") + 1:]))
    sys.exit(gui.main(sys.argv[1:]))
