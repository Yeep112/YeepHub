"""自動檢查的時間、新版一發佈就通知、點通知、安靜、自動更新。

從 test_v0130、test_v0140、test_v0210、test_v0220、test_v0290、test_v0300、test_v0340 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import os
import sys
import time
import unittest

from tests.helpers import FakeNet, FakeTray
from yeephub import demo, net as N, power, prefs, tray

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


A, B, C = "a" * 40, "b" * 40, "c" * 40


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class CheckIntervalTest(unittest.TestCase):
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

    def _wait(self, secs=0.5):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def test_check_interval(self):
        win = self.win
        self.assertEqual(win.check_every(), "4")
        self.assertEqual(win.next_check_secs(), 4 * 3600)
        win.set_check_every("1")
        self.assertEqual(win.next_check_secs(), 3600)
        win.set_check_every("morning")
        t = time.mktime((2026, 12, 14, 7, 30, 0, 0, 0, -1))
        self.assertEqual(win.next_check_secs(now=t), 3600)                           # 7:30 → 8:30
        t2 = time.mktime((2026, 12, 14, 9, 0, 0, 0, 0, -1))
        self.assertAlmostEqual(win.next_check_secs(now=t2), 23.5 * 3600, delta=3700)  # 過了就是明天早上
        win.set_check_every("off")
        self.assertIsNone(win.next_check_secs())
        self.assertFalse(self.hub.ui_get("auto_check"))
        sub = next(it for it in win.settings_items() if it and it[0] == "sub" and "自動檢查更新" in it[1])
        self.assertEqual(len([it for it in sub[2] if it and it[0][0] in "●○"]), 5)

    def test_click_notification_jumps_to_card(self):
        win = self.win
        win.tray = FakeTray()
        aid = next(iter(win.cards))
        opened = []
        win.cards[aid].on_receive_log = lambda: opened.append(aid)
        win.notify("收更新", "X 沒有發佈", app=aid, open_log=True)
        win.on_tray("balloon")
        self.assertEqual(opened, [aid])
        win.notify("更新", "Y 已更新", app=aid)
        win.on_tray("balloon")
        self.assertEqual(opened, [aid])                                              # 只跳到卡片，不開紀錄


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class CheckTimeTest(unittest.TestCase):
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

    def test_parse_hhmm(self):
        p = self.gui.parse_hhmm
        self.assertEqual([p("12:00"), p("8:30"), p("1230"), p("7"), p("12：05"), p("9.15"), p(" 23:59 ")],
                         ["12:00", "08:30", "12:30", "07:00", "12:05", "09:15", "23:59"])
        self.assertEqual([p("24:00"), p("12:60"), p("abc"), p(""), p("1:2:3"), p("-1")], [None] * 6)

    def test_check_time(self):
        win = self.win
        self.assertEqual(win.check_time(), "08:30")
        self.assertIsNone(win.set_check_time("25:00"))
        self.assertEqual(win.check_time(), "08:30")
        self.assertEqual(win.set_check_time("12"), "12:00")
        self.assertEqual(win.check_every(), "morning")                     # 填了時間就改成「每天」
        self.assertEqual(win.check_label("morning"), "每天 12:00")
        t = time.mktime((2026, 12, 14, 11, 0, 0, 0, 0, -1))
        self.assertEqual(win.next_check_secs(now=t), 3600)
        t2 = time.mktime((2026, 12, 14, 12, 30, 0, 0, 0, -1))
        self.assertAlmostEqual(win.next_check_secs(now=t2), 23.5 * 3600, delta=3700)
        self.hub.ui_set("auto_check_time", "亂寫")                          # 存壞了：用預設
        self.assertEqual(win.check_time(), "08:30")
        sub = next(it for it in win.settings_items() if it and it[0] == "sub" and "自動檢查更新" in it[1])
        self.assertTrue(any(it and "改每天檢查的時間" in it[0] for it in sub[2]))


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
class QuickCheckGuiTest(unittest.TestCase):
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


class IntervalTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)

    def tearDown(self):
        demo.cleanup(self.d)

    def test_choices_and_battery(self):
        hub = self.hub
        self.assertEqual(hub.quick_interval(), 120)                       # 預設 2 分鐘
        for key, plugged, batt in (("60", 60, 300), ("120", 120, 300), ("300", 300, 600)):
            hub.ui_set("quick_every", key)
            self.assertEqual(hub.quick_interval(battery=False), plugged)
            self.assertEqual(hub.quick_interval(battery=True), batt)       # 用電池：2 倍、至少 5 分鐘
            self.assertEqual(hub.quick_interval(battery=None), plugged)    # 看不出來：當作插著電
        hub.ui_set("quick_every", "7")
        self.assertEqual(hub.quick_every(), "120")                         # 看不懂的不用
        self.assertFalse(hub.auto_update_on())                             # 自動更新預設關
        for k in ("quick_every", "auto_update"):
            self.assertIn(k, prefs.UI_KEYS)

    def test_power_never_crashes(self):
        r = power.on_battery()
        self.assertIn(r, (True, False, None))
        if not sys.platform.startswith("win"):
            self.assertIsNone(r)


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class AutoUpdateGuiTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)
        self.win.tray = FakeTray()
        self.aid = next(a for a, c in self.win.cards.items() if not c.v.get("dev_folder"))
        self.card = self.win.cards[self.aid]
        self.card.v = dict(self.card.v, update=True, published=dict(self.card.v.get("published") or {}, version="9.9.9"))

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def wait(self, cond, secs=5):
        end = time.time() + secs
        while not cond() and time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)
        return cond()

    def test_click_notification_starts_update(self):
        win, aid = self.win, self.aid
        started = []
        win.start_update = lambda card, folder=None, new=False: started.append(card.app["id"])
        win.hide_to_background("tray")
        self.gui._pump(self.root, 2)
        self.hub.news_to_tell = lambda: [("update", aid, "9.9.9")]
        text = win.tell_news()
        self.assertIn("點這裡就更新", text)
        self.assertTrue(win._last_note["update"])
        win.on_tray("balloon")
        self.assertEqual(started, [aid])                                    # 點通知＝按「更新」
        win.notify("收更新", "x", app=aid)                                   # 別的通知：只跳到卡片
        win.on_tray("balloon")
        self.assertEqual(started, [aid])

    def test_two_updates_click_only_jumps(self):
        win = self.win
        started = []
        win.start_update = lambda card, folder=None, new=False: started.append(card)
        win.hide_to_background("tray")
        self.gui._pump(self.root, 2)
        other = next(a for a in win.cards if a != self.aid)
        self.hub.news_to_tell = lambda: [("update", self.aid, "9.9.9"), ("update", other, "1.0")]
        self.assertNotIn("點這裡就更新", win.tell_news())
        win.on_tray("balloon")
        self.assertEqual(started, [])                                       # 好幾個：不一次全部更新

    def test_auto_update_installs_or_waits(self):
        win, hub, aid, card = self.win, self.hub, self.aid, self.card
        hub.ui_set("auto_update", True)
        hub.preflight = lambda app, folder=None: {"ok": True, "problems": [], "running": False}
        hub.update = lambda a, folder=None, progress=None, cancel=None: {"version": "9.9.9", "files": 3}
        hub.news_to_tell = lambda: [("update", aid, "9.9.9")]
        self.assertIsNone(win.tell_news())                                  # 不說「有新版」，自己裝
        self.assertTrue(self.wait(lambda: any("已自動更新到 v9.9.9" in n[1] for n in win.tray.notes)), win.tray.notes)
        # 開著：先下載，你關掉時才裝（不會替你關掉）
        card.v = dict(card.v, update=True)
        staged, onclose = [], []
        hub.preflight = lambda app, folder=None: {"ok": True, "problems": [], "running": True}
        hub.stage = lambda a, progress=None, cancel=None: staged.append(a) or "9.9.9"
        hub.set_install_on_close = lambda a, v: onclose.append((a, v))
        win.start_close_watch = lambda: True
        self.assertTrue(win.auto_update(aid))
        self.assertTrue(self.wait(lambda: onclose == [(aid, "9.9.9")]))
        self.assertTrue(any("關掉它之後自動裝好" in n[1] for n in win.tray.notes))
        # 開發資料夾、正在忙的不動
        card.v = dict(card.v, update=True, dev_folder=True)
        self.assertFalse(win.auto_update(aid))

    def test_menu_interval_and_toggle(self):
        win, hub = self.win, self.hub
        sub = next(it for it in win.settings_items() if it and it[0] == "sub" and "有新版馬上通知" in it[1])
        self.assertEqual(len([it for it in sub[2] if it and it[0][0] in "●○"]), 4)   # 1／2／5 分鐘、不要
        win.set_quick_every("300")
        self.assertEqual((hub.quick_every(), hub.quick_on()), ("300", True))
        win.set_quick_every("off")
        self.assertFalse(hub.quick_on())
        win.set_quick_every("60")
        hub.demo_root = None
        orig = power.on_battery
        try:
            power.on_battery = lambda: True
            self.assertEqual(win.schedule_quick_check(), 300)                  # 用電池：放慢
            power.on_battery = lambda: False
            self.assertEqual(win.schedule_quick_check(), 60)
        finally:
            power.on_battery = orig
        self.assertIn("auto_update", [r[0] for r in win.switch_rows()])
        self.assertTrue(any("有新版就自動更新" in (it[0] if it[0] != "sub" else it[1]) for it in win.settings_items() if it))
        m = tk.Menu(self.root, tearoff=0)
        win._fill_menu(m, win.settings_items())                                 # 說明那一行（沒有動作）不會出錯
        m.destroy()


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class ManyNewsTest(unittest.TestCase):
    def test_many_news_one_short_notification_and_copy(self):
        from tests.helpers import FakeTray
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


class QuietItemTest(unittest.TestCase):
    def test_quiet_item(self):
        ids = [i for i, _t in tray.menu_items(owner=True)]
        self.assertIn(5, ids)
        self.assertEqual(tray.ACTIONS[5], "quiet")
        self.assertLess(ids.index(5), ids.index(9))


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class QuietGuiTest(unittest.TestCase):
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

    def test_tray_quiet_and_no_news_while_focused(self):
        from tests.helpers import FakeTray
        win = self.win
        win.tray = FakeTray()
        win.on_tray("quiet")
        self.assertTrue(win.focus_active())
        win.hide_to_background("tray")
        self.gui._pump(self.root, 2)
        aid = next(iter(win.cards))
        self.hub.news_to_tell = lambda: [("update", aid, "9.9")]
        n = len(win.tray.notes)
        self.assertTrue(win.tell_news())
        self.assertEqual(len(win.tray.notes), n)                       # 專注時不跳
        win.on_tray("quiet")
        self.assertFalse(win.focus_active())


class PerAppAutoUpdateTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, self.d)

    def test_per_app_mode(self):
        hub = self.hub
        self.assertEqual(hub.auto_update_mode("magpie"), "follow")
        self.assertFalse(hub.auto_update_for("magpie"))                 # 總開關預設關
        hub.set_auto_update_mode("magpie", "on")
        self.assertTrue(hub.auto_update_for("magpie"))
        self.assertFalse(hub.auto_update_for("magictool"))
        hub.ui_set("auto_update", True)
        hub.set_auto_update_mode("magictool", "off")
        self.assertFalse(hub.auto_update_for("magictool"))              # 總開關開著，這個不要
        self.assertTrue(hub.auto_update_for("inspectr"))
        hub.set_auto_update_mode("magictool", "follow")
        self.assertNotIn("magictool", hub.ui_get("auto_update_apps"))
        hub.ui_set("auto_update_apps", "壞掉的")
        self.assertEqual(hub.auto_update_mode("magpie"), "follow")
        self.assertIn("auto_update_apps", prefs.UI_KEYS)

    def test_auto_updated_once(self):
        hub = self.hub
        hub.note_auto_updated("magpie", "9.9", ["改了 A", "改了 B"])
        got = hub.auto_updated_unseen()
        self.assertEqual([(a, v, n) for a, _nm, v, n in got], [("magpie", "9.9", ["改了 A", "改了 B"])])
        self.assertEqual(hub.auto_updated_unseen(), [])                 # 只說一次


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class PerAppAutoUpdateGuiTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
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

    def wait(self, cond, secs=5):
        end = time.time() + secs
        while not cond() and time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)
        return cond()

    def card(self):
        return next(c for c in self.win.cards.values()
                    if c.v.get("is_installed") and not c.v.get("dev_folder") and not c.v.get("website_only"))

    def test_only_chosen_app_auto_updates_and_tells_what_changed(self):
        win, hub = self.win, self.hub
        card = self.card()
        aid = card.app["id"]
        other = next(a for a in win.cards if a != aid)
        for c in (card, win.cards[other]):
            c.v = dict(c.v, update=True, published=dict(c.v.get("published") or {}, version="9.9.9", notes=["修好 X", "加了 Y"]))
        sub = next(it for it in card.more_items() if it and it[0] == "sub" and "自動更新" in it[1])
        self.assertEqual(len(sub[2]), 3)
        hub.preflight = lambda app, folder=None: {"ok": True, "problems": [], "running": False}
        hub.update = lambda a, folder=None, progress=None, cancel=None: {"version": "9.9.9", "files": 3}
        hub.set_auto_update_mode(aid, "on")                             # 總開關關著，只有這個自動
        hub.news_to_tell = lambda: [("update", aid, "9.9.9"), ("update", other, "9.9.9")]
        text = win.tell_news()
        self.assertIn(hub._name(other), text)                           # 另一個照舊只通知
        self.assertNotIn(hub._name(aid) + " v", text)
        self.assertTrue(self.wait(lambda: "這版改了" in str(win.cards[aid].msg.cget("text"))),
                        win.cards[aid].msg.cget("text"))
        self.assertIn("修好 X", win.cards[aid].msg.cget("text"))
        self.assertEqual(hub.auto_updated_unseen(), [])                 # 說過了
        self.assertEqual(card.on_auto_mode("off"), "off")


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class OfferTest(unittest.TestCase):
    """好幾個軟體等更新時問一次「以後自動更新？」（v0.53.0）。"""

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 3)
        self.started = []
        self.win.auto_update = lambda aid: (self.started.append(aid), True)[1]

    def tearDown(self):
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.d)

    def test_yes_turns_it_on_and_starts(self):
        win = self.win
        n = len(win.waiting_updates())
        self.assertGreaterEqual(n, 3)
        self.assertTrue(win.offer_auto_update())
        self.assertIn(f"有 {n} 個軟體有新版", win.notice_state["text"])
        self.assertEqual(self.started, [])                       # 只問，不自己開始
        win.notice_state["buttons"][0][1]()
        self.assertTrue(self.hub.auto_update_on())
        self.assertGreaterEqual(len(self.started), n)
        self.assertIsNone(win.notice_state)
        self.assertFalse(win.offer_auto_update())

    def test_no_is_remembered(self):
        win = self.win
        win.offer_auto_update()
        win.notice_state["buttons"][1][1]()
        self.assertFalse(self.hub.auto_update_on())
        self.assertEqual(self.started, [])
        self.assertFalse(win.offer_auto_update())                # 不再問
        self.assertIn("auto_offered", prefs.UI_KEYS)

    def test_when_not_to_ask(self):
        win, hub = self.win, self.hub
        win.set_notice("別的提醒")
        self.assertFalse(win.offer_auto_update())
        self.assertEqual(win.notice_state["text"], "別的提醒")
        win.set_notice(None)
        win.focus_on(1)
        self.assertFalse(win.offer_auto_update())
        win.focus_off()
        win.set_notice(None)
        for aid in win.waiting_updates()[2:]:                     # 只剩兩個：自己按就好
            hub.set_auto_update_mode(aid, "off")
        self.assertFalse(win.offer_auto_update())
        for c in win.cards.values():                             # 開發資料夾（擁有者的電腦）用收更新，不算
            c.v = dict(c.v, dev_folder=True)
        self.assertEqual(win.waiting_updates(), [])


if __name__ == "__main__":
    unittest.main()
