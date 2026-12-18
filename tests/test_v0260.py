"""v0.26.0：展示模式；apps.json 以各軟體的 yeep.json 為準；截圖捲進畫面才讀；repo 裡誤放的 --shots 資料夾拿掉。"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

from yeephub import config, demo, localapps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_yeep_json as MY  # noqa: E402

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class PresentModeTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)

    def tearDown(self):
        demo.cleanup(self.d)

    def test_off_by_default(self):
        self.assertFalse(self.hub.present)
        self.assertEqual(self.hub.show_owner, self.hub.owner_mode)

    def test_hides_owner_paths_and_data(self):
        h = self.hub
        h.ui_set("present", True)
        self.assertTrue(h.owner_mode)                 # 背景照常是擁有者
        self.assertFalse(h.show_owner)                # 畫面上不出現
        p = os.path.join(self.d, "Users", "someone", "MagicTool")
        self.assertEqual(h.display_folder(p), "MagicTool")
        for app in h.apps():
            v = h.view(app)
            self.assertIsNone(v["owner"])
            self.assertIsNone(v["pending"])
            self.assertIsNone(v["data"])
            self.assertFalse(v.get("can_receive"))
        h.ui_set("present", False)
        self.assertEqual(h.display_folder(p), p)


class YeepJsonTest(unittest.TestCase):
    def setUp(self):
        self.data = config.load()
        self.mt = config.find(self.data, "magictool")

    def test_own_yeep_json_matches(self):
        with open(os.path.join(ROOT, "yeep.json"), encoding="utf-8") as f:
            man = json.load(f)
        self.assertEqual(localapps.compare(config.find(self.data, "yeephub"), man), [])

    def test_example_has_accepts(self):
        self.assertEqual(localapps.example(self.mt).get("accepts"), self.mt.get("accepts"))

    def test_compare(self):
        man = localapps.example(self.mt)
        man["actions"] = [{"label": "GitHub", "url": "https://github.com/x/y"}]   # apps.json 沒有的欄位不比
        self.assertEqual(localapps.compare(self.mt, man), [])
        man2 = dict(man, name="Magic Tool 2", launch=man["launch"][0])
        diffs = localapps.compare(self.mt, man2)
        self.assertEqual([k for k, _a, _b in diffs], ["name", "launch"])
        self.assertIn("name：apps.json", localapps.compare_text(diffs))
        if man.get("accepts"):
            self.assertEqual(localapps.compare(self.mt, dict(man, accepts=list(reversed(man["accepts"])) + [])), [])
        self.assertEqual(localapps.compare(self.mt, dict(man, id="other"))[0][0], "id")

    def test_check_github_fake(self):
        apps = [self.mt, config.find(self.data, "tallomi")]
        good = {self.mt["repo"]: localapps.example(self.mt)}

        def fetch(repo):
            return good.get(repo)               # tallomi：沒有 → None（私人 repo），不算錯
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(MY.check_github(apps, fetch))
        self.assertIn("不比", out.getvalue())
        bad = {self.mt["repo"]: dict(localapps.example(self.mt), color="#000000")}
        with redirect_stdout(io.StringIO()):
            self.assertFalse(MY.check_github(apps, lambda r: bad.get(r)))

        def offline(repo):
            raise OSError("沒有網路")
        with redirect_stdout(io.StringIO()):
            self.assertTrue(MY.check_github(apps, offline))            # 連不上只提醒

    def test_health_diff_owner_only(self):
        hub, d = demo.make(owner_mode=True)
        try:
            app = next(a for a in hub.apps(include_hub=False) if not a.get("local"))
            folder = tempfile.mkdtemp(prefix="yh_v026_")
            try:
                self.assertEqual(hub.yeep_json_diff(app, folder), "")              # 沒有 yeep.json
                with open(os.path.join(folder, "yeep.json"), "w", encoding="utf-8") as f:
                    json.dump(dict(localapps.example(app), name="別的名字"), f, ensure_ascii=False)
                self.assertIn("name", hub.yeep_json_diff(app, folder))
                with open(os.path.join(folder, "yeep.json"), "w", encoding="utf-8") as f:
                    json.dump(dict(localapps.example(app), id="someone-else"), f)
                self.assertEqual(hub.yeep_json_diff(app, folder), "")              # 不是同一個軟體：不管
            finally:
                shutil.rmtree(folder, ignore_errors=True)
        finally:
            demo.cleanup(d)


class RepoTidyTest(unittest.TestCase):
    def test_no_stray_shots_folder(self):
        self.assertFalse(os.path.isdir(os.path.join(ROOT, "--shots")))


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class WindowV0260Test(unittest.TestCase):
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

    def test_toggle_present(self):
        w = self.win
        self.assertIsNotNone(w.recv_btn)
        w.toggle_present()
        self.gui._pump(self.root, 4)
        self.assertTrue(self.hub.present)
        self.assertIsNone(w.recv_btn)
        self.assertEqual(w.badge.cget("text"), "展示模式 ✕")
        for card in w.cards.values():
            self.assertIsNone(card.receive_btn)
        texts = [x[0] for x in w.settings_items() if x and x[0] != "sub"]
        self.assertTrue(any("展示模式" in t for t in texts))
        w.toggle_present()
        self.gui._pump(self.root, 4)
        self.assertFalse(self.hub.present)
        self.assertEqual(w.badge.cget("text"), "擁有者模式")

    def test_lazy_shots(self):
        img = self.win.img
        self.assertEqual(img.blank(480, 300).width(), 480)
        self.assertIs(img.blank(480, 300), img.blank(480, 300))
        shot = next((c.shot_path for c in self.win.cards.values() if c.shot_path), None)
        if shot:
            self.assertEqual(img.best_size(shot, 500, 400), (480, 300))
            self.assertIsNone(img.best_size(shot, 300, 200))
        self.gui._pump(self.root, 6)
        self.win._lazy_shots()
        for card in self.win.cards.values():
            if getattr(card, "_shot_waiting", False):
                self.assertFalse(self.win.shot_in_view(card))      # 還在等的一定在畫面外
        self.win.scroll.canvas.yview_moveto(1.0)
        self.gui._pump(self.root, 6)
        self.win._lazy_shots()
        self.gui._pump(self.root, 2)
        for card in self.win.cards.values():
            if getattr(card, "_shot_waiting", False):
                self.assertFalse(self.win.shot_in_view(card))
