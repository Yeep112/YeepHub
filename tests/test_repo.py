"""repo 的固定規則：Python 3.9 語法、UTF-8、yeep_core 沒被改、不放私人檔案、bat 用 CRLF。"""
import ast
import json
import os
import re
import subprocess
import sys
import unittest

from yeephub import config

ROOT = config.ROOT
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv"}


def files(exts):
    for base, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for n in names:
            if n.endswith(exts):
                yield os.path.join(base, n)


# v0.37.0：測試檔依功能命名。這是還沒併進功能檔的舊檔；不能再多（搬空一個就從這裡拿掉）。
OLD_VERSION_TESTS = set("""test_v0130 test_v0140 test_v0150 test_v0160 test_v0170 test_v0180
test_v0190 test_v0200 test_v0210 test_v0220 test_v0230 test_v0240 test_v0250 test_v0260 test_v0290 test_v0300 test_v0310
test_v0320 test_v0340 test_v0350""".split())


class RepoTest(unittest.TestCase):
    def test_handover_doc_lists_every_app_that_can_be_received(self):
        """docs/交接.md（v0.40.0）：每個有收更新的軟體都要有一列，開發資料夾、收更新 bat、私鑰位置和 apps.json 一樣。"""
        import json
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "docs", "交接.md"), encoding="utf-8") as f:
            doc = f.read()
        with open(os.path.join(root, "docs", "apps.json"), encoding="utf-8") as f:
            apps = json.load(f)["apps"]
        rows = [ln for ln in doc.splitlines() if ln.startswith("| ")]
        for app in apps:
            own = app.get("owner") or {}
            if not own.get("receive"):
                continue
            row = next((r for r in rows if r.startswith(f"| {app['name']} |")), None)
            self.assertIsNotNone(row, f"docs/交接.md 少了 {app['name']}")
            self.assertIn(f"`{own['clone']}`", row, app["name"])
            self.assertIn(f"`{own['receive']}`", row, app["name"])
            if own.get("signing_key"):
                self.assertIn(f"`{own['signing_key']}`", row, app["name"])
            else:
                self.assertIn("| 沒有 |", row, app["name"])

    def test_new_tests_are_named_by_feature(self):
        here = os.path.dirname(os.path.abspath(__file__))
        found = {f[:-3] for f in os.listdir(here) if re.match(r"test_v\d+\.py$", f)}
        self.assertLessEqual(found, OLD_VERSION_TESTS, "新的測試請放進依功能命名的檔（CLAUDE.md 第 82 條）")
        self.assertLessEqual(OLD_VERSION_TESTS, found, "搬空、刪掉的檔請從 OLD_VERSION_TESTS 拿掉")

    def test_python39_syntax(self):
        for p in files((".py", ".pyw")):
            with open(p, encoding="utf-8") as f:
                src = f.read()
            ast.parse(src, p, feature_version=(3, 9))

    def test_text_files_are_utf8(self):
        for p in files((".py", ".pyw", ".md", ".json", ".js", ".html", ".css", ".bat", ".yml", ".command")):
            with open(p, "rb") as f:
                f.read().decode("utf-8")

    def test_bat_files_use_crlf(self):
        for p in files((".bat",)):
            with open(p, "rb") as f:
                data = f.read()
            self.assertNotIn(b"\n", data.replace(b"\r\n", b""), p)

    def test_vendored_yeep_core_untouched(self):
        from yeephub.yeep_core import vendor
        vendor.verify(os.path.join(ROOT, "yeephub", "yeep_core"))

    def test_only_standard_library(self):
        """Hub 只用標準函式庫：量測電腦（qcodes、Python 3.9）不用裝任何東西，也不會動到它的套件。"""
        allowed_third_party = set()
        # 只在雲端「截圖」工作跑的工具，可以用截圖要的套件（Yeep Hub 本身不會 import 它們）
        ci_only = {os.path.join("tools", "capture_shots.py"): {"playwright"},
                   os.path.join("tools", "shot_inspectr.py"): {"numpy", "qcodes", "plottr"}}
        stdlib = set(sys.builtin_module_names) | {
            "__future__", "argparse", "ast", "atexit", "contextlib", "copy", "ctypes", "glob", "hashlib", "io", "json", "os",
            "pathlib", "queue", "re", "shutil", "signal", "subprocess", "sys", "tempfile", "threading", "time",
            "tkinter", "typing", "unittest", "urllib", "webbrowser", "zipfile", "collections", "functools",
            "itertools", "math", "string", "struct", "datetime", "platform", "socket", "ssl", "errno", "stat",
            "base64", "secrets", "http", "traceback", "winreg", "msvcrt", "_winapi"}  # 只在 Windows 上 import（Linux 產生的清單裡沒有）
        for p in files((".py", ".pyw")):
            if os.sep + "tests" + os.sep in p:
                continue
            extra = ci_only.get(os.path.relpath(p, ROOT), set())
            with open(p, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module]
                else:
                    continue
                for n in names:
                    top = n.split(".")[0]
                    if top in ("yeephub", "tools", "PIL"):  # 自己的程式；PIL：只在 CI 截圖時用，沒有就略過
                        continue
                    self.assertIn(top, stdlib | allowed_third_party | extra, f"{p}: import {n}")

    def test_no_private_files(self):
        bad = ("owner_profile.json", "credentials.json", "token.json", "release_signing_key.txt")
        for base, dirs, names in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for n in names:
                self.assertNotIn(n, bad)
                self.assertFalse(n.endswith(".db"), n)

    def test_release_json(self):
        with open(os.path.join(ROOT, "release.json"), encoding="utf-8") as f:
            rel = json.load(f)
        from yeephub import __version__
        self.assertEqual(rel["version"], __version__)
        self.assertTrue(rel["notes"])
        with open(os.path.join(ROOT, "docs", "worklog.md"), encoding="utf-8") as f:
            self.assertIn(rel["version"], f.read())

    def test_rules_written_in_repo(self):
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            text = f.read()
        for must in ("pending", "claim/", "進行中", "暫存", "游標", "離線", "花錢", "Python 3.9"):
            self.assertIn(must, text)

    def test_website_files(self):
        for n in ("index.html", "app.js", "style.css", "sw.js", "apps.json", ".nojekyll"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, "docs", n)), n)

    def test_hub_imports_in_isolated_mode(self):
        """python -I（不讀使用者的 site-packages）也能載入：不靠任何外部套件。"""
        code = "import sys; sys.path.insert(0, sys.argv[1]); import yeephub.hub, yeephub.sources, yeephub.installer"
        p = subprocess.run([sys.executable, "-I", "-c", code, ROOT], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(p.returncode, 0, p.stdout.decode("utf-8", "replace"))


class TimingTest(unittest.TestCase):
    def test_slowest_list(self):
        import tests
        self.assertEqual(tests._slowest({"test_a.T.one": 3.2, "test_b.T.two": 61.4, "test_c.T.x": 0.1}, 2), "最花時間的：two 61 秒、one 3 秒")
        self.assertIs(unittest.TestCase.run, tests._timed_run)


if __name__ == "__main__":
    unittest.main()
