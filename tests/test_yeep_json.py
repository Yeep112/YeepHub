"""apps.json 以各軟體的 yeep.json 為準；repo 裡沒有誤放的資料夾。

從 test_v0260 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

from yeephub import config, demo, localapps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_yeep_json as MY  # noqa: E402


class YeepJsonTest(unittest.TestCase):
    def setUp(self):
        self.data = config.load()
        self.mt = config.find(self.data, "magictool")

    def test_own_yeep_json_matches(self):
        with open(os.path.join(ROOT, "yeep.json"), encoding="utf-8") as f:
            man = json.load(f)
        self.assertEqual(localapps.compare(config.find(self.data, "yeephub"), man), [])

    def test_plain_line_for_everyone(self):
        """v0.53.0：每個軟體都有一句沒學過這行也看得懂的話，卡片顯示這句；沒寫的（自己加的軟體）照舊用 tagline。"""
        for app in self.data["apps"]:
            line = app.get("plain", "")
            self.assertTrue(8 <= len(line) <= 40, (app["id"], line))
            for bad in ("qcodes", ".db", "plottr", "conda", "repo", "launcher", "PPMS", "SQUID"):
                self.assertNotIn(bad, line, app["id"])
            self.assertEqual(localapps.one_line(app), line)
        self.assertEqual(localapps.one_line({"tagline": "量測小工具"}), "量測小工具")
        man = localapps.validate({"yeep": 1, "id": "abc", "name": "A", "launch": ["run.bat"], "tagline": "x", "plain": " 白話 "})
        self.assertEqual(localapps.to_app(man, tempfile.gettempdir())["plain"], "白話")

    def test_example_has_accepts(self):
        self.assertEqual(localapps.example(self.mt).get("accepts"), self.mt.get("accepts"))

    def test_compare(self):
        man = localapps.example(self.mt)
        man["actions"] = [{"label": "GitHub", "url": "https://github.com/x/y"}]   # apps.json 沒有的欄位不比
        self.assertEqual(localapps.compare(self.mt, man), [])
        man2 = dict(man, name="Magic Tool 2", launch=man["launch"][0])
        diffs = localapps.compare(self.mt, man2)
        self.assertEqual([k for k, _a, _b in diffs], ["name", "launch"])
        self.assertIn("name：apps.json", localapps.compare_text(diffs))
        if man.get("accepts"):
            self.assertEqual(localapps.compare(self.mt, dict(man, accepts=list(reversed(man["accepts"])) + [])), [])
        self.assertEqual(localapps.compare(self.mt, dict(man, id="other"))[0][0], "id")

    def test_check_github_fake(self):
        apps = [self.mt, config.find(self.data, "tallomi")]
        good = {self.mt["repo"]: localapps.example(self.mt)}

        def fetch(repo):
            return good.get(repo)               # tallomi：沒有 → None（私人 repo），不算錯
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(MY.check_github(apps, fetch))
        self.assertIn("不比", out.getvalue())
        bad = {self.mt["repo"]: dict(localapps.example(self.mt), color="#000000")}
        with redirect_stdout(io.StringIO()):
            self.assertFalse(MY.check_github(apps, lambda r: bad.get(r)))

        def offline(repo):
            raise OSError("沒有網路")
        with redirect_stdout(io.StringIO()):
            self.assertTrue(MY.check_github(apps, offline))            # 連不上只提醒

    def test_health_diff_owner_only(self):
        hub, d = demo.make(owner_mode=True)
        try:
            app = next(a for a in hub.apps(include_hub=False) if not a.get("local"))
            folder = tempfile.mkdtemp(prefix="yh_v026_")
            try:
                self.assertEqual(hub.yeep_json_diff(app, folder), "")              # 沒有 yeep.json
                with open(os.path.join(folder, "yeep.json"), "w", encoding="utf-8") as f:
                    json.dump(dict(localapps.example(app), name="別的名字"), f, ensure_ascii=False)
                self.assertIn("name", hub.yeep_json_diff(app, folder))
                with open(os.path.join(folder, "yeep.json"), "w", encoding="utf-8") as f:
                    json.dump(dict(localapps.example(app), id="someone-else"), f)
                self.assertEqual(hub.yeep_json_diff(app, folder), "")              # 不是同一個軟體：不管
            finally:
                shutil.rmtree(folder, ignore_errors=True)
        finally:
            demo.cleanup(d)


class RepoTidyTest(unittest.TestCase):
    def test_no_stray_shots_folder(self):
        self.assertFalse(os.path.isdir(os.path.join(ROOT, "--shots")))


if __name__ == "__main__":
    unittest.main()
