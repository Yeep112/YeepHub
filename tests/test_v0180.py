"""v0.18.0：「軟體間」清掉已拿走的、過期灰掉；其他軟體跟著 Yeep Hub 的外觀（yeepmsg prefs）；
Inspectr、Notebook Launcher 也能帶資料；150% 剛打開時卡片不會被擠成一條很高的字（Linux 的 BadAlloc）。"""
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


def write_status(hub, app_id, context):
    data = {"updated": time.strftime("%Y-%m-%dT%H:%M:%S"), "items": [{"label": "a", "value": "b"}], "line": "x",
            "context": context}
    write(os.path.join(hub.status.base, f"{app_id}.json"), json.dumps(data, ensure_ascii=False))


class MessagesTest(unittest.TestCase):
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
        write_status(self.hub, "inspectr", {"db": "P038_RT"})
        self.assertIn(("lowtempanalysis", "LowTempAnalysis", {"db": "P038_RT"}), self.hub.handoffs("inspectr"))
        write_status(self.hub, "notebook", {"notebook": "P038_fit"})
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
class GuiTest(unittest.TestCase):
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

    def test_tall_frames_and_card_width_before_layout(self):
        gui, win = self.gui, self.win
        if self.root.tk.call("tk", "windowingsystem") == "x11":
            self.assertEqual(str(win.scroll.inner.cget("bg")), "")                # X11：不開跟捲動區一樣大的 pixmap
        else:
            self.assertEqual(str(win.scroll.inner.cget("bg")), win.t["bg"])
        win.scroll.canvas.winfo_width = lambda: 1                                # 還沒排好
        win.root.winfo_width = lambda: 1
        self.assertGreaterEqual(win.card_width(), gui.MIN_CARD)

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
