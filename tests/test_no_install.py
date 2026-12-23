"""Windows 免安裝版：打包的內容、帶著的 Python 怎麼給別的軟體用。真的做一份、真的打開在雲端的 Windows 上（test.yml）。"""
import hashlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
import zipfile
from unittest import mock

from yeephub import ROOT, bundled, demo, fsutil, installer

spec = importlib.util.spec_from_file_location("yh_make_portable", os.path.join(ROOT, "tools", "make_portable.py"))
mp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mp)


def read(rel, mode="r"):
    with open(os.path.join(ROOT, rel), mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
        return f.read()


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="yeephub-test-noinstall-")
        self.addCleanup(fsutil.rmtree, self.tmp)


class PackageTest(Tmp):
    def test_what_is_inside(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("pythonw.exe", b"MZ")
            z.writestr("Lib/os.py", b"")
            for junk in ("DLLs/tix84.dll", "tcl/nmake/x86_64-w64-mingw32-nmakehlp.exe", "tcl/tix8.4.3/Tix.tcl"):
                z.writestr(junk, b"")
        pk = os.path.join(self.tmp, "pk")
        for rel in ("numpy/__init__.py", "numpy/_core/tests/test_x.py", "numpy/testing/__init__.py", "bin/f2py.exe", "numpy-1.dist-info/LICENSE.txt"):
            p = os.path.join(pk, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").close()
        out = os.path.join(self.tmp, "dist")
        with zipfile.ZipFile(mp.build(buf.getvalue(), pk, out)) as z:
            names = z.namelist()
            site = "YeepHub/python/Lib/site-packages/"
            for want in ("YeepHub/YeepHub.bat", "YeepHub/YeepHub.pyw", "YeepHub/python/pythonw.exe", "YeepHub/python/yeephub-set.txt", "YeepHub/python/Lib/os.py", site + "numpy/__init__.py", site + "numpy/testing/__init__.py",
                         site + "numpy-1.dist-info/LICENSE.txt", "YeepHub/yeephub/gui.py", "YeepHub/docs/apps.json", "YeepHub/tools/shortcut.py", "YeepHub/tools/set_app_id.ps1", "YeepHub/請先看這裡.txt"):
                self.assertIn(want, names)
            for bad in ("YeepHub/tests/", "收更新", "worklog", "CLAUDE", "交接", "__pycache__", "/tests/test_x", "f2py", "receive.py", "nmakehlp", "tix8"):
                self.assertFalse([n for n in names if bad in n and "yeephub/" not in n], bad)
            self.assertEqual(z.read("YeepHub/YeepHub.bat"), read("開啟 Yeep Hub.bat", "rb"))
        self.assertEqual(os.listdir(out), [mp.NAME])

    def test_everything_downloaded_is_pinned(self):
        self.assertTrue(mp.URL.startswith(f"https://www.python.org/ftp/python/{mp.PYTHON}/"))
        self.assertRegex(mp.SHA256, r"^[0-9a-f]{64}$")
        with self.assertRaises(ValueError):
            mp.checked(b"x")
        self.assertEqual(mp.checked(b"x", hashlib.sha256(b"x").hexdigest()), b"x")
        lines = [x for x in mp.PACKAGES.read_text(encoding="utf-8").splitlines() if x and not x.startswith("#")]
        for x in lines:
            self.assertRegex(x, r"^[a-z0-9._-]+==[\w.]+ --hash=sha256:[0-9a-f]{64}$")
        self.assertLessEqual({"numpy", "scipy", "pandas", "matplotlib", "openpyxl", "pillow", "gspread", "google-auth"}, set(mp.package_names()))

    def test_only_published_versions_become_a_release(self):
        text = read(".github/workflows/release.yml")
        self.assertIn("branches: [main]", text)
        self.assertIn("if: github.ref == 'refs/heads/main'", text)
        cfg = json.loads(read("docs/apps.json"))
        hub = next(a for a in cfg["apps"] if a["id"] == "yeephub")
        self.assertTrue(hub["entries"][0]["url"].endswith("/releases/latest/download/" + mp.NAME))
        self.assertIn("releases/latest/download/" + mp.NAME, read("docs/try.html"))

    def test_bats_use_the_python_that_comes_along_first(self):
        for name in ("開啟 Yeep Hub.bat", "安裝捷徑.bat"):
            text = read(name, "rb").decode("ascii")
            self.assertLess(text.index(r"%~dp0python\python"), text.index("where py"), name)
            self.assertNotIn("\n", text.replace("\r\n", ""), name)


class BundledTest(Tmp):
    def test_path_only_changes_in_the_no_install_version(self):
        env = {"PATH": "/a" + os.pathsep + "/b"}
        self.assertFalse(bundled.use(env, root=self.tmp, exe=os.path.join(self.tmp, "elsewhere", "python.exe")))
        self.assertEqual(env["PATH"], "/a" + os.pathsep + "/b")
        exe = os.path.join(self.tmp, "python", "pythonw.exe")
        self.assertTrue(bundled.use(env, root=self.tmp, exe=exe))
        self.assertTrue(bundled.use(env, root=self.tmp, exe=exe))                       # 做兩次也不會重複
        py = os.path.join(self.tmp, "python")
        self.assertEqual(env["PATH"].split(os.pathsep), [py, os.path.join(py, "Scripts"), "/a", "/b"])

    def test_says_when_the_python_is_an_older_set(self):
        self.assertEqual(bundled.SET, mp.set_id(), "換了 Python 或套件：bundled.SET 要跟著改成 make_portable.set_id()")
        py = os.path.join(self.tmp, "python")
        os.makedirs(py)
        exe = os.path.join(py, "pythonw.exe")
        self.assertEqual(bundled.outdated(self.tmp, exe), bundled.FIRST != bundled.SET)          # v0.46.0 沒有寫是哪一組
        for text, want in ((bundled.SET, False), ("0" * 12, True)):
            with open(os.path.join(py, bundled.STAMP), "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(bundled.outdated(self.tmp, exe), want)
        self.assertFalse(bundled.outdated(self.tmp, os.path.join(self.tmp, "python.exe")))        # 用自己的 Python 開的：不關它的事
        hub, d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d)
        with mock.patch.object(bundled, "outdated", return_value=True):
            self.assertEqual([i["fix"] for i in hub.health() if i["fix"] == "portable"], ["portable"])
        self.assertFalse([i for i in hub.health() if i["fix"] == "portable"])

    def test_updating_the_hub_keeps_the_python_folder(self):
        cfg = json.loads(read("docs/apps.json"))
        hub = next(a for a in cfg["apps"] if a["id"] == "yeephub")
        self.assertTrue(installer.is_preserved("python/Lib/os.py", hub["install"]["preserve"]))
        self.assertFalse(installer.is_preserved("yeephub/gui.py", hub["install"]["preserve"]))

    def test_it_is_set_before_anything_is_opened(self):
        text = read("YeepHub.pyw")
        self.assertLess(text.index("bundled.use()"), text.index("from yeephub import gui"))


if __name__ == "__main__":
    unittest.main()
