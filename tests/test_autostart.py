"""開機自動啟動、右下角圖示晚一點放、開機後等一下再開。

從 test_v0130、test_v0140 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import os
import time
import unittest
from unittest import mock

from tests.helpers import tempdir
from yeephub import autostart, demo, tray as TR

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class FakeKey:
    def __init__(self, reg, path):
        self.reg, self.path = reg, path

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeReg:
    """假的 winreg（只有用到的那幾個）。"""
    HKEY_CURRENT_USER, KEY_READ, KEY_SET_VALUE, REG_SZ = 1, 2, 4, 1

    def __init__(self):
        self.data = {}

    def OpenKey(self, root, path, res=0, access=0):
        if path not in self.data:
            raise FileNotFoundError(path)
        return FakeKey(self, path)

    def CreateKeyEx(self, root, path, res=0, access=0):
        self.data.setdefault(path, {})
        return FakeKey(self, path)

    def QueryValueEx(self, key, name):
        if name not in self.data.get(key.path, {}):
            raise FileNotFoundError(name)
        return self.data[key.path][name], 1

    def SetValueEx(self, key, name, res, typ, value):
        self.data.setdefault(key.path, {})[name] = value

    def DeleteValue(self, key, name):
        if name not in self.data.get(key.path, {}):
            raise FileNotFoundError(name)
        del self.data[key.path][name]


class AutostartRegistryTest(unittest.TestCase):
    def test_run_value_like_tallomi(self):
        reg = FakeReg()
        env = {"APPDATA": "C:\\nowhere"}
        self.assertFalse(autostart.enabled("win32", env, reg))
        where = autostart.enable("win32", env, exe="C:\\py\\python.exe", root="D:\\YeepHub", reg=reg)
        self.assertIn("CurrentVersion\\Run", where)
        cmd = reg.data[autostart.RUN_KEY][autostart.VALUE]
        self.assertTrue(cmd.endswith('YeepHub.pyw" --background'), cmd)
        self.assertTrue(autostart.enabled("win32", env, reg))
        self.assertFalse(autostart.disabled_by_windows(reg))
        reg.data[autostart.APPROVED_KEY] = {autostart.VALUE: b"\x03\x00\x00\x00"}     # 工作管理員關掉了
        self.assertTrue(autostart.disabled_by_windows(reg))
        autostart.enable("win32", env, exe="C:\\py\\python.exe", root="D:\\YeepHub", reg=reg)
        self.assertFalse(autostart.disabled_by_windows(reg))                       # 你說要開：清掉那個選擇
        # 資料夾搬了：打開時跟著改
        self.assertTrue(autostart.refresh_if_enabled(exe="C:\\py\\python.exe", root="E:\\YeepHub", reg=reg, env=env,
                                                     platform="win32"))
        self.assertIn("E:\\YeepHub", reg.data[autostart.RUN_KEY][autostart.VALUE])
        self.assertFalse(autostart.refresh_if_enabled(exe="C:\\py\\python.exe", root="E:\\YeepHub", reg=reg, env=env,
                                                      platform="win32"))
        self.assertTrue(autostart.disable("win32", env, reg))
        self.assertFalse(autostart.enabled("win32", env, reg))
        self.assertFalse(autostart.refresh_if_enabled(reg=reg, env=env, platform="win32"))   # 關著就不動

    def test_tests_never_touch_registry(self):
        self.assertTrue(os.environ.get(autostart.ENV_DIR))
        self.assertFalse(autostart._use_registry("win32"))

    def test_background_start_stamp(self):
        with tempdir() as d:
            self.assertEqual(autostart.last_background_start(d), "")
            autostart.note_background_start(d)
            self.assertRegex(autostart.last_background_start(d), r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")


class TrayRetryTest(unittest.TestCase):
    def test_retry_after_sign_in(self):
        self.assertEqual(TR.retry_interval_ms(0), 2000)
        self.assertEqual(TR.retry_interval_ms(29), 2000)
        self.assertEqual(TR.retry_interval_ms(30), 10000)
        self.assertIsNone(TR.retry_interval_ms(60))


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class AutostartGuiTest(unittest.TestCase):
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

    def test_setup_autostart_skips_demo(self):
        with mock.patch.object(autostart, "enable") as en:
            self.gui._setup_autostart(self.win, self.hub)
        en.assert_not_called()


class TrayTipTest(unittest.TestCase):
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


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class DelayGuiTest(unittest.TestCase):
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

    def test_delay_toggle(self):
        win = self.win
        self.assertEqual(self.gui._autostart_delay(self.hub), autostart.DELAY_S)   # 預設等一下
        self.assertFalse(win.toggle_autostart_delay())
        self.assertEqual(self.gui._autostart_delay(self.hub), 0)
        self.assertTrue(win.toggle_autostart_delay())
        self.assertTrue(any(it and it[0] != "sub" and "開機後等" in it[0] for it in win.settings_items()))


if __name__ == "__main__":
    unittest.main()
