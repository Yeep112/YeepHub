"""首頁的一句話：「有新版」列的重點、這週小結。

從 test_v0100.py 搬來（v0.44.0：測試檔依功能命名，內容沒改）。"""
import time
import unittest

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class HomeLinesTest(unittest.TestCase):
    """只讀這台電腦存的資料。"""

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.hub.online = lambda probe=None: True
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.d)

    def _wait(self, secs=0.4):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def _labels(self, w):
        return "\n".join(x.cget("text") for x in self.gui._descendants(w) if x.winfo_class() == "Label")

    # ---- 「有新版」列的一句話、這週小結 ----
    def test_update_highlight(self):
        self.assertEqual(self.gui.one_line("16:44 追加：推 pending 之前的檢查 tools/prepush.py。後面不要"),
                         "推 pending 之前的檢查 tools/prepush.py")
        self.assertEqual(self.gui.one_line("**粗體**；第二句"), "粗體")
        self.assertTrue(self.gui.one_line("字" * 100).endswith("…"))
        tiles = self.win.shelf_tiles.get("updates") or []
        self.assertTrue(tiles)
        self.assertTrue(any("條說明" in t.note and t.note in t.resume_tip for t in tiles))
        self.hub.ui_set("shelf_highlight", False)
        self.assertEqual(self.win.update_highlight(tiles[0].app), "")

    def test_weekly_lines(self):
        hub = self.hub
        now = time.time()
        hub.log_event("receive", "magictool", "收更新 v0.64.0：已發佈", now=now)
        hub.log_event("receive", "tallomi", "收更新 v1.81.25：沒有發佈（這台電腦上的測試沒過）", now=now)
        hub.log_event("open", "tallomi", "打開", now=now)
        hub.log_event("open", "tallomi", "打開", now=now)
        hub.log_event("update", "magpie", "更新到 v0.5.4", now=now)
        rows = dict(hub.weekly_lines(now=now + 1))
        self.assertIn("Magic Tool v0.64.0 ✓", rows["收更新"])
        self.assertIn("Tallomi v1.81.25 ✗（這台電腦上的測試沒過）", rows["收更新"])
        self.assertIn("Tallomi 2 次", rows["打開"])
        self.assertIn("Magpie", rows["更新"])
        dlg = self.win.open_activity()
        self.assertTrue(dlg.week_rows)
        self.assertEqual(dlg.num.cget("text"), "1")                              # v0.71.0：最上面說這週收好幾個
        self.assertIn("這週收好的", dlg.words.cget("text"))
        self.assertEqual(hub.week_days(now)[-1][1:], (2, 2))                     # 今天：打開 2 次、換 2 個新版（沒發佈的不算）
        self.assertEqual(dlg.week_bars.days, hub.week_days())
        self.assertIsNotNone(dlg.week_bars)
        self.assertIn("Tallomi", self._labels(dlg.top))
        dlg.close()

    def test_many_versions_of_one_app_are_one_item(self):
        """一週收幾十版（使用者就是這樣）：一個軟體寫一項；後來收成了就不提前面沒收成的。"""
        hub, now = self.hub, time.time()
        for i in range(1, 9):
            hub.log_event("receive", "magictool", f"收更新 v0.{100 + i}.0：已發佈", now=now - 100 + i)
        hub.log_event("receive", "daybook", "收更新 v0.45.0：沒有發佈（雲端測試沒有通過）", now=now - 50)
        hub.log_event("receive", "daybook", "收更新 v0.45.1：已發佈", now=now - 40)
        hub.log_event("receive", "inspectr", "收更新 v1.6.3：已發佈", now=now - 30)
        hub.log_event("receive", "inspectr", "收更新 v1.6.4：沒有發佈（雲端還沒跑完）", now=now - 20)
        text = dict(hub.weekly_lines(now=now + 1))["收更新"]
        self.assertIn("Magic Tool 8 版，到 v0.108.0 ✓", text)
        self.assertEqual(text.count("Magic Tool"), 1)
        self.assertIn("Daybook v0.45.1 ✓", text)
        self.assertNotIn("v0.45.0", text)
        self.assertIn("Inspectr v1.6.3 ✓、 Inspectr v1.6.4 ✗（雲端還沒跑完）", text)


if __name__ == "__main__":
    unittest.main()
