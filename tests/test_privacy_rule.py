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

    MORE = ("- **這個軟體自己多寫的一條**：照片放回去之前先確認是不是同一張。\n"
            "  - 底下再細講一點：檔名一樣、大小不一樣也要問。\n")

    def test_what_one_app_adds_is_kept_and_reported(self):
        """v0.58.0：Daybook 那邊使用者說的「規則和詢問不算保障」差點被 --write 蓋掉。"""
        rule = P.block()
        lines = rule.split("\n")
        at = next(i for i, x in enumerate(lines) if x.startswith("- 建議清單裡"))
        mine = "\n".join(lines[:at]) + "\n" + self.MORE + "\n".join(lines[at:])
        with tempdir() as d:
            path, said = os.path.join(d, "CLAUDE.md"), []
            rest = "\n" + "\n".join(sec for _t, sec in P.more_blocks()) + "\n## 別的\n- 乙\n"
            write(path, "# 工具\n\n" + mine + rest)
            self.assertEqual(P.main([d], out=said.append), 0)                   # 多寫的不算「不是最新的」
            self.assertIn("多寫了 2 行", said[0])
            self.assertIn("這個軟體自己多寫的一條", said[0])
            write(path, read(path).replace("再三確認", "問一下"))                 # 多寫＋有一條是舊的：只換舊的
            said.clear()
            self.assertEqual(P.main([d], out=said.append), 1)
            self.assertTrue(any("會換成最新寫法的" in x and "問一下" in x for x in said))
            self.assertEqual(P.main([d, "--write"], out=said.append), 0)
            self.assertEqual(read(path), "# 工具\n\n" + mine + rest)     # 多寫的還在原本的位置
        from tests.helpers import FakeNet
        net = FakeNet(refs={"Y/甲": {"main": "m"}}, raw={("Y/甲", "m", "CLAUDE.md"): mine.encode()})
        got = P.check_github([{"name": "甲", "repo": "Y/甲"}], net, rule, said.append)
        self.assertEqual([(n, fix) for n, _w, fix in got], [("甲", P.KEEP)])
        said.clear()
        P.remind(got, said.append)
        self.assertIn("不要刪掉", said[0])
        self.assertNotIn("--write", said[0])                                    # 不會叫人蓋掉

    def test_new_line_added_to_shared_rule(self):
        """共用的規則多了一條：每個軟體放進去，不會把別的當成多寫的。"""
        rule = P.block()
        old = "\n".join(x for x in rule.split("\n") if "規則和詢問" not in x and "技術上" not in x and "別的對話一定會" not in x)
        self.assertNotEqual(old, rule)
        self.assertEqual(P.put("# x\n\n" + old, rule), "# x\n\n" + rule)
        self.assertEqual(P.extras({"CLAUDE.md": old}.get, rule), [])

    def test_other_shared_sections_go_along(self):
        """v0.90.1：「通過的不重跑」那一節和隱私那一節一起放、一起檢查；自己的規則、只有重點的 AGENTS.md 不動。"""
        from tests.helpers import FakeNet
        more = P.more_blocks()
        self.assertEqual([t for t, _sec in more], list(P.MORE))
        (title, sec), (_t4, later), (_t2, alone), (_t3, launch) = more
        for word in ("不要因此打斷測試", "不要推正在測的那個分支", "下一個版本號", "使用者說停"):
            self.assertIn(word, later)
        for word in ("claude/rules", "不推 `pending`、不加版本號", "合進這一版", "照舊馬上出一版**：隱私"):
            self.assertIn(word, alone)
        for word in ("--failed", "檔案一模一樣", "有測試沒過不算被打斷", "不能為了這一條加跳過的方法"):
            self.assertIn(word, sec)
        self.assertIn("launch_check.py", launch)
        with tempdir() as d:
            own = "# 工具\n\n## 固定規則\n- 甲\n\n" + P.block() + "\n## 好幾個對話同時更新\n- 乙\n"
            write(os.path.join(d, "CLAUDE.md"), own)
            write(os.path.join(d, "AGENTS.md"), "# AGENTS\n\n- 甲\n" + P.SHORT + "\n")
            self.assertEqual(P.main([d], out=lambda s: None), 1)
            self.assertEqual(P.main([d, "--write"], out=lambda s: None), 0)
            text = read(d, "CLAUDE.md")
            self.assertEqual(text, own.replace("## 好幾個對話", sec + "\n" + later + "\n" + alone + "\n" + launch + "\n## 好幾個對話"))
            self.assertNotIn(title, read(d, "AGENTS.md"))
            self.assertEqual(P.main([d], out=lambda s: None), 0)
            write(os.path.join(d, "CLAUDE.md"), text.replace("log 裡真的看得到通過", "log 裡通過"))
            self.assertEqual(P.main([d, "--write"], out=lambda s: None), 0)
            self.assertEqual(read(d, "CLAUDE.md"), text)
        net = FakeNet(refs={"Y/甲": {"main": "m"}, "Y/乙": {"main": "m"}},
                      raw={("Y/甲", "m", "CLAUDE.md"): text.encode(), ("Y/乙", "m", "CLAUDE.md"): own.encode()})
        got = P.check_github([{"name": n, "repo": "Y/" + n} for n in ("甲", "乙")], net, P.block(), lambda s: None, P.more_blocks())
        self.assertEqual([(n, P.MORE[0].lstrip("# ") in w) for n, w, _fix in got], [("乙", True)])

    def test_a_rule_waiting_in_its_branch_is_not_a_reminder(self):
        """2026-12-27：只改規則不單獨出一版：放在 claude/rules 分支等下一版的，--github 說在那裡，不提醒；那裡也不是最新的照樣提醒。"""
        from tests.helpers import FakeNet
        old = "# 工具\n\n## 固定規則\n- 甲\n\n" + P.block() + "\n## 好幾個對話同時更新\n- 乙\n"
        new = P.changes({"CLAUDE.md": old}.get, P.block(), P.more_blocks())["CLAUDE.md"]
        apps, said = [{"name": n, "repo": "Y/" + n} for n in ("甲", "乙", "丙")], []
        net = FakeNet(refs={"Y/甲": {"main": "m", P.RULES: "r"}, "Y/乙": {"main": "m", P.RULES: "r"}, "Y/丙": {"main": "m"}},
                      raw={("Y/甲", "m", "CLAUDE.md"): old.encode(), ("Y/甲", "r", "CLAUDE.md"): new.encode(),
                           ("Y/乙", "m", "CLAUDE.md"): old.encode(), ("Y/乙", "r", "CLAUDE.md"): old.encode(), ("Y/丙", "m", "CLAUDE.md"): new.encode()})
        got = P.check_github(apps, net, P.block(), said.append, P.more_blocks())
        self.assertEqual([n for n, _w, _fix in got], ["乙"])
        self.assertIn("✓ 甲（claude/rules，等下一版一起收）", "\n".join(said))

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

    def test_github_and_private_repos_are_reminded_not_blocked(self):
        from tests.helpers import FakeNet
        rule = P.block()
        good, old = "# x\n\n" + rule, "# x\n\n" + rule.replace("再三確認", "問一下")
        apps = [{"name": n, "repo": "Y/" + n} for n in ("甲", "乙", "丙", "丁")] + [{"name": "Tallomi", "repo": "Y/t"}]
        net = FakeNet(refs={"Y/甲": {"main": "m"}, "Y/乙": {"main": "m", "pending": "p"}, "Y/丙": {"main": "m"}, "Y/丁": {"main": "m"}},
                      raw={("Y/甲", "m", "CLAUDE.md"): good.replace("\n", "\r\n").encode(),
                           ("Y/甲", "m", "AGENTS.md"): ("- 重點\n" + P.SHORT + "\n").encode(),
                           ("Y/乙", "m", "CLAUDE.md"): good.encode(), ("Y/乙", "p", "CLAUDE.md"): old.encode(),
                           ("Y/丙", "m", "CLAUDE.md"): "# 沒有".encode()})
        found = {n: w for n, w, _fix in P.check_github(apps, net, rule, lambda s: None)}
        self.assertEqual(set(found), {"乙", "丙", "丁"})               # 甲是最新的；Tallomi 是私人的，這裡不看
        self.assertIn("被改過", found["乙"])                            # 有待收的就看待收的
        self.assertIn("沒有隱私規則", found["丙"])
        self.assertEqual([x[0] for x in P.check_github(apps, FakeNet(offline=True), rule, lambda s: None)], ["GitHub"])   # 沒網路：說沒檢查到，不亂說誰漏了
        said = []
        self.assertEqual(P.main(["--github"], out=said.append, net=FakeNet()), 0)       # 全部漏了也不擋
        self.assertTrue(any("提醒" in x or "::warning" in x for x in said))

    def test_cloud_step_really_goes_online(self):
        """v0.55.0：整個雲端工作設成不連網，那一步沒有另外打開的話，每個都「讀不到」、看起來卻是通過。"""
        with open(os.path.join(P.ROOT, ".github", "workflows", "test.yml"), encoding="utf-8") as f:
            step = f.read().split("tools/privacy_rule.py --github")[0].rsplit("- name:", 1)[1]
        self.assertIn('YEEPHUB_TEST_NO_NETWORK: ""', step)

    def test_private_reads_github_branch(self):
        import subprocess
        from yeephub import fsutil
        with tempdir() as d:
            folder = os.path.join(d, "yeep-core")
            os.makedirs(folder)
            git = lambda *a: subprocess.run(["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@example.invalid"] + list(a),
                                            check=True, capture_output=True)
            git("init", "-q")
            write(os.path.join(folder, "CLAUDE.md"), "# 沒有\n")
            git("add", "."), git("commit", "-qm", "x"), git("update-ref", "refs/remotes/origin/main", "HEAD")
            write(os.path.join(folder, "CLAUDE.md"), P.block())                 # 只改了這裡、還沒推：不算
            said = []
            self.assertEqual([x[0] for x in P.check_private(d, P.block(), said.append, fetch=False)], ["yeep-core"])
            self.assertTrue(any("沒有 tallomi-dev 資料夾" in x for x in said))
            git("commit", "-qam", "y"), git("update-ref", "refs/remotes/origin/main", "HEAD")
            self.assertEqual(P.check_private(d, P.block(), said.append, fetch=False), [])
            fsutil.rmtree(folder)


if __name__ == "__main__":
    unittest.main()
