"""讀不到 GitHub 的時候（v0.90.2，2026-12-27）：上次看到的留著、寫幾點看的、換一條路再試一次。

那天晚上使用者電腦上的 Magic Tool、LowTempAnalysis、Daybook、Magpie 都有做好的版本在等，卡片卻寫「沒有待收」：
讀 release.json 失敗一次，版本就變成「不知道」，蓋掉上次讀到的。全部用假的 GitHub，不連網。"""
import email.message
import errno
import json
import os
import time
import unittest
import urllib.error

from tests.helpers import FakeNet, tempdir
from tests.test_hub import REPO, SHAP, github, make_hub
from yeephub import demo, owner, receivecheck, sources
from yeephub import net as N
from yeephub.ai import tools

OLD, NEW, MAIN = "a" * 40, "b" * 40, "c" * 40
PASSED = [{"name": "Windows", "status": "completed", "conclusion": "success"}]
RAW, API = "https://raw.githubusercontent.com", "https://api.github.com"
NO_NET = OSError(errno.ENETUNREACH, "Network is unreachable")            # 代碼每個系統不一樣


class Body:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data


def fake_github(answers, seen):
    """answers：[(網址裡有這段, bytes 或 HTTP 狀態碼 或 例外)]，照順序找第一個。"""
    def opener(req, timeout):
        seen.append(req.full_url)
        for part, got in answers:
            if part in req.full_url:
                if isinstance(got, int):
                    raise urllib.error.HTTPError(req.full_url, got, "x", email.message.Message(), None)
                if isinstance(got, Exception):
                    raise got
                return Body(got)
        raise AssertionError(req.full_url)
    return opener


class SecondWayTest(unittest.TestCase):
    """net.py：第一條路讀不到就換 API 再試一次。"""

    def net(self, *answers):
        self.seen = []
        return N.Net(opener=fake_github(answers, self.seen))

    def test_file_is_read_the_other_way(self):
        for code in (429, 404, 500):
            n = self.net((RAW, code), ("/contents/docs/a%20b.md?ref=" + OLD, b"ok"))
            self.assertEqual(n.raw("Y/x", OLD, "docs/a b.md"), b"ok")
            self.assertEqual([u.split("/")[2] for u in self.seen], ["raw.githubusercontent.com", "api.github.com"])
        n = self.net((RAW, TimeoutError("timed out")), (API, b"ok"))         # github.com 剛剛才回過話：只是這一台慢
        self.assertEqual(n.raw("Y/x", OLD, "a"), b"ok")

    def test_both_ways_fail(self):
        with self.assertRaises(N.NetError) as cm:
            self.net((RAW, 404), (API, 404)).raw("Y/x", OLD, "a")
        self.assertEqual(cm.exception.status, 404)                          # 真的沒有這個檔
        with self.assertRaises(N.NetError) as cm:
            self.net((RAW, 404), (API, 500)).raw("Y/x", OLD, "a")
        self.assertEqual(cm.exception.status, 500)                          # 一個說沒有、一個沒回答：不能當成沒有
        with self.assertRaises(N.NetError) as cm:
            self.net((RAW, NO_NET), (API, NO_NET)).raw("Y/x", OLD, "a")
        self.assertTrue(cm.exception.offline)

    def test_same_commit_is_read_once(self):
        n = self.net((RAW, b"1"))
        for _ in range(3):
            n.raw("Y/x", OLD, "a"), n.raw("Y/x", OLD, "b"), n.raw("Y/x", "main", "a")
        self.assertEqual(sum("/" + OLD + "/" in u for u in self.seen), 2)       # 同一個 commit：內容不會變
        self.assertEqual(sum("/main/" in u for u in self.seen), 3)              # 分支會變：每次都讀
        big = self.net((RAW, b"x" * (N.Net.FILE_MAX + 1)))
        big.raw("Y/x", OLD, "a"), big.raw("Y/x", OLD, "a")
        self.assertEqual(len(self.seen), 2)                                      # 很大的不佔記憶體
        for i in range(N.Net.FILES_KEEP + 5):
            n.raw("Y/x", OLD, str(i))
        self.assertLessEqual(len(n._files), N.Net.FILES_KEEP)

    def test_branches_are_read_the_other_way(self):
        rows = json.dumps([{"ref": "refs/heads/main", "object": {"sha": MAIN}}, {"ref": "refs/heads/claude/x", "object": {"sha": OLD}}]).encode()
        n = self.net(("info/refs", 429), ("/git/matching-refs/heads?", rows))
        self.assertEqual(n.refs("Y/x"), {"main": MAIN, "claude/x": OLD})
        n = self.net(("info/refs", NO_NET))
        with self.assertRaises(N.NetError) as cm:
            n.refs("Y/x")
        self.assertTrue(cm.exception.offline)
        self.assertEqual(len(self.seen), 1)                                      # 沒網路：不多試，馬上停


class Unread(FakeNet):
    """分支看得到，檔案讀不到。"""
    why = 429

    def raw(self, repo, ref, path, timeout=15):
        self._check(("raw", repo, ref, path))
        raise N.NetError(f"GitHub 回應 {self.why}", status=self.why)


class KeepLastTest(unittest.TestCase):
    APP = {"id": "x", "name": "X", "repo": "Y/x", "owner": {"pending": {"kind": "branch", "version_from": {"file": "release.json", "json": "version"}}}}
    TALLOMI = {"id": "t", "name": "T", "repo": "Y/t", "owner": {"pending": {"kind": "tallomi_update_json"}}}

    def first(self):
        worklog = "## v2.0.0（2026-12-27）— 新的樣子\n\n- 甲\n".encode()
        net = FakeNet(refs={"Y/x": {"main": MAIN, "pending": OLD}}, runs={("Y/x", OLD): [{"name": "Windows", "status": "in_progress"}]},
                      raw={("Y/x", OLD, "release.json"): json.dumps({"version": "2.0.0", "notes": ["新的樣子"]}).encode(),
                           ("Y/x", OLD, "docs/worklog.md"): worklog})
        return sources.pending(self.APP, net, {})

    def test_same_commit_unread_is_still_known(self):
        was = self.first()
        net = Unread(refs={"Y/x": {"main": MAIN, "pending": OLD}}, runs={("Y/x", OLD): PASSED})
        now = sources.pending(self.APP, net, {}, was)
        self.assertEqual((now["version"], now["notes"], now["worklog"]["title"]), ("2.0.0", ["新的樣子"], "新的樣子"))
        self.assertEqual((was["ci_state"], now["ci_state"]), ("running", "success"))        # 雲端的結果照樣是現在的

    def test_new_commit_unread_says_so(self):
        net = Unread(refs={"Y/x": {"main": MAIN, "pending": NEW}}, runs={("Y/x", NEW): PASSED})
        for before, newer in ((self.first(), True), (None, False), ({"version": None, "sha": OLD}, False)):
            with self.assertRaises(N.NetError) as cm:
                sources.pending(self.APP, net, {}, before)
            self.assertEqual(cm.exception.newer, newer)
        self.assertEqual(receivecheck.check(self.APP, net)[0], "unknown")          # 查不到，不是「可以收 v?」

    def test_tallomi_package(self):
        body = json.dumps({"version": "1.2.3", "ci": {"result": "passed", "passed": 9}, "notes": ["甲"]}).encode()
        was = sources.pending(self.TALLOMI, FakeNet(refs={"Y/t": {"pending": OLD}}, raw={("Y/t", OLD, "update.json"): body}))
        self.assertEqual(sources.pending(self.TALLOMI, Unread(refs={"Y/t": {"pending": OLD}}), {}, was), was)
        with self.assertRaises(N.NetError) as cm:
            sources.pending(self.TALLOMI, Unread(refs={"Y/t": {"pending": NEW}}), {}, was)
        self.assertTrue(cm.exception.newer)

    def test_missing_worklog_is_asked_once(self):
        net = FakeNet(refs={"Y/x": {"pending": OLD}}, raw={("Y/x", OLD, "release.json"): b'{"version": "1"}'})
        seen = {}
        sources.pending(self.APP, net, seen), sources.pending(self.APP, net, seen)
        self.assertEqual(sum(c[-1] == "docs/worklog.md" for c in net.calls if c[0] == "raw"), 1)
        gone = {}
        sources._worklog(Unread(), "Y/x", OLD, "1", gone)                           # 沒回答的不算「沒有」
        self.assertEqual(gone, {})


class HubKeepsTest(unittest.TestCase):
    def hub(self, d):
        hub, _folder = make_hub(d, github(pending="1.2.0", runs=PASSED), owner=True)
        self.assertEqual(hub.refresh(auto=False), {})
        self.assertEqual(self.view(hub)["pending"]["version"], "1.2.0")
        return hub

    def view(self, hub):
        return hub.view(hub.app("magictool"))

    def block(self, hub, sha=SHAP):
        """GitHub 的檔案讀不到了；sha：pending 現在是哪一個 commit。"""
        was = hub.net
        hub.net = Unread(refs={REPO: dict(was.refs_[REPO], pending=sha), "Yeep112/tallomi": was.refs_["Yeep112/tallomi"]}, runs={(REPO, sha): PASSED})
        return was

    def test_card_never_says_nothing_is_waiting(self):
        with tempdir() as d:
            hub = self.hub(d)
            at = self.view(hub)["pending_at"]
            was = self.block(hub)
            hub.refresh(auto=False)
            v = self.view(hub)
            self.assertEqual(v["pending"]["version"], "1.2.0")                        # 同一個 commit：知道還是這一版
            self.assertIsNone(v["pending_miss"])
            self.assertTrue(v["can_receive"])
            self.block(hub, NEW)                                                       # 換了一版，讀不到是哪一版
            errors = hub.refresh(auto=False)
            self.assertIn("magictool:pending", errors)
            self.assertNotIn("*", errors)                                              # 不是沒網路
            v = self.view(hub)
            self.assertEqual(v["pending"]["version"], "1.2.0")
            self.assertEqual(v["pending_miss"], {"newer": True})
            self.assertGreaterEqual(v["pending_at"], at)
            self.assertFalse(v["can_receive"])                                         # 確定收得了才顯示能收
            self.assertIn("有新的一版", v["receive_note"])
            hub.net = was
            hub.refresh(auto=False)
            self.assertIsNone(self.view(hub)["pending_miss"])
            self.assertTrue(self.view(hub)["can_receive"])

    def test_old_failure_is_not_said_about_the_new_one(self):
        """1.81.113 沒收成、1.81.114 已經推了但讀不到：卡片一直說「再收也會一樣，請它修好、推新的一版」。"""
        with tempdir() as d:
            hub = self.hub(d)
            hub.store.section("receive_log")["items"] = [{"app": "magictool", "version": "1.2.0", "at": time.time(), "done": False, "still_pending": True,
                                                          "why": {"key": "tests", "title": "測試沒過", "next": "請它修"}, "tail": ["x"]}]
            v = self.view(hub)
            self.assertTrue(v["receive_blocked"])
            self.assertIn("測試沒過", v["receive_note"])
            self.block(hub, NEW)
            hub.refresh(auto=False)
            v = self.view(hub)
            self.assertFalse(v["receive_blocked"])
            self.assertIsNone(v["receive_fail"])
            self.assertIn("有新的一版", v["receive_note"])

    def test_tries_again_by_itself(self):
        """「新版一發佈就通知」那一輪記下分支變了，要是那一次剛好讀不到，以前要等到四小時後的檢查才會再看。"""
        with tempdir() as d:
            hub = self.hub(d)
            hub.quick_check(), hub.quick_after(hub.quick_check())
            was = self.block(hub, NEW)
            changed = hub.quick_check()
            self.assertIn("magictool", changed)
            hub.refresh(auto=True, only=changed), hub.quick_after(changed)
            self.assertEqual(self.view(hub)["pending_miss"], {"newer": True})
            was.refs_[REPO]["pending"] = NEW                                             # GitHub 又讀得到了
            was.runs_[(REPO, NEW)], was.raw_[(REPO, NEW, "release.json")] = PASSED, b'{"version": "1.3.0"}'
            hub.net = was
            changed = hub.quick_check()                                                 # 兩分鐘後：分支沒有再變，照樣再試
            self.assertIn("magictool", changed)
            hub.refresh(auto=True, only=changed), hub.quick_after(changed)
            self.assertEqual(self.view(hub)["pending"]["version"], "1.3.0")
            self.assertIsNone(self.view(hub)["pending_miss"])
            self.assertEqual(hub.quick_check(), set())                                   # 讀到了就不再跟
            self.block(hub, OLD)
            hub.refresh(auto=False)
            self.assertIn("magictool", hub.quick_check())                                # 自己按的那次讀不到，也會再試
            later = time.time() + hub.UNREAD_RETRY_S + 5
            hub.quick_check(now=later)
            self.assertNotIn("magictool", hub.store.section("quick_watch"))              # 最多試 20 分鐘

    def test_never_published_is_not_chased(self):
        with tempdir() as d:
            hub = self.hub(d)
            hub.net = FakeNet(refs={REPO: {}, "Yeep112/tallomi": {}})
            hub.refresh(auto=False)
            self.assertNotIn("magictool", hub.store.section("quick_watch"))

    def test_others_are_still_checked(self):
        with tempdir() as d:
            hub = self.hub(d)
            self.block(hub, NEW)
            hub.refresh(auto=False)
            self.assertEqual({c[1] for c in hub.net.calls if c[0] == "refs"}, {REPO, "Yeep112/tallomi"})        # 一個讀不到，其他的照查


class Ctx:
    hub = None

    @staticmethod
    def main(fn):
        return fn()


class SayWhenTest(unittest.TestCase):
    """畫面和 AI 看到的字。"""

    def setUp(self):
        self.hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        self.aid = next(a for a, info in self.hub.owners.items() if info and owner.can_receive(self.hub.store.get_cache(a, "pending")[0])[0])
        self.pend = self.hub.store.get_cache(self.aid, "pending")[0]
        self.at = time.time() - 3 * 86400
        self.hub.store.put_cache(self.aid, "pending", self.pend, now=self.at)

    def summary(self):
        Ctx.hub, name = self.hub, self.hub.app(self.aid)["name"]
        rows = [x.strip().strip('",') for x in tools.t_pending_summary(Ctx, {})[0]["text"].split("\n")]
        line = next(x for x in rows if x.startswith(name + "："))
        return line, receivecheck.parse_pc(line)[name]

    def test_ai_is_told_when_it_was_seen(self):
        self.hub.pending_miss = {self.aid: {"newer": False}}
        line, row = self.summary()
        self.assertIn(time.strftime("%Y-%m-%d %H:%M", time.localtime(self.at)) + " 看的，剛才讀不到 GitHub", line)
        self.assertEqual(row["version"], str(self.pend["version"]))
        self.hub.store.put_cache(self.aid, "pending", None)
        line, row = self.summary()
        self.assertIn("不知道有沒有待收", line)
        self.assertNotIn("沒有待收", line.replace("不知道有沒有待收", ""))
        self.assertIsNone(row["version"])
        self.hub.pending_miss = {}
        self.assertTrue(self.summary()[0].endswith("：沒有待收"))

    def test_time_has_a_date_when_it_was_not_today(self):
        from yeephub.gui_cards import seen_at
        noon = time.mktime((2036, 3, 12, 12, 0, 0, 0, 0, -1))
        self.assertEqual(seen_at(noon - 3600, noon), "11:00 看的，剛才讀不到 GitHub")
        self.assertEqual(seen_at(noon - 86400, noon), "03/11 12:00 看的，剛才讀不到 GitHub")

    def window(self, home):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception:  # noqa: BLE001
            self.skipTest("沒有 Tk")
        from yeephub import gui
        self.hub.ui_set("home", home)
        win = gui.HubWindow(root, self.hub)
        self.addCleanup(lambda: (win.close(), root.destroy()))
        root.geometry("1280x860+0+0")
        gui._pump(root, 8)
        return gui, root, win

    def test_card(self):
        gui, root, win = self.window("cards")
        card = win.cards[self.aid]
        before = card.pend_lbl.cget("text")
        self.assertNotIn("讀不到", before)
        self.hub.pending_miss = {self.aid: {"newer": False}}
        win.refresh_cards()
        gui._pump(root, 4)
        self.assertIn("看的，剛才讀不到 GitHub", card.pend_lbl.cget("text"))
        self.assertIn(f"待收 v{self.pend['version']}", card.pend_lbl.cget("text"))
        self.assertFalse(card.receive_btn.instate(["disabled"]))
        self.hub.pending_miss = {self.aid: {"newer": True}}
        win.refresh_cards()
        gui._pump(root, 4)
        self.assertTrue(card.receive_btn.instate(["disabled"]))
        self.hub.pending_miss = {}
        win.refresh_cards()
        gui._pump(root, 4)
        self.assertEqual(card.pend_lbl.cget("text"), before)

    def test_wall(self):
        gui, root, win = self.window("wall")
        row = lambda: next(r for r in win.side_rows()[2] if r.get("aid") == self.aid)
        self.assertEqual(row()["kind"], "ready")
        self.assertNotIn("讀不到", row()["text"])
        self.hub.pending_miss = {self.aid: {"newer": False}}
        win.refresh_cards()
        self.assertEqual(row()["kind"], "ready")
        self.assertIn("看的，剛才讀不到 GitHub", row()["text"])
        self.hub.pending_miss = {self.aid: {"newer": True}}
        win.refresh_cards()
        self.assertEqual((row()["kind"], row()["btns"]), ("testing", []))
        self.assertIn("有新的一版", row()["text"])
        for aid in list(self.hub.owners):                                              # 只剩這一件：最上面那句也不能說「還在雲端測」
            if aid != self.aid:
                self.hub.store.put_cache(aid, "pending", None)
            pub = self.hub.store.get_cache(aid, "published")[0]
            if pub:
                self.hub.store.put_cache(aid, "published", dict(pub, version="0.0.1"))
        win.refresh_cards()
        self.assertEqual(win.side_rows()[1], "有新版，剛才讀不到 GitHub")


if __name__ == "__main__":
    unittest.main()
