"""v0.25.0：指令面板打樣品編號；收更新健康度；每週回顧「多久沒用」；設定同步資料夾。"""
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from yeephub import demo, prefs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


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


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.a, self.da = demo.make(owner_mode=False)
        self.b, self.db = demo.make(owner_mode=False)
        self.sync = tempfile.mkdtemp(prefix="yeephub-sync-")

    def tearDown(self):
        demo.cleanup(self.da)
        demo.cleanup(self.db)
        shutil.rmtree(self.sync, ignore_errors=True)

    def test_round_trip(self):
        a, b = self.a, self.b
        with mock.patch.object(prefs, "machine_name", return_value="LAB-PC"):
            self.assertEqual(prefs.sync_save(a), "nodir")
            self.assertIsNone(prefs.set_sync_dir(a, self.sync))
            a.store.section("ui")["theme"] = "anime"
            self.assertEqual(prefs.sync_save(a), "saved")
            self.assertEqual(prefs.sync_save(a), "same")                  # 沒變就不寫
            self.assertIsNone(prefs.sync_incoming(a))                     # 自己存的不問
        with mock.patch.object(prefs, "machine_name", return_value="HOME-PC"):
            b.store.section("ui")["theme"] = "dark"
            inc = prefs.set_sync_dir(b, self.sync)
            self.assertEqual(inc["machine"], "LAB-PC")
            self.assertEqual(prefs.sync_save(b), "waiting")               # 還沒問過：不蓋掉
            prefs.import_(b, inc["path"])
            prefs.sync_seen(b, inc["digest"])
            self.assertEqual(b.ui_get("theme"), "anime")
            self.assertIsNone(prefs.sync_incoming(b))
            b.store.section("ui")["theme"] = "korean"
            self.assertEqual(prefs.sync_save(b), "saved")
        with mock.patch.object(prefs, "machine_name", return_value="LAB-PC"):
            inc = prefs.sync_incoming(a)
            self.assertEqual(inc["machine"], "HOME-PC")
        data = prefs.read(os.path.join(self.sync, prefs.SYNC_NAME))
        self.assertNotIn("sync_dir", data["ui"])                          # 資料夾位置是每台電腦自己的
        self.assertNotIn("sync_seen", data["ui"])

    def test_missing_folder(self):
        prefs.set_sync_dir(self.a, os.path.join(self.sync, "沒有這個"))
        self.assertEqual(prefs.sync_save(self.a), "missing")


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class GuiV0250Test(unittest.TestCase):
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

    def test_palette_sample(self):
        items = self.win.palette_sample_items("P038")
        names = [it["text"] for it in items]
        self.assertTrue(any("Magic Tool" in n and "P038" in n for n in names))
        self.assertTrue(any("LowTempAnalysis" in n for n in names))
        self.assertTrue(any("Daybook" in n and "日誌" in n for n in names))          # v0.43.0
        self.assertEqual(self.win.palette_sample_items("檢查更新"), [])
        self.assertEqual(self.win.palette_sample_items("F5"), [])
        with mock.patch.object(self.win, "handoff") as h:
            next(it for it in items if "Magic Tool" in it["text"])["run"]()
            h.assert_called_once_with(None, "magictool", {"sample": "P038"})
        pal = self.gui.Palette(self.win)
        try:
            shown = pal.matches("901")
            self.assertTrue(any(it["text"].startswith("樣品 901") for it in shown))
        finally:
            pal.close()

    def test_health_receive_rows(self):
        self.hub.log_event("receive", "magictool", "收更新 v1：沒有發佈（這台電腦上的測試沒過）", save=False)
        self.hub.log_event("receive", "magictool", "收更新 v1：已發佈", save=False)
        self.win.open_health()
        self.gui._pump(self.root, 4)
        dlg = self.win.health_dlg
        self.assertTrue(any("2 次裡 1 次發佈" in l.cget("text") for l in dlg.receive_rows))
        dlg.close()

    def test_settings_sync_row(self):
        self.sync = tempfile.mkdtemp(prefix="yeephub-sync-")
        self.win.open_settings()
        self.gui._pump(self.root, 3)
        self.assertIn("沒有設定", self.win.settings_dlg.sync_lbl.cget("text"))
        self.win.set_sync_dir(self.sync)
        self.assertTrue(os.path.isfile(os.path.join(self.sync, prefs.SYNC_NAME)))
        self.win.settings_dlg.show()
        self.assertIn(self.sync, self.win.settings_dlg.sync_lbl.cget("text"))
        self.win.set_sync_dir("")
        self.assertFalse(self.hub.ui_get("sync_dir"))


if __name__ == "__main__":
    unittest.main()
