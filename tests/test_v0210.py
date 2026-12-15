"""v0.21.0：新版一發佈就通知（使用者 2026-12-16「從 yeephub 上傳的更新要馬上通知使用者，還有我自己都要馬上能更新」）。
每 2 分鐘只讀分支／標籤清單（info/refs，不算 API 額度）；有變才完整查那個軟體；Release 還在建、待收的雲端測試還在跑時繼續跟 20 分鐘。"""
import time
import unittest

from tests.helpers import FakeNet
from yeephub import demo, net as N, prefs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

A, B, C = "a" * 40, "b" * 40, "c" * 40


class ParseTagsTest(unittest.TestCase):
    def test_tags_from_info_refs(self):
        data = (b"001e# service=git-upload-pack\n0000"
                + f"003f{A} refs/heads/main\x00multi_ack\n".encode()
                + f"003f{B} refs/tags/v1.6.0\n".encode()
                + f"0042{C} refs/tags/v1.6.0^{{}}\n".encode()
                + f"003f{C} refs/tags/v1.5.7\n".encode())
        self.assertEqual(N.parse_refs(data), {"main": A})
        self.assertEqual(N.parse_tags(data), {"v1.6.0": B, "v1.5.7": C})


class QuickCheckTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)
        self.refs = {}
        for app in self.hub.apps():
            if self.hub._quick_kind(app):
                self.refs[app["repo"]] = {"main": A, "pending": A}
        self.hub.net = FakeNet(refs=self.refs)

    def tearDown(self):
        demo.cleanup(self.d)

    def repo(self, aid):
        return self.hub.app(aid)["repo"]

    def test_only_changed_repos(self):
        hub = self.hub
        self.assertEqual(hub.quick_check(now=1000), set())                    # 第一次：只記下來
        self.assertEqual(hub.quick_check(now=1120), set())                    # 沒變：什麼都不做
        self.refs[self.repo("magpie")]["main"] = B                             # Magpie 發佈了
        self.assertEqual(hub.quick_check(now=1240), {"magpie"})
        self.assertEqual(hub.quick_check(now=1360), set())
        n_repos = len(self.refs)
        self.assertTrue(all(c[0] == "refs" for c in hub.net.calls))           # 只讀分支清單，不連 API、不下載
        self.assertEqual(len(hub.net.calls), 4 * n_repos)

    def test_owner_sees_new_pending(self):
        hub = self.hub
        aid = next((a for a, o in hub.owners.items() if o and hub._quick_kind(hub.app(a))), None)
        if aid is None:
            self.skipTest("示範資料沒有擁有者的軟體")
        hub.quick_check(now=1000)
        self.refs[self.repo(aid)]["pending"] = C                               # Claude 推了新的待收版本
        self.assertIn(aid, hub.quick_check(now=1120))

    def test_release_watch_until_built(self):
        hub = self.hub
        aid = next(a["id"] for a in hub.apps() if hub._quick_kind(a) == "github_release")
        hub.owners[aid] = None                                                 # 只看 Release（不看待收的雲端測試）
        repo = self.repo(aid)
        self.refs[repo]["tags/v1.0.0"] = A
        hub.quick_check(now=1000)
        pub, _ = hub.store.get_cache(aid, "published")
        hub.store.put_cache(aid, "published", dict(pub or {}, version="1.0.0"))
        self.refs[repo]["tags/v9.9.0"] = B                                     # 收更新推了標籤、Release 還在建
        self.assertEqual(hub.quick_check(now=1120), {aid})
        hub.quick_after({aid}, now=1120)                                       # 查了還是 1.0.0 → 繼續跟
        self.assertIn(aid, hub.store.section("quick_watch"))
        self.assertIn(aid, hub.quick_check(now=1240))                         # 標籤沒變也再查
        hub.store.put_cache(aid, "published", dict(pub or {}, version="9.9.0"))   # Release 建好了
        hub.quick_after({aid}, now=1240)
        self.assertNotIn(aid, hub.store.section("quick_watch"))
        self.assertEqual(hub.quick_check(now=1360), set())
        hub.store.section("quick_watch")[aid] = 1000 + 5                        # 跟太久：不再跟
        self.assertEqual(hub.quick_check(now=2000), set())

    def test_offline_stops(self):
        hub = self.hub
        hub.quick_check(now=1000)
        hub.net = FakeNet(offline=True)
        self.assertEqual(hub.quick_check(now=1120), set())
        self.assertEqual(len(hub.net.calls), 1)                                # 沒網路：一次就停

    def test_setting(self):
        self.assertTrue(self.hub.quick_on())
        self.assertIn("quick_check", prefs.UI_KEYS)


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

    def test_tick_refreshes_changed_and_tells(self):
        win, hub = self.win, self.hub
        self.assertFalse(win.schedule_quick_check())                           # 示範資料不查
        calls, flashes = [], []
        hub.offline_mode = lambda: False                                       # 測試環境預設離線
        hub.quick_check = lambda now=None: {"magpie"}
        hub.refresh = lambda auto=True, only=None: calls.append(set(only or ()))
        hub.quick_after = lambda aids, now=None: None
        hub.news_to_tell = lambda: [("update", "magpie", "9.9.9")]
        win.show_flash = lambda text, secs=6, force=False: flashes.append(text)
        win._quick_tick()
        end = time.time() + 5
        while not flashes and time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)
        self.assertEqual(calls, [{"magpie"}])                                  # 只完整查有變的
        self.assertTrue(any("9.9.9" in f for f in flashes), flashes)          # 開著：動態島馬上說
        self.assertFalse(win._quick_busy)

    def test_toggle_in_menu_and_settings(self):
        win = self.win
        self.assertIn("quick_check", [r[0] for r in win.switch_rows()])
        on = win.toggle_quick()
        self.assertFalse(on)
        self.assertFalse(self.hub.quick_on())
        win.toggle_quick()
        self.assertTrue(self.hub.quick_on())


if __name__ == "__main__":
    unittest.main()
