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
        src = open(os.path.join(ROOT, "yeephub", "gui.py"), encoding="utf-8").read()
        body = src[src.index("def main(argv=None, hub=None):"):]
        self.assertLess(body.index("set_app_id()"), body.index("tk.Tk()"))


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
