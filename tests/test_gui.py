"""畫面測試：要有螢幕（Windows / Mac 本來就有；Linux 用 xvfb-run）。沒有螢幕就略過。"""
import os
import unittest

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
        problems = gui.selftest(shots)
        self.assertEqual(problems, [], "\n".join(problems))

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
                self.assertIn("略過這一版", joined)
                self.assertIn("稍後", joined)
                self.assertIn("前往 Tallomi 網站", joined)
                self.assertIn("iPhone 捷徑", joined)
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
                btns = [w for w in _all(card) if isinstance(w, ttk.Button) and str(w.cget("text")) == "收更新"]
                if pend.get("ci_state") == "failure":
                    self.assertTrue(btns and btns[0].instate(["disabled"]), aid)
                elif pend.get("ci_state") == "success":
                    self.assertTrue(btns and not btns[0].instate(["disabled"]), aid)
            win.close()
        finally:
            root.destroy()
            demo.cleanup(d)


def _all(w):
    for c in w.winfo_children():
        yield c
        yield from _all(c)


if __name__ == "__main__":
    unittest.main()
