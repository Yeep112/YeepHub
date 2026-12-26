"""畫面停頓的紀錄（v0.61.0，使用者 2026-12-25）：記什麼、什麼時候記、誰看得到。
只記程式裡的動作名稱、次數、毫秒；只在視窗在前面時跑；AI 連線和匯出的文字裡都沒有。"""
import functools
import json
import unittest
from unittest import mock

from yeephub import __version__, demo, stalls
from yeephub.ai import tools as TL

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class _Thing:
    command = None

    def work(self):
        pass

    def _release(self, e=None):
        pass


class NameTest(unittest.TestCase):
    def test_names_are_code_names_only(self):
        t = _Thing()
        self.assertEqual(stalls.name_of(t.work), "_Thing.work")
        self.assertEqual(stalls.name_of(functools.partial(t.work)), "_Thing.work")

        def wrapper():
            pass
        wrapper.__wrapped__ = t.work                       # HubWindow._later 包的那一層
        self.assertEqual(stalls.name_of(wrapper), "_Thing.work")
        t.command = t.work                                 # 按鈕：寫它做的事
        self.assertEqual(stalls.name_of(t._release), "_Thing.work")
        got = stalls.name_of(lambda: None)
        self.assertRegex(got, r"^NameTest\.test_names_are_code_names_only（test_stalls\.py:\d+）$")      # 只有檔名，沒有資料夾
        self.assertEqual(stalls.name_of(None), "")
        self.assertLessEqual(len(stalls.name_of(type("長" * 200, (), {"__call__": lambda s: 0})())), 80)

    def test_friendly(self):
        self.assertEqual(stalls.friendly("HubWindow.set_theme"), "換外觀")
        self.assertEqual(stalls.friendly("Card.toggle_tile"), "展開、收起一格")
        self.assertEqual(stalls.friendly("Card.沒有列的"), "Card.沒有列的")
        self.assertEqual(stalls.friendly(stalls.REDRAW), stalls.REDRAW)


class StoreTest(unittest.TestCase):
    def test_counts_and_worst(self):
        data = {}
        stalls.add(data, "1.0", "A.a", 120)
        stalls.add(data, "1.0", "A.a", 300)
        stalls.add(data, "1.0", "B.b", 150)
        self.assertEqual(data, {"version": "1.0", "kinds": {"A.a": [2, 300], "B.b": [1, 150]}})
        st = stalls.stats(data, "1.0")
        self.assertEqual((st["n"], st["worst"], st["rows"]), (3, 300, [("A.a", 2, 300), ("B.b", 1, 150)]))
        self.assertNotIn("time", json.dumps(data))                       # 沒有時間、沒有是哪個軟體

    def test_new_version_starts_over(self):
        data = stalls.add({}, "1.0", "A.a", 120)
        self.assertIsNone(stalls.stats(data, "1.1"))
        stalls.add(data, "1.1", "B.b", 110)
        self.assertEqual(list(data["kinds"]), ["B.b"])
        self.assertIsNone(stalls.stats({}, "1.1"))
        self.assertIsNone(stalls.stats("壞掉的", "1.1"))
        self.assertIsNone(stalls.stats({"version": "1.1", "kinds": {"x": "壞"}}, "1.1"))

    def test_does_not_grow_forever(self):
        data = {}
        for i in range(stalls.MAX_KINDS + 25):
            stalls.add(data, "1.0", f"K{i}", 100 + i)
        self.assertEqual(len(data["kinds"]), stalls.MAX_KINDS + 1)
        self.assertEqual(data["kinds"][stalls.OTHER][0], 25)

    def test_text_for_claude(self):
        st = stalls.stats(stalls.add({}, "1.0", "A.a", 120), "1.0")
        text = stalls.text_for_claude("Yeep Hub", "1.0", st)
        self.assertIn("Yeep Hub v1.0", text)
        self.assertIn("- A.a：1 次，最久 120 毫秒", text)


class _Root:
    def __init__(self):
        self.jobs, self.cancelled = [], []

    def after(self, ms, fn):
        self.jobs.append((ms, fn))
        return len(self.jobs)

    def after_cancel(self, job):
        self.cancelled.append(job)


class RecorderTest(unittest.TestCase):
    def setUp(self):
        self.now, self.cpu, self.got = 100.0, 10.0, []
        self.root = _Root()
        self.rec = stalls.Recorder(self.root, lambda kind, ms: self.got.append((kind, ms)),
                                   clock=lambda: self.now, busy=lambda: self.cpu)
        self.addCleanup(self.rec.stop)
        self.rec.start()

    def beat(self, wall, cpu, top=None):
        self.now += wall
        self.cpu += cpu
        if top:
            stalls._state["top"] = top
        return self.rec.check()

    def test_on_time_is_not_a_stall(self):
        self.assertIsNone(self.beat(0.05, 0.001))
        self.assertIsNone(self.beat(0.13, 0.08))          # 晚了 0.08 秒：還沒到 0.1
        self.assertEqual(self.got, [])

    def test_busy_gap_is_recorded_with_the_longest_callback(self):
        t = _Thing()
        self.assertIsNotNone(self.beat(0.35, 0.28, top=(0.25, t.work)))
        self.assertEqual(self.got, [("_Thing.work", 300)])
        self.assertEqual(stalls._state["top"], (0.0, None))          # 下一段重新算
        self.beat(0.25, 0.2)                                           # 沒有哪個函式特別久：是畫面自己在重排
        self.assertEqual(self.got[-1], (stalls.REDRAW, 200))
        self.beat(0.25, 0.2, top=(0.005, t.work))                      # 最久的才 5 毫秒：不能怪它
        self.assertEqual(self.got[-1][0], stalls.REDRAW)

    def test_waiting_is_not_a_stall(self):
        self.assertIsNone(self.beat(2.0, 0.01))             # 跳出系統的對話框、電腦在忙別的：主程式沒在算
        self.assertIsNone(self.beat(40.0, 30.0))            # 電腦睡著、被暫停
        self.assertEqual(self.got, [])

    def test_a_failing_note_does_not_break_the_window(self):
        self.rec.note = mock.Mock(side_effect=RuntimeError("壞了"))
        self.assertIsNotNone(self.beat(0.4, 0.3))

    def test_start_and_stop(self):
        self.assertTrue(self.rec.running)
        self.assertIs(stalls._state["sink"], self.rec)
        self.assertEqual(self.root.jobs[0][0], stalls.BEAT_MS)
        self.rec.start()                                     # 叫兩次不會排兩個
        self.assertEqual(len(self.root.jobs), 1)
        self.root.jobs[0][1]()                               # 時間到：看一次、再排下一次
        self.assertEqual(len(self.root.jobs), 2)
        self.rec.stop()
        self.assertFalse(self.rec.running)
        self.assertIsNone(stalls._state["sink"])             # 停了以後每個函式不再計時
        self.assertEqual(self.root.cancelled, [2])
        self.rec.stop()


@unittest.skipUnless(HAVE_TK, "沒有螢幕")
class TimingTest(unittest.TestCase):
    def test_install_once_and_free_when_nobody_listens(self):
        stalls.install()
        first = tk.CallWrapper
        stalls.install()
        self.assertIs(tk.CallWrapper, first)
        self.assertTrue(first.yeep_timed)
        root = tk.Tk()
        self.addCleanup(root.destroy)
        calls = []
        w = tk.CallWrapper(lambda *a: calls.append(a) or "回傳", None, root)
        stalls._state.update(sink=None, top=(0.0, None))
        self.assertEqual(w("x"), "回傳")
        self.assertEqual(stalls._state["top"], (0.0, None))          # 沒有人在記：什麼都不留
        stalls._state.update(sink=object(), depth=0, top=(0.0, None))
        self.addCleanup(lambda: stalls._state.update(sink=None, depth=0, top=(0.0, None)))
        w("y")
        self.assertIs(stalls._state["top"][1], w.func)
        self.assertEqual(stalls._state["depth"], 0)
        self.assertEqual(calls, [("x",), ("y",)])

    def test_real_window_only_records_in_front(self):
        from yeephub import gui
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        root = tk.Tk()
        root.geometry("900x600+0+0")
        win = gui.HubWindow(root, hub)

        def shut():
            if not win._closed:
                win.close()
            try:
                root.destroy()
            except tk.TclError:
                pass
        self.addCleanup(shut)
        gui._pump(root, 3)
        with mock.patch.object(root, "focus_displayof", return_value=None):          # 不在前面：不跑
            win._live = True
            win.stalls_start()
            self.assertFalse(win.stalls.running)
        with mock.patch.object(root, "focus_displayof", return_value=root):
            win._live = False                                                         # 剛打開那一下：不算
            win.stalls_start()
            self.assertFalse(win.stalls.running)
            win._live = True
            with mock.patch.object(win, "hidden", return_value=True):
                win.stalls_start()
                self.assertFalse(win.stalls.running)
            win.stalls_start()
            self.assertTrue(win.stalls.running)
            win.stalls_pause()                                                        # 焦點還在自己的視窗：繼續
            self.assertTrue(win.stalls.running)
        with mock.patch.object(root, "focus_displayof", return_value=None):
            win.stalls_pause()                                                        # 切到別的程式：停
            self.assertFalse(win.stalls.running)
        with mock.patch.object(root, "focus_displayof", return_value=root):
            win.stalls_start()
            win.sleep()                                                               # 閒置：停
            self.assertFalse(win.stalls.running)
            win.sleeping = False
            win.stalls_start()
            with mock.patch.object(win, "bg_watch"):
                win.hide_to_background("tray")                                        # 藏到右下角：停
            self.assertFalse(win.stalls.running)
            root.deiconify()
            gui._pump(root, 2)
            win.stalls_start()
            self.assertTrue(win.stalls.running)
            win.close()
            self.assertFalse(win.stalls.running)
        self.assertIsNone(stalls._state["sink"])


class HubTest(unittest.TestCase):
    MARK = "祕密動作名稱Zq7"

    def setUp(self):
        self.hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)

    def test_kept_on_this_computer_and_cleared(self):
        hub = self.hub
        self.assertIsNone(hub.stall_stats())
        self.assertFalse([r for r in hub.health_ok() if r["name"] == "畫面停頓"])
        self.assertEqual(hub.stall_text(), "")
        hub.note_stall("HubWindow.set_theme", 340)
        hub.note_stall("HubWindow.set_theme", 180)
        hub.note_stall("Card.toggle_tile", 120)
        self.assertEqual(hub.stall_stats()["n"], 3)
        row = next(r for r in hub.health_ok() if r["name"] == "畫面停頓")
        self.assertIn("停了 3 次", row["text"])
        self.assertIn("換外觀 2 次", row["text"])
        self.assertIn("只存在這台電腦", row["text"])
        self.assertTrue(row["all"])
        self.assertIn("HubWindow.set_theme：2 次，最久 340 毫秒", row["copy"])
        self.assertIn(__version__, row["copy"])
        self.assertEqual(self.hub.store.data["stalls"]["version"], __version__)
        hub.note_stall("X.y", hub.STALL_LONG_MS + 5)                  # 有一次很久：那一行變成要注意的顏色
        self.assertFalse(next(r for r in hub.health_ok() if r["name"] == "畫面停頓")["all"])
        hub.clear_stalls()
        self.assertIsNone(hub.stall_stats())
        self.assertNotIn("stalls", hub.store.data)

    def test_does_not_write_the_file_every_time(self):
        hub = self.hub
        with mock.patch.object(hub.store, "save") as save:
            hub.note_stall("A.a", 150, now=1000)
            hub.note_stall("A.a", 150, now=1001)
            hub.note_stall("A.a", 150, now=1002)
            self.assertEqual(save.call_count, 1)
            hub.note_stall("A.a", 150, now=1000 + hub.STALL_SAVE_S)
            self.assertEqual(save.call_count, 2)

    def test_nothing_leaves_unless_the_user_copies_it(self):
        """AI 連線的每個「只看」工具、體檢、匯出的動態、回報的文字：都沒有（要給要先問使用者）。"""
        hub = self.hub
        hub.note_stall(self.MARK, 777)
        self.assertNotIn(self.MARK, json.dumps(hub.health(), ensure_ascii=False))
        for name in ("report_text", "activity_text", "ask_text"):
            fn = getattr(hub, name, None)
            if fn is None:
                continue
            try:
                text = fn()
            except TypeError:
                text = fn("yeephub")
            self.assertNotIn(self.MARK, json.dumps(text, ensure_ascii=False), name)
        for name, tool in sorted(TL.TOOLS.items()):
            if tool["perm"] != "read" or name == "check_updates":
                continue
            ctx = TL.OfflineCtx(hub)
            for k in ("hidden", "close_mode", "check_every", "check_label"):
                setattr(ctx.win, k, lambda *a: "x")
            args = {"app_id": "yeephub"} if "app_id" in (tool["schema"].get("required") or []) else {}
            got = json.dumps(tool["run"](ctx, args), ensure_ascii=False)
            self.assertNotIn(self.MARK, got, name)
            if name != "get_stalls":                                  # 它只會說「沒有開放」（v0.63.0，見 ShareTest）
                self.assertNotIn("畫面停頓", got, name)
        self.assertIn(self.MARK, hub.stall_text())                    # 使用者自己按「複製」才拿得到


class ShareTest(unittest.TestCase):
    """讓 Claude 讀這份紀錄（v0.63.0，使用者 2026-12-26 確認兩次）：預設關、只有使用者能開、24 小時自動關。"""
    MARK = "HubWindow.祕密動作記號"

    def setUp(self):
        self.hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        self.hub.note_stall(self.MARK, 777)

    def ask(self):
        return json.dumps(TL.TOOLS["get_stalls"]["run"](TL.OfflineCtx(self.hub), {}), ensure_ascii=False)

    def test_off_until_the_user_turns_it_on(self):
        hub = self.hub
        self.assertIsNone(hub.stall_share_until())
        got = self.ask()
        self.assertNotIn(self.MARK, got)
        self.assertNotIn("777", got)
        self.assertIn("沒有開放", got)
        hub.clear_stalls()
        self.assertEqual(self.ask(), got)                             # 有沒有紀錄也不說
        hub.note_stall(self.MARK, 777)
        hub.set_stall_share(True)
        self.assertIn("777", self.ask())
        self.assertEqual(hub.stall_read[1], 1)                        # 讀了幾次，使用者看得到
        hub.set_stall_share(False)
        self.assertNotIn("777", self.ask())

    def test_closes_by_itself(self):
        hub, now = self.hub, 1_800_000_000.0
        hub.set_stall_share(True, now)
        self.assertTrue(hub.stalls_for_ai(now + 23.9 * 3600))
        self.assertIsNone(hub.stalls_for_ai(now + 24 * 3600))
        self.assertIsNone(hub.stalls_for_ai(now - 3600))              # 時鐘往回調：不會變成開很久
        for bad in ("x", None, now + 10 ** 9, float("inf"), float("nan")):
            hub.ui_set("stalls_ai_until", bad)
            self.assertIsNone(hub.stalls_for_ai(now), bad)

    def test_only_what_was_promised(self):
        hub = self.hub
        hub.set_stall_share(True)
        got = TL.TOOLS["get_stalls"]["run"](TL.OfflineCtx(hub), {})[0]["text"]
        self.assertEqual(got, hub.stall_text())                       # 和按「複製」一模一樣，沒有多
        self.assertRegex(got, r"\A.+ v[\d.]+ 畫面停頓紀錄（[^\n]+）(\n- .+：\d+ 次，最久 \d+ 毫秒)+\Z")
        for a in hub.apps(include_hub=False):
            self.assertNotIn(a["name"], got)

    def test_ai_cannot_turn_it_on(self):
        import inspect
        src = inspect.getsource(TL)
        for word in ("set_stall_share", "stalls_ai_until", "open_stall_share", "stall_text", "stall_stats"):
            self.assertNotIn(word, src)
        self.assertNotIn("get_stalls", TL.OFFLINE_OK)                 # Yeep Hub 沒開就讀不到
        for name, tool in TL.TOOLS.items():
            if tool["perm"] == "read" and name != "check_updates":
                ctx = TL.OfflineCtx(self.hub)
                for k in ("hidden", "close_mode", "check_every", "check_label"):
                    setattr(ctx.win, k, lambda *a: "x")
                tool["run"](ctx, {"app_id": "yeephub"} if "app_id" in (tool["schema"].get("required") or []) else {})
        self.assertIsNone(self.hub.stall_share_until())

    def test_not_carried_to_another_computer(self):
        from yeephub import prefs
        self.assertNotIn("stalls_ai_until", prefs.UI_KEYS)


@unittest.skipUnless(HAVE_TK, "沒有螢幕")
class ShareDialogTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        self.root = tk.Tk()
        self.root.geometry("1100x760+0+0")
        self.win = gui.HubWindow(self.root, self.hub)

        def shut():
            if not self.win._closed:
                self.win.close()
            self.root.destroy()
        self.addCleanup(shut)
        gui._pump(self.root, 4)

    def words(self, dlg):
        return "\n".join(str(w.cget("text")) for w in self.gui._descendants(dlg.top) if "text" in w.keys())

    def test_guide_then_on_then_off(self):
        win, hub = self.win, self.hub
        health = win.open_health()
        next(b for b in self.gui._descendants(health.top) if isinstance(b, self.gui.Btn) and "讓 Claude 讀" in b.cget("text")).invoke()       # 收在「看細節」裡
        dlg = win.stall_dlg
        text = self.words(dlg)
        for part in (dlg.GIVES, dlg.NEVER, dlg.WHO, dlg.KEEPS, "打開 AI 連線", "找出哪裡慢", "關著"):
            self.assertIn(part, text)
        self.assertIsNone(hub.stall_share_until())                    # 打開說明不等於開
        dlg.switch.toggle()
        self.gui._pump(self.root, 4)
        self.assertTrue(hub.stall_share_until())
        self.assertTrue(dlg.switch.on)
        self.assertIn("自動關", dlg.state.cget("text"))
        self.assertTrue(any("畫面停頓" in e[1] for e in win.ai_events))
        hub.stalls_for_ai()
        dlg._tick()                                                   # Claude 讀了：看得到
        self.assertIn("Claude 讀過 1 次", self.words(dlg))
        dlg.switch.toggle()
        self.gui._pump(self.root, 4)
        self.assertIsNone(hub.stall_share_until())
        dlg.close()
        self.assertIsNone(win.stall_dlg)

    def test_settings_switch_shows_the_guide_first(self):
        win, hub = self.win, self.hub
        sw = win.open_settings().switches["stall_share"]
        sw.toggle()
        self.assertIsNotNone(win.stall_dlg)                           # 要開：先看說明
        self.assertFalse(sw.on)
        self.assertIsNone(hub.stall_share_until())
        hub.set_stall_share(True)
        win.settings_dlg.show()
        win.settings_dlg.switches["stall_share"].toggle()             # 關：馬上關
        self.assertIsNone(hub.stall_share_until())
        self.assertTrue([1 for it in dict((x[1], x[2]) for x in win.menu_items() if x and x[0] == "sub")["進階"]
                         if it and "讓 Claude 讀畫面停頓" in it[0]])


@unittest.skipUnless(HAVE_TK, "沒有螢幕")
class DialogTest(unittest.TestCase):
    def test_health_shows_copy_and_clear(self):
        from yeephub import gui
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        hub.note_stall("HubWindow.set_theme", 340)
        root = tk.Tk()
        root.geometry("1100x760+0+0")
        win = gui.HubWindow(root, hub)

        def shut():
            if not win._closed:
                win.close()
            try:
                root.destroy()
            except tk.TclError:
                pass
        self.addCleanup(shut)
        gui._pump(root, 3)
        dlg = gui.HealthDialog(win)
        gui._pump(root, 3)
        btns = {str(b.cget("text")): b for b in gui._descendants(dlg.top) if isinstance(b, gui.Btn)}
        self.assertIn("複製", btns)
        self.assertIn("清掉", btns)
        self.assertTrue([lb for lb in dlg.ok_rows if "畫面停了 1 次" in str(lb.cget("text"))])
        btns["複製"].invoke()
        self.assertIn("HubWindow.set_theme：1 次，最久 340 毫秒", root.clipboard_get())
        btns["清掉"].invoke()
        gui._pump(root, 3)
        self.assertIsNone(hub.stall_stats())
        self.assertFalse([lb for lb in dlg.ok_rows if "畫面停了" in str(lb.cget("text"))])
        self.assertFalse([b for b in gui._descendants(dlg.top) if isinstance(b, gui.Btn) and b.cget("text") == "清掉"])


if __name__ == "__main__":
    unittest.main()
