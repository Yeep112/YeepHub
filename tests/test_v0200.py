"""v0.20.0：收更新「已發佈」後網站幾分鐘才跟上（不說「比網站新・還沒發佈」，2、5、10 分鐘後自動再查）；
Tallomi 沒跑雲端時照更新包寫的原因說（額度用完／runner 沒在跑），不再一律說「雲端額度用完」。"""
import json
import time
import unittest

from tests.helpers import FakeNet, app_cfg
from yeephub import demo, owner, receivecheck, sources

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

SHA_MAIN, SHA_PEND = "a" * 40, "b" * 40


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
class GuiTest(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
