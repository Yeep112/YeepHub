"""v0.15.0：排法三段（卡片／精簡／列表）、分組收合、小視窗記住位置、空白狀態、跟著系統深淺色、自動圖示、
按鈕（進度、不能按的原因、焦點框、主要按鈕）、設定視窗的開關、減少動畫、標題列的「收更新」入口、
AI 連線分清楚「Yeep Hub 沒開／AI 連線沒開」、沒開也能回答只看的問題。"""
import json
import os
import unittest
from unittest import mock

from tests.helpers import tempdir
from yeephub import demo, instance
from yeephub.ai import mcp_server as MS, tools as TL

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class PureTest(unittest.TestCase):
    def test_geometry(self):
        from yeephub import gui
        self.assertEqual(gui.parse_geometry("640x480+100+80"), (640, 480, 100, 80))
        self.assertEqual(gui.parse_geometry("640x480+-20+80"), (640, 480, -20, 80))
        self.assertIsNone(gui.parse_geometry("abc"))
        self.assertEqual(gui.fit_geometry("640x480+100+80", 1920, 1080), "640x480+100+80")
        self.assertEqual(gui.fit_geometry("640x480+3000+80", 1920, 1080), "640x480+1280+80")   # 拔掉外接螢幕：拉回來
        self.assertEqual(gui.fit_geometry("3000x2000+0+0", 1366, 768), "1366x728+0+0")
        self.assertEqual(gui.fit_geometry("100x100+-50+-50", 1366, 768), "380x260+0+0")
        self.assertIsNone(gui.fit_geometry(None, 1366, 768))

    def test_group_title(self):
        from yeephub import gui
        apps = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
        with mock.patch.object(gui, "card_status", side_effect=lambda v: v["s"]), \
                mock.patch.object(gui, "has_pending", side_effect=lambda v: v["p"]):
            views = {"a": {"s": "update", "p": True}, "b": {"s": "latest", "p": False}, "c": {"s": "latest", "p": False}}
            self.assertEqual(gui.group_title("量測", apps, views, False), "▾ 量測　3")
            self.assertEqual(gui.group_title("量測", apps, views, True), "▸ 量測　3 個、1 個有新版")
            self.assertEqual(gui.group_title("量測", apps, views, True, owner=True), "▸ 量測　3 個、1 個有新版、1 個等你收")


class ConnectionTest(unittest.TestCase):
    def test_which_one_is_off(self):
        with tempdir() as d:
            self.assertEqual(MS.hub_status(d), "off")                       # 沒有 instance.json
            self.assertIn("沒有開著", MS.why_not_connected(d, ask=False))
            got = []
            srv = instance.Server(d, lambda a, arg: got.append(a)).start()
            try:
                self.assertEqual(MS.hub_status(d), "no_ai")                 # Yeep Hub 開著、AI 連線沒開
                self.assertEqual(got, [])                                   # 只是看：不打擾
                MS._asked["t"] = 0.0
                self.assertEqual(MS.hub_status(d, ask=True), "no_ai")
                import time
                end = time.time() + 2
                while not got and time.time() < end:
                    time.sleep(0.02)
                self.assertEqual(got, ["ai_ask"])                           # 請它提醒一次
                self.assertEqual(MS.hub_status(d, ask=True), "no_ai")
                time.sleep(0.2)
                self.assertEqual(got, ["ai_ask"])                           # 十分鐘內不再提醒
                self.assertIn("AI 連線沒有開", MS.why_not_connected(d, ask=False))
            finally:
                srv.stop()
                MS._asked["t"] = 0.0
            self.assertEqual(MS.hub_status(d), "off")

    def test_read_tools_answer_when_hub_is_closed(self):
        hub, dd = demo.make(owner_mode=True)
        try:
            with tempdir() as d:
                content = MS.offline_call("get_state", {}, data_dir=d, hub=hub)
                self.assertIn("沒有開著", content[0]["text"])
                self.assertIn("上次存的資料", content[0]["text"])
                state = json.loads(content[1]["text"])
                self.assertEqual(len(state["apps"]), len(hub.apps()))
                self.assertTrue(all("installed_version" in a for a in state["apps"]))
                self.assertIsNotNone(MS.offline_call("get_health", {}, data_dir=d, hub=hub))
                self.assertIsNotNone(MS.offline_call("get_receive_log", {}, data_dir=d, hub=hub))
                # 會改東西的、要連網的：沒開就不做
                for name in ("open_app", "receive_update", "check_updates"):
                    self.assertIsNone(MS.offline_call(name, {"app_id": "magictool"}, data_dir=d, hub=hub), name)
                conn = json.loads(MS.offline_call("get_connection", {}, data_dir=d, hub=hub)[0]["text"])
                self.assertEqual((conn["hub_running"], conn["ai_connection"]), (False, False))
            with self.assertRaises(TL.ToolError):
                TL.run_offline("open_app", {}, hub)
        finally:
            demo.cleanup(dd)

    def test_offline_tools_are_read_only(self):
        for name in TL.OFFLINE_OK:
            self.assertEqual(TL.TOOLS[name]["perm"], "read", name)
        self.assertEqual(TL.TOOLS["get_connection"]["perm"], "read")
        self.assertIn("get_connection", [t["name"] for t in TL.specs("read", False)])


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class GuiV0150Test(unittest.TestCase):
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

    def test_three_view_modes(self):
        win, g = self.win, self.gui
        self.assertEqual(win.view_mode(), "normal")
        win.toggle_view()
        self.assertEqual((win.view_mode(), win.compact, win.list_mode), ("compact", True, False))
        win.toggle_view()
        g._pump(self.root, 4)
        self.assertEqual((win.view_mode(), win.columns()), ("list", 1))
        self.assertTrue(self.hub.ui_get("list") and self.hub.ui_get("compact"))
        card = next(c for c in win.cards.values() if c.app.get("role") != "hub")
        self.assertFalse(card.actions.winfo_ismapped())                      # 按鈕在名字右邊那一格
        side = [w for w in card.side.winfo_children() if isinstance(w, g.Btn)]
        self.assertGreaterEqual(len(side), 2)
        self.assertEqual(sum(1 for b in side if b.kind in ("primary", "owner")), 1)   # 只有一顆主要按鈕
        self.assertFalse(card.tag_lbl.winfo_ismapped())
        win.toggle_view()
        g._pump(self.root, 4)
        self.assertEqual(win.view_mode(), "normal")
        self.assertTrue(card.actions.winfo_ismapped())
        self.assertFalse(card.side.winfo_children())

    def test_one_main_button(self):
        win, g = self.win, self.gui
        for card in win.cards.values():
            btns = [w for w in g._descendants(card.actions) if isinstance(w, g.Btn)]
            main = card.main_action()
            if main == "update" and card.open_btn is not None:
                self.assertEqual(card.open_btn.kind, "primary", card.app["id"])   # v0.50.0：裝好的一律「開啟」最顯眼
                self.assertEqual(card.update_btn.kind, "soft")
            self.assertLessEqual(sum(1 for b in btns if b.kind == "primary"), 1, card.app["id"])

    def test_buttons_right_under_the_description(self):
        card = next(iter(self.win.cards.values()))
        # v0.50.0：按鈕改放在說明的正下方（不用捲到底找），多的空間留在最下面
        self.assertEqual(int(card.grid_rowconfigure(7)["weight"]), 1)
        self.assertLess(int(card.actions.grid_info()["row"]), int(card.body.grid_info()["row"]))
        self.assertGreater(int(card.actions.grid_info()["row"]), int(card.tag_lbl.grid_info()["row"]))

    def test_groups_fold(self):
        win, g = self.win, self.gui
        gid, sec = next(iter(win.sections.items()))
        n_cards = len(win.cards)
        self.assertTrue(sec["head"].cget("text").startswith("▾"))
        win.toggle_group(gid)
        g._pump(self.root, 3)
        self.assertTrue(sec["head"].cget("text").startswith("▸"))
        self.assertIn("個", sec["head"].cget("text"))
        self.assertFalse(sec["grid"].winfo_ismapped())
        self.assertEqual(self.hub.ui_get("groups_closed"), [gid])           # 記住
        self.assertEqual(len(win.cards), n_cards)                            # 卡片還在（收更新、跳過去都找得到）
        aid = next(a for a, c in win.cards.items() if c.master is sec["grid"])
        win.jump_to(aid)                                                     # 跳到收起來那一組的卡片：自己展開
        g._pump(self.root, 3)
        self.assertEqual(self.hub.ui_get("groups_closed"), [])
        self.assertTrue(sec["grid"].winfo_ismapped())

    def test_empty_state(self):
        win, g = self.win, self.gui
        win.search.set("zzzz不存在")
        g._pump(self.root, 3)
        self.assertTrue(win.empty.winfo_ismapped())
        self.assertIn("找不到「zzzz不存在」", win.empty_lbl.cget("text"))
        btns = [w for w in win.empty_btns.winfo_children() if isinstance(w, g.Btn)]
        self.assertEqual(btns[0].cget("text"), "清除搜尋")
        btns[0].invoke()
        g._pump(self.root, 3)
        self.assertFalse(win.empty.winfo_ismapped())
        win.filter = "update"
        with mock.patch.object(win, "groups", return_value=([], {})):
            self.assertEqual(win.empty_state()[0], "都是最新版")
            win.filter = "receive"
            self.assertEqual(win.empty_state()[0], "沒有等你收的新版")
        win.filter = "all"

    def test_follow_system_theme(self):
        win = self.win
        dark = [False]
        win.dark_probe = lambda: dark[0]
        win.set_theme("auto")
        self.assertEqual((win.theme_pref, win.theme, self.hub.ui_get("theme")), ("auto", "light", "auto"))
        self.assertFalse(win.follow_system_theme())
        dark[0] = True
        self.assertTrue(win.follow_system_theme())                           # Windows 換成深色：跟著換
        self.assertEqual(win.theme, "dark")
        win.set_theme("korean")
        dark[0] = False
        self.assertFalse(win.follow_system_theme())                          # 自己選了外觀：不跟
        self.assertEqual(win.theme, "korean")

    def test_letter_icon(self):
        g = self.gui
        ic = g.letter_icon(self.root, "magpie", "#3366cc", 36, "#ffffff")
        self.assertEqual((ic.letter, int(ic.cget("width"))), ("M", 36))
        self.assertEqual(g.letter_icon(self.root, "", "#ffee88", 28, "#ffffff").letter, "?")

    def test_button_reason_progress_ring(self):
        win, g = self.win, self.gui
        b = g.Btn(self.root, win, "收更新", kind="owner")
        b.grid()
        g._pump(self.root, 2)
        b.off("雲端測試還在跑，跑完就能收")
        self.assertTrue(b.instate(["disabled"]))
        b._enter()
        self.assertEqual(win._tip.text, "雲端測試還在跑，跑完就能收")
        self.assertIsNotNone(win._tip.top)
        b._leave()
        self.assertIsNone(win._tip.top)
        b._click()                                                           # 點一下也看得到
        self.assertIsNotNone(win._tip.top)
        win.hide_tip()
        # 進度
        b.set_progress(42, "收更新中 2/4")
        self.assertEqual((b.cget("text"), round(b.progress_pct)), ("收更新中 2/4", 42))
        b.set_progress(None)
        self.assertEqual((b.cget("text"), b._bar), ("收更新", None))
        # 焦點框：大小不變
        g._pump(self.root, 2)
        w0, h0 = b.winfo_reqwidth(), b.winfo_reqheight()
        b.ring(True)
        self.assertTrue(b._ring)
        self.assertEqual((b.winfo_reqwidth(), b.winfo_reqheight()), (w0, h0))
        b.ring(False)
        self.assertFalse(b._ring)
        b.destroy()

    def test_receive_button_shows_step(self):
        win = self.win
        card = next(c for c in win.receive_cards() if c.receive_btn is not None)
        card.busy, card.bg_receiving, card.recv_line = True, True, "3/4 套用並測試…"
        card.refresh(self.hub.view(card.app))
        self.assertEqual(card.receive_btn.cget("text"), "收更新中 3/4")
        self.assertEqual(round(card.receive_btn.progress_pct), 75)
        self.assertEqual(card.receive_btn.reason, "正在收更新")
        card.busy, card.bg_receiving, card.recv_line = False, False, ""
        card.refresh(self.hub.view(card.app))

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

    def test_receive_place_in_header(self):
        win, g = self.win, self.gui
        self.assertIsNotNone(win.recv_btn)
        n = win.pending_count()
        self.assertGreater(n, 0)
        win._hdr_labels(False)
        ok, fix = win.ready_count()                                  # v0.31.0：數字只算收得了的，收不了的另外寫
        self.assertEqual(ok + fix, n)
        self.assertEqual(win.recv_btn.cget("text"), f"⇩ 收更新 {ok}" + (f"（{fix} 個要修）" if fix else ""))
        win._hdr_labels(True)                                                # 很窄：只留符號
        self.assertEqual((win.recv_btn.cget("text"), win.check_btn.cget("text")), (f"⇩ {ok}", "⟳"))
        win._hdr_labels(False)
        win.recv_btn.invoke()
        g._pump(self.root, 3)
        dlg = win.receive_dlg
        self.assertIsNotNone(dlg)
        self.assertEqual(set(dlg.one_btns), {c.app["id"] for c in win.receive_cards()})
        aid, one = next((a, b) for a, b in dlg.one_btns.items() if not b.instate(["disabled"]))
        got = []
        win.cards[aid].on_receive = lambda: got.append(aid)
        one.invoke()                                                         # 只收這個：和卡片的收更新同一個按鈕
        self.assertEqual(got, [aid])
        self.assertIsNone(win.receive_dlg)

    def test_not_owner_has_no_receive_place(self):
        hub, d = demo.make(owner_mode=False)
        top = tk.Toplevel(self.root)
        try:
            win = self.gui.HubWindow(top, hub)
            self.assertIsNone(win.recv_btn)
            win.close()
        finally:
            top.destroy()
            demo.cleanup(d)

    def test_ai_asked_only_reminds(self):
        win = self.win
        self.assertIsNone(win.ai)
        win.on_instance("ai_ask")
        self.assertIsNone(win.ai)                                            # 不會自己開
        self.assertIn("Claude 想連線", win.notice_state["text"])
        self.assertEqual([b[0] for b in win.notice_state["buttons"]], ["開啟 AI 連線", "只開這一次", "不用"])
        win.notice_state["buttons"][2][1]()
        self.assertIsNone(win.notice_state)

    def test_connection_tool(self):
        conn = TL.connection(self.win)
        self.assertTrue(conn["hub_running"] and conn["ai_connection"])
        s = conn["settings_read_only"]
        self.assertIn("ai_follows_hub（AI 連線跟著 Yeep Hub 一起開）", s)
        self.assertFalse(s["ai_follows_hub（AI 連線跟著 Yeep Hub 一起開）"])
        self.hub.ui_set("ai_auto", True)
        self.assertTrue(TL.connection(self.win)["settings_read_only"]["ai_follows_hub（AI 連線跟著 Yeep Hub 一起開）"])


if __name__ == "__main__":
    unittest.main()
