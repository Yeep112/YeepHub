"""首頁「封面牆」（v0.67.0，使用者 2026-12-26「所有介面都可以繼續美化創新 現在太單調了」→「好 就這樣做 並且未來會有更多軟體喔」）。

點封面就打開、右鍵有選單、拖著換位置、鍵盤也能用；要處理的事集中在右邊。資料都是示範的。"""
import os
import shutil
import time
import unittest
from unittest import mock

from tests.helpers import listed, until, write
from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class _WallCase(unittest.TestCase):
    OWNER, EXTRA, SIZE = True, 0, "1280x860"

    def setUp(self):
        from yeephub import gui, wallcheck
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=self.OWNER, extra=self.EXTRA, home="wall")
        self.addCleanup(demo.cleanup, self.d)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        self.addCleanup(self.shut)
        wallcheck.sized(self.root, self.win, *map(int, self.SIZE.split("x")), at="+0+0")          # 等它排好：電腦在忙時，太早按會按到排好以前的位置
        self.assertIsNotNone(self.win.wall)
        self.assertTrue(self.pictures())

    def pictures(self):
        """看得到的封面都畫好了（慢的電腦先有底色和名字，再一張一張補；v0.73.0）。"""
        w = self.win.wall
        return until(self.root, lambda: not any(w._on_screen(t) and (not t.drawn or t.rough) for t in w.tiles.values()))

    def shut(self):
        if not self.win._closed:
            self.win.close()
        self.root.destroy()

    def pump(self, n=4):
        self.gui._pump(self.root, n)

    def mouse(self, what, x, y, dx=0, dy=0):
        c = self.win.wall.canvas
        c.event_generate(what, x=int(x), y=int(y), rootx=int(c.winfo_rootx() + x), rooty=int(c.winfo_rooty() + y))

    def middle(self, aid):
        t = self.win.wall.tiles[aid]
        top = self.win.wall.canvas.canvasy(0)
        return t.x + t.w // 2, int(t.y - top + t.h // 2)

    def click(self, aid):
        x, y = self.middle(aid)
        self.mouse("<Motion>", x, y)
        self.mouse("<ButtonPress-1>", x, y)
        self.mouse("<ButtonRelease-1>", x, y)
        self.pump(2)

    def texts(self, aid):
        c, t = self.win.wall.canvas, self.win.wall.tiles[aid]
        return [c.itemcget(i, "text") for i in c.find_withtag(t.tag) if c.type(i) == "text"]

    def side(self):
        """右邊那一塊現在看得到的字（不管在哪裡換行：每台電腦的字寬不一樣）。"""
        out = []

        def walk(w):
            if not w.winfo_ismapped():
                return
            if isinstance(w, tk.Label) and w.cget("text"):
                out.append(str(w.cget("text")).replace("\n", ""))
            for c in w.winfo_children():
                walk(c)
        walk(self.win.side)
        return out


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class WallTest(_WallCase):
    def test_every_app_has_a_cover_and_yeep_hub_is_not_one_of_them(self):
        w = self.win.wall
        self.assertEqual(set(w.tiles), {a["id"] for a in self.hub.apps() if a.get("role") != "hub"})
        self.assertTrue(all(t.img is not None and not t.rough for t in w.tiles.values()))
        for aid, t in w.tiles.items():
            name = "".join(x for x in self.texts(aid))
            self.assertIn(self.hub.app(aid)["name"].split()[0], name)
        first = w.tiles[w.order[0]]
        self.assertTrue(first.big and first.w * first.h == max(t.w * t.h for t in w.tiles.values()))
        self.assertIn(str(time.localtime().tm_mday), self.texts("daybook"))                 # 封面上是今天幾號

    def test_click_opens_and_carries_where_you_left_off(self):
        opened = []
        with mock.patch.object(self.win, "open_app", lambda card, *a, **k: opened.append(card.app["id"])):
            with mock.patch.object(self.hub, "resume_of", lambda aid: {}):
                self.click("magpie")
                self.assertEqual(opened, ["magpie"])
            handed = []
            with mock.patch.object(self.hub, "resume_of", lambda aid: {"sample": "P038"}), \
                    mock.patch.object(self.win, "handoff", lambda src, aid, ctx, *a: handed.append((aid, ctx))):
                self.win.wall_sync()
                self.click("magpie")
            self.assertEqual((handed, opened), ([("magpie", {"sample": "P038"})], ["magpie"]))
            # 按下去才發現按錯：移開再放，不算
            x, y = self.middle("magpie")
            self.mouse("<ButtonPress-1>", x, y)
            x2, y2 = self.middle("daybook")
            with mock.patch.object(self.gui.Wall, "_on_drag", lambda *a: None):
                self.mouse("<ButtonRelease-1>", x2, y2)
            self.assertEqual(opened, ["magpie"])

    def test_opening_moves_until_the_window_is_there(self):
        """v0.72.0：軟體的視窗要幾秒才出現：封面上一條線在跑；打開了就停，沒有留下東西一直跑。"""
        w, c = self.win, self.win.wall.canvas
        w.cards["magictool"].opening = True
        w.wall_sync()
        t = w.wall.tiles["magictool"]
        seen = set()

        def moving():
            for i in c.find_withtag("sweep"):
                x0, y0, x1, y1 = c.coords(i)
                self.assertTrue(t.x <= x0 < x1 <= t.x + t.w and t.y < y0 < y1 <= t.y + t.art)
                seen.add(int(x0))
            return len(seen) > 3
        self.assertTrue(until(self.root, moving, 8))
        wide = w.wall.SWEEP_S                                 # 剛要進來、快要出去的那一瞬間不到一個像素寬（v0.85.0；雲端剛好碰到過一次）
        for at in (0.0, 1e-4, 0.999999, 0.5):
            with mock.patch("yeephub.gui_wall.time.monotonic", return_value=at * wide):
                w.wall._sweep()
            moving()
        w.cards["magictool"].opening = False
        w.wall_sync()
        self.assertTrue(until(self.root, lambda: w.wall._sweep_job is None and not c.find_withtag("sweep"), 5))
        self.hub.ui_set("reduce_motion", True)
        w.cards["magictool"].opening = True
        w.wall_sync()
        self.assertFalse(c.find_withtag("sweep") or w.wall._sweep_job)
        w.cards["magictool"].opening = False

    def test_not_installed_or_broken_shows_what_to_do_instead(self):
        w = self.win
        for card in (w.cards["magpie"],):
            card.v = dict(card.v, is_installed=False)
        with mock.patch.object(w, "open_app") as go:
            w.cards["magpie"].unfilled = True
            w.wall_open("magpie")
            go.assert_not_called()
        self.pump()
        self.assertEqual(w.side_aid, "magpie")
        self.assertTrue(w.cards["magpie"].winfo_ismapped())

    def test_menu_has_the_same_things_as_the_card(self):
        w = self.win
        texts = [i[0] for i in w.wall_menu_items("magictool") if i]
        for want in ("打開", "詳細", "放到最大的那一格", "釘選", "換封面"):
            self.assertTrue(any(want in t for t in texts), (want, texts))
        run = {i[0]: i[1] for i in w.wall_menu_items("magictool") if i}
        run["放到最大的那一格"]()
        self.pump()
        self.assertEqual(w.wall.order[0], "magictool")
        self.assertTrue(w.wall.tiles["magictool"].big)
        self.assertNotIn("放到最大的那一格", [i[0] for i in w.wall_menu_items("magictool") if i])
        next(i[1] for i in w.wall_menu_items("magictool") if i and "詳細" in i[0])()
        self.pump()
        self.assertEqual(w.side_aid, "magictool")

    def test_drag_changes_places_and_is_remembered(self):
        w = self.win
        before = list(w.wall.order)
        (x, y), (x2, y2) = self.middle(before[-1]), self.middle(before[1])
        with mock.patch.object(w, "open_app") as go:
            self.mouse("<ButtonPress-1>", x, y)
            self.mouse("<B1-Motion>", (x + x2) // 2, (y + y2) // 2)
            self.mouse("<B1-Motion>", x2, y2)
            self.assertTrue(w.wall.canvas.find_withtag("ring"))                             # 會換到哪一張，看得到框
            self.mouse("<ButtonRelease-1>", x2, y2)
            go.assert_not_called()
        self.pump()
        want = [before[0], before[-1]] + before[1:-1]
        self.assertEqual(w.wall.order, want)
        self.assertEqual([i for i in self.hub.custom_order() if i in want], want)
        w.build()
        self.pump()
        self.assertEqual(w.wall.order, want)

    def test_order_stays_put_while_open(self):
        """常用的在前面，但開著的時候不會自己換：下次點才不會點錯。"""
        w, before = self.win, list(self.win.wall.order)
        last = before[-1]
        self.hub.store.section("opens")[last] = {"n": 99, "at": time.time()}
        w.layout()
        self.pump()
        self.assertEqual(w.wall.order, before)

    def test_arrow_keys_and_enter(self):
        w = self.win
        w.wall.canvas.focus_force()
        self.pump(2)
        w.wall_move("Right")
        self.assertIsNotNone(w.wall.picked)
        self.assertTrue(w.wall.canvas.find_withtag("ring"))
        first = w.wall.picked
        w.wall_move("Down")
        self.assertNotEqual(w.wall.picked, first)

    def test_nothing_is_made_again_when_nothing_changed(self):
        w = self.win
        made, orig = [], tk.BaseWidget.__init__

        def init(x, *a, **k):
            made.append(type(x).__name__)
            return orig(x, *a, **k)
        self.assertTrue(until(self.root, lambda: not any(c.unfilled for c in w.cards.values()), settle=3))
        items = len(w.wall.canvas.find_all())
        ids = set(w.wall.canvas.find_all())
        with mock.patch.object(tk.BaseWidget, "__init__", init):
            w.wall_sync()
            w.layout()
            self.pump()
        self.assertEqual(made, [])
        self.assertEqual((len(w.wall.canvas.find_all()), set(w.wall.canvas.find_all())), (items, ids))

    def test_resize_uses_the_same_pictures_again(self):
        """縮小再還原：剛剛那個大小的圖還在，不用重畫。（用縮小的：雲端 Mac 的螢幕很小，放大會被擋在螢幕的大小。）"""
        w = self.win
        big = {i: id(t.img) for i, t in w.wall.tiles.items()}
        self.root.geometry("900x620")
        self.pump(6)
        self.assertTrue(self.pictures())
        self.assertNotEqual({i: id(t.img) for i, t in w.wall.tiles.items()}, big)
        self.root.geometry(self.SIZE)
        self.pump(6)
        self.assertEqual({i: id(t.img) for i, t in w.wall.tiles.items()}, big)

    def test_slow_computer_shows_names_first_then_pictures(self):
        """一次排版不會卡很久（v0.73.0）：來不及畫的先有底色和名字，接著一張一張補；大的視窗先畫粗的。"""
        w = self.win
        w.wall._images.clear()
        for t in w.wall.tiles.values():
            t.sig, t.drawn = None, False
        with mock.patch.object(type(w.wall), "DRAW_S", -1):
            w.wall.arrange()
        self.assertFalse(any(t.drawn for t in w.wall.tiles.values()))
        for i, t in w.wall.tiles.items():
            self.assertTrue(w.wall.canvas.find_withtag(t.tag + ":name"), i)                    # 名字馬上就有
        self.assertTrue(until(self.root, lambda: w.wall._todo() is None))
        self.assertTrue(all(t.img is not None and not t.rough for t in w.wall.tiles.values()))
        w.wall._images.clear()
        for t in w.wall.tiles.values():
            t.sig = None
        with mock.patch.object(type(w.wall), "AT_ONCE", 60_000):
            self.assertGreater(w.wall._how_coarse(list(w.wall.tiles.values())), 1)
        self.assertEqual(w.wall._how_coarse([]), 1)
        with mock.patch.object(type(w.wall), "AT_ONCE", 60_000), mock.patch.object(type(w.wall), "DRAW_S", 60):
            w.wall.arrange()
        self.assertTrue(any(t.rough for t in w.wall.tiles.values()))
        self.assertTrue(until(self.root, lambda: w.wall._todo() is None))
        self.assertEqual(w.wall._coarse, 1)

    def test_covers_follow_the_time_of_day(self):
        """天黑了：只有會變的那張重畫（v0.74.0）。"""
        from yeephub import covers
        w = self.win
        before = {a: t.img for a, t in w.wall.tiles.items()}
        self.assertFalse(w.sky_now())                                                     # 第一次只記下來
        with mock.patch.object(covers, "NIGHT", True):
            self.assertTrue(w.sky_now())
            self.assertTrue(self.pictures())
            self.assertEqual([a for a, t in w.wall.tiles.items() if t.img is not before[a]], ["magpie"])
            self.assertFalse(w.sky_now())                                                  # 一樣就什麼都不做
        self.assertTrue(w.sky_now())
        self.assertTrue(self.pictures())
        self.assertIs(w.wall.tiles["magpie"].img, before["magpie"])                        # 白天那張還留著，不用重畫

    def test_finished_update_shows_on_the_cover(self):
        w = self.win
        w.recv_done["magictool"] = {"version": w.cards["magictool"].v["pending"]["version"], "secs": 240, "h": 0, "window": False, "t": time.time()}
        w.wall_sync()
        self.assertIn("收好了", self.texts("magictool"))
        row = next(r for r in w.side_rows()[2] if r["kind"] == "done")
        self.assertEqual([b[1] for b in row["btns"]], ["多了什麼", "知道了"])                      # 收好了接著看多了什麼（v0.81.0）
        w.clear_finished("magictool")
        self.pump()
        self.assertNotIn("收好了", self.texts("magictool"))

    def test_big_screen_shows_something_at_once_then_sharpens(self):
        w = self.win
        t = w.wall.tiles[w.wall.order[0]]
        with mock.patch.object(w.wall, "arrange"):              # 這段時間不重排：重排會把大小改回視窗真的大小（雲端 Linux 比較慢，碰到過）
            self._sharpens(w, t)

    def _sharpens(self, w, t):
        t.w, t.h, t.sig = 1500, 1000, None
        w.wall._images.clear()
        w.wall._draw(t)
        self.assertTrue(t.rough)
        self.assertEqual((t.img.width(), t.img.height()), (1500, 1002))                     # 低解析度放大 3 倍（多出來的不到 3 格）
        self.assertTrue(until(self.root, lambda: not t.rough))
        self.assertEqual((t.img.width(), t.img.height()), (1500, 1000))

    def test_own_picture_and_gif_moves_only_under_the_mouse(self):
        w = self.win
        gif = demo.demo_gif(os.path.join(self.d, "pics", "demo.gif"))
        self.assertIsNone(w.set_card_picture("magictool", gif))
        self.pump()
        t = w.wall.tiles["magictool"]
        self.assertIsNotNone(w.wall.looks["magictool"]["picture"])
        self.assertIn("用回原本的封面", [i[0] for i in w.wall_menu_items("magictool") if i])
        self.assertIsNone(w.wall._gif)
        w.wall._set_hover("magictool")
        self.assertTrue(until(self.root, lambda: w.wall._gif is not None and w.wall._gif[2] > 0))
        self.assertIs(w.wall._gif[1], t.img)
        w.wall._set_hover(None)
        self.assertIsNone(w.wall._gif)
        self.hub.ui_set("reduce_motion", True)
        w.wall._set_hover("magictool")
        self.assertIsNone(w.wall._gif)
        w.wall._set_hover(None)
        g, app = self.gui, self.hub.app("magictool")
        mine = g.app_image(w, app, 30, "#ffffff")
        self.assertEqual((mine.width(), mine.get(0, 0)), (30, (255, 255, 255)))              # 清單前面的小圖示也是那張圖，四個角補圓
        w.cards["magictool"].on_clear_picture()
        self.pump()
        self.assertIsNone(w.wall.looks["magictool"]["picture"])

    def test_small_pictures_are_the_same_covers(self):
        """v0.70.0：右邊那幾列、小視窗、指令面板的小圖示＝小小的封面；自己換過圖示的用自己的；卡片排法照舊。"""
        w, g, app = self.win, self.gui, self.hub.app("magictool")
        a = g.app_image(w, app, 30, "#ffffff")
        self.assertEqual((a.width(), a.height()), (30, 30))
        self.assertTrue(a.transparency_get(0, 0) and not a.transparency_get(15, 15))
        self.assertIs(g.app_image(w, app, 30, "#ffffff"), a)                                 # 只做一次
        self.assertIsNot(g.app_image(w, app, 30, w.t["side"]), a)                            # 深色底：邊是亮的
        used = {str(x.cget("image")) for x in g._descendants(w.side) if x.winfo_class() == "Label"}
        size = g.px(w, 30)
        self.assertTrue(used & {str(g.app_image(w, self.hub.app(i), size, w.t["surface"])) for i in ("notebook", "magictool", "yeephub")})
        own = os.path.join(self.d, "own.png")
        shutil.copyfile(g.icon_of(self.hub.app("magpie")), own)
        self.hub.set_icon("magictool", own)
        self.assertIsNot(g.app_image(w, self.hub.app("magictool"), 30, "#ffffff"), a)
        self.hub.set_icon("magictool", None)
        w.set_view_mode("normal")
        self.pump()
        self.assertIs(g.app_image(w, self.hub.app("magictool"), 30, "#ffffff"), w.img.fit(g.icon_of(self.hub.app("magictool")), 30))

    def test_new_apps_get_covers_by_themselves(self):
        """自己加進來的軟體（yeep.json）：沒有圖也有封面，寫了 cover 就用它的。"""
        from yeephub import covers, localapps
        folder = os.path.join(self.d, "Sample")
        man = {"yeep": 1, "id": "sampletool", "name": "樣品工具", "color": "#0f766e", "launch": ["run.bat"], "cover": "art/cover.svg"}
        svg = covers.auto_svg("waves", "#ff0000")
        write(os.path.join(folder, "art", "cover.svg"), svg)
        app = localapps.to_app(localapps.validate(man), folder)
        self.assertEqual(covers.cover_for(app).bg, covers.parse(svg).bg)
        app = localapps.to_app(localapps.validate(dict(man, cover="rings")), folder)
        self.assertEqual((covers.pattern_of(app), covers.file_of(app)), ("rings", None))
        for bad in ("../x.svg", "C:\\x.svg", "x.png", 5, "/etc/x.svg"):
            self.assertNotIn("cover", localapps.validate(dict(man, cover=bad)))
        app = localapps.to_app(localapps.validate(dict(man, cover="沒有.svg")), folder)
        self.assertTrue(covers.cover_for(app).layers)

    def test_theme_changes_the_tone(self):
        w, strip = self.win, self.win.wall.tiles["magpie"].strip
        w.set_theme("dark")
        self.pump()
        self.assertEqual(w.home, "wall")
        self.assertNotEqual(self.win.wall.tiles["magpie"].strip, strip)
        self.assertEqual(self.win.wall.canvas.cget("bg"), self.gui.THEMES["dark"]["wall"])

    def test_buttons_are_flat_everywhere(self):
        """平的按鈕：沒有外框、漸層、厚度。小視窗裡的也一樣（以前兩種樣子混在一起）。"""
        w = self.win
        for kind in ("primary", "secondary", "soft", "owner", "danger", "ghost", "chip", "chip_on", "flat", "solid", "side"):
            b = self.gui.Btn(w.root, w, "按鈕", kind=kind)
            for hover, down in ((False, False), (True, False), (True, True)):
                self.assertEqual(b.look(hover, down)[2:], (None, None, None), kind)
            b.off("原因")
            self.assertEqual(b.look(False, False)[2:], (None, None, None), kind)
            b.destroy()


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ReceiveManyTest(_WallCase):
    """一個一個收的時候（v0.75.0）：右邊一直是總覽，看得到正在收哪個、接著是哪個、哪個收好了、哪個沒收成。"""

    def rows(self, kind):
        return {r["aid"]: r for r in self.win.side_rows()[2] if r["kind"] == kind}

    def test_overview_says_who_is_next(self):
        w = self.win
        w.show_detail("magictool")
        w._batch, w._batch_total = ["magictool", "notebook", "yeephub"], 3
        ran = []
        with mock.patch.object(w, "_run_receive", lambda card, **kw: ran.append(card.app["id"])):
            w._batch_next()
        self.assertEqual(ran, ["magictool"])
        self.assertIsNone(w.side_aid)                                                     # 不會跳去那個軟體的詳細
        card = w.cards["magictool"]
        card.busy = card.bg_receiving = True
        rows = self.rows("ready")
        self.assertEqual(rows["notebook"]["text"], "接著收這個")
        self.assertEqual(rows["yeephub"]["text"], "排在第 2 個，會自己接著收")
        w._batch = []
        self.assertEqual(self.rows("ready")["notebook"]["text"], "Magic Tool 收完就能收")
        card.busy = card.bg_receiving = False

    def test_the_one_that_failed_says_so(self):
        from yeephub import receivelog as RL
        w, hub = self.win, self.hub
        pend, _ = hub.store.get_cache("notebook", "pending")
        tail = ["跑測試中…", "FAILED tests/test_x.py::test_a - AssertionError", "⚠ 測試沒有全部通過，所以沒有發佈，網站沒有更新。"]
        hub.store.section("receive_log").setdefault("items", []).append({
            "app": "notebook", "version": pend["version"], "at": time.time(), "done": False, "secs": 44.6, "still_pending": True,
            "why": RL.diagnose(tail), "tail": tail})
        w.refresh_cards()
        w.cards["notebook"].say("v1.1.6 沒有發佈：這台電腦上的測試沒過", error=True)
        w.wall_sync()
        self.assertIn("上次沒收成", self.texts("notebook"))
        self.assertEqual([b[1] for b in self.rows("note")["notebook"]["btns"]], ["看紀錄", "知道了"])      # 原因旁邊直接看得到紀錄
        self.assertEqual([b[1] for b in self.rows("fix")["notebook"]["btns"]], ["複製原因"])
        dlg = self.gui.BatchSummaryDialog(w, [
            {"app": "magictool", "name": "Magic Tool", "state": "ok", "version": "1.1.2", "secs": 240, "gained": ["快速預覽", "首頁有圖"]},
            {"app": "notebook", "name": "Notebook Launcher", "state": "fail", "version": "1.1.6", "text": "這台電腦上的測試沒過", "next": "給 Claude 看"},
            {"app": "yeephub", "name": "Yeep Hub", "state": "stop", "version": "1.1.0", "text": "沒有收"}], 300)
        said = "\n".join(self.gui._all_text(dlg.top))
        self.assertIn("2 版一起：\n・快速預覽\n・首頁有圖", said)                              # 收好的寫這次多了什麼
        self.assertIn("✓ 已發佈　4 分鐘", said)
        self.assertIn("後面的就先停下來", said)
        dlg.close()


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class SideTest(_WallCase):
    """右邊那一塊：要你處理的事，最要緊的在最上面。"""

    def test_what_waits_for_you(self):
        w = self.win
        n, words, rows = w.side_rows()
        ready = [r["aid"] for r in rows if r["kind"] == "ready"]
        self.assertEqual((n, words), (len(ready), "個更新等你收"))
        self.assertTrue(ready)
        got = self.side()
        self.assertIn(str(n), got)
        self.assertIn("個更新等你收", got)
        self.assertIn("一個一個收（2 個，約 16 分鐘）", got)                                    # 一共要多久（v0.79.0）
        with mock.patch.object(w, "start_receive") as go:
            w.side.button(ready[0], "receive").invoke()
            self.assertEqual(go.call_count, 1)
            self.assertEqual(go.call_args[0][0].app["id"], ready[0])
        for r in rows:                                                                     # 雲端還在測的不會有「收更新」
            if r["kind"] == "testing":
                self.assertEqual(r["btns"], [])
                self.assertIn("全部通過才能收", r["text"])

    def test_nothing_to_do_shows_the_week_and_what_is_new(self):
        """v0.72.0：都收完的時候右邊以前是一大塊空的。現在是這七天的長條，和剛換好的幾個各多了什麼；點一下看全部。"""
        w, hub, now = self.win, self.hub, time.time()
        for a in hub.apps():
            pub, _ = hub.store.get_cache(a["id"], "published")
            hub.store.put_cache(a["id"], "published", dict(pub, version="0.9.0", notes=[f"{a['name']} 多了這個", "第二條"]))
            hub.store.put_cache(a["id"], "pending", None)
        hub.store.section("events")["items"] = []
        w.refresh_cards()
        self.pump()
        self.assertEqual(w.side_rows(), ("", "都收完了", []))
        for aid, kind, text, ago in (("daybook", "receive", "收更新 v0.45.1：已發佈", 86400 * 4), ("magpie", "receive", "收更新 v0.6.7：已發佈", 7200),
                                     ("tallomi", "receive", "收更新 v1.81.111：沒有發佈（雲端還沒跑完）", 3600), ("magictool", "receive", "收更新 v0.114.0：已發佈", 60),
                                     ("magictool", "receive", "收更新 v0.113.0：已發佈", 3000), ("magictool", "open", "打開", 30)):
            hub.log_event(kind, aid, text, now=now - ago)
        w.wall_sync()
        self.pump()
        _n, words, rows = w.side_rows()
        self.assertEqual(words, "都收完了")
        self.assertEqual([(r["kind"], r.get("aid")) for r in rows], [("week", None), ("section", None), ("fresh", "magictool"), ("fresh", "magpie")])
        self.assertIn("Magic Tool 多了這個", self.side())                                      # 沒發佈的、好幾天前的不列；一個軟體一項
        bars = next(p["week"] for p in w.side.parts["rows"] if p.get("week"))
        drawn = bars.find_all()
        w.wall_sync()
        self.assertEqual(bars.find_all(), drawn)                                             # 一樣的不重畫
        hub.log_event("open", "magpie", "打開")
        w.wall_sync()
        self.assertNotEqual(bars.find_all(), drawn)
        rows[2]["open"]()
        self.pump(6)
        self.assertEqual(w.notes_dlg.aid, "magictool")
        w.notes_dlg.close()
        hub.store.put_cache("magpie", "pending", {"version": "1.0.9", "sha": "x", "ci_state": "running", "ci_text": "還在跑（2/3）"})
        w.refresh_cards()
        rows = w.side_rows()[2]
        self.assertEqual(rows[0]["aid"], "magpie")                                           # 有一件在等的：它在最上面，空的地方照樣列剛換好的
        self.assertIn(("fresh", "magictool"), [(r["kind"], r.get("aid")) for r in rows])

    def test_a_row_opens_the_whole_story(self):
        """v0.77.0：點「剛換好的」以前打開的卡片裡找不到那一句的下文；一次換了三版的，三版都列得出來（v0.78.0 起開寫得下的小視窗）。"""
        from yeephub import demo
        w, hub = self.win, self.hub
        demo.calm(hub)
        os.makedirs(os.path.join(hub.store.section("dirs")["magictool"], ".git"))              # 使用者的電腦上每個都是開發資料夾：一樣要看得到
        w.refresh_cards()
        self.pump()
        rows = [r for r in w.side_rows()[2] if r["kind"] == "fresh"]
        self.assertEqual((rows[0]["aid"], rows[0]["text"]), ("magictool", "3 版一起：搜尋打想做的事就找得到"))
        self.assertNotIn("版一起", rows[1]["text"])
        dlg = rows[0]["open"]()
        self.pump()
        self.assertIs(w.notes_dlg, dlg)
        said = "\n".join(self.gui._all_text(dlg.top))
        for x in ("版一起換過來的", "v0.9.0", "v0.8.0", "停在小圖上就看得到大圖", "樣品可以加照片"):
            self.assertIn(x, said)
        self.assertNotIn("第一版", said)                                                      # 本來就在用的那一版不列
        self.assertNotIn("收更新", said)                                                      # 已經在用了：沒有要按的
        dlg.close()
        self.assertIsNone(w.notes_dlg)

    def test_the_detail_card_has_it_too(self):
        """右邊的詳細：平常收成一行，展開後捲到看得到的地方；回總覽時回到原本捲到的位置。"""
        from yeephub import demo
        w, hub = self.win, self.hub
        demo.calm(hub)
        os.makedirs(os.path.join(hub.store.section("dirs")["magictool"], ".git"))
        w.refresh_cards()
        self.pump()
        w.show_detail("magictool")
        self.pump(6)
        card, canvas = w.cards["magictool"], w.scroll.canvas
        self.assertEqual((card.v["dev_folder"], card.new_btn.cget("text")), (True, "▾ 這一版多了什麼"))
        self.assertNotIn("v0.8.0", "\n".join(self.gui._all_text(card.body)))
        card.new_btn.invoke()
        self.pump(8)
        said = "\n".join(self.gui._all_text(card.body))
        for x in ("這次 3 版一起換過來", "v0.9.0", "v0.8.0", "看全部…"):
            self.assertIn(x, said)
        top = card.what_at.winfo_rooty() - canvas.winfo_rooty()
        self.assertTrue(0 <= top < canvas.winfo_height() - 60, top)                           # 一展開就看得到，不用自己往下找
        w.hide_detail()
        self.pump()
        self.assertLess(canvas.yview()[0], 0.02)                                             # 回總覽：不會停在捲到一半的地方
        w.show_detail("daybook")
        self.pump(6)
        w.cards["daybook"].new_btn.invoke()
        self.pump()
        self.assertIn("這一版多了什麼", "\n".join(self.gui._all_text(w.cards["daybook"].body)))

    def test_waiting_versions_stacked_together(self):
        w = self.win
        row = next(r for r in w.side_rows()[2] if r.get("aid") == "notebook")
        self.assertTrue(row["text"].startswith("3 版一起收："), row["text"])
        w.show_detail("notebook")
        w.cards["notebook"].toggle_owner_notes()
        self.pump(8)
        said = "\n".join(self.gui._all_text(w.cards["notebook"].body))
        for x in ("3 版一起收，收一次就好", "v1.1.6", "v1.1.5", "v1.1.4", "停在小圖上就看得到大圖", "看全部…"):
            self.assertIn(x, said)

    def test_headline_matches_the_list(self):
        """v0.76.0：右邊明明列著「打不開」「要請 Claude 修」，上面的大字卻寫「都收完了」。"""
        w, hub = self.win, self.hub
        for a in hub.apps():
            pub, _ = hub.store.get_cache(a["id"], "published")
            hub.store.put_cache(a["id"], "published", dict(pub, version="0.9.0"))
            hub.store.put_cache(a["id"], "pending", None)
        w.refresh_cards()
        self.assertEqual(w.side_rows()[1], "都收完了")
        w.wall_notes["magpie"] = "打不開：找不到檔案"
        self.assertEqual(w.side_rows()[:2], (1, "件事要你看"))
        w._drop_note("magpie")
        hub.store.put_cache("magpie", "pending", {"version": "1.0.9", "sha": "x", "ci_state": "failure", "ci_text": "Windows 沒過"})
        w.refresh_cards()
        n, words, rows = w.side_rows()
        self.assertEqual((n, words), (1, "個要請 Claude 修"))
        self.assertEqual([r["kind"] for r in rows[:1]], ["fix"])                             # 大字已經說了，不再放一條一樣的小標題
        hub.store.put_cache("magpie", "pending", None)
        w.refresh_cards()
        card = w.cards["magpie"]
        card.busy, card.stage, card.stage_text = True, "download", "下載中 1 MB / 10 MB"
        self.assertEqual(w.side_rows()[:2], ("", "正在換新版"))
        card.busy, card.stage = False, None

    def test_while_one_is_being_received_the_others_say_who_they_wait_for(self):
        w = self.win
        ready = [r["aid"] for r in w.side_rows()[2] if r["kind"] == "ready"]
        card = w.cards[ready[0]]
        card.busy, card.bg_receiving = True, True
        w.wall_sync()
        self.pump()
        n, words, rows = w.side_rows()
        self.assertIn(f"正在收 {card.app['name']}", words)
        self.assertEqual((rows[0]["kind"], rows[0]["aid"]), ("going", ready[0]))
        other = next(r for r in rows if r["kind"] == "ready")
        self.assertIn(f"{card.app['name']} 收完就能收", other["text"])
        self.assertNotIn("receive", [b[0] for b in other["btns"]])
        if ready[0] in w.wall.tiles:
            self.assertIn("收更新中", w.wall.looks[ready[0]]["badge"][0])
        card.busy, card.bg_receiving = False, False

    def test_downloading_shows_on_the_cover_too(self):
        w, card = self.win, self.win.cards["magpie"]
        card.busy, card.stage, card.stage_pct, card.stage_text = True, "download", 45, "下載中 4.5 MB / 10 MB"
        w.wall_sync()
        self.pump()
        self.assertEqual(w.wall.looks["magpie"]["badge"][0], "下載中 45%")
        self.assertIn("下載中 4.5 MB / 10 MB", self.side())
        bars = [i for i in w.wall.canvas.find_withtag("t:magpie") if w.wall.canvas.type(i) == "rectangle"]
        t = w.wall.tiles["magpie"]
        widths = [w.wall.canvas.coords(i)[2] - w.wall.canvas.coords(i)[0] for i in bars]
        self.assertIn(int(t.w * 0.45), [int(x) for x in widths])
        card.busy, card.stage = False, None

    def test_changing_one_row_keeps_the_others(self):
        """雲端測完一個：只換那一格，其他格的元件都還是原來的（以前整塊重做，會閃一下）。"""
        w = self.win
        rows = w.side_rows()[2]
        aid = next(r["aid"] for r in rows if r["kind"] == "testing")
        frames = {s[:2]: p["frame"] for s, p in zip(w.side.shape, w.side.parts["rows"])}
        pend = w.cards[aid].v["pending"]
        pend.update(ci_state="success", ci_text="全部通過（6 項）")
        w.cards[aid].v["can_receive"] = True
        w.wall_sync()
        self.pump()
        after = {s[:2]: p["frame"] for s, p in zip(w.side.shape, w.side.parts["rows"])}
        same = [k for k in after if frames.get(k) is after[k]]
        self.assertGreaterEqual(len(same), len(after) - 2, after)
        self.assertIn(("ready", aid), after)
        y = [p["frame"].winfo_y() for p in w.side.parts["rows"]]
        self.assertEqual(y, sorted(y))                                                     # 畫面上的順序跟資料的順序一樣

    def test_errors_are_seen_even_though_the_card_is_hidden(self):
        w, card = self.win, self.win.cards["magpie"]
        card.say("更新失敗：網路斷了，再按一次「更新」", error=True)
        self.pump()
        self.assertTrue(any("網路斷了" in t for t in self.side()))
        w.side.button("magpie", "ok").invoke()
        self.pump()
        self.assertFalse(any("網路斷了" in t for t in self.side()))

    def test_details_and_back(self):
        w = self.win
        w.show_detail("magictool")
        self.pump(6)
        card = w.cards["magictool"]
        self.assertTrue(card.winfo_ismapped() and card.open_btn.winfo_ismapped())
        self.assertLessEqual(card.winfo_width(), w.side.inside() + 2)
        self.assertEqual([c.app["id"] for c in w.cards.values() if c.winfo_ismapped()], ["magictool"])
        w.show_detail("magpie")
        self.pump()
        self.assertEqual([c.app["id"] for c in w.cards.values() if c.winfo_ismapped()], ["magpie"])
        w.hide_detail()
        self.pump()
        self.assertFalse([c for c in w.cards.values() if c.winfo_ismapped()])
        self.assertIn("個更新等你收", self.side())

    def test_detail_shows_the_same_cover_and_one_wide_button(self):
        """v0.70.0：「詳細」上面是首頁那一張封面（不是縮小的截圖）；「開啟」佔滿一排、「更多」在它右邊；同一件事不寫兩次。"""
        w, seen = self.win, set()
        for aid in ("magictool", "daybook", "tallomi", "notebook"):
            w.show_detail(aid)
            self.pump(6)
            card = w.cards[aid]
            self.assertTrue(card.beside and card.art.winfo_ismapped(), aid)
            self.assertFalse(card.thumb.winfo_ismapped() or card.icon_lbl.winfo_ismapped(), aid)
            self.assertGreaterEqual(card.art.photo.width(), card.winfo_width() - 4)
            seen.add(card.art.photo.data if hasattr(card.art.photo, "data") else str(card.art.photo.get(20, 20)))
            b, more, row = card.open_btn, card.more_btn, card.actions
            self.assertEqual(b.winfo_y(), more.winfo_y(), aid)                                 # 同一排
            self.assertGreater(b.winfo_width(), more.winfo_width())
            self.assertTrue(0 <= row.winfo_width() - (more.winfo_x() + more.winfo_width()) <= 6, (aid, row.winfo_width(), more.winfo_x()))
            chips = "".join(c.cget("text") for c in card.chips.items)
            self.assertNotIn("待收", chips)                                                     # 下面那一塊就寫著
            self.assertNotIn("有新版", chips)
        self.assertGreater(len(seen), 2)
        day = w.cards["daybook"].art
        self.assertIn(w.today_words()["day"], [day.itemcget(i, "text") for i in day.find_withtag("live")])        # 日曆寫今天
        w.show_detail("yeephub")
        self.pump(6)
        self.assertIsNone(w.cards["yeephub"].open_btn)                                         # 它自己：只有「更多」
        self.assertTrue(w.cards["yeephub"].more_btn.winfo_ismapped())
        self.root.geometry("1500x860")                                                         # 變寬、變窄：跟著重算，不會掉到下一排
        self.pump(8)
        w.show_detail("magictool")
        self.root.geometry("900x700")
        self.pump(8)
        card = w.cards["magictool"]
        self.assertEqual(card.open_btn.winfo_y(), card.more_btn.winfo_y())

    def test_jumping_in_and_escape_out(self):
        """通知、指令面板說「看這個軟體」：右邊直接打開它；Esc 回去。"""
        w = self.win
        w.jump_to("magpie")
        self.pump()
        self.assertEqual((w.side_aid, bool(w.cards["magpie"].winfo_ismapped())), ("magpie", True))
        key = mock.Mock(keysym="Escape", char="", state=0, widget=w.wall.canvas)
        self.assertEqual(w.on_key(key), "break")
        self.assertIsNone(w.side_aid)
        self.assertNotEqual(w.on_key(key), "break")                                        # 已經在總覽：不搶 Esc

    def test_what_changed_opens_the_notes(self):
        w = self.win
        aid = next(r["aid"] for r in w.side_rows()[2] if r["kind"] == "ready")
        w.side.button(aid, "what").invoke()
        self.pump(6)
        self.assertEqual((w.notes_dlg.aid, w.notes_dlg.kind), (aid, "receive"))

    def test_check_button_cannot_run_twice(self):
        w = self.win
        with mock.patch.object(w, "start_refresh") as go:
            w.side.check.invoke()
            self.assertEqual(go.call_count, 1)

    def test_nothing_private_on_the_wall(self):
        """卡片上的個人數字、最近一筆不會寫在封面或右邊（那些只在點開的卡片裡）。"""
        shown = " ".join(self.side() + sum((self.texts(a) for a in self.win.wall.tiles), []))
        seen = 0
        for app in self.hub.apps():
            data = self.hub.card_data(app) or {}
            for _label, value, _tone in data.get("items") or []:
                seen += 1
                self.assertNotIn(str(value), shown, app["id"])
            if data.get("line"):
                self.assertNotIn(data["line"], shown)
        self.assertGreater(seen, 2)                                                        # 示範資料真的有數字可以比
        self.assertNotIn(self.d, shown)


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class NarrowTest(_WallCase):
    SIZE = "620x700"

    def test_the_panel_opens_over_the_covers_and_goes_away(self):
        w = self.win
        self.assertEqual(w.side_mode, "off")
        self.assertIn(w.side_btn, w.hdr_btns)
        self.assertIn("個更新", w.side_btn.cget("text"))
        w.side_btn.invoke()
        self.pump()
        self.assertEqual((w.side_mode, w.wall.winfo_ismapped()), ("over", False))
        self.assertIn("封面", w.side_btn.cget("text"))
        w.side_btn.invoke()
        self.pump()
        self.assertEqual((w.side_mode, bool(w.wall.winfo_ismapped())), ("off", True))
        w.show_detail("magpie")                                                            # 從封面看詳細：一樣打得開，看完回到封面
        self.pump()
        self.assertEqual(w.side_mode, "over")
        w.hide_detail()
        self.pump()
        self.assertEqual((w.side_mode, bool(w.wall.winfo_ismapped())), ("off", True))
        w.toggle_side()                                                                    # 從那一塊看詳細：看完回到那一塊
        w.show_detail("magpie")
        w.show_detail("magictool")
        w.hide_detail()
        self.pump()
        self.assertEqual((w.side_mode, w.side_aid), ("over", None))
        w.search.set("daybook")                                                            # 打開著就開始找：封面出來，看得到找到什麼
        self.pump()
        self.assertEqual((w.side_mode, list(w.wall.tiles)), ("off", ["daybook"]))
        w.toggle_side()                                                                    # 找到一半還是可以打開那一塊
        self.pump()
        self.assertEqual(w.side_mode, "over")
        w.toggle_side()
        w.search.set("")
        self.pump()
        self.assertEqual(w.side_mode, "off")
        self.root.geometry("1280x800")                                                     # 變寬：在旁邊，按鈕不見
        self.pump(6)
        self.assertEqual(w.side_mode, "beside")
        self.assertNotIn(w.side_btn, w.hdr_btns)
        self.root.geometry(self.SIZE)                                                      # 再縮窄：先看封面，不會一縮就被蓋住
        self.pump(6)
        self.assertEqual(w.side_mode, "off")

    def test_resizing_past_the_edge_lays_out_once(self):
        """從小視窗放大：先決定右邊那一塊在不在，封面只排一次（以前先排一次滿的、再排一次）。"""
        w, sizes = self.win, []
        orig = type(w.wall).arrange

        def arrange(wall):
            sizes.append(wall.size()[0])
            return orig(wall)
        with mock.patch.object(type(w.wall), "arrange", arrange):
            self.root.geometry("1400x860")
            self.pump(6)
        self.assertEqual(w.side_mode, "beside")
        self.assertEqual(len(set(sizes)), 1, sizes)


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class UserTest(_WallCase):
    OWNER = False

    def test_calm_when_up_to_date_and_no_owner_things(self):
        w = self.win
        self.assertIsNone(w.recv_btn)
        n, words, rows = w.side_rows()
        self.assertEqual(words, "個有新版")
        self.assertTrue(all(b[0] in ("update", "what", "more") for r in rows for b in r["btns"]))
        with mock.patch.object(w, "start_update") as go:
            w.side.button(rows[0]["aid"], "update").invoke()
            self.assertEqual(go.call_count, 1)
        for a in self.hub.apps():
            pub, _ = self.hub.store.get_cache(a["id"], "published")
            self.hub.store.put_cache(a["id"], "published", dict(pub, version="0.9.0"))
        w.refresh_cards()
        self.pump(6)
        self.assertEqual(w.side_mode, "off")                                               # 沒有事：右邊整塊收起來，封面排滿
        self.assertTrue(w.status.winfo_ismapped())

    def test_marks_next_to_the_title_and_search_words_fit(self):
        """專注中、展示模式：標題旁邊的小膠囊，按一下結束；搜尋框變窄時提示換短一點，不會切掉半個字。"""
        w = self.win
        w.focus_on(2)
        self.pump()
        self.assertIsInstance(w.focus_badge, self.gui.Btn)
        self.assertTrue(w.focus_badge.winfo_ismapped())
        w.focus_badge.invoke()
        self.pump()
        self.assertFalse(w.focus_active() or w.focus_badge.winfo_ismapped())
        for size in ("1280x700", "980x700", "760x700"):
            self.root.geometry(size)
            self.pump(5)
            for text in ("", "收更新：3/4 套用到你的資料夾並在你的電腦上測試，這一步最久"):
                if text:
                    w.show_flash(text, force=True)
                    self.assertTrue(until(self.root, lambda: abs(w.island.cur_w - w.island.target_w) < 1))
                box, ph = w.search_box, w.search_ph
                right = ph.winfo_rootx() + ph.winfo_reqwidth()
                if ph.cget("text") != w.SEARCH_WORDS[-1]:                                  # 最短的那句放不下就沒辦法了（字型缺中文的電腦）
                    self.assertLessEqual(right, box.winfo_rootx() + box.winfo_width(), (size, text))
                isl = w.header.bbox("island")
                if isl:
                    self.assertGreaterEqual(isl[0], box.winfo_x() + box.winfo_width(), (size, text))

    def test_first_time_tells_how_to_go_back(self):
        w = self.win
        self.assertFalse(w.tell_new_home())                                                # 示範、截圖不說
        root, self.hub.demo_root = self.hub.demo_root, None
        self.addCleanup(setattr, self.hub, "demo_root", root)
        self.hub.store.section("opens")["magpie"] = {"n": 1, "at": time.time()}
        self.assertTrue(w.tell_new_home())
        self.pump()
        self.assertIn("封面牆", w.notice_state["text"])
        self.assertFalse(w.tell_new_home())                                                # 只說一次
        next(b[1] for b in w.notice_state["buttons"] if b[0] == "換回卡片")()
        self.pump()
        self.assertEqual((w.home, w.wall, w.notice_state), ("cards", None, None))
        self.assertEqual(self.hub.ui_get("home"), "cards")
        w.build()
        self.assertEqual(w.home, "cards")                                                  # 記得住

    def test_first_open_after_many_versions(self):
        """v0.79.0：Yeep Hub 自己一次換了好幾版：第一次打開的那一句旁邊，看得到這次每一版多了什麼（從哪一版來的看動態）。"""
        w, hub = self.win, self.hub
        root, hub.demo_root = hub.demo_root, None
        self.addCleanup(setattr, hub, "demo_root", root)
        hub.store.section("opens")["magpie"] = {"n": 1, "at": time.time()}
        hub.store.put_cache("yeephub", "pending", None)
        hub.store.put_cache("yeephub", "published", {"version": "0.9.0", "notes": ["有自己的小視窗"], "history": [
            ["0.8.0", "2026-12-26", ["冰箱"]], ["0.7.0", "2026-12-26", ["封面牆"]], ["0.6.5", "2026-12-26", ["以前的"]]]})
        hub.log_event("receive", "yeephub", "收更新 v0.6.5：已發佈")
        hub.log_event("receive", "yeephub", "收更新 v0.9.0：已發佈")
        w.refresh_cards()
        self.assertTrue(w.tell_new_home())
        say = {b[0]: b[1] for b in w.notice_state["buttons"]}
        self.assertEqual(list(say), ["知道了", "這次多了什麼", "換回卡片"])
        say["這次多了什麼"]()
        self.pump()
        self.assertEqual([v for v, _d, _n in w.notes_dlg.vers], ["0.9.0", "0.8.0", "0.7.0"])
        self.assertIsNotNone(w.notice_state)                                              # 看完回來，那一句還在
        w.notes_dlg.close()

    def test_people_on_the_short_layouts_are_asked_once(self):
        """v0.76.0：以前自己換成精簡、列表的，首頁不會自己變——以前也完全沒說，更新了十版看起來跟沒更新一樣。"""
        w, hub = self.win, self.hub
        root, hub.demo_root = hub.demo_root, None
        self.addCleanup(setattr, hub, "demo_root", root)
        hub.store.section("opens")["magpie"] = {"n": 1, "at": time.time()}
        for layout, name in (("compact", "精簡"), ("list", "列表")):
            w.set_view_mode(layout)
            hub.store.section("ui").pop("home", None)                                      # 沒選過首頁（從舊版更新上來的）
            hub.ui_set("wall_told", None)
            w.build()
            self.assertEqual((w.home, w.view_mode()), ("cards", layout))
            self.assertTrue(w.tell_new_home())
            self.assertIn(f"你選過「{name}」", w.notice_state["text"])
            self.assertFalse(w.tell_new_home())
            say = {b[0]: b[1] for b in w.notice_state["buttons"]}
            say["看看封面牆"]()
            self.pump()
            self.assertIsNotNone(w.wall)
            say = {b[0]: b[1] for b in w.notice_state["buttons"]}
            self.assertEqual(list(say), ["留著", "看別的樣子", "換回" + name])
            say["換回" + name]()
            self.pump()
            self.assertEqual((w.view_mode(), w.notice_state), (layout, None))               # 換回去是原本那一種，不是卡片
        hub.ui_set("wall_told", None)
        self.assertFalse(w.tell_new_home())                                                # 自己從封面牆換回來的：看過了，不再問


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ManyTest(_WallCase):
    """以後軟體很多：看得到分類、搜尋，右邊不會變成一長串。"""
    EXTRA = 40

    def test_filters_search_and_short_lists(self):
        w = self.win
        self.assertEqual(len(w.wall.tiles), listed() + 40)
        self.assertTrue(w.filters.winfo_ismapped())
        chips = [b.cget("text") for b in w.filters.items]
        self.assertTrue(chips[0].startswith("全部"))
        rows = w.side_rows()[2]
        self.assertLessEqual(len([r for r in rows if r["kind"] == "update"]), w.UPDATES_MAX)
        more = next(b for r in rows for b in r.get("btns", ()) if b[0] == "more")
        self.assertIn("還有", more[1])
        more[3]()
        self.pump()
        self.assertGreater(len([r for r in w.side_rows()[2] if r["kind"] == "update"]), 20)
        gid = next(f for f in ("g:life", "g:lab") if any(a.get("group") == f[2:] for a in self.hub.apps()))
        w.set_filter(gid)
        self.pump()
        self.assertEqual({self.hub.app(i).get("group") for i in w.wall.tiles}, {gid[2:]})
        w.set_filter("all")
        w.search.set("magpie")
        self.pump()
        self.assertEqual(list(w.wall.tiles), ["magpie"])
        w.search.set("找不到的字zz")
        self.pump()
        self.assertTrue(w.wall.empty.winfo_ismapped() and not w.wall.tiles)
        w.search.set("")
        self.pump()
        self.assertEqual((len(w.wall.tiles), w.wall.empty), (listed() + 40, None))

    def test_short_window_leaves_the_room_to_the_covers(self):
        """很矮的視窗：分類那一排先不畫（字寬的電腦會排成好幾排，把封面擠到不見）；正在篩選時照樣畫，才取消得掉。"""
        w = self.win
        self.root.geometry("900x420")
        self.pump(6)
        self.assertFalse(w.filters.winfo_ismapped())
        self.assertGreater(w.wall.canvas.winfo_height(), 180)
        w.set_filter("g:lab")
        self.pump()
        self.assertTrue(w.filters.winfo_ismapped())
        w.set_filter("all")
        self.root.geometry(self.SIZE)
        self.pump(6)
        self.assertTrue(w.filters.winfo_ismapped())

    def test_only_what_is_on_screen_is_drawn_first(self):
        w = self.win.wall
        w._images.clear()
        for t in w.tiles.values():
            t.sig, t.drawn = None, False
        with mock.patch.object(type(w), "DRAW_S", 60):
            w.arrange()
        off = [t for t in w.tiles.values() if not w._on_screen(t)]
        self.assertTrue(off and not any(t.drawn for t in off))
        self.assertTrue(all(t.drawn for t in w.tiles.values() if w._on_screen(t)))
        self.assertTrue(until(self.root, lambda: all(t.drawn for t in w.tiles.values()), secs=30))


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class SwitchTest(_WallCase):
    """換樣子：封面牆和卡片之間換來換去，開著的小視窗、選好的東西都還在。"""

    def test_looks_window_shows_real_previews_and_stays_open(self):
        w = self.win
        dlg = w.on_looks()
        self.pump()
        self.assertEqual(set(dlg.homes), {k for k, _n in w.VIEW_MODES})
        self.assertTrue(dlg.homes["wall"].winfo_ismapped())
        dlg.pick_home("normal")
        self.pump()
        self.assertEqual((w.home, w.wall), ("cards", None))
        self.assertTrue(w.looks_dlg is not dlg and w.looks_dlg.top.winfo_exists())
        w.looks_dlg.pick_home("wall")
        self.pump()
        self.assertEqual((w.home, len(w.wall.tiles)), ("wall", listed()))
        w.looks_dlg.pick("dark")
        self.pump()
        self.assertEqual((w.theme, w.home), ("dark", "wall"))
        w.looks_dlg.close()

    def test_settings_window_comes_back_to_the_same_page(self):
        w = self.win
        dlg = w.open_settings()
        dlg.query.set("排法")
        self.pump()
        dlg._view("compact")
        self.pump()
        self.assertEqual(w.view_mode(), "compact")
        self.assertTrue(w.settings_dlg is not dlg and w.settings_dlg.top.winfo_exists())
        self.assertEqual(w.settings_dlg.query.get(), "排法")
        w.settings_dlg._view("wall")
        self.assertEqual(w.view_mode(), "wall")
        self.assertNotIn("shelf_recent", [r[0] for r in w.switch_rows()])                  # 封面牆上面沒有那一列，不列沒有用的開關
        w.settings_dlg.close()

    def test_people_who_chose_compact_or_list_keep_it(self):
        w = self.win
        for ui, want in (({"home": None, "compact": True}, "cards"), ({"home": None, "compact": False}, "wall"), ({"home": "cards"}, "cards")):
            for k, v in ui.items():
                self.hub.ui_set(k, v)
            w._load_view_prefs()
            self.assertEqual(w.home, want, ui)


if __name__ == "__main__":
    unittest.main()
