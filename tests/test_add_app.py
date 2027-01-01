"""tools/add_app.py（v0.44.0）：讀新軟體的 yeep.json，把清單、圖示、交接文件、名單寫好。全部在暫存資料夾裡做。"""
import datetime
import json
import os
import shutil
import unittest

from tests.helpers import tempdir, write
from tools import add_app
from yeephub import config, localapps

ROOT = config.ROOT
DAY = datetime.date(2026, 12, 25)

try:
    from PIL import Image
except ImportError:
    Image = None


def new_tool(d, **extra):
    man = {"yeep": 1, "id": "newtool", "name": "New Tool", "tagline": "一句話", "group": "lab", "color": "#123456",
           "repo": "Yeep112/NewTool", "launch": ["NewTool.bat"], "accepts": ["sample"],
           "version": {"file": "release.json", "json": "version"}}
    man.update(extra)
    folder = os.path.join(d, "NewTool")
    write(os.path.join(folder, "yeep.json"), json.dumps({k: v for k, v in man.items() if v is not None}, ensure_ascii=False))
    write(os.path.join(folder, "release.json"), '{"version": "0.1.0"}')
    write(os.path.join(folder, "收更新.bat"), "@echo off\nREM input( 在註解裡不算\npy tools\\receive.py\n")
    write(os.path.join(folder, "tools", "receive.py"), "from core import receivemark\n")
    return folder


def fake_root(d):
    root = os.path.join(d, "hub")
    for rel in ("docs/apps.json", "docs/交接.md", "README.md", "CLAUDE.md"):
        dst = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(os.path.join(ROOT, *rel.split("/")), dst)
    os.makedirs(os.path.join(root, "docs", "icons"), exist_ok=True)
    return root


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


class AddAppTest(unittest.TestCase):
    def test_writes_list_handover_and_names(self):
        with tempdir() as d:
            root, folder, said = fake_root(d), new_tool(d), []
            before = read(root, "docs", "apps.json")
            self.assertEqual(add_app.main([folder], root=root, out=said.append), 0)
            self.assertEqual(read(root, "docs", "apps.json"), before)                   # 沒加 --write：什麼都不改
            self.assertEqual(add_app.main([folder, "--write"], root=root, out=said.append), 0)
            text = read(root, "docs", "apps.json")
            self.assertTrue(text.startswith(before.rstrip()[:-len("\n ]\n}")]))          # 原本的一個字都沒動
            cfg = json.loads(text)
            config.validate(cfg)
            app = cfg["apps"][-1]
            self.assertEqual((app["id"], app["owner"]["clone"], app["owner"]["receive"]), ("newtool", "D:\\NewTool", "收更新.bat"))
            self.assertNotIn("receive_asks", app["owner"])
            self.assertEqual(localapps.compare(app, json.loads(read(folder, "yeep.json"))), [])
            row = next(ln for ln in read(root, "docs", "交接.md").splitlines() if ln.startswith("| New Tool |"))
            self.assertIn("`D:\\NewTool` | `收更新.bat` | 沒有 |", row)
            for f in ("README.md", "CLAUDE.md"):
                self.assertIn("、New Tool", read(root, f))
            self.assertIn("capture_shots.py 加一步 newtool()", "\n".join(said))
            self.assertEqual(add_app.main([folder, "--write"], root=root, out=said.append), 1)      # 第二次：已經有了
            self.assertEqual(json.loads(read(root, "docs", "apps.json")), cfg)

    def test_plain_line_comes_along(self):
        """yeep.json 有寫 plain 的（Lemma 是第一個）：以前會說「和 yeep.json 不一樣」，整個加不進去。"""
        with tempdir() as d:
            root, folder, said = fake_root(d), new_tool(d, plain="給完全不懂的人看的一句話"), []
            self.assertEqual(add_app.main([folder, "--write"], root=root, out=said.append), 0, said)
            app = json.loads(read(root, "docs", "apps.json"))["apps"][-1]
            self.assertEqual(app["plain"], "給完全不懂的人看的一句話")

    def test_cover_comes_along_or_a_pattern_is_made(self):
        """新軟體一加進來就有封面（v0.67.0）：自己帶的看得懂就用，沒有或看不懂就照顏色做一張。"""
        from yeephub import covers
        own = covers.auto_svg("orbit", "#ff0000")
        for cover, body, want in ((None, None, None), ("waves", None, "waves"), ("art/c.svg", own, own), ("art/c.svg", "<svg", None)):
            with tempdir() as d:
                root, folder, said = fake_root(d), new_tool(d, cover=cover), []
                if body:
                    write(os.path.join(folder, "art", "c.svg"), body)
                self.assertEqual(add_app.main([folder, "--write"], root=root, out=said.append), 0)
                got = read(root, "docs", "covers", "newtool.svg")
                covers.parse(got)
                self.assertIn("newtool", json.loads(read(root, "docs", "covers", "index.json")))      # 網站的索引跟著加
                if want == own:
                    self.assertEqual(got, own)
                    self.assertFalse(any("自動圖樣" in s for s in said))
                else:
                    name = want or covers.pattern_of({"id": "newtool"})
                    self.assertEqual(got, covers.auto_svg(name, "#123456"))
                    self.assertTrue(any("自動圖樣" in s for s in said))

    def test_receive_that_asks_opens_a_window(self):
        with tempdir() as d:
            folder = new_tool(d)
            write(os.path.join(folder, "tools", "receive.py"), "ok = input('收下並發佈？')\n")
            app, todo = add_app.build_entry(localapps.validate(json.loads(read(folder, "yeep.json"))), folder, today=DAY)
            self.assertTrue(app["owner"]["receive_asks"])
            self.assertIn("receive.py:1", "\n".join(todo))
            self.assertIn("receivemark", "\n".join(todo))
            self.assertEqual(app["added"], "2026-12-25")

    def test_release_app_is_not_installed_into_the_dev_folder(self):
        with tempdir() as d:
            folder = new_tool(d, release={"windows": "NewTool-windows.zip"}, keep=["config/my.json"])
            app, _ = add_app.build_entry(localapps.validate(json.loads(read(folder, "yeep.json"))), folder)
            self.assertEqual(app["published"], {"kind": "github_release", "assets": {"windows": "NewTool-windows.zip"}})
            self.assertNotIn("D:\\NewTool", app["install"]["default_dirs"])
            self.assertIn("config/my.json", app["install"]["preserve"])

    def test_bad_input_changes_nothing(self):
        with tempdir() as d:
            root, said = fake_root(d), []
            before = read(root, "docs", "apps.json")
            for i, extra in enumerate(({"repo": None}, {"version": None}, {"launch": ["../evil.bat"]}, {"id": "tallomi"},
                                       {"accepts": ["Bad Key"]})):
                folder = new_tool(os.path.join(d, str(i)), **extra)
                try:
                    code = add_app.main([folder, "--write"], root=root, out=said.append)
                except config.ConfigError:
                    code = 1
                self.assertEqual(code, 1, extra)
            self.assertEqual(add_app.main(["不是資料夾"], root=root, out=said.append), 1)
            self.assertEqual(add_app.main(["--upload-pack=x/y"[2:]], root=root, out=said.append,
                                          fetcher=lambda r, p: self.fail("不該去抓")), 1)
            self.assertEqual(read(root, "docs", "apps.json"), before)

    def test_from_github_uses_temp_and_cleans_up(self):
        with tempdir() as d:
            root, used = fake_root(d), []

            def fetcher(repo, dst):
                used.append(dst)
                shutil.copytree(new_tool(d), dst)
            self.assertEqual(add_app.main(["Yeep112/NewTool"], root=root, out=lambda s: None, fetcher=fetcher), 0)
            self.assertFalse(os.path.exists(os.path.dirname(used[0])))

    @unittest.skipUnless(Image, "沒有 Pillow")
    def test_icon_is_128_square(self):
        with tempdir() as d:
            root, folder = fake_root(d), new_tool(d, icon="assets/i.png")
            os.makedirs(os.path.join(folder, "assets"))
            Image.new("RGB", (512, 256), "red").save(os.path.join(folder, "assets", "i.png"))
            self.assertEqual(add_app.main([folder, "--write"], root=root, out=lambda s: None), 0)
            with Image.open(os.path.join(root, "docs", "icons", "newtool.png")) as im:
                self.assertEqual(im.size, (128, 128))


if __name__ == "__main__":
    unittest.main()
