"""畫面不要整頁跳、不要沒事重畫（v0.56.0，使用者 2026-12-24 的影片和「頁面刷新的時候會卡頓」）。

量的是「重新做了幾個元件」「有幾張卡片移動」，不量毫秒（每台電腦快慢不一樣）。資料都是示範的。"""
import os
import time
import unittest
from unittest import mock

from yeephub import demo, estimate, status
from tests.helpers import until

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

RUNNING = "還在跑：Mac · Python 3.12、Windows · Python 3.9（量測電腦，numpy 1.x、matplotlib 3.5）、Windows · 介面截圖（Python 3.13）"


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class SteadyTest(unittest.TestCase):
    AID = "magictool"

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        self.hub.toggle_pin("tallomi")
        self.pend = self.hub.view(self.hub.app(self.AID))["pending"]
        self.pend.update(ci_state="running", ci_text=RUNNING)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        self.root.geometry("1880x900+0+0")
        gui._pump(self.root, 8)
        # 等畫面真的排好再開始量（不是等幾輪）：字比較大、電腦比較慢時，對齊同一列的那一步會晚一點才做
        self.assertTrue(until(self.root, lambda: not self.win._even_job and not self.win._header_job
                              and not any(c.unfilled for c in self.win.cards.values()), settle=4))

    def tearDown(self):
        self.win.close()
        self.root.destroy()

    def spots(self):
        return {a: (c.master.master.winfo_y(), c.winfo_y(), c.winfo_height()) for a, c in self.win.cards.items()}

    def during(self, what):
        """做 what 的時候 → (重新做了幾個元件, 有幾張卡片移動或變高)。"""
        made, orig, before = [], tk.BaseWidget.__init__, self.spots()

        def init(w, *a, **k):
            made.append(type(w).__name__)
            return orig(w, *a, **k)
        with mock.patch.object(tk.BaseWidget, "__init__", init):
            what()
            self.gui._pump(self.root, 4)
        after = self.spots()
        return len(made), sum(after[a] != before[a] for a in after)

    def texts(self):
        out = {}
        for aid, card in self.win.cards.items():
            row = []
            for w in self.gui._descendants(card):
                if "text" in w.keys() and w.winfo_manager():
                    row.append((str(w.cget("text")), bool(isinstance(w, self.gui.Btn) and w.instate(["disabled"]))))
            out[aid] = row
        return out

    def test_open_moves_nothing(self):
        win, card = self.win, self.win.cards[self.AID]
        self.hub.open = lambda aid, *a, **k: {"proc": None}
        jobs = []
        win.run_bg = lambda c, fn, done, busy_text="": (c.set_busy(True, busy_text), jobs.append((c, fn, done)))

        def finish():
            c, fn, done = jobs.pop()
            res = fn()
            c.set_busy(False)
            done(c, res, None)
        self.assertEqual(self.during(card.open_btn.invoke), (0, 0))
        self.assertEqual(card.open_btn.cget("text"), "打開中…")
        self.assertTrue(card.open_btn.instate(["disabled"]))
        tile = next(t for t in win._dock_order if t is not None and t.app["id"] == self.AID)
        self.assertEqual(tile.sub, "打開中…")
        self.assertEqual(self.during(finish), (0, 0))                       # 叫起來了：一個元件都不重做、一張卡片都不動
        self.assertNotIn("已在背景打開", card.msg.cget("text"))
        self.assertEqual(self.during(lambda: win._opened(self.AID)), (0, 0))
        self.assertIn("開啟", card.open_btn.cget("text"))
        self.assertFalse(card.open_btn.instate(["disabled"]))
        self.assertIn("待收", tile.sub)

    def test_pinned_tile_without_small_text(self):
        tile = next(t for t in self.win._dock_order if t is not None and t.app["id"] == "tallomi")
        size = tile.winfo_reqwidth()
        for sub in ("打開中…", ""):
            self.assertTrue(tile.set_sub(sub))
            self.root.update_idletasks()
            self.assertEqual(tile.winfo_reqwidth(), size)

    def test_refresh_with_nothing_new_draws_nothing(self):
        self.win.refresh_cards()
        self.gui._pump(self.root, 4)
        self.assertEqual(self.during(self.win.refresh_cards), (0, 0))
        for aid in self.win.cards:                                           # 只有「幾點查的」變了（每次檢查都會）
            for kind in ("published", "pending"):
                got = self.hub.store.get_cache(aid, kind)
                if got and got[0]:
                    self.hub.store.put_cache(aid, kind, got[0], now=time.time() + 5)
        self.assertEqual(self.during(self.win.refresh_cards), (0, 0))

    def test_cloud_finishing_touches_one_card_and_moves_none(self):
        self.win.refresh_cards()
        self.gui._pump(self.root, 6)
        n_all = sum(len(list(self.gui._descendants(c))) for c in self.win.cards.values())

        def step(state, text):
            self.pend.update(ci_state=state, ci_text=text)
            self.win.refresh_cards()
        made, moved = self.during(lambda: step("running", RUNNING.split("、Windows · 介面")[0] + "、Windows · 介面截圖"))
        self.assertEqual(moved, 0)
        made, moved = self.during(lambda: step("success", "全部通過（7 項）"))
        self.assertLess(made, n_all // 3)
        self.assertEqual(moved, 0)

    def test_skipping_never_leaves_old_text(self):
        """會影響卡片的東西變了，refresh_cards 之後要和整張重畫一樣（漏放進 card_sig 就會停在舊的）。"""
        hub, win = self.hub, self.win
        first = win.cards["magpie"]

        def data():
            status.write("magictool", [("樣品", "99 片")], base=os.path.join(hub.demo_root, "status"))
        changes = {
            "離線": lambda: setattr(hub, "last_offline", not hub.last_offline),
            "即時數據": data,
            "不顯示即時數據": lambda: hub.ui_set("card_data", False),
            "打不開": lambda: setattr(first, "fail", {"code": 1, "log": None, "tail": "x"}),
            "好了": lambda: setattr(first, "fail", None),
            "展開": lambda: setattr(first, "notes_open", True),
            "釘選": lambda: (hub.toggle_pin("magpie"), setattr(win, "pins", hub.pins())),
            "關掉後安裝": lambda: hub.set_install_on_close("magpie", "9.9.9"),
            "改名字": lambda: hub.ui_set("sort", "name"),
            "展示模式": lambda: hub.ui_set("present", True),
        }
        for name, change in changes.items():
            change()
            win.refresh_cards()
            self.gui._pump(self.root, 2)
            got = self.texts()
            for card in win.cards.values():
                card.refresh(hub.view(card.app))
            self.gui._pump(self.root, 2)
            self.assertEqual(got, self.texts(), name)


class TextTest(unittest.TestCase):
    def test_ci_short(self):
        from yeephub.gui_cards import ci_short
        self.assertEqual(ci_short(RUNNING), "還在跑（剩 3 項）")          # 括號裡的「、」不算
        self.assertEqual(ci_short(RUNNING, True), RUNNING)
        self.assertEqual(ci_short("還在跑：Windows"), "還在跑：Windows")
        self.assertEqual(ci_short("沒有通過：" + RUNNING.split("：")[1]), "沒有通過（3 項）")
        self.assertEqual(ci_short("全部通過（8 項）"), "全部通過（8 項）")
        self.assertEqual(ci_short(None), "")

    def test_estimate_follows_a_big_change(self):
        self.assertEqual(estimate.expected([2300, 2352, 2679, 203, 192]), 197.5)      # 測試變輕了：看最近兩次
        self.assertEqual(estimate.expected([200, 190, 210, 900, 950]), 925)
        self.assertEqual(estimate.expected([60, 62, 61, 200, 63]), 62)                  # 只有一次特別久：照舊


if __name__ == "__main__":
    unittest.main()
