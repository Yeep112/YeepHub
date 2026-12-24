"""指令面板（Ctrl+K）：找更新說明、動態、樣品編號，最近用過和「？」。

從 test_v0160、test_v0250、test_v0300 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import shutil
import unittest
from unittest import mock

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class NotesTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_palette_finds_notes_and_activity(self):
        win = self.win
        self.hub.log_event("receive", "magictool", "收更新 v9.9.9：已發佈（測試用的字）")
        pal = self.gui.Palette(win)
        try:
            hits = pal.matches("測試用的字")
            self.assertTrue(any(h.get("hint") == "動態" for h in hits))
            notes = [it for it in win.palette_deep_items() if it["hint"] == "更新說明"]
            self.assertTrue(notes)
            word = notes[0]["text"].split("：", 1)[1][:4]
            self.assertTrue(any(h["hint"] == "更新說明" for h in pal.matches(word)))
            self.assertEqual(pal.matches("x"), [h for h in pal.matches("x") if h.get("hint") not in ("動態", "更新說明")])
        finally:
            pal.close()


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class SampleTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1280x800")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)
        self.sync = None

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)
        if self.sync:
            shutil.rmtree(self.sync, ignore_errors=True)

    def test_palette_sample(self):
        items = self.win.palette_sample_items("P038")
        names = [it["text"] for it in items]
        self.assertTrue(any("Magic Tool" in n and "P038" in n for n in names))
        self.assertTrue(any("LowTempAnalysis" in n for n in names))
        self.assertTrue(any("Daybook" in n and "日誌" in n for n in names))          # v0.43.0
        self.assertEqual(self.win.palette_sample_items("檢查更新"), [])
        self.assertEqual(self.win.palette_sample_items("F5"), [])
        with mock.patch.object(self.win, "handoff") as h:
            next(it for it in items if "Magic Tool" in it["text"])["run"]()
            h.assert_called_once_with(None, "magictool", {"sample": "P038"})
        pal = self.gui.Palette(self.win)
        try:
            shown = pal.matches("901")
            self.assertTrue(any(it["text"].startswith("樣品 901") for it in shown))
        finally:
            pal.close()


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class RecentTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_palette_recent_and_help(self):
        win = self.win
        pal = self.gui.Palette(win)
        acts = pal.matches("?")
        self.assertTrue(acts)
        self.assertFalse(any(it["text"].startswith("打開 ") for it in acts))
        self.assertEqual(pal.matches("？"), acts)
        k = next(i for i, it in enumerate(pal.shown) if it["text"] == "體檢") if any(
            it["text"] == "體檢" for it in pal.shown) else None
        pal.shown = [it for it in pal.items if it["text"] == "體檢"]
        ran = []
        pal.shown[0] = dict(pal.shown[0], run=lambda: ran.append(1))
        pal.run(0)
        self.gui._pump(self.root, 3)
        self.assertEqual(self.hub.ui_get("palette_recent"), ["體檢"])
        pal2 = self.gui.Palette(win)
        self.assertEqual(pal2.matches("")[0]["text"], "體檢")          # 最近用過的排最前面
        pal2.close()
        del k


if __name__ == "__main__":
    unittest.main()
