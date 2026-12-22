"""v0.32.0：卡片狀態點、方向鍵選卡片、設定標出改過的和還原預設、只查幾個軟體時不重畫沒變的卡片。"""
import unittest

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class GuiTest(unittest.TestCase):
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

    def test_dot_states(self):
        g = self.gui
        base = {"dev_folder": False, "website_only": False, "is_installed": True, "update": False, "skipped": None,
                "owner": True, "hidden": False, "published": {"version": "1"}}
        self.assertEqual(g.dot_state(dict(base)), "ok")
        self.assertEqual(g.dot_state(dict(base, update=True, published={"version": "2"})), "update")
        pend = {"version": "9", "ci_state": "success"}
        self.assertEqual(g.dot_state(dict(base, pending=pend, can_receive=True)), "receive")
        self.assertEqual(g.dot_state(dict(base, pending=pend, can_receive=False)), "fix")
        self.assertEqual(g.dot_state(dict(base, pending=dict(pend, ci_state="running"), can_receive=False)), "ok")
        self.assertEqual(g.dot_state(dict(base, ahead=True)), "fix")
        self.assertEqual(g.dot_state(dict(base, ahead=True, just_published={"version": "1"})), "ok")
        self.assertIsNone(g.dot_state(dict(base, is_installed=False)))
        self.assertIsNone(g.dot_state(dict(base, published=None)))            # 還沒查過：不畫
        for card in self.win.cards.values():                   # 每張卡片的點和資料對得上；沒裝的不畫
            self.assertEqual(card.dot_state, g.dot_state(card.v))
            self.assertEqual(bool(card.dot.winfo_manager()), card.dot_state is not None)
        self.assertTrue({c.dot_state for c in self.win.cards.values()} & {"receive", "update"})

    def test_arrow_keys(self):
        win, g = self.win, self.gui
        rows = win.kb_cards()
        self.assertGreaterEqual(len(rows), 3)
        ids = [c.app["id"] for _y, _x, c in rows]
        self.assertEqual(win.kb_move("Right"), ids[0])          # 第一次按：選第一張
        self.assertEqual(win.kb_move("Right"), ids[1])
        self.assertEqual(win.kb_move("Left"), ids[0])
        self.assertEqual(win.kb_move("Left"), ids[0])           # 到頭了：不動
        first = win.cards[ids[0]]
        self.assertEqual(first.cget("highlightbackground"), win.t["accent"])
        down = win.kb_move("Down")
        if down != ids[0]:                                       # 有下一列：換到那一列、原來那張外框恢復
            self.assertGreater(win.cards[down].winfo_rooty(), first.winfo_rooty())
            self.assertEqual(first.cget("highlightbackground"), win.t["border"])
            self.assertEqual(win.kb_move("Up"), ids[0])
        card = win.cards[win.kb_aid]
        hits = []
        if card.open_btn is not None:
            card.open_btn.command = lambda: hits.append("open")
            card.open_btn.state(["!disabled"])
            self.assertEqual(win.kb_act("Return"), "Return")
            self.assertEqual(hits, ["open"])
        self.assertIsNone(win.kb_act("u") if card.update_btn is None else None)
        win.kb_act("Escape")
        self.assertIsNone(win.kb_aid)
        self.assertIsNone(win.kb_act("Return"))                  # 沒選卡片：Enter 不做事

        class Ev:
            keysym, char, state = "Right", "", 0
        ev = Ev()
        ev.widget = win.search_entry if hasattr(win, "search_entry") else tk.Entry(self.root)
        self.assertIsNone(win.on_key(ev))                        # 在輸入框裡：方向鍵照舊移動游標
        ev.widget = self.root
        self.assertEqual(win.on_key(ev), "break")
        self.assertIsNotNone(win.kb_aid)
        del g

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

    def test_changed_only_skips_unchanged_cards(self):
        win, hub = self.win, self.hub
        win.refresh_cards(changed_only=True)                     # 第一次：記下每張卡片的樣子
        drawn = []
        for aid, card in win.cards.items():
            orig = card.refresh
            card.refresh = lambda v, aid=aid, orig=orig: (drawn.append(aid), orig(v))[1]
        win.refresh_cards(changed_only=True)
        self.assertEqual(drawn, [])                              # 什麼都沒變：一張都不重畫
        aid = next(a for a, c in win.cards.items() if c.v.get("pending"))
        pend, _ = hub.store.get_cache(aid, "pending")
        hub.store.put_cache(aid, "pending", dict(pend, version="77.0.0"))
        win.refresh_cards(changed_only=True)
        self.assertEqual(drawn, [aid])                           # 只重畫變了的那一張
        del drawn[:]
        win.refresh_cards()
        self.assertEqual(sorted(drawn), sorted(win.cards))       # 平常：照舊全部重畫


if __name__ == "__main__":
    unittest.main()
