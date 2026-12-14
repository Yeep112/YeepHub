"""v0.14.0：右下角圖示顯示收更新進度、錯誤紀錄放進體檢、每天檢查的時間自己填、整批收完只跳一個總結、開機後等一下再開。"""
import os
import time
import unittest

from tests.helpers import tempdir
from tests.test_v0130 import FakeReg, FakeTray
from yeephub import autostart, demo, tray as TR

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class TipTest(unittest.TestCase):
    def test_progress_tip(self):
        self.assertEqual(TR.progress_tip("Yeep Hub", []), "Yeep Hub")
        self.assertEqual(TR.progress_tip("Yeep Hub", [("LowTempAnalysis", "3/4 套用並測試…")]),
                         "Yeep Hub：正在收 LowTempAnalysis 3/4")
        self.assertEqual(TR.progress_tip("Yeep Hub", [("Magpie", "[2／5] 跑測試")]), "Yeep Hub：正在收 Magpie 2/5")
        self.assertIn("抓 GitHub", TR.progress_tip("Yeep Hub", [("Magpie", "抓 GitHub 上的 pending")]))
        self.assertNotIn("12/14", TR.progress_tip("H", [("A", "2026/12/14 開始")]).split("開始")[0].replace("2026/12/14", ""))
        self.assertEqual(TR.progress_tip("H", [("A", "")]), "H：正在收 A")
        self.assertLessEqual(len(TR.progress_tip("H", [("名" * 200, "1/2")])), TR.TIP_MAX)

    def test_set_tip_without_icon(self):
        t = TR.Tray(lambda a: None, tip="Yeep Hub")
        self.assertFalse(t.set_tip("Yeep Hub"))          # 一樣的字：不送
        self.assertFalse(t.set_tip("Yeep Hub：正在收 X 1/4"))   # 圖示還沒好：記著就好
        self.assertEqual(t.tip, "Yeep Hub：正在收 X 1/4")


class DelayTest(unittest.TestCase):
    def test_delay_in_command(self):
        self.assertTrue(autostart.run_command("C:\\py\\python.exe", "D:\\YeepHub").endswith("--background"))
        self.assertTrue(autostart.run_command("C:\\py\\python.exe", "D:\\YeepHub", 90).endswith("--background --delay 90"))
        self.assertEqual(autostart.command("py", "r", 90)[-2:], ["--delay", "90"])
        self.assertEqual(autostart.parse_delay(["--background", "--delay", "90"]), 90)
        self.assertEqual(autostart.parse_delay(["--background"]), 0)
        self.assertEqual(autostart.parse_delay(["--delay"]), 0)
        self.assertEqual(autostart.parse_delay(["--delay", "abc"]), 0)
        self.assertEqual(autostart.parse_delay(["--delay", "99999"]), 600)      # 最多等 10 分鐘
        self.assertEqual(autostart.parse_delay(["--delay", "-5"]), 0)

    def test_refresh_rewrites_delay(self):
        reg, env = FakeReg(), {"APPDATA": "C:\\nowhere"}
        autostart.enable("win32", env, exe="C:\\py\\python.exe", root="D:\\YeepHub", reg=reg, delay=90)
        self.assertIn("--delay 90", reg.data[autostart.RUN_KEY][autostart.VALUE])
        self.assertTrue(autostart.refresh_if_enabled(exe="C:\\py\\python.exe", root="D:\\YeepHub", reg=reg, env=env,
                                                     platform="win32", delay=0))
        self.assertNotIn("--delay", reg.data[autostart.RUN_KEY][autostart.VALUE])
        reg.data[autostart.APPROVED_KEY] = {autostart.VALUE: b"\x03"}          # 工作管理員關掉的：改指令不動它
        autostart.refresh_if_enabled(exe="C:\\py\\python.exe", root="D:\\YeepHub", reg=reg, env=env, platform="win32",
                                     delay=90)
        self.assertTrue(autostart.disabled_by_windows(reg))

    def test_linux_file_gets_delay(self):
        with tempdir() as d:
            env = {autostart.ENV_DIR: d}
            autostart.enable("linux", env, exe="/usr/bin/python3", root="/opt/yeephub", delay=90)
            with open(autostart.path("linux", env), encoding="utf-8") as f:
                self.assertIn('"--delay" "90"', f.read())
            self.assertTrue(autostart.refresh_if_enabled(exe="/usr/bin/python3", root="/opt/yeephub", env=env,
                                                         platform="linux", delay=0))
            with open(autostart.path("linux", env), encoding="utf-8") as f:
                self.assertNotIn("--delay", f.read())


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
class GuiV0140Test(unittest.TestCase):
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

    def test_parse_hhmm(self):
        p = self.gui.parse_hhmm
        self.assertEqual([p("12:00"), p("8:30"), p("1230"), p("7"), p("12：05"), p("9.15"), p(" 23:59 ")],
                         ["12:00", "08:30", "12:30", "07:00", "12:05", "09:15", "23:59"])
        self.assertEqual([p("24:00"), p("12:60"), p("abc"), p(""), p("1:2:3"), p("-1")], [None] * 6)

    def test_check_time(self):
        win = self.win
        self.assertEqual(win.check_time(), "08:30")
        self.assertIsNone(win.set_check_time("25:00"))
        self.assertEqual(win.check_time(), "08:30")
        self.assertEqual(win.set_check_time("12"), "12:00")
        self.assertEqual(win.check_every(), "morning")                     # 填了時間就改成「每天」
        self.assertEqual(win.check_label("morning"), "每天 12:00")
        t = time.mktime((2026, 12, 14, 11, 0, 0, 0, 0, -1))
        self.assertEqual(win.next_check_secs(now=t), 3600)
        t2 = time.mktime((2026, 12, 14, 12, 30, 0, 0, 0, -1))
        self.assertAlmostEqual(win.next_check_secs(now=t2), 23.5 * 3600, delta=3700)
        self.hub.ui_set("auto_check_time", "亂寫")                          # 存壞了：用預設
        self.assertEqual(win.check_time(), "08:30")
        sub = next(it for it in win.settings_items() if it and it[0] == "sub" and "自動檢查更新" in it[1])
        self.assertTrue(any(it and "改每天檢查的時間" in it[0] for it in sub[2]))

    def test_delay_toggle(self):
        win = self.win
        self.assertEqual(self.gui._autostart_delay(self.hub), autostart.DELAY_S)   # 預設等一下
        self.assertFalse(win.toggle_autostart_delay())
        self.assertEqual(self.gui._autostart_delay(self.hub), 0)
        self.assertTrue(win.toggle_autostart_delay())
        self.assertTrue(any(it and it[0] != "sub" and "開機後等" in it[0] for it in win.settings_items()))

    def test_tray_tip_follows_receive(self):
        win = self.win
        win.tray = FakeTray()
        tips = []
        win.tray.set_tip = tips.append
        card = next(iter(win.cards.values()))
        self.assertEqual(win.update_tray_tip(), self.hub.name)
        card.busy, card.bg_receiving, card.recv_line = True, True, "3/4 套用並測試…"
        self.assertEqual(win.update_tray_tip(), f"{self.hub.name}：正在收 {card.app['name']} 3/4")
        win._batch_total, win._batch, win._receive_chain = 3, ["x"], True
        self.assertIn(f"第 2／3 個 {card.app['name']} 3/4", win.update_tray_tip())
        win._batch_total, win._batch, win._receive_chain = 0, [], False
        card.busy, card.bg_receiving = False, False
        self.assertEqual(win.update_tray_tip(), self.hub.name)
        self.assertEqual(tips[-1], self.hub.name)

    def test_batch_note(self):
        g = self.gui
        ok = {"app": "a", "name": "A", "state": "ok"}
        self.assertEqual(g.batch_note([ok, dict(ok, app="b")], 720), "2 個都發佈了（12 分鐘）")
        res = [ok, {"app": "m", "name": "Magic Tool", "state": "fail", "text": "測試沒過"},
               {"app": "c", "name": "C", "state": "stop"}]
        text = g.batch_note(res, 0)
        self.assertEqual(text, "1 個發佈了；Magic Tool 沒有發佈：測試沒過；1 個沒收")
        self.assertEqual(g.batch_note_app(res), "m")
        self.assertIsNone(g.batch_note_app([ok]))

    def test_batch_in_background_one_summary(self):
        win = self.win
        win.tray = FakeTray()
        win.root.withdraw()
        self.gui._pump(self.root, 2)
        win._batch_results = [{"app": "a", "name": "A", "state": "ok", "version": "1", "secs": 5},
                              {"app": "b", "name": "B", "state": "ok", "version": "2", "secs": 5}]
        win._batch_t0 = time.time() - 600
        dlg = win.batch_summary()
        self.assertEqual(len(win.tray.notes), 1)                           # 只跳一個總結
        self.assertIn("2 個都發佈了", win.tray.notes[0][1])
        dlg.close()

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


if __name__ == "__main__":
    unittest.main()
