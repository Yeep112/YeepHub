"""最後跑：測試留下的暫存資料夾都要刪掉（固定規則：測試完一定刪掉暫存資料）。

只算這一輪測試留下的（v0.9.1：使用者電腦的暫存裡有以前中斷的測試留下的資料夾，之後每次收更新都被它擋下來）；
以前留下、超過一小時沒動的，這裡順便刪掉。
"""
import glob
import os
import tempfile
import time
import unittest

from yeephub import fsutil

OLD_S = 3600


class CleanupTest(unittest.TestCase):
    def test_no_leftovers(self):
        mine = os.environ.get("YEEPHUB_DATA", "")
        start = float(os.environ.get("YEEPHUB_TEST_START") or time.time())
        left = []
        for pat in ("yeephub-test-*", "yeephub-demo-*", "yeephub-testdata-*"):
            for p in glob.glob(os.path.join(tempfile.gettempdir(), pat)):
                if os.path.abspath(p) == os.path.abspath(mine):
                    continue
                try:
                    mtime = os.path.getmtime(p)
                except OSError:
                    continue
                if mtime < start - 5:
                    if time.time() - mtime > OLD_S:
                        fsutil.rmtree(p)                 # 以前的測試留下的：順便清掉
                    continue
                left.append(p)
        self.assertEqual(left, [], "測試留下了暫存資料夾")
        # 測試用的資料夾裡也不能留下載的暫存檔
        if mine and os.path.isdir(os.path.join(mine, "downloads")):
            self.assertEqual(os.listdir(os.path.join(mine, "downloads")), [])


if __name__ == "__main__":
    unittest.main()
