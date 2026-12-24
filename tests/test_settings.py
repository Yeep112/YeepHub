"""設定視窗：開關、分頁、找字、還原預設；小視窗記住位置；設定同步資料夾。

從 test_v0150、test_v0160、test_v0250、test_v0320、test_v0340、test_v0350 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from tests.helpers import tempdir
from yeephub import demo, prefs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class SwitchesTest(unittest.TestCase):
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

    def test_settings_switches(self):
        win, g = self.win, self.gui
        with mock.patch.object(win, "toggle_autostart"):
            dlg = win.open_settings()
            g._pump(self.root, 3)
            self.assertIn("reduce_motion", dlg.switches)
            sw = dlg.switches["reduce_motion"]
            self.assertFalse(sw.on)
            sw.toggle()
            self.assertTrue(self.hub.ui_get("reduce_motion") and sw.on)
            self.assertFalse(win.motion_ok())
            card = next(iter(win.cards.values()))
            self.assertFalse(card.fade_in())                                 # 減少動畫：不淡入
            sw.toggle()
            self.assertTrue(win.motion_ok() and card.fade_in())
            before = bool(self.hub.ui_get("receive_bg", True))
            dlg.switches["receive_bg"].toggle()
            self.assertEqual(bool(self.hub.ui_get("receive_bg", True)), not before)
            self.assertIs(win.open_settings(), dlg)                          # 只開一個
            dlg.close()
        self.assertIsNone(win.settings_dlg)
        self.assertTrue(any(it and it[0] != "sub" and "減少動畫" in it[0] for it in win.settings_items()))

    def test_dialogs_remember_place(self):
        win, g = self.win, self.gui
        self.assertIsNone(win.dialog_geometry("health_dlg"))                 # 示範資料平常不記
        win.remember_in_demo = True
        dlg = win.open_health()
        dlg.top.geometry("700x500+60+70")
        g._pump(self.root, 3)
        dlg.close()
        saved = self.hub.ui_get("dlg_geo")["health_dlg"]
        self.assertEqual(g.parse_geometry(saved)[:2], (700, 500))
        dlg = win.open_health()
        g._pump(self.root, 3)
        self.assertEqual((dlg.top.winfo_width(), dlg.top.winfo_height()), (700, 500))
        dlg.close()


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class KeepVersionsTest(unittest.TestCase):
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

    def test_settings_keep_versions_and_export(self):
        win, g = self.win, self.gui
        dlg = win.open_settings()
        self.assertIn("還沒有備份", dlg.backup_lbl.cget("text"))
        win.set_rollback_keep(3)
        self.assertEqual(self.hub.ui_get("rollback_keep"), 3)
        dlg.close()
        act = win.open_activity()
        with tempdir() as d:
            p = act.export(path=os.path.join(d, "紀錄.txt"))
            with open(p, encoding="utf-8") as f:
                self.assertIn("== 各軟體", f.read())
        self.assertIn("== 體檢", act.copy())
        act.close()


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
class SyncRowTest(unittest.TestCase):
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


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class DefaultsTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1280x800")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_settings_defaults(self):
        win, hub = self.win, self.hub
        hub.ui_set("receive_bg", True)                           # 示範資料關著；先放回預設
        dlg = self.gui.SettingsDialog(win)
        self.assertEqual(dlg.changed_rows(), [])
        self.assertTrue(dlg.reset_btn.instate(["disabled"]))
        hub.ui_set("auto_update", True)
        hub.ui_set("shelf_recent", False)
        dlg.show()
        self.assertEqual(set(dlg.changed_rows()), {"auto_update", "shelf_recent"})
        self.assertIn("2 項", dlg.reset_btn.cget("text"))
        self.assertEqual(set(dlg.reset_defaults()), {"auto_update", "shelf_recent"})
        self.assertFalse(hub.ui_get("auto_update", False))
        self.assertTrue(hub.ui_get("shelf_recent", True))
        self.assertEqual(dlg.changed_rows(), [])
        dlg.close()


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class SearchTest(unittest.TestCase):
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

    def test_settings_search(self):
        dlg = self.gui.SettingsDialog(self.win)
        total = dlg.apply_query()
        self.assertGreater(total, 8)
        dlg.query.set("自動更新")
        n = dlg.apply_query()
        self.assertTrue(0 < n < total)
        dlg.query.set("排法")
        self.assertEqual(dlg.apply_query(), 1)
        dlg.query.set("沒有這種設定zzz")
        self.assertEqual(dlg.apply_query(), 0)
        dlg.query.set("")
        self.assertEqual(dlg.apply_query(), total)
        dlg.close()


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class TabsAndFirstRunTest(unittest.TestCase):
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

    def test_settings_tabs(self):
        dlg = self.gui.SettingsDialog(self.win)
        total = dlg.apply_query()
        counts = {}
        for key, _label, _words in dlg.TABS:
            counts[key] = dlg.set_tab(key)
        self.assertEqual(counts[""], total)
        for key in ("update", "look", "bg", "ai"):
            self.assertTrue(0 < counts[key] < total, (key, counts))
        self.assertEqual(counts["receive"], 0)                 # v0.52.0：不收更新的人，沒有「收更新」的設定和分頁
        self.assertEqual(len(dlg.tabs.winfo_children()), len(dlg.TABS) - 1)
        dlg.set_tab("ai")
        dlg.query.set("排法")                       # 有打字：不管分頁，全部找
        self.assertEqual(dlg.apply_query(), 1)
        dlg.query.set("")
        self.assertEqual(dlg.apply_query(), counts["ai"])
        self.assertEqual(dlg.set_tab("沒有這個分頁"), total)
        dlg.close()

    def test_welcome_only_for_fresh_non_owner(self):
        win, hub = self.win, self.hub
        self.assertFalse(win.should_welcome())                  # 示範資料：不跳
        hub.demo_root = None
        for c in win.cards.values():
            c.v = dict(c.v, is_installed=False)
        self.assertTrue(win.should_welcome())
        hub.owners["magictool"] = {"clone": self.d}
        self.assertFalse(win.should_welcome())                  # 擁有者的電腦：不跳
        hub.owners.pop("magictool")
        next(c for c in win.cards.values() if c.app.get("role") != "hub").v["is_installed"] = True
        self.assertFalse(win.should_welcome())                  # 已經在用了：不跳
        for c in win.cards.values():
            c.v = dict(c.v, is_installed=False)
        dlg = win.maybe_welcome()
        self.assertIsNotNone(dlg)
        self.assertTrue(dlg.install_btns)                       # 每個沒裝的都有「安裝」
        self.assertIn("auto_update", dlg.switches)
        names = {c.app["id"] for c, _i in dlg.apps()}
        self.assertNotIn("yeephub", names)
        dlg.done()
        self.assertTrue(hub.ui_get("welcomed"))
        self.assertFalse(win.should_welcome())                  # 看過就不再跳
        self.assertIn("welcomed", prefs.UI_KEYS)
        self.assertTrue(any("第一次使用" in it["text"] for it in win.palette_items()))


if __name__ == "__main__":
    unittest.main()
