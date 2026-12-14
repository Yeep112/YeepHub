"""開啟軟體不跳黑窗、收更新不帶多餘參數、下載可以取消、開不起來看得到。"""
import os
import shutil
import subprocess
import sys
import unittest

from tests.helpers import ROOT, tempdir, write
from yeephub import config, net, owner, procs

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "receive_signature")


class LaunchCommandTest(unittest.TestCase):
    def test_windows_bat_runs_hidden_without_start(self):
        cmd, extra = procs.launch_command(r"D:\MagicTool\run_magic.bat", platform="win32")
        self.assertEqual(cmd, ["cmd", "/d", "/c", r"D:\MagicTool\run_magic.bat"])
        self.assertNotIn("start", [c.lower() for c in cmd])
        self.assertTrue(extra["creationflags"] & procs.CREATE_NO_WINDOW)
        self.assertFalse(extra["creationflags"] & procs.CREATE_NEW_CONSOLE)

    def test_windows_pyw_uses_pythonw(self):
        cmd, extra = procs.launch_command(r"D:\YeepHub\YeepHub.pyw", platform="win32")
        self.assertTrue(cmd[-1].endswith("YeepHub.pyw"))
        self.assertTrue(extra["creationflags"] & procs.CREATE_NO_WINDOW)

    def test_launch_writes_log_and_returns_process(self):
        with tempdir() as d:
            write(os.path.join(d, "go.sh"), "echo hello-from-app\n")
            log = os.path.join(d, "logs", "go.log")
            seen = {}

            class P:
                returncode = None

                def poll(self):
                    return None

            def popen(cmd, **kw):
                seen.update(cmd=cmd, kw=kw)
                return P()
            rel, proc = procs.launch(d, ["go.sh"], log_path=log, popen=popen, platform="linux")
            self.assertEqual(rel, "go.sh")
            self.assertIsNotNone(proc)
            self.assertEqual(seen["kw"].get("stdin"), subprocess.DEVNULL)

    def test_early_exit_is_reported(self):
        class Quick:
            def __init__(self, code):
                self.code = code

            def wait(self, timeout=None):
                return self.code

            def poll(self):
                return self.code
        self.assertEqual(procs.wait_early_exit(Quick(3), seconds=1), 3)
        self.assertIsNone(procs.wait_early_exit(Quick(0), seconds=1))     # 正常結束不算失敗
        self.assertIsNone(procs.wait_early_exit(None, seconds=1))

    @unittest.skipIf(sys.platform.startswith("win"), "用 bash")
    def test_real_early_exit_and_log_tail(self):
        with tempdir() as d:
            write(os.path.join(d, "bad.sh"), "echo 找不到 python\nexit 7\n")
            log = os.path.join(d, "bad.log")
            rel, proc = procs.launch(d, ["bad.sh"], log_path=log)
            self.assertEqual(procs.wait_early_exit(proc, seconds=10), 7)
            self.assertIn("找不到 python", procs.tail(log))


class ReceiveCommandTest(unittest.TestCase):
    def test_every_app_receive_has_no_extra_args(self):
        """apps.json 裡每個有收更新的軟體：指令就是 bat 本身，後面不能多任何參數（v0.1.0 的錯）。"""
        cfg = config.load()
        n = 0
        for app in config.apps(cfg, include_hub=True):
            own = app.get("owner") or {}
            if not own.get("clone"):
                continue
            bat = os.path.join(config.expand(own["clone"]), own.get("receive", "收更新.bat"))
            info = {"clone": config.expand(own["clone"]), "receive": bat, "key": False}
            for plat in ("darwin", "linux"):
                cmd, extra = owner.receive_command(info, plat)
                self.assertEqual(cmd[-1], bat, f"{app['id']} {plat}: {cmd}")
                self.assertNotIn("/wait", cmd)
                self.assertNotIn("start", [c.lower() for c in cmd])
            cmd, extra = owner.receive_command(info, "win32")
            # bat 後面不能多參數；跑完印「收更新結束」再等按鍵，視窗留著看最後的訊息（v0.4.0）
            self.assertEqual(cmd, f'cmd /d /s /c "call "{bat}" & echo. & echo {owner.RECEIVE_END} & pause >nul"')
            self.assertNotIn("/wait", cmd)
            self.assertNotIn("start ", cmd.lower())
            for ch in "&|<>()^%!":
                self.assertNotIn(ch, owner.RECEIVE_END)
            self.assertTrue(extra["creationflags"] & owner.CREATE_NEW_CONSOLE)   # 看得到、可以按 Y
            # 一次收好幾個（v0.9.0）：一樣不帶參數，跑完 20 秒自己關
            cmd2, _e2 = owner.receive_command(info, "win32", auto_close=True)
            self.assertEqual(cmd2, f'cmd /d /s /c "call "{bat}" & echo. & echo {owner.RECEIVE_END_AUTO} & timeout /t 20 >nul"')
            for ch in "&|<>()^%!":
                self.assertNotIn(ch, owner.RECEIVE_END_AUTO)
            n += 1
        self.assertGreaterEqual(n, 6)

    @unittest.skipUnless(sys.platform.startswith("win") and shutil.which("powershell"), "要真的 Windows")
    def test_real_launcher_script_signature_accepts_our_call(self):
        """用跟 Inspectr、Notebook Launcher 一樣的收更新.bat 和 param 區塊，真的跑一次。"""
        with tempdir() as d:
            clone = os.path.join(d, "launcher")
            shutil.copytree(FIXTURE, clone)
            info = {"clone": clone, "receive": os.path.join(clone, "收更新.bat"), "key": False}
            cmd, _extra = owner.receive_command(info)
            # 測試不開新視窗（雲端沒有人按 pause）：stdin 接 NUL，pause 會直接過去
            p = subprocess.run(cmd, cwd=clone, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=180)
            out = p.stdout.decode("cp950", "replace")
            ran = os.path.join(clone, "ran.txt")
            self.assertTrue(os.path.exists(ran), out)
            with open(ran, encoding="ascii", errors="replace") as f:
                self.assertIn("ok MaxWaitSeconds=900", f.read())
            self.assertNotIn("MaxWaitSeconds'", out)
            os.remove(ran)
            cmd2, _e = owner.receive_command(info, auto_close=True)          # 一次收好幾個：一樣不帶參數
            p = subprocess.run(cmd2, cwd=clone, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=180)
            out = p.stdout.decode("cp950", "replace")
            self.assertTrue(os.path.exists(ran), out)
            with open(ran, encoding="ascii", errors="replace") as f:
                self.assertIn("ok MaxWaitSeconds=900", f.read())

    @unittest.skipIf(sys.platform.startswith("win"), "用 bash")
    def test_real_run_passes_no_args(self):
        with tempdir() as d:
            bat = os.path.join(d, "收更新.sh")
            write(bat, 'echo "$#" > "$(dirname "$0")/args.txt"\nexit 0\n')
            code, _secs = owner.run_receive({"clone": d, "receive": bat, "key": False}, platform="linux")
            self.assertEqual(code, 0)
            with open(os.path.join(d, "args.txt")) as f:
                self.assertEqual(f.read().strip(), "0")

    def test_fixture_matches_launchers(self):
        """測試用的 param 區塊要有 [int]$MaxWaitSeconds（v0.1.0 就是卡在這個）。"""
        with open(os.path.join(FIXTURE, "tools", "receive_update.ps1"), encoding="utf-8-sig") as f:
            self.assertIn("[int]$MaxWaitSeconds = 900", f.read())
        with open(os.path.join(FIXTURE, "收更新.bat"), encoding="utf-8") as f:
            self.assertIn('receive_update.ps1" %*', f.read())


class CancelDownloadTest(unittest.TestCase):
    def test_cancel_stops_and_removes_partial_file(self):
        class Resp:
            def __init__(self):
                self.n = 0
                self.headers = {"Content-Length": str(10 * 256 * 1024)}

            def read(self, size):
                self.n += 1
                return b"x" * size if self.n <= 10 else b""

            def getheader(self, name, default=None):
                return self.headers.get(name, default)

            def close(self):
                pass
        calls = {"n": 0}

        def cancel():
            calls["n"] += 1
            return calls["n"] > 3
        n = net.Net(opener=lambda req, timeout: Resp())
        with tempdir() as d:
            path = os.path.join(d, "a.zip")
            with self.assertRaises(net.NetError) as cm:
                n.download("https://example.invalid/a.zip", path, cancel=cancel)
            self.assertIn("已取消", str(cm.exception))
            self.assertFalse(os.path.exists(path))


if __name__ == "__main__":
    unittest.main()
