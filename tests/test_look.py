"""外觀（v0.50.0）：圓角按鈕、自己畫的圖示、中文換行、啟動磚、卡片上按鈕的位置。"""
import os
import sys
import time
import tkinter as tk
import unittest
from unittest import mock

from yeephub import looks, paint
from yeephub.gui_base import THEMES


class PaintTest(unittest.TestCase):
    """不用開視窗的部分。"""

    @staticmethod
    def measure(s):
        return sum(20 if ord(c) > 0x2E80 else 10 for c in s)

    def test_break_text_chinese(self):
        text = "Claude 準備好、等你收的版本都在這裡。可以「只收這個」，或勾好按「開始」照順序一個一個收。"
        out = paint.break_text(self.measure, text, 300)
        lines = out.split("\n")
        self.assertGreater(len(lines), 2)
        self.assertTrue(lines[0].startswith("Claude 準備好"))           # 以前 Claude 自己一行
        for ln in lines:
            self.assertLessEqual(self.measure(ln), 300)
            self.assertNotIn(ln[0], "，。、」）：；")                     # 標點不放行首
            self.assertNotIn(ln[-1], "「（")                             # 左括號不放行尾
        self.assertEqual(out.replace("\n", "").replace(" ", ""), text.replace(" ", ""))   # 一個字都不能少

    def test_break_text_keeps_words_and_splits_paths(self):
        out = paint.break_text(self.measure, "用 LowTempAnalysis 打開 Magic Tool", 180)
        self.assertIn("LowTempAnalysis", out)                             # 英文單字不拆開
        path = "D:\\very\\long_folder_name\\another_folder\\LowTempAnalysis"
        out = paint.break_text(self.measure, path, 200)
        self.assertEqual(out.replace("\n", ""), path)
        self.assertTrue(all(self.measure(x) <= 200 for x in out.split("\n")))
        self.assertEqual(paint.break_text(self.measure, "短", 200), "短")
        self.assertEqual(paint.break_text(self.measure, "第一行\n第二行", 200), "第一行\n第二行")
        self.assertEqual(paint.break_text(self.measure, "一個字也放不下", 5).replace("\n", ""), "一個字也放不下")   # 不會無限迴圈

    def test_common_words_are_not_split(self):
        """v0.73.0：以前會斷成「照片和影」「片存到自己的…」。"""
        self.assertEqual(paint._pieces("照片和影片存到手機"), ["照片", "和", "影片", "存", "到", "手機"])
        self.assertIn("3 小時", paint._pieces("用了 3 小時又 20 分鐘"))
        text = "把照片和影片存到自己的手機或電腦裡，之後在平板上也看得到"
        for width in range(60, 400, 10):
            rows = paint.break_text(self.measure, text, width).split("\n")
            self.assertEqual("".join(rows), text)
            if width >= 80:
                for a, b in zip(rows, rows[1:]):
                    self.assertNotIn(a[-1] + b[0], ("影片", "照片", "手機", "電腦", "自己"), (width, rows))

    def test_two_lines_break_at_a_good_place(self):
        """兩行的說明：斷在標點後面、兩行差不多長；一行、三行以上照舊。"""
        text = "記帳、看預算：電腦和手機一起用，帳本只在你自己手上"
        w = self.measure(text) * 0.9
        self.assertEqual(paint.balance(self.measure, text, w).split("\n"), ["記帳、看預算：電腦和手機一起用，", "帳本只在你自己手上"])
        self.assertEqual(paint.balance(self.measure, text, self.measure(text)), text)
        narrow = self.measure(text) / 4
        self.assertEqual(paint.balance(self.measure, text, narrow), paint.break_text(self.measure, text, narrow))
        for width in range(100, 600, 7):
            rows = paint.balance(self.measure, "Collect notebooks and open them 快速打開量測筆記本", width).split("\n")
            self.assertTrue(max(map(self.measure, rows)) <= width or len(rows) > 2, (width, rows))

    def test_clip_lines(self):
        class Font:
            measure = staticmethod(self.measure)
        long = "很長的說明" * 12
        got = looks.clip_lines(Font, long, 200, 2)
        self.assertEqual(len(got), 2)
        self.assertTrue(got[1].endswith("…"))
        self.assertTrue(all(self.measure(x) <= 200 for x in got))
        self.assertEqual(looks.clip_lines(Font, "短", 200, 2), ["短"])
        self.assertIn("two three", looks.clip_lines(Font, "one two three four five", self.measure("two three f") + 1, 2)[1] + " " + "two three")
        one_by_one = lambda s, w: next((s[:n] + "…" for n in range(len(s) - 1, 0, -1) if self.measure(s[:n] + "…") <= w), "")
        for w in range(5, 420, 9):                                    # 對半找和一個字一個字刪的結果一樣
            self.assertEqual(looks.clip_text(Font, long, w), one_by_one(long, w), w)

    def test_a_tick_never_starts_a_line(self):
        """「LowTempAnalysis v0.9.0 ✓」的勾不要自己跑到下一行最前面（v0.87.0，Windows 的截圖上看到的）。"""
        text = "Notebook v0.9.0 ✓、Inspectr v0.9.0 ✓、LowTempAnalysis v0.9.0 ✓、Magpie v0.9.0 ✗"
        for width in range(12, 60):
            for line in paint.break_text(len, text, width).split("\n"):
                self.assertNotIn(line[:1], "✓✗", (width, line))

    def test_break_text_facts_and_units(self):
        """v0.70.0：一項一項的事實整項換行、不留落單的「·」；數字和單位不拆開；最後一行不會只剩一個字。"""
        text = "下載約 1.9 MB　·　裝好約 8.6 MB　·　時間：約 1～7 秒"
        self.assertEqual(paint.break_text(self.measure, text, 300).split("\n"), ["下載約 1.9 MB", "裝好約 8.6 MB", "時間：約 1～7 秒"])
        self.assertEqual(paint.break_text(self.measure, text, 420).split("\n"), ["下載約 1.9 MB　·　裝好約 8.6 MB", "時間：約 1～7 秒"])
        for width in range(200, 420, 10):
            for ln in paint.break_text(self.measure, "用了 3 小時又 20 分鐘，下載 18.5 MB（約 5～11 分鐘）", width).split("\n"):
                self.assertFalse(ln.endswith("約"), (width, ln))
                for whole in ("3 小時", "20 分鐘", "18.5 MB", "5～11 分鐘"):
                    self.assertFalse(any(ln.endswith(whole[:n]) for n in range(1, len(whole)) if whole[n - 1] in "0123456789～"
                                         and not ln.endswith(whole)), (width, ln))
        out = paint.break_text(self.measure, "把看到的照片存到自己的手機或電腦裡", 320).split("\n")
        self.assertEqual("".join(out), "把看到的照片存到自己的手機或電腦裡")
        self.assertGreater(len(out[-1]), 1)
        self.assertEqual(paint.break_text(self.measure, "　v1.2.3 前面的空白留著，後面換行", 200).split("\n")[0][0], "　")

    def test_text_on_app_colors_is_readable(self):
        from yeephub import config
        for app in config.load()["apps"]:
            for theme, t in THEMES.items():
                from yeephub.gui_base import DockTile
                fill, ink = paint.on_color(DockTile.tone_color(t, app))
                self.assertGreaterEqual(paint.contrast(fill, ink), 4.5, (app["id"], theme))
        for c in ("#ffd400", "#f59e0b", "#ffffff", "#000000", "#808080"):
            fill, ink = paint.on_color(c)
            self.assertGreaterEqual(paint.contrast(fill, ink), 4.5, c)

    def test_every_glyph_has_an_icon(self):
        for ch, name in paint.GLYPHS.items():
            mask = paint.icon_mask(name, 16)
            self.assertEqual((len(mask), len(mask[0])), (16, 16))
            self.assertGreater(sum(map(sum, mask)), 6, ch)              # 真的有畫東西
        self.assertEqual(paint.split_glyph("⟳ 檢查更新"), ("refresh", "檢查更新"))
        self.assertEqual(paint.split_glyph("⋯"), ("more", ""))
        self.assertEqual(paint.split_glyph("＋4 個"), (None, "＋4 個"))   # 黏著字的不是圖示


@unittest.skipUnless(sys.platform.startswith("win") or sys.platform == "darwin" or os.environ.get("DISPLAY"), "沒有螢幕")
class LookTest(unittest.TestCase):
    def setUp(self):
        from yeephub import demo, gui
        self.gui = gui
        self.hub, self.dir = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.tk.call("tk", "scaling", 96 / 72)      # 前面的測試可能設過 150%，Linux 的 Tk 會沿用到後面的視窗
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        from yeephub import demo
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.dir)

    def test_button_keeps_text_and_audit_still_sees_it(self):
        g = self.gui
        b = g.Btn(self.root, self.win, "⟳ 檢查更新", command=lambda: None)
        self.assertEqual(b.cget("text"), "⟳ 檢查更新")                  # 畫成圖示，字還在
        self.assertEqual(b["text"], "⟳ 檢查更新")
        self.assertNotIn("⟳", str(tk.Label.cget(b, "text")))
        self.assertEqual(b.cget("image"), "")                           # 排版檢查才會照樣量按鈕有沒有被切掉
        from yeephub.yeep_core import layoutcheck
        b.place(x=0, y=0, width=20, height=40)
        self.root.update()
        problems, _ = layoutcheck.audit(self.root, "")
        self.assertTrue(any("檢查更新" in p for p in problems))
        b.destroy()

    def test_press_then_slide_off_does_nothing(self):
        got = []
        b = self.gui.Btn(self.root, self.win, "刪除", command=lambda: got.append(1))
        b.place(x=0, y=0)
        self.root.update()
        ev = lambda x, y: type("E", (), {"x": x, "y": y})()             # noqa: E731
        b._press()
        b._release(ev(9999, 5))
        self.assertEqual(got, [])                                       # 按住移開再放：不算
        b._press()
        b._release(ev(3, 3))
        self.assertEqual(got, [1])
        b.destroy()

    def test_open_is_the_solid_button_near_the_top(self):
        for card in self.win.cards.values():
            if card.open_btn is None or not card.v["is_installed"]:
                continue
            self.assertEqual(card.open_btn.kind, "primary", card.app["id"])
            solid = [w for w in self.gui._descendants(card) if isinstance(w, self.gui.Btn) and w.kind in ("primary", "owner")]
            self.assertEqual(solid, [card.open_btn], card.app["id"])

    def test_buttons_line_up_across_a_row(self):
        """同一列卡片的「開啟」在同一條線上（說明固定兩行高、標籤用整張卡片寬）。"""
        for _ in range(3):                                                # 排高度的工作排在 30 毫秒後
            time.sleep(0.04)
            self.gui._pump(self.root, 2)
        rows = {}
        for card in self.win.cards.values():
            if card.winfo_ismapped() and card.open_btn is not None:
                rows.setdefault(card.winfo_rooty(), set()).add(card.open_btn.winfo_rooty())
        self.assertTrue(rows)
        for ys in rows.values():
            self.assertLessEqual(max(ys) - min(ys), 3)

    def test_open_is_visible_without_scrolling(self):
        """預設大小的視窗、一打開就看得到第一列的「開啟」（以前要捲到卡片最下面）。"""
        self.root.geometry("1100x760")
        self.gui._pump(self.root, 6)
        first = min((c for c in self.win.cards.values() if c.winfo_ismapped()), key=lambda c: (c.winfo_rooty(), c.winfo_rootx()))
        canvas = self.win.scroll.canvas
        bottom = first.open_btn.winfo_rooty() + first.open_btn.winfo_height()
        w = self.win
        self.assertLessEqual(bottom, canvas.winfo_rooty() + canvas.winfo_height(), {
            "size": self.root.winfo_geometry(), "scale": w.ui_scale(), "cols": w._cols, "header": w.header.winfo_height(),
            "dock": w.dock.winfo_height(), "card": (first.app["id"], first.winfo_rooty(), first.winfo_width()),
            "top": first.top.winfo_height(), "head": first.head.winfo_height(), "tag": first.tag_lbl.winfo_height()})

    def test_tile_click_opens_the_app(self):
        """啟動磚點了就打開；有新版的也一樣（以前是跳到卡片）。"""
        tile = self.win.shelf_tiles["updates"][0]                        # 字寬的電腦這一排可能只放得下一兩個
        with mock.patch.object(self.win, "dock_open") as op, mock.patch.object(self.win, "jump_to") as jump:
            tile.on_click()
        op.assert_called_once()
        jump.assert_not_called()
        self.assertIn("點一下打開", tile.resume_tip)

    def test_palette_lists_apps_first(self):
        self.win.open_palette()
        pal = self.win.palette
        texts = [it["text"] for it in pal.shown]
        self.assertTrue(all(t.startswith("打開 ") for t in texts[:3]), texts)
        self.assertNotIn(f"打開 {self.hub.name}", texts[:5])
        pal.close()

    def test_check_box(self):
        g, got = self.gui, []
        var = tk.BooleanVar(self.root, value=False)
        c = g.Check(self.root, self.win, "選我", var, command=lambda: got.append(var.get()))
        c.invoke()
        c.configure(state="disabled")
        c.invoke()                                                       # 灰掉的按了沒反應
        self.assertEqual((var.get(), got, c.cget("state")), (True, [True], "disabled"))
        c.destroy()
        var.set(False)                                                   # 元件不見之後變數還能改，不會出錯

    def test_dialog_text_fits_and_sits_on_the_window(self):
        self.win.open_settings()
        dlg = self.win.settings_dlg
        self.gui._pump(self.root, 4)
        dlg.fit_rows()
        self.gui._pump(self.root, 2)
        right = dlg.canvas.winfo_rootx() + dlg.canvas.winfo_width()
        for w in self.gui._descendants(dlg.inner):
            if isinstance(w, self.gui.Para) and w.winfo_ismapped():
                self.assertLessEqual(w.winfo_rootx() + w.winfo_reqwidth(), right, w.cget("text"))
        mid = dlg.top.winfo_rootx() + dlg.top.winfo_width() // 2
        self.assertLess(abs(mid - self.root.winfo_rootx() - self.root.winfo_width() // 2), 40)
        dlg.close()

    def test_painter_cache_does_not_grow_forever(self):
        p = paint.Painter(self.root)
        p.MAX = 50
        for i in range(200):
            p.rounded(20 + i, 20, 6, "#123456", "#ffffff")
        self.assertLessEqual(len(p.cache), 51)


if __name__ == "__main__":
    unittest.main()
