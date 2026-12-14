"""v0.10.0：拖曳改大小不卡、收更新沒發佈的原因（收更新視窗最後幾行、白話原因和下一步、看紀錄、再收一次）、
這台電腦比已發佈的新、一個一個收的總結、等最久的排前面、AI 看得到原因、Claude Desktop 的設定不被蓋掉、
「有新版」列的一句話重點、這週小結。"""
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

from tests.helpers import tempdir, write
from yeephub import demo, owner, receivelog as RL

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class DiagnoseTest(unittest.TestCase):
    """各軟體收更新的訊息 → 白話原因和下一步。"""

    CASES = [
        (["⚠ 測試沒有全部通過，所以沒有發佈，網站沒有更新。"], "tests"),
        (["FAILED tests/test_x.py::test_a - AssertionError", "1 failed, 300 passed"], "tests"),
        (["⚠ 雲端測試還在跑，跑完之前不能收"], "cloud_wait"),
        (["雲端測試沒有通過（Windows）"], "cloud_fail"),
        (["pending 沒有接在最新的 main 後面（main 多了簽章 commit）"], "diverged"),
        (["版本沒有比 main 新：v0.9.0 已經發佈過了"], "version"),
        (["請跟 Claude 說一聲（可以把這個畫面截圖），它會改成新的版本號重新放上 pending。"], "version"),
        (["⚠ 這些檔案在你的電腦上已經跟 Claude 拿到的版本不一樣（你可能另外改過），為了不蓋掉你的修改，先停下來："], "changed"),
        (["已取消，沒有改任何檔案。"], "cancel"),
        (["urllib.error.URLError: <urlopen error [Errno 11001] getaddrinfo failed>"], "network"),
        (["GitHub 查詢次數用完了，19:05 恢復"], "rate"),
        (["這台電腦沒有 pytest，不能先測試，所以不發佈。"], "missing"),
        (["Yeep Hub 正在收 Magic Tool v0.64.0（19:01 開始）：等它跑完再收"], "busy"),
        (["沒有待收的版本"], "nothing"),
        (["一些看不懂的字"], "unknown"),
        (["(console_tail: The handle is invalid.)"], "no_tail"),
        ([], "no_tail"),
    ]

    def test_cases(self):
        for lines, key in self.CASES:
            why = RL.diagnose(lines, published=False)
            self.assertEqual(why["key"], key, lines)
            self.assertTrue(why["title"] and why["next"], lines)
            self.assertIn(why["action"], ("retry", "log", "wait", "claude"))
        self.assertIsNone(RL.diagnose(["1 failed"], published=True))    # 發佈了就沒有原因
        self.assertIn("：", RL.describe(RL.diagnose(["已取消"])))

    def test_read_tail_bom_crlf_and_limits(self):
        with tempdir() as d:
            p = os.path.join(d, "t.txt")
            with open(p, "wb") as f:
                f.write("\ufeff".encode("utf-8") + "\r\n".join(f"第 {i} 行" for i in range(100)).encode("utf-8")
                        + b"\r\n\r\n")
            lines = RL.read_tail("x", path=p)
            self.assertEqual(len(lines), RL.TAIL_LINES)
            self.assertEqual(lines[-1], "第 99 行")
            self.assertFalse(lines[0].startswith("\ufeff"))
            self.assertEqual(RL.read_tail("x", path=os.path.join(d, "沒有.txt")), [])
            with open(p, "w", encoding="utf-8") as f:
                f.write("x" * 50000)
            self.assertLessEqual(sum(len(x) for x in RL.read_tail("x", path=p)), RL.TAIL_BYTES)

    def test_tail_path_is_in_data_dir(self):
        p = RL.tail_path("magic tool/../x")
        self.assertTrue(p.startswith(RL.logs_dir()))
        self.assertNotIn("..", os.path.basename(p))


class ReceiveCommandTest(unittest.TestCase):
    def test_windows_command_saves_tail_without_bat_args(self):
        info = {"clone": "D:\\X", "receive": "D:\\X\\收更新.bat"}
        log = "C:\\Users\\U\\AppData\\Local\\YeepHub\\logs\\receive-x.txt"
        for auto in (False, True):
            cmd, extra = owner.receive_command(info, "win32", auto_close=auto, log=log)
            self.assertTrue(cmd.startswith('cmd /d /s /c "call "D:\\X\\收更新.bat" & powershell '), cmd)
            self.assertIn(f'-File "{owner.CONSOLE_TAIL}" -Out "{log}" 2>nul & echo. & echo ', cmd)
            self.assertTrue(extra["creationflags"] & owner.CREATE_NEW_CONSOLE)
        # 沒給 log：跟以前一模一樣（測試 test_launch 也檢查）
        cmd, _ = owner.receive_command(info, "win32")
        self.assertNotIn("powershell", cmd)
        # Mac、Linux 不變（存不到）
        self.assertEqual(owner.receive_command(info, "darwin", log=log)[0][-1], info["receive"])

    def test_console_tail_script_is_ascii(self):
        """Windows PowerShell 5 讀沒有 BOM 的 .ps1 用系統編碼：只能放 ASCII。"""
        with open(owner.CONSOLE_TAIL, "rb") as f:
            data = f.read()
        data.decode("ascii")
        self.assertIn(b"GetBufferContents", data)
        self.assertIn(b"exit 0", data)

    @unittest.skipUnless(sys.platform.startswith("win") and shutil.which("powershell"), "要真的 Windows")
    def test_real_console_tail(self):
        """真的開一個新的主控台視窗跑假的收更新，看最後幾行有沒有存下來（中文也要對）。"""
        with tempdir() as d:
            bat = os.path.join(d, "收更新.bat")
            # bat 只放 ASCII（中文 bat 在不同的 chcp 下 cmd 會讀錯行：使用者電腦上「測測」被當成指令）；
            # 中文交給 Python 印（主控台用 Unicode 寫，跟哪個 code page 無關）
            zh = "\\u6e2c\\u8a66\\u6c92\\u6709\\u5168\\u90e8\\u901a\\u904e"          # 測試沒有全部通過
            twin = "\\u6e2c\\u6e2c AA"                                         # 測測 AA
            with open(bat, "w", encoding="ascii", newline="\r\n") as f:
                f.write(f'@echo off\necho line-one\n"{sys.executable}" -c "print(\'{zh}\')"\n'
                        f'"{sys.executable}" -c "print(\'{twin}\')"\necho last-line\n')
            log = os.path.join(d, "logs", "receive-test.txt")
            cmd, extra = owner.receive_command({"clone": d, "receive": bat}, auto_close=True, log=log)
            # 不給 stdin／stdout：給了任何一個，Python 會把沒給的接到測試自己的輸出（不是新的主控台），畫面上就沒有字。
            # 跟 Yeep Hub 一樣什麼都不給；auto_close 的 timeout 20 秒後自己關。
            p = subprocess.Popen(cmd, cwd=d, **extra)
            p.wait(timeout=180)
            lines = RL.read_tail("test", path=log)
            text = "\n".join(lines)
            self.assertIn("line-one", text)
            self.assertIn("last-line", text)
            self.assertIn("測試沒有全部通過", text)
            self.assertIn("測測 AA", text)                  # 真的兩個一樣的字不會被當成重複拿掉
            self.assertEqual(RL.diagnose(lines)["key"], "tests")


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class V0100GuiTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.hub.online = lambda probe=None: True
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.d)

    def _wait(self, secs=0.4):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def _labels(self, w):
        return "\n".join(x.cget("text") for x in self.gui._descendants(w) if x.winfo_class() == "Label")

    # ---- 拖曳改大小 ----
    def test_drag_resize_defers_until_settled(self):
        win = self.win
        self.assertIn("if {\"%W\" eq \".\"}", self.root.bind("<Configure>"))    # 只聽視窗本身
        win._live = True
        win.settle()
        win._last_resize_t = 0.0                            # 很久沒改大小了（Mac 開視窗後還會來幾個改大小的事件）
        win._note_resize(1000, 700)
        self.assertFalse(win.resizing)                     # 第一下（最大化、還原）馬上照常重排
        win._note_resize(1010, 700)
        self.assertTrue(win.resizing)                      # 連續改 → 拖曳中
        card = next(iter(win.cards.values()))
        card._fit_job = None
        card.queue_fit()
        self.assertIsNone(card._fit_job)                   # 換行、換截圖先記著
        self.assertIn(("fit", id(card)), win._deferred)
        if win._layout_job:                                # Mac：開視窗時排著的那一次還沒跑
            self.root.after_cancel(win._layout_job)
            win._layout_job = None
        win._queue_layout()
        self.assertIn("layout", win._deferred)
        win.settle()
        self.assertFalse(win.resizing)
        self.assertEqual(win._deferred, {})
        self.assertIsNotNone(card._fit_job)                # 停下來才做一次
        self._wait(0.1)

    def test_drag_resize_settles_by_itself(self):
        win = self.win
        win._live = True
        win._note_resize(900, 700)
        win._note_resize(905, 700)
        self.assertTrue(win.resizing)
        self._wait(self.gui.RESIZE_SETTLE_MS / 1000 + 0.3)
        self.assertFalse(win.resizing)

    def test_opening_window_is_not_a_drag(self):
        """剛打開的前 1.5 秒：開視窗時連續改好幾次大小，不算拖曳（測試、自我測試馬上量排版也對）。
        （不直接看 _live：電腦忙的時候開視窗本身就超過 1.5 秒，使用者電腦收更新時就是這樣）"""
        self.win._live = False
        self.win.resizing = False
        self.win._note_resize(800, 600)
        self.win._note_resize(810, 600)
        self.assertFalse(self.win.resizing)

    def test_band_stretches_without_redrawing(self):
        card = next(iter(self.win.cards.values()))
        c = card.band
        card._band_key, card._band_w = None, 0
        card.draw_band()
        n = len(c.find_all())
        self.assertGreater(n, 10)
        first = c.find_all()
        w0 = card._band_w
        with mock.patch.object(c, "winfo_width", return_value=w0 + 200):
            card.draw_band()
        self.assertEqual(c.find_all(), first)              # 同一批方塊，只拉長
        self.assertEqual(card._band_w, w0 + 200)
        card.busy, card.stage, card.stage_pct = True, "download", 30
        card.draw_band()
        self.assertNotEqual(c.find_all(), first)           # 進度變了 → 重畫

    def test_dock_tile_width_estimate_matches_tk(self):
        for tiles in self.win.shelf_tiles.values():
            for tile in tiles:
                self.assertLessEqual(abs(tile.est_width() - tile.winfo_reqwidth()), 2, tile.app["id"])

    # ---- 收更新沒發佈的原因 ----
    def _fail_receive(self, aid, lines):
        info = self.hub.owners[aid]

        def popen(cmd, cwd=None, **kw):
            write(RL.tail_path(aid), "\r\n".join(lines))          # 收更新視窗最後幾行（Windows 上是 console_tail.ps1 寫的）

            class P:
                def wait(self):
                    return 1
            return P()
        with mock.patch.object(self.hub, "refresh", return_value=None):
            return self.hub.receive(aid, popen=popen), info

    def test_failed_receive_reason_on_card_and_log(self):
        hub, win = self.hub, self.win
        aid = next(c.app["id"] for c in win.receive_cards() if c.v.get("can_receive"))
        (done, _secs), _info = self._fail_receive(aid, ["跑測試…", "1 failed, 200 passed", "⚠ 測試沒有全部通過，所以沒有發佈。"])
        self.assertFalse(done)
        last = hub.last_receive(aid)
        self.assertEqual(last["why"]["key"], "tests")
        self.assertIn("測試沒有全部通過", "\n".join(last["tail"]))
        v = hub.view(hub.app(aid))
        self.assertEqual(v["receive_fail"]["why"]["key"], "tests")
        card = win.cards[aid]
        card.refresh(v)
        text = self._labels(card)
        self.assertIn("沒有發佈：這台電腦上的測試沒過", text)
        self.assertIn("下一步：", text)
        self.assertEqual(card.receive_btn.cget("text"), "再收一次")
        self.assertIsNotNone(card.receive_log_btn)
        dlg = card.on_receive_log()
        self.assertIn("測試沒有全部通過", dlg.txt.get("1.0", "end"))
        self.assertIn("下一步", self._labels(dlg.top))
        dlg.close()
        ev = hub.events(aid, kinds=("receive",))[0]
        self.assertIn("沒有發佈（這台電腦上的測試沒過）", ev["text"])
        # Claude 推了新的一版：舊的原因不再顯示
        pend, _ = hub.store.get_cache(aid, "pending")
        hub.store.put_cache(aid, "pending", dict(pend, version="99.0.0"))
        self.assertIsNone(hub.view(hub.app(aid))["receive_fail"])

    def test_ai_sees_reason_and_tail(self):
        from yeephub.ai import tools as TL
        aid = next(c.app["id"] for c in self.win.receive_cards() if c.v.get("can_receive"))
        self._fail_receive(aid, ["pending 沒有接在最新的 main 後面"])

        class Ctx:
            win, hub = self.win, self.hub

            @staticmethod
            def main(fn, timeout=60):
                return fn()
        rows = json.loads(TL.t_receive_log(Ctx, {"app_id": aid})[0]["text"])
        self.assertEqual(rows[-1]["reason"], "待收的版本沒有接在最新的 main 後面")
        self.assertIn("Claude", rows[-1]["next_step"])
        tail = TL.t_receive_tail(Ctx, {"app_id": aid})[0]["text"]
        self.assertIn("沒有接在最新的 main", tail)
        self.assertEqual(TL.TOOLS["get_receive_tail"]["perm"], "read")
        st = TL.app_state(self.win, self.hub.app(aid))
        self.assertEqual(st["last_receive_failed"]["reason"], "待收的版本沒有接在最新的 main 後面")

    def test_card_says_files_newer_than_published(self):
        hub, win = self.hub, self.win
        card = next(c for c in win.cards.values() if c.app.get("role") != "hub" and c.v.get("is_installed")
                    and not c.v.get("website_only"))
        v = dict(card.v, installed="99.9.9", is_installed=True,
                 published=dict(card.v.get("published") or {}, version="1.0.0"))
        card.refresh(v)
        self.assertIn("這台電腦有新版 v99.9.9，但還沒發佈", self._labels(card))
        self.assertIn("同事拿不到", self._labels(card))

    # ---- 一個一個收：總結、等最久的排前面 ----
    def test_batch_summary_after_stop(self):
        win = self.win
        self.hub.receive = lambda aid, popen=None, auto_close=False, **kw: (False, 2.0)
        dlg = win.open_receive_batch()
        want = dlg.chosen()
        dlg.close()
        win.start_batch(want, probe=lambda: True)
        self._wait(1.5)
        sd = win.summary_dlg
        self.assertIsNotNone(sd)
        states = [r["state"] for r in sd.results]
        self.assertEqual(states[0], "fail")
        self.assertTrue(all(s == "stop" for s in states[1:]))
        self.assertIn("0 個發佈了", sd.sub.cget("text"))
        sd.close()
        self.assertIsNone(win.summary_dlg)

    def test_batch_summary_all_published(self):
        win = self.win
        win._batch_results = [{"app": "magictool", "name": "Magic Tool", "state": "ok", "version": "1.0", "secs": 61},
                              {"app": "magpie", "name": "Magpie", "state": "skip", "version": "2.0",
                               "text": "雲端測試還沒通過"}]
        win._batch_t0 = time.time() - 125
        sd = win.batch_summary()
        text = self._labels(sd.top)
        self.assertIn("1 個發佈了", text)
        self.assertIn("Magic Tool　v1.0", text)
        self.assertIn("雲端測試還沒通過", text)
        sd.close()

    def test_oldest_pending_first(self):
        hub, win = self.hub, self.win
        cards = win.receive_cards()
        self.assertGreaterEqual(len(cards), 2)
        last = cards[-1].app["id"]
        pend, _ = hub.store.get_cache(last, "pending")
        hub.store.section("pending_seen")[last] = {"version": str(pend["version"]), "since": time.time() - 5 * 86400}
        win.refresh_cards()
        self.assertEqual(win.receive_cards()[0].app["id"], last)
        self.assertEqual(self.gui._waited(time.time() - 5 * 86400), "等了 5 天")
        self.assertEqual(self.gui._waited(time.time() - 60), "")
        hub.note_pending(last, dict(pend, version="0.0.1-new"))      # 換了一版：重新算
        self.assertGreater(hub.pending_since(last), time.time() - 5)

    # ---- 「有新版」列的一句話、這週小結 ----
    def test_update_highlight(self):
        self.assertEqual(self.gui.one_line("16:44 追加：推 pending 之前的檢查 tools/prepush.py。後面不要"),
                         "推 pending 之前的檢查 tools/prepush.py")
        self.assertEqual(self.gui.one_line("**粗體**；第二句"), "粗體")
        self.assertTrue(self.gui.one_line("字" * 100).endswith("…"))
        tiles = self.win.shelf_tiles.get("updates") or []
        self.assertTrue(tiles)
        self.assertTrue(any(t.note_lbl is not None and t.note_lbl.cget("text") for t in tiles))
        self.hub.ui_set("shelf_highlight", False)
        self.assertEqual(self.win.update_highlight(tiles[0].app), "")

    def test_weekly_lines(self):
        hub = self.hub
        now = time.time()
        hub.log_event("receive", "magictool", "收更新 v0.64.0：已發佈", now=now)
        hub.log_event("receive", "tallomi", "收更新 v1.81.25：沒有發佈（這台電腦上的測試沒過）", now=now)
        hub.log_event("open", "tallomi", "打開", now=now)
        hub.log_event("open", "tallomi", "打開", now=now)
        hub.log_event("update", "magpie", "更新到 v0.5.4", now=now)
        rows = dict(hub.weekly_lines(now=now + 1))
        self.assertIn("Magic Tool v0.64.0 ✓", rows["收更新"])
        self.assertIn("Tallomi v1.81.25 ✗（這台電腦上的測試沒過）", rows["收更新"])
        self.assertIn("Tallomi 2 次", rows["打開"])
        self.assertIn("Magpie", rows["更新"])
        dlg = self.win.open_activity()
        self.assertTrue(dlg.week_rows)
        self.assertIn("這週小結", self._labels(dlg.top))
        dlg.close()

    # ---- Claude Desktop 的設定 ----
    def test_desktop_config_not_added_while_claude_runs(self):
        from yeephub.ai import mcp_server as MS
        self.win.on_ai()
        dlg = self.win.ai_dlg
        path = os.environ["YEEP_CLAUDE_CONFIG"]
        if os.path.exists(path):
            os.remove(path)
        self.assertFalse(dlg._desktop_checked(None, True, None, ask=lambda text: False))   # 開著、你按取消
        self.assertFalse(MS.desktop_has_us())
        self.assertIn("沒有加", dlg.note.cget("text"))
        asked = []
        self.assertTrue(dlg._desktop_checked(None, True, None, ask=lambda text: asked.append(text) or True))
        self.assertIn("結束", asked[0])
        self.assertTrue(MS.desktop_has_us(exact=True))
        self.assertTrue(self.hub.ui_get("ai_desktop_added"))
        self.assertIn("確認在裡面", dlg.note.cget("text"))
        self.assertIn("有 Yeep Hub ✓", dlg.desk_text())
        self.assertTrue(dlg._desktop_checked(None, False, None, ask=lambda text: self.fail("關著就不用問")))
        dlg.close()

    def test_startup_notice_when_config_overwritten(self):
        win = self.win
        self.hub.demo_root = None             # demo 平常不檢查；這裡要測
        self.hub.ui_set("ai_desktop_added", False)
        self.assertFalse(win.check_desktop_config(has=True))
        self.assertTrue(self.hub.ui_get("ai_desktop_added"))          # 設定裡有 → 記下來
        win.set_notice(None)
        self.assertTrue(win.check_desktop_config(has=False))          # 之後被蓋掉 → 提醒
        self.assertIn("Claude Desktop 的設定裡沒有 Yeep Hub", win.notice_state["text"])
        win.forget_desktop()
        self.assertIsNone(win.notice_state)
        self.assertFalse(win.check_desktop_config(has=False))         # 說不用了就不再提醒

    def test_bridge_last_seen(self):
        from yeephub.ai.bridge import Bridge
        b = Bridge(self.win, lambda fn, t=60: fn(), owner=False)
        self.assertIsNone(b.last_seen)
        b.handle({"op": "hello"})
        self.assertIsNotNone(b.last_seen)
        self.assertEqual(b.last_what, "hello")
        self.win.ai = b
        self.win.on_ai()
        self.assertIn("Claude 最後一次連進來：剛剛", self.win.ai_dlg.seen_text())
        self.win.ai_dlg.close()
        self.win.ai = None


if __name__ == "__main__":
    unittest.main()


class InstanceTest(unittest.TestCase):
    """一直在背景開著：同一台電腦只開一個；再打開一次就把現有的叫出來。"""

    def test_hand_over_to_running(self):
        from yeephub import instance
        with tempdir() as d:
            self.assertFalse(instance.hand_over(d))                     # 沒有開著的
            got = []
            srv = instance.Server(d, lambda a, arg: got.append((a, arg))).start()
            try:
                self.assertTrue(instance.hand_over(d, "show"))
                self.assertTrue(instance.hand_over(d, "open", "magictool"))
                for _ in range(50):
                    if len(got) >= 2:
                        break
                    time.sleep(0.02)
                self.assertEqual(got, [("show", None), ("open", "magictool")])
                self.assertFalse(instance.hand_over(d, "delete_everything"))   # 只認得 show / open
                with open(os.path.join(d, instance.FILE), encoding="utf-8") as f:
                    info = json.load(f)
                # 金鑰不對：不接
                with open(os.path.join(d, instance.FILE), "w", encoding="utf-8") as f:
                    json.dump(dict(info, token="wrong"), f)
                self.assertFalse(instance.hand_over(d, "show"))
                with open(os.path.join(d, instance.FILE), "w", encoding="utf-8") as f:
                    json.dump(info, f)
                # 當掉留下的舊檔（pid 不在了）→ 自己開
                self.assertFalse(instance.hand_over(d, "show", pid_alive=lambda pid: False))
            finally:
                srv.stop()
            self.assertFalse(os.path.exists(os.path.join(d, instance.FILE)))   # 真的結束才刪
            self.assertFalse(instance.hand_over(d))


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class BackgroundTest(unittest.TestCase):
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
        demo.cleanup(self.d)

    def test_close_button_keeps_running(self):
        win = self.win
        told = []
        self.assertEqual(win.close_mode(), "minimize")
        self.assertEqual(win.on_close_button(tell=told.append), "minimize")
        self.gui._pump(self.root, 2)
        self.assertFalse(win._closed)                                   # 沒有結束
        self.assertEqual(len(told), 1)
        self.assertIn("結束 Yeep Hub", told[0])
        win.on_close_button(tell=told.append)
        self.assertEqual(len(told), 1)                                  # 只說第一次
        win.q.put(("instance", "show", None))                            # 又從捷徑打開一次
        self.gui._pump(self.root, 2)
        time.sleep(0.15)
        self.gui._pump(self.root, 2)
        self.assertIn(self.root.state(), ("normal", "zoomed"))          # Mac 叫回來時可能是 zoomed
        win.set_close_mode("hide")
        self.assertEqual(win.on_close_button(tell=told.append), "hide")
        self.gui._pump(self.root, 2)
        self.assertEqual(self.root.state(), "withdrawn")
        self.assertTrue(win.show_window())
        items = [it[0] for it in win.settings_items() if it]
        self.assertIn("結束 Yeep Hub", items)

    def test_quit_mode_and_quit_app(self):
        win = self.win
        stopped = []
        win.on_quit = lambda: stopped.append(1)
        win.set_close_mode("quit")
        self.assertEqual(win.on_close_button(tell=lambda t: self.fail("結束就不用說")), "quit")
        self.assertTrue(win._closed)
        self.assertEqual(stopped, [1])
        self.assertNotIn(win, self.gui._WINDOWS)

    def test_long_in_background_checks_again_when_shown(self):
        win = self.win
        calls = []
        win.start_refresh = lambda auto=True: calls.append(auto)
        win._refresh_t = time.time() - win.REFRESH_AFTER_S - 10
        win.on_focus_in()
        time.sleep(0.6)
        self.gui._pump(self.root, 3)
        self.assertEqual(calls, [True])
        win.on_focus_in()                                               # 剛查過：不再查
        time.sleep(0.6)
        self.gui._pump(self.root, 3)
        self.assertEqual(calls, [True])
