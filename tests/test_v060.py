"""v0.6.0：標題列重畫排程、整理空間、改名字和圖示、啟動參數、完整開啟紀錄、專注模式、離線排隊收更新、
設定備份（匯出／匯入）、卡片上看待收那一版的重點。"""
import json
import os
import time
import unittest
from unittest import mock

from tests.helpers import tempdir, write
from yeephub import demo, housekeep, prefs, procs

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

OLD = time.time() - 40 * 86400


def _old(path, ts=OLD):
    os.utime(path, (ts, ts))
    return path


class HousekeepTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, self.d)
        self.data = self.hub.data_dir

    def test_sweep_cleans_only_leftovers(self):
        dl = os.path.join(self.data, "downloads")
        old_zip = _old(write_ret(os.path.join(dl, "magictool-old.zip"), b"x" * 1000))
        fresh = write_ret(os.path.join(dl, "magictool-now.zip"), b"x" * 10)        # 正在下載的：不能清
        staged_zip = _old(write_ret(os.path.join(dl, "lowtemp-staged.zip"), b"x" * 10))
        self.hub.store.section("staged")["lowtempanalysis"] = {"zip": staged_zip, "version": "9.9.9",
                                                               "at": time.time()}
        stale_zip = _old(write_ret(os.path.join(dl, "magpie-stale.zip"), b"x" * 500))
        self.hub.store.section("staged")["magpie"] = {"zip": stale_zip, "version": "9.9.9", "at": OLD}
        logs = os.path.join(self.data, "logs")
        old_log = _old(write_ret(os.path.join(logs, "magictool.log"), "old"))
        side_log = _old(write_ret(os.path.join(logs, "tallomi-1700000000.log"), "x"), time.time() - 2 * 86400)
        new_log = write_ret(os.path.join(logs, "inspectr.log"), "new")
        rb = os.path.join(self.data, "rollback")
        keep_rb = write_ret(os.path.join(rb, "magictool", "rollback.json"), "{}")
        _old(write_ret(os.path.join(rb, "gone-app", "rollback.json"), "{}"))
        media_dir = os.path.join(self.data, "media")
        used = write_ret(os.path.join(media_dir, "header-1.png"), b"p")
        self.hub.ui_set("header_pic", used)
        _old(write_ret(os.path.join(media_dir, "header-0.png"), b"p" * 300))
        half = _old(write_ret(os.path.join(self.hub.folder(self.hub.app("magictool")), "x.py" + housekeep.NEW_SUFFIX),
                              "half"))
        with tempdir() as tmp:
            stray = os.path.join(tmp, "yeephub-demo-old")
            os.makedirs(stray)
            _old(stray)
            other = os.path.join(tmp, "someone-else")
            os.makedirs(other)
            _old(other)
            res = self.hub.housekeep(temp_root=tmp)
            self.assertFalse(os.path.exists(stray))
            self.assertTrue(os.path.exists(other))           # 別人的暫存不碰
        for p in (old_zip, stale_zip, old_log, side_log, half):
            self.assertFalse(os.path.exists(p), p)
        for p in (fresh, staged_zip, new_log, keep_rb, used):
            self.assertTrue(os.path.exists(p), p)
        self.assertFalse(os.path.exists(os.path.join(rb, "gone-app")))
        self.assertNotIn("magpie", self.hub.store.section("staged"))
        self.assertIn("lowtempanalysis", self.hub.store.section("staged"))
        self.assertGreaterEqual(res["files"], 8)
        self.assertGreater(res["bytes"], 1500)
        text = housekeep.describe(res, lambda b: f"{b} B")
        self.assertIn("下載暫存", text)
        self.assertFalse(self.hub.housekeep_due())           # 剛清過：一天內打開不再清
        self.assertTrue(self.hub.housekeep_due(now=time.time() + 2 * 86400))
        os.remove(fresh)                                      # 自己建的也收掉

    def test_nothing_to_clean(self):
        with tempdir() as tmp:
            res = self.hub.housekeep(temp_root=tmp)
        self.assertEqual(res["files"], 0)
        self.assertIn("很乾淨", housekeep.describe(res, str))


def write_ret(path, data):
    write(path, data)
    return path


class HubFeaturesTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, self.d)

    def test_rename_and_icon_overlay(self):
        hub = self.hub
        self.assertEqual(hub.rename("magictool", "  我的   魔法工具 "), "我的 魔法工具")
        a = hub.app("magictool")
        self.assertEqual((a["name"], a["orig_name"]), ("我的 魔法工具", "Magic Tool"))
        self.assertIn("我的 魔法工具", [x["name"] for x in hub.apps()])
        hub.rename("magictool", "Magic Tool")                # 跟原本一樣 = 用回原本的
        self.assertNotIn("orig_name", hub.app("magictool"))
        hub.rename("magictool", "x" * 99)
        self.assertEqual(len(hub.app("magictool")["name"]), hub.NAME_MAX)
        icon = demo.demo_gif(os.path.join(self.d, "icon.gif"))
        hub.set_icon("magictool", icon)
        self.assertEqual(hub.app("magictool")["icon_file"], icon)
        os.remove(icon)                                        # 檔案不見了：當作沒換
        self.assertNotIn("icon_file", hub.app("magictool"))
        hub.rename("magictool", "")
        hub.set_icon("magictool", None)
        self.assertNotIn("magictool", hub.store.section("custom"))

    def test_launch_args(self):
        hub = self.hub
        self.assertEqual(hub.set_launch_args("magictool", "  --debug\n  \"a b\" "), '--debug "a b"')
        self.assertEqual(procs.split_args(hub.launch_args("magictool")), ["--debug", "a b"])
        self.assertEqual(procs.split_args('x ""'), ["x", ""])
        self.assertEqual(procs.split_args(""), [])
        with self.assertRaises(Exception):
            hub.set_launch_args("magictool", "x" * 400)
        calls = []
        folder = hub.folder(hub.app("magictool"))

        class P:
            def __init__(self, cmd, **kw):
                calls.append((cmd, kw))
        real = procs.launch
        with mock.patch.object(procs, "launch",
                               side_effect=lambda *a, **k: real(*a, **dict(k, platform="win32"))):
            hub.open("magictool", popen=P)          # 當作在 Windows（bat 用 cmd 開；不會真的開任何東西）
        cmd = calls[-1][0]
        self.assertTrue(cmd.endswith('--debug "a b""'), cmd)
        info = hub.last_log("magictool")
        self.assertIn("--debug", info["info"])
        self.assertIn(folder, info["info"])
        # Windows 的 bat 加參數：整串用 cmd /s /c "..." 包起來（不然有兩對引號時 cmd 會吃掉頭尾）
        bat = os.path.join(self.d, "a b", "run me.bat")
        write(bat, "echo\n")
        procs.launch(os.path.dirname(bat), ["run me.bat"], popen=P, platform="win32", args=["x y"])
        self.assertIsInstance(calls[-1][0], str)
        self.assertTrue(calls[-1][0].startswith('cmd /d /s /c ""'))
        self.assertTrue(calls[-1][0].endswith('"x y""'))
        procs.launch(os.path.dirname(bat), ["run me.bat"], popen=P, platform="win32")      # 沒參數：照舊
        self.assertEqual(calls[-1][0][:3], ["cmd", "/d", "/c"])

    def test_focus(self):
        hub = self.hub
        self.assertIsNone(hub.focus_until())
        self.assertEqual(hub.focus_on(), -1)
        self.assertEqual(hub.focus_until(), -1)
        until = hub.focus_on(2, now=1000)
        self.assertEqual(until, 1000 + 7200)
        self.assertIsNotNone(hub.focus_until(now=2000))
        self.assertIsNone(hub.focus_until(now=9000))           # 過期自動結束
        hub.focus_off()
        self.assertIsNone(hub.focus_until())

    def test_receive_queue(self):
        hub = self.hub
        hub.queue_receive("magictool", "1.1.2", now=5)
        hub.queue_receive("inspectr", "1.1.5", now=6)
        hub.queue_receive("magictool", "1.1.3", now=7)        # 同一個只排一次（新的蓋舊的）
        self.assertEqual([(q["app"], q["version"]) for q in hub.receive_queue()],
                         [("inspectr", "1.1.5"), ("magictool", "1.1.3")])
        self.assertTrue(hub.view(hub.app("magictool"))["queued"])
        hub.unqueue_receive("inspectr")
        self.assertIsNone(hub.queued("inspectr"))
        self.assertFalse(hub.online(probe=lambda: False))
        self.assertTrue(hub.online(probe=lambda: True))
        self.assertFalse(hub.online(probe=lambda: 1 / 0))
        self.assertFalse(hub.online())                         # 測試不能連網


class PrefsTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, self.d)

    def test_roundtrip(self):
        hub = self.hub
        hub.ui_set("theme", "anime")
        hub.ui_set("pins", ["magictool", "tallomi"])
        hub.ui_set("ai_perm", "write")                         # 不能被匯出
        hub.set_launch_args("magictool", "--x")
        hub.rename("inspectr", "看量測")
        gif = demo.demo_gif(os.path.join(self.d, "a.gif"))
        from yeephub import media
        hub.set_icon("inspectr", media.import_picture(gif, hub.data_dir, "icon-inspectr"))
        hub.ui_set("header_pic", media.import_picture(gif, hub.data_dir, "header"))
        hub.store.section("dirs")["magictool"] = "C:\\secret"
        path = os.path.join(self.d, "s.yeephub.json")
        prefs.export(hub, path)
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        for bad in ("ai_perm", "secret", "dirs", "owner"):
            self.assertNotIn(bad, raw)
        hub2, d2 = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d2)
        res = prefs.import_(hub2, path)
        self.assertEqual(hub2.ui_get("theme"), "anime")
        self.assertEqual(hub2.pins(), ["magictool", "tallomi"])
        self.assertEqual(hub2.launch_args("magictool"), "--x")
        self.assertEqual(hub2.app("inspectr")["name"], "看量測")
        self.assertTrue(os.path.isfile(hub2.app("inspectr")["icon_file"]))
        self.assertTrue(hub2.app("inspectr")["icon_file"].startswith(hub2.data_dir))
        self.assertTrue(os.path.isfile(hub2.ui_get("header_pic")))
        self.assertTrue(res["done"])

    def test_rejects_bad_files(self):
        p = os.path.join(self.d, "bad.json")
        for content in ("not json", json.dumps({"kind": "other"}), json.dumps({"kind": prefs.KIND, "format": 99})):
            write(p, content)
            with self.assertRaises(prefs.PrefsError):
                prefs.import_(self.hub, p)
        write(p, json.dumps({"kind": prefs.KIND, "format": 1, "ui": {"theme": 5, "pins": ["nope", "tallomi"]},
                             "names": {"nope": "x"}, "launch_args": {"nope": "y"},
                             "pictures": {"header": {"ext": ".exe", "data": "AAAA"},
                                          "icon-nope": {"ext": ".png", "data": "AAAA"},
                                          "card-tallomi": {"ext": ".png", "data": "%%%"}}}))
        res = prefs.import_(self.hub, p)
        self.assertEqual(self.hub.pins(), ["tallomi"])
        self.assertNotEqual(self.hub.ui_get("theme"), 5)
        self.assertEqual(len(res["skipped"]), 3)          # theme 型別、.exe、壞掉的 base64


@unittest.skipUnless(HAVE_TK, "沒有螢幕可以開視窗")
class WindowTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.d)

    def _wait(self, secs=0.4):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def pending_jobs(self):
        out = []
        for jid in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            try:
                out.append(str(self.root.tk.call("after", "info", jid)))
            except tk.TclError:
                pass
        return out

    def test_no_header_job_left_after_close(self):
        for key, _n in self.gui.THEME_ORDER:
            self.win.set_theme(key)
        self.win.set_header_picture(None)
        self.win.close()
        left = [j for j in self.pending_jobs() if "_header_tick" in j or "_draw_header" in j]
        self.assertEqual(left, [])

    def test_owner_worklog_on_card(self):
        card = self.win.cards["magictool"]
        texts = " ".join(w.cget("text") for w in self.gui._descendants(card) if w.winfo_class() == "Label")
        self.assertIn("卡片加上漸層和進度條", texts)
        self.assertIn("示範：卡片換新樣子", texts)

    def test_rename_from_menu(self):
        card = self.win.cards["magictool"]
        labels = [it[0] for it in card.more_items() if it]
        for want in ("改名字…", "換圖示…（PNG、GIF）", "看完整的開啟紀錄"):
            self.assertIn(want, labels)
        self.assertTrue(any(x.startswith("啟動參數") for x in labels))
        with mock.patch.object(self.gui, "ask_text", return_value="我的魔法"):
            card.on_rename()
        self.gui._pump(self.root, 4)
        self.assertEqual(self.win.cards["magictool"].title_lbl.cget("text"), "我的魔法")
        texts = [x["text"] for x in self.win.palette_items()]
        self.assertIn("打開 我的魔法", texts)
        hits = self.gui.Palette.matches(type("P", (), {"items": self.win.palette_items()})(), "magic tool")
        self.assertTrue(any("我的魔法" in h["text"] for h in hits))       # 用原本的名字也找得到
        with mock.patch.object(self.gui, "ask_text", return_value="--safe"):
            self.win.cards["magictool"].on_launch_args()
        self.assertEqual(self.hub.launch_args("magictool"), "--safe")

    def test_log_dialog(self):
        card = self.win.cards["magictool"]
        self.assertIsNone(card.on_show_log())                 # 還沒開過
        self.hub.open("magictool", opener=lambda path, folder: None)      # 不真的開任何東西
        with open(self.hub.log_path("magictool", new=False), "a", encoding="utf-8") as f:
            f.write("starting\nTraceback: error boom\nError again\n")
        dlg = card.on_show_log()
        self.assertIsNotNone(dlg)
        dlg.find.set("error")
        self.gui._pump(self.root, 2)
        self.assertEqual(dlg.highlight(), 2)
        self.assertTrue(dlg.txt.tag_ranges("err"))
        dlg.copy()
        self.assertIn("boom", self.root.clipboard_get())
        dlg.close()
        self.assertEqual(self.win.log_dlgs, [])

    def test_focus_mode(self):
        win = self.win
        self.assertIn("updates", [k for k, _t, _i in win.shelf_apps()])
        win.focus_on(2)
        self.gui._pump(self.root, 4)
        self.assertNotIn("updates", [k for k, _t, _i in win.shelf_apps()])
        self.assertTrue(win.focus_text().startswith("專注到"))
        self.assertIn("專注", win.island_lines()[0][1])
        win.show_flash("不該出現")
        self.assertIsNone(win.flash)
        win.show_flash("一定要說的", force=True)
        self.assertIsNotNone(win.flash)
        card = next(c for c in win.cards.values() if self.gui.card_status(c.v) == "update")
        texts = " ".join(w.cget("text") for w in self.gui._descendants(card) if w.winfo_class() == "Label")
        self.assertIn("專注中，先不打擾", texts)
        self.assertIsNotNone(win._focus_job)
        win.focus_off()
        self.assertIsNone(win._focus_job)
        self.assertIn("updates", [k for k, _t, _i in win.shelf_apps()])
        self.assertTrue(any("專注" in str(it[1]) for it in win.settings_items() if it and it[0] == "sub"))

    def test_focus_expires(self):
        self.hub.ui_set("focus_until", time.time() + 0.3)
        self.win._schedule_focus_end()
        self._wait(1.0)
        self.assertFalse(self.win.focus_active())

    def test_offline_receive_queues(self):
        win = self.win
        card = win.cards["magictool"]
        received = []
        self.hub.receive = lambda aid, popen=None, **kw: received.append(aid) or (True, 2.0)
        with mock.patch.object(self.gui.messagebox, "askokcancel", return_value=True), \
                mock.patch.object(self.gui.messagebox, "askyesno", return_value=True) as yes:
            win.start_receive(card, probe=lambda: False)
            self._wait(0.6)
        yes.assert_called_once()
        self.assertEqual(received, [])
        self.assertTrue(self.hub.queued("magictool"))
        self.assertIn("排隊等網路", " ".join(w.cget("text") for w in self.gui._descendants(win.cards["magictool"])
                                          if w.winfo_class() == "Label"))
        # 連上網路（檢查更新成功）→ 上面提醒；按「收」才收
        self.hub.last_offline = False
        first = win.check_queue()
        self.assertEqual(first["app"], "magictool")
        self.assertTrue(win.notice_state.get("queue"))
        with mock.patch.object(self.gui.messagebox, "askokcancel", return_value=True):
            win.start_receive(win.cards["magictool"], from_queue=True, probe=lambda: True)
            self._wait(0.8)
        self.assertEqual(received, ["magictool"])
        self.assertIsNone(self.hub.queued("magictool"))
        self.assertIsNone(win.check_queue())

    def test_settings_export_import(self):
        win = self.win
        path = os.path.join(self.d, "x.yeephub.json")
        self.hub.ui_set("pins", ["inspectr"])
        with mock.patch.object(self.gui.filedialog, "asksaveasfilename", return_value=path), \
                mock.patch.object(self.gui.messagebox, "showinfo"):
            win.on_export()
        self.hub.ui_set("pins", [])
        self.hub.ui_set("theme", "light")
        res = win.on_import(path)
        self.assertTrue(res["done"])
        self.assertEqual(win.pins, ["inspectr"])
        self.assertIn("已匯入", win.notice_state["text"])

    def test_housekeep_button(self):
        win = self.win
        real = self.hub.housekeep
        self.hub.housekeep = lambda: real(temp_root=self.d)     # 不碰這台電腦真的暫存資料夾
        win.do_housekeep()
        self._wait(0.8)
        self.assertIn("暫存", win.notice_state["text"])
        self.assertTrue(any(x["text"] == "整理空間" for x in win.palette_items()))


if __name__ == "__main__":
    unittest.main()
