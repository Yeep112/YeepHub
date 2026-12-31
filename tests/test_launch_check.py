"""給別人用之前的 20 件事（v0.95.0，使用者 2026-12-31）：清單填了沒、工具抓不抓得到、自己的對比夠不夠。"""
import json
import os
import tempfile
import unittest

from tools import launch_check as L
from yeephub import covers
from yeephub.gui_base import THEMES
from yeephub.fsutil import rmtree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write(folder, rel, text=""):
    path = os.path.join(folder, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class OwnTest(unittest.TestCase):
    def test_our_own_list_is_filled_and_true(self):
        self.assertEqual(L.check(ROOT, first=True), [])

    def test_rule_names_every_item(self):
        with open(os.path.join(ROOT, "CLAUDE.md"), encoding="utf-8") as f:
            rule = f.read().split("## 給別人用之前")[1].split("\n## ")[0]
        for word in ("隱私權政策", "服務條款", "退款政策", "Cookie 政策", "同意視窗", "同意勾選", "多餘資料", "SDK", "誘導", "費用", "假評論", "沒根據", "替代文字", "分得清楚",
                     "鍵盤", "誰做的", "小孩", "電子報", "授權", "刪掉"):
            self.assertIn(word, rule)

    def test_text_is_readable_in_every_look(self):
        """字和背景 4.5:1 以上（v0.95.0：以前淺色、動漫、韓系的灰色小字只有 3.8～4.3）。"""
        for name, t in THEMES.items():
            for fg, backs in (("text", ("surface", "surface2", "wall", "pill")), ("sub", ("surface", "surface2")), ("muted", ("surface", "surface2", "bg", "wall", "pill")),
                              ("accent", ("surface", "surface2")), ("side_fg", ("side",)), ("side_sub", ("side",))):
                for bg in backs:
                    self.assertGreaterEqual(covers.contrast(t[fg], t[bg]), 4.5, (name, fg, bg))
        with open(os.path.join(ROOT, "docs", "covers", "index.json"), encoding="utf-8") as f:
            for aid, c in json.load(f).items():
                for one in (c, c.get("night") or c):
                    self.assertGreaterEqual(covers.contrast(one["strip"], one["ink"]), 4.5, aid)


class ToolTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="yeephub-launch-")
        self.addCleanup(rmtree, self.d)

    def fill(self, state="有", why="在 README"):
        write(self.d, "docs/上線檢查.md", L.HEAD.format(day="x") + "".join(f"| {i} | {n} | {state} | {why} |\n" for i, n in enumerate(L.ITEMS, 1)))

    def test_new_app_starts_with_nothing_done(self):
        said = []
        self.assertEqual(L.main([self.d], said.append), 1)
        self.assertIn("沒有 docs/上線檢查.md", said[0])
        self.assertEqual(L.main([self.d, "--new"], said.append), 0)
        self.assertEqual(L.main([self.d, "--new"], said.append), 1)                # 已經有的不蓋掉
        self.assertEqual(L.main([self.d], said.append), 0)                          # 平常的更新不擋
        self.assertEqual(len(L.check(self.d, first=True)), 20)                      # 第一次給別人：一項都不能少
        self.assertEqual(len(L.ITEMS), 20)

    def test_half_filled_list(self):
        self.fill(why="")
        self.assertEqual(len(L.check(self.d)), 20)
        self.fill(state="大概有")
        self.assertEqual(len(L.check(self.d)), 20)
        self.fill()
        self.assertEqual(L.check(self.d, first=True), [])

    def test_what_a_program_can_see(self):
        self.fill()
        write(self.d, "site/a.html", '<img src="x.png"><script src="https://www.googletagmanager.com/gtag/js"></script>')
        write(self.d, "site/b.js", "document.cookie = 'a=1';")
        write(self.d, "site/c.css", "@import url(https://fonts.googleapis.com/css2?family=X);")
        write(self.d, "site/fonts/x.woff2")
        got = L.look(self.d)
        self.assertEqual(sorted({n for n, _w in got}), [4, 8, 13, 19])
        self.assertTrue(any("清單寫「有」" in x for x in L.check(self.d)))
        self.fill(state="還沒", why="要改")                                          # 老實寫還沒的不重複唸
        self.assertEqual(L.check(self.d), [])
        for rel in ("site/a.html", "site/b.js", "site/c.css"):
            os.remove(os.path.join(self.d, *rel.split("/")))
        write(self.d, "site/fonts/OFL.txt")
        write(self.d, "site/ok.html", '<img alt="" src="x.png"><a href="https://github.com/x">連結不算載入</a><link rel="stylesheet" href="s.css">')
        write(self.d, "site/vendor/lib.js", "document.cookie = 1")
        self.assertEqual(L.look(self.d), [])


if __name__ == "__main__":
    unittest.main()
