"""「換封面」（v0.71.0）：十種圖樣配自己選的顏色，每個軟體都能換；只存在這台電腦，隨時換得回來。"""
import json
import os
import unittest

from tests.helpers import tempdir, until, write
from yeephub import covers, demo, prefs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class PickTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False, home="wall")
        self.addCleanup(demo.cleanup, self.d)

    def test_saved_and_put_back(self):
        h = self.hub
        first = covers.cover_for(h.app("magictool")).key
        self.assertTrue(h.set_cover("magictool", "rays", "#D84A80"))
        self.assertEqual(h.app("magictool")["cover_pick"], ("rays", "#d84a80"))
        mine = covers.cover_for(h.app("magictool")).key
        self.assertNotEqual(mine, first)
        self.assertEqual(covers.cover_for(next(a for a in h.apps() if a["id"] == "magictool")).key, mine)
        self.assertNotIn("cover_pick", h.app("magpie"))
        self.assertTrue(h.set_cover("magictool"))
        self.assertEqual(covers.cover_for(h.app("magictool")).key, first)

    def test_nonsense_is_ignored(self):
        for bad in (("no-such", "#112233"), ("rays", "red"), ("rays", "#12"), ("../x", "#112233"), (None, "#112233"), ("rays", None)):
            self.assertFalse(covers.good_pick(bad), bad)
        self.assertFalse(self.hub.set_cover("magictool", "rays", "url(x)"))
        self.assertFalse(self.hub.ui_get("cover_picks"))
        first = covers.cover_for(self.hub.app("magpie")).key
        self.hub.ui_set("cover_picks", {"magpie": ["../../etc", "#112233"], "daybook": "rays"})          # 別台電腦來的設定檔寫壞了
        self.assertEqual(covers.cover_for(self.hub.app("magpie")).key, first)
        self.assertNotIn("cover_pick", self.hub.app("daybook"))

    def test_goes_along_with_the_settings_backup(self):
        self.hub.set_cover("magpie", "quilt", "#14a098")
        out, _skipped = prefs.build(self.hub)
        other, d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d)
        with tempdir() as folder:
            p = os.path.join(folder, "s.json")
            write(p, json.dumps(out, ensure_ascii=False))
            prefs.import_(other, p)
        self.assertEqual(other.app("magpie")["cover_pick"], ("quilt", "#14a098"))

    def test_every_pattern_has_a_name_and_every_colour_is_readable(self):
        if not HAVE_TK:
            self.skipTest("沒有 Tk")
        from yeephub.gui_coverpick import COVER_COLORS, PATTERN_NAMES
        self.assertEqual(set(PATTERN_NAMES), set(covers.PATTERNS))
        for color, _name in COVER_COLORS:
            for pattern in covers.PATTERNS:
                strip = covers.cover_for({"id": "x", "cover_pick": (pattern, color)}).strip
                self.assertGreaterEqual(covers.contrast(strip, covers.ink(strip)), 3.4, (pattern, color))


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class CoverDialogTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui, wallcheck
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True, home="wall")
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        wallcheck.sized(self.root, self.win, 1100, 760, at="+0+0")

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def pump(self, n=4):
        self.gui._pump(self.root, n)

    def menu(self, aid):
        return dict(i for i in self.win.wall_menu_items(aid) if i)

    def test_choose_try_and_use(self):
        w = self.win
        w.show_detail("magictool")
        self.pump()
        self.assertTrue(until(self.root, lambda: w.wall._todo() is None))
        before = {a: t.img for a, t in w.wall.tiles.items()}
        art = w.cards["magictool"].art.photo
        dlg = self.menu("magictool")["換封面…"]()
        self.pump()
        self.assertIs(w.cover_dlg, dlg)
        self.assertIsNone(dlg.pattern)                                                       # 一開始是原本的
        shown = dlg.photo
        dlg.pick_color("#d84a80")                                                            # 先點顏色：換成照它挑好的圖樣
        self.assertEqual(dlg.pattern, covers.pattern_of({"id": "magictool"}))
        self.assertIsNot(dlg.photo, shown)
        dlg.pick_pattern("orbit")
        self.pump()
        self.assertEqual(self.hub.ui_get("cover_picks") or {}, {})                           # 還沒按「用這張」：首頁不動
        self.assertIs(w.wall.tiles["magictool"].img, before["magictool"])
        dlg.use_btn.invoke()
        self.pump(6)
        self.assertIsNone(w.cover_dlg)
        self.assertEqual(self.hub.app("magictool")["cover_pick"], ("orbit", "#d84a80"))
        self.assertTrue(until(self.root, lambda: w.wall.tiles["magictool"].img is not before["magictool"], 5))
        self.assertEqual([a for a, t in w.wall.tiles.items() if t.img is not before[a]], ["magictool"])     # 其他的不重畫
        self.assertTrue(until(self.root, lambda: w.cards["magictool"].art.photo is not art, 5))              # 打開著的詳細也換了
        self.menu("magictool")["用回原本的封面"]()
        self.pump(6)
        self.assertNotIn("cover_pick", self.hub.app("magictool"))
        self.assertNotIn("用回原本的封面", self.menu("magictool"))

    def test_no_row_is_left_with_one(self):
        """v0.76.0：Windows 上十三個顏色排成 12＋1，最後一個自己一排。要換行就每排差不多多。"""
        fl = self.gui.Flow(self.root, "#ffffff", hgap=8, vgap=8, share=True)
        fl.place(x=0, y=0, width=10)
        for _ in range(13):
            fl.add(tk.Frame(fl, width=26, height=26))
        self.pump()
        for width, rows in ((26 * 13 + 8 * 12, [13]), (26 * 12 + 8 * 11, [7, 6]), (26 * 6 + 8 * 5, [5, 5, 3]), (20, [1] * 13)):
            fl.place(width=width)
            self.pump()
            tops = [int(w.place_info()["y"]) for w in fl.items]
            self.assertEqual([tops.count(y) for y in sorted(set(tops))], rows, width)
        fl.destroy()

    def test_small_picture_beside_the_name_changes_too(self):
        w = self.win
        row = next(p for r, p in zip(w.side_rows()[2], w.side.parts["rows"]) if r.get("aid") == "notebook")
        old = str(row["badge"].cget("image"))
        self.hub.set_cover("notebook", "dots", "#2f9e5b")
        w.cover_changed("notebook")
        self.pump()
        self.assertNotEqual(str(row["badge"].cget("image")), old)

    def test_replaces_your_own_picture(self):
        w = self.win
        self.assertIsNone(w.set_card_picture("magpie", demo.demo_gif(os.path.join(self.d, "pics", "x.gif"))))
        w.wall_sync()
        self.assertIsNotNone(w.wall.looks["magpie"]["picture"])
        dlg = w.open_cover("magpie")
        dlg.pick_pattern("peaks")
        dlg.use()
        self.pump()
        self.assertIsNone(w.wall.looks["magpie"]["picture"])
        w.reset_cover("magpie")
        self.assertNotIn("cover_pick", self.hub.app("magpie"))

    def test_keyboard_and_nothing_cut_off(self):
        from yeephub import wallcheck
        from yeephub.yeep_core import layoutcheck
        dlg = self.win.open_cover("daybook")
        self.pump()
        cell = dlg.tiles["cubes"]
        cell.focus_force()
        self.pump(2)
        cell.event_generate("<space>")
        self.pump(2)
        self.assertEqual(dlg.pattern, "cubes")
        for size in ("600x660", "420x400", "900x760"):
            dlg.top.geometry(size)
            self.pump(6)
            if wallcheck.has_chinese(self.win):
                self.assertEqual(layoutcheck.audit(dlg.top, size)[0], [])

    def test_only_offered_where_covers_are_shown(self):
        w = self.win
        w.show_detail("magpie")
        self.pump()
        names = [t for t, _f in w.cards["magpie"].all_more_items()]
        self.assertIn("換封面…", names)
        self.assertNotIn("換卡片圖片…（PNG、GIF）", names)
        w.set_view_mode("normal")
        self.pump()
        names = [t for t, _f in w.cards["magpie"].all_more_items()]
        self.assertIn("換卡片圖片…（PNG、GIF）", names)
        self.assertNotIn("換封面…", names)


if __name__ == "__main__":
    unittest.main()
