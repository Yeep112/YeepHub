"""動態、回報內容、打開速度、多久沒用、一鍵打開一組。

從 test_v0160、test_v0250、test_v0300 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import time
import unittest
from unittest import mock

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class SetsReportStartupTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)

    def tearDown(self):
        demo.cleanup(self.d)

    def test_app_sets(self):
        hub = self.hub
        self.assertEqual(hub.app_sets(), [])
        hub.add_to_set("量測", "lowtempanalysis")
        hub.add_to_set("量測", "inspectr")
        hub.add_to_set("量測", "inspectr")                                    # 不會重複
        self.assertEqual(hub.app_sets(), [{"name": "量測", "apps": ["lowtempanalysis", "inspectr"]}])
        self.assertEqual(hub.sets_of("inspectr"), ["量測"])
        with self.assertRaises(KeyError):
            hub.add_to_set("量測", "nope")
        hub.remove_from_set("量測", "inspectr")
        hub.remove_from_set("量測", "lowtempanalysis")                        # 空了：整個組合不見
        self.assertEqual(hub.app_sets(), [])

    def test_report_text(self):
        hub = self.hub
        hub.log_event("open", "magictool", "打開 Magic Tool")
        hub.write_error("ValueError: 測試")
        text = hub.report_text()
        for part in ("== 各軟體", "== 體檢", "== 動態", "打開 Magic Tool", "Magic Tool："):
            self.assertIn(part, text)
        self.assertNotIn("token", text.lower())

    def test_startup_stats_and_health(self):
        hub = self.hub
        self.assertIsNone(hub.startup_stats())
        for s_ in (0.8, 0.9, 1.0):
            hub.note_startup(s_)
        hub.note_startup(30, background=True)                                  # 開機那次不算進一般的
        self.assertEqual(hub.startup_stats(), (1.0, 0.9, 3))
        self.assertTrue(any(x["name"] == "打開速度" and x["all"] for x in hub.health_ok()))
        self.assertFalse([i for i in hub.health() if i["fix"] == "housekeep"])
        hub.note_startup(5.0)
        slow = [i for i in hub.health() if i["fix"] == "housekeep"]
        self.assertEqual(len(slow), 1)
        self.assertIn("5.0 秒", slow[0]["text"])


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class OpenSetTest(unittest.TestCase):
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

    def test_open_app_set_one_by_one(self):
        win = self.win
        ids = [aid for aid, c in win.cards.items() if c.open_btn is not None and not c.open_btn.instate(["disabled"])][:2]
        self.assertEqual(len(ids), 2)
        win.ask_add_to_set(ids[0], answer="量測")
        win.ask_add_to_set(ids[1], answer="量測")
        self.assertIn("量測", win.set_btns)
        later, opened = [], []
        win.open_app = lambda card: opened.append(card.app["id"])
        got = win.open_app_set("量測", later=lambda ms, fn: later.append((ms, fn)))
        self.assertEqual(got, ids)
        self.assertEqual([ms for ms, _f in later], [0, win.SET_GAP_MS])          # 一個一個，不同時搶
        for _ms, fn in later:
            fn()
        self.assertEqual(opened, ids)
        self.assertTrue(any(it["text"] == "打開組合：量測" for it in win.palette_items()))
        items = [it[0] for it in win.cards[ids[0]].more_items() if it]
        self.assertIn("從組合「量測」拿掉", items)


class UnusedTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)

    def tearDown(self):
        demo.cleanup(self.d)

    def test_unused(self):
        h, now = self.hub, time.time()
        inst = [a["id"] for a in h.apps(include_hub=False) if h.view(a)["is_installed"]
                and not h.view(a)["website_only"]]
        self.assertGreaterEqual(len(inst), 2)
        opens = h.store.section("opens")
        opens.clear()
        opens[inst[0]] = {"at": now - 20 * 86400}
        opens[inst[1]] = {"at": now - 86400}
        seen = h.store.section("installed_seen")
        for a in inst:
            seen[a] = now - 30 * 86400
        rows = h.unused_apps(now)
        ids = [a for a, _d, _p in rows]
        self.assertIn(inst[0], ids)
        self.assertNotIn(inst[1], ids)                                    # 昨天才開過
        self.assertEqual(dict((a, d) for a, d, _p in rows)[inst[0]], 20)
        for a in inst[2:]:
            self.assertIsNone(dict((x, d) for x, d, _p in rows)[a])       # 裝了 30 天、沒開過
        self.assertIn(("多久沒用", mock.ANY), [(k, mock.ANY) for k, _v in h.weekly_lines(now)])
        seen[inst[2] if len(inst) > 2 else inst[0]] = now                 # 剛裝的不算
        if len(inst) > 2:
            self.assertNotIn(inst[2], [a for a, _d, _p in h.unused_apps(now)])

    def test_note_installed_on_view(self):
        h = self.hub
        h.store.section("installed_seen").clear()
        app = next(a for a in h.apps(include_hub=False) if h.view(a)["is_installed"])
        h.view(app)
        self.assertIsNotNone(h.installed_since(app["id"]))


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class FiltersTest(unittest.TestCase):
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

    def test_activity_filters(self):
        hub, win = self.hub, self.win
        aid = next(iter(win.cards))
        hub.log_event("receive", aid, "收更新 v1：已發佈")
        hub.log_event("receive", aid, "收更新 v2：沒有發佈（測試沒過）")
        hub.log_event("open", aid, "打開")
        dlg = self.gui.ActivityDialog(win)
        allev = hub.events()
        dlg.set_only("receive")
        self.assertTrue(all(e["kind"] == "receive" for e in dlg.pick(allev)))
        dlg.set_only("failed")
        got = dlg.pick(allev)
        self.assertTrue(got and all("沒有發佈" in e["text"] or e["kind"] == "openfail" or "失敗" in e["text"] for e in got))
        dlg.set_only("failed")                                         # 再按一次＝取消
        self.assertEqual(dlg.pick(allev), allev)
        dlg.close()


if __name__ == "__main__":
    unittest.main()
