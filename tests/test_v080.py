"""v0.8.0：每週回顧、卡片拖曳換位置（自訂順序）、外掛「我的資料夾」帶樣品編號、迷你列左右／高度／記住位置、
體檢查 Python 和捷徑、網站的「接上 Yeep Hub」頁（tests/site.test.js）。"""
import os
import struct
import time
import unittest
from unittest import mock

from tests.helpers import tempdir, write
from yeephub import demo, plugins, shortcuts, status

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


def make_lnk(target, unicode_path=False, workdir=None):
    """做一個最小的 .lnk（只有 LinkInfo 的本機路徑，或只有工作資料夾）：測試 shortcuts.target_of 用。"""
    flags = 0x80
    body = b""
    if workdir is None:
        flags |= 0x2
        vol = struct.pack("<IIII", 17, 3, 0, 16) + b"\x00"
        hsize = 0x24 if unicode_path else 0x1C
        base_off = hsize + len(vol)
        ansi = (target.encode("latin-1", "replace") if not unicode_path else b"") + b"\x00"
        suffix_off = base_off + len(ansi)
        uoff = suffix_off + 1
        head = struct.pack("<7I", 0, hsize, 1, hsize, base_off, 0, suffix_off)
        if unicode_path:
            head += struct.pack("<II", uoff, 0)
        li = head + vol + ansi + b"\x00" + (target.encode("utf-16-le") + b"\x00\x00" if unicode_path else b"")
        li = struct.pack("<I", len(li)) + li[4:]
        body += li
    else:
        flags |= 0x10
        s = workdir.encode("utf-16-le")
        body += struct.pack("<H", len(workdir)) + s
    header = struct.pack("<I", 0x4C) + bytes.fromhex("0114020000000000C000000000000046") + struct.pack("<I", flags)
    header += b"\x00" * (0x4C - len(header))
    return header + body + b"\x00\x00\x00\x00"


class ShortcutTargetTest(unittest.TestCase):
    def test_read_targets(self):
        self.assertEqual(shortcuts.target_of(make_lnk("C:\\Old\\MagicTool\\run.bat")), "C:\\Old\\MagicTool\\run.bat")
        self.assertEqual(shortcuts.target_of(make_lnk("D:\\量測\\run.bat", unicode_path=True)), "D:\\量測\\run.bat")
        self.assertEqual(shortcuts.target_of(make_lnk("", workdir="D:\\Tool")), "D:\\Tool")
        self.assertIsNone(shortcuts.target_of(b"nope"))
        self.assertIsNone(shortcuts.target_of(make_lnk("C:\\x")[:0x50]))


class HubV080Test(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, self.d)

    def test_weekly(self):
        hub = self.hub
        now = time.mktime((2026, 12, 16, 12, 0, 0, 0, 0, -1))          # 星期三
        start = hub.week_start(now)
        self.assertEqual(time.localtime(start).tm_wday, 0)
        self.assertEqual(time.localtime(start).tm_hour, 0)
        hub.store.section("events")["items"] = []
        for t, k, a, text in [(start + 10, "open", "magictool", "打開"), (start + 20, "open", "magictool", "打開"),
                              (start + 30, "open", "tallomi", "打開"), (start + 40, "update", "magpie", "更新到 v1"),
                              (start + 50, "receive", "magictool", "收更新 v1：已發佈"),
                              (start - 100, "open", "inspectr", "上週")]:
            hub.log_event(k, a, text, now=t, save=False)
        w = hub.weekly(now)
        self.assertEqual(w["opens"], {"magictool": 2, "tallomi": 1})
        self.assertEqual(w["top"], ("magictool", 2))
        self.assertEqual((w["updates"], w["receives"], w["published"]), (1, 1, 1))
        self.assertIn("最常用 Magic Tool（2 次）", hub.weekly_text(now))
        self.assertEqual(hub.weekly(now, weeks_ago=1)["opens"], {"inspectr": 1})
        self.assertEqual(hub.weekly_text(now - 30 * 86400), "")

    def test_custom_order(self):
        hub = self.hub
        ids = [a["id"] for a in hub.apps()]
        order = hub.move_card(ids[-1], ids[0])
        self.assertEqual(order[0], ids[-1])
        self.assertEqual(hub.ui_get("sort"), "custom")
        order = hub.move_card(ids[-1], None)
        self.assertEqual(order[-1], ids[-1])
        self.assertEqual(hub.move_card("magictool", "magictool"), order)

    def test_placeholders_and_context(self):
        hub = self.hub
        status.write("magictool", [("樣品", "18 片")], base=os.path.join(self.d, "status"), context={"sample": "P038"})
        app = hub.app("magictool")
        self.assertEqual(hub.action_context(app)["sample"], "P038")
        a = {"label": "量測（{sample}）", "open": "D:\\Data\\{sample}"}
        self.assertEqual(plugins.placeholders(a), ["sample"])
        filled, miss = plugins.fill(a, hub.action_context(app))
        self.assertEqual((filled["open"], miss), ("D:\\Data\\P038", []))
        with self.assertRaises(plugins.PluginError):
            plugins.fill(a, {"sample": "..\\..\\Windows"})
        hub.remember_context({"sample": "P099"})
        self.assertEqual(hub.action_context(hub.app("inspectr"))["sample"], "P099")      # 沒有 context 的用上次填的
        self.assertEqual(hub.action_context(app)["sample"], "P038")                     # 軟體自己的優先

    def test_health_python_and_shortcuts(self):
        hub = self.hub
        app = hub.app("magictool")
        folder = hub.folder(app)
        bat = os.path.join(folder, app["install"]["launch"][0])
        write(bat, "@echo off\r\npython -m magic\r\n")
        hub.python_finder = lambda: False
        self.assertIn("找不到 Python", hub._python_problem(app, folder, platform="windows"))
        hub.python_finder = lambda: True
        self.assertIsNone(hub._python_problem(app, folder, platform="windows"))
        self.assertIsNone(hub._python_problem(app, folder, platform="linux"))
        with tempdir() as desk:
            with open(os.path.join(desk, "Magic Tool.lnk"), "wb") as f:
                f.write(make_lnk("C:\\Gone\\MagicTool\\run_magic.bat"))
            with open(os.path.join(desk, "Magpie.lnk"), "wb") as f:
                f.write(make_lnk(os.path.join(hub.folder(hub.app("magpie")), "Magpie.bat")))
            hub.shortcut_places = [("桌面", desk)]
            issues = [i for i in hub.health() if "捷徑" in i["text"]]
            self.assertEqual([i["app"] for i in issues], ["magictool"])
            self.assertIn("C:\\Gone", issues[0]["text"])


@unittest.skipUnless(HAVE_TK, "沒有螢幕可以開視窗")
class WindowV080Test(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.d)

    def test_drag_and_nudge(self):
        win = self.win
        a, b = win.cards["inspectr"], win.cards["magictool"]
        ev = lambda w: type("E", (), {"x_root": w.winfo_rootx() + 20, "y_root": w.winfo_rooty() + 20})()
        with mock.patch.object(win, "card_at", return_value=b):
            win.drag_start(a, ev(a))
            win.drag_move(type("E", (), {"x_root": ev(a).x_root + 200, "y_root": ev(a).y_root + 50})())
            self.assertTrue(win.drag_end(ev(b)))
        order = self.hub.custom_order()
        self.assertLess(order.index("inspectr"), order.index("magictool"))
        self.assertEqual(win.sort, "custom")
        seq = [x["id"] for _g, _l, apps in win.groups()[0] for x in apps]
        self.assertLess(seq.index("inspectr"), seq.index("magictool"))
        # 沒拖動（只是點一下名字）不算
        win.drag_start(a, ev(a))
        self.assertFalse(win.drag_end(ev(a)))
        # 鍵盤：往後一格
        before = [x["id"] for _g, _l, apps in win.groups()[0] for x in apps]
        win.nudge_card(before[0], 1)
        after = [x["id"] for _g, _l, apps in win.groups()[0] for x in apps]
        self.assertEqual(after[1], before[0])
        texts = [x for x, _n in win.SORTS]
        self.assertEqual(texts, ["used", "name", "custom"])

    def test_placeholder_button(self):
        win = self.win
        pdir = plugins.folder(self.hub.data_dir)
        data = os.path.join(self.d, "Data")
        os.makedirs(os.path.join(data, "P038"))
        import json
        write(os.path.join(pdir, "mine.json"), json.dumps(
            {"yeep_plugin": 1, "name": "我的資料夾", "for": ["magictool"],
             "actions": [{"label": "量測資料夾（{sample}）", "open": data + os.sep + "{sample}"}]}, ensure_ascii=False))
        self.hub.reload_plugins()
        win.refresh_cards()
        card = win.cards["magictool"]
        texts = [b.cget("text") for b in card.actions.items]
        self.assertIn("▤ 量測資料夾（樣品編號）", texts)            # 還不知道樣品：顯示「樣品編號」
        act = self.hub.actions(card.app)[0]
        opened = []
        with mock.patch.object(self.gui, "open_path", side_effect=opened.append):
            self.assertTrue(win.run_action(card, act, ask=lambda *a, **k: "P038"))
            self.assertFalse(win.run_action(card, act, ask=lambda *a, **k: None) and False)
        self.assertEqual(opened[0], os.path.join(data, "P038"))
        self.assertEqual(self.hub.action_context(card.app)["sample"], "P038")      # 記住了
        status.write("magictool", [("樣品", "1")], base=os.path.join(self.d, "status"), context={"sample": "P038"})
        os.utime(os.path.join(self.d, "status", "magictool.json"), (time.time() + 5, time.time() + 5))
        win.refresh_data()
        texts = [b.cget("text") for b in win.cards["magictool"].actions.items]
        self.assertIn("▤ 量測資料夾（P038）", texts)

    def test_minibar_side_and_memory(self):
        win = self.win
        win.pin("magictool")
        mb = win.open_minibar()
        self.gui._pump(self.root, 3)
        mb.set_side("left")
        w, h, x, y = mb.geometry()
        self.assertEqual(x, 0)
        ev = type("E", (), {"y_root": 100})()
        mb.drag_start(ev, "size")
        mb.drag_move(type("E", (), {"y_root": 160})())
        mb.drag_end()
        self.assertEqual(self.hub.ui_get("minibar")["h"], h + 60)
        mb.drag_start(ev, "move")
        mb.drag_move(type("E", (), {"y_root": 90})())
        mb.drag_end()
        saved = self.hub.ui_get("minibar")
        self.assertEqual((saved["side"], saved["y"]), ("left", y - 10))
        win.close_minibar()
        mb2 = win.open_minibar()                 # 下次打開還在原處
        self.gui._pump(self.root, 2)
        self.assertEqual(mb2.geometry()[3], saved["y"])
        self.assertEqual(mb2.side, "left")
        mb2.reset()
        self.assertNotIn("y", self.hub.ui_get("minibar"))
        win.close_minibar()

    def test_weekly_hello_once_a_week(self):
        win = self.win
        now = time.time()
        self.hub.log_event("open", "magictool", "打開", now=self.hub.week_start(now) - 3600)
        self.assertIn("Magic Tool", win.weekly_hello(now))
        self.assertIsNone(win.weekly_hello(now))                   # 同一週不再說
        dlg = win.open_activity()
        self.assertTrue(dlg.week_lbl.cget("text"))
        dlg.close()


if __name__ == "__main__":
    unittest.main()
