"""tools/privacy_rule.py（v0.54.0）：每個 Yeep 軟體都有同一份「會涉及使用者隱私的改動先問」。全部在暫存資料夾裡做。"""
import os
import unittest

from tests.helpers import tempdir
from tools import add_app, privacy_rule as P
from tests.test_add_app import new_tool, fake_root


def read(*p):
    with open(os.path.join(*p), encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):                    # 換行照寫的（Windows 的文字模式會把 \n 換成 \r\n，就測不到了）
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


class PrivacyRuleTest(unittest.TestCase):
    def test_yeep_hub_has_it(self):
        rule = P.block()
        for word in ("這樣做會涉及我的隱私", "再三確認", "沒有明確同意就是不做"):
            self.assertIn(word, rule)
        self.assertEqual(P.plan(P.ROOT), {})

    def test_put_in_place_once_and_refresh(self):
        with tempdir() as d:
            said = []
            write(os.path.join(d, "CLAUDE.md"), "# 工具\r\n\r\n## 固定規則\r\n- 甲\r\n\r\n## 好幾個對話同時更新\r\n- 乙\r\n")
            write(os.path.join(d, "AGENTS.md"), "# AGENTS\n\n重點：\n- 甲\n")
            self.assertEqual(P.main([d], out=said.append), 1)                  # 只看：不改
            self.assertNotIn(P.TITLE, read(d, "CLAUDE.md"))
            self.assertEqual(P.main([d, "--write"], out=said.append), 0)
            text = read(d, "CLAUDE.md")
            self.assertEqual(text.count("\n"), text.count("\r\n"))              # 換行照原本的
            self.assertLess(text.index("- 甲"), text.index(P.TITLE))
            self.assertLess(text.index(P.TITLE), text.index("## 好幾個對話"))
            self.assertTrue(read(d, "AGENTS.md").endswith("- 甲\n" + P.SHORT + "\n"))
            self.assertEqual(P.main([d], out=said.append), 0)                   # 第二次：已經有了
            write(os.path.join(d, "CLAUDE.md"), text.replace("再三確認", "問一下"))
            self.assertEqual(P.main([d, "--write"], out=said.append), 0)        # 舊的內容換成最新的
            self.assertEqual(read(d, "CLAUDE.md"), text)

    def test_new_app_is_told_first(self):
        with tempdir() as d:
            root, folder, said = fake_root(d), new_tool(d), []
            add_app.main([folder], root=root, out=said.append)
            todo = said[said.index("還要做：") + 1]
            self.assertIn("privacy_rule.py", todo)
            self.assertEqual(P.main([folder, "--write"], out=said.append), 0)
            said = []
            add_app.main([folder], root=root, out=said.append)
            self.assertNotIn("privacy_rule.py", "\n".join(said))


if __name__ == "__main__":
    unittest.main()
