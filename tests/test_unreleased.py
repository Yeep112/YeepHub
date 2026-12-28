"""推上去了，GitHub 卻沒做出安裝檔（v0.91.0）：不能寫「已發佈」，也不能沒有人知道。

2026-12-28 Notebook Launcher v1.3.4 收完，標籤推上去了，GitHub 做安裝檔的那一次停住六小時被取消：網站一直是 v1.3.3，
Yeep Hub 寫「已發佈」。全部用假的 GitHub，不連網。"""
import os
import time
import unittest
from unittest import mock

from tests.helpers import FakeNet, tempdir
from yeephub import config, demo, receivecheck
from yeephub import net as N
from yeephub.ai import tools
from yeephub.hub import Hub
from yeephub.hub_util import PUSHED, was_sent
from yeephub.installer import Installer
from yeephub.store import Store

REPO, OLD, NEW = "Yeep112/notebook-launcher", "a" * 40, "b" * 40


def run(name, conclusion="success", status="completed"):
    return {"name": name, "status": status, "conclusion": conclusion}


def github(released="1.3.3", main=NEW, runs=()):
    def rel(v):
        return {"tag_name": "v" + v, "published_at": "2026-12-27T00:00:00Z", "body": "- 新功能", "assets": []}
    raw = {(REPO, NEW, "notebook_launcher.py"): b'VERSION = "1.3.4"\n'}
    return FakeNet(refs={REPO: {"main": main, "pending": NEW}}, raw=raw, releases={REPO: [rel(released)]},
                   runs={(REPO, NEW): list(runs)}, compare={(REPO, main, NEW): "identical" if main == NEW else "ahead"})


def make(d, net, owner=True):
    cfg = config.load()
    cfg["apps"] = [a for a in cfg["apps"] if a["id"] == "notebook"]
    clone = config.expand(cfg["apps"][0]["owner"]["clone"])
    hub = Hub(cfg=cfg, store=Store(os.path.join(d, "data", "state.json")), net=net, inst=Installer(os.path.join(d, "data")), platform="windows",
              exists=(lambda p: p.startswith(clone)) if owner else (lambda p: False), offline_mode=False,
              proc_runner=lambda *a, **k: None, owner_check=lambda apps, ex: owner)
    hub.marks = False
    return hub


class UnreleasedTest(unittest.TestCase):
    def look(self, hub, after=0):
        """過了 after 秒再檢查一次 → 卡片的資料。"""
        t = time.time() + after
        with mock.patch("yeephub.hub_receive.time.time", return_value=t):
            hub.refresh(auto=False)
        return hub.view(hub.app("notebook"))["unreleased"]

    def test_normal_release_says_nothing(self):
        with tempdir() as d:
            hub = make(d, github(runs=[run("publish", None, "in_progress")]))
            self.assertIsNone(self.look(hub))                                  # 剛推上去：平常要做 5～7 分鐘
            self.assertIsNone(self.look(hub, 20 * 60))
            hub.net = github("1.3.4")
            self.assertIsNone(self.look(hub, 25 * 60))
            self.assertEqual(hub.store.section("unreleased"), {})              # 跟上了：不留著

    def test_cancelled_is_said_at_once(self):
        with tempdir() as d:
            hub = make(d, github(runs=[run("test-macos"), run("test / test-macos", "cancelled"), run("publish", "skipped")]))
            got = self.look(hub)
            self.assertEqual((got["version"], got["latest"], got["state"]), ("1.3.4", "1.3.3", "failure"))
            self.assertIn("v1.3.4 還沒有真的發佈", got["text"])
            self.assertIn("別人拿到的還是 v1.3.3", got["text"])

    def test_stuck_and_forgotten(self):
        with tempdir() as d:
            hub = make(d, github(runs=[run("test / test-macos", None, "in_progress")]))
            self.assertIsNone(self.look(hub))
            self.assertIn("可能停住了", self.look(hub, 70 * 60)["text"])
        with tempdir() as d:
            hub = make(d, github(runs=[run("test-macos")]))                    # 測試過了，做安裝檔的那一次根本沒開始
            self.assertIsNone(self.look(hub))
            self.assertIn("沒有做出安裝檔", self.look(hub, 40 * 60)["text"])

    def test_not_received_yet_is_not_this(self):
        with tempdir() as d:
            hub = make(d, github(main=OLD, runs=[run("test-macos", "cancelled")]))
            self.assertIsNone(self.look(hub, 90 * 60))

    def test_only_the_owner_sees_it(self):
        with tempdir() as d:
            net = github(runs=[run("publish", "cancelled")])
            self.assertIsNone(self.look(make(d, net, owner=False)))
            hub = make(d, net)
            self.look(hub)
            hub.ui_set("present", True)
            self.assertIsNone(hub.view(hub.app("notebook"))["unreleased"])     # 展示模式

    def test_everywhere_it_is_said(self):
        with tempdir() as d:
            hub = make(d, github(runs=[run("publish", "cancelled")]))
            self.look(hub)
            self.assertTrue(any("還沒有真的發佈" in i["text"] for i in hub.health()))
            text = hub.ask_text("notebook")
            self.assertIn("https://github.com/Yeep112/notebook-launcher/actions", text)
            self.assertIn("不要替我發佈", text)
            row, = hub.pending_summary()
            self.assertIsNone(row["pending"])
            self.assertIn("v1.3.4 還沒有真的發佈", row["unreleased"])
            line = f"{row['app']}：沒有待收，但是 {row['unreleased']}"
            self.assertEqual(receivecheck.parse_pc(line)["Notebook Launcher"]["version"], None)       # check_receive.py 看得懂

    def test_ai_line(self):
        with tempdir() as d:
            hub = make(d, github(runs=[run("publish", "cancelled")]))
            self.look(hub)
            ctx = mock.Mock(hub=hub)
            ctx.main = lambda f: f()
            self.assertIn("沒有待收，但是 v1.3.4 還沒有真的發佈", str(tools.t_pending_summary(ctx, {})))

    def test_activity_does_not_say_published(self):
        with tempdir() as d:
            hub = make(d, github(main=OLD))
            hub.refresh(auto=False)
            hub.owners["notebook"].setdefault("clone", d)

            def receive(*a, **k):                                              # 收完：main 換了、Release 還沒有
                hub.net = github(runs=[run("publish", None, "in_progress")])
                return 0, 5.0
            with mock.patch("yeephub.hub_receive.owner.run_receive", receive):
                done, _secs = hub.receive("notebook")
            self.assertTrue(done)
            said = hub.events(kinds=("receive",))[0]["text"]
            self.assertEqual(said, f"收更新 v1.3.4：{PUSHED}")
            self.assertNotIn("已發佈", said)
            self.assertTrue(was_sent(said))
            self.assertEqual(hub.receive_stats()[0]["ok"], 1)                  # 這台電腦要做的都做完了：不算沒收成
            self.assertEqual(tools._log_line(hub, hub.last_receive("notebook"))["result"], PUSHED)

    def test_remembered_results_are_asked_again(self):
        """測試跑完的結果會記住；發佈時同一個 commit 又跑了一次，記住的裡面沒有。"""
        n = N.Net()
        answers = [{"check_runs": [run("test-macos")]}, {"workflow_runs": []}, {"check_runs": [run("publish", None, "in_progress")]}]
        with mock.patch.object(n, "get_json", side_effect=answers):
            n.check_runs(REPO, NEW)
            self.assertEqual([r["name"] for r in n.check_runs(REPO, NEW)], ["test-macos"])
            self.assertEqual([r["name"] for r in n.check_runs(REPO, NEW, fresh=True)], ["publish"])


class ScreenTest(unittest.TestCase):
    def test_right_side_lists_it(self):
        from tests.test_small_windows import HAVE_TK
        if not HAVE_TK:
            self.skipTest("沒有 Tk")
        import tkinter as tk
        from yeephub import gui
        hub, d = demo.make(owner_mode=True, home="wall")
        demo.calm(hub)
        late = {"version": "1.3.4", "latest": "1.3.3", "state": "failure", "why": "", "text": "v1.3.4 還沒有真的發佈：停住了，別人拿到的還是 v1.3.3"}
        real = hub.unreleased
        root = tk.Tk()
        try:
            hub.unreleased = lambda aid: late if aid == "notebook" else real(aid)
            win = gui.HubWindow(root, hub)
            number, words, rows = win.side_rows()
            row = [r for r in rows if r.get("aid") == "notebook" and r["kind"] == "fix"]
            self.assertEqual([r["text"] for r in row], [late["text"]])
            self.assertNotIn("都收完了", words)
            self.assertEqual((number, words), (1, "個要請 Claude 修"))
            win.close()
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass
            demo.cleanup(d)


if __name__ == "__main__":
    unittest.main()
