"""v0.31.0（使用者 2026-12-22）：確定可以收才顯示能收；收不了就給原因和紀錄，一鍵複製到那個軟體的對話。"""
import time
import unittest

from yeephub import demo, owner

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


def fail_once(hub, aid, lines, key_done=False):
    pend, _ = hub.store.get_cache(aid, "pending")
    from yeephub import receivelog as RL
    why = RL.local_only(RL.diagnose(lines, key_done), pend.get("ci_state"))
    hub.store.section("receive_log").setdefault("items", []).append(
        {"app": aid, "version": pend["version"], "at": time.time(), "done": False, "secs": 30.0,
         "still_pending": True, "why": why, "tail": lines})
    return pend


class HubTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, self.d)
        self.aid = next(a for a, info in self.hub.owners.items() if info
                        and owner.can_receive(self.hub.store.get_cache(a, "pending")[0])[0])

    def test_failed_version_is_not_receivable(self):
        hub, aid = self.hub, self.aid
        self.assertTrue(hub.view(hub.app(aid))["can_receive"])
        self.assertEqual(hub.ask_text(aid), "")                              # 收得了：沒有東西要貼
        pend = fail_once(hub, aid, ["FAILED tests/test_x.py::T::test_a", "3 failed, 400 passed"])
        v = hub.view(hub.app(aid))
        self.assertFalse(v["can_receive"])
        self.assertTrue(v["receive_blocked"])
        self.assertIn("沒收成", v["receive_note"])
        text = hub.ask_text(aid)
        self.assertIn(f"v{pend['version']} 在 Yeep Hub 收不了", text)
        self.assertIn("3 failed", text)                                       # 紀錄附在後面
        self.assertIn("推新的 pending", text)
        row = next(r for r in hub.pending_summary() if r["id"] == aid)
        self.assertFalse(row["can_receive"])
        self.assertIn("沒收成", row["why_not"])
        # Claude 推了新的一版：又可以收
        hub.store.put_cache(aid, "pending", dict(pend, version="99.9.9"))
        self.assertTrue(hub.view(hub.app(aid))["can_receive"])

    def test_retryable_reasons_do_not_block(self):
        hub, aid = self.hub, self.aid
        for lines in (["連不上 GitHub"], ["已取消，沒有改任何檔案。"]):
            hub.store.section("receive_log")["items"] = []
            fail_once(hub, aid, lines)
            v = hub.view(hub.app(aid))
            self.assertTrue(v["can_receive"], lines)
            self.assertFalse(v["receive_blocked"])

    def test_cloud_failure_text(self):
        hub, aid = self.hub, self.aid
        pend, _ = hub.store.get_cache(aid, "pending")
        hub.store.put_cache(aid, "pending", dict(pend, ci_state="failure", ci_text="Windows 沒過"))
        text = hub.ask_text(aid)
        self.assertIn("收不了", text)
        self.assertIn("原因：", text)


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class GuiTest(unittest.TestCase):
    def test_card_and_header(self):
        from yeephub import gui
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        aid = next(a for a, info in hub.owners.items() if info
                   and owner.can_receive(hub.store.get_cache(a, "pending")[0])[0])
        root = tk.Tk()
        win = gui.HubWindow(root, hub)
        self.addCleanup(lambda: (win.close() if not win._closed else None, root.destroy()))
        gui._pump(root, 4)
        ok0, fix0 = win.ready_count()
        card = win.cards[aid]
        self.assertIsNone(card.ask_btn)
        fail_once(hub, aid, ["2 failed, 10 passed"])
        win.refresh_cards()
        gui._pump(root, 3)
        card = win.cards[aid]
        self.assertTrue(card.receive_btn.instate(["disabled"]))
        self.assertIsNotNone(card.ask_btn)
        self.assertEqual(win.ready_count(), (ok0 - 1, fix0 + 1))
        text = card.on_copy_ask()
        self.assertIn("2 failed", text)
        self.assertIn("已複製", card.msg.cget("text"))
        dlg = gui.LogDialog(win, card.app, {"text": "2 failed", "path": d, "at": time.time()}, kind="receive")
        labels = [w.cget("text") for w in gui_all(dlg.top) if isinstance(w, gui.Btn)]
        self.assertIn("還是再收一次", labels)
        dlg.close()


def gui_all(w):
    out = [w]
    for c in w.winfo_children():
        out += gui_all(c)
    return out


if __name__ == "__main__":
    unittest.main()
