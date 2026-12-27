"""首頁的排法（卡片／精簡／列表）、分組收合、空白狀態、標題列、卡片的狀態點和訊息、方向鍵、搜尋。

從 test_v0150、test_v0180、test_v0230、test_v0240、test_v0260、test_v0300、test_v0320 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import unittest
from unittest import mock

from yeephub import demo
from yeephub.yeep_core import yeepmsg

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class PureTest(unittest.TestCase):
    def test_geometry(self):
        from yeephub import gui
        self.assertEqual(gui.parse_geometry("640x480+100+80"), (640, 480, 100, 80))
        self.assertEqual(gui.parse_geometry("640x480+-20+80"), (640, 480, -20, 80))
        self.assertIsNone(gui.parse_geometry("abc"))
        self.assertEqual(gui.fit_geometry("640x480+100+80", 1920, 1080), "640x480+100+80")
        self.assertEqual(gui.fit_geometry("640x480+3000+80", 1920, 1080), "640x480+1280+80")   # 拔掉外接螢幕：拉回來
        self.assertEqual(gui.fit_geometry("3000x2000+0+0", 1366, 768), "1366x728+0+0")
        self.assertEqual(gui.fit_geometry("100x100+-50+-50", 1366, 768), "380x260+0+0")
        self.assertIsNone(gui.fit_geometry(None, 1366, 768))

    def test_group_title(self):
        from yeephub import gui
        apps = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
        with mock.patch.object(gui, "card_status", side_effect=lambda v: v["s"]), \
                mock.patch.object(gui, "has_pending", side_effect=lambda v: v["p"]):
            views = {"a": {"s": "update", "p": True}, "b": {"s": "latest", "p": False}, "c": {"s": "latest", "p": False}}
            self.assertEqual(gui.group_title("量測", apps, views, False), "▾ 量測　3")
            self.assertEqual(gui.group_title("量測", apps, views, True), "▸ 量測　3 個、1 個有新版")
            self.assertEqual(gui.group_title("量測", apps, views, True, owner=True), "▸ 量測　3 個、1 個有新版、1 個等你收")


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ViewModeTest(unittest.TestCase):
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

    def test_the_bottom_line_wraps_after_a_new_look(self):
        """最下面那一行（離線、檢查過的時間）：換外觀、換首頁之後是新的，也要跟著視窗寬度換行，不能右邊被切掉（v0.90.0）。"""
        self.root.geometry("640x640")
        self.gui._pump(self.root, 6)
        self.win.show_status({"*": "離線中，連上網路再自動檢查；這一句特別長，在這麼窄的視窗裡一定要換行才放得下"})
        for change in (lambda: self.win.set_theme("dark"), lambda: self.win.set_view_mode("list"), lambda: self.win.set_theme("korean")):
            change()
            self.gui._pump(self.root, 6)
            self.assertLessEqual(self.win.status.winfo_reqwidth(), self.root.winfo_width())
            self.assertIn("離線中", self.win.status.cget("text"))

    def test_view_modes(self):
        win, g = self.win, self.gui
        self.assertEqual(win.view_mode(), "normal")
        win.toggle_view()
        self.assertEqual((win.view_mode(), win.compact, win.list_mode), ("compact", True, False))
        win.toggle_view()
        g._pump(self.root, 4)
        self.assertEqual((win.view_mode(), win.columns()), ("list", 1))
        self.assertTrue(self.hub.ui_get("list") and self.hub.ui_get("compact"))
        card = next(c for c in win.cards.values() if c.app.get("role") != "hub")
        self.assertFalse(card.actions.winfo_ismapped())                      # 按鈕在名字右邊那一格
        side = [w for w in card.side.winfo_children() if isinstance(w, g.Btn)]
        self.assertGreaterEqual(len(side), 2)
        self.assertEqual(sum(1 for b in side if b.kind in ("primary", "owner")), 1)   # 只有一顆主要按鈕
        self.assertFalse(card.tag_lbl.winfo_ismapped())
        win.set_view_mode("normal")
        g._pump(self.root, 4)
        self.assertEqual(win.view_mode(), "normal")
        self.assertTrue(card.actions.winfo_ismapped())
        self.assertFalse(card.side.winfo_children())
        win.set_view_mode("list")
        win.toggle_view()                                                    # 繞一圈回到第一種：封面牆（v0.67.0）
        self.assertEqual((win.view_mode(), win.home), ("wall", "wall"))
        self.assertIsNotNone(win.wall)
        win.toggle_view()
        self.assertEqual((win.view_mode(), type(win.wall)), ("fridge", g.Fridge))      # v0.69.0
        win.toggle_view()
        self.assertEqual((win.view_mode(), win.wall), ("normal", None))

    def test_one_main_button(self):
        win, g = self.win, self.gui
        for card in win.cards.values():
            btns = [w for w in g._descendants(card.actions) if isinstance(w, g.Btn)]
            main = card.main_action()
            if main == "update" and card.open_btn is not None:
                self.assertEqual(card.open_btn.kind, "primary", card.app["id"])   # v0.50.0：裝好的一律「開啟」最顯眼
                # v0.61.0：也有待收的那幾張，「更新」縮成一行字後面的小按鈕
                self.assertEqual(card.update_btn.kind, "ghost" if card.one_block(card.v) == "receive" else "soft")
                self.assertIsNone(card.open_btn.color)                             # 一律外觀的主色
            self.assertLessEqual(sum(1 for b in btns if b.kind == "primary"), 1, card.app["id"])

    def test_buttons_right_under_the_description(self):
        card = next(iter(self.win.cards.values()))
        # v0.50.0：按鈕改放在說明的正下方（不用捲到底找），多的空間留在最下面
        self.assertEqual(int(card.grid_rowconfigure(7)["weight"]), 1)
        self.assertLess(int(card.actions.grid_info()["row"]), int(card.body.grid_info()["row"]))
        self.assertGreater(int(card.actions.grid_info()["row"]), int(card.tag_lbl.grid_info()["row"]))

    def test_groups_fold(self):
        win, g = self.win, self.gui
        gid, sec = next(iter(win.sections.items()))
        n_cards = len(win.cards)
        self.assertTrue(sec["head"].cget("text").startswith("▾"))
        win.toggle_group(gid)
        g._pump(self.root, 3)
        self.assertTrue(sec["head"].cget("text").startswith("▸"))
        self.assertIn("個", sec["head"].cget("text"))
        self.assertFalse(sec["grid"].winfo_ismapped())
        self.assertEqual(self.hub.ui_get("groups_closed"), [gid])           # 記住
        self.assertEqual(len(win.cards), n_cards)                            # 卡片還在（收更新、跳過去都找得到）
        aid = next(a for a, c in win.cards.items() if c.master is sec["grid"])
        win.jump_to(aid)                                                     # 跳到收起來那一組的卡片：自己展開
        g._pump(self.root, 3)
        self.assertEqual(self.hub.ui_get("groups_closed"), [])
        self.assertTrue(sec["grid"].winfo_ismapped())

    def test_empty_state(self):
        win, g = self.win, self.gui
        win.search.set("zzzz不存在")
        g._pump(self.root, 3)
        self.assertTrue(win.empty.winfo_ismapped())
        self.assertIn("找不到「zzzz不存在」", win.empty_lbl.cget("text"))
        btns = [w for w in win.empty_btns.winfo_children() if isinstance(w, g.Btn)]
        self.assertEqual(btns[0].cget("text"), "清除搜尋")
        btns[0].invoke()
        g._pump(self.root, 3)
        self.assertFalse(win.empty.winfo_ismapped())
        win.filter = "update"
        with mock.patch.object(win, "groups", return_value=([], {})):
            self.assertEqual(win.empty_state()[0], "軟體都是最新版")
            win.filter = "receive"
            self.assertEqual(win.empty_state()[0], "沒有等你收的新版")
            win.filter = "all"
            for word, says in (("有新版", "軟體都是最新版"), ("待收", "沒有等你收的新版"), ("還沒裝", "全部都裝好了")):      # 打字找狀態（v0.76.0）
                win.search.set(word)
                title, _sub, btns = win.empty_state()
                self.assertEqual(title, says)
                self.assertEqual(btns[-1][0], "清除搜尋")
                self.assertNotIn("找不到", title)
        win.search.set("")
        win.filter = "all"

    def test_follow_system_theme(self):
        win = self.win
        dark = [False]
        win.dark_probe = lambda: dark[0]
        win.set_theme("auto")
        self.assertEqual((win.theme_pref, win.theme, self.hub.ui_get("theme")), ("auto", "light", "auto"))
        self.assertFalse(win.follow_system_theme())
        dark[0] = True
        self.assertTrue(win.follow_system_theme())                           # Windows 換成深色：跟著換
        self.assertEqual(win.theme, "dark")
        win.set_theme("korean")
        dark[0] = False
        self.assertFalse(win.follow_system_theme())                          # 自己選了外觀：不跟
        self.assertEqual(win.theme, "korean")

    def test_letter_icon(self):
        g = self.gui
        ic = g.letter_icon(self.root, "magpie", "#3366cc", 36, "#ffffff")
        self.assertEqual((ic.letter, int(ic.cget("width"))), ("M", 36))
        self.assertEqual(g.letter_icon(self.root, "", "#ffee88", 28, "#ffffff").letter, "?")

    def test_button_reason_progress_ring(self):
        win, g = self.win, self.gui
        b = g.Btn(self.root, win, "收更新", kind="owner")
        b.grid()
        g._pump(self.root, 2)
        b.off("雲端測試還在跑，跑完就能收")
        self.assertTrue(b.instate(["disabled"]))
        b._enter()
        self.assertEqual(win._tip.text, "雲端測試還在跑，跑完就能收")
        self.assertIsNotNone(win._tip.top)
        b._leave()
        self.assertIsNone(win._tip.top)
        b._click()                                                           # 點一下也看得到
        self.assertIsNotNone(win._tip.top)
        win.hide_tip()
        # 進度
        b.set_progress(42, "收更新中 2/4")
        self.assertEqual((b.cget("text"), round(b.progress_pct)), ("收更新中 2/4", 42))
        b.set_progress(None)
        self.assertEqual((b.cget("text"), b._bar), ("收更新", None))
        # 焦點框：大小不變
        g._pump(self.root, 2)
        w0, h0 = b.winfo_reqwidth(), b.winfo_reqheight()
        b.ring(True)
        self.assertTrue(b._ring)
        self.assertEqual((b.winfo_reqwidth(), b.winfo_reqheight()), (w0, h0))
        b.ring(False)
        self.assertFalse(b._ring)
        b.destroy()


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class TallFrameTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)

    def tearDown(self):
        try:
            self.win.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        for a in ("lowtempanalysis", "inspectr"):
            yeepmsg.take(a)
        yeepmsg.forget_taken()
        yeepmsg.clear_prefs()
        demo.cleanup(self.d)

    def test_tall_frames_and_card_width_before_layout(self):
        gui, win = self.gui, self.win
        if self.root.tk.call("tk", "windowingsystem") == "x11":
            self.assertEqual(str(win.scroll.inner.cget("bg")), "")                # X11：不開跟捲動區一樣大的 pixmap
        else:
            self.assertEqual(str(win.scroll.inner.cget("bg")), win.t["bg"])
        win.scroll.canvas.winfo_width = lambda: 1                                # 還沒排好
        win.root.winfo_width = lambda: 1
        self.assertGreaterEqual(win.card_width(), gui.MIN_CARD)


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class WheelTest(unittest.TestCase):
    """v0.23.1：在小視窗裡滾滑鼠，主視窗不能跟著捲（使用者 2026-12-17 的影片）。"""

    def test_wheel_in_dialog_does_not_scroll_main(self):
        from yeephub import gui
        hub, d = demo.make(owner_mode=False, extra=20)
        self.addCleanup(demo.cleanup, d)
        root = tk.Tk()
        root.geometry("900x500")
        win = gui.HubWindow(root, hub)
        self.addCleanup(lambda: (win.close() if not win._closed else None, root.destroy()))
        gui._pump(root, 6)
        sf = win.scroll
        moved = []
        sf._scroll = lambda n: moved.append(n)
        top = tk.Toplevel(root)
        txt = tk.Text(top)
        txt.pack()
        gui._pump(root, 2)

        class Ev:
            delta = -120
        ev = Ev()
        ev.widget = txt
        self.assertFalse(sf._mine(ev))
        ev.widget = str(txt)                       # Tk 有時候給的是元件名字
        self.assertFalse(sf._mine(ev))
        ev.widget = sf.canvas
        self.assertTrue(sf._mine(ev))
        txt.event_generate("<Button-5>")           # 在小視窗裡滾：主視窗不動
        gui._pump(root, 1)
        self.assertEqual(moved, [])
        sf.canvas.event_generate("<Button-5>")     # 在主視窗裡滾：照常捲
        gui._pump(root, 1)
        self.assertEqual(moved, [3])
        ev.widget = "no.such.widget"
        self.assertFalse(sf._mine(ev))
        top.destroy()


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class HomeTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
        self.root = tk.Tk()
        self.root.geometry("1280x800")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_today_row_dedup(self):
        rows = self.win.dock_rows()
        keys = [k for k, _t, _i in rows]
        self.assertEqual(keys[-1], "pins")
        if "today" in keys:
            items = rows[0][2]
            ids = [a["id"] for a, _s, _k in items]
            self.assertEqual(len(ids), len(set(ids)))                     # 同一個軟體只出現一次
            kinds = [k for _a, _s, k in items]
            self.assertEqual(kinds, sorted(kinds, key=lambda k: k != "updates"))   # 有新版的排前面

    def test_update_note_is_count(self):
        for app in self.hub.apps():
            note = self.win.update_highlight(app)
            if note:
                self.assertRegex(note, r"^\d+ 條說明$")

    def test_update_block_one_line(self):
        card = next(c for c in self.win.cards.values() if c.update_btn is not None)
        self.assertFalse(card.notes_open)
        texts = []

        def walk(w):
            for c in w.winfo_children():
                try:
                    texts.append(str(c.cget("text")))
                except tk.TclError:
                    pass
                walk(c)
        walk(card)
        self.assertNotIn("先不要這一版", texts)                         # 收進 ▾
        self.assertEqual([t for t, _f in card.update_menu_items()], ["稍後", "先不要這一版", "暫停更新 1 週"])
        card.toggle_notes()
        self.gui._pump(self.root, 3)
        texts.clear()
        walk(card)
        self.assertIn("先不要這一版", texts)                            # 展開：照舊排出來
        self.assertIn("▴ 收起", texts)
        self.assertTrue(any(t.startswith("下載 ") for t in texts))

    def test_dark_header(self):
        self.assertNotEqual(self.gui.THEMES["dark"]["glass"].lower(), "#ffffff")
        self.win.set_theme("dark")
        self.gui._pump(self.root, 4)
        self.assertEqual(self.win.search_entry.cget("bg"), self.gui.THEMES["dark"]["field"])
        self.win.set_theme("light")
        self.gui._pump(self.root, 4)
        self.assertNotEqual(self.win.island.BG.lower(), "#ffffff")              # v0.50.0：比標題列深一點，不是一整塊白
        self.win.set_theme("anime")
        self.gui._pump(self.root, 4)
        self.assertEqual(self.win.island.BG, self.gui.THEMES["anime"]["glass"])

    def test_filters_actions_ghost(self):
        kinds = {b.cget("text"): b.kind for b in self.win.filters.winfo_children() if hasattr(b, "kind")}
        self.assertEqual(kinds.get("◷ 版本紀錄"), "ghost")
        self.assertTrue(self.win.health_btn.cget("text").startswith("♥ 體檢"))


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class LazyShotsTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1280x800")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_lazy_shots(self):
        img = self.win.img
        self.assertEqual(img.blank(480, 300).width(), 480)
        self.assertIs(img.blank(480, 300), img.blank(480, 300))
        shot = next((c.shot_path for c in self.win.cards.values() if c.shot_path), None)
        if shot:
            self.assertEqual(img.best_size(shot, 500, 400), (480, 300))
            self.assertIsNone(img.best_size(shot, 300, 200))
        self.gui._pump(self.root, 6)
        self.win._lazy_shots()
        for card in self.win.cards.values():
            if getattr(card, "_shot_waiting", False):
                self.assertFalse(self.win.shot_in_view(card))      # 還在等的一定在畫面外
        self.win.scroll.canvas.yview_moveto(1.0)
        self.gui._pump(self.root, 6)
        self.win._lazy_shots()
        self.gui._pump(self.root, 2)
        for card in self.win.cards.values():
            if getattr(card, "_shot_waiting", False):
                self.assertFalse(self.win.shot_in_view(card))


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class SearchAndMessageTest(unittest.TestCase):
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

    def test_search_status_words(self):
        win, hub = self.win, self.hub
        views = {a["id"]: (a, hub.view(a)) for a in hub.apps()}
        for word, test in (("待收", lambda v: self.gui.has_pending(v)), ("有新版", lambda v: self.gui.card_status(v) == "update"),
                           ("沒裝", lambda v: not v["is_installed"]), ("已安裝", lambda v: bool(v["is_installed"]))):
            win.search.set(word)
            got = {aid for aid, (a, v) in views.items() if win.matches(a, v)}
            self.assertEqual(got, {aid for aid, (a, v) in views.items() if test(v)}, word)
        win.search.set("magic")                              # 一般的字照舊找名字
        self.assertEqual({aid for aid, (a, v) in views.items() if win.matches(a, v)}, {"magictool"})
        win.search.set("")

    def test_card_message_settles(self):
        card = next(iter(self.win.cards.values()))
        card.say("收更新完成，花了 1 分 20 秒（收更新視窗還開著，看完可以關掉）\n第二行")
        self.assertIsNotNone(card._msg_job)
        self.assertTrue(card.settle_msg())
        self.assertNotIn("\n", card.msg.cget("text"))
        self.assertLessEqual(len(card.msg.cget("text")), 40)
        card.say("x")
        card.busy = True
        self.assertFalse(card.settle_msg())                             # 還在跑的不動
        card.busy = False
        card.say("")
        self.assertIsNone(card._msg_job)


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class CardStateTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1280x800")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_dot_states(self):
        g = self.gui
        base = {"dev_folder": False, "website_only": False, "is_installed": True, "update": False, "skipped": None,
                "owner": True, "hidden": False, "published": {"version": "1"}}
        self.assertEqual(g.dot_state(dict(base)), "ok")
        self.assertEqual(g.dot_state(dict(base, update=True, published={"version": "2"})), "update")
        pend = {"version": "9", "ci_state": "success"}
        self.assertEqual(g.dot_state(dict(base, pending=pend, can_receive=True)), "receive")
        self.assertEqual(g.dot_state(dict(base, pending=pend, can_receive=False)), "fix")
        self.assertEqual(g.dot_state(dict(base, pending=dict(pend, ci_state="running"), can_receive=False)), "ok")
        self.assertEqual(g.dot_state(dict(base, ahead=True)), "fix")
        self.assertEqual(g.dot_state(dict(base, ahead=True, just_published={"version": "1"})), "ok")
        self.assertIsNone(g.dot_state(dict(base, is_installed=False)))
        self.assertIsNone(g.dot_state(dict(base, published=None)))            # 還沒查過：不畫
        for card in self.win.cards.values():                   # 每張卡片的點和資料對得上；沒裝的不畫
            self.assertEqual(card.dot_state, g.dot_state(card.v))
            self.assertEqual(card.dot_color is not None, card.dot_state is not None)
        self.assertTrue({c.dot_state for c in self.win.cards.values()} & {"receive", "update"})

    def test_arrow_keys(self):
        win, g = self.win, self.gui
        rows = win.kb_cards()
        self.assertGreaterEqual(len(rows), 3)
        ids = [c.app["id"] for _y, _x, c in rows]
        self.assertEqual(win.kb_move("Right"), ids[0])          # 第一次按：選第一張
        self.assertEqual(win.kb_move("Right"), ids[1])
        self.assertEqual(win.kb_move("Left"), ids[0])
        self.assertEqual(win.kb_move("Left"), ids[0])           # 到頭了：不動
        first = win.cards[ids[0]]
        self.assertEqual(first.cget("highlightbackground"), win.t["accent"])
        down = win.kb_move("Down")
        if down != ids[0]:                                       # 有下一列：換到那一列、原來那張外框恢復
            self.assertGreater(win.cards[down].winfo_rooty(), first.winfo_rooty())
            self.assertEqual(first.cget("highlightbackground"), win.t["border"])
            self.assertEqual(win.kb_move("Up"), ids[0])
        card = win.cards[win.kb_aid]
        hits = []
        if card.open_btn is not None:
            card.open_btn.command = lambda: hits.append("open")
            card.open_btn.state(["!disabled"])
            self.assertEqual(win.kb_act("Return"), "Return")
            self.assertEqual(hits, ["open"])
        self.assertIsNone(win.kb_act("u") if card.update_btn is None else None)
        win.kb_act("Escape")
        self.assertIsNone(win.kb_aid)
        self.assertIsNone(win.kb_act("Return"))                  # 沒選卡片：Enter 不做事

        class Ev:
            keysym, char, state = "Right", "", 0
        ev = Ev()
        ev.widget = win.search_entry if hasattr(win, "search_entry") else tk.Entry(self.root)
        self.assertIsNone(win.on_key(ev))                        # 在輸入框裡：方向鍵照舊移動游標
        ev.widget = self.root
        self.assertEqual(win.on_key(ev), "break")
        self.assertIsNotNone(win.kb_aid)
        del g

    def test_changed_only_skips_unchanged_cards(self):
        win, hub = self.win, self.hub
        win.refresh_cards(changed_only=True)                     # 第一次：記下每張卡片的樣子
        drawn = []
        for aid, card in win.cards.items():
            orig = card.refresh
            card.refresh = lambda v, aid=aid, orig=orig: (drawn.append(aid), orig(v))[1]
        win.refresh_cards(changed_only=True)
        self.assertEqual(drawn, [])                              # 什麼都沒變：一張都不重畫
        aid = next(a for a, c in win.cards.items() if c.v.get("pending"))
        pend, _ = hub.store.get_cache(aid, "pending")
        hub.store.put_cache(aid, "pending", dict(pend, version="77.0.0"))
        win.refresh_cards(changed_only=True)
        self.assertEqual(drawn, [aid])                           # 只重畫變了的那一張
        del drawn[:]
        win.refresh_cards()
        self.assertEqual(drawn, [])                              # v0.56.0：按「檢查更新」也一樣，沒變的不重畫


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class FirstScreenTest(unittest.TestCase):
    """換外觀先畫看得到的卡片（v0.53.0）：38 個軟體時 0.52 → 0.32 秒看得到新樣子，其他的接著畫。"""

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False, extra=30)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.d)

    def test_visible_first_then_all(self):
        win = self.win
        self.assertFalse([c for c in win.cards.values() if c.unfilled])           # 剛打開時照舊一次畫完
        order = [a["id"] for g in win.groups()[0] for a in g[2]]
        calls = []
        real = self.hub._view
        self.hub._view = lambda app: (calls.append(app["id"]), real(app))[1]
        win.set_theme("dark")
        n = len(calls)
        left = [a for a in order if win.cards[a].unfilled]
        self.assertTrue(0 < len(left) < len(order))
        self.assertEqual(left, order[-len(left):])                                # 沒畫的是最下面那幾張
        self.assertLessEqual(n, 2 * len(win.cards), "同一次重畫，每個軟體的資料最多算一兩次")
        self.assertIsNone(self.hub._views)                                       # 出來就丟掉：下一次一定是新的
        self.assertTrue(all(c.v for c in win.cards.values()))
        late = win.cards[left[-1]]
        late.refresh(self.hub.view(late.app))                                    # 還沒輪到就被動到：直接畫好
        self.assertFalse(late.unfilled)
        for _ in range(200):
            self.gui._pump(self.root, 1)
            if not any(c.unfilled for c in win.cards.values()):
                break
        self.assertFalse([a for a in order if win.cards[a].unfilled])
        self.assertTrue(all(c.actions.items for c in win.cards.values()))

    def test_second_change_while_filling(self):
        win = self.win
        win.set_theme("dark")
        win.set_theme("anime")                                                   # 還在畫就再換：不會卡住、不會少畫
        for _ in range(200):
            self.gui._pump(self.root, 1)
            if not any(c.unfilled for c in win.cards.values()):
                break
        self.assertFalse([c for c in win.cards.values() if c.unfilled])
        self.assertEqual(win._cols, win.columns())


if __name__ == "__main__":
    unittest.main()
