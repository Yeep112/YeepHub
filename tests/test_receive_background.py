"""收更新在背景跑、背景自動檢查更新、你關掉時自動更新。

從 test_v0120.py 搬來（v0.44.0：測試檔依功能命名，內容沒改）。"""
import io
import os
import time
import unittest
from unittest import mock

from tests.helpers import FakeTray, tempdir, until
from yeephub import demo, owner, receivelog as RL

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class FakeProc:
    def __init__(self, lines, code=0):
        self.stdout = io.BytesIO(b"".join(lines))
        self.code = code

    def wait(self):
        return self.code


class BackgroundReceiveTest(unittest.TestCase):
    LINES = ["1/4 抓 GitHub 上的 pending…\r\n".encode("utf-8"),
             "git 的訊息（cp950）\r\n".encode("cp950"),
             b"\r\n",
             "⚠ 測試沒有全部通過，所以沒有發佈。\n".encode("utf-8")]

    def test_command_has_no_window_and_no_args(self):
        info = {"clone": "D:\\X", "receive": "D:\\X\\收更新.bat"}
        cmd, extra = owner.background_command(info, "win32")
        self.assertEqual(cmd, 'cmd /d /s /c "call "D:\\X\\收更新.bat""')         # bat 一樣不帶參數
        self.assertTrue(extra["creationflags"] & owner.CREATE_NO_WINDOW)

    def test_run_receive_background_saves_log(self):
        with tempdir() as d:
            log = os.path.join(d, "logs", "receive-x.txt")
            got, seen = [], {}

            def popen(cmd, cwd=None, **kw):
                seen.update(kw, cmd=cmd)
                return FakeProc(self.LINES)
            code, _secs = owner.run_receive({"clone": d, "receive": os.path.join(d, "收更新.bat")}, popen=popen,
                                            platform="win32", log=log, background=True, on_line=got.append, mark=False)
            self.assertEqual(code, 0)
            self.assertNotIn("pause", seen["cmd"])
            self.assertEqual(seen["env"]["YEEP_RECEIVE_BY"], "yeephub")
            self.assertEqual(seen["env"]["PYTHONIOENCODING"], "utf-8")
            self.assertIsNotNone(seen["stdin"])
            lines = RL.read_tail("x", path=log)
            self.assertEqual(lines[0], "1/4 抓 GitHub 上的 pending…")
            self.assertEqual(lines[1], "git 的訊息（cp950）")                         # 不是 UTF-8 的也讀得懂
            self.assertEqual(RL.diagnose(lines)["key"], "tests")
            self.assertEqual(got[-1], "⚠ 測試沒有全部通過，所以沒有發佈。")            # 空行不算進度
            self.assertEqual(len(got), 3)

    def test_not_windows_keeps_window(self):
        with tempdir() as d:
            seen = {}

            def popen(cmd, cwd=None, **kw):
                seen.update(kw, cmd=cmd)
                return FakeProc([])
            owner.run_receive({"clone": d, "receive": os.path.join(d, "收更新.sh")}, popen=popen, platform="linux",
                              background=True, mark=False)
            self.assertNotIn("stdout", seen)                                         # Mac、Linux 照舊


class HubBackgroundTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)

    def tearDown(self):
        demo.cleanup(self.d)

    def test_which_apps_run_in_background(self):
        hub = self.hub
        hub.ui_set("receive_bg", True)                                               # 示範資料預設關著
        self.assertFalse(hub.receive_in_background("magictool", platform="linux")[0])
        self.assertTrue(hub.receive_in_background("magictool", platform="win32")[0])
        with tempdir() as d:                                                          # 不讀真的 D:\pennyworth（v0.28.0 起 Tallomi 也有 confirm_marker）
            hub.owners["tallomi"] = dict(hub.owners.get("tallomi") or {}, clone=d)
            ok, why = hub.receive_in_background("tallomi", platform="win32")
            self.assertFalse(ok)
            self.assertIn("問你問題", why)                                            # 舊版的 Tallomi 收更新要你按 Y
        # 示範資料的開發資料夾是真的路徑（D:\LowTempAnalysis…）：在使用者電腦上那裡的收更新已經認得 YEEP_RECEIVE_CONFIRMED，
        # 這個測試以前就在那裡沒過（v0.16～v0.18 收不了）。v0.19.0：一律換成暫存資料夾，不讀真的開發資料夾（第 10 條）。
        with tempdir() as d:
            for aid in ("inspectr", "notebook", "lowtempanalysis", "tallomi"):
                hub.owners[aid] = dict(hub.owners.get(aid) or {}, clone=d)
                self.assertFalse(hub.receive_in_background(aid, platform="win32")[0])         # 舊版的收更新：開視窗問
                marker = (hub.app(aid).get("owner") or {}).get("confirm_marker")
                if marker:                                                                   # 新版的收更新認得：可以在背景收
                    path = os.path.join(d, marker)
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "w", encoding="utf-8") as f:
                        f.write("if os.environ.get('YEEP_RECEIVE_CONFIRMED'): pass\n")
                    self.assertTrue(hub.receive_in_background(aid, platform="win32")[0])
                    os.remove(path)
        pend, _ = hub.store.get_cache("magpie", "pending")
        hub.store.put_cache("magpie", "pending", dict(pend or {}, version="9.9.9", ci_state="no_cloud"))
        self.assertIn("按 Y", hub.receive_in_background("magpie", platform="win32")[1])
        hub.ui_set("receive_bg", False)
        self.assertFalse(hub.receive_in_background("magictool", platform="win32")[0])

    def test_receive_background_reason_from_full_log(self):
        hub = self.hub
        hub.ui_set("receive_bg", True)
        aid = "magictool"
        lines = [b"step\n"] * 50 + ["pending 沒有接在最新的 main 後面\n".encode("utf-8")]
        with mock.patch.object(owner.sys, "platform", "win32"), \
                mock.patch.object(hub, "refresh", return_value=None):
            done, _secs = hub.receive(aid, popen=lambda cmd, cwd=None, **kw: FakeProc(lines), background=True)
        self.assertFalse(done)
        it = hub.last_receive(aid)
        self.assertEqual(it["why"]["key"], "diverged")
        self.assertEqual(len(it["tail"]), RL.TAIL_LINES)

    def test_news_told_once(self):
        hub = self.hub
        first = hub.news_to_tell()
        self.assertTrue(first)
        self.assertTrue(all(k in ("update", "receive") for k, _a, _v in first))
        self.assertEqual(hub.news_to_tell(), [])                                     # 同一版只說一次
        k, aid, ver = first[0]
        hub.store.section("notified")[f"{k}:{aid}"] = "0.0.0"
        self.assertEqual([(k, aid, ver)], [x for x in hub.news_to_tell() if x[1] == aid and x[0] == k])

    def test_install_when_closed(self):
        hub = self.hub
        hub.store.section("staged")["magpie"] = {"version": "0.5.4", "zip": ""}
        hub.set_install_on_close("magpie", "0.5.4")
        self.assertEqual(hub.install_on_close(), ["magpie"])
        with mock.patch("yeephub.procs.is_running", return_value=True):
            self.assertIsNone(hub.install_when_closed("magpie"))                     # 還開著：等
        with mock.patch("yeephub.procs.is_running", return_value=None):
            self.assertIsNone(hub.install_when_closed("magpie"))                     # 看不出來：等
        self.assertEqual(hub.install_on_close(), ["magpie"])
        with mock.patch("yeephub.procs.is_running", return_value=False), \
                mock.patch.object(hub, "apply_staged", return_value="0.5.4"):
            self.assertEqual(hub.install_when_closed("magpie"), "0.5.4")
        self.assertEqual(hub.install_on_close(), [])
        self.assertIn("關掉後自動更新到 v0.5.4", hub.events("magpie")[0]["text"])


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class GuiV0120Test(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.hub.online = lambda probe=None: True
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

    def _wait(self, secs=0.5):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def test_background_receive_shows_progress(self):
        win, hub = self.win, self.hub
        card = next(c for c in win.receive_cards() if c.v.get("can_receive"))
        calls = []

        def receive(aid, auto_close=False, background=False, on_line=None, **kw):
            calls.append(background)
            if on_line:
                on_line("3/4 套用到你的資料夾並在你的電腦上測試…")
                # v0.19.0：進度併在一起畫，同一輪就收完的話最後那一行會丟掉（收完不跳回進度）。
                # 以前睡 0.3 秒，雲端的 Mac 慢的時候進度和結果擠在同一輪；改成等卡片真的顯示了再結束
                end = time.time() + 5
                while "3/4" not in (card.recv_line or "") and time.time() < end:
                    time.sleep(0.02)
            return True, 5.0
        hub.receive = receive
        hub.receive_in_background = lambda aid, platform=None, confirmed=True: (True, "")
        asked, texts = [], []
        say = card.say
        card.say = lambda text, error=False: (texts.append(text), say(text, error))[1]   # 記下卡片上出現過的每一句（不靠什麼時候看）
        with mock.patch.object(self.gui.messagebox, "askokcancel", side_effect=lambda *a, **k: asked.append(a[1]) or True):
            win.start_receive(card)
            end = time.time() + 6
            while time.time() < end and card.app["id"] not in win.recv_done:
                self.gui._pump(self.root, 1)
                time.sleep(0.02)
        self.assertIn("在背景收", asked[0])
        self.assertEqual(calls, [True])
        self.assertFalse(any("背景收更新" in t for t in texts))                # v0.57.0：不在卡片上多一行，寫在按鈕和「待收」那一行
        self.assertEqual(card._step, (3, 4))
        self.assertIsNotNone(card.finished())                                  # v0.58.0：寫在「待收」的位置，不多一行
        self.assertFalse(any("收更新完成" in t for t in texts))

    def test_window_when_receive_asks(self):
        win, hub = self.win, self.hub
        card = next(c for c in win.receive_cards() if c.v.get("can_receive"))
        hub.receive_in_background = lambda aid, platform=None, confirmed=True: (False, "這個軟體的收更新會問你問題（要你按 Y／Enter），所以開視窗")
        calls = []
        hub.receive = lambda aid, auto_close=False, background=False, on_line=None, **kw: calls.append(background) or (True, 1.0)
        asked = []
        with mock.patch.object(self.gui.sys, "platform", "win32"), \
                mock.patch.object(self.gui.messagebox, "askokcancel", side_effect=lambda *a, **k: asked.append(a[1]) or True):
            win.start_receive(card)
            self.assertTrue(until(self.root, lambda: calls))
        self.assertIn("開一個新視窗", asked[0])
        self.assertIn("問你問題", asked[0])
        self.assertEqual(calls, [False])

    def test_one_new_version_says_what_is_new(self):
        """v0.81.0：通知以前只有「可以收：Magic Tool v0.117.0」，要打開來看才知道多了什麼。點了直接打開「改了什麼」。"""
        win, hub = self.win, self.hub
        win.tray = FakeTray()
        win.hide_to_background("tray")
        self.gui._pump(self.root, 2)
        hub.news_to_tell = lambda: [("receive", "notebook", "1.1.6")]
        win.tell_news()
        title, text = win.tray.notes[-1]
        self.assertTrue(title.endswith("Notebook Launcher v1.1.6 可以收了"), title)
        self.assertEqual(text, "3 版一起收：示範：卡片換新樣子、修好一個問題")
        win.on_tray("balloon")
        self.gui._pump(self.root, 3)
        self.assertEqual((win.notes_dlg.aid, win.notes_dlg.kind), ("notebook", "receive"))
        win.notes_dlg.close()
        win.hide_to_background("tray")
        hub.news_to_tell = lambda: [("update", "magpie", "1.0.4")]
        win.tell_news()
        title, text = win.tray.notes[-1]
        self.assertTrue(title.endswith("Magpie 有新版 v1.0.4"), title)
        self.assertIn("點這裡就更新", text)
        self.assertGreater(len(text), 10)                                                    # 前面說多了什麼
        hub.news_to_tell = lambda: [("receive", "notebook", "1.1.6"), ("receive", "yeephub", "1.1.0")]
        win.tell_news()
        self.assertTrue(win.tray.notes[-1][0].endswith("可以收更新了"))
        self.assertIn("Notebook Launcher v1.1.6、Yeep Hub v1.1.0", win.tray.notes[-1][1])

    def test_auto_check_and_news(self):
        win, hub = self.win, self.hub
        self.assertFalse(win.schedule_auto_check())                                  # 示範資料不排
        hub.demo_root = None
        self.assertTrue(win.schedule_auto_check())
        self.assertIsNotNone(win._auto_job)
        win.toggle_ui("auto_check", True, "on", "off")                               # 關掉 → 取消
        self.assertIsNone(win._auto_job)
        win.toggle_ui("auto_check", True, "on", "off")
        self.assertIsNotNone(win._auto_job)
        flashes = []
        show = win.show_flash
        win.show_flash = lambda text, secs=6, force=False: flashes.append(text)
        said = win.tell_news()                                                       # 開著：v0.21.0 起在動態島說一句（不跳通知）
        win.show_flash = show
        if said:
            self.assertEqual(flashes, [said])
            self.assertTrue(said.startswith("有新版：") or said.startswith("可以收："))
        win.tray = FakeTray()
        win.hide_to_background("tray")
        self.gui._pump(self.root, 2)
        hub.store.section("notified").clear()
        text = win.tell_news()
        self.assertTrue(text)
        self.assertTrue(text.startswith("有新版：") or text.startswith("可以收：") or "個軟體有新版" in text or "個可以收" in text)
        self.assertEqual(win.tray.notes[-1][1], text)
        self.assertIsNone(win.tell_news())                                           # 說過就不再說
        labels = [it[1] if it[0] == "sub" else it[0] for it in win.settings_items() if it]
        self.assertTrue(any("自動檢查更新" in x for x in labels))
        self.assertTrue(any("收更新在背景跑" in x for x in labels))

    def test_close_watch_installs_and_notifies(self):
        win, hub = self.win, self.hub
        win.tray = FakeTray()
        hub.store.section("staged")["magpie"] = {"version": "0.5.4", "zip": ""}
        hub.set_install_on_close("magpie", "0.5.4")
        card = win.cards["magpie"]
        card.refresh(hub.view(card.app))
        if card.v.get("update"):
            self.assertIn("關掉 Magpie 之後會在背景自動裝好", "\n".join(
                x.cget("text") for x in self.gui._descendants(card) if x.winfo_class() == "Label"))
        self.assertTrue(win.start_close_watch())
        self.assertFalse(win.start_close_watch())                                    # 排過了就不再排
        hub.install_when_closed = lambda aid, progress=None: (hub.clear_install_on_close(aid), "0.5.4")[1]
        win.root.after_cancel(win._close_job)
        win._close_job = None
        win._close_tick()
        self.assertTrue(until(self.root, lambda: win.tray.notes and win._close_job is None))
        self.assertIn("已更新到 v0.5.4", win.tray.notes[-1][1])
        self.assertIsNone(win._close_job)                                            # 沒有在等的了就不再排


class TallomiBackgroundTest(unittest.TestCase):
    """v0.28.0（使用者 2026-12-21「收更新時在背景執行」）：Tallomi 的收更新認得 YEEP_RECEIVE_CONFIRMED 之後也在背景收；
    沒跑雲端（要你親自按 Y）、AI 叫的照舊開視窗。"""

    def test_tallomi_marker(self):
        from yeephub import demo
        hub, dd = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, dd)
        self.assertEqual(hub.app("tallomi")["owner"]["confirm_marker"], "tools/receive_update.py")
        with tempdir() as d:
            hub.owners["tallomi"] = dict(hub.owners.get("tallomi") or {}, clone=d)
            os.makedirs(os.path.join(d, "tools"))
            with open(os.path.join(d, "tools", "receive_update.py"), "w", encoding="utf-8") as f:
                f.write('CONFIRMED = os.environ.get("YEEP_RECEIVE_CONFIRMED") == "1"\n')
            hub.ui_set("receive_bg", True)
            self.assertEqual(hub.receive_in_background("tallomi", platform="win32"), (True, ""))
            self.assertFalse(hub.receive_in_background("tallomi", platform="win32", confirmed=False)[0])   # AI 叫的
            pend, _ = hub.store.get_cache("tallomi", "pending")
            hub.store.put_cache("tallomi", "pending", dict(pend or {}, version="9.9.9", ci_state="no_cloud"))
            self.assertIn("按 Y", hub.receive_in_background("tallomi", platform="win32")[1])              # 沒跑雲端


if __name__ == "__main__":
    unittest.main()
