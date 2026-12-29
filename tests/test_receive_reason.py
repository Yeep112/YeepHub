"""收更新沒發佈的原因：最後幾行、白話原因和下一步、卡片和 AI 看得到、一個一個收的總結。

從 test_v0100.py 搬來（v0.44.0：測試檔依功能命名，內容沒改）。"""
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

from tests.helpers import tempdir, until, write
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
        (["雲端測試：沒有通過：Mac（其他台還在跑，不用等了）"], "cloud_fail"),
        (["雲端測試（Windows + Mac + Linux）：沒有通過：Windows"], "cloud_fail"),
        (["✗ 雲端測試沒有全部通過，這一版不發佈。"], "cloud_fail"),
        # LowTempAnalysis 說的是「GitHub 上…」（v0.92.1）：以前當成這台電腦的測試沒過，雲端後來過了也一直不給收
        (["✗ GitHub 上有測試沒有通過，所以這次不發佈（每一版都要 Windows、Mac 全部通過才會發佈）。", "  → 把這段訊息告訴 Claude，修好推上來後再按一次收更新。"], "cloud_fail"),
        (["✗ GitHub 上的測試還沒跑完（等太久了），所以這次不發佈（每一版都要 Windows、Mac 全部通過才會發佈）。"], "cloud_wait"),
        (["✗ GitHub 上找不到 Windows 或 Mac 的測試結果（測試可能沒有被觸發），所以這次不發佈（每一版都要 Windows、Mac 全部通過才會發佈）。"], "cloud_wait"),
        (["✗ 讀不到 GitHub 上的測試結果（網路或 GitHub 暫時有問題），所以這次不發佈（每一版都要 Windows、Mac 全部通過才會發佈）。"], "network"),
        (["✗ GitHub 每小時的查詢次數用完了（沒登入的程式一小時 60 次，Yeep Hub 和各軟體的收更新一起算），所以這次不發佈（每一版都要 Windows、Mac 全部通過才會發佈）。"], "rate"),
        (["自我測試沒有通過"], "tests"),
        (["→ 這一版一直沒有雲端測試紀錄（GitHub 可能還在排隊），所以不會發佈。"], "cloud_wait"),
        (["→ 讀不到雲端測試結果，沒辦法確認 Windows 和 Mac 都通過，所以這次不發佈（資料夾沒有改變）。"], "network"),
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

    WAITING = ["→ 雲端測試還沒跑完：每 30 秒查一次，跑完自動往下（最多等 15 分鐘）。",
               "  23:59:42　還剩 Mac、Windows（快好了）　（已等 3 分鐘）"]

    def test_what_it_said_last_wins(self):
        """v0.59.0：等雲端是中途一定會印的話；最後說的才是真的原因。照 2026-12-25 00:04 Magic Tool 的紀錄寫的。"""
        end = ["→ 沒有通過，所以不會發佈。詳細：https://github.com/x/y/actions（把這段訊息貼給 Claude 就可以修正）", "請按任意鍵繼續 . . ."]
        for last, key in ((["雲端測試：沒有通過：Mac（其他台還在跑，不用等了）"] + end, "cloud_fail"),
                          (["雲端測試：全部通過", "FAILED tests/test_x.py::test_a", "1 failed, 300 passed"], "tests"),
                          (["已取消，沒有改任何檔案。"], "cancel"),
                          (["→ 等了 15 分鐘雲端測試還沒跑完（還剩 Mac），這次先不發佈（資料夾沒有改變）。"], "cloud_wait")):
            self.assertEqual(RL.diagnose(self.WAITING + last)["key"], key, last)

    def test_old_cloud_failure_is_dropped_once_the_cloud_is_green(self):
        """修好後用同一個版本號重推、雲端過了：不能再說「沒通過」、也不能擋著不給收（Magic Tool v0.108.0 就是同一個號碼重推）。"""
        from yeephub import demo
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        aid = next(a["id"] for a in hub.apps() if hub.view(a).get("can_receive"))
        pend = dict(hub.view(hub.app(aid))["pending"])
        row = {"app": aid, "version": pend["version"], "at": 1000.0, "done": False, "still_pending": True}
        for said in ("雲端測試：沒有通過：Mac", "雲端測試還沒跑完", "✗ GitHub 上有測試沒有通過，所以這次不發佈（每一版都要 Windows、Mac 全部通過才會發佈）。"):
            hub.receive_log = lambda s=said: [dict(row, why=RL.diagnose([s]), tail=[s])]
            self.assertIsNone(hub.receive_fail(aid, dict(pend, ci_state="success")))
            self.assertIsNotNone(hub.receive_fail(aid, dict(pend, ci_state="failure")))
            self.assertIsNotNone(hub.receive_fail(aid, dict(pend, ci_state="running")))
        hub.receive_log = lambda: [dict(row, why=RL.diagnose(["1 failed"]), tail=["1 failed"])]
        self.assertIsNotNone(hub.receive_fail(aid, dict(pend, ci_state="success")))          # 這台電腦的測試沒過：雲端過了也還是要修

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
class ReceiveReasonGuiTest(unittest.TestCase):
    """收更新沒發佈時卡片、紀錄、總結怎麼寫。"""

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
        self.assertIn(last["why"]["next"], self._labels(dlg.top))                    # 可以怎麼做（v0.86.0 起寫在最上面）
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
        self.assertTrue(until(self.root, lambda: win.summary_dlg is not None))
        sd = win.summary_dlg
        self.assertIsNotNone(sd)
        states = [r["state"] for r in sd.results]
        self.assertEqual(states[0], "fail")
        self.assertTrue(all(s == "stop" for s in states[1:]))
        self.assertEqual(sd.num.cget("text"), "0")
        self.assertIn("個發佈了，1 個沒發佈", sd.words.cget("text"))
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
        self.assertEqual((sd.num.cget("text"), sd.words.cget("text")), ("1", "個發佈了"))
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


if __name__ == "__main__":
    unittest.main()
