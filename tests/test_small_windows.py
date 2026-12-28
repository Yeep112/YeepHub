"""小視窗先講一個重點、細節收起來（v0.68.0，使用者 2026-12-26 選的「小視窗一起換」）：體檢、收更新的清單和進度、檢查、結果。"""
import os
import time
import unittest
from unittest import mock

from tests.helpers import until, write
from yeephub import demo, estimate

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class WordsTest(unittest.TestCase):
    def test_time_says_the_unit_once(self):
        self.assertEqual(estimate.fmt_range(300, 660), "約 5～11 分鐘")
        self.assertEqual(estimate.fmt_range(20, 50), "約 20～50 秒")
        self.assertEqual(estimate.fmt_range(40, 300), "約 40 秒～5 分鐘")
        self.assertEqual(estimate.fmt_range(300, 310), "5 分鐘")
        self.assertEqual(estimate.fmt_range(None, None), "無法估計")

    @unittest.skipUnless(HAVE_TK, "沒有 Tk")
    def test_countdown(self):
        from yeephub.gui_progress import countdown
        self.assertEqual(countdown(300, 60), ("4", "分鐘後好"))
        self.assertEqual(countdown(300, 250), ("1", "分鐘後好"))
        self.assertEqual(countdown(300, 280), ("", "快好了"))
        self.assertEqual(countdown(300, 310), ("", "快好了"))
        self.assertEqual(countdown(300, 400), ("", "比平常久一點，還在跑"))
        self.assertEqual(countdown(None, 60), ("", "正在收"))                              # 第一次收：不亂猜
        self.assertEqual(countdown(300, None), ("", "正在收"))


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class WindowsTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui, wallcheck
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True, home="wall")
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        wallcheck.sized(self.root, self.win, 1100, 760, at="+0+0")
        self.card = self.win.cards["magictool"]

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def fits(self, dlg, *sizes):
        """每種大小都沒有被切掉的字（沒有中文字型的電腦量不準，不量）。"""
        from yeephub import wallcheck
        from yeephub.yeep_core import layoutcheck
        for size in sizes:
            dlg.top.geometry(size)
            self.gui._pump(self.root, 5)
            if wallcheck.has_chinese(self.win):
                self.assertEqual(layoutcheck.audit(dlg.top, size)[0], [], size)

    def buttons(self, top):
        return {str(b.cget("text")): b for b in self.gui._descendants(top) if isinstance(b, self.gui.Btn)}

    def test_nothing_is_cut_at_the_smallest_size(self):
        """縮到最小也沒有被切掉的字（v0.91.0）：最小的寬度跟著螢幕縮放，單獨一行的說明也跟著換行。"""
        w = self.win
        for name in ("open_activity", "open_plugins", "open_health", "open_receive_batch", "open_receive_check", "open_settings"):
            before = set(self.root.winfo_children())
            getattr(w, name)()
            self.gui._pump(self.root, 4)
            top, = [x for x in self.root.winfo_children() if x not in before and isinstance(x, tk.Toplevel)]
            wide, high = top.minsize()
            self.assertGreaterEqual(wide, self.gui.px(w, 420), name)
            top.geometry(f"{wide}x{high}")
            self.gui._pump(self.root, 6)
            lost = [str(p.cget("text"))[:20] for p in self.gui._descendants(top)
                    if isinstance(p, self.gui.Para) and p.winfo_ismapped() and p.cget("text") and p.winfo_reqwidth() > p.winfo_width() + 2]
            self.assertEqual(lost, [], name)
            top.destroy()

    # ---- AI 連線（v0.71.0）----
    def test_ai_window_says_first_whether_claude_can_see(self):
        w, cfg = self.win, os.environ["YEEP_CLAUDE_CONFIG"]                     # 暫存的（tests/__init__.py）；別的測試可能加過
        if os.path.exists(cfg):
            os.remove(cfg)
        w.on_ai()
        dlg = w.ai_dlg
        self.gui._pump(self.root, 4)
        self.assertEqual(dlg.words.cget("text"), "Claude 看不到 Yeep Hub")
        self.assertIn("只有你能打開", dlg.state.cget("text"))
        self.assertFalse(dlg.toggle.on)
        self.assertTrue(dlg.folds["how"])                                      # 還沒連過：怎麼連是打開的
        self.assertFalse(dlg.folds.get("sees") or dlg.folds.get("log"))
        self.assertEqual(len(dlg.radios), 3 if self.hub.ai_owner else 1)       # 不是擁有者的電腦：不列不能選的
        self.fits(dlg, "600x620", "430x400", "820x700")
        dlg.toggle.toggle()                                                    # 開關就是「開啟／中斷」
        self.assertIsNotNone(w.ai)
        self.assertTrue(dlg.toggle.on and self.hub.ui_get("ai_auto"))
        self.assertEqual(dlg.words.cget("text"), "Claude 看得到 Yeep Hub")
        for body in dlg._fold_bodies:
            if not body.winfo_ismapped():
                body.flip()
        self.gui._pump(self.root, 4)
        self.fits(dlg, "600x620", "430x400")
        for word in ("卡片上的數字", "什麼時候打開過", "127.0.0.1", "24 小時"):
            self.assertIn(word, dlg.SEES)                                      # 給什麼、不給什麼，和 docs/隱私.md 說的一樣
        dlg.toggle.toggle()
        self.assertIsNone(w.ai)
        self.assertFalse(dlg.toggle.on or self.hub.ui_get("ai_auto"))
        self.assertTrue(dlg._desktop_checked(None, False, None))
        dlg.close()
        self.assertIsNone(w.ai_dlg)
        w.on_ai()
        self.assertFalse(w.ai_dlg.folds["how"])                                # 加過 Claude Desktop 了：怎麼連收起來
        w.ai_dlg.close()

    # ---- 體檢 ----
    def test_health_says_how_many_first_and_folds_the_rest(self):
        dlg = self.win.open_health()
        self.gui._pump(self.root, 4)
        self.assertEqual(dlg.num.cget("text"), str(len(dlg.issues)))
        self.assertIn("件事要你看", dlg.words.cget("text"))
        box = dlg._fold_bodies[0]
        self.assertFalse(box.winfo_ismapped())                                             # 正常的、紀錄、整理空間平常收著
        self.fits(dlg, "600x500", "400x420")
        box.head.event_generate("<ButtonRelease-1>")                                        # 點整列打開
        self.gui._pump(self.root, 4)
        self.assertTrue(box.winfo_ismapped())
        self.assertIn("整理空間", self.buttons(box))
        self.fits(dlg, "600x700", "400x420")
        dlg.show()                                                                          # 重新檢查：打開的還是打開
        self.gui._pump(self.root, 4)
        self.assertTrue(dlg._fold_bodies[0].winfo_ismapped())
        dlg._fold_bodies[0].flip()
        self.gui._pump(self.root, 3)
        self.assertFalse(dlg._fold_bodies[0].winfo_ismapped())
        self.assertEqual(len(dlg._fold_bodies), 1)
        dlg.close()

    def test_health_when_everything_is_fine(self):
        with mock.patch.object(self.hub, "health", return_value=[]):
            dlg = self.win.open_health()
            self.assertEqual((dlg.num.cget("text"), dlg.words.cget("text")), ("", "都好，沒有要你處理的"))
            self.assertIn("準備換電腦…", self.buttons(dlg.top))                             # 還沒有搬家檔：放在「有空的時候」，不算有問題
            folded = [str(w.cget("text")) for w in self.gui._descendants(dlg._fold_bodies[0]) if "text" in w.keys()]
            self.assertFalse([x for x in folded if "搬家檔" in x])
            dlg.close()

    # ---- 收更新的清單 ----
    def test_receive_list_says_what_is_new(self):
        dlg = self.win.open_receive_batch()
        texts = "\n".join(str(w.cget("text")) for w in self.gui._descendants(dlg.top) if "text" in w.keys())
        self.assertIn("示範：卡片換新樣子、修好一個問題", texts)
        self.assertNotIn("選了", texts)
        self.fits(dlg, "640x560", "420x420")
        dlg.close()

    # ---- 收更新的進度 ----
    def receiving(self, line="3/4 在這台電腦測試…", ago=150):
        from yeephub import receivelog as RL
        c = self.card
        write(RL.tail_path("magictool"), "1/4 抓 GitHub 上的 pending…\n3/4 在這台電腦測試…\n")
        c.busy, c.bg_receiving, c.recv_t0, c.recv_line = True, True, time.time() - ago, line
        c.recv_step(line)
        with mock.patch.object(type(c), "receive_expected", return_value=390):
            return c.on_receive_progress()

    def test_progress_says_how_long_and_hides_the_log(self):
        with mock.patch.object(type(self.card), "receive_expected", return_value=390):
            dlg = self.receiving()
            self.gui._pump(self.root, 4)
            self.assertEqual((dlg.num.cget("text"), dlg.words.cget("text")), ("4", "分鐘後好"))
            self.assertEqual(dlg.step.cget("text"), "在這台電腦測試")
            self.assertIn("第 3／4 步", dlg.small.cget("text"))
            self.assertEqual(dlg.art.photo.width(), dlg.top.winfo_width())                  # 上面是那個軟體的封面
            self.assertFalse(dlg.txt.winfo_ismapped())
            self.fits(dlg, "540x420", "380x460")
            tall = dlg.top.winfo_height()
            dlg.more_btn.invoke()
            self.gui._pump(self.root, 5)
            self.assertTrue(dlg.txt.winfo_ismapped())
            self.assertGreater(dlg.top.winfo_height(), tall)
            self.assertIn("3/4", dlg.txt.get("1.0", "end"))
            self.assertNotIn("再收一次", self.buttons(dlg.top))                             # 還在收：沒有「再收一次」
            dlg.more_btn.invoke()
            self.gui._pump(self.root, 4)
            self.assertFalse(dlg.txt.winfo_ismapped())
            dlg.close()

    def test_progress_ends_with_the_result(self):
        c = self.card
        dlg = self.receiving()
        c.busy = c.bg_receiving = False
        self.win.recv_done["magictool"] = {"version": "1.1.2", "secs": 252}
        dlg.sync()
        self.assertEqual((dlg.num.cget("text"), dlg.words.cget("text"), dlg.step.cget("text")), ("", "收好了", "已經發佈"))
        self.assertIn("4 分鐘", dlg.small.cget("text"))
        self.assertEqual(dlg.main_btn.cget("text"), "關閉")
        dlg.main_btn.invoke()
        self.assertFalse(self.win.log_dlgs)
        self.win.recv_done.clear()
        dlg = self.receiving()
        c.busy = c.bg_receiving = False
        why = {"title": "這台電腦上的測試沒過", "next": "貼給 Magic Tool 的對話"}
        with mock.patch.object(self.hub, "last_receive", return_value={"done": False, "version": "1.1.2", "why": why}):
            dlg.sync()
        self.assertEqual((dlg.words.cget("text"), dlg.step.cget("text"), dlg.small.cget("text")), ("沒有發佈", why["title"], why["next"]))
        self.assertIn("複製給 Claude", self.buttons(dlg.btns))
        self.fits(dlg, "540x420", "380x460")
        dlg.close()

    def test_finished_leads_to_what_is_new(self):
        """收好了：接著看這次多了什麼（v0.81.0）——進度視窗、右邊那一格都有。"""
        c, hub = self.card, self.hub
        pub, _ = hub.store.get_cache("magictool", "published")
        hub.store.put_cache("magictool", "published", dict(pub, version="0.9.0", notes=["圖變大了：左邊收得起來"], history=[]))
        dlg = self.receiving()
        self.assertNotIn(dlg.news_btn, dlg.btns.items)
        c.busy = c.bg_receiving = False
        hub.store.put_cache("magictool", "pending", None)                                    # 收好了：沒有待收的了
        self.win.recv_done["magictool"] = {"version": "0.9.0", "secs": 252, "h": 0, "window": False, "t": time.time()}
        for _ in range(2):
            dlg.sync()
        self.assertEqual(dlg.btns.items.count(dlg.news_btn), 1)
        self.fits(dlg, "540x420", "380x460")
        dlg.news_btn.invoke()
        self.assertEqual((self.win.notes_dlg.aid, self.win.notes_dlg.kind), ("magictool", "now"))
        self.win.notes_dlg.close()
        dlg.close()

    def test_call_me_when_done_even_if_the_window_is_open(self):
        win, c, said = self.win, self.card, []
        win.notify = lambda title, text, **kw: said.append(text)
        self.hub.receive = lambda aid, **kw: (True, 3.0)
        with mock.patch.object(self.hub, "receive_in_background", return_value=(True, "")):
            for ask in (False, True):
                if ask:
                    win.call_me.add("magictool")                                            # 進度視窗的「縮到背景，好了再叫我」
                win._run_receive(c)
                self.assertTrue(until(self.root, lambda: not c.busy))
                self.assertEqual(len(said), int(ask), said)
        self.assertFalse(win.call_me)
        dlg = self.receiving()
        dlg.main_btn.invoke()
        self.assertEqual(win.call_me, {"magictool"})
        self.assertFalse(win.log_dlgs)
        c.busy = c.bg_receiving = False

    def test_picture_follows_the_width_and_old_files_are_not_needed(self):
        dlg = self.receiving()
        dlg.top.geometry("700x480")
        self.gui._pump(self.root, 5)
        self.assertEqual(dlg.art.photo.width(), dlg.top.winfo_width())
        dlg.info["path"] = os.path.join(self.d, "沒有這個檔.txt")                             # 紀錄檔還沒出現：畫面照樣有
        dlg.top.after_cancel(dlg._live_job)
        dlg._live_tick()
        self.assertTrue(dlg.words.cget("text"))
        dlg.close()
        self.card.busy = self.card.bg_receiving = False


if __name__ == "__main__":
    unittest.main()
