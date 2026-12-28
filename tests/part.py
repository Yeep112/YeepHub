"""雲端把測試分成兩半，在兩台機器上同時跑（v0.91.0）：`python -m tests.part 1/2 -v`。

以前一台從頭跑到尾 15～16 分鐘，收更新最多只等 15 分鐘。分法只看檔名和下面的秒數，同一份檔案每次分的都一樣；
沒列到的（新的測試檔）當成 4 秒。每個檔一定剛好在其中一半（`tests/test_part.py` 會檢查），`test_zz_cleanup` 兩半最後都跑。
同一台機器開兩組反而比較慢（v0.47.0 試過）：是分到兩台，不是在一台上同時跑。"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LAST = "test_zz_cleanup"
# 雲端 Windows 量到的秒數（2026-12-27）；差很多時再改，不用每版改
SECONDS = {"test_wall": 68, "test_smooth": 52, "test_busy_pc": 50, "test_view": 38, "test_gui": 37, "test_leftovers": 32, "test_receive_reason": 28,
           "test_receive_flow": 22, "test_compact": 21, "test_midway": 17, "test_customize": 14, "test_auto_check": 14, "test_receive_status": 14,
           "test_moving": 14, "test_small_windows": 13, "test_ai": 13, "test_openwhy": 13, "test_notes": 12, "test_receive": 12, "test_resize": 12,
           "test_add_app": 12, "test_fridge": 11, "test_settings": 10}
SELFTEST = 135                   # 後半的那台還要跑視窗自我測試


def files():
    return sorted(f[:-3] for f in os.listdir(HERE) if f.startswith("test_") and f.endswith(".py"))


def split(names, parts=2):
    """每次把最花時間的放到目前最少的那一半。"""
    load, out = [0.0] * parts, [[] for _ in range(parts)]
    load[-1] += SELFTEST
    for n in sorted((x for x in names if x != LAST), key=lambda x: (-SECONDS.get(x, 4), x)):
        i = load.index(min(load))
        load[i] += SECONDS.get(n, 4)
        out[i].append(n)
    return [sorted(p) + ([LAST] if LAST in names else []) for p in out]


def main(argv):
    which, total = (int(x) for x in argv[0].split("/"))
    if not 1 <= which <= total:
        raise SystemExit(f"沒有這一份：{argv[0]}")
    mine = split(files(), total)[which - 1]
    print(f"第 {which}／{total} 份：{len(mine)} 個測試檔", flush=True)
    unittest.main(module=None, argv=["tests"] + argv[1:] + ["tests." + n for n in mine])


if __name__ == "__main__":
    main(sys.argv[1:])
