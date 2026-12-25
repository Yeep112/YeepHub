"""v0.5.0：首頁的「有新版／最近開過／常用」三列、指令面板（Ctrl+K）、數字鍵、全域快捷鍵、
「先不要這一版」「暫停更新 1 週」、版本紀錄（已發佈／待收，待收看 worklog 那一段的重點）。"""
import sys
import time
import unittest

from tests.helpers import until
from yeephub import demo, hotkey, sources

try:
    import tkinter as tk
    HAVE_TKINTER = True
except ImportError:
    HAVE_TKINTER = False
try:
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

WORKLOG = """# 開發紀錄

## 進行中

- （目前沒有）

---

## v1.2.0（2026-12-14）— 首頁三列、指令面板｜狀態：已推 pending

使用者提的：很多東西。

- **首頁三列**（`gui.draw_dock`）：有新版、最近開過、常用
  接在下一行的說明。
- **指令面板**：Ctrl+K
* 星號開頭也算

### 小標題（還是這一版）

- 小標題下面的也算

## v1.1.0（2026-12-13）— 上一版

- 不是這一版的
"""


class WorklogTest(unittest.TestCase):
    def test_finds_section(self):
        r = sources.worklog_points(WORKLOG, "1.2.0")
        self.assertEqual(r["title"], "首頁三列、指令面板")
        self.assertEqual(r["points"][0], "首頁三列（gui.draw_dock）：有新版、最近開過、常用 接在下一行的說明。")
        self.assertIn("指令面板：Ctrl+K", r["points"])
        self.assertIn("星號開頭也算", r["points"])
        self.assertIn("小標題下面的也算", r["points"])
        self.assertNotIn("不是這一版的", r["points"])

    def test_version_boundaries(self):
        self.assertIsNone(sources.worklog_points(WORKLOG, "1.2"))       # 1.2 不能對到 1.2.0
        self.assertIsNone(sources.worklog_points(WORKLOG, "2.0.0"))
        self.assertIsNone(sources.worklog_points("", "1.0.0"))
        self.assertEqual(sources.worklog_points(WORKLOG, "1.1.0")["points"], ["不是這一版的"])

    def test_no_bullets_uses_paragraph(self):
        r = sources.worklog_points("# x\n\n## 3.0.0\n\n第一段文字。\n", "3.0.0")
        self.assertEqual(r["points"], ["第一段文字。"])

    def test_long_points_cut(self):
        r = sources.worklog_points("## 1.0.0\n- " + "字" * 300 + "\n", "1.0.0")
        self.assertLessEqual(len(r["points"][0]), 140)

    def test_pending_reads_worklog_once_per_sha(self):
        from tests.helpers import FakeNet
        from yeephub import config
        app = next(a for a in config.apps(config.load()) if a["id"] == "magictool")
        net = FakeNet(refs={app["repo"]: {"main": "m1", "pending": "p1"}},
                      raw={(app["repo"], "p1", app["owner"]["pending"]["version_from"]["file"]):
                           b'{"version": "1.2.0"}',
                           (app["repo"], "p1", "docs/worklog.md"): WORKLOG.encode("utf-8")},
                      runs={(app["repo"], "p1"): []}, compare={(app["repo"], "m1", "p1"): "ahead"})
        cache = {}
        p = sources.pending(app, net, cache)
        self.assertEqual(p["worklog"]["title"], "首頁三列、指令面板")
        self.assertIn("p1", cache)
        net.raw_.pop((app["repo"], "p1", "docs/worklog.md"))
        self.assertEqual(sources.pending(app, net, cache)["worklog"]["title"], "首頁三列、指令面板")

    def test_pending_without_worklog(self):
        from tests.helpers import FakeNet
        from yeephub import config
        app = next(a for a in config.apps(config.load()) if a["id"] == "magictool")
        net = FakeNet(refs={app["repo"]: {"main": "m1", "pending": "p2"}},
                      raw={(app["repo"], "p2", app["owner"]["pending"]["version_from"]["file"]):
                           b'{"version": "1.3.0"}'},
                      runs={(app["repo"], "p2"): []}, compare={(app["repo"], "m1", "p2"): "ahead"})
        self.assertIsNone(sources.pending(app, net, {})["worklog"])


class PauseRecentTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)

    def tearDown(self):
        demo.cleanup(self.d)

    @unittest.skipUnless(HAVE_TKINTER, "這個 Python 沒有 tkinter")
    def test_pause_week(self):
        from yeephub.gui import card_status
        hub = self.hub
        app = hub.app("magictool")
        self.assertEqual(card_status(hub.view(app)), "update")
        until = hub.pause("magictool")
        self.assertAlmostEqual(until - time.time(), 7 * 86400, delta=60)
        v = hub.view(app)
        self.assertEqual(card_status(v), "paused")
        self.assertTrue(v["hidden"])
        # 過了一週：自動恢復
        self.assertIsNone(hub.paused_until("magictool", now=time.time() + 8 * 86400))
        hub.unpause("magictool")
        self.assertEqual(card_status(hub.view(app)), "update")

    def test_pause_survives_restart(self):
        from yeephub.hub import Hub
        self.hub.pause("magpie")
        hub2 = Hub(cfg=self.hub.cfg, store=type(self.hub.store)(self.hub.store.path), net=self.hub.net,
                   inst=self.hub.inst, exists=self.hub.exists, offline_mode=True)
        self.assertTrue(hub2.paused_until("magpie"))

    def test_recent(self):
        hub = self.hub
        now = time.time()
        opens = hub.store.section("opens")
        opens.clear()
        opens["magpie"] = {"n": 3, "at": now - 50}
        opens["inspectr"] = {"n": 1, "at": now - 5000}
        opens["notebook"] = {"n": 9, "at": now - 40 * 86400}     # 太久沒開：不算
        opens["gone"] = {"n": 1, "at": now}                       # 已經不在清單上
        self.assertEqual(hub.recent(now=now), ["magpie", "inspectr"])
        self.assertEqual(hub.recent(1, now=now), ["magpie"])


@unittest.skipUnless(HAVE_TKINTER, "這個 Python 沒有 tkinter")
class AgoDayTest(unittest.TestCase):
    def test_ago(self):
        from yeephub.gui import _ago, _day
        now = 1_800_000_000
        self.assertEqual(_ago(now - 10, now), "剛剛")
        self.assertEqual(_ago(now - 600, now), "10 分鐘前")
        self.assertEqual(_ago(now - 3 * 3600, now), "3 小時前")
        self.assertEqual(_ago(now - 86400 - 5, now), "昨天")
        self.assertEqual(_ago(now - 5 * 86400, now), "5 天前")
        self.assertEqual(_ago(None), "")
        self.assertRegex(_day(now), r"^\d+/\d+（[一二三四五六日]）$")


class HotkeyTest(unittest.TestCase):
    @unittest.skipIf(sys.platform.startswith("win"), "這是給不是 Windows 的")
    def test_not_windows(self):
        hk = hotkey.GlobalHotkey(lambda: None)
        self.assertFalse(hk.start())
        self.assertFalse(hk.ok)
        hk.stop()

    @unittest.skipUnless(sys.platform.startswith("win"), "只有 Windows")
    def test_windows_start_stop(self):
        hk = hotkey.GlobalHotkey(lambda: None)
        hk.start()
        self.assertIn(hk.ok, (True, False))         # 雲端的電腦可能不給註冊；重點是不卡住、不當掉
        if not hk.ok:
            self.assertTrue(hk.error)
        hk.stop()
        self.assertIsNone(hk._thread)
        # 停掉之後同一組鍵可以再註冊（有好好 UnregisterHotKey）
        hk2 = hotkey.GlobalHotkey(lambda: None)
        hk2.start()
        if hk.ok:
            self.assertTrue(hk2.ok)
        hk2.stop()


@unittest.skipUnless(HAVE_TK, "沒有螢幕可以開視窗")
class HomeWindowTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.d)

    def _wait(self, secs=0.3):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def test_shelves(self):
        shelves = {k: [a["id"] for a, _s in items] for k, _t, items in self.win.shelf_apps()}
        self.assertEqual(list(shelves), ["updates", "recent", "pins"])
        self.assertIn("magictool", shelves["updates"])
        self.assertEqual(shelves["recent"], ["tallomi", "magictool"])
        self.assertIn("updates", self.win.shelf_tiles)
        subs = [t.sub for t in self.win.shelf_tiles["updates"]]
        self.assertTrue(any(s.startswith("待收 v") for s in subs))
        # 關掉「有新版」列
        self.win.toggle_shelf("shelf_updates")
        self.assertNotIn("updates", [k for k, _t, _i in self.win.shelf_apps()])
        self.win.toggle_shelf("shelf_updates")
        # 有新版的軟體暫停後就不在「有新版」列（擁有者的待收還在）
        self.hub.pause("inspectr")
        ids = [a["id"] for k, _t, items in self.win.shelf_apps() if k == "updates" for a, _s in items]
        self.assertIn("inspectr", ids)         # 擁有者模式：inspectr 有待收
        hub2, d2 = demo.make(owner_mode=False)
        try:
            root2 = tk.Toplevel(self.root)
            hub2.pause("inspectr")
            w2 = self.gui.HubWindow(root2, hub2)
            ids2 = [a["id"] for k, _t, items in w2.shelf_apps() if k == "updates" for a, _s in items]
            self.assertNotIn("inspectr", ids2)
            self.assertIn("magpie", ids2)
            w2.close()
            root2.destroy()
        finally:
            demo.cleanup(d2)

    def test_update_tile_jumps_to_card(self):
        # v0.7.0 起這一列只排一行（放不下的收成「＋N 個」）：用排得進去的第一個軟體（不同字型寬度不同）
        tile = self.win.shelf_tiles["updates"][0]
        aid = tile.app["id"]
        with unittest.mock.patch.object(self.win, "open_app") as op:
            tile.on_click()
            op.assert_not_called()
        self.gui._pump(self.root, 3)
        self.assertTrue(self.win.cards[aid].winfo_ismapped())

    def test_palette(self):
        win = self.win
        win.open_palette()
        self.gui._pump(self.root, 4)
        p = win.palette
        self.assertIsNotNone(p)
        texts = [x["text"] for x in p.items]
        self.assertIn("檢查更新", texts)
        self.assertIn("版本紀錄：待收", texts)
        self.assertTrue(any(t.startswith("收更新 Magic Tool") for t in texts))
        self.assertTrue(texts[0].startswith(("收更新", "更新")))        # 有事要做的排最前面
        p.text.set("外觀 韓")
        self.gui._pump(self.root, 2)
        self.assertEqual([x["text"] for x in p.shown], ["外觀：韓系"])
        p.text.set("zzzz 找不到")
        self.gui._pump(self.root, 2)
        self.assertEqual(p.shown, [])
        self.assertTrue(p.empty.winfo_ismapped())
        p.text.set("外觀 深色")
        self.gui._pump(self.root, 2)
        p.run(0)
        self.assertTrue(until(self.root, lambda: win.palette is None and win.theme == "dark"))
        self.assertIsNone(win.palette)
        self.assertEqual(win.theme, "dark")
        # 收更新：按的是卡片上同一個按鈕（會先跳確認）
        win.open_palette()
        p = win.palette
        p.text.set("收更新 magic")
        self.gui._pump(self.root, 2)
        with unittest.mock.patch.object(self.gui.Card, "on_receive") as rcv:
            p.run(0)
            self.assertTrue(until(self.root, lambda: rcv.called))
            rcv.assert_called_once()

    def test_palette_not_owner_has_no_receive(self):
        hub2, d2 = demo.make(owner_mode=False)
        try:
            root2 = tk.Toplevel(self.root)
            w2 = self.gui.HubWindow(root2, hub2)
            texts = [x["text"] for x in w2.palette_items()]
            self.assertFalse(any(t.startswith("收更新") for t in texts))
            self.assertNotIn("版本紀錄：待收", texts)
            w2.close()
            root2.destroy()
        finally:
            demo.cleanup(d2)

    def test_digits_open_pins(self):
        win = self.win
        win.pin("magpie")
        win.pin("inspectr")
        calls = []
        win.dock_open = calls.append
        ev = type("E", (), {"char": "2", "widget": win.scroll.canvas, "state": 0})()
        self.assertEqual(win.on_key(ev), "break")
        self.assertEqual(calls, ["inspectr"])
        ev.char = "9"
        self.assertIsNone(win.on_key(ev))            # 沒有第 9 個
        ev.char, ev.widget = "1", win.search_entry    # 在搜尋框裡打字：不算
        self.assertIsNone(win.on_key(ev))
        ev.widget, ev.state = win.scroll.canvas, 0x0004
        self.assertIsNone(win.on_key(ev))            # Ctrl+1 不算
        self.assertEqual(calls, ["inspectr"])

    def test_pause_buttons(self):
        both = self.win.cards["magpie"]                         # 有新版又有待收（v0.61.0）：縮成一句話，選項在「稍後…」
        self.assertEqual(both.one_block(both.v), "receive")
        more = {it[0]: it[1] for it in both.more_items() if it and it[0] != "sub"}
        ver = both.v["published"]["version"]
        self.assertEqual(more[f"新版 v{ver}：稍後再提醒"], both.on_later)
        self.assertEqual(more[f"新版 v{ver}：先不要這一版"], both.on_skip)
        self.assertEqual(more["暫停更新 1 週"], both.on_pause)
        card = next(c for c in self.win.cards.values()
                    if self.gui.card_status(c.v) == "update" and not self.gui.has_pending(c.v) and not c.v["dev_folder"])
        texts = []

        def walk(w):
            for c in w.winfo_children():
                try:
                    texts.append(str(c.cget("text")))
                except tk.TclError:
                    pass
                walk(c)
        walk(card)
        menu = [t for t, _fn in card.update_menu_items()]
        self.assertIn("先不要這一版", menu)
        self.assertIn("暫停更新 1 週", menu)
        self.assertNotIn("▾", texts)                           # v0.52.0：卡片上只剩「▾ N 條說明」一個箭頭
        self.assertNotIn("稍後", texts)
        card.toggle_notes()                                    # 「稍後」那幾個在展開的說明下面
        texts.clear()
        walk(card)
        for want in ("稍後", "先不要這一版", "暫停更新 1 週"):
            self.assertIn(want, texts)
        card.toggle_notes()
        card.on_pause()
        self.gui._pump(self.root, 3)
        self.assertEqual(self.gui.card_status(self.hub.view(card.app)), "paused")
        labels = [it[0] for it in card.more_items() if it]
        self.assertTrue(any(x.startswith("恢復更新") for x in labels))
        card.on_unpause()
        self.assertEqual(self.gui.card_status(self.hub.view(card.app)), "update")

    def test_versions_dialog(self):
        win = self.win
        win.open_versions("pending")
        self.gui._pump(self.root, 4)
        dlg = win.versions_dlg
        text = dlg.txt.get("1.0", "end")
        self.assertIn("示範：卡片換新樣子", text)
        self.assertIn("收更新前先自動備份", text)
        rel, pend = dlg.rows()
        n = sum(1 for a in self.hub.apps() if self.gui.has_pending(self.hub.view(a)))
        self.assertEqual(len(pend), n)
        self.assertGreater(n, 3)
        dlg.show("released")
        text = dlg.txt.get("1.0", "end")
        self.assertIn("第 2 條說明", text)
        self.assertIn("你裝的是 v0.9.0", text)
        dlg.go("notebook")
        self.gui._pump(self.root, 4)
        self.assertIsNone(win.versions_dlg)
        self.assertTrue(win.cards["notebook"].winfo_ismapped())


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()
