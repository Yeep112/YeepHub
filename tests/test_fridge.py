"""首頁的「冰箱」（v0.69.0，使用者 2026-12-26 同意「以後放進換樣子」）：越新的越冷，收好就降到最底下；軟體很多也排得下。"""
import random
import time
import unittest
from unittest import mock

from tests.helpers import listed, until
from yeephub import covers, demo, fridgeplan, prefs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class PlanTest(unittest.TestCase):
    def groups(self, n, order, seed=0):
        r, out = random.Random(seed + n), {k: [] for k in order}
        for i in range(n):
            out[r.choices(order, [1] * (len(order) - 1) + [4])[0]].append(f"a{i}")
        return [(k, out[k]) for k in order]

    def test_any_number_of_apps_hangs_where_it_should(self):
        """1～60 個 × 視窗大小 × 縮放：每顆都在自己那一層、不疊到別顆、不超出、不壓到兩邊的桿子。"""
        for n in (0, 1, 2, 7, 13, 47, 60):
            for w, h in ((540, 300), (700, 620), (860, 760), (1040, 800), (1500, 980)):
                for k in (1.0, 1.5, 2.0):
                    for order in (fridgeplan.OWNER, fridgeplan.USER):
                        g = self.groups(n, order)
                        p = fridgeplan.plan(g, w * k, h * k, k)
                        where = f"{n} 個 {w}×{h} {k}"
                        self.assertGreaterEqual(p.h, int(h * k), where)
                        self.assertEqual([s["key"] for s in p.stages], list(order))
                        self.assertEqual(p.stages[-1]["y"] + p.stages[-1]["h"], p.h, where)
                        seen = []
                        for i, (s, (_key, ids)) in enumerate(zip(p.stages, g)):
                            rods = p.stages[min(i + 1, len(p.stages) - 1)]
                            for aid in ids:
                                x, y, cw, ch = p.cells[aid]
                                self.assertTrue(s["y"] <= y and y + ch <= s["y"] + s["h"], where)
                                self.assertTrue(rods["x0"] < x and x + cw < rods["x1"], where)
                                for x2, y2, w2, h2 in seen:
                                    self.assertFalse(x < x2 + w2 and x2 < x + cw and y < y2 + h2 and y2 < y + ch, where)
                                seen.append((x, y, cw, ch))
                        self.assertEqual(len(seen), n)

    def test_grows_when_there_is_room_and_scrolls_when_there_is_not(self):
        few, many = (fridgeplan.plan(self.groups(n, fridgeplan.OWNER), 1040, 800) for n in (7, 47))
        self.assertGreater(few.size, many.size)
        self.assertEqual(few.h, 800)                                        # 平常剛好一整個畫面
        self.assertGreater(many.h, 800)                                     # 太多就往下捲，不縮到看不清楚
        self.assertGreaterEqual(many.size, 60)

    def test_label_goes_where_the_samples_can_be_bigger(self):
        """v0.70.0：平常大小的視窗（冰箱約 600 寬）樣品以前只剩 46 像素：溫度改寫在左邊、名字一行的那幾層矮一點。"""
        g = [("hot", ["a", "b", "c"]), ("warm", ["d", "e"]), ("cool", ["f", "g"]), ("cold", []), ("base", [])]
        p = fridgeplan.plan(g, 596, 600, 1.0, [1, 1, 2, 1, 1])
        self.assertEqual((p.h, p.wide), (600, True))                         # 一個畫面就看完
        self.assertGreaterEqual(p.size, 70)
        self.assertLess(p.cells["a"][3], p.cells["f"][3])                    # 名字一行的比較矮
        self.assertEqual([s["lines"] for s in p.stages], [1, 1, 2, 1, 1])
        self.assertFalse(fridgeplan.plan(g, 420, 600, 1.0).wide)             # 真的很窄：寫在每一層上面
        calm = [("hot", []), ("warm", []), ("cool", []), ("cold", []), ("base", list("abcdefg"))]        # 都是最新的（平常最常看到的）：全部在最底下，兩排
        p = fridgeplan.plan(calm, 596, 600, 1.0, [1, 1, 1, 1, 2])
        self.assertEqual((p.h, len({c[1] for c in p.cells.values()})), (600, 2))
        self.assertGreaterEqual(p.size, 70)
        big = fridgeplan.plan(g, 1040, 800, 1.0)
        self.assertEqual(big.left, fridgeplan.LABEL_W)
        self.assertGreaterEqual(big.size, 104)

    def test_drawing_covers_the_whole_picture(self):
        p = fridgeplan.plan(self.groups(7, fridgeplan.OWNER), 900, 760)
        got = fridgeplan.shapes(p, mix=covers.mix)
        bands = [s for s in got if s[0] == "rect" and s[1] == 0 and s[3] == p.w]
        self.assertEqual(sum(s[4] - s[2] for s in bands[:5]), p.h)          # 五條顏色從頭到尾沒有縫
        for s in got:
            for v in s:
                if isinstance(v, str) and v.startswith("#"):
                    self.assertRegex(v, r"^#[0-9a-f]{6}$")
        for _temp, color, mine, plain in fridgeplan.STAGES.values():
            self.assertGreaterEqual(covers.contrast(color, covers.ink(color)), 3.4)
            self.assertNotRegex(mine + plain, r"pending|CI|repo")


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class _FridgeCase(unittest.TestCase):
    OWNER, HOME = True, "fridge"

    def setUp(self):
        from yeephub import gui, wallcheck
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=self.OWNER, home=self.HOME)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        wallcheck.sized(self.root, self.win, 1000, 700, at="+0+0")               # 等它排好：電腦在忙時，太早按會按到排好以前的位置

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

    def latest(self, aid):
        """這個軟體變成最新的（收好了、更新好了）。"""
        c, view = self.win.cards[aid], self.hub.view
        c.v = dict(c.v, pending=None, update=False, published=dict(c.v.get("published") or {}, version=c.v["installed"]))
        self.hub.view = lambda app: c.v if app["id"] == aid else view(app)
        self.win.wall_sync()


class FridgeTest(_FridgeCase):
    def test_every_app_hangs_on_the_stage_of_its_state(self):
        w = self.win
        self.assertIsInstance(w.wall, self.gui.Fridge)
        self.assertEqual(w.view_mode(), "fridge")
        self.assertEqual(sorted(w.wall.tiles), sorted(a["id"] for a in self.hub.apps() if a.get("role") != "hub"))
        rows = {r["aid"]: r["kind"] for r in w.side_rows()[2] if r.get("aid")}
        for aid, t in w.wall.tiles.items():                                 # 和右邊那一塊說的是同一件事
            want = {"testing": "warm", "ready": "cool", "fix": "hot"}.get(rows.get(aid))
            if want and self.hub.show_owner:
                kinds = {r["kind"] for r in w.side_rows()[2] if r.get("aid") == aid}
                self.assertIn(t.stage, {{"testing": "warm", "ready": "cool", "fix": "hot"}.get(k, "cool") for k in kinds}, aid)
        v = dict(w.cards["magpie"].v, is_installed=False, website_only=False)
        self.assertEqual(w.fridge_stage(v, None), "hot")                    # 還沒裝：室溫
        self.assertEqual(w.fridge_stage(dict(v, is_installed=True, pending=None, update=False,
                                             published={"version": v["installed"]}), None), "base")

    def test_goes_down_when_it_is_done(self):
        w = self.win
        t = w.wall.tiles["magictool"]
        y0, stage = t.y, t.stage
        self.assertNotEqual(stage, "base")
        self.latest("magictool")
        self.assertEqual(t.stage, "base")
        self.assertGreater(t.y, y0)
        self.assertIn("magictool", w.wall._slides)                           # 慢慢降下去，不是直接跳
        img = next(i for i in w.wall.canvas.find_withtag(t.tag) if w.wall.canvas.type(i) == "image")
        self.assertLess(w.wall.canvas.coords(img)[1], t.y)
        self.assertTrue(until(self.root, lambda: not w.wall._slides, 6))
        self.assertEqual(int(w.wall.canvas.coords(img)[1]), t.y + w.wall.plan.hang)
        self.root.geometry("1300x760")                                       # 寬的視窗：溫度寫在左邊，最下面說幾個到底溫了
        self.pump(6)
        self.assertTrue(w.wall.plan.wide)
        c = w.wall.canvas
        self.assertIn(f"1／{listed()}", "".join(c.itemcget(i, "text") for i in c.find_withtag("back") if c.type(i) == "text"))

    def test_less_motion_goes_straight_there(self):
        self.hub.ui_set("reduce_motion", True)
        self.latest("magictool")
        self.assertFalse(self.win.wall._slides)
        self.assertEqual(self.win.wall.tiles["magictool"].stage, "base")

    def test_click_opens_and_the_menu_has_no_moving_around(self):
        w, opened = self.win, []
        w.wall_open = lambda aid: opened.append(aid)
        t = w.wall.tiles["magpie"]
        x, y = t.x + t.w // 2, t.y + t.h // 3
        c = w.wall.canvas
        c.event_generate("<Motion>", x=x, y=y)
        self.pump(2)
        self.assertEqual(w.wall.hover, "magpie")
        c.event_generate("<ButtonPress-1>", x=x, y=y)
        c.event_generate("<B1-Motion>", x=x + 60, y=y + 40)                  # 拖不動：位置是照狀態排的
        c.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.pump(2)
        self.assertEqual(opened, ["magpie"])
        words = [i[0] for i in w.wall_menu_items("magpie") if i]
        self.assertFalse([x for x in words if "移" in x or "最大" in x], words)
        self.assertTrue(any("詳細" in x for x in words))
        self.assertIn("Magpie", w.wall.looks["magpie"]["tip"])

    def test_tiny_samples_can_still_be_opened(self):
        """很小的樣品：右上角的「⋯」不能蓋到中間，點中間要是「開啟」。"""
        w = self.win
        for size in fridgeplan.SIZES:
            w.wall.plan.size = size
            for t in w.wall.tiles.values():
                x, y, s = w.wall._spot(t)
                bx, by, d = w.wall._more_box(t)
                self.assertFalse(bx - 4 <= x + s / 2 <= bx + d + 4 and by - 4 <= y + s / 2 <= by + d + 4, size)
                self.assertGreater(bx + d, x + s)                            # 有一半在外面，看得出是另一顆

    def test_keyboard_search_and_nothing_found(self):
        w = self.win
        w.wall.pick("daybook")
        self.assertTrue(w.wall.canvas.find_withtag("ring"))
        w.search.set("magpie")
        self.pump()
        self.assertEqual(list(w.wall.tiles), ["magpie"])
        w.search.set("找不到的字zz")
        self.pump()
        self.assertFalse(w.wall.tiles)
        self.assertFalse(w.wall.canvas.find_withtag("back"))                 # 冰箱先收起來，只說找不到
        w.search.set("")
        self.pump()
        self.assertEqual(len(w.wall.tiles), listed())
        self.assertTrue(w.wall.canvas.find_withtag("back"))

    def test_progress_and_own_picture(self):
        import os
        w, card = self.win, self.win.cards["magictool"]
        card.busy, card.stage, card.stage_pct = True, "download", 40
        w.wall_sync()
        self.assertEqual(w.wall.looks["magictool"]["pct"], 40)
        card.busy, card.stage = False, None
        gif = demo.demo_gif(os.path.join(self.d, "pics", "demo.gif"))
        self.assertIsNone(w.set_card_picture("magictool", gif))
        self.pump()
        t = w.wall.tiles["magictool"]
        self.assertTrue(t.img.tk.getboolean(t.img.tk.call(t.img, "transparency", "get", 0, 0)))                            # 圓角外面是透的
        self.assertFalse(t.img.tk.getboolean(t.img.tk.call(t.img, "transparency", "get", t.img.width() // 2, t.img.height() // 2)))
        w.wall._set_hover("magictool")
        self.assertIsNone(w.wall._gif)                                       # 一顆很小：GIF 不動

    def test_switch_there_and_back(self):
        w = self.win
        dlg = w.on_looks()
        self.pump()
        dlg.close()
        w.set_view_mode("wall")
        self.pump()
        self.assertNotIsInstance(w.wall, self.gui.Fridge)
        self.assertEqual((self.hub.ui_get("home"), self.hub.ui_get("wall_style"), w.view_mode()), ("wall", "covers", "wall"))
        w.set_view_mode("normal")
        self.pump()
        self.assertIsNone(w.wall)
        w.set_view_mode("fridge")
        self.pump()
        self.assertIsInstance(w.wall, self.gui.Fridge)
        self.assertEqual((self.hub.ui_get("home"), self.hub.ui_get("wall_style")), ("wall", "fridge"))
        self.assertIn("wall_style", prefs.UI_KEYS)                           # 設定備份帶得走

    def test_resizing_is_quick(self):
        """底圖是方塊，不是一張大圖：改大小不用重新算像素。"""
        w, c = self.win, self.win.wall.canvas
        self.assertLess(len(c.find_withtag("back")), 220)
        t0 = time.perf_counter()
        for size in ("1180x740", "900x660", "1000x700"):
            self.root.geometry(size)
            self.pump(3)
        self.assertLess(time.perf_counter() - t0, 6)
        self.assertEqual(w.wall.plan.w, w.wall.size()[0])


class UserFridgeTest(_FridgeCase):
    OWNER = False

    def test_plain_words_and_three_stages(self):
        c = self.win.wall.canvas
        said = "\n".join(c.itemcget(i, "text") for i in c.find_withtag("back") if c.type(i) == "text")
        self.assertEqual([s["key"] for s in self.win.wall.plan.stages], list(fridgeplan.USER))
        for word in ("雲端", "收", "規則"):
            self.assertNotIn(word, said)
        self.assertIn("有新版", said)

    def test_present_mode_hides_the_owner_stages(self):
        self.assertFalse(self.hub.show_owner)
        with mock.patch.object(type(self.hub), "show_owner", new_callable=mock.PropertyMock, return_value=True):
            self.assertEqual(len(self.win.wall.stages()), 5)
        self.assertEqual(len(self.win.wall.stages()), 3)


if __name__ == "__main__":
    unittest.main()
