"""v0.13.0：長久在背景開著（像 Tallomi：開機自動啟動用登錄值、剛登入時圖示晚一點放、出錯不掉、收了自己的更新在背景換新版）、
Yeep Hub 問過就不再問（YEEP_RECEIVE_CONFIRMED）、背景收更新「看進度」、點通知跳到那張卡片、自動檢查的間隔可以選。"""
import os
import time
import unittest
from unittest import mock

from tests.helpers import tempdir, write
from yeephub import autostart, demo, owner, tray as TR

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class FakeKey:
    def __init__(self, reg, path):
        self.reg, self.path = reg, path

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeReg:
    """假的 winreg（只有用到的那幾個）。"""
    HKEY_CURRENT_USER, KEY_READ, KEY_SET_VALUE, REG_SZ = 1, 2, 4, 1

    def __init__(self):
        self.data = {}

    def OpenKey(self, root, path, res=0, access=0):
        if path not in self.data:
            raise FileNotFoundError(path)
        return FakeKey(self, path)

    def CreateKeyEx(self, root, path, res=0, access=0):
        self.data.setdefault(path, {})
        return FakeKey(self, path)

    def QueryValueEx(self, key, name):
        if name not in self.data.get(key.path, {}):
            raise FileNotFoundError(name)
        return self.data[key.path][name], 1

    def SetValueEx(self, key, name, res, typ, value):
        self.data.setdefault(key.path, {})[name] = value

    def DeleteValue(self, key, name):
        if name not in self.data.get(key.path, {}):
            raise FileNotFoundError(name)
        del self.data[key.path][name]


class AutostartRegistryTest(unittest.TestCase):
    def test_run_value_like_tallomi(self):
        reg = FakeReg()
        env = {"APPDATA": "C:\\nowhere"}
        self.assertFalse(autostart.enabled("win32", env, reg))
        where = autostart.enable("win32", env, exe="C:\\py\\python.exe", root="D:\\YeepHub", reg=reg)
        self.assertIn("CurrentVersion\\Run", where)
        cmd = reg.data[autostart.RUN_KEY][autostart.VALUE]
        self.assertTrue(cmd.endswith('YeepHub.pyw" --background'), cmd)
        self.assertTrue(autostart.enabled("win32", env, reg))
        self.assertFalse(autostart.disabled_by_windows(reg))
        reg.data[autostart.APPROVED_KEY] = {autostart.VALUE: b"\x03\x00\x00\x00"}     # 工作管理員關掉了
        self.assertTrue(autostart.disabled_by_windows(reg))
        autostart.enable("win32", env, exe="C:\\py\\python.exe", root="D:\\YeepHub", reg=reg)
        self.assertFalse(autostart.disabled_by_windows(reg))                       # 你說要開：清掉那個選擇
        # 資料夾搬了：打開時跟著改
        self.assertTrue(autostart.refresh_if_enabled(exe="C:\\py\\python.exe", root="E:\\YeepHub", reg=reg, env=env,
                                                     platform="win32"))
        self.assertIn("E:\\YeepHub", reg.data[autostart.RUN_KEY][autostart.VALUE])
        self.assertFalse(autostart.refresh_if_enabled(exe="C:\\py\\python.exe", root="E:\\YeepHub", reg=reg, env=env,
                                                      platform="win32"))
        self.assertTrue(autostart.disable("win32", env, reg))
        self.assertFalse(autostart.enabled("win32", env, reg))
        self.assertFalse(autostart.refresh_if_enabled(reg=reg, env=env, platform="win32"))   # 關著就不動

    def test_tests_never_touch_registry(self):
        self.assertTrue(os.environ.get(autostart.ENV_DIR))
        self.assertFalse(autostart._use_registry("win32"))

    def test_background_start_stamp(self):
        with tempdir() as d:
            self.assertEqual(autostart.last_background_start(d), "")
            autostart.note_background_start(d)
            self.assertRegex(autostart.last_background_start(d), r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")


class TrayRetryTest(unittest.TestCase):
    def test_retry_after_sign_in(self):
        self.assertEqual(TR.retry_interval_ms(0), 2000)
        self.assertEqual(TR.retry_interval_ms(29), 2000)
        self.assertEqual(TR.retry_interval_ms(30), 10000)
        self.assertIsNone(TR.retry_interval_ms(60))


class ConfirmTest(unittest.TestCase):
    def test_env_only_when_confirmed(self):
        with tempdir() as d:
            seen = []

            class P:
                def wait(self):
                    return 0

            def popen(cmd, cwd=None, **kw):
                seen.append(kw["env"])
                return P()
            info = {"clone": d, "receive": os.path.join(d, "收更新.bat")}
            with mock.patch.dict(os.environ, {"YEEP_RECEIVE_CONFIRMED": "1"}):     # 外面殘留的不能帶進去
                owner.run_receive(info, popen=popen, platform="linux", mark=False)
                owner.run_receive(info, popen=popen, platform="linux", mark=False, confirmed=True)
            self.assertNotIn("YEEP_RECEIVE_CONFIRMED", seen[0])
            self.assertEqual(seen[1]["YEEP_RECEIVE_CONFIRMED"], "1")

    def test_honors_confirm(self):
        with tempdir() as d:
            write(os.path.join(d, "tools", "receive_update.ps1"), "if ($env:YEEP_RECEIVE_CONFIRMED -eq '1') {}")
            write(os.path.join(d, "old.py"), "input('收下並發佈？')")
            self.assertTrue(owner.honors_confirm(d, "tools/receive_update.ps1"))
            self.assertFalse(owner.honors_confirm(d, "old.py"))                       # 舊版的收更新：開視窗
            self.assertFalse(owner.honors_confirm(d, "nothing.py"))
            self.assertFalse(owner.honors_confirm(d, "../x"))
            self.assertFalse(owner.honors_confirm(None, "x"))

    def test_background_only_when_program_knows(self):
        hub, dd = demo.make(owner_mode=True)
        try:
            hub.ui_set("receive_bg", True)
            with tempdir() as d:
                write(os.path.join(d, "lta", "updater.py"), "os.environ.get('YEEP_RECEIVE_CONFIRMED')")
                hub.owners["lowtempanalysis"] = dict(hub.owners.get("lowtempanalysis") or {}, clone=d)
                self.assertEqual(hub.receive_in_background("lowtempanalysis", platform="win32"), (True, ""))
                ok, why = hub.receive_in_background("lowtempanalysis", platform="win32", confirmed=False)
                self.assertFalse(ok)
                self.assertIn("AI", why)                                             # AI 叫的：視窗裡自己確認
                write(os.path.join(d, "lta", "updater.py"), "input()")
                self.assertFalse(hub.receive_in_background("lowtempanalysis", platform="win32")[0])
                hub.owners["tallomi"] = dict(hub.owners.get("tallomi") or {}, clone=d)   # 不讀真的 D:\pennyworth（v0.28.0）
                self.assertFalse(hub.receive_in_background("tallomi", platform="win32")[0])    # 還沒認得的 Tallomi：開視窗
        finally:
            demo.cleanup(dd)


class FakeTray:
    ok = True

    def __init__(self):
        self.notes = []

    def notify(self, title, text):
        self.notes.append((title, text))
        return True

    def stop(self):
        pass


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class GuiV0130Test(unittest.TestCase):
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

    def _wait(self, secs=0.5):
        end = time.time() + secs
        while time.time() < end:
            self.gui._pump(self.root, 1)
            time.sleep(0.02)

    def test_check_interval(self):
        win = self.win
        self.assertEqual(win.check_every(), "4")
        self.assertEqual(win.next_check_secs(), 4 * 3600)
        win.set_check_every("1")
        self.assertEqual(win.next_check_secs(), 3600)
        win.set_check_every("morning")
        t = time.mktime((2026, 12, 14, 7, 30, 0, 0, 0, -1))
        self.assertEqual(win.next_check_secs(now=t), 3600)                           # 7:30 → 8:30
        t2 = time.mktime((2026, 12, 14, 9, 0, 0, 0, 0, -1))
        self.assertAlmostEqual(win.next_check_secs(now=t2), 23.5 * 3600, delta=3700)  # 過了就是明天早上
        win.set_check_every("off")
        self.assertIsNone(win.next_check_secs())
        self.assertFalse(self.hub.ui_get("auto_check"))
        sub = next(it for it in win.settings_items() if it and it[0] == "sub" and "自動檢查更新" in it[1])
        self.assertEqual(len([it for it in sub[2] if it and it[0][0] in "●○"]), 5)

    def test_click_notification_jumps_to_card(self):
        win = self.win
        win.tray = FakeTray()
        aid = next(iter(win.cards))
        opened = []
        win.cards[aid].on_receive_log = lambda: opened.append(aid)
        win.notify("收更新", "X 沒有發佈", app=aid, open_log=True)
        win.on_tray("balloon")
        self.assertEqual(opened, [aid])
        win.notify("更新", "Y 已更新", app=aid)
        win.on_tray("balloon")
        self.assertEqual(opened, [aid])                                              # 只跳到卡片，不開紀錄

    def test_live_progress(self):
        from yeephub import receivelog as RL
        win = self.win
        card = next(c for c in win.receive_cards())
        aid = card.app["id"]
        log = RL.tail_path(aid)
        write(log, "1/4 抓 GitHub 上的 pending…\n")
        card.busy, card.bg_receiving = True, True
        card.refresh(self.hub.view(card.app))
        texts = [b.cget("text") for b in self.gui._descendants(card) if isinstance(b, self.gui.Btn)]
        self.assertIn("看進度", texts)
        dlg = card.on_receive_progress()
        self.assertIn("1/4", dlg.txt.get("1.0", "end"))
        with open(log, "a", encoding="utf-8") as f:
            f.write("3/4 套用並測試…\n")
        dlg._live_size = -2
        if dlg._live_job:
            dlg.top.after_cancel(dlg._live_job)
        dlg._live_tick()
        self.assertIn("3/4", dlg.txt.get("1.0", "end"))
        self.assertIsNotNone(dlg._live_job)                                          # 還在收：繼續跟著
        card.busy = False
        dlg.top.after_cancel(dlg._live_job)
        dlg._live_tick()
        self.assertIsNone(dlg._live_job)
        self.assertIn("跑完了", dlg.note.cget("text"))
        dlg.close()
        card.bg_receiving = False

    def test_error_is_logged_not_fatal(self):
        win = self.win
        try:
            raise ValueError("測試用的錯")
        except ValueError as e:
            win.log_error(type(e), e, e.__traceback__)
        with open(os.path.join(self.hub.data_dir, "logs", "error.log"), encoding="utf-8") as f:
            self.assertIn("測試用的錯", f.read())
        self.assertFalse(win._closed)

    def test_restart_self_in_background(self):
        win = self.win
        self.hub.demo_root = None
        spawned = []
        with mock.patch.object(self.gui, "_disk_version", return_value="99.0.0"):
            self.assertFalse(win.maybe_restart_self(spawn=lambda: spawned.append(1)))   # 視窗在前面：不換
            win.root.withdraw()
            self.gui._pump(self.root, 2)
            card = next(iter(win.cards.values()))
            card.busy = True
            self.assertFalse(win.maybe_restart_self(spawn=lambda: spawned.append(1)))   # 在忙：不換
            card.busy = False
            stopped = []
            win.on_quit = lambda: stopped.append(1)
            self.assertTrue(win.maybe_restart_self(spawn=lambda: spawned.append(1)))
        self.assertEqual((spawned, stopped), ([1], [1]))                                # 先放掉「只開一個」再開新的
        self.assertTrue(win._closed)
        with mock.patch.object(self.gui, "_disk_version", return_value=None):
            self.assertIsNone(win.self_outdated())

    def test_setup_autostart_skips_demo(self):
        with mock.patch.object(autostart, "enable") as en:
            self.gui._setup_autostart(self.win, self.hub)
        en.assert_not_called()


if __name__ == "__main__":
    unittest.main()
