"""v0.61.0（使用者 2026-12-25「1～7都做」）：精簡排法一格一格、一個畫面看完；卡片只留現在該做的一件事；
「開啟」一律主色；提示不蓋住按鈕；標題列的數字不重複；樣品一次全部打開。資料都是示範的。"""
import unittest
from unittest import mock

from yeephub import demo
from tests.helpers import until

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class _Win(unittest.TestCase):
    OWNER = True
    SIZE = "1100x760"            # 預設的視窗大小

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=self.OWNER)
        self.addCleanup(demo.cleanup, self.d)
        self.addCleanup(gui.tk_scaling, gui.tk_scaling(96 / 72))      # 一律在 100% 量（這裡寫的像素是 100% 的）；用完設回去
        self.root = tk.Tk()
        self.root.geometry(self.SIZE + "+0+0")
        self.win = gui.HubWindow(self.root, self.hub)
        self.addCleanup(self.shut)
        self.settle()

    def shut(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def roomy(self):
        """視窗真的開到要的大小了嗎。雲端的 Windows、Mac 螢幕小，開不到 1100 寬：
        那裡只測不看像素的部分，「1100 寬排三欄、一個畫面看完」由 Linux（雲端和 Claude 這邊）測。"""
        self.root.update_idletasks()
        return self.root.winfo_width() >= 1100 and self.root.winfo_height() >= 760 and self.win.ui_scale() == 1.0

    def settle(self):
        self.gui._pump(self.root, 6)
        self.assertTrue(until(self.root, lambda: not self.win._even_job and not any(c.unfilled for c in self.win.cards.values()),
                              settle=4))

    def texts(self, card, mapped=True):
        return [str(w.cget("text")) for w in self.gui._descendants(card)
                if w.winfo_class() == "Label" and (w.winfo_ismapped() or not mapped)]

    def btns(self, card):
        return [w for w in self.gui._descendants(card) if isinstance(w, self.gui.Btn) and w.winfo_ismapped()]


@unittest.skipUnless(HAVE_TK, "沒有螢幕")
class TileTest(_Win):
    def compact(self):
        self.win.set_view_mode("compact")
        self.settle()

    def test_three_columns_and_everything_on_one_screen(self):
        """以前：預設的視窗只排一欄，8 個軟體要捲 4.9 個畫面，比卡片排法還長。"""
        win = self.win
        cards_h = win.scroll.inner.winfo_reqheight()
        self.compact()
        self.assertEqual(self.gui.columns_for(1100 - 2 * self.gui.PAD, True), 3)       # 預設的視窗寬度、100%：三欄
        self.assertEqual(self.gui.columns_for(1100 - 2 * self.gui.PAD, True), self.gui.columns_for(1100 - 2 * self.gui.PAD, False))
        cols = win.columns()
        if self.roomy():
            self.assertEqual(cols, 3)
        rows = {}
        for c in win.cards.values():
            rows.setdefault(c.winfo_rooty(), set()).add(c.winfo_height())
        self.assertEqual(len(rows), -(-len(win.cards) // cols))
        self.assertFalse([h for h in rows.values() if len(h) != 1], rows)              # 同一列一樣高
        self.assertLess(win.scroll.inner.winfo_reqheight(), cards_h / 2)
        if self.roomy() and max(max(h) for h in rows.values()) <= win.ROW_FIT["compact"] - self.gui.GAP:     # 字特別寬的電腦按鈕會換行，那就不比
            bottom = max(c.winfo_rooty() + c.winfo_height() for c in win.cards.values())
            self.assertLessEqual(bottom, win.scroll.winfo_rooty() + win.scroll.winfo_height())     # 不用捲就看得到全部
        self.assertFalse([s for s in win.sections.values() if s["head"].winfo_ismapped()])    # 不分組：沒有分組標題
        self.assertEqual([a["id"] for _g, _l, apps in win.groups()[0] for a in apps],
                         [a["id"] for a in sorted(win.ordered(), key=lambda a: [g["id"] for g in self.hub.cfg["hub"]["groups"]].index(
                             a["group"]))])                                             # 順序還是照分組
        win.set_view_mode("normal")
        self.settle()
        self.assertTrue([s for s in win.sections.values() if s["head"].winfo_ismapped()])

    def test_a_tile_is_open_then_the_one_thing_to_do(self):
        self.compact()
        for aid, card in self.win.cards.items():
            v = card.v
            words = [str(b.cget("text")) for b in self.btns(card.actions)]
            self.assertFalse(card.body.winfo_ismapped(), aid)
            if card.open_btn is not None:
                self.assertEqual(words[0], "▶ 開啟", aid)                              # 每一格同一個位置
            self.assertEqual(words[-2:], ["⋯", "▾"], aid)
            both = self.gui.has_pending(v) and self.gui.card_status(v) == "update"
            if both:                                                                  # 兩件都有：收得了先收，收不了先更新
                self.assertIn("收更新" if v.get("can_receive") else "更新", words, aid)
                self.assertNotIn("更新" if v.get("can_receive") else "收更新", words, aid)
            self.assertEqual(len({b.winfo_reqheight() for b in self.btns(card.actions)}), 1, aid)      # 一樣高：怎麼換行都不會差幾個像素
            if "收更新" in words:                                                    # 字會變長的先留好寬度
                self.assertGreaterEqual(card.receive_btn.winfo_reqwidth(), card.receive_btn._font.measure("收更新中 9/9"))

    def test_open_one_tile_and_close_it(self):
        self.compact()
        win, card = self.win, self.win.cards["magictool"]
        short = card.winfo_height()
        other = self.win.cards["lowtempanalysis"]
        card.fold_btn.invoke()
        self.settle()
        card = win.cards["magictool"]
        self.assertTrue(card.tile_open and card.body.winfo_ismapped())
        self.assertGreater(card.winfo_height(), short + 100)
        self.assertLessEqual(other.winfo_height(), short)                              # 隔壁那一格不跟著變高
        self.assertIn("▴ 收起", [str(b.cget("text")) for b in self.btns(card)])
        self.assertFalse(card.top.winfo_ismapped())                                    # 點開也沒有截圖
        ev = mock.Mock(widget=card.chips)
        card._tile_click(ev)                                                           # 點空白的地方也可以收起來
        self.settle()
        self.assertFalse(card.tile_open)
        self.assertEqual(card.winfo_height(), short)
        card._tile_click(mock.Mock(widget=card.title_lbl))                             # 名字是拿來拖的：不算
        self.assertFalse(card.tile_open)
        card.toggle_tile()
        win.set_view_mode("list")                                                      # 換排法：都收回去
        self.settle()
        self.assertFalse(win.cards["magictool"].tile_open)
        win.cards["magictool"].toggle_tile()                                           # 列表、卡片排法沒有這回事
        self.assertFalse(win.cards["magictool"].tile_open)

    def test_today_row_goes_away_when_everything_fits(self):
        win = self.win
        self.assertFalse(win.all_fit())                                                # 卡片排法：要捲，「今天」留著
        self.assertTrue(win.dock.winfo_ismapped() and win.shelf_tiles)
        self.compact()
        if not self.roomy():                                                           # 螢幕小、視窗開不大：一列當成很矮，後面照樣測
            p = mock.patch.dict(win.ROW_FIT, {"compact": 20})
            p.start()
            self.addCleanup(p.stop)
            win.draw_dock()
            self.settle()
        self.assertTrue(win.all_fit())
        self.assertEqual(win.dock_rows(), [])
        self.assertFalse(win.dock.winfo_ismapped())
        win.search.set("magic")                                                        # 打字找東西：上面不會跟著變
        self.gui._pump(self.root, 4)
        self.assertEqual(win.dock_rows(), [])
        win.search.set("")
        win.pin("magictool")                                                           # 自己釘的照舊有
        self.settle()
        self.assertEqual([k for k, _t, _i in win.dock_rows()], ["pins"])
        self.assertTrue(win.dock.winfo_ismapped())
        win.unpin("magictool")
        self.root.geometry("1100x430+0+0")                                             # 視窗變矮、放不下了：回來
        self.assertTrue(until(self.root, lambda: self.root.winfo_height() == 430))
        win.settle()
        self.settle()
        self.assertFalse(win.all_fit())
        self.assertTrue(win.dock.winfo_ismapped())


@unittest.skipUnless(HAVE_TK, "沒有螢幕")
class CardTest(_Win):
    def test_one_thing_to_do_per_card(self):
        """以前：有新版、待收兩大塊都展開，一張卡片 650 px、最多 8 個可以按的地方。"""
        win = self.win
        for aid, card in win.cards.items():
            v = card.v
            both = self.gui.has_pending(v) and self.gui.card_status(v) == "update" and not v["dev_folder"]
            words = self.texts(card)
            self.assertEqual(card.one_block(v), "receive" if both else None, aid)
            if both:                                                                  # 待收那一塊照舊（原因、複製給那個對話都在）
                self.assertTrue(card.pend_panel is not None and card.pend_panel.winfo_ismapped(), aid)
                line = [w for w in words if w.startswith(f"另外有新版 v{v['published']['version']}")]
                self.assertEqual(len(line), 1, aid)
                if v.get("download_size"):                                             # 要多大、多久照樣先說（使用者 2026-12-13）
                    self.assertIn("下載", line[0], aid)
                self.assertFalse([w for w in words if w.startswith("有新版　v")], aid)
                self.assertEqual(card.update_btn.kind, "ghost")
                more = [it[1] if it[0] == "sub" else it[0] for it in card.more_items() if it]    # 稍後、先不要這一版、暫停 1 週還在：在「更多」
                for want in ("稍後再提醒", "先不要這一版", "暫停更新 1 週"):
                    self.assertTrue([m for m in more if want in m], (aid, want))
                if not v.get("can_receive"):                                           # 收不了的原因照樣看得到（第 77 條）
                    self.assertIn("複製給那個對話", words, aid)
            else:
                self.assertFalse([it for it in card.more_items() if it and "稍後再提醒" in it[0]], aid)
            self.assertLessEqual(sum(1 for w in words if w.startswith("▾")), 1, aid)   # 一張只有一個展開
            self.assertFalse([w for w in words if "條說明" in w or "個重點" in w], aid)
            self.assertLessEqual(len(self.btns(card)), 7, aid)
        card = win.cards["magictool"]
        self.assertEqual(card.update_btn.command, card.on_update)                      # 那一行字後面的「更新」是真的能按

    def test_one_line_still_says_what_is_waiting(self):
        win, hub = self.win, self.hub
        card = win.cards["magpie"]
        self.assertEqual(card.one_block(card.v), "receive")
        hub.store.section("staged")["magpie"] = {"version": "0.5.4", "zip": ""}
        card.refresh(hub.view(card.app))
        self.settle()
        self.assertIn("另外有新版 v0.5.4 已經下載好：下次從這裡按「開啟」時先更新再開", self.texts(win.cards["magpie"]))
        hub.set_install_on_close("magpie", "0.5.4")
        card.refresh(hub.view(card.app))
        self.settle()
        self.assertIn("另外有新版 v0.5.4 已經下載好：你關掉 Magpie 之後會在背景自動裝好", self.texts(win.cards["magpie"]))

    def test_same_words_for_what_changed(self):
        only_update = next(c for c in self.win.cards.values() if self.gui.card_status(c.v) == "update" and not self.gui.has_pending(c.v))
        self.assertIn(only_update.WHAT_OPEN, self.texts(only_update))
        with_pending = self.win.cards["magictool"]
        self.assertIn(with_pending.WHAT_OPEN, self.texts(with_pending))
        next(b for b in self.btns(with_pending) if b.cget("text") == with_pending.WHAT_OPEN).invoke()
        self.settle()
        self.assertIn("▴ 收起", self.texts(self.win.cards["magictool"]))

    def test_open_is_always_the_theme_colour(self):
        """以前用軟體自己的顏色：Inspectr 是灰的，看起來像不能按。"""
        looks = set()
        for mode in ("normal", "compact", "list"):
            self.win.set_view_mode(mode)
            self.settle()
            for aid, card in self.win.cards.items():
                if card.open_btn is not None:
                    self.assertIsNone(card.open_btn.color, aid)
                    self.assertEqual(card.open_btn.kind, "primary")
                    looks.add(card.open_btn.look(False, False)[0])
        self.assertEqual(len(looks), 1, looks)
        self.assertNotEqual(len({a.get("color") for a in self.hub.apps()}), 1)          # 軟體的顏色還在（圖示、上緣那條線）

    def test_tip_waits_and_sits_above(self):
        win = self.win
        card = next(c for c in win.cards.values() if c.app.get("plain") and c.app.get("tagline"))
        card.TIP_WAIT_MS = 60
        card.tag_lbl.event_generate("<Enter>")
        self.gui._pump(self.root, 1)
        self.assertIsNone(win._tip.top)                                               # 滑鼠只是經過：不跳出來
        self.assertTrue(until(self.root, lambda: win._tip.top is not None))
        win.root.update_idletasks()
        self.assertLessEqual(win._tip.top.winfo_rooty() + win._tip.top.winfo_reqheight(), card.tag_lbl.winfo_rooty())    # 在字的上面
        self.assertLess(win._tip.top.winfo_rooty(), card.open_btn.winfo_rooty())                                         # 沒有蓋到「開啟」
        card.tag_lbl.event_generate("<Leave>")
        self.gui._pump(self.root, 1)
        self.assertIsNone(win._tip.top)
        card.tag_lbl.event_generate("<Enter>")                                        # 還沒出現就離開：不會晚一點才冒出來
        card.tag_lbl.event_generate("<Leave>")
        self.assertFalse(until(self.root, lambda: win._tip.top is not None, secs=0.3))
        off = next(b for c in win.cards.values() for b in self.btns(c) if b.instate(["disabled"]) and b.reason)
        off._click()                                                                  # 灰掉的按鈕的原因照舊馬上出現、在下面
        self.assertIsNotNone(win._tip.top)


@unittest.skipUnless(HAVE_TK, "沒有螢幕")
class HeaderTest(_Win):
    def test_numbers_are_not_said_twice(self):
        win = self.win
        ok, fix = win.ready_count()
        self.assertTrue(ok and fix)
        self.assertEqual(win.recv_btn.cget("text"), f"⇩ 收更新 {ok}")
        self.assertIn(str(fix), win.recv_btn.tip)
        chips = [str(b.cget("text")) for b in win.filters.items if isinstance(b, self.gui.Btn)]
        self.assertTrue([c for c in chips if c.startswith("有新版")] and [c for c in chips if c.startswith("等你收")])
        self.assertTrue(win.island.quiet() and win.island.hidden)                     # 寬的視窗：那顆膠囊不畫
        self.assertFalse(win.header.find_withtag("island"))
        self.assertGreater(win.search_box.winfo_width(), win.header.winfo_width() - 80)      # 搜尋框用整排
        tall, first = int(win.header.cget("height")), min(c.winfo_rooty() for c in win.cards.values())
        win.show_flash("下載 Magic Tool 中，還要一下子；這句話故意寫得很長很長很長很長很長", force=True)      # 有話要說：出現，在搜尋框右邊
        self.assertTrue(until(self.root, lambda: not win.island.hidden
                              and win.search_box.winfo_width() < win.header.winfo_width() - 120))
        self.assertTrue(win.header.find_withtag("island"))
        self.gui._pump(self.root, 4)
        self.assertEqual(int(win.header.cget("height")), tall)                        # 再長的話標題列也不變高
        self.assertEqual(min(c.winfo_rooty() for c in win.cards.values()), first)     # 下面的卡片一格都不動

    def test_narrow_window_keeps_its_line(self):
        """窄的視窗那顆膠囊自己佔一列：照舊畫。要是藏起來，一有事情要說整頁就會往下跳。"""
        win = self.win
        self.root.geometry("560x700+0+0")
        self.assertTrue(until(self.root, lambda: self.root.winfo_width() == 560))
        win.settle()
        self.gui._pump(self.root, 8)
        self.assertTrue(until(self.root, lambda: not win._header_job))
        self.assertTrue(win.island.quiet())
        self.assertFalse(win.island.hidden)
        self.assertTrue(win.header.find_withtag("island"))
        search_y = win.search_box.winfo_rooty()
        self.assertGreater(search_y, win.island.box()[3] + win.header.winfo_rooty() - 4)      # 膠囊在上面、搜尋框在下面，和以前一樣
        # （窄的視窗標題列多高本來就跟著那句話的長短變，這一版沒有動它；記在 worklog「還沒做完」）

    def test_nothing_to_do_is_still_said(self):
        view = self.hub.view
        self.hub.view = lambda app, *a, **k: dict(view(app, *a, **k), update=False, pending=None, can_receive=False)
        with mock.patch.object(self.gui, "card_status", return_value="latest"):
            lines = self.win.island_lines()
        self.assertNotEqual(lines[0][0], "quiet")
        self.assertIn("沒有等你收的", lines[0][1])


@unittest.skipUnless(HAVE_TK, "沒有螢幕")
class SampleTest(_Win):
    def test_open_everywhere_is_the_last_row(self):
        win = self.win
        items = win.palette_sample_items("P038")
        self.assertIn("全部打開", items[-1]["text"])
        self.assertNotIn("全部打開", items[0]["text"])                                  # 直接按 Enter 還是只開第一個
        ids = [a["id"] for a in self.hub.apps() if "sample" in (a.get("accepts") or [])]
        self.assertGreater(len(ids), 2)
        for a in ids:
            self.assertIn(self.hub.app(a)["name"], items[-1]["text"])
        later, sent = [], []
        with mock.patch.object(win, "_later", side_effect=lambda ms, fn: later.append((ms, fn))), \
                mock.patch.object(win, "handoff", side_effect=lambda frm, to, ctx: sent.append((frm, to, ctx))):
            items[-1]["run"]()
            self.assertEqual([ms for ms, _f in later], [i * win.SET_GAP_MS for i in range(len(ids))])     # 一個一個來
            for _ms, fn in later:
                fn()
        self.assertEqual(sent, [(None, a, {"sample": "P038"}) for a in ids])            # 只有編號

    def test_only_installed_ones(self):
        win = self.win
        view = self.hub.view
        self.hub.view = lambda app, *a, **k: dict(view(app, *a, **k), is_installed=app["id"] == "magictool")
        win.refresh_cards()
        for c in win.cards.values():
            c.v = self.hub.view(c.app)
        self.assertFalse([it for it in win.palette_sample_items("P038") if "全部打開" in it["text"]])    # 只裝了一個：不用這一列


if __name__ == "__main__":
    unittest.main()
