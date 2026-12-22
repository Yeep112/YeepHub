"""v0.29.0：收更新時間不算等按鍵、只有這台電腦沒過的原因、複製給 Claude、疊版提示、AI 的 get_pending_summary、通知合併。"""
import os
import time
import unittest

from tests.helpers import isolate_marks
from yeephub import demo, estimate, owner, receivelog as RL
from yeephub.ai import tools
from yeephub.yeep_core import receivemark as RM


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


class HubTest(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()


try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class GuiTest(unittest.TestCase):
    def test_many_news_one_short_notification_and_copy(self):
        from tests.test_v0110 import FakeTray
        from yeephub import gui
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        root = tk.Tk()
        win = gui.HubWindow(root, hub)
        self.addCleanup(lambda: (win.close() if not win._closed else None, root.destroy()))
        gui._pump(root, 4)
        win.tray = FakeTray()
        win.hide_to_background("tray")
        gui._pump(root, 2)
        ids = list(win.cards)[:4]
        hub.news_to_tell = lambda: [("update", a, "9.9") for a in ids[:3]] + [("receive", ids[3], "1.0")]
        self.assertEqual(win.tell_news(), "3 個軟體有新版；1 個可以收")
        self.assertEqual(len(win.tray.notes), 1)
        app = hub.app(ids[0])
        dlg = gui.LogDialog(win, app, {"text": "a\nb\n3 failed", "path": os.path.join(d, "x.txt"), "at": time.time()},
                            kind="receive")
        text = dlg.copy_for_claude()
        self.assertIn("3 failed", text)
        self.assertIn(app["name"], text)
        dlg.close()
