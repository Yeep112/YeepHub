"""出錯只寫紀錄、不整個掉；錯誤紀錄放進體檢；體檢一次修好；背景換成新版。

從 test_v0130、test_v0140、test_v0340 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import os
import time
import unittest
from unittest import mock

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ErrorAndRestartTest(unittest.TestCase):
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

    def _wait(self, secs=0.5):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def test_error_is_logged_not_fatal(self):
        win = self.win
        try:
            raise ValueError("測試用的錯")
        except ValueError as e:
            win.log_error(type(e), e, e.__traceback__)
        with open(os.path.join(self.hub.data_dir, "logs", "error.log"), encoding="utf-8") as f:
            self.assertIn("測試用的錯", f.read())
        self.assertFalse(win._closed)

    def test_one_error_never_stops_the_queue(self):
        """v0.86.0：背景結果、右下角的圖示、AI 連線都從同一個地方進來；一件出了沒想到的錯，後面的照樣要做，也要繼續看。
        以前那一次之後就不再看了：進度、結果、點右下角的圖示全部沒有反應，要整個重開。"""
        win, done, card = self.win, [], self.win.cards["magictool"]

        def bad(*_a):
            raise KeyError("沒想到的錯")
        win.q.put((None, bad, None, None))
        win.q.put((card, bad, None, None))
        win.q.put(("tray", "這個動作不存在"))
        win.q.put((None, lambda *_a: done.append("同一輪後面的"), None, None))
        self._wait(0.4)
        win.q.put((None, lambda *_a: done.append("下一輪的"), None, None))
        self._wait(0.4)
        self.assertEqual(done, ["同一輪後面的", "下一輪的"])
        self.assertFalse(card.busy)
        with mock.patch.object(win, "_flush_recv", side_effect=AttributeError("receive_btn")):
            win._recv_pending[card] = "3/4 測試"
            self._wait(0.3)
        win._recv_pending.clear()
        win.q.put((None, lambda *_a: done.append("還在看"), None, None))
        self._wait(0.4)
        self.assertEqual(done[-1], "還在看")
        with open(os.path.join(self.hub.data_dir, "logs", "error.log"), encoding="utf-8") as f:
            self.assertIn("沒想到的錯", f.read())

    def test_repeating_checks_go_on_after_an_error(self):
        """自動檢查、背景看收完了沒、關掉時自動更新、設定同步：一次出錯只記下來，下一次照排。"""
        win, hub = self.win, self.hub
        boom = mock.Mock(side_effect=KeyError("這次出錯"))
        with mock.patch.object(win, "log_error") as noted, mock.patch.object(hub, "demo_root", None), mock.patch.object(hub, "offline_mode", return_value=False):
            with mock.patch.object(win, "start_refresh", boom), mock.patch.object(win, "next_check_secs", return_value=3600):
                win._auto_tick()
                self.assertIsNotNone(win._auto_job)
            with mock.patch.object(hub, "receive_news", boom), mock.patch.object(win, "hidden", return_value=True), mock.patch.object(win, "maybe_restart_self", boom):
                win._bg_tick()
                self.assertIsNotNone(win._bg_job)
            with mock.patch.object(hub, "install_on_close", side_effect=[KeyError("這次出錯"), ["magictool"]]):
                win._close_tick()
                self.assertIsNotNone(win._close_job)
            with mock.patch.object(hub, "quick_on", return_value=True), mock.patch.object(hub, "quick_check", return_value=["magictool"]), \
                    mock.patch.object(hub, "refresh"), mock.patch.object(hub, "quick_after"), mock.patch.object(win, "tell_news", boom):
                win._quick_tick()
                self._wait(0.5)
                self.assertIsNotNone(win._quick_job)
                self.assertFalse(win._quick_busy)
            self.assertEqual(noted.call_count, 5)
        for name in ("_auto_job", "_bg_job", "_close_job", "_quick_job"):
            self.root.after_cancel(getattr(win, name))
            setattr(win, name, None)

    def test_restart_self_in_background(self):
        win = self.win
        self.hub.demo_root = None
        spawned = []
        with mock.patch.object(self.gui, "_disk_version", return_value="99.0.0"):
            self.assertFalse(win.maybe_restart_self(spawn=lambda: spawned.append(1)))   # 視窗在前面：不換
            win.root.withdraw()
            self.gui._pump(self.root, 2)
            card = next(iter(win.cards.values()))
            card.busy = True
            self.assertFalse(win.maybe_restart_self(spawn=lambda: spawned.append(1)))   # 在忙：不換
            card.busy = False
            stopped = []
            win.on_quit = lambda: stopped.append(1)
            self.assertTrue(win.maybe_restart_self(spawn=lambda: spawned.append(1)))
        self.assertEqual((spawned, stopped), ([1], [1]))                                # 先放掉「只開一個」再開新的
        self.assertTrue(win._closed)
        with mock.patch.object(self.gui, "_disk_version", return_value=None):
            self.assertIsNone(win.self_outdated())


class ErrorLogTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make()

    def tearDown(self):
        demo.cleanup(self.d)

    def test_errors_in_health(self):
        hub = self.hub
        self.assertEqual(hub.recent_errors(), [])
        self.assertIsNone(hub.error_issue())
        now = time.time()
        hub.write_error("Traceback (most recent call last):\n  File \"x.py\", line 1\nValueError: 舊的", now=now - 30 * 86400)
        self.assertEqual(hub.recent_errors(now), [])                       # 超過 7 天的不說
        hub.write_error("Traceback (most recent call last):\n  File \"x.py\", line 1\nKeyError: 'a'", now=now - 3600)
        hub.write_error("Traceback (most recent call last):\n  File \"y.py\", line 2\nValueError: 新的錯", now=now - 60)
        errs = hub.recent_errors(now)
        self.assertEqual([e["head"] for e in errs], ["KeyError: 'a'", "ValueError: 新的錯"])
        issue = [i for i in hub.health() if i["fix"] == "errorlog"]
        self.assertEqual(len(issue), 1)
        self.assertIn("2 個錯", issue[0]["text"])
        self.assertIn("ValueError: 新的錯", issue[0]["text"])
        hub.errors_seen(now)                                               # 看過了：不再列
        self.assertFalse([i for i in hub.health() if i["fix"] == "errorlog"])
        hub.write_error("RuntimeError: 又一個", now=now + 5)
        self.assertEqual(len(hub.recent_errors(now + 10)), 1)

    def test_log_is_trimmed_at_entry_start(self):
        hub = self.hub
        big = "x" * 1000
        for i in range(450):
            hub.write_error(f"ValueError: {i} {big}")
        size = os.path.getsize(hub.error_log_path())
        self.assertLess(size, hub.ERROR_KEEP + 2000)
        with open(hub.error_log_path(), encoding="utf-8") as f:
            self.assertRegex(f.read(30), r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d ")


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ErrorLogGuiTest(unittest.TestCase):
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

    def test_error_log_button(self):
        win = self.win
        self.hub.write_error("Traceback (most recent call last):\nValueError: 測試用的錯")
        dlg = win.open_health()
        issue = next(i for i in dlg.issues if i["fix"] == "errorlog")
        label, fn = dlg.fix(issue)
        self.assertEqual(label, "看錯誤紀錄")
        log = win.open_error_log()
        self.assertIn("測試用的錯", log.txt.get("1.0", "end"))
        self.assertIn("錯誤紀錄", log.top.title())
        log.close()
        self.assertFalse([i for i in win.health_issues(fresh=True) if i["fix"] == "errorlog"])
        dlg.close()


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class FixAllTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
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

    def wait(self, cond, secs=5):
        end = time.time() + secs
        while not cond() and time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)
        return cond()

    def card(self):
        return next(c for c in self.win.cards.values()
                    if c.v.get("is_installed") and not c.v.get("dev_folder") and not c.v.get("website_only"))

    def test_health_fix_all(self):
        win, hub = self.win, self.hub
        dlg = self.gui.HealthDialog(win)
        ran = []
        win.do_housekeep = lambda *a, **k: ran.append("housekeep")
        hub.errors_seen = lambda *a, **k: ran.append("errorlog")
        dlg.issues = [{"fix": "housekeep", "text": "慢"}, {"fix": "errorlog", "text": "錯"}, {"fix": "folder", "app": "x", "text": "不見"}]
        self.assertEqual(len(dlg.auto_fixable()), 2)
        self.assertEqual(dlg.fix_all(), ["errorlog", "housekeep"])
        self.assertEqual(sorted(ran), ["errorlog", "housekeep"])
        dlg.issues = [{"fix": "folder", "app": "x", "text": "不見"}]
        self.assertEqual(dlg.fix_all(), [])
        dlg.close()


if __name__ == "__main__":
    unittest.main()
