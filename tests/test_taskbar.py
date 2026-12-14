"""工作列身分（AppUserModelID）：Yeep Hub 視窗和捷徑要用同一個，而且不能和其他程式併在一起。"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.helpers import ROOT  # noqa: F401
import yeephub
from yeephub import taskbar as gui
from tools import shortcut


class FakeShell32:
    def __init__(self, ret=0, boom=False):
        self.ret, self.boom, self.got = ret, boom, []

    def SetCurrentProcessExplicitAppUserModelID(self, app_id):  # noqa: N802
        if self.boom:
            raise AttributeError("old windows")
        self.got.append(app_id)
        return self.ret


class Done:
    def __init__(self, code=0, out=b""):
        self.returncode, self.stdout = code, out


class AppIdTest(unittest.TestCase):
    def test_same_id_everywhere(self):
        self.assertEqual(yeephub.APP_ID, "Yeep112.YeepHub")
        self.assertEqual(shortcut.APP_ID, yeephub.APP_ID)
        self.assertNotIn(" ", yeephub.APP_ID)
        self.assertLessEqual(len(yeephub.APP_ID), 128)

    def test_set_on_windows_only(self):
        sh = FakeShell32()
        self.assertTrue(gui.set_app_id(platform="win32", shell32=sh))
        self.assertEqual(sh.got, ["Yeep112.YeepHub"])
        sh = FakeShell32()
        self.assertFalse(gui.set_app_id(platform="darwin", shell32=sh))
        self.assertFalse(gui.set_app_id(platform="linux", shell32=sh))
        self.assertEqual(sh.got, [])

    def test_failure_is_quiet(self):
        self.assertFalse(gui.set_app_id(platform="win32", shell32=FakeShell32(boom=True)))
        self.assertFalse(gui.set_app_id(platform="win32", shell32=FakeShell32(ret=-2147024809)))

    def test_main_sets_id_before_window(self):
        with open(os.path.join(ROOT, "yeephub", "gui.py"), encoding="utf-8") as f:
            src = f.read()
        body = src[src.index("def main(argv=None, hub=None):"):]
        self.assertLess(body.index("set_app_id()"), body.index("tk.Tk()"))
        self.assertLess(body.index("set_dpi_aware()"), body.index("tk.Tk()"))   # 高解析度：一定要在開視窗之前


class DpiTest(unittest.TestCase):
    """v0.8.0：高解析度螢幕的字不糊（使用者 2026-12-14「文字解析度不夠高」）。"""

    class Shcore:
        def __init__(self, ret=0, boom=False):
            self.ret, self.boom, self.got = ret, boom, []

        def SetProcessDpiAwareness(self, v):
            if self.boom:
                raise OSError("no")
            self.got.append(v)
            return self.ret

    class User32:
        def __init__(self):
            self.called = 0

        def SetProcessDPIAware(self):
            self.called += 1
            return 1

    def test_windows_only_and_fallbacks(self):
        from yeephub import taskbar
        sh, u = self.Shcore(), self.User32()
        self.assertTrue(taskbar.set_dpi_aware("win32", sh, u, environ={}))
        self.assertEqual((sh.got, u.called), ([2], 0))
        self.assertTrue(taskbar.set_dpi_aware("win32", self.Shcore(ret=-2147024891), u, environ={}))   # 已經設過
        self.assertTrue(taskbar.set_dpi_aware("win32", self.Shcore(boom=True), u, environ={}))          # 舊 Windows
        self.assertEqual(u.called, 1)
        self.assertTrue(taskbar.set_dpi_aware("win32", None, u, environ={}))
        self.assertFalse(taskbar.set_dpi_aware("darwin", sh, u, environ={}))
        self.assertFalse(taskbar.set_dpi_aware("win32", sh, u, environ={"YEEPHUB_NO_DPI": "1"}))

    def test_per_monitor_first(self):
        from yeephub import taskbar
        sh = self.Shcore()
        taskbar.set_dpi_aware("win32", sh, self.User32(), environ={})
        self.assertEqual(sh.got, [2])                       # 每個螢幕各自的解析度（換螢幕由 HubWindow.check_dpi 處理）

    def test_window_dpi(self):
        from yeephub import taskbar

        class Root:
            def winfo_id(self):
                return 77

        class U:
            def GetAncestor(self, h, flag):
                return h + 1

            def GetDpiForWindow(self, hwnd):
                return 144 if hwnd == 78 else 0
        self.assertEqual(taskbar.window_dpi(Root(), "win32", U()), 144)
        self.assertIsNone(taskbar.window_dpi(Root(), "linux", U()))

        class Broken:
            def GetAncestor(self, h, flag):
                raise OSError("no")
        self.assertIsNone(taskbar.window_dpi(Root(), "win32", Broken()))

    def test_columns_follow_scale(self):
        from yeephub.gui import columns_for
        self.assertEqual(columns_for(1400, False), 4)
        self.assertEqual(columns_for(1400, False, 1.5), 2)      # 150%：字變大，卡片也跟著變寬
        self.assertEqual(columns_for(300, False, 2.0), 1)
        self.assertEqual(columns_for(1400, False, 0.5), 4)      # 不會比 100% 還窄


class ShortcutTest(unittest.TestCase):
    def test_make_sets_id(self):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return Done(0)

        d = tempfile.mkdtemp(prefix="yeephub-lnk-")
        try:
            warns = []
            lnk = shortcut.make(d, run=run, warn=warns.append)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        self.assertEqual(len(calls), 2)
        self.assertIn("-Command", calls[0])
        self.assertEqual(calls[1][-4:], ["-Lnk", lnk, "-Id", "Yeep112.YeepHub"])
        self.assertTrue(calls[1][calls[1].index("-File") + 1].endswith("set_app_id.ps1"))
        self.assertEqual(warns, [])

    def test_id_failure_only_warns(self):
        def run(cmd, **kw):
            if "-File" in cmd:
                return Done(1, b"boom")
            return Done(0)

        d = tempfile.mkdtemp(prefix="yeephub-lnk-")
        try:
            warns = []
            shortcut.make(d, run=run, warn=warns.append)
            self.assertEqual(len(warns), 1)
            self.assertIn("工作列", warns[0])

            def crash(cmd, **kw):
                if "-File" in cmd:
                    raise OSError("no powershell")
                return Done(0)
            warns = []
            shortcut.make(d, run=crash, warn=warns.append)
            self.assertEqual(len(warns), 1)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_script_is_plain_ascii(self):
        # Windows PowerShell 5 讀沒有 BOM 的檔案時用系統編碼，只放 ASCII 最保險
        with open(shortcut.SET_ID, "rb") as f:
            data = f.read()
        data.decode("ascii")
        self.assertIn(b"9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3", data)

    @unittest.skipUnless(sys.platform.startswith("win"), "只有 Windows 有捷徑")
    def test_real_shortcut_carries_id(self):
        d = tempfile.mkdtemp(prefix="yeephub-lnk-")
        try:
            lnk = shortcut.make(d)
            self.assertTrue(os.path.isfile(lnk))
            self.assertEqual(shortcut.read_app_id(lnk), "Yeep112.YeepHub")
        finally:
            shutil.rmtree(d, ignore_errors=True)

    @unittest.skipUnless(sys.platform.startswith("win"), "只有 Windows")
    def test_real_process_id(self):
        code = ("import sys; sys.path.insert(0, r'%s'); from yeephub import taskbar as gui; import ctypes;"
                "ok = gui.set_app_id();"
                "p = ctypes.c_wchar_p();"
                "ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID(ctypes.byref(p));"
                "print(ok, p.value)") % ROOT
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, timeout=60)
        self.assertEqual(out.stdout.decode().strip(), "True Yeep112.YeepHub")


if __name__ == "__main__":
    unittest.main()
