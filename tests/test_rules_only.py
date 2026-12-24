"""只改規則、功能沒變的版本，和「電腦當時太忙」（v0.55.0）。收更新的內容、worklog 都是編的，不用真的紀錄。"""
import unittest

from tests.helpers import FakeNet, app_cfg
from tests.test_check_receive import FakeNet as CheckNet
from tools import check_receive
from yeephub import demo, receivecheck as RC, receivelog as RL, sources

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

LOG = """# 開發紀錄

## 進行中

## v1.2.2（2030-01-02）— 甲（只改規則）｜狀態：已推 pending

- 一

### 追加（2030-01-02）

## v1.2.1（2030-01-01）— 乙（只改規則）

## v1.2.0（2029-12-30）— 真的改了功能

## 2029-12-01 v1.1.9 追加：日期開頭的不算
"""


def busy_tail(times="5.4", items="介面流暢度"):
    return ["最花時間的 5 項：", f"✗ 1 / 6 項沒有通過：{items}",
            f"  → 先看這個：電腦這次比平常慢 {times} 倍（速度基準 597 ms，不忙的時候 110 ms）。",
            "自我測試沒有通過，所以沒有上傳", "請按任意鍵繼續 . . ."]


class RulesOnlyTest(unittest.TestCase):
    def pend(self, ver="1.2.2"):
        return {"version": ver, "worklog": {"versions": sources.worklog_versions(LOG)}}

    def test_versions_and_marks(self):
        self.assertEqual(sources.worklog_versions(LOG), [["1.2.2", True], ["1.2.1", True], ["1.2.0", False]])

    def test_every_unpublished_version_must_be_rules_only(self):
        self.assertTrue(sources.rules_only(self.pend(), "1.2.0"))
        self.assertTrue(sources.rules_only(self.pend(), "1.2.1"))
        self.assertFalse(sources.rules_only(self.pend(), "1.1.0"))        # 下面疊著一版改了功能、還沒發佈
        self.assertFalse(sources.rules_only(self.pend("1.2.3"), "1.2.0"))   # worklog 還沒寫這一版：不猜
        self.assertFalse(sources.rules_only(self.pend(), None))
        self.assertFalse(sources.rules_only({"version": "1.2.2", "worklog": None}, "1.2.0"))

    def test_old_cache_is_read_again_once(self):
        app = app_cfg("magictool")
        repo = app["repo"]
        net = FakeNet(refs={repo: {"main": "m", "pending": "p"}}, runs={(repo, "p"): []}, compare={(repo, "m", "p"): "ahead"},
                      raw={(repo, "p", app["owner"]["pending"]["version_from"]["file"]): b'{"version": "1.2.2"}',
                           (repo, "p", "docs/worklog.md"): LOG.encode()})
        cache = {"p": {"title": "舊的紀錄", "points": []}}
        self.assertTrue(sources.rules_only(sources.pending(app, net, cache), "1.2.0"))
        n = len([c for c in net.calls if c[-1] == "docs/worklog.md"])
        sources.pending(app, net, cache)
        self.assertEqual(len([c for c in net.calls if c[-1] == "docs/worklog.md"]), n)

    def test_claim_is_checked_against_the_files(self):
        ver = {"filename": "app/main.py", "patch": '@@ -1 +1 @@\n-VERSION = "1.2.0"\n+VERSION = "1.2.2"'}
        docs = [{"filename": "CLAUDE.md"}, {"filename": "release.json"}, {"filename": "docs/version.js"}]
        self.assertEqual(RC.really_quiet(docs + [ver]), [])
        code = {"filename": "app/plot.py", "patch": "@@ -1 +1 @@\n-x = 1\n+x = y"}
        self.assertEqual(RC.really_quiet(docs + [ver, code, {"filename": "a.png"}]), ["app/plot.py", "a.png"])

        class Net(CheckNet):
            files = docs

            def raw(self, repo, sha, path, timeout=15):
                if path == "docs/worklog.md":
                    return "## v9.9.9（2030-01-02）— 甲（只改規則）\n".encode()
                return super().raw(repo, sha, path)

            def raw_json(self, repo, sha, path, timeout=15):
                return {"version": "1.0.0", "notes": []}

            def tree_size(self, repo, sha):
                return 1000

            def get_json(self, url, timeout=15):
                return {"files": self.files}
        said = []
        self.assertEqual(check_receive.main(["magictool"], net=Net(), out=said.append), 0)
        self.assertIn(sources.QUIET_TEXT, said[0])
        Net.files, said = docs + [code], []
        check_receive.main(["magictool"], net=Net(), out=said.append)
        self.assertIn("app/plot.py", said[0])
        self.assertNotIn(sources.QUIET_TEXT, said[0])


class PcBusyTest(unittest.TestCase):
    def test_only_speed_items_on_a_slow_computer(self):
        self.assertEqual(RL.diagnose(busy_tail())["key"], "pc_busy")
        self.assertEqual(RL.diagnose(busy_tail(items="介面流暢度、軟體視窗"))["key"], "tests")     # 別的也沒過：是程式
        self.assertEqual(RL.diagnose(busy_tail(times="1.2"))["key"], "tests")                        # 沒慢多少
        self.assertEqual(RL.diagnose(["✗ 1 / 6 項沒有通過：介面流暢度", "自我測試沒有通過，所以沒有上傳"])["key"], "tests")            # 電腦不慢：是程式變慢
        self.assertEqual(RL.local_only(RL.diagnose(busy_tail()), "success")["key"], "pc_busy")

    def make(self):
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        return hub

    def test_button_stays_and_repeats_are_told(self):
        hub = self.make()
        aid = next(a["id"] for a in hub.apps() if hub.view(a).get("can_receive"))
        tail = busy_tail()
        ver = hub.view(hub.app(aid))["pending"]["version"]
        log = []
        hub.receive_log = lambda: log
        row = {"app": aid, "version": ver, "at": 1000.0, "done": False, "still_pending": True, "why": RL.diagnose(tail), "tail": tail}
        log.append(dict(row))
        v = hub.view(hub.app(aid))
        self.assertTrue(v["can_receive"])
        self.assertFalse(v["receive_blocked"])
        self.assertIn("電腦忙，等一下再收一次", v["receive_note"])
        self.assertEqual(v["receive_fail"]["why"]["title"], "電腦忙，等一下再收一次")
        self.assertNotIn("再收也會一樣", v["receive_note"])
        log.append(dict(row, at=1001.0))
        self.assertIn("重新開機", hub.receive_fail(aid)["why"]["next"])
        log.append(dict(row, at=1002.0, why=RL.local_only(RL.diagnose(["FAILED tests/test_a.py"]), "success")))
        self.assertFalse(hub.view(hub.app(aid))["can_receive"])                 # 真的測試沒過：照舊擋


@unittest.skipUnless(HAVE_TK, "沒有螢幕")
class QuietGuiTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        self.aid = next(a["id"] for a in self.hub.apps() if self.hub.view(a).get("can_receive"))
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        self.win.close()
        self.root.destroy()

    def quiet(self):
        pend = self.hub.view(self.hub.app(self.aid))["pending"]
        pend["worklog"]["versions"] = [[pend["version"], True], ["0.9.0", False]]
        self.win.refresh_data() if hasattr(self.win, "refresh_data") else self.win.rebuild()
        self.gui._pump(self.root, 4)

    def test_card_says_later_and_nothing_nags(self):
        n = self.win.ready_count()[0]
        self.quiet()
        card = self.win.cards[self.aid]
        card.refresh(self.hub.view(card.app))
        self.assertTrue(card.v["rules_only"])
        texts = []

        def walk(w):
            for c in w.winfo_children():
                if "text" in c.keys():
                    texts.append(str(c.cget("text")))
                walk(c)
        walk(card)
        self.assertTrue(any(sources.QUIET_TEXT in x for x in texts))
        self.assertFalse(card.receive_btn.instate(["disabled"]))                 # 想收照樣能收
        self.assertEqual(self.win.ready_count()[0], n - 1)
        self.assertNotIn(self.aid, [a["id"] for _k, _n, items in self.win.shelf_apps() for a, s in items if "待收" in s])
        self.assertNotIn(("receive", self.aid), [(k, a) for k, a, _v in self.hub.news_to_tell()])
        self.assertEqual(self.win.receive_cards()[-1].app["id"], self.aid)
        dlg = self.win.open_receive_batch()
        self.assertFalse(dlg.vars[self.aid].get())                               # 先不勾，要收自己勾
        dlg.close()


if __name__ == "__main__":
    unittest.main()
