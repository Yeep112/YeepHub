"""v0.7.0：yeep.json（自己加的軟體、加入既有資料夾、自動找）、外掛（只能宣告）、卡片即時數據、動態、體檢、
整包搬家、迷你列、閒置休眠、「有新版／最近開過」只排一行。"""
import json
import os
import time
import unittest
from unittest import mock

from tests.helpers import tempdir, write
from yeephub import config, demo, localapps, plugins, portable, status

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


def make_tool(base, aid="my-tool", name="我的工具", extra=None):
    folder = os.path.join(base, aid)
    man = {"yeep": 1, "id": aid, "name": name, "launch": ["run.bat"], "tagline": "一句話",
           "version": {"file": "release.json", "json": "version"}, "icon": "icon.gif",
           "actions": [{"label": "說明", "open": "說明.pdf"}, {"label": "網站", "url": "https://example.com"},
                       {"label": "壞的", "url": "http://insecure"}, {"label": "程式", "open": "evil.bat"}]}
    man.update(extra or {})
    write(os.path.join(folder, "yeep.json"), json.dumps(man, ensure_ascii=False))
    write(os.path.join(folder, "run.bat"), "echo\n")
    write(os.path.join(folder, "release.json"), json.dumps({"version": "2.3.4"}))
    write(os.path.join(folder, "說明.pdf"), b"%PDF-1.4")
    write(os.path.join(folder, "evil.bat"), "echo\n")
    demo.demo_gif(os.path.join(folder, "icon.gif"))
    return folder


class ManifestTest(unittest.TestCase):
    def test_validate(self):
        ok = localapps.validate({"yeep": 1, "id": "abc", "name": " A ", "launch": "run.bat", "color": "#112233",
                                 "repo": "a/b", "group": "lab", "icon": "../x.png"})
        self.assertEqual(ok["launch"], ["run.bat"])
        self.assertNotIn("icon", ok)                         # 不能跑出資料夾
        for bad in ({"id": "abc", "name": "x", "launch": ["a"]},             # 少 yeep
                    {"yeep": 1, "id": "A B", "name": "x", "launch": ["a"]},
                    {"yeep": 1, "id": "abc", "name": "", "launch": ["a"]},
                    {"yeep": 1, "id": "abc", "name": "x", "launch": ["../a.bat"]},
                    {"yeep": 1, "id": "abc", "name": "x", "launch": ["C:\\a.bat"]},
                    {"yeep": 9, "id": "abc", "name": "x", "launch": ["a"]},
                    {"yeep": 1, "id": "abc", "name": "x", "launch": ["a"], "version": {"file": "a", "regex": "("}}):
            with self.assertRaises(localapps.ManifestError):
                localapps.validate(bad)

    def test_example_for_every_app(self):
        cfg = config.load()
        for app in cfg["apps"]:
            ex = localapps.example(app)
            self.assertEqual(localapps.validate(ex)["id"], app["id"])
        # repo 自己帶的 yeep.json（給「加入既有資料夾」認得 Yeep Hub）要跟 apps.json 一致
        with open(os.path.join(config.ROOT, "yeep.json"), encoding="utf-8") as f:
            mine = json.load(f)
        self.assertEqual(mine["id"], "yeephub")
        localapps.validate(mine)

    def test_plugin_actions_are_declarative(self):
        acts = plugins.clean_actions([{"label": "a", "url": "https://x.y"}, {"label": "b", "url": "javascript:x"},
                                      {"label": "c", "open": "..\\up.pdf"}, {"label": "", "url": "https://x"},
                                      {"label": "d", "open": "docs/a.pdf"}])
        self.assertEqual([a["label"] for a in acts], ["a", "d"])
        with tempdir() as d:
            write(os.path.join(d, "a.pdf"), "x")
            write(os.path.join(d, "a.exe"), "x")
            write(os.path.join(d, "a.py"), "x")
            self.assertEqual(plugins.resolve_open({"open": "a.pdf"}, d)[0], os.path.join(d, "a.pdf"))
            self.assertIsNone(plugins.resolve_open({"open": "a.exe"}, d)[0])
            self.assertIsNone(plugins.resolve_open({"open": "a.py"}, d)[0])
            self.assertEqual(plugins.resolve_open({"open": d})[0], os.path.normpath(d))
            self.assertIsNone(plugins.resolve_open({"open": "a.pdf"})[0])        # 外掛要寫完整路徑
            self.assertIsNone(plugins.resolve_open({"open": "nope.pdf"}, d)[0])


class LocalAppsTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, self.d)

    def test_add_known_and_local_and_remove(self):
        hub = self.hub
        folder = make_tool(self.d)
        self.assertEqual(hub.add_folder(folder), ("local", "my-tool"))
        app = hub.app("my-tool")
        v = hub.view(app)
        self.assertTrue(v["is_installed"] and v["local"])
        self.assertEqual(v["installed"], "2.3.4")
        self.assertTrue(app["icon_file"].endswith("icon.gif"))
        self.assertEqual([a["label"] for a in hub.actions(app)], ["說明", "網站", "程式"])
        self.assertIn("my-tool", [a["id"] for a in hub.apps()])
        self.assertEqual(hub.refresh(auto=False, only={"my-tool"}), {})     # 自己加的不連網檢查
        # 清單裡有的軟體：yeep.json 的 id 一樣 → 當作它裝在這裡
        mt = make_tool(self.d, aid="magictool", name="Magic Tool")
        self.assertEqual(hub.add_folder(mt), ("known", "magictool"))
        self.assertEqual(hub.folder(hub.app("magictool")), os.path.abspath(mt))
        # 沒有 yeep.json、也認不出來
        with tempdir() as empty:
            with self.assertRaises(Exception):
                hub.add_folder(empty)
        # 拿掉：只拿掉卡片；自動找也不再加回來
        hub.remove_local("my-tool")
        self.assertNotIn("my-tool", [a["id"] for a in hub.apps()])
        self.assertTrue(os.path.isfile(os.path.join(folder, "yeep.json")))
        self.assertEqual(hub.discover(roots=[self.d]), [])
        kinds = [e["kind"] for e in hub.events()]
        self.assertIn("add", kinds)
        self.assertIn("remove", kinds)

    def test_discover_and_broken_manifest(self):
        hub = self.hub
        make_tool(self.d, aid="tool-a", name="A")
        make_tool(self.d, aid="tool-b", name="B")
        self.assertEqual(sorted(hub.discover(roots=[self.d])), ["tool-a", "tool-b"])
        self.assertEqual(hub.discover(roots=[self.d]), [])        # 第二次：已經有了
        # yeep.json 後來被改壞：體檢說
        write(os.path.join(self.d, "tool-a", "yeep.json"), "{bad")
        hub.reload_local()
        self.assertNotIn("tool-a", [a["id"] for a in hub.apps()])
        self.assertTrue(any(i["fix"] == "yeepjson" for i in hub.health()))

    def test_rename_overlay_on_local(self):
        self.hub.add_folder(make_tool(self.d))
        self.hub.rename("my-tool", "改過的名字")
        self.assertEqual(self.hub.app("my-tool")["name"], "改過的名字")


class StatusTest(unittest.TestCase):
    def test_parse_and_limits(self):
        now = time.time()
        d = status.parse({"items": [{"label": "很長很長很長很長很長很長的標籤", "value": "x" * 50, "tone": "warn"},
                                    {"label": "b", "value": {"bad": 1}}, {"label": "c", "value": 3}] +
                         [{"label": str(i), "value": i} for i in range(10)], "line": "y" * 200,
                          "updated": "2026-01-01T00:00:00"}, now=now)
        self.assertEqual(len(d["items"]), 6)
        self.assertEqual(len(d["items"][0][0]), 12)
        self.assertEqual(len(d["items"][0][1]), 24)
        self.assertEqual(d["items"][1], ("c", "3", ""))
        self.assertEqual(len(d["line"]), 80)
        self.assertTrue(d["stale"])
        self.assertIsNone(status.parse({"items": []}))
        self.assertIsNone(status.parse([1, 2]))
        run = status.parse({"running": {"version": "1.81.23", "pid": 1234}})          # v0.9.1：只有正在跑的版本也算
        self.assertEqual(run["running"], {"version": "1.81.23", "pid": 1234})
        for bad in ({"version": "1", "pid": True}, {"version": "1", "pid": 0}, {"version": 1, "pid": 5}, "x"):
            self.assertIsNone(status.parse({"running": bad}))

    def test_reader_cache_and_changed(self):
        with tempdir() as d:
            r = status.Reader(d)
            app = {"id": "x"}
            self.assertIsNone(r.read(app))
            status.write("x", [("a", "1")], base=d)
            self.assertTrue(r.changed(app))
            self.assertEqual(r.read(app)["items"], [("a", "1", "")])
            self.assertFalse(r.changed(app))
            time.sleep(0.02)
            status.write("x", [("a", "22", "good")], "說明", base=d)
            os.utime(os.path.join(d, "x.json"), (time.time() + 5, time.time() + 5))
            self.assertTrue(r.changed(app))
            self.assertEqual(r.read(app)["items"], [("a", "22", "good")])
            write(os.path.join(d, "x.json"), "{broken")
            self.assertIsNone(r.read(app))

    def test_hub_card_data_and_hide(self):
        hub, d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d)
        self.assertEqual(hub.view(hub.app("tallomi"))["data"]["items"][0][0], "本月支出")
        hub.hide_card_data("tallomi")
        self.assertIsNone(hub.view(hub.app("tallomi"))["data"])
        hub.hide_card_data("tallomi", False)
        hub.ui_set("card_data", False)
        self.assertIsNone(hub.view(hub.app("magictool"))["data"])


class PluginsHubTest(unittest.TestCase):
    def test_plugins(self):
        hub, d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d)
        pdir = plugins.folder(hub.data_dir)
        sfile = os.path.join(d, "custom-status.json")
        status.write("ignored", [("自訂", "OK")], base=d)
        os.replace(os.path.join(d, "ignored.json"), sfile)
        write(os.path.join(pdir, "lab.json"), json.dumps(
            {"yeep_plugin": 1, "name": "實驗室", "for": ["inspectr"],
             "actions": [{"label": "預約", "url": "https://lab.example"}, {"label": "資料", "open": d}],
             "status": {"inspectr": sfile, "x": "relative.json"}}, ensure_ascii=False))
        write(os.path.join(pdir, "all.json"), json.dumps({"yeep_plugin": 1, "for": "*",
                                                          "actions": [{"label": "全部", "url": "https://a.b"}]}))
        write(os.path.join(pdir, "bad.json"), "{nope")
        write(os.path.join(pdir, "new.json"), json.dumps({"yeep_plugin": 5}))
        hub.reload_plugins()
        errs = [n for n, p, e in hub.plugins_all if e]
        self.assertEqual(sorted(errs), ["bad.json", "new.json"])
        app = hub.app("inspectr")
        self.assertEqual([a["label"] for a in hub.actions(app)], ["全部", "預約", "資料"])
        self.assertEqual([a["label"] for a in hub.actions(hub.app("magpie"))], ["全部"])
        self.assertEqual(hub.view(app)["data"]["items"], [("自訂", "OK", "")])
        hub.set_plugin("lab.json", False)
        self.assertEqual([a["label"] for a in hub.actions(app)], ["全部"])
        self.assertTrue(os.path.isfile(hub.make_example_plugin()))


class EventsHealthTest(unittest.TestCase):
    def test_events_and_health(self):
        hub, d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d)
        hub.open("magictool", opener=lambda p, f: None)
        hub.mark_open_failed("inspectr", 3)
        hub.store.section("dirs")["magpie"] = os.path.join(d, "gone")
        evs = hub.events()
        self.assertEqual([e["kind"] for e in evs[:2]], ["openfail", "open"])
        self.assertEqual(len(hub.events("magictool")), 1)
        hub.log_event("a", None, "1", now=100.0, save=False)        # 同一個時間：後記的排前面（Windows 時鐘解析度）
        hub.log_event("b", None, "2", now=100.0, save=False)
        self.assertEqual([e["kind"] for e in hub.events(kinds=("a", "b"))], ["b", "a"])
        for i in range(hub.EVENTS_KEEP + 20):
            hub.log_event("x", None, str(i), save=False)
        self.assertEqual(len(hub.store.section("events")["items"]), hub.EVENTS_KEEP)
        issues = {(i["app"], i["fix"]) for i in hub.health()}
        self.assertIn(("magpie", "folder"), issues)
        self.assertIn(("inspectr", "log"), issues)
        hub.open("inspectr", opener=lambda p, f: None)         # 打開成功 → 不再列
        self.assertNotIn(("inspectr", "log"), {(i["app"], i["fix"]) for i in hub.health()})


class PortableTest(unittest.TestCase):
    def test_make_and_leave(self):
        with tempdir() as d:
            root = os.path.join(d, "YeepHub")
            data = os.path.join(d, "data")
            os.makedirs(root)
            write(os.path.join(data, "media", "header-1.png"), b"p")
            write(os.path.join(data, "downloads", "x.zip"), b"z")
            write(os.path.join(data, "state.json"), json.dumps(
                {"ui": {"header_pic": os.path.join(data, "media", "header-1.png")},
                 "staged": {"a": {"zip": os.path.join(data, "downloads", "x.zip")}}}))
            dst = portable.make_portable(data, root=root)
            self.assertTrue(portable.is_portable(root))
            self.assertFalse(os.path.exists(os.path.join(dst, "downloads")))
            with open(os.path.join(dst, "state.json"), encoding="utf-8") as f:
                st = json.load(f)
            self.assertEqual(st["ui"]["header_pic"], os.path.join(dst, "media", "header-1.png"))
            self.assertNotIn("staged", st)
            with self.assertRaises(portable.PortableError):
                portable.make_portable(data, root=root)           # 已經是了
            back = os.path.join(d, "back")
            target, old = portable.leave_portable(root=root, target=back)
            self.assertFalse(portable.is_portable(root))
            self.assertTrue(os.path.isdir(old))
            with open(os.path.join(back, "state.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["ui"]["header_pic"], os.path.join(back, "media", "header-1.png"))
            # 開發資料夾不行
            dev = os.path.join(d, "dev")
            os.makedirs(os.path.join(dev, ".git"))
            with self.assertRaises(portable.PortableError):
                portable.make_portable(data, root=dev)

    def test_gitignore_blocks_portable_data(self):
        with open(os.path.join(config.ROOT, ".gitignore"), encoding="utf-8") as f:
            self.assertIn("/YeepHubData*/", f.read())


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
        left = []
        for jid in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            try:
                script = str(self.root.tk.call("after", "info", jid))
            except tk.TclError:
                continue
            if any(n in script for n in ("_tick", "refresh_data", "collapse", "_draw", "_poll", "_relayout", "_focus",
                                         "sleep", "_end_flash")):
                left.append(script)
        self.root.destroy()
        demo.cleanup(self.d)
        self.assertEqual(left, [], "關掉視窗後還有排著的工作（第 13 條）")

    def labels(self, w):
        return " ".join(x.cget("text") for x in self.gui._descendants(w) if x.winfo_class() == "Label")

    def test_card_data_and_actions(self):
        win = self.win
        self.assertIn("NT$12,340", self.labels(win.cards["tallomi"]))
        status.write("tallomi", [("本月支出", "NT$99")], base=os.path.join(self.d, "status"))
        os.utime(os.path.join(self.d, "status", "tallomi.json"), (time.time() + 5, time.time() + 5))
        self.assertGreaterEqual(win.refresh_data(), 1)
        self.assertIn("NT$99", self.labels(win.cards["tallomi"]))
        self.assertEqual(win.refresh_data(), 0)              # 沒變就不重畫
        card = win.cards["tallomi"]
        labels = [it[0] for it in card.more_items() if it]
        self.assertTrue(any("隱藏卡片上的數據" in x for x in labels))
        win.toggle_card_data("tallomi", False)
        self.assertNotIn("NT$99", self.labels(win.cards["tallomi"]))

    def test_add_folder_action_and_remove(self):
        win = self.win
        folder = make_tool(self.d)
        self.assertEqual(win.on_add_folder(folder), ("local", "my-tool"))
        card = win.cards["my-tool"]
        texts = [b.cget("text") for b in card.actions.items]
        self.assertIn("▤ 說明", texts)
        self.assertIn("↗ 網站", texts)
        opened = []
        with mock.patch.object(self.gui, "open_path", side_effect=opened.append), \
                mock.patch.object(self.gui.webbrowser, "open", side_effect=opened.append):
            self.assertTrue(win.run_action(card, dict(hub_act(self.hub, "my-tool", "說明"))))
            self.assertTrue(win.run_action(card, dict(hub_act(self.hub, "my-tool", "網站"))))
            self.assertFalse(win.run_action(card, dict(hub_act(self.hub, "my-tool", "程式"))))
        self.assertEqual(opened, [os.path.join(folder, "說明.pdf"), "https://example.com"])
        self.assertIn("自己加的", self.labels(card))
        with mock.patch.object(self.gui.messagebox, "askokcancel", return_value=True):
            win.cards["my-tool"].on_remove_local()
        self.assertNotIn("my-tool", win.cards)

    def test_dialogs(self):
        win = self.win
        self.hub.open("magictool", opener=lambda p, f: None)
        dlg = win.open_activity()
        self.assertGreaterEqual(dlg.show(), 1)
        self.assertEqual(dlg.show("magictool"), 1)
        dlg.close()
        self.assertIsNone(win.activity_dlg)
        self.hub.store.section("dirs")["magpie"] = os.path.join(self.d, "gone")
        h = win.open_health()
        self.assertTrue(any(i["app"] == "magpie" for i in h.issues))
        self.assertIn("要注意", win.health_btn.cget("text"))
        h.close()
        p = win.open_plugins()
        self.assertEqual(p.show(), 0)
        with mock.patch.object(self.gui, "open_path"):
            p.example()
        self.assertEqual(len(self.hub.plugins_all), 1)
        self.assertTrue(any("Yeep Hub 網站" in b.cget("text") for b in win.cards["magictool"].actions.items))
        p.close()
        labels = [it[1] if it and it[0] == "sub" else (it[0] if it else None) for it in win.settings_items()]
        for want in ("加入既有資料夾…（yeep.json）", "外掛…", "體檢", "迷你列（貼在螢幕邊緣）"):
            self.assertIn(want, labels)

    def test_minibar(self):
        win = self.win
        win.pin("magictool")
        mb = win.open_minibar()
        self.gui._pump(self.root, 3)
        self.assertEqual(self.root.state(), "withdrawn")
        self.assertIn("magictool", [a for a, _l in mb.tiles])
        mb.collapse()
        self.assertFalse(mb.expanded)
        mb.expand()
        self.assertTrue(mb.expanded)
        with mock.patch.object(win, "dock_open") as op:
            mb.open("magictool")
            op.assert_called_once_with("magictool")
        win.close_minibar()
        self.assertIsNone(win.minibar)
        self.assertNotEqual(self.root.state(), "withdrawn")

    def test_idle_sleep_and_wake(self):
        win = self.win
        gif = demo.demo_gif(os.path.join(self.d, "p.gif"))
        win.set_card_picture("magictool", gif)
        self.gui._pump(self.root, 4)
        self.assertIsNotNone(win.cards["magictool"]._anim)
        win.IDLE_MS = 50
        win.on_focus_out()
        end = time.time() + 1
        while time.time() < end and not win.sleeping:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)
        self.assertTrue(win.sleeping)
        self.assertIsNone(win.cards["magictool"]._anim)
        win.on_focus_in()
        self.gui._pump(self.root, 4)
        self.assertFalse(win.sleeping)
        self.assertIsNotNone(win.cards["magictool"]._anim)

    def test_shelves_one_row(self):
        win = self.win
        self.root.geometry("700x700")
        self.gui._pump(self.root, 8)
        win.draw_dock()
        self.gui._pump(self.root, 4)
        tiles = win.shelf_tiles["updates"]
        self.assertLess(len(tiles), 7)
        self.assertIn("updates", win.shelf_more)
        ys = {t.winfo_y() for t in tiles}
        self.assertEqual(len(ys), 1)                         # 只有一行


def hub_act(hub, aid, label):
    return next(a for a in hub.actions(hub.app(aid)) if a["label"] == label)


if __name__ == "__main__":
    unittest.main()
