"""待收的版本能不能收、為什麼、要多久；剛發佈、網站還沒跟上；收更新的健康度和提醒。

從 test_v0150、test_v0160、test_v0200、test_v0250、test_v0290、test_v0310 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import json
import os
import shutil
import time
import unittest

from tests.helpers import FakeNet, app_cfg, isolate_marks
from yeephub import demo, estimate, owner, receivecheck, receivelog as RL, sources
from yeephub.ai import tools
from yeephub.yeep_core import receivemark as RM

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

SHA_MAIN, SHA_PEND = "a" * 40, "b" * 40


def fail_once(hub, aid, lines, key_done=False):
    pend, _ = hub.store.get_cache(aid, "pending")
    from yeephub import receivelog as RL
    why = RL.local_only(RL.diagnose(lines, key_done), pend.get("ci_state"))
    hub.store.section("receive_log").setdefault("items", []).append(
        {"app": aid, "version": pend["version"], "at": time.time(), "done": False, "secs": 30.0,
         "still_pending": True, "why": why, "tail": lines})
    return pend


def gui_all(w):
    out = [w]
    for c in w.winfo_children():
        out += gui_all(c)
    return out


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ReceivePlaceTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_receive_place_in_header(self):
        win, g = self.win, self.gui
        self.assertIsNotNone(win.recv_btn)
        n = win.pending_count()
        self.assertGreater(n, 0)
        win._hdr_labels(False)
        ok, fix = win.ready_count()                                  # v0.31.0：數字只算收得了的，收不了的另外寫
        self.assertEqual(ok + fix, n)
        self.assertEqual(win.recv_btn.cget("text"), f"⇩ 收更新 {ok}")              # v0.61.0：只寫按下去會收幾個
        self.assertEqual("要那個對話修" in win.recv_btn.tip, bool(fix))               # 收不了的幾個：滑鼠停著看得到
        win._hdr_labels(True)                                                # 很窄：只留符號
        self.assertEqual((win.recv_btn.cget("text"), win.check_btn.cget("text")), (f"⇩ {ok}", "⟳"))
        win._hdr_labels(False)
        win.recv_btn.invoke()
        g._pump(self.root, 3)
        dlg = win.receive_dlg
        self.assertIsNotNone(dlg)
        self.assertEqual(set(dlg.one_btns), {c.app["id"] for c in win.receive_cards()})
        aid, one = next((a, b) for a, b in dlg.one_btns.items() if not b.instate(["disabled"]))
        got = []
        win.cards[aid].on_receive = lambda: got.append(aid)
        one.invoke()                                                         # 只收這個：和卡片的收更新同一個按鈕
        self.assertEqual(got, [aid])
        self.assertIsNone(win.receive_dlg)

    def test_not_owner_has_no_receive_place(self):
        hub, d = demo.make(owner_mode=False)
        top = tk.Toplevel(self.root)
        try:
            win = self.gui.HubWindow(top, hub)
            self.assertIsNone(win.recv_btn)
            win.close()
        finally:
            top.destroy()
            demo.cleanup(d)


class NotesAndEstimateTest(unittest.TestCase):
    def test_notes_between(self):
        pub = {"version": "1.3.0", "date": "d3", "notes": ["c"],
               "history": [["1.2.0", "d2", ["b1", "b2"]], ["1.1.0", "d1", ["a"]], ["1.0.0", "d0", ["old"]]]}
        self.assertEqual([v for v, _d, _n in sources.notes_between(pub, "1.0.0")], ["1.3.0", "1.2.0", "1.1.0"])
        self.assertEqual([v for v, _d, _n in sources.notes_between(pub, "1.2.0")], ["1.3.0"])
        self.assertEqual([v for v, _d, _n in sources.notes_between(pub, None)], ["1.3.0"])
        self.assertEqual(sources.notes_between({"version": "1"}, "0.9")[0], ("1", "", []))

    def test_receive_estimate_uses_recent_five(self):
        hist = [1000, 1000, 1000, 60, 70, 80, 90, 100]
        lo, hi, basis = estimate.receive_range(hist, None)
        self.assertEqual((lo, round(hi)), (60, 120))
        self.assertIn("最近 5 次", basis)
        self.assertEqual(estimate.expected(hist), 80)
        self.assertEqual(estimate.expected([], 300), 300)
        self.assertEqual(estimate.expected([10, 20]), 15)
        self.assertEqual(estimate.remaining_text(600, 360), "大約還要 4 分鐘")
        self.assertEqual(estimate.remaining_text(600, 590), "快好了")
        self.assertEqual(estimate.remaining_text(600, 800), "比平常久一點")
        self.assertEqual(estimate.remaining_text(None, 10), "")


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ReceiveReminderTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_next_time(self):
        nt = self.gui.next_time
        t = time.mktime((2026, 12, 14, 22, 0, 0, 0, 0, -1))
        self.assertEqual(time.localtime(nt("23:00", t))[2:4], (14, 23))
        self.assertEqual(time.localtime(nt("21:00", t))[2:4], (15, 21))       # 過了：明天

    def test_receive_reminder_only_reminds(self):
        win = self.win
        self.assertIsNone(win.ask_receive_remind(answer="亂打"))
        at = win.ask_receive_remind(answer="23:00")
        self.assertEqual(win.receive_remind_at(), at)
        self.assertIsNotNone(win._remind_job)
        win.hub.ui_set("receive_remind_at", time.time() - 3600)               # 錯過了（那時沒開）：12 小時內還會提醒
        self.assertEqual(win.schedule_receive_remind(), 0)
        win.hub.ui_set("receive_remind_at", time.time() - 13 * 3600)          # 太久：算了
        self.assertIsNone(win.schedule_receive_remind())
        self.assertIsNone(win.receive_remind_at())
        receives = []
        win.start_batch = lambda *a, **k: receives.append(a)
        self.assertTrue(win.receive_remind())
        self.assertEqual(receives, [])                                         # 只提醒，不會自己收
        self.assertIn("等你收", win.notice_state["text"])
        self.assertEqual([b[0] for b in win.notice_state["buttons"]], ["開始收…", "晚 1 小時", "不用"])
        win.notice_state["buttons"][1][1]()                                    # 晚 1 小時
        self.assertAlmostEqual(win.receive_remind_at(), time.time() + 3600, delta=5)
        win.set_receive_remind(None)
        self.assertIsNone(win.receive_remind_at())

    def test_receive_dialog_has_schedule(self):
        win, g = self.win, self.gui
        dlg = win.open_receive_batch()
        labels = [b.cget("text") for b in dlg.foot.items if isinstance(b, g.Btn)]
        self.assertIn("排時間提醒…", labels)
        self.assertIsNotNone(dlg.schedule(answer="7:30"))
        self.assertIsNone(win.receive_dlg)
        dlg = win.open_receive_batch()
        labels = [b.cget("text") for b in dlg.foot.items if isinstance(b, g.Btn)]
        self.assertIn("取消 07:30 的提醒", labels)
        dlg.close()

    def test_receive_left(self):
        card = next(c for c in self.win.receive_cards())
        self.assertEqual(card.receive_left(), "")
        for s_ in (600, 600, 600):
            self.hub.store.add_timing(card.app["id"], "receive_s", s_)
        card.recv_t0 = time.time() - 360
        self.assertEqual(card.receive_left(), "大約還要 4 分鐘")
        card.recv_t0 = None


class NoCloudReasonTest(unittest.TestCase):
    def pend(self, ci):
        upd = json.dumps({"version": "1.81.40", "ci": ci}).encode()
        fake = FakeNet(refs={"Yeep112/tallomi": {"main": SHA_MAIN, "pending": SHA_PEND}},
                       raw={("Yeep112/tallomi", SHA_PEND, "update.json"): upd})
        return sources.pending(app_cfg("tallomi"), fake)

    def test_reason_is_told(self):
        p = self.pend({"result": "no_cloud", "reason": "self_runner_not_running"})
        self.assertEqual(p["ci_state"], "no_cloud")
        self.assertIn("runner 沒在跑", p["ci_text"])
        self.assertNotIn("額度", p["ci_text"])                                         # 以前一律說額度用完
        self.assertIn("runner 沒在跑", owner.can_receive(p)[1])                        # 卡片、收更新前檢查都照實說
        self.assertIn("額度用完", self.pend({"result": "no_cloud", "reason": "actions_quota"})["ci_text"])
        self.assertIn("原因：weird", self.pend({"result": "no_cloud", "reason": "weird"})["ci_text"])
        self.assertIn("沒寫原因", self.pend({"result": "no_cloud"})["ci_text"])

    def test_runner_passed_says_where(self):
        p = self.pend({"result": "passed", "passed": 1760, "runner": "self-hosted", "tier": "full"})
        self.assertEqual(p["ci_text"], "在你電腦的 runner 上測試通過（1760 項）")
        self.assertIn("快速那一套", self.pend({"result": "passed", "passed": 900, "tier": "quick"})["ci_text"])

    def test_check_receive_text(self):
        class Net(FakeNet):
            pass
        upd = json.dumps({"version": "1.81.40", "ci": {"result": "no_cloud", "reason": "self_runner_not_running"}}).encode()
        net = Net(refs={"Yeep112/tallomi": {"main": SHA_MAIN, "pending": SHA_PEND}},
                  raw={("Yeep112/tallomi", SHA_PEND, "update.json"): upd})
        state, text = receivecheck.check(app_cfg("tallomi"), net)
        self.assertEqual(state, "ready")
        self.assertIn("runner 沒在跑", text)


class WebsiteBySha(unittest.TestCase):
    def test_tallomi_manifest_read_by_commit(self):
        man = b'{"version": "1.81.40", "notes": []}'
        net = FakeNet(refs={"Yeep112/tallomi": {"main": SHA_MAIN}},
                      raw={("Yeep112/tallomi", SHA_MAIN, "manifest.json"): man})   # 沒有用分支名字的那一份（快取）
        self.assertEqual(sources.published(app_cfg("tallomi"), net)["version"], "1.81.40")


class JustPublishedTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)
        self.aid = "magpie"
        app = self.hub.app(self.aid)
        self.cur = self.hub.installed_version(app)
        pub, _ = self.hub.store.get_cache(self.aid, "published")
        self.hub.store.put_cache(self.aid, "published", dict(pub or {}, version="0.0.1"))   # 網站還是舊的（快取）

    def tearDown(self):
        demo.cleanup(self.d)

    def view(self):
        return self.hub.view(self.hub.app(self.aid))

    def test_flow(self):
        hub, aid = self.hub, self.aid
        if not self.cur:
            self.skipTest("示範資料沒有裝 Magpie")
        self.assertTrue(self.view()["ahead"])                                             # 以前：比網站新・還沒發佈
        t0 = time.time()
        hub.note_published(aid, self.cur, now=t0)
        v = self.view()
        self.assertFalse(v["ahead"])
        self.assertEqual(v["just_published"], self.cur)                                    # 剛發佈・網站更新中
        due = hub.publish_recheck_due(now=t0)
        self.assertAlmostEqual(due, hub.PUBLISH_RECHECK_S[0], delta=1)
        self.assertEqual(hub.publish_recheck_ids(now=t0 + 10), set())                      # 還沒到
        self.assertEqual(hub.publish_recheck_ids(now=t0 + 121), {aid})                     # 2 分鐘：查一次
        self.assertAlmostEqual(hub.publish_recheck_due(now=t0 + 121), 300 - 121, delta=1)
        self.assertEqual(hub.publish_recheck_ids(now=t0 + 301), {aid})
        self.assertEqual(hub.publish_recheck_ids(now=t0 + 601), {aid})
        self.assertIsNone(hub.publish_recheck_due(now=t0 + 602))                           # 最多三次
        self.assertTrue(hub.view(hub.app(aid))["just_published"])
        # 超過 30 分鐘網站還是舊的：真的沒發佈成功 → 照舊說「還沒發佈」
        self.assertIsNone(hub.just_published(aid, self.cur, "0.0.1", now=t0 + hub.JUST_PUBLISHED_S + 1))
        self.assertTrue(self.view()["ahead"])

    def test_cleared_when_website_catches_up(self):
        hub, aid = self.hub, self.aid
        if not self.cur:
            self.skipTest("示範資料沒有裝 Magpie")
        hub.note_published(aid, self.cur)
        pub, _ = hub.store.get_cache(aid, "published")
        hub.store.put_cache(aid, "published", dict(pub, version=self.cur))                 # 網站跟上了
        v = self.view()
        self.assertFalse(v["ahead"])
        self.assertIsNone(v["just_published"])
        self.assertNotIn(aid, hub.store.section("just_published"))
        self.assertIsNone(hub.publish_recheck_due())


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class JustPublishedGuiTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_chip_and_recheck(self):
        hub, win, aid = self.hub, self.win, "magpie"
        cur = hub.installed_version(hub.app(aid))
        if not cur or aid not in win.cards:
            self.skipTest("示範資料沒有裝 Magpie")
        pub, _ = hub.store.get_cache(aid, "published")
        hub.store.put_cache(aid, "published", dict(pub or {}, version="0.0.1"))
        hub.note_published(aid, cur, now=time.time() - 200)                              # 2 分鐘那次已經到了
        refreshed = []
        hub.refresh = lambda auto=True, only=None: refreshed.append(set(only or ()))
        win.refresh_cards()
        self.assertIsNotNone(win._pub_job)
        end = time.time() + 5
        while not refreshed and time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.05)
        self.assertEqual(refreshed[:1], [{aid}])                                          # 只查那一個
        self.assertTrue(hub.view(hub.app(aid))["just_published"])


class ReceiveStatsTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)
        self.hub.store.section("events")["items"] = []
        self.hub.store.section("receive_log")["items"] = []

    def tearDown(self):
        demo.cleanup(self.d)

    def test_stats(self):
        h, now = self.hub, time.time()
        for i, txt in enumerate(["收更新 v1.0.0：已發佈", "收更新 v1.0.1：沒有發佈（這台電腦上的測試沒過）",
                                 "收更新 v1.0.2：沒有發佈（雲端測試沒有通過）", "收更新 v1.0.3：沒有發佈（這台電腦上的測試沒過）"]):
            h.log_event("receive", "magictool", txt, now=now - 100 + i, save=False)
        h.log_event("receive", "tallomi", "收更新 v2：已發佈", now=now, save=False)
        h.store.section("receive_log")["items"] = [{"app": "magictool", "done": True, "secs": 130.0},
                                                   {"app": "magictool", "done": False, "secs": 20.0}]
        st = h.receive_stats()
        self.assertEqual(st[0]["app"], "magictool")                       # 沒過的多的排前面
        self.assertEqual((st[0]["n"], st[0]["ok"]), (4, 1))
        self.assertEqual(st[0]["fails"], [("本機測試", 2), ("雲端測試", 1)])
        self.assertEqual(st[0]["avg_secs"], 130.0)                        # 只算收成功的
        line = h.receive_stats_line(st[0])
        self.assertIn("4 次裡 1 次發佈", line)
        self.assertIn("本機測試 2", line)
        self.assertIn("2 分 10 秒", line)
        self.assertEqual((st[1]["n"], st[1]["ok"]), (1, 1))

    def test_only_last_ten(self):
        for i in range(15):
            self.hub.log_event("receive", "magictool", "收更新 v1：沒有發佈" if i < 5 else "收更新 v1：已發佈",
                               now=1000 + i, save=False)
        st = self.hub.receive_stats()
        self.assertEqual((st[0]["n"], st[0]["ok"]), (10, 10))


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ReceiveHealthTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1280x800")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)
        self.sync = None

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)
        if self.sync:
            shutil.rmtree(self.sync, ignore_errors=True)

    def test_health_receive_rows(self):
        self.hub.log_event("receive", "magictool", "收更新 v1：沒有發佈（這台電腦上的測試沒過）", save=False)
        self.hub.log_event("receive", "magictool", "收更新 v1：已發佈", save=False)
        self.win.open_health()
        self.gui._pump(self.root, 4)
        dlg = self.win.health_dlg
        self.assertTrue(any("2 次裡 1 次發佈" in l.cget("text") for l in dlg.receive_rows))
        dlg.close()


class EstimateTest(unittest.TestCase):
    def test_outlier_dropped(self):
        hist = [60, 62, 8215, 3847, 55]                       # 使用者電腦上 Tallomi 真的紀錄：兩次是等按鍵
        self.assertEqual(estimate.typical(hist), [60, 62, 55])
        lo, hi, _ = estimate.receive_range(hist, None)
        self.assertLess(hi, 120)
        self.assertEqual(estimate.expected(hist), 60)
        self.assertEqual(estimate.typical([100, 9000]), [100, 9000])     # 太少筆：不猜
        self.assertEqual(estimate.receive_range([], 100)[0], 100)


class ReasonTest(unittest.TestCase):
    def test_local_only(self):
        why = RL.diagnose(["FAILED tests/test_x.py::T::test_a", "3 failed, 400 passed"], False)
        self.assertEqual(why["key"], "tests")
        loc = RL.local_only(why, "success")
        self.assertEqual(loc["key"], "tests_local")
        self.assertIn("不用做別的", loc["next"])
        self.assertEqual(RL.local_only(why, "no_cloud")["key"], "tests")          # 沒跑雲端：不能說「只有這台」
        net = RL.diagnose(["連不上 GitHub"], False)
        self.assertEqual(RL.local_only(net, "success"), net)
        self.assertIsNone(RL.local_only(None, "success"))

    def test_for_claude(self):
        lines = [f"line {i}" for i in range(100)] + ["(console_tail: x)"]
        text = RL.for_claude("Yeep Hub", "0.23.0", {"title": "測試沒過"}, lines)
        self.assertTrue(text.startswith("Yeep Hub v0.23.0 收更新沒有發佈：測試沒過"))
        self.assertIn("line 99", text)
        self.assertNotIn("line 59\n", text)
        self.assertNotIn("console_tail", text)
        self.assertEqual(text.count("\n"), 41)


class PendingSummaryTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, self.d)
        self.aid = next(a for a, info in self.hub.owners.items() if info
                        and owner.can_receive(self.hub.store.get_cache(a, "pending")[0])[0])

    def test_stack(self):
        hub, aid = self.hub, self.aid
        pend, _ = hub.store.get_cache(aid, "pending")
        v = hub.view(hub.app(aid))
        self.assertEqual(v["pending_stack"], [str(pend["version"])])
        hub.store.put_cache(aid, "pending", dict(pend, version="99.0.0"))
        self.assertEqual(hub.view(hub.app(aid))["pending_stack"], [str(pend["version"]), "99.0.0"])
        self.assertEqual(hub.pending_stack(aid, None), [])                         # 收完：清掉
        self.assertNotIn(aid, hub.store.section("pending_stack"))

    def test_stack_forgets_published(self):
        """剛發佈完又推了新的一版：已經發佈的那幾版不算在「疊了幾版」裡（v0.67.0）。"""
        hub, aid = self.hub, self.aid
        hub.store.section("pending_stack")[aid] = ["1.0.0", "1.1.0", "1.2.0"]
        self.assertEqual(hub.pending_stack(aid, {"version": "1.3.0"}, "1.1.0"), ["1.2.0", "1.3.0"])
        self.assertEqual(hub.pending_stack(aid, {"version": "1.3.0"}, "1.2.0"), ["1.3.0"])
        self.assertEqual(hub.store.section("pending_stack")[aid], ["1.3.0"])

    def test_summary_running_is_not_ready(self):
        """雲端還在跑：不能寫「可以收」（v0.67.0）。"""
        hub, aid = self.hub, self.aid
        pend, _ = hub.store.get_cache(aid, "pending")
        hub.store.put_cache(aid, "pending", dict(pend, ci_state="running", ci_text="還在跑：Windows"))

        class Ctx:
            @staticmethod
            def main(fn):
                return fn()
        Ctx.hub = hub
        name = hub.app(aid)["name"]
        line = next(x for x in tools.t_pending_summary(Ctx, {})[0]["text"].split("\n") if name in x)
        self.assertIn("還不能收", line)
        self.assertNotIn("可以收", line)

    def test_summary_tool(self):
        rows = self.hub.pending_summary()
        mine = next(r for r in rows if r["id"] == self.aid)
        self.assertTrue(mine["can_receive"])
        self.assertIn("get_pending_summary", tools.OFFLINE_OK)
        self.assertEqual(tools.TOOLS["get_pending_summary"]["perm"], "read")

        class Ctx:
            hub = self.hub

            @staticmethod
            def main(fn):
                return fn()
        out = tools.t_pending_summary(Ctx, {})[0]["text"]
        self.assertIn("可以收", out)
        hub2, d2 = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d2)
        self.assertEqual(hub2.pending_summary(), [])

    def test_time_excludes_waiting_for_key(self):
        hub, aid = self.hub, self.aid
        clone = os.path.join(self.d, "clone")
        os.makedirs(os.path.join(clone, ".git"))
        hub.owners[aid] = dict(hub.owners[aid], clone=clone)
        isolate_marks(hub, self.d, keep=aid)
        hub.marks = True
        hub.online = lambda *a, **k: True

        def fake_run(info, **kw):
            RM.start(clone, "9.9.9", by="yeephub", pid=os.getpid())
            RM.finish(clone, "not_published", "9.9.9", now=time.time() + 30)      # 收更新 30 秒就寫了「收完」
            return None, 7000.0                                                     # 視窗又等了快兩小時才關
        orig = owner.run_receive
        owner.run_receive = fake_run
        self.addCleanup(setattr, owner, "run_receive", orig)
        _done, secs = hub.receive(aid)
        self.assertLess(secs, 40)
        self.assertLess(hub.last_receive(aid)["secs"], 40)


class ReceivableTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, self.d)
        self.aid = next(a for a, info in self.hub.owners.items() if info
                        and owner.can_receive(self.hub.store.get_cache(a, "pending")[0])[0])

    def test_failed_version_is_not_receivable(self):
        hub, aid = self.hub, self.aid
        self.assertTrue(hub.view(hub.app(aid))["can_receive"])
        self.assertEqual(hub.ask_text(aid), "")                              # 收得了：沒有東西要貼
        pend = fail_once(hub, aid, ["FAILED tests/test_x.py::T::test_a", "3 failed, 400 passed"])
        v = hub.view(hub.app(aid))
        self.assertFalse(v["can_receive"])
        self.assertTrue(v["receive_blocked"])
        self.assertIn("沒收成", v["receive_note"])
        text = hub.ask_text(aid)
        self.assertIn(f"v{pend['version']} 在 Yeep Hub 收不了", text)
        self.assertIn("3 failed", text)                                       # 紀錄附在後面
        self.assertIn("推新的 pending", text)
        row = next(r for r in hub.pending_summary() if r["id"] == aid)
        self.assertFalse(row["can_receive"])
        self.assertIn("沒收成", row["why_not"])
        # Claude 推了新的一版：又可以收
        hub.store.put_cache(aid, "pending", dict(pend, version="99.9.9"))
        self.assertTrue(hub.view(hub.app(aid))["can_receive"])

    def test_retryable_reasons_do_not_block(self):
        hub, aid = self.hub, self.aid
        for lines in (["連不上 GitHub"], ["已取消，沒有改任何檔案。"]):
            hub.store.section("receive_log")["items"] = []
            fail_once(hub, aid, lines)
            v = hub.view(hub.app(aid))
            self.assertTrue(v["can_receive"], lines)
            self.assertFalse(v["receive_blocked"])

    def test_cloud_failure_text(self):
        hub, aid = self.hub, self.aid
        pend, _ = hub.store.get_cache(aid, "pending")
        hub.store.put_cache(aid, "pending", dict(pend, ci_state="failure", ci_text="Windows 沒過"))
        text = hub.ask_text(aid)
        self.assertIn("收不了", text)
        self.assertIn("原因：", text)


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class ReceivableGuiTest(unittest.TestCase):
    def test_card_and_header(self):
        from yeephub import gui
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        aid = next(a for a, info in hub.owners.items() if info
                   and owner.can_receive(hub.store.get_cache(a, "pending")[0])[0])
        root = tk.Tk()
        win = gui.HubWindow(root, hub)
        self.addCleanup(lambda: (win.close() if not win._closed else None, root.destroy()))
        gui._pump(root, 4)
        ok0, fix0 = win.ready_count()
        card = win.cards[aid]
        self.assertIsNone(card.ask_btn)
        fail_once(hub, aid, ["2 failed, 10 passed"])
        win.refresh_cards()
        gui._pump(root, 3)
        card = win.cards[aid]
        self.assertTrue(card.receive_btn.instate(["disabled"]))
        self.assertIsNotNone(card.ask_btn)
        self.assertEqual(win.ready_count(), (ok0 - 1, fix0 + 1))
        text = card.on_copy_ask()
        self.assertIn("2 failed", text)
        self.assertIn("已複製", card.msg.cget("text"))
        dlg = gui.LogDialog(win, card.app, {"text": "2 failed", "path": d, "at": time.time()}, kind="receive")
        labels = [w.cget("text") for w in gui_all(dlg.top) if isinstance(w, gui.Btn)]
        self.assertIn("還是再收一次", labels)
        dlg.close()



class SaysTheSameThingTest(unittest.TestCase):
    """使用者 2026-12-26 22:02 的截圖「收更新訊息衝突」（v0.66.0）。"""

    def test_progress_is_words_a_person_reads(self):
        from yeephub.gui_base import plain_progress as P
        self.assertEqual(P("3/4 套用到你的資料夾並在你的電腦上測試…"), "3/4 套用到你的資料夾並在你的電腦上測試…")
        self.assertEqual(P("  _warnings.warn(self.warn_message, ResourceWarning)", (3, 4)), "第 3／4 步，測試中")
        self.assertEqual(P(".......s....... [ 45%]", (3, 4)), "第 3／4 步，測試跑到 45%")
        self.assertEqual(P("......"), "測試中")
        self.assertNotIn(".py", P(r"C:\Users\某某\tempfile.py:484: ResourceWarning: x"))

    def test_the_title_has_no_leftover_mark(self):
        from yeephub import sources
        for head in ("## v2.1.0（2026-12-26）：扣掉熱擾動", "## v2.1.0（2026-12-26）— 扣掉熱擾動", "## v2.1.0: 扣掉熱擾動"):
            self.assertEqual(sources.worklog_points(head + "\n\n- 一\n", "2.1.0")["title"], "扣掉熱擾動")

    def test_an_old_look_does_not_sound_like_now(self):
        import time
        import tkinter as tk
        from yeephub import demo, gui
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        root = tk.Tk()
        win = gui.HubWindow(root, hub)
        try:
            gui._pump(root, 3)
            card = next(c for c in win.cards.values() if (c.v or {}).get("pending"))
            v = dict(card.v, pending=dict(card.v["pending"], ci_state="running", ci_text="還在跑：Windows"), pending_at=time.time())
            self.assertIn("還在跑：Windows", card.pend_line(v))
            old = dict(v, pending_at=time.time() - 3600)
            self.assertIn("看的時候還在跑", card.pend_line(old))
            # 上一版沒收成的那句：寫出是哪一版；換了新的一版就拿掉
            card.fail_ver = v["pending"]["version"]
            card.say(f"v{card.fail_ver} 沒有發佈：原因", error=True)
            card.drop_old_fail(v)
            self.assertIn("沒有發佈", card.msg.cget("text"))
            card.drop_old_fail(dict(v, pending=dict(v["pending"], version="99.0.0")))
            self.assertEqual(card.msg.cget("text"), "")
        finally:
            win.close()
            root.destroy()


if __name__ == "__main__":
    unittest.main()
