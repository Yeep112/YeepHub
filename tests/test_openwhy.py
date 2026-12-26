"""軟體一打開就關掉：白話說為什麼（v0.86.0）、紀錄視窗先講怎麼了。"""
import os
import re
import time
import unittest
from unittest import mock

from tests.helpers import until, write
from yeephub import demo, openwhy, receivelog as RL

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

TRACE = "Traceback (most recent call last):\n  File \"launcher.py\", line 12, in <module>\n    import qcodes\nModuleNotFoundError: No module named 'qcodes'\n"


class WhyTest(unittest.TestCase):
    CASES = [(TRACE, "少了它要用的套件 qcodes"),
             (" Python was found, but it is missing required packages:\n Required: numpy, scipy, matplotlib (and tkinter, included with Python).", "Python 有了，但少了它要用的套件"),
             ("  No usable Python was found on this computer.\n Search details were written to:", "這台電腦沒有可以用的 Python"),
             (" [ERROR] Python not found. Install Python (python.org) or Anaconda first.", "這台電腦沒有 Python"),
             ("ModuleNotFoundError: No module named '_tkinter'", "這台電腦的 Python 沒有畫面用的元件（tkinter）"),
             ("ImportError: DLL load failed while importing _multiarray_umath: 找不到指定的模組。", "有一個套件裝壞了，或跟別的套件版本不合"),
             ("ImportError: cannot import name 'QtCore' from 'PyQt5'", "套件的版本不合，裡面沒有它要用的 QtCore"),
             ("python: can't open file 'D:\\\\x\\\\a.py': [Errno 2] No such file or directory", "啟動要用的檔案不見了"),
             ("FileNotFoundError: [WinError 2] 系統找不到指定的檔案。: 'C:\\\\x\\\\cfg.json'", "找不到它要用的檔案"),
             ("OSError: [WinError 10048] 一次只能用一個通訊端位址", "它可能已經開著了"),
             ("PermissionError: [WinError 32] 程序無法存取檔案", "它要用的檔案正被別的程式開著"),
             ("PermissionError: [WinError 5] 存取被拒。", "沒有權限讀寫它的檔案"),
             ("sqlite3.OperationalError: database is locked", "它要用的檔案正被別的程式開著"),
             ("OSError: [Errno 28] No space left on device", "磁碟滿了"),
             ("json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)", "有一個設定檔壞掉了，讀不懂"),
             ("TypeError: unsupported operand type(s) for |: 'type' and 'NoneType'", "這台電腦的 Python 可能太舊，看不懂它的寫法"),
             ("_tkinter.TclError: couldn't connect to display", "它的視窗畫不出來")]

    def test_common_reasons(self):
        for text, title in self.CASES:
            with self.subTest(text[:40]):
                got = openwhy.explain(text)
                self.assertEqual(got["title"], title)
                self.assertTrue(got["next"])
                self.assertNotIn("{", got["title"] + got["next"])
                self.assertEqual(got["act"] == "copy", "給 Claude 看" in got["next"])                    # 自己弄得好的先寫「再開一次」

    def test_only_the_last_error_counts(self):
        """前面印過、已經處理好的錯誤不是這次關掉的原因：認不出來就老實說，不要亂猜。"""
        got = openwhy.explain(TRACE + "改用別的方法\nValueError: bad value 3\n")
        self.assertEqual((got["title"], got["error"]), ("", "ValueError: bad value 3"))
        for text in ("", None, "開好了\n"):
            self.assertEqual(openwhy.explain(text)["title"], "")

    def test_who_to_send_it_to(self):
        self.assertIn("給 Claude 看", openwhy.explain(TRACE)["next"])
        self.assertIn("傳給作者", openwhy.explain(TRACE, owner=False)["next"])
        for _pat, title, nxt in openwhy.REASONS:                                 # 給沒寫過程式的人看的
            for bad in ("Traceback", "Exception", "import", "module"):
                self.assertNotIn(bad, title + nxt)

    def test_copy_hides_private_paths(self):
        text = openwhy.for_claude("Inspectr", "1.6.4", "2026-12-27 04:40　python launcher.pyw\n資料夾：C:\\Users\\某某人\\inspectr-launcher", "File \"C:\\Users\\某某人\\x.py\"\n" + TRACE)
        self.assertIn("Inspectr v1.6.4 一打開就關掉：少了它要用的套件 qcodes", text)
        self.assertIn("No module named 'qcodes'", text)
        self.assertNotIn("某某人", text)
        self.assertNotIn("C:\\Users", text)


class _Window(unittest.TestCase):
    OWNER = True

    def setUp(self):
        from yeephub import gui, wallcheck
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=self.OWNER, home="wall")
        self.addCleanup(demo.cleanup, self.d)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        self.addCleanup(lambda: (self.win.close(), self.root.destroy()))
        wallcheck.sized(self.root, self.win, 1100, 760, at="+0+0")

    def pump(self, n=5):
        self.gui._pump(self.root, n)

    def buttons(self, top):
        return [str(b.cget("text")) for b in self.gui._descendants(top) if isinstance(b, self.gui.Btn)]

    def press(self, dlg, text):
        next(b for b in self.gui._descendants(dlg.top) if isinstance(b, self.gui.Btn) and str(b.cget("text")) == text).invoke()

    def fits(self, dlg):
        from yeephub import wallcheck
        from yeephub.yeep_core import layoutcheck
        if wallcheck.has_chinese(self.win):
            for size in ("440x360", "680x620", "900x480"):
                dlg.top.geometry(size)
                self.pump()
                self.assertEqual(layoutcheck.audit(dlg.top, size)[0], [], size)

    def broken(self, aid="inspectr", text=TRACE):
        """這個軟體一打開就關掉，印了 text。"""
        log = self.hub.log_path(aid)
        write(log, text)
        write(log + ".info", "2026-12-27 04:40　python launcher.pyw\n資料夾：…\\inspectr-launcher")
        self.win.q.put(("openfail", self.win.cards[aid], 1, log))
        self.assertTrue(until(self.root, lambda: self.win.cards[aid].fail, 5))
        self.pump()
        return self.win.cards[aid]


@unittest.skipUnless(HAVE_TK, "這台沒有畫面")
class RecordWindowTest(_Window):
    def test_the_right_side_says_why(self):
        card = self.broken()
        w = self.win
        w._drop_note("inspectr")
        w.wall_sync()
        self.pump()
        self.assertIn("一打開就關掉了：少了它要用的套件qcodes。", re.sub(r"\s", "", "".join(self.gui._all_text(w.side))))
        w.show_detail("inspectr")
        self.pump()
        text = re.sub(r"\s", "", "".join(self.gui._all_text(card)))
        self.assertIn("少了它要用的套件qcodes", text)
        self.assertNotIn("Traceback", text)                                        # 英文的原文在「看紀錄」

    def test_open_record_says_what_to_do_first(self):
        card = self.broken()
        dlg = card.on_show_log()
        self.pump()
        self.assertEqual((dlg.words.cget("text"), dlg.why_lbl.cget("text")), ("Inspectr 沒有開起來", "少了它要用的套件 qcodes"))
        self.assertEqual(self.buttons(dlg.acts), ["複製給 Claude", "再開一次", "用一般視窗開"])
        self.assertIn("Traceback", dlg.txt.get("1.0", "end"))
        self.fits(dlg)
        self.press(dlg, "複製給 Claude")
        self.assertIn("已複製", dlg.note.cget("text"))
        self.assertEqual(dlg.copy_btn.cget("text"), "已複製 ✓")
        self.assertIn("少了它要用的套件 qcodes", self.root.clipboard_get())
        with mock.patch.object(self.win, "open_app") as go:
            self.press(dlg, "再開一次")
        self.assertIs(go.call_args[0][0], self.win.cards["inspectr"])
        self.assertFalse(self.win.log_dlgs)

    def test_try_again_first_when_you_can_fix_it(self):
        dlg = self.broken(text="PermissionError: [WinError 32] 程序無法存取檔案\n").on_show_log()
        self.pump()
        self.assertEqual(self.buttons(dlg.acts)[:2], ["再開一次", "複製給 Claude"])
        dlg.close()

    def test_open_in_a_window_first_when_it_wants_to_ask(self):
        """LowTempAnalysis、Magic Tool 少了套件會問要不要裝，在背景開沒有人能回答：先寫「用一般視窗開」。"""
        dlg = self.broken(text="Python was found, but it is missing required packages:\n").on_show_log()
        self.pump()
        self.assertEqual(self.buttons(dlg.acts)[0], "用一般視窗開")
        self.assertIn("用一般視窗開", dlg.next_lbl.cget("text"))
        dlg.close()

    def test_nothing_wrong(self):
        """好好的時候：只是看紀錄，沒有紅字、沒有叫你做什麼；什麼都沒印就不留一大塊空的框。"""
        log = self.hub.log_path("magictool")
        write(log, "")
        dlg = self.win.cards["magictool"].on_show_log()
        self.pump()
        self.assertEqual(dlg.words.cget("text"), "上次打開的時候")
        self.assertIsNone(dlg.why_lbl)
        self.assertFalse(dlg.box.winfo_ismapped())
        self.assertIn("沒有印出任何文字", dlg.note.cget("text"))
        self.assertNotIn("複製給 Claude", self.buttons(dlg.top))
        dlg.close()

    def test_short_records_make_a_short_window(self):
        write(self.hub.log_path("magictool"), "開好了\n")
        self.win.remember_in_demo = True
        dlg = self.win.cards["magictool"].on_show_log()
        self.pump()
        low, tall = dlg.top.winfo_height(), self.gui.px(self.win, dlg.HEIGHT)
        self.assertLess(low, tall)
        dlg.close()
        self.assertGreater(self.gui.parse_geometry(self.hub.ui_get("dlg_geo")["log_open"])[1], low)     # 自己縮矮的不記
        write(self.hub.log_path("magictool"), "一行\n" * 200)
        dlg = self.win.cards["magictool"].on_show_log()
        self.pump()
        self.assertGreater(dlg.top.winfo_height(), low)
        dlg.find.set("一行")
        self.assertIn("找到 200 處", dlg.note.cget("text"))
        dlg.find.set("")
        self.assertFalse(dlg.note.winfo_manager())
        dlg.close()


@unittest.skipUnless(HAVE_TK, "這台沒有畫面")
class RecordWindowUserTest(_Window):
    """一般使用者：一樣說為什麼，叫他傳給作者。"""
    OWNER = False

    def test_send_it_to_the_author(self):
        dlg = self.broken().on_show_log()
        self.pump()
        self.assertEqual(dlg.why_lbl.cget("text"), "少了它要用的套件 qcodes")
        self.assertIn("傳給作者", dlg.next_lbl.cget("text"))
        self.assertEqual(self.buttons(dlg.acts)[0], "複製給作者")
        self.assertNotIn("Claude", " ".join(self.gui._all_text(dlg.hd)))
        dlg.close()


@unittest.skipUnless(HAVE_TK, "這台沒有畫面")
class ReceiveRecordTest(_Window):
    def put(self, lines, done=False):
        v = (self.win.cards["magictool"].v.get("pending") or {}).get("version")
        self.hub.store.section("receive_log").setdefault("items", []).append(
            {"app": "magictool", "version": v, "at": time.time() - 300, "secs": 262, "done": done, "still_pending": not done, "why": RL.diagnose(lines, done), "tail": lines})
        if done:
            self.hub.store.put_cache("magictool", "pending", None)
        self.win.refresh_cards()
        self.pump()
        return v, self.win.cards["magictool"]

    def test_failed_receive(self):
        v, card = self.put(["3/4 在這台電腦測試…", "FAILED (failures=1)", "⚠ 測試沒有全部通過，所以沒有發佈。"])
        dlg = card.on_receive_log()
        self.pump()
        self.assertEqual((dlg.words.cget("text"), dlg.why_lbl.cget("text")), (f"v{v} 沒有收成", "這台電腦上的測試沒過"))
        self.assertIn("花了 4 分鐘", dlg.head_lbl.cget("text"))
        self.assertEqual(self.buttons(dlg.acts)[0], "複製給 Claude")
        self.fits(dlg)
        self.press(dlg, "複製給 Claude")
        self.assertIn("收更新最後", self.root.clipboard_get())
        self.press(dlg, "複製全部")
        self.assertIn("這台電腦上的測試沒過", self.root.clipboard_get())
        dlg.close()

    def test_try_again_comes_first_when_that_is_the_fix(self):
        _v, card = self.put(["連不上 GitHub：timed out"])
        dlg = card.on_receive_log()
        self.pump()
        self.assertEqual(self.buttons(dlg.acts), ["再收一次", "複製給 Claude"])
        with mock.patch.object(self.win, "start_receive") as go:
            self.press(dlg, "再收一次")
        self.assertIs(go.call_args[0][0], self.win.cards["magictool"])

    def test_done(self):
        v, card = self.put(["4/4 發佈…", "✓ 已發佈"], done=True)
        dlg = card.on_receive_log()
        self.pump()
        self.assertEqual(dlg.words.cget("text"), f"v{v} 收好了")
        self.assertNotIn("複製給 Claude", self.buttons(dlg.top))
        dlg.close()

    def test_yeephub_errors(self):
        path = self.hub.error_log_path()
        dlg = self.win.open_error_log()
        self.pump()
        self.assertEqual(dlg.words.cget("text"), "沒有錯誤紀錄")
        self.assertEqual(self.buttons(dlg.top), ["打開紀錄資料夾", "關閉"])
        self.fits(dlg)
        dlg.close()
        write(path, "=== 2026-12-27 ===\nFile \"C:\\Users\\某某人\\gui.py\"\nValueError: x\n")
        dlg = self.win.open_error_log()
        self.pump()
        self.press(dlg, "複製給 Claude")
        self.assertIn("ValueError: x", self.root.clipboard_get())
        self.assertNotIn("某某人", self.root.clipboard_get())
        dlg.close()
        os.remove(path)


if __name__ == "__main__":
    unittest.main()
