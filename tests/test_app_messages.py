"""軟體之間：帶資料打開、收完更新跟對方說、訊息過期、外觀跟著 Yeep Hub。

從 test_v0170、test_v0180 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import json
import os
import time
import unittest

from tests.helpers import write
from yeephub import config, demo, prefs
from yeephub.yeep_core import yeepmsg

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


def write_status(hub, app_id, context=None):
    d = hub.status.base                       # 示範資料的即時數據在它自己的資料夾
    data = {"updated": time.strftime("%Y-%m-%dT%H:%M:%S"), "items": [{"label": "a", "value": "b"}], "line": "x"}
    if context:
        data["context"] = context
    write(os.path.join(d, f"{app_id}.json"), json.dumps(data, ensure_ascii=False))


def write_status_now(hub, app_id, context):
    data = {"updated": time.strftime("%Y-%m-%dT%H:%M:%S"), "items": [{"label": "a", "value": "b"}], "line": "x",
            "context": context}
    write(os.path.join(hub.status.base, f"{app_id}.json"), json.dumps(data, ensure_ascii=False))


class MessagesTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)

    def tearDown(self):
        for a in ("lowtempanalysis", "magictool"):
            yeepmsg.take(a)
        demo.cleanup(self.d)

    def test_messages_go_to_the_shared_test_inbox(self):
        self.assertTrue(yeepmsg.base_dir().startswith(os.environ["YEEPHUB_DATA"]))

    def test_handoffs_follow_accepts(self):
        hub = self.hub
        self.assertEqual(hub.handoffs("magictool"), [])                        # 沒有即時數據：沒得帶
        write_status(self.hub, "magictool", {"sample": "P038", "other": "x"})
        hand = hub.handoffs("magictool")
        self.assertEqual(hand, [("lowtempanalysis", "LowTempAnalysis", {"sample": "P038"}),   # 只帶對方認得的
                                ("notebook", "Notebook Launcher", {"sample": "P038"}),          # v0.18.0：Notebook 也認得 sample
                                ("daybook", "Daybook", {"sample": "P038"})])                    # v0.43.0：Daybook 篩出有這個編號的日誌
        write_status(self.hub, "lowtempanalysis", {"db": "P038_RT", "run": "12", "folder": "Data", "sample": "P038"})
        self.assertEqual(hub.handoffs("lowtempanalysis"), [("magictool", "Magic Tool", {"sample": "P038"}),
                                                           ("inspectr", "Inspectr", {"db": "P038_RT"}),
                                                           ("notebook", "Notebook Launcher", {"sample": "P038"}),
                                                           ("daybook", "Daybook", {"sample": "P038"})])
        mid = hub.open_with("lowtempanalysis", {"sample": "P038"}, frm="magictool")
        got = yeepmsg.inbox("lowtempanalysis")
        self.assertEqual((got[-1]["id"], got[-1]["kind"], got[-1]["from"], got[-1]["context"]),
                         (mid, "open", "yeephub", {"sample": "P038"}))
        self.assertIn("從 Magic Tool", got[-1]["text"])
        self.assertTrue(any(e["kind"] == "msg" for e in hub.events()))

    def test_tell_updated_once_per_version(self):
        hub = self.hub
        self.assertTrue(hub.tell_updated("lowtempanalysis", "2.54.0"))
        self.assertIsNone(hub.tell_updated("lowtempanalysis", "2.54.0"))       # 同一版只說一次
        self.assertIsNone(hub.tell_updated("yeephub", "0.17.0"))               # 自己不用
        self.assertTrue(hub.tell_updated("lowtempanalysis", "2.55.0"))
        self.assertEqual([m["context"]["version"] for m in yeepmsg.inbox("lowtempanalysis")], ["2.54.0", "2.55.0"])
        rows = hub.msg_log()
        self.assertEqual((rows[0]["to_name"], rows[0]["from_name"], rows[0]["taken"]), ("LowTempAnalysis", "Yeep Hub", None))
        yeepmsg.take("lowtempanalysis")
        self.assertTrue(hub.msg_log()[0]["taken"])

    def test_compat_check(self):
        hub = self.hub
        self.assertEqual(hub._compat_issues(), [])
        say = lambda n: yeepmsg._write_json(os.path.join(yeepmsg.base_dir(), "_apps", "lowtempanalysis.json"),
                                            {"msg": n, "version": "2.54.0", "t": 1})
        self.assertTrue(yeepmsg.announce("lowtempanalysis", "2.54.0"))
        self.assertEqual(hub._compat_issues(), [])
        say(yeepmsg.FORMAT - 1)
        issues = hub._compat_issues()
        self.assertEqual(len(issues), 1)
        self.assertIn("先更新 LowTempAnalysis", issues[0]["text"])
        say(yeepmsg.FORMAT + 1)
        self.assertIn("先更新 Yeep Hub", hub._compat_issues()[0]["text"])
        self.assertEqual(hub._compat_issues()[0]["fix"], "check")
        self.assertTrue(any("格式對不上" in i["text"] for i in hub.health()))

    def test_accepts_validated(self):
        cfg = config.load()
        self.assertEqual(config.find(cfg, "magictool")["accepts"], ["sample"])
        bad = json.loads(json.dumps(cfg))
        bad["apps"][0]["accepts"] = ["../x"]
        with self.assertRaises(config.ConfigError):
            config.validate(bad)


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class HandoffGuiTest(unittest.TestCase):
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
        yeepmsg.take("lowtempanalysis")
        demo.cleanup(self.d)

    def test_handoff_from_card_menu(self):
        win = self.win
        write_status(self.hub, "magictool", {"sample": "P038"})
        items = [it for it in win.cards["magictool"].more_items() if it]
        hit = [it for it in items if it[0].startswith("用 LowTempAnalysis 打開")]
        self.assertEqual(len(hit), 1)
        self.assertIn("sample P038", hit[0][0])
        opened = []
        win.open_app = lambda card: opened.append(card.app["id"])
        hit[0][1]()
        self.assertEqual([m["context"] for m in yeepmsg.inbox("lowtempanalysis")], [{"sample": "P038"}])
        card = win.cards["lowtempanalysis"]
        if card.open_btn is not None and not card.open_btn.instate(["disabled"]):
            self.assertEqual(opened, ["lowtempanalysis"])                      # 對方沒開：幫你打開
        self.assertTrue(any(i["text"].startswith("用 LowTempAnalysis 打開") for i in win.palette_items()))

    def test_activity_tab(self):
        win = self.win
        before = len(self.hub.msg_log())                      # 同一輪測試的紀錄是共用的：只看多了幾筆
        self.hub.tell_updated("lowtempanalysis", "9.9.9")
        dlg = win.open_activity()
        n = dlg.show_msgs()
        self.assertEqual(n, before + 1)
        self.assertIn("軟體間", [b.cget("text") for b in dlg.chips.items])
        dlg.close()


class ExpiredMessagesTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)

    def tearDown(self):
        for a in ("lowtempanalysis", "magictool", "inspectr", "notebook"):
            yeepmsg.take(a)
        yeepmsg.forget_taken()
        yeepmsg.clear_prefs()
        demo.cleanup(self.d)

    def test_expired_and_forget_taken(self):
        hub = self.hub
        mid = hub.send_msg("inspectr", "note", {}, "v0.18.0 測試 a")
        hub.send_msg("notebook", "note", {}, "v0.18.0 測試 b")
        row = next(r for r in hub.msg_log() if r["id"] == mid)
        self.assertFalse(row["expired"])
        later = time.time() + yeepmsg.EXPIRE_S + 60
        self.assertTrue(next(r for r in hub.msg_log(now=later) if r["id"] == mid)["expired"])
        yeepmsg.take("inspectr")
        self.assertFalse(next(r for r in hub.msg_log(now=later) if r["id"] == mid)["expired"])  # 拿走了就不算過期
        self.assertGreaterEqual(hub.forget_taken_msgs(), 1)
        texts = [r["text"] for r in hub.msg_log()]
        self.assertNotIn("v0.18.0 測試 a", texts)
        self.assertIn("v0.18.0 測試 b", texts)                                   # 還沒人拿的留著
        self.assertTrue(any("已拿走" in e.get("text", "") for e in hub.events()))

    def test_new_accepts(self):
        cfg = config.load()
        self.assertEqual(config.find(cfg, "inspectr")["accepts"], ["db"])
        self.assertEqual(config.find(cfg, "notebook")["accepts"], ["notebook", "sample"])
        write_status_now(self.hub, "inspectr", {"db": "P038_RT"})
        self.assertIn(("lowtempanalysis", "LowTempAnalysis", {"db": "P038_RT"}), self.hub.handoffs("inspectr"))
        write_status_now(self.hub, "notebook", {"notebook": "P038_fit"})
        self.assertEqual(self.hub.handoffs("notebook"), [])                     # 沒有別的軟體認得 notebook


class ShareLookTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        yeepmsg.clear_prefs()

    def tearDown(self):
        yeepmsg.clear_prefs()
        demo.cleanup(self.d)

    def test_share_on_off_and_font(self):
        hub = self.hub
        self.assertFalse(hub.push_look(True))                                   # 沒開：不寫
        self.assertEqual(yeepmsg.read_prefs(), {})
        hub.set_share_look(True, dark=True)
        self.assertEqual((yeepmsg.read_prefs()["theme"], yeepmsg.read_prefs()["font_scale"]), ("dark", 1.0))
        self.assertFalse(hub.push_look(True))                                   # 一樣：不寫（各軟體不用重畫）
        self.assertTrue(hub.push_look(False))
        self.assertEqual(yeepmsg.read_prefs()["theme"], "light")
        self.assertTrue(hub.set_share_font(1.15))
        self.assertEqual(yeepmsg.read_prefs()["font_scale"], 1.15)
        self.assertFalse(hub.set_share_font(3))
        self.assertEqual(hub.share_font(), 1.15)
        hub.set_share_look(False)
        self.assertEqual(yeepmsg.read_prefs(), {})                              # 關掉：各軟體回到自己的設定
        self.assertIn("share_look", prefs.UI_KEYS)
        self.assertIn("share_font", prefs.UI_KEYS)


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class MessagesTabTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)

    def tearDown(self):
        try:
            self.win.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        for a in ("lowtempanalysis", "inspectr"):
            yeepmsg.take(a)
        yeepmsg.forget_taken()
        yeepmsg.clear_prefs()
        demo.cleanup(self.d)

    def test_messages_tab_clear_and_grey(self):
        win, hub = self.win, self.hub
        hub.send_msg("inspectr", "note", {}, "等著")
        hub.send_msg("lowtempanalysis", "note", {}, "拿走了")
        yeepmsg.take("lowtempanalysis")
        dlg = win.open_activity()
        dlg.show_msgs()
        self.assertIn("清掉已拿走的", dlg.clear_btn.cget("text"))
        dlg.forget_taken()
        self.assertIn("（0）", dlg.clear_btn.cget("text"))
        self.assertTrue(dlg.clear_btn.instate(["disabled"]) if hasattr(dlg.clear_btn, "instate") else True)
        dlg.close()

    def test_share_look_switch(self):
        win = self.win
        keys = [r[0] for r in win.switch_rows()]
        self.assertIn("share_look", keys)
        row = next(r for r in win.switch_rows() if r[0] == "share_look")
        row[4](True)
        self.assertEqual(yeepmsg.read_prefs().get("theme"), "dark" if win.theme == "dark" else "light")
        win.set_theme("dark")                                                    # 換外觀：共用設定跟著
        self.assertEqual(yeepmsg.read_prefs().get("theme"), "dark")
        win.toggle_share_look()
        self.assertEqual(yeepmsg.read_prefs(), {})


if __name__ == "__main__":
    unittest.main()
