"""首頁上面幾列（今天、常用、組合）。依功能命名的測試檔（v0.37.0 起新的測試放這種檔，不再開 test_v0xxx.py）。

v0.37.0：「上次做到哪」——軟體自己回報、自己也認得的 context 寫在格子的小字，點了帶著它打開。"""
import json
import os
import time
import unittest

from tests.helpers import write
from yeephub import demo
from yeephub.yeep_core import yeepmsg

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


def write_status(hub, app_id, context=None):
    data = {"updated": time.strftime("%Y-%m-%dT%H:%M:%S"), "items": [{"label": "a", "value": "b"}], "line": "x"}
    if context:
        data["context"] = context
    write(os.path.join(hub.status.base, f"{app_id}.json"), json.dumps(data, ensure_ascii=False))


class ResumeTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)

    def tearDown(self):
        yeepmsg.take("lowtempanalysis")
        demo.cleanup(self.d)

    def test_only_keys_the_app_itself_accepts(self):
        hub = self.hub
        self.assertEqual(hub.resume_of("lowtempanalysis"), {})              # 沒有即時數據
        write_status(hub, "lowtempanalysis", {"sample": "P038", "db": "P038_RT", "other": "x"})
        self.assertEqual(hub.resume_of("lowtempanalysis"), {"db": "P038_RT", "sample": "P038"})
        write_status(hub, "magpie", {"sample": "P038"})
        self.assertEqual(hub.resume_of("magpie"), {})                       # 它不收東西（沒有 accepts）
        self.assertEqual(hub.resume_of("沒有這個軟體"), {})

    def test_nothing_in_present_mode_or_when_card_data_is_off(self):
        hub = self.hub
        write_status(hub, "lowtempanalysis", {"sample": "P038"})
        hub.ui_set("card_data", False)
        self.assertEqual(hub.resume_of("lowtempanalysis"), {})
        hub.ui_set("card_data", True)
        hub.ui_set("present", True)
        self.assertEqual(hub.resume_of("lowtempanalysis"), {} if hub.present else {"sample": "P038"})


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class DockGuiTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        yeepmsg.take("lowtempanalysis")
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def tiles(self):
        return [t for ts in self.win.shelf_tiles.values() for t in ts]

    def test_tile_shows_where_you_left_off_and_click_carries_it(self):
        win, hub = self.win, self.hub
        write_status(hub, "lowtempanalysis", {"sample": "P038"})
        win.pin("lowtempanalysis")
        win.draw_dock()
        tile = next(t for t in self.tiles() if t.app["id"] == "lowtempanalysis" and t.shelf != "updates")
        self.assertEqual(tile.resume, {"sample": "P038"})
        self.assertIn("P038", tile.sub_lbl.cget("text"))
        self.assertIn("sample P038", tile.resume_tip)                    # v0.39.0：完整的在滑鼠停留時
        shown = []
        win.show_tip = lambda w, text, secs=None: shown.append(text)
        win.hide_tip = lambda w=None: shown.append(None)
        tile.on_enter()
        tile.on_leave()
        self.assertEqual(shown, [tile.resume_tip, None])
        opened = []
        win.open_app = lambda card: opened.append(card.app["id"])
        tile.on_click()
        self.assertEqual([m["context"] for m in yeepmsg.inbox("lowtempanalysis")], [{"sample": "P038"}])
        card = win.cards["lowtempanalysis"]
        if card.open_btn is not None and not card.open_btn.instate(["disabled"]):
            self.assertEqual(opened, ["lowtempanalysis"])
        yeepmsg.take("lowtempanalysis")
        win.dock_open("lowtempanalysis")                     # 數字鍵、「打開（不帶資料）」：照舊，不傳訊息
        self.assertEqual(yeepmsg.inbox("lowtempanalysis"), [])

    def test_update_tiles_and_apps_without_context_stay_as_before(self):
        win = self.win
        win.pin("magictool")
        win.draw_dock()
        for t in self.tiles():
            if t.shelf == "updates" or t.app["id"] == "magictool":
                self.assertEqual(t.resume, {})
                self.assertNotIn("上次做到", t.resume_tip)                 # 只說點了會怎樣（v0.50.0）
                t.on_enter()                                             # 沒資料的格子：不跳說明、不出錯
                t.on_leave()

    def test_long_values_get_a_wider_line_than_the_name(self):
        win, hub = self.win, self.hub
        write_status(hub, "lowtempanalysis", {"sample": "P038-very-long-sample-name-2026", "db": "P038_RT_cooldown_3"})
        win.pin("lowtempanalysis")
        win.draw_dock()
        tile = next(t for t in self.tiles() if t.app["id"] == "lowtempanalysis" and t.shelf != "updates")
        self.gui._pump(self.root, 2)
        self.assertGreater(tile.sub_lbl.winfo_reqwidth(), tile.name_lbl.winfo_reqwidth())
        self.assertGreaterEqual(tile.est_width(), tile.sub_lbl.winfo_reqwidth())      # 寬度有算進去：不會被切掉
        self.assertIn("P038-very-long-sample-name-2026", tile.resume_tip)
        self.assertIn("P038_RT_cooldown_3", tile.resume_tip)

    def test_first_install_says_how_to_pin_once(self):
        win, hub = self.win, self.hub
        for aid in list(win.pins):
            win.unpin(aid)
        card = win.cards["magictool"]
        said = []
        card.say = lambda text, error=False: said.append(text)
        card.start_stage = lambda *a, **k: None
        win.after_change = lambda c: None
        hub.preflight = lambda app, folder=None: {"ok": True, "problems": [], "running": False}
        hub.update = lambda aid, folder=None, progress=None, cancel=None: {"version": "9.9.9", "files": 3}

        def run_bg(c, fn, done, busy_text=""):
            done(c, fn(), None)
        win.run_bg = run_bg
        win.start_update(card, folder=self.d, new=True)
        self.assertIn("☆", said[-1])
        self.assertTrue(hub.ui_get("pin_hinted"))
        win.start_update(card, folder=self.d, new=True)
        self.assertNotIn("☆", said[-1])                      # 只說一次
        hub.ui_set("pin_hinted", False)
        win.start_update(card)                               # 更新（不是新裝）：不說
        self.assertNotIn("☆", said[-1])

    # ---- v0.52.0：大磚、拖著換位置、同一個軟體不出現兩次 ----
    def _pin(self, *ids):
        for a in list(self.win.pins):
            self.win.unpin(a)
        for a in ids:
            self.win.pin(a)
        self.gui._pump(self.root, 3)

    def pin_tiles(self):
        return [t for t in self.win.dock_tiles.items if isinstance(t, self.gui.DockTile)]

    def test_big_tile_shows_live_data_and_hides_when_presenting(self):
        self._pin("magictool", "magpie")
        win, hub = self.win, self.hub
        small = self.pin_tiles()[0].est_width()
        self.assertTrue(win.toggle_big_tile("magictool"))
        tile = self.pin_tiles()[0]
        shown = [w.cget("text") for w in tile.cells]
        items = hub.view(hub.app("magictool"))["data"]["items"]
        self.assertEqual(shown[:2], [items[0][0], items[0][1]])
        self.assertGreater(tile.est_width(), small)
        self.gui._pump(self.root, 3)
        self.assertLessEqual(abs(tile.est_width() - tile.winfo_reqwidth()), 4)         # 估的寬度要準，不然會排錯
        win.toggle_present()                                                          # 展示模式：數據不見
        self.assertEqual(self.pin_tiles()[0].cells, [])
        win.toggle_present()
        self.assertTrue(self.pin_tiles()[0].cells)
        from yeephub import prefs
        self.assertIn("big_tiles", prefs.UI_KEYS)
        self.assertFalse(win.toggle_big_tile("magictool"))

    def test_drag_changes_order_and_click_still_opens(self):
        self._pin("magictool", "magpie", "daybook")
        win = self.win

        def ev(tile, dx):
            return type("E", (), {"x_root": tile.winfo_rootx() + dx, "y_root": tile.winfo_rooty() + 5})()
        a, b, c = self.pin_tiles()
        a.on_press(ev(a, 5))
        a.on_drag(ev(a, 8))                                                          # 才動 3 個像素：不算拖
        self.assertIsNone(win._tile_mark)
        a.on_drag(ev(c, c.winfo_width() - 3))
        self.assertIsNotNone(win._tile_mark)
        a.on_release(ev(c, c.winfo_width() - 3))
        self.assertEqual(win.pins, ["magpie", "daybook", "magictool"])
        self.assertEqual(self.hub.pins(), win.pins)
        self.gui._pump(self.root, 3)
        a, b, c = self.pin_tiles()
        c.on_press(ev(c, 5))
        c.on_drag(ev(b, 3))
        c.on_release(ev(b, 3))
        self.assertEqual(win.pins, ["magpie", "magictool", "daybook"])
        self.gui._pump(self.root, 3)
        opened = []
        win.dock_open = lambda aid, resume=None: opened.append(aid)
        a = self.pin_tiles()[0]
        a.on_press(ev(a, 5))
        a.on_release(ev(a, 6))
        self.assertEqual(opened, ["magpie"])
        a.on_press(ev(a, 5))
        a.on_release(ev(a, 5000))                                                    # 按錯了移開再放：不打開
        self.assertEqual(opened, ["magpie"])

    def test_pinned_apps_are_not_shown_twice(self):
        self._pin("magictool")
        ids = [t.app["id"] for t in self.tiles()]
        self.assertEqual(len(ids), len(set(ids)))
        rows = dict((k, items) for k, _t, items in self.win.dock_rows())
        self.assertNotIn("magictool", [a["id"] for a, _s, _k in rows["today"]])
        self.assertEqual([(a["id"], s) for a, s, _k in rows["pins"]], [("magictool", "有新版")])


if __name__ == "__main__":
    unittest.main()
