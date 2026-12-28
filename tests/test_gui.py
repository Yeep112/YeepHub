"""畫面測試：要有螢幕（Windows / Mac 本來就有；Linux 用 xvfb-run）。沒有螢幕就略過。"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import until
from tests.light import LIGHT

try:
    import tkinter as tk
    from tkinter import ttk
    _root = tk.Tk()
    _root.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有螢幕可以開視窗")
class GuiTest(unittest.TestCase):
    def test_layout_selftest(self):
        from yeephub import gui
        shots = os.environ.get("YEEPHUB_SHOTS")
        # 使用者電腦（Windows、不是雲端）收更新時測少一點：全部的組合在他的電腦要 16 分鐘（使用者 2026-12-24 看過這個提案回「好 繼續」）。
        # 雲端一定測全部，沒全過就收不了；YEEPHUB_FULL_LAYOUT=1 或 python YeepHub.pyw --selftest 也測全部。
        # 雲端的 Windows、Mac：同一個工作的下一步就是 `YeepHub.pyw --selftest`（一模一樣的全部組合），這裡不用再跑一次（v0.72.0；一次兩三分鐘）。
        full = os.environ.get("YEEPHUB_FULL_LAYOUT") or os.environ.get("YEEPHUB_TEST_LIGHT") == "0"
        cloud = bool(os.environ.get("CI"))
        light = LIGHT or not full and (cloud and not sys.platform.startswith("linux") or not cloud and sys.platform.startswith("win"))
        problems = gui.selftest(shots, light=light)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_cloud_runs_every_combination_once(self):
        """上面那個測試在雲端的 Windows、Mac 只跑一部分，靠的是 workflow 後面那一步跑全部：那一步不能不見。"""
        flow = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
        self.assertRegex(flow, r"if: runner\.os != 'Linux' && matrix\.part == '2/2'\n\s+run: python YeepHub\.pyw --selftest")

    def test_light_layout_selftest_still_finds_problems(self):
        """收更新用的那一種：跑得起來、這台螢幕的縮放、真的還會抓到被切掉的東西。"""
        from yeephub import gui
        seen = []

        def check(root, win, where, problems):
            seen.append(where)
            problems.append("被切掉")
        with mock.patch.object(gui, "screen_scale", return_value=1.25), mock.patch.object(gui, "check_window", check):
            problems = gui.selftest(light=True)
        self.assertEqual(len(problems), 3, problems)
        self.assertEqual([("125%" in w) for w in seen], [True] * 3, seen)
        self.assertIn(gui.screen_scale(), (1.0, 1.25, 1.5))

    def test_only_the_harmless_tk_gc_message_is_hidden(self):
        from types import SimpleNamespace as NS
        from tests import quiet_tk_gc
        shown = []
        def go(exc, obj):
            quiet_tk_gc(NS(exc_value=exc, object=obj), _orig=shown.append)
        loop = RuntimeError("main thread is not in main loop")
        go(loop, tk.Image.__del__)
        go(loop, tk.Variable.__del__)
        self.assertEqual(shown, [])
        go(loop, print)                                       # 別的地方丟出同一句：照印
        go(ValueError("壞了"), tk.Image.__del__)
        self.assertEqual(len(shown), 2)

    def test_cursor_goes_to_end_on_focus(self):
        from yeephub import textfix
        root = tk.Tk()
        try:
            textfix.install(root)
            e = ttk.Entry(root)
            e.pack()
            e.insert(0, "hello world")
            e.icursor(0)
            other = ttk.Entry(root)
            other.pack()
            root.update()
            other.focus_force()
            root.update()
            e.focus_force()
            for _ in range(5):
                root.update()
            self.assertEqual(e.index("insert"), len("hello world"))
            self.assertFalse(e.selection_present())
            t = tk.Text(root, height=2)
            t.pack()
            t.insert("1.0", "line1\nline2")
            t.mark_set("insert", "1.0")
            t.focus_force()
            for _ in range(5):
                root.update()
            self.assertEqual(t.index("insert"), t.index("end-1c"))
        finally:
            root.destroy()

    def test_cards_show_owner_and_user_parts(self):
        from yeephub import demo, gui
        for owner_mode in (True, False):
            hub, d = demo.make(owner_mode=owner_mode)
            root = tk.Tk()
            try:
                win = gui.HubWindow(root, hub)
                root.update()
                texts = []

                def walk(w):
                    for c in w.winfo_children():
                        try:
                            texts.append(str(c.cget("text")))
                        except tk.TclError:
                            pass
                        walk(c)
                walk(root)
                joined = "\n".join(texts)
                self.assertIn("更新", joined)
                menu = [t for c in win.cards.values() if c.update_btn is not None
                        for t, _fn in c.update_menu_items()]        # v0.24.0：收進「更新」旁邊的 ▾
                self.assertIn("先不要這一版", menu)
                self.assertIn("暫停更新 1 週", menu)
                self.assertIn("稍後", menu)
                self.assertIn("打開它的網站", [t for t, _f in win.cards["tallomi"].all_more_items()])       # v0.52.0：裝好的收進「更多」
                self.assertIn("iPhone 捷徑（網頁）", [t for t, _f in win.cards["magpie"].all_more_items()])
                self.assertIn("著作權", joined)
                self.assertIn("非官方", joined)
                self.assertEqual("收更新" in texts, owner_mode)
                self.assertEqual("擁有者模式" in texts, owner_mode)
                win.close()
            finally:
                root.destroy()
                demo.cleanup(d)

    def test_receive_button_disabled_when_ci_failed(self):
        from yeephub import demo, gui
        hub, d = demo.make(owner_mode=True)
        root = tk.Tk()
        try:
            win = gui.HubWindow(root, hub)
            root.update()
            for aid, card in win.cards.items():
                v = hub.view(card.app)
                pend = v.get("pending") or {}
                btns = [card.receive_btn] if card.receive_btn else []
                if pend.get("ci_state") == "failure":
                    self.assertTrue(btns and btns[0].instate(["disabled"]), aid)
                elif pend.get("ci_state") == "success":
                    self.assertTrue(btns and not btns[0].instate(["disabled"]), aid)
            win.close()
        finally:
            root.destroy()
            demo.cleanup(d)

    # ---- v0.4.0：外觀、常用列、自己的圖片、動態島、舊捷徑提醒 ----
    def _win(self, owner_mode=False, **ui):
        from yeephub import demo, gui
        hub, d = demo.make(owner_mode=owner_mode)
        for k, v in ui.items():
            hub.ui_set(k, v)
        root = tk.Tk()
        root.geometry("1100x760")
        win = gui.HubWindow(root, hub)
        gui._pump(root)

        def done():
            win.close()
            root.destroy()
            demo.cleanup(d)
        self.addCleanup(done)
        return hub, d, root, win

    def test_every_style_builds(self):
        from yeephub import gui
        hub, _d, root, win = self._win()
        for key, _name in gui.THEME_ORDER:
            win.set_theme(key)
            gui._pump(root)
            self.assertEqual(win.theme, key)
            self.assertEqual(hub.ui_get("theme"), key)
            win.show_flash("好了", force=True)                 # 沒有新的話要說時那顆膠囊不畫（v0.61.0）：給它一句話再量
            self.assertTrue(until(root, lambda: win.island.box() is not None))
            box = win.island.box()
            self.assertIsNotNone(box)
            self.assertGreaterEqual(box[0], 0)
            self.assertLessEqual(box[2], win.header.winfo_width())
        win.toggle_theme()
        self.assertEqual(win.theme, "dark")
        win.toggle_theme()
        self.assertEqual(win.theme, "light")

    def test_dock_pin_open_move_unpin(self):
        from yeephub import gui
        hub, _d, root, win = self._win()
        self.assertIsNone(win.dock_tiles)                 # 還沒釘：顯示提示
        win.cards["magpie"].on_pin()
        win.cards["magictool"].on_pin()
        gui._pump(root)
        self.assertEqual([t.app["id"] for t in win.dock_tiles.items], ["magpie", "magictool"])
        self.assertEqual(win.cards["magpie"].pin_btn.cget("text"), "★")
        win.move_pin("magictool", -1)
        self.assertEqual([t.app["id"] for t in win.dock_tiles.items], ["magictool", "magpie"])
        self.assertEqual(hub.pins(), ["magictool", "magpie"])
        opened = []
        win.open_app = lambda card: opened.append(card.app["id"])
        win.search.set("tallomi")                         # 被搜尋藏起來的也打得開
        gui._pump(root)
        win.dock_open("magpie")
        self.assertEqual(opened, ["magpie"])
        self.assertEqual(win.search.get(), "")
        win.unpin("magpie")
        self.assertEqual([t.app["id"] for t in win.dock_tiles.items], ["magictool"])
        self.assertEqual(win.cards["magpie"].pin_btn.cget("text"), "☆")
        # 釘選的卡片還是在自己的組裡（不再另外有一組「釘選」）
        self.assertNotIn(gui.PINNED, [g for g, _l, _a in win.groups()[0]])

    def test_own_pictures_animated(self):
        from yeephub import demo, gui, media
        hub, d, root, win = self._win()
        gif = demo.demo_gif(os.path.join(d, "pics", "a.gif"), frames=3)
        self.assertIsNone(win.set_header_picture(gif))
        gui._pump(root)
        saved = hub.ui_get("header_pic")
        self.assertTrue(saved.startswith(media.folder(hub.data_dir)))
        pic = win.header_picture()
        self.assertTrue(pic.ok and pic.animated)
        self.assertEqual(len(pic.frames), 3)
        self.assertIsNotNone(win._hdr_anim)
        self.assertEqual(len(win.header.find_withtag("hdrpic")), 1)
        self.assertIsNone(win.set_card_picture("magpie", gif))
        card = win.cards["magpie"]
        card.fit()
        gui._pump(root)
        self.assertIsNotNone(card._anim)
        self.assertTrue(str(card.thumb.cget("image")))
        self.assertIn("用回軟體截圖", [t for t, _f in card.all_more_items()])
        video = os.path.join(d, "pics", "clip.mp4")
        open(video, "wb").close()
        self.assertIn("GIF", win.set_card_picture("magpie", video))
        self.assertIsNone(win.set_card_picture("magpie", None))
        self.assertNotIn("magpie", hub.ui_get("card_pics"))
        self.assertIsNone(win.set_header_picture(None))
        self.assertIsNone(win.header_picture())
        self.assertFalse(os.path.exists(saved))

    def test_island_shows_progress(self):
        from yeephub import gui
        hub, _d, root, win = self._win()
        self.assertEqual(len(win.island.lines), 1)        # 平常：一行總覽
        card = win.cards["magictool"]
        card.busy = True
        card.start_stage("download")
        card.progress("download", 45, 100)
        lines = win.island.lines
        self.assertEqual(lines[0][0], "busy")
        self.assertIn("Magic Tool", lines[0][1])
        self.assertAlmostEqual(lines[0][2], 0.45)
        other = win.cards["magpie"]
        other.busy, other.activity = True, "打開中…"
        win.island_changed()
        self.assertEqual(len(win.island.lines), 2)
        self.assertEqual(win.island.lines[1][2], None)
        win.island._hover(True)
        gui._pump(root)
        self.assertGreater(win.island.height(), win.island.base_h)
        card.set_busy(False)
        other.set_busy(False)
        win.show_flash("Magpie 已在背景打開")
        self.assertEqual(win.island.lines, [("done", "Magpie 已在背景打開", None)])
        win._end_flash()
        self.assertEqual(len(win.island.lines), 1)
        self.assertNotEqual(win.island.lines[0][0], "done")

    def test_old_shortcut_notice(self):
        from yeephub import gui
        hub, _d, root, win = self._win()
        self.assertIsNone(win.check_shortcuts(platform="linux"))   # 只有 Windows 才看
        result = {"old": [("desktop", "C:\\Users\\x\\Desktop\\Yeep Hub.lnk")], "pinned": True, "found": 1}
        win.check_shortcuts(result=result, platform="win32")
        gui._pump(root)
        self.assertTrue(win.notice.winfo_ismapped())
        texts = [str(w.cget("text")) for w in _all(win.notice) if w.winfo_class() == "Label"]
        self.assertTrue(any("重建捷徑" in t for t in texts))
        win.stop_shortcut_nag()
        gui._pump(root)
        self.assertFalse(win.notice.winfo_ismapped())
        self.assertEqual(hub.ui_get("shortcut_nag"), "off")
        win.check_shortcuts(result=result, platform="win32")
        self.assertIsNone(win.notice_state)                # 說了不再提醒就不提醒

    def test_shot_mode_shows_short_paths(self):
        from yeephub import demo, gui
        hub, _d, root, win = self._win()
        hub.folder_alias = demo.short_paths(hub)
        win.refresh_cards()
        gui._pump(root)
        texts = [str(w.cget("text")) for w in _all(win.cards["magictool"]) if w.winfo_class() == "Label"]
        self.assertFalse(any("yeephub-demo" in t for t in texts), texts)
        self.assertFalse(any(":\\" in t for t in texts), texts)                    # v0.52.0：一般使用者的卡片不寫路徑
        hub.owners["magictool"] = {"clone": hub.folder(hub.app("magictool"))}
        win.refresh_cards()
        texts = [str(w.cget("text")) for w in _all(win.cards["magictool"]) if w.winfo_class() == "Label"]
        self.assertFalse(any("yeephub-demo" in t for t in texts), texts)
        menu = [it[0] for it in win.cards["magictool"].more_items() if it and it[0] != "sub"]      # v0.61.0：路徑在「⋯ 更多」
        self.assertFalse(any("yeephub-demo" in t for t in menu), menu)
        self.assertTrue(any("（D:" in t or "（C:" in t for t in menu), menu)


def _all(w):
    for c in w.winfo_children():
        yield c
        yield from _all(c)


if __name__ == "__main__":
    unittest.main()
