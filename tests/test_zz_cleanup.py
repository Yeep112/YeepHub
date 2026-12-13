"""最後跑：測試留下的暫存資料夾都要刪掉（固定規則：測試完一定刪掉暫存資料）。"""
import glob
import os
import tempfile
import unittest


class CleanupTest(unittest.TestCase):
    def test_no_leftovers(self):
        mine = os.environ.get("YEEPHUB_DATA", "")
        left = [p for pat in ("yeephub-test-*", "yeephub-demo-*", "yeephub-testdata-*")
                for p in glob.glob(os.path.join(tempfile.gettempdir(), pat)) if os.path.abspath(p) != os.path.abspath(mine)]
        self.assertEqual(left, [], "測試留下了暫存資料夾")
        # 測試用的資料夾裡也不能留下載的暫存檔
        if mine and os.path.isdir(os.path.join(mine, "downloads")):
            self.assertEqual(os.listdir(os.path.join(mine, "downloads")), [])


if __name__ == "__main__":
    unittest.main()
