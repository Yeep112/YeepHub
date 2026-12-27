"""v0.62.0（使用者 2026-12-25「頁面刷新造成卡片需要重新載入、頁面放大縮小時的卡頓」）：只差幾個字的卡片不重做、
改大小時啟動磚留著、排好了才換過去。資料都是示範的。"""
import sys
import time
import unittest
from unittest import mock

from yeephub import demo, stillpaint
from tests.helpers import FakeWindows, strays, until

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class HoldTest(unittest.TestCase):
    """假的 Windows：看它叫了什麼。"""

    def setUp(self):
        self.calls = []
        fake = mock.Mock()
        fake.send.side_effect = lambda h, m, on, _l: self.calls.append(("draw", on))
        fake.cover.side_effect = lambda h: self.calls.append(("cover",)) or 77
        fake.redraw.side_effect = lambda *_a: self.calls.append(("redraw",))
        fake.destroy.side_effect = lambda h: self.calls.append(("lift", h))
        p = mock.patch.object(stillpaint, "_api", fake)
        p.start()
        self.addCleanup(p.stop)
        self.jobs = []
        self.w = mock.Mock()
        self.w.winfo_id.return_value = 5
        self.w.after.side_effect = lambda _ms, fn: self.jobs.append(fn) or "a"
        self.w.after_idle.side_effect = lambda fn: self.jobs.append(fn) or "i"
        self.hold = stillpaint.Hold(self.w)

    def run_jobs(self):
        while self.jobs:
            self.jobs.pop(0)()

    def test_nested_draws_once(self):
        with self.hold:
            with self.hold:
                pass
            self.assertEqual(self.calls, [("cover",), ("draw", 0)])
        self.assertEqual(self.calls[2:], [("draw", 1), ("redraw",)])
        self.run_jobs()
        self.assertEqual(self.calls[-1], ("lift", 77))
        self.assertIsNone(self.hold.top)

    def test_an_error_still_restores(self):
        with self.assertRaises(ValueError):
            with self.hold:
                raise ValueError
        self.run_jobs()
        self.assertIn(("draw", 1), self.calls)
        self.assertEqual(self.calls[-1], ("lift", 77))

    def test_back_to_back_keeps_the_first_picture(self):
        with self.hold:
            pass
        with self.hold:                             # 還沒拿掉又來一次：不要重拍畫到一半的
            pass
        self.assertEqual(self.calls.count(("cover",)), 1)
        self.w.after_cancel.assert_called()

    def test_hidden_window_is_left_alone(self):
        self.w.winfo_viewable.return_value = 0      # 藏在右下角：恢復時 Windows 會把它變成看得見
        with self.hold:
            pass
        self.assertEqual(self.calls, [])

    def test_no_windows_no_effect(self):
        with mock.patch.object(stillpaint, "_api", False), self.hold:
            pass
        self.assertEqual(self.calls, [])

    def test_waits_until_the_new_page_is_painted(self):
        """v0.88.0：說「畫好了」才拿掉；拿掉以前先叫 Windows 把剛放上去的畫完。"""
        answers = [False, False, True]
        hold = stillpaint.Hold(self.w, ready=lambda: answers.pop(0))
        with hold:
            pass
        self.calls.clear()
        while self.jobs and answers:
            self.assertEqual(self.calls, [])
            self.jobs.pop(0)()
        self.run_jobs()
        self.assertEqual(self.calls, [("redraw",), ("lift", 77)])

    def test_never_waits_forever(self):
        """一直說還沒好、中間又一直有別的重排：最多兩倍的時間就拿掉。"""
        clock = [100.0]
        with mock.patch.object(stillpaint.time, "monotonic", lambda: clock[0]):
            hold = stillpaint.Hold(self.w, ready=lambda: False, wait=1.0)
            rounds = 0
            with hold:
                pass
            while hold.top is not None:
                rounds += 1
                self.assertLess(rounds, 1000)
                clock[0] += 0.05
                if rounds % 5 == 0 and hold.job is not None:             # 又重排一次：接著用同一張
                    self.jobs.clear()
                    with hold:
                        pass
                self.jobs.pop(0)()
        self.assertLessEqual(clock[0], 102.2)
        self.assertEqual(self.calls.count(("cover",)), 1)


class _Win(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, self.d)
        self.addCleanup(gui.tk_scaling, gui.tk_scaling(96 / 72))
        self.root = tk.Tk()
        self.root.geometry("1000x700+0+0")
        self.win = gui.HubWindow(self.root, self.hub)
        self.addCleanup(self.shut)
        self.settle()
        self.view = self.hub.view
        self.drawn = []
        real = gui.Card._refresh
        p = mock.patch.object(gui.Card, "_refresh", autospec=True, side_effect=lambda c, v: (self.drawn.append(c.app["id"]), real(c, v))[1])
        p.start()
        self.addCleanup(p.stop)

    def shut(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def settle(self):
        self.gui._pump(self.root, 6)
        self.assertTrue(until(self.root, lambda: not self.win._even_job and not self.win._width_job
                              and not any(c.unfilled for c in self.win.cards.values()), settle=4))

    def change(self, aid, **kw):
        """這個軟體的 view 從現在起多了 kw。"""
        def view(app, *a, **k):
            v = self.view(app, *a, **k)
            if app["id"] == aid:
                v = dict(v, **{key: fn(v) if callable(fn) else fn for key, fn in kw.items()})
            return v
        self.hub.view = view

    def look(self, card):
        """卡片畫出來的樣子：每個元件的字和位置。"""
        x0, y0 = card.winfo_rootx(), card.winfo_rooty()
        return sorted((w.winfo_class(), str(w.cget("text")) if "text" in w.keys() else "", w.winfo_rootx() - x0, w.winfo_rooty() - y0,
                       w.winfo_width(), w.winfo_height()) for w in self.gui._descendants(card) if w.winfo_ismapped())

    def same_as_full(self, card):
        """只改字之後，要和整張重做一模一樣。"""
        self.settle()
        quick = self.look(card)
        card.refresh(self.hub.view(card.app))
        self.settle()
        self.assertEqual(quick, self.look(card))


@unittest.skipUnless(HAVE_TK, "沒有螢幕")
class PatchTest(_Win):
    def cloud(self, state, text):
        return lambda v: dict(v["pending"], ci_state=state, ci_text=text)

    def test_cloud_progress_only_changes_the_line(self):
        card = self.win.cards["magictool"]
        for mode in ("normal", "compact", "list"):
            self.win.set_view_mode(mode)
            self.change("magictool", pending=self.cloud("running", "還在跑：Mac"), can_receive=True, receive_note="會等它跑完")
            self.win.refresh_cards()
            self.settle()
            card = self.win.cards["magictool"]
            self.drawn.clear()
            # 跑完一項、全部跑完：按鈕一樣能按，只有字不一樣
            for state, text, note in (("running", "還在跑：Windows、Mac、Linux", "會等它跑完"), ("success", "全部通過", "")):
                self.change("magictool", pending=self.cloud(state, text), can_receive=True, receive_note=note)
                self.win.refresh_cards()
                self.assertEqual(self.drawn, [], (mode, state))
                self.assertEqual(card.receive_btn.tip or "", note if mode == "normal" else card.receive_btn.tip or "")
            if mode == "normal":
                self.assertIn("✓ 全部通過", card.pend_lbl.cget("text"))
            self.same_as_full(card)

    def test_what_needs_a_new_card_still_gets_one(self):
        self.change("magictool", pending=self.cloud("success", "全部通過"), can_receive=True, receive_note="")
        self.win.refresh_cards()
        for kw in ({"pending": self.cloud("failure", "沒有通過：Mac"), "can_receive": False, "receive_note": "雲端測試沒有通過，不能收"},
                   {"pending": lambda v: dict(v["pending"], version="9.9.9")}, {"running": True}, {"receive_busy": "資料夾那邊正在收"}):
            self.drawn.clear()
            self.change("magictool", **kw)
            self.win.refresh_cards()
            self.assertEqual(self.drawn, ["magictool"], kw)

    def test_time_passing_does_not_redraw_every_card(self):
        """以前每 10 分鐘全部的卡片一起重做一次，因為卡片上有「幾分鐘前」。"""
        now = time.time()
        self.change("magictool", data={"items": [("樣品", "18 片", "")], "line": "最近：P038", "updated": now - 5})
        self.win.refresh_cards()
        card = self.win.cards["magictool"]
        self.assertIn("剛剛", card.data_lbl.cget("text"))
        self.drawn.clear()
        with mock.patch.object(time, "time", return_value=now + 1200):
            self.win.refresh_cards()
            self.assertEqual(self.drawn, [])
            self.assertIn("20 分鐘前", card.data_lbl.cget("text"))

    def test_live_numbers_change_in_place(self):
        """切回視窗時軟體寫了新的數字：以前整張拆掉重做。"""
        def data(n, line="最近：P038", extra=()):
            return {"items": [("樣品", f"{n} 片", ""), ("本週蝕刻", "3 次", "")] + list(extra), "line": line, "updated": time.time()}
        self.change("magictool", data=data(18))
        self.win.refresh_cards()
        card = self.win.cards["magictool"]
        self.drawn.clear()
        self.change("magictool", data=data(12345, "最近：P041 蝕刻速率 2.1 nm/min"))
        with mock.patch.object(self.hub, "card_data_changed", side_effect=lambda app: app["id"] == "magictool"):
            self.assertEqual(self.win.refresh_data(), 1)
        self.assertEqual(self.drawn, [])
        texts = [t for _c, t, *_r in self.look(card)]
        self.assertIn("12345 片", texts)
        self.assertTrue([t for t in texts if t.startswith("最近：P041")])
        self.same_as_full(card)
        self.drawn.clear()
        self.change("magictool", data=data(1, extra=[("新的", "1", "")]))        # 多一格：要重做
        self.win.refresh_cards()
        self.assertEqual(self.drawn, ["magictool"])

    def test_switching_views_draws_each_card_once(self):
        for mode in ("compact", "list", "normal"):
            self.drawn.clear()
            self.win.set_view_mode(mode)
            self.assertEqual(sorted(self.drawn), sorted(self.win.cards), mode)


@unittest.skipUnless(HAVE_TK, "沒有螢幕")
class ResizeTest(_Win):
    def width(self, w):
        self.root.geometry(f"{w}x700")
        self.assertTrue(until(self.root, lambda: self.root.winfo_width() == w))
        self.win.settle()
        self.settle()

    def tiles(self):
        return [t for t in self.win._dock_order if t is not None]

    def test_tiles_stay_when_only_the_width_changes(self):
        # 雲端 Windows、Mac 的螢幕開不到 1700；沒有向量字型的 Linux 字特別寬，1000 還放不下第四塊
        small, wide = (900, 1700) if self.root.winfo_screenwidth() >= 1720 else (840, 1000)      # 820 以下標題換到上面：本來就整排重做
        self.width(small)
        few = self.tiles()
        self.width(wide)
        more = self.tiles()
        self.assertGreater(len(more), len(few))
        self.assertEqual(more[:len(few)], few)                      # 原本那幾塊還是同一塊，後面多的才新做
        self.assertEqual(len(self.win._dock_order), len(self.win.cards))
        self.width(small)
        self.assertEqual(self.tiles(), few)
        items = self.win._dock_row["flow"].items
        self.assertEqual(items[:len(few)], few)
        self.assertEqual(items[len(few)].cget("text"), f"＋{len(self.win.cards) - len(few)} 個")
        quick = self.look(self.win.dock)
        self.win._dock_drawn = None                                 # 整排重做：要一模一樣
        self.win.draw_dock()
        self.settle()
        self.assertEqual(quick, self.look(self.win.dock))

    def test_dragging_the_edge_ends_with_everything_done(self):
        """v0.73.0 修：拖曳改大小時記下來的工作裡，有的名字不是字串（一張卡片一個），停下來時整批失敗、後面的都沒做。"""
        done = []
        win = self.win
        win.resizing = True
        for key in ("width", ("fit", 1), "header", ("fit", 2)):
            self.assertTrue(win.defer(key, lambda k=key: done.append(k)))
        with mock.patch.object(win, "_apply_width", lambda: done.append("width!")):
            win.settle()
        self.assertEqual(done, ["width!", ("fit", 1), "header", ("fit", 2)])               # 寬度先，其他照順序，一個都沒少
        self.assertFalse(win.resizing or win._deferred)

    def test_work_left_by_something_that_is_gone_is_skipped(self):
        """換首頁、換顏色會整個畫面重做：舊畫面排著的工作不要再跑（以前會寫一筆錯誤）。"""
        win, bad = self.win, []
        self.root.report_callback_exception = lambda *a: bad.append(a[1])

        class Old(tk.Frame):
            def tick(self):
                bad.append(self.winfo_width())
        old, new = Old(self.root), Old(self.root)
        win._later(1, old.tick)
        win._later(1, new.tick)
        old.destroy()
        self.assertTrue(until(self.root, lambda: bad))
        self.settle()
        self.assertEqual(bad, [1])                                                       # 只有還在的那個跑了
        for mode in ("wall", "fridge", "wall", "normal"):
            win.set_view_mode(mode)
            win.refresh_cards()
        self.settle()
        self.assertEqual(bad, [1])
        new.destroy()

    def test_every_small_window_is_closed_before_the_screen_is_rebuilt(self):
        """小視窗跟著主畫面一起被拆掉：先好好關掉（取消排著的工作、下次按得開）。新的小視窗要列進 DIALOGS。"""
        import re
        from pathlib import Path
        src = "".join(p.read_text(encoding="utf-8") for p in (Path(__file__).resolve().parent.parent / "yeephub").glob("gui*.py"))
        names = set(re.findall(r'attr="(\w+)"', src))
        self.assertTrue({"ai_dlg", "cover_dlg"} <= names)
        self.assertEqual(names - set(self.win.DIALOGS), set())
        self.win.on_ai()
        self.win.set_theme("dark" if self.win.theme != "dark" else "light")
        self.assertIsNone(self.win.ai_dlg)
        self.win.on_ai()
        self.assertTrue(self.win.ai_dlg.top.winfo_exists())
        self.win.ai_dlg.close()

    def test_narrow_and_pinned_still_right(self):
        self.win.pin("magpie")
        self.settle()
        for w in (700, 1000, 600, 900):                             # 標題換到上面：整排重做；釘選的那排一直在
            self.width(w)
            quick = self.look(self.win.dock)
            kinds = {k: len(v) for k, v in self.win.shelf_tiles.items()}
            self.win._dock_drawn = None
            self.win.draw_dock()
            self.settle()
            self.assertEqual(quick, self.look(self.win.dock), w)
            self.assertEqual(kinds, {k: len(v) for k, v in self.win.shelf_tiles.items()})

    def test_one_pass_and_nothing_left_to_do(self):
        """出來的時候就排好了：沒有排著的換行、對齊，不會晚一點再跳一下。"""
        for mode in ("normal", "compact", "list"):
            self.win.set_view_mode(mode)
            self.assertFalse(self.win._even_job or self.win._header_job, mode)
            before = {a: (c.winfo_x(), c.winfo_y(), c.winfo_width(), c.winfo_height()) for a, c in self.win.cards.items()}
            self.settle()
            self.assertEqual(before, {a: (c.winfo_x(), c.winfo_y(), c.winfo_width(), c.winfo_height()) for a, c in self.win.cards.items()}, mode)

    def swap_calls(self, change):
        """假的 Windows 系統函式：換外觀、換首頁的時候依序叫了什麼。"""
        calls, build = [], self.gui.HubWindow._build
        fake = mock.Mock()
        fake.cover.side_effect = lambda h: calls.append(("cover", h)) or 9
        fake.send.side_effect = lambda h, _m, on, _l: calls.append(("draw", h, on))
        fake.destroy.side_effect = lambda _h: calls.append(("lift", self.win._painted()))
        with mock.patch.object(stillpaint, "_api", fake), \
                mock.patch.object(self.gui.HubWindow, "_build", lambda w, f: (calls.append(("build",)), build(w, f), calls.append(("built",)))[1]):
            change()
            self.assertNotIn("lift", [c[0] for c in calls], "還沒畫好就拿掉了")
            self.assertTrue(until(self.root, lambda: all(h is None or h.top is None for h in (self.win._whole, self.win._hold))))
        return calls

    def test_a_new_look_comes_in_one_go(self):
        """v0.88.0：先蓋著原本的樣子、停止畫，全部換好、看得到的都畫好了，那一張才拿掉；中間不會又拍一張（底下還沒畫好）。"""
        me = self.root.winfo_id()
        for change in (lambda: self.win.set_theme("dark"), lambda: self.win.set_view_mode("wall"), lambda: self.win.set_theme("light"),
                       lambda: self.win.set_view_mode("fridge"), lambda: self.win.set_view_mode("normal")):
            calls = self.swap_calls(change)
            first = calls.index(("lift", True))                                               # 拿掉的時候真的都畫好了
            self.assertEqual(calls[:3], [("cover", me), ("draw", me, 0), ("build",)])
            self.assertLess(calls.index(("built",)), calls.index(("draw", me, 1)))
            self.assertEqual([c for c in calls[:first] if c[0] == "cover"], [("cover", me)])

    def test_details_come_in_one_go(self):
        """封面牆右邊換成某個軟體、換另一個、回去：也是整塊一次換過去（以前舊的先不見、空一下、新的才出來）。"""
        self.win.set_view_mode("wall")
        self.assertTrue(until(self.root, self.win._painted))
        me = self.root.winfo_id()
        a, b = [x for x in self.win.cards][:2]
        for change in (lambda: self.win.show_detail(a), lambda: self.win.show_detail(b), self.win.hide_detail):
            calls = self.swap_calls(change)
            self.assertEqual([c for c in calls if c[0] in ("cover", "lift")], [("cover", me), ("lift", True)])

    def test_every_page_gets_painted(self):
        """「畫好了」在每一種首頁、每一張詳細都等得到：等不到的話，每按一次都要等滿一秒才換過去。"""
        for size in ("1280x860", "720x560"):
            self.root.geometry(size)
            for mode in ("wall", "fridge", "normal", "compact", "list"):
                self.win.set_view_mode(mode)
                self.assertTrue(until(self.root, self.win._painted, secs=10), (size, mode))
                for aid in list(self.win.cards) if self.win.wall is not None else ():
                    self.win.show_detail(aid)
                    self.assertTrue(until(self.root, self.win._painted, secs=10, settle=0), (size, mode, aid))
                    self.win.hide_detail()
                self.assertTrue(until(self.root, self.win._painted, secs=10), (size, mode))

    def test_the_look_window_stays_where_it_is(self):
        """v0.89.0：在「換樣子」裡點顏色、點首頁：那個視窗留在原地、裡面換成新的（以前關掉再開，中間 0.3 秒看不到它）。"""
        tops = lambda: [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)]
        dlg = self.win.on_looks()
        self.settle()
        dlg.canvas.yview_moveto(0.2)
        top, geo, y = dlg.top, dlg.top.geometry(), round(dlg.canvas.yview()[0], 2)
        for change in (lambda d: d.pick("dark"), lambda d: d.pick_home("wall"), lambda d: d.pick("light"), lambda d: d.pick_home("normal"),
                       lambda d: d.pick_home("list")):
            old = self.win.looks_dlg
            change(old)
            new = self.win.looks_dlg
            self.assertIsNot(new, old)
            self.assertIs(new.top, top)
            self.assertEqual(tops(), [top])
            self.assertIsNone(self.win.spare_top)
            self.assertEqual((new.top.cget("bg"), new.canvas.cget("bg")), (self.win.t["surface"],) * 2)                # 裡面真的是新的樣子
            self.assertTrue(until(self.root, lambda: self.gui.unmapped(top) == 0))
            self.assertEqual(strays(self.root), ([], []))
            self.assertAlmostEqual(new.canvas.yview()[0], y, delta=0.12)
        self.assertEqual(top.geometry(), geo)
        self.assertTrue(top.bind("<Escape>"))
        self.root.tk.call(top.protocol("WM_DELETE_WINDOW"))                                                          # 按 ✕ 關掉的是現在的這一個
        self.settle()
        self.assertEqual((tops(), self.win.looks_dlg), ([], None))

    def test_the_look_window_is_covered_while_it_changes(self):
        """小視窗和主視窗各蓋一張，兩邊都好了才拿掉。"""
        fake = FakeWindows()
        with mock.patch.object(stillpaint, "_api", fake):
            dlg = self.win.on_looks()
            self.settle()
            dlg.pick("dark")
            self.assertEqual(len(fake.on), 2)
            self.assertTrue(until(self.root, lambda: not fake.on, secs=5))
            self.win.looks_dlg.close()

    def test_nothing_is_left_when_changing_fails(self):
        dlg = self.win.on_looks()
        with mock.patch.object(self.win, "set_theme", side_effect=RuntimeError("x")), self.assertRaises(RuntimeError):
            dlg.pick("dark")
        self.assertEqual((self.win.looks_dlg, self.win.spare_top), (None, None))
        self.assertFalse([w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)])
        self.assertIsNotNone(self.win.on_looks())                                                                 # 再按一次照樣打得開
        self.win.looks_dlg.close()

    def test_squeezed_out_pieces_are_not_waited_for(self):
        """視窗太矮，右邊那一塊被擠到沒有位置：永遠不會出現的不等（v0.88.0 每按一次都要等滿一秒）。"""
        counts = [5, 3, 3, 3, 2, 2, 2, 2, 2, 2]
        ready = self.gui.Settled(lambda: counts.pop(0))
        self.assertEqual([ready() for _ in range(9)], [False] * 8 + [True])
        self.win.set_view_mode("wall")
        self.root.geometry("760x420")
        self.settle()
        self.win.show_detail("magictool")
        self.win.notice.grid(row=1, column=0, sticky="ew")
        tall = tk.Label(self.win.notice)
        tall.grid()
        for lines in range(4, 60, 4):                                    # 提醒越來越長，直到右邊那一塊被擠到沒有位置（每種系統的字高不一樣）
            tall.configure(text="提醒\n" * lines)
            self.settle()
            if self.win._missing():
                break
        self.assertGreater(self.win._missing(), 0)
        looks = []                                                       # 數看了幾次，不量幾秒：雲端的 Mac 忙的時候看一次就要很久（v0.90.2 在那裡 0.69 秒，沒過）
        self.assertTrue(until(self.root, lambda: (looks.append(1), self.win._painted())[1], secs=3))
        self.assertLess(len(looks), 30)

    def test_dragging_the_window_away_lifts_it(self):
        """換到一半視窗被拖走：蓋著的那張不會跟著走，馬上拿掉。"""
        fake = mock.Mock()
        fake.cover.side_effect = lambda _h: 9
        with mock.patch.object(stillpaint, "_api", fake), mock.patch.object(self.gui.HubWindow, "_painted", lambda _w: False):
            self.win.set_theme("dark")
            self.assertEqual(self.win._whole.top, 9)
            self.win._on_root_conf(self.gui._Ev(self.root, self.root.winfo_width(), self.root.winfo_height()))      # 沒動：照舊蓋著
            self.assertEqual(self.win._whole.top, 9)
            with mock.patch.object(self.gui.HubWindow, "_spot", lambda _w: (500, 400, 1000, 700)):
                self.win._on_root_conf(self.gui._Ev(self.root, self.root.winfo_width(), self.root.winfo_height()))
            self.assertIsNone(self.win._whole.top)
        fake.destroy.assert_called_once_with(9)

    @unittest.skipUnless(sys.platform.startswith("win"), "只有 Windows")
    def test_real_windows_swaps_the_whole_window(self):
        import ctypes
        seen, build = [], self.gui.HubWindow._build
        visible = ctypes.windll.user32.IsWindowVisible
        with mock.patch.object(self.gui.HubWindow, "_build", lambda w, f: (build(w, f), seen.append((w._whole.top, visible(w._whole.top or 0))))[0]):
            self.win.set_theme("dark")
        self.assertTrue(seen[0][0] and seen[0][1], seen)                                       # 重建的時候真的蓋著一張
        self.assertTrue(until(self.root, lambda: self.win._whole.top is None))
        self.assertFalse(ctypes.windll.user32.IsWindow(seen[0][0]))                            # 真的拿掉了
        self.assertTrue(visible(self.root.winfo_id()))

    @unittest.skipUnless(sys.platform.startswith("win"), "只有 Windows")
    def test_real_windows_comes_back(self):
        import ctypes
        c = self.win.scroll.canvas
        self.assertTrue(stillpaint.api())
        for broken in (False, True):
            try:
                with self.win.still():
                    if broken:
                        raise tk.TclError("x")
            except tk.TclError:
                pass
            self.assertTrue(until(self.root, lambda: self.win._hold.top is None))
            self.assertTrue(ctypes.windll.user32.IsWindowVisible(c.winfo_id()))


if __name__ == "__main__":
    unittest.main()
