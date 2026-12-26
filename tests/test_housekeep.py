"""整理空間（housekeep）：只清 Yeep Hub 自己用完的暫存。

從 test_v060.py 搬來（v0.39.0：測試檔依功能命名，內容沒改）。原本的說明：
v0.6.0：標題列重畫排程、整理空間、改名字和圖示、啟動參數、完整開啟紀錄、專注模式、離線排隊收更新、
設定備份（匯出／匯入）、卡片上看待收那一版的重點。
"""
import json
import os
import time
import unittest
from unittest import mock

from tests.helpers import tempdir, write
from yeephub import demo, housekeep, prefs, procs


try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


OLD = time.time() - 40 * 86400


def _old(path, ts=OLD):
    os.utime(path, (ts, ts))
    return path


def write_ret(path, data):
    write(path, data)
    return path


class HousekeepTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, self.d)
        self.data = self.hub.data_dir

    def test_sweep_cleans_only_leftovers(self):
        dl = os.path.join(self.data, "downloads")
        old_zip = _old(write_ret(os.path.join(dl, "magictool-old.zip"), b"x" * 1000))
        fresh = write_ret(os.path.join(dl, "magictool-now.zip"), b"x" * 10)        # 正在下載的：不能清
        staged_zip = _old(write_ret(os.path.join(dl, "lowtemp-staged.zip"), b"x" * 10))
        self.hub.store.section("staged")["lowtempanalysis"] = {"zip": staged_zip, "version": "9.9.9",
                                                               "at": time.time()}
        stale_zip = _old(write_ret(os.path.join(dl, "magpie-stale.zip"), b"x" * 500))
        self.hub.store.section("staged")["magpie"] = {"zip": stale_zip, "version": "9.9.9", "at": OLD}
        logs = os.path.join(self.data, "logs")
        old_log = _old(write_ret(os.path.join(logs, "magictool.log"), "old"))
        side_log = _old(write_ret(os.path.join(logs, "tallomi-1700000000.log"), "x"), time.time() - 2 * 86400)
        new_log = write_ret(os.path.join(logs, "inspectr.log"), "new")
        hang_log = _old(write_ret(os.path.join(logs, "hang.log"), ""))                # 開了一個多月沒關：正在用的不能清
        rb = os.path.join(self.data, "rollback")
        keep_rb = write_ret(os.path.join(rb, "magictool", "rollback.json"), "{}")
        _old(write_ret(os.path.join(rb, "gone-app", "rollback.json"), "{}"))
        media_dir = os.path.join(self.data, "media")
        used = write_ret(os.path.join(media_dir, "header-1.png"), b"p")
        self.hub.ui_set("header_pic", used)
        _old(write_ret(os.path.join(media_dir, "header-0.png"), b"p" * 300))
        half = _old(write_ret(os.path.join(self.hub.folder(self.hub.app("magictool")), "x.py" + housekeep.NEW_SUFFIX),
                              "half"))
        with tempdir() as tmp:
            stray = os.path.join(tmp, "yeephub-demo-old")
            os.makedirs(stray)
            _old(stray)
            other = os.path.join(tmp, "someone-else")
            os.makedirs(other)
            _old(other)
            res = self.hub.housekeep(temp_root=tmp)
            self.assertFalse(os.path.exists(stray))
            self.assertTrue(os.path.exists(other))           # 別人的暫存不碰
        for p in (old_zip, stale_zip, old_log, side_log, half):
            self.assertFalse(os.path.exists(p), p)
        for p in (fresh, staged_zip, new_log, hang_log, keep_rb, used):
            self.assertTrue(os.path.exists(p), p)
        self.assertFalse(os.path.exists(os.path.join(rb, "gone-app")))
        self.assertNotIn("magpie", self.hub.store.section("staged"))
        self.assertIn("lowtempanalysis", self.hub.store.section("staged"))
        self.assertGreaterEqual(res["files"], 8)
        self.assertGreater(res["bytes"], 1500)
        text = housekeep.describe(res, lambda b: f"{b} B")
        self.assertIn("下載暫存", text)
        self.assertFalse(self.hub.housekeep_due())           # 剛清過：一天內打開不再清
        self.assertTrue(self.hub.housekeep_due(now=time.time() + 2 * 86400))
        os.remove(fresh)                                      # 自己建的也收掉

    def test_half_saved_settings_and_set_aside_pictures(self):
        """v0.86.0：存到一半的設定檔清掉、備份留著；先收著的設定用到的圖片不能當成沒人用。"""
        gone = [_old(write_ret(os.path.join(self.data, n), "x")) for n in ("state.json.123-4.tmp", "state.broken.json")]
        stay = [write_ret(os.path.join(self.data, "state.json.123-5.tmp"), "x"), _old(write_ret(os.path.join(self.data, "state.bak.json"), "{}"))]
        pic = _old(write_ret(os.path.join(self.data, "media", "card-daybook.png"), b"x"))
        lost = _old(write_ret(os.path.join(self.data, "media", "card-old.png"), b"x"))
        self.hub.store.data["ui_aside"] = {"version": "0.1", "ui": {"card_pics": {"daybook": pic}}}
        housekeep.sweep(self.hub, temp_root=self.d)
        for p in gone + [lost]:
            self.assertFalse(os.path.exists(p), p)
        for p in stay + [pic, self.hub.store.path]:
            self.assertTrue(os.path.exists(p), p)

    def test_nothing_to_clean(self):
        with tempdir() as tmp:
            res = self.hub.housekeep(temp_root=tmp)
        self.assertEqual(res["files"], 0)
        self.assertIn("很乾淨", housekeep.describe(res, str))


if __name__ == "__main__":
    unittest.main()
