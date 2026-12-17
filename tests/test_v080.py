"""v0.8.0：每週回顧、卡片拖曳換位置（自訂順序）、外掛「我的資料夾」帶樣品編號、迷你列左右／高度／記住位置、
體檢查 Python 和捷徑、網站的「接上 Yeep Hub」頁（tests/site.test.js）。"""
import os
import struct
import time
import unittest
from unittest import mock

from tests.helpers import isolate_marks, tempdir, write
from yeephub import demo, owner, plugins, shortcuts, status
from yeephub.yeep_core import receivemark as RM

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

    def test_context_history(self):
        hub = self.hub
        self.assertEqual(hub.context_history("sample"), [])
        for v in ("P030", "P031", "P032", "P031", "P033", "P034", "P035"):
            hub.remember_context({"sample": v})
        self.assertEqual(hub.context_history("sample"), ["P035", "P034", "P033", "P031", "P032"])   # 新的在前、不重複、最多 5 個
        self.assertEqual(hub.live_context(hub.app("inspectr")), {})
        hub.remember_context({"sample": ""})                                                       # 空的不記
        self.assertEqual(hub.context_history("sample")[0], "P035")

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


class ReceiveHealthTest(unittest.TestCase):
    """v0.9.0：體檢也說每個待收的版本收不收得了（和收更新按鈕、tools/check_receive.py 同一套判斷；不連網）。"""

    def test_owner_sees_which_cannot_be_received(self):
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        items = [i for i in hub.health() if "收不了" in i["text"]]
        bad = {i["app"] for i in items}
        for app in hub.apps(include_hub=True):
            pend, _ = hub.store.get_cache(app["id"], "pending")
            if pend and app["id"] in hub.owners:
                from yeephub import owner
                self.assertEqual(app["id"] in bad, not owner.can_receive(pend)[0], app["id"])
        self.assertTrue(bad)                                   # 示範資料裡有雲端沒過的
        self.assertTrue(all(i["fix"] == "card" for i in items))

    def test_folder_that_is_not_a_clone_is_reported(self):
        """收更新按鈕檢查（v0.9.1）：開發資料夾在、但不是 git 副本 → 卡片上沒有收更新，體檢要說；Tallomi 本來就不是 git 副本，不算。"""
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        orig = hub.exists

        def exists(p):
            q = str(p).replace("\\", "/")
            if q.endswith("MagicTool/.git") or q.endswith("pennyworth/.git"):
                return False
            return orig(p)
        hub.exists = exists
        hub.owners = {a["id"]: owner.detect(a, exists) for a in hub.apps(include_hub=True)}
        items = [i for i in hub.health() if "沒有 .git" in i["text"]]
        self.assertEqual([i["app"] for i in items], ["magictool"])
        self.assertIn("GitHub Desktop", items[0]["text"])
        self.assertTrue(hub.owners.get("tallomi"))                         # Tallomi 照樣認得

    def test_ok_line_for_receive_buttons(self):
        """v0.9.1：體檢有一行「收更新按鈕：N 個軟體都有 ✓」；少了的寫名字；不是擁有者沒有這行；不算進要注意的地方。"""
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        hub.exists = lambda p: True
        hub.owners = {a["id"]: owner.detect(a, hub.exists) for a in hub.apps(include_hub=True)}
        ok = hub.health_ok()
        self.assertEqual(len(ok), 1)
        self.assertTrue(ok[0]["all"])
        self.assertIn("7 個軟體都有 ✓", ok[0]["text"])
        hub.owners["magpie"] = None
        ok = hub.health_ok()[0]
        self.assertFalse(ok["all"])
        self.assertIn("6 個有；Magpie 沒有", ok["text"])
        self.assertFalse([i for i in hub.health() if "收更新按鈕" in i["text"]])
        mate, d2 = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d2)
        self.assertEqual(mate.health_ok(), [])

    def test_demo_never_touches_real_dev_folders(self):
        """2026-12-14：使用者電腦上收 v0.9.1 時，示範資料指著真的 D:\\YeepHub（正在收）→ 測試以為另一邊在收。demo 一律不碰收更新紀錄。"""
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        self.assertFalse(hub.marks)
        seen = []
        with mock.patch.object(RM, "read", side_effect=lambda f: seen.append(f)), \
                mock.patch.object(RM, "busy", side_effect=lambda f, **k: seen.append(f)), \
                mock.patch.object(RM, "mark_hub", side_effect=lambda f: seen.append(f)):
            for app in hub.apps(include_hub=True):
                hub.view(app)
            hub.receive_news()
            hub.receive_marks_changed()
            hub.receiving_now()
            aid = next(a for a, i in hub.owners.items() if i)
            hub.receive(aid, popen=lambda *a, **k: type("P", (), {"wait": lambda self: 0})())
        self.assertEqual(seen, [])

    def test_receive_check_github_and_this_computer(self):
        """v0.9.1：收更新前檢查——GitHub 說可以收、這台電腦卡片上卻沒有收更新 → 不能收（2026-12-14 Tallomi 就是這樣）。"""
        from yeephub import receivecheck
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        hub.exists = lambda p: True
        with mock.patch.object(receivecheck, "check", return_value=("ready", "v9.9.9：雲端測試 全部通過")):
            rows = {r["id"]: r for r in hub.receive_check(online=True)}
            self.assertEqual(rows["magictool"]["state"], "ready")
            hub.exists = lambda p: not str(p).replace("\\", "/").endswith("pennyworth")   # Tallomi 的資料夾不在
            rows = {r["id"]: r for r in hub.receive_check(online=True)}
            self.assertEqual(rows["tallomi"]["state"], "bad")
            self.assertIn("但是這台電腦", rows["tallomi"]["text"])
        rows = {r["id"]: r for r in hub.receive_check(online=False)}             # 沒網路：只看這台電腦
        self.assertEqual(rows["magictool"]["state"], "offline")
        self.assertEqual(rows["tallomi"]["state"], "bad")

    def test_not_owner_sees_nothing(self):
        hub, d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d)
        self.assertFalse([i for i in hub.health() if "收不了" in i["text"] or "收更新" in i["text"]])


class ReceiveBothSidesTest(unittest.TestCase):
    """v0.9.0：資料夾雙擊的收更新和 Yeep Hub 的收更新互相提醒（yeep-core receivemark，開發資料夾的 .git/yeep-receive.json）。"""

    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, self.d)
        self.aid = next(a for a, info in self.hub.owners.items() if info
                        and owner.can_receive(self.hub.store.get_cache(a, "pending")[0])[0])
        self.clone = os.path.join(self.d, "clone")                            # 示範的 D:\ 路徑：換成暫存的資料夾
        os.makedirs(os.path.join(self.clone, ".git"))
        self.hub.owners[self.aid] = dict(self.hub.owners[self.aid], clone=self.clone)
        isolate_marks(self.hub, self.d, keep=self.aid)                        # 其他軟體的 D:\… 換成不存在的暫存資料夾（v0.23.1）
        self.hub.marks = True                                                 # demo 預設不碰收更新紀錄；這裡用的是暫存的資料夾

    def test_busy_on_the_other_side_blocks_receive(self):
        import subprocess
        import sys
        from yeephub.hub import HubError
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(lambda: (other.kill(), other.wait()))
        RM.start(self.clone, "9.9.9", by="folder", pid=other.pid)
        v = self.hub.view(self.hub.app(self.aid))
        self.assertFalse(v["can_receive"])
        self.assertIn("資料夾的收更新正在收 v9.9.9", v["receive_note"])
        ran = []
        with self.assertRaises(HubError) as cm:
            self.hub.receive(self.aid, popen=lambda *a, **k: ran.append(a))
        self.assertIn("不要同時收", str(cm.exception))
        self.assertEqual(ran, [])

    def test_folder_receive_is_announced_once(self):
        RM.start(self.clone, "1.2.3", by="folder", pid=os.getpid())
        RM.finish(self.clone, "published", "1.2.3")
        v = self.hub.view(self.hub.app(self.aid))
        self.assertIn("從資料夾的收更新收了 v1.2.3（已發佈）", v["receive_last"])
        news = self.hub.receive_news()
        self.assertEqual([a for a, _t in news], [self.aid])
        self.assertIn("已發佈", news[0][1])
        self.assertEqual(self.hub.receive_news(), [])                         # 只說一次
        self.assertTrue(any("v1.2.3" in e["text"] for e in self.hub.events(self.aid)))

    def test_hub_own_receive_is_not_announced(self):
        def popen(cmd, cwd=None, env=None, **kw):
            self.assertEqual(env["YEEP_RECEIVE_BY"], "yeephub")              # 讓收更新知道是 Yeep Hub 叫的
            RM.start(cwd, "2.0.0", by=RM.by_now(env), pid=os.getpid())
            RM.finish(cwd, "not_published", "2.0.0")

            class P:
                def wait(self): return 1
            return P()
        self.hub.receive(self.aid, popen=popen)
        self.assertEqual(RM.read(self.clone)["by"], "yeephub")
        self.assertEqual(self.hub.receive_news(), [])

    def test_old_record_not_announced(self):
        RM.start(self.clone, "1.0.0", by="folder", pid=os.getpid(), now=1000)
        RM.finish(self.clone, "published", "1.0.0", now=1000)
        self.assertEqual(self.hub.receive_news(), [])


class MacBundleTest(unittest.TestCase):
    """Mac 的 .app 裡的 yeep.json（Contents/Resources/yeep.json，v0.8.0）。"""

    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, self.d)
        self.apps_dir = os.path.join(self.d, "Applications")

    def bundle(self, name, aid, version="1.2.3"):
        app = os.path.join(self.apps_dir, name + ".app")
        res = os.path.join(app, "Contents", "Resources")
        write(os.path.join(res, "tool.py"), f'VERSION = "{version}"\n')
        write(os.path.join(app, "Contents", "MacOS", "Tool"), "#!/bin/sh\n")
        import json
        write(os.path.join(res, "yeep.json"), json.dumps(
            {"yeep": 1, "id": aid, "name": name, "launch": ["Contents/MacOS/Tool"],
             "version": {"file": "Contents/Resources/tool.py", "regex": r'^VERSION = "([0-9.]+)"'}}))
        return app

    def test_read_bundle(self):
        from yeephub import localapps
        app = self.bundle("My Tool", "my-mac-tool")
        man = localapps.read(app)
        self.assertEqual(man["_bundle"], "My Tool.app")
        self.assertEqual(localapps.install_folder(app, man), self.apps_dir)
        a = localapps.to_app(man, app)
        self.assertEqual(a["install"]["launch"], ["My Tool.app"])              # 用 .app 本身打開
        self.assertEqual(a["install"]["version_probe"][0]["file"], "My Tool.app/Contents/Resources/tool.py")
        self.assertEqual(a["local_folder"], os.path.abspath(self.apps_dir))
        self.assertIsNone(localapps.read(self.apps_dir))                       # .app 所在的資料夾本身沒有
        self.assertEqual(localapps.candidates([self.apps_dir]), [app])

    def test_known_app_in_bundle(self):
        app = self.bundle("Notebook Launcher", "notebook")
        kind, aid = self.hub.add_folder(app)
        self.assertEqual((kind, aid), ("known", "notebook"))
        self.assertEqual(self.hub.folder(self.hub.app("notebook")), os.path.abspath(self.apps_dir))
        n = len(self.hub.events())
        self.assertEqual(self.hub.discover(roots=[self.apps_dir]), [])             # 已經是它：不再加、不再記
        self.assertEqual(len(self.hub.events()), n)

    def test_local_bundle_gets_card(self):
        app = self.bundle("Lab Clock", "lab-clock", "2.0.1")
        self.assertEqual(self.hub.discover(roots=[self.apps_dir]), ["lab-clock"])
        a = self.hub.app("lab-clock")
        self.assertEqual(self.hub.installed_version(a), "2.0.1")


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

    def test_placeholder_asks_with_recent_choices(self):
        win = self.win
        card = win.cards["inspectr"]
        data = os.path.join(self.d, "Data2")
        for v in ("P001", "P002"):
            os.makedirs(os.path.join(data, v))
        act = {"label": "量測（{sample}）", "open": data + os.sep + "{sample}"}
        seen = []

        def ask(_w, _title, _desc, value="", max_len=80, choices=None):
            seen.append((value, list(choices or [])))
            return seen and ("P001" if len(seen) == 1 else "P002")
        with mock.patch.object(self.gui, "open_path"):
            win.run_action(card, act, ask=ask)
            win.run_action(card, act, ask=ask)        # 記住的值不會直接用：還是問，下拉有最近的
        self.assertEqual(seen[0], ("", []))
        self.assertEqual(seen[1], ("P001", ["P001"]))
        self.assertEqual(self.hub.context_history("sample"), ["P002", "P001"])

    def test_ask_text_dropdown(self):
        got = []

        def pick(top, entry, ok):
            got.append(entry.winfo_class())
            got.append(tuple(entry.cget("values")))
            entry.set("P099")
            ok()
        v = self.gui.ask_text(self.win, "樣品編號？", "說明", "P001", choices=["P001", "P002"], on_open=pick)
        self.assertEqual(v, "P099")
        self.assertEqual(got[0], "TCombobox")
        self.assertEqual(got[1], ("P001", "P002"))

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

    def test_screenshot_picks_native_size(self):
        d = os.path.join(self.d, "shots")
        os.makedirs(d)
        base = os.path.join(d, "x.png")
        for w, name in ((640, "x.png"), (480, "x-w480.png"), (960, "x-w960.png")):
            tk.PhotoImage(master=self.root, width=w, height=w * 400 // 640).write(os.path.join(d, name), format="png")
        img = self.gui.Images()
        self.assertEqual([w for w, _p in img.variants(base)], [480, 640, 960])
        self.assertEqual(img.best(base, 1000, 630).width(), 960)          # 放得下最大的、原尺寸
        self.assertEqual(img.best(base, 700, 440).width(), 640)
        self.assertEqual(img.best(base, 500, 315).width(), 480)
        self.assertLessEqual(img.best(base, 300, 190).width(), 300)        # 全部太大：退回縮小（tk 的整數倍）
        self.assertEqual(img.variants(None), [])

    def test_moved_to_other_monitor(self):
        win = self.win
        self.root.tk.call("tk", "scaling", 96 / 72)
        self.gui._pump(self.root, 3)
        real = win.dpi_finder(self.root)                                  # Windows 會查到真的（雲端 96），其他系統 None
        self.assertTrue(real is None or 72 <= real <= 480, real)
        win.dpi_finder = lambda root: None
        self.assertFalse(win.check_dpi())                                  # 查不到就不動
        before = win.f.body.metrics("linespace")
        self.assertTrue(win.check_dpi(dpi=144))                            # 拖到 150% 的螢幕
        self.gui._pump(self.root, 4)
        self.assertAlmostEqual(win.ui_scale(), 1.5, places=2)
        self.assertGreaterEqual(win.f.body.metrics("linespace"), before)  # 字用新的縮放重算（沒有向量字型的環境量不出差別）
        self.assertAlmostEqual(float(self.root.tk.call("tk", "scaling")), 2.0, places=2)
        self.assertFalse(win.check_dpi(dpi=144))                           # 同一個螢幕不再重排
        self.assertIn("magictool", win.cards)                              # 重排完卡片都還在
        win.dpi_finder = lambda root: 96
        win._on_root_conf(type("E", (), {"widget": self.root, "width": 1100})())
        self.assertIsNotNone(win._dpi_job)                                 # 移動後排一次查（不是每次 Configure 都查）
        self.gui._pump(self.root, 2)
        time.sleep(0.45)
        self.gui._pump(self.root, 3)
        self.assertIsNone(win._dpi_job)
        self.assertAlmostEqual(win.ui_scale(), 1.0, places=2)              # 拖回 100%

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


@unittest.skipUnless(HAVE_TK, "沒有螢幕可以開視窗")
class ReceiveChainTest(unittest.TestCase):
    """一個一個收（v0.8.0）：照順序、每個都先確認、沒發佈就停、不是擁有者沒有。"""

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.hub.online = lambda probe=None: True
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

    def test_one_by_one(self):
        win = self.win
        cards = win.receive_cards()
        self.assertGreaterEqual(len(cards), 2)
        self.assertIn("個新版沒收", win.receive_text())
        ready = [c.app["id"] for c in cards if c.v.get("can_receive")]
        self.assertTrue(ready)
        got = []

        def receive(aid, popen=None, **kw):
            got.append(aid)
            # 收完：那個軟體的 pending 變成已發佈（這張卡片不再等你收）
            self.hub.store.put_cache(aid, "pending", None)
            return True, 1.0
        self.hub.receive = receive
        asked = []
        with mock.patch.object(self.gui.messagebox, "askokcancel",
                               side_effect=lambda *a, **k: asked.append(a[1]) or len(asked) <= 1):
            first = win.receive_next()
            self._wait(2.0)
        self.assertEqual(first.app["id"], ready[0])
        self.assertEqual(got, [ready[0]])                     # 第二個問了、你按取消 → 不收
        self.assertGreaterEqual(len(asked), 2 if len(ready) > 1 else 1)
        self.assertTrue(all("收 " in q for q in asked))         # 每個都先確認

    def test_failed_publish_stops_chain(self):
        win = self.win
        self.hub.receive = lambda aid, popen=None, **kw: (False, 1.0)
        with mock.patch.object(self.gui.messagebox, "askokcancel", return_value=True) as ok:
            win.receive_next()
            self._wait(1.5)
        self.assertEqual(ok.call_count, 1)
        self.assertFalse(win._receive_chain)
        self.assertIsNone(win._job_chain)

    def test_not_owner_has_nothing(self):
        from yeephub.hub import Hub
        with mock.patch.object(Hub, "owner_mode", new_callable=mock.PropertyMock, return_value=False):
            self.assertEqual(self.win.receive_cards(), [])
            self.assertEqual(self.win.receive_text(), "")
            with mock.patch.object(self.gui.messagebox, "askokcancel") as ok:
                self.assertIsNone(self.win.receive_next())
            ok.assert_not_called()

    def test_activity_dialog_button(self):
        dlg = self.win.open_activity()
        self.assertIsNotNone(dlg.receive_lbl)
        self.assertIn("個新版沒收", dlg.receive_lbl.cget("text"))
        dlg.close()

    # ---- v0.9.0：開始前勾一次，之後不再一個一個問 ----
    def test_batch_dialog_lists_and_estimates(self):
        win = self.win
        dlg = win.open_receive_batch()
        self.assertIs(win.open_receive_batch(), dlg)                     # 開著就不再開第二個
        cards = win.receive_cards()
        self.assertEqual(set(dlg.vars), {c.app["id"] for c in cards})
        for c in cards:
            self.assertEqual(dlg.vars[c.app["id"]].get(), bool(c.v.get("can_receive")))   # 收得了的預設勾好
        self.assertEqual(set(dlg.chosen()), {c.app["id"] for c in cards if c.v.get("can_receive")})
        self.assertIn("選了", dlg.total.cget("text"))
        for var in dlg.vars.values():
            var.set(False)
        dlg.update_total()
        self.assertIn("disabled", dlg.start_btn.state())                # 沒勾就不能按開始
        dlg.close()
        self.assertIsNone(win.receive_dlg)

    def test_batch_receives_in_order_without_asking_each(self):
        win = self.win
        got = []

        def receive(aid, popen=None, auto_close=False, **kw):
            got.append((aid, auto_close))
            self.hub.store.put_cache(aid, "pending", None)
            return True, 1.0
        self.hub.receive = receive
        dlg = win.open_receive_batch()
        want = dlg.chosen()
        self.assertGreaterEqual(len(want), 1)
        with mock.patch.object(self.gui.messagebox, "askokcancel") as ask:
            self.assertTrue(dlg.start(probe=lambda: True))
            self._wait(1.5 + len(want) * 1.2)
        ask.assert_not_called()                                         # 開始前勾的那一次就是確認
        self.assertEqual([a for a, _ in got], want)                     # 照畫面上的順序、一次一個
        self.assertTrue(all(auto for _a, auto in got))                  # 視窗 20 秒自己關，才接得下去
        self.assertFalse(win._receive_chain)
        self.assertIsNone(win._job_chain)

    def test_batch_stops_when_one_is_not_published(self):
        win = self.win
        got = []
        self.hub.receive = lambda aid, popen=None, auto_close=False, **kw: got.append(aid) or (False, 1.0)
        dlg = win.open_receive_batch()
        want = dlg.chosen()
        win.start_batch(want, probe=lambda: True)
        self._wait(1.5)
        self.assertEqual(got, want[:1])                                  # 第一個沒發佈 → 後面的不收
        self.assertEqual(win._batch, [])
        self.assertFalse(win._receive_chain)

    def test_batch_offline_does_nothing(self):
        got = []
        self.hub.receive = lambda aid, popen=None, auto_close=False, **kw: got.append(aid) or (True, 1.0)
        self.hub.online = lambda probe=None: False
        dlg = self.win.open_receive_batch()
        dlg.start(probe=lambda: False)
        self._wait(0.6)
        self.assertEqual(got, [])
        self.assertFalse(self.win._receive_chain)

    def test_card_follows_the_other_side_receiving(self):
        """另一邊（資料夾雙擊）正在收：卡片寫出來、不能按；收完不用等視窗回到前面，10 秒內重畫、說一聲，然後不再看（v0.9.0）。"""
        import subprocess
        import sys
        win, hub = self.win, self.hub
        aid = next(c.app["id"] for c in win.receive_cards() if c.v.get("can_receive"))
        clone = os.path.join(self.d, "clone")
        os.makedirs(os.path.join(clone, ".git"))
        hub.owners[aid] = dict(hub.owners[aid], clone=clone)
        hub.owners = {k: (i if k == aid else None) for k, i in hub.owners.items()}   # 只看暫存的這一個（不碰真的 D:\…）
        hub.marks = True
        win.refresh_data()                                                   # 先記下現在的樣子
        self.assertIsNone(win._mark_job)                                     # 沒人在收：什麼都不排
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(lambda: (other.kill(), other.wait()))
        RM.start(clone, "1.2.3", by="folder", pid=other.pid)
        win.refresh_data()
        card = win.cards[aid]
        self.assertFalse(card.v["can_receive"])
        self.assertIn("資料夾的收更新正在收 v1.2.3", card.v["receive_note"])
        self.assertIsNotNone(win._mark_job)
        self.root.after_cancel(win._mark_job)
        win._mark_job = None
        RM.finish(clone, "published", "1.2.3")
        with mock.patch.object(win, "show_flash") as flash, mock.patch.object(win, "run_bg") as bg:
            win._mark_tick()
        self.assertIn("已發佈", flash.call_args[0][0])
        bg.assert_called_once()                                              # 背景重新查那個軟體
        self.assertIn("從資料夾的收更新收了 v1.2.3", win.cards[aid].v.get("receive_last", ""))
        self.assertIsNone(win._mark_job)                                     # 收完了：不再看

    def test_hub_receive_leaves_one_time_mark_for_mac(self):
        from yeephub import owner as OW
        clone = os.path.join(self.d, "mac")
        os.makedirs(os.path.join(clone, ".git"))
        seen = []

        def popen(cmd, cwd=None, env=None, **kw):
            seen.append(RM.by_now({}, folder=cwd))                           # Terminal 傳不了環境變數也認得

            class P:
                def wait(self): return 0
            return P()
        OW.run_receive({"clone": clone, "receive": os.path.join(clone, "收更新.command")}, popen=popen, platform="darwin")
        self.assertEqual(seen, ["yeephub"])
        self.assertEqual(RM.by_now({}, folder=clone), "folder")              # 收完就清掉

    def test_tallomi_card_says_files_newer_than_website(self):
        """v0.9.1：Tallomi 卡片寫「這台電腦 v…」；比網站上新時說「還沒發佈」並提醒重開（使用者以為 1.81.24／1.81.23 互相矛盾）。"""
        win, hub = self.win, self.hub
        app = hub.app("tallomi")
        v = hub.view(app)
        v = dict(v, installed="1.81.24", is_installed=True, website_only=True,
                 published=dict(v.get("published") or {}, version="1.81.23", date="2026-12-13"))
        card = win.cards["tallomi"]
        card.refresh(v)
        texts = [w.cget("text") for w in card.chips.items] + [w.cget("text") for w in self.gui._descendants(card.body)
                                                                if isinstance(w, tk.Label)]
        joined = "\n".join(texts)
        self.assertIn("這台電腦 v1.81.24", joined)
        self.assertIn("比網站新・還沒發佈", joined)
        self.assertIn("重開才會換", joined)
        v2 = dict(v, installed="1.81.23")
        card.refresh(v2)
        joined = "\n".join(w.cget("text") for w in card.chips.items)
        self.assertNotIn("還沒發佈", joined)
        self.assertIn("在網站更新", joined)

    def test_health_dialog_shows_ok_line(self):
        dlg = self.win.open_health()
        self.assertTrue(dlg.ok_rows)
        self.assertIn("收更新按鈕", dlg.ok_rows[0].cget("text"))
        dlg.close()

    def test_receive_check_dialog(self):
        win = self.win
        rows = [{"id": "magictool", "name": "Magic Tool", "state": "ready", "text": "v0.64.0：雲端測試 全部通過"},
                {"id": "tallomi", "name": "Tallomi", "state": "bad", "text": "但是這台電腦：找不到收更新"}]
        with mock.patch.object(self.hub, "receive_check", return_value=rows):
            dlg = win.open_receive_check()
            self._wait(1.0)
        self.assertEqual(dlg.rows, rows)
        self.assertIn("1 個可以收、1 個不能收", dlg.sub.cget("text"))
        self.assertNotIn("disabled", dlg.batch_btn.state())
        self.assertTrue(any(i["text"] == "收更新前檢查" for i in win.palette_items()))
        dlg.to_batch()
        self.assertIsNone(win.check_dlg)
        self.assertIsNotNone(win.receive_dlg)
        win.receive_dlg.close()

    def test_card_says_running_copy_is_old(self):
        """v0.9.1：軟體在即時數據寫 running：{version, pid}；pid 還活著、又和硬碟上的不一樣 → 卡片寫「開著的是 v…，關掉再打開」。"""
        import json
        import subprocess
        import sys
        win, hub = self.win, self.hub
        path = os.path.join(self.d, "status", "tallomi.json")
        installed = hub.view(hub.app("tallomi"))["installed"]
        self.assertTrue(installed)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(lambda: (other.kill(), other.wait()))
        data["running"] = {"version": "0.0.1", "pid": other.pid}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.utime(path, (time.time() + 7, time.time() + 7))
        v = hub.view(hub.app("tallomi"))
        self.assertEqual(v["running_old"], "0.0.1")
        win.cards["tallomi"].refresh(v)
        text = " ".join(x.cget("text") for x in self.gui._descendants(win.cards["tallomi"]) if x.winfo_class() == "Label")
        self.assertIn("開著的是 v0.0.1", text)
        self.assertIn("關掉 Tallomi 再打開", text)
        other.kill()
        other.wait()
        self.assertIsNone(hub.view(hub.app("tallomi"))["running_old"])          # 關掉了：不再說
        data["running"] = {"version": installed, "pid": os.getpid()}             # 一樣的版本：不用說
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.utime(path, (time.time() + 9, time.time() + 9))
        self.assertIsNone(hub.view(hub.app("tallomi"))["running_old"])

    def test_batch_not_owner(self):
        from yeephub.hub import Hub
        with mock.patch.object(Hub, "owner_mode", new_callable=mock.PropertyMock, return_value=False):
            self.assertIsNone(self.win.open_receive_batch())
