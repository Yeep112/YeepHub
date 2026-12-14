"""開機自動啟動 Yeep Hub（v0.11.0；使用者 2026-12-14：開機就在背景開好，AI 連線一直都在）。

v0.13.0 起（使用者：「像 Tallomi 一樣可以長久在背景執行」）Windows 第一次打開新版時自動打開一次（只有這一次），
之後照你在「⋯」→「開機時在背景開 Yeep Hub」的選擇；Mac、Linux 只在你打勾時才做。開起來是藏在背景的（`--background`：
Windows 在右下角、Mac／Linux 縮到 Dock／工作列），不跳視窗。

- Windows（v0.13.0 起，和 Tallomi 一樣）：目前使用者的「執行」登錄值（HKCU\\...\\CurrentVersion\\Run\\YeepHub，
  不用系統管理員；工作管理員的「啟動應用程式」看得到、也可以在那裡關掉）。每次打開都 `refresh_if_enabled` 一次：
  資料夾搬了、Python 換了也會跟著改。v0.11.0 放在「啟動」資料夾的 Yeep Hub.lnk 會換成登錄值。
- 「上次在背景開好」的時間記在資料夾的 background_start.txt（「⋯」看得到開機那次有沒有真的開起來）。
- Mac：~/Library/LaunchAgents/tw.yeep.yeephub.plist（RunAtLoad）。
- Linux：~/.config/autostart/yeephub.desktop。
測試用 YEEPHUB_AUTOSTART_DIR 指到暫存資料夾（不管哪個系統都改用檔案，不碰登錄），不碰真的開機設定。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

from . import ROOT

NAME = "Yeep Hub"
MAC_ID = "tw.yeep.yeephub"
ENV_DIR = "YEEPHUB_AUTOSTART_DIR"
CREATE_NO_WINDOW = 0x08000000


def _platform(platform=None):
    p = platform or sys.platform
    return "win" if p.startswith("win") else "mac" if p == "darwin" else "linux"


def folder(platform=None, env=None):
    env = os.environ if env is None else env
    if env.get(ENV_DIR):
        return env[ENV_DIR]
    plat = _platform(platform)
    if plat == "win":
        return os.path.join(env.get("APPDATA") or os.path.expanduser("~"), "Microsoft", "Windows", "Start Menu",
                            "Programs", "Startup")
    if plat == "mac":
        return os.path.expanduser("~/Library/LaunchAgents")
    return os.path.expanduser("~/.config/autostart")


def path(platform=None, env=None):
    plat = _platform(platform)
    name = {"win": NAME + ".lnk", "mac": MAC_ID + ".plist", "linux": "yeephub.desktop"}[plat]
    return os.path.join(folder(platform, env), name)


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
VALUE = "YeepHub"


def _use_registry(platform=None, env=None):
    env = os.environ if env is None else env
    return _platform(platform) == "win" and not env.get(ENV_DIR)


def _winreg():
    import winreg
    return winreg


def _reg_read(name, key_path, reg=None):
    w = reg or _winreg()
    try:
        with w.OpenKey(w.HKEY_CURRENT_USER, key_path, 0, w.KEY_READ) as k:
            return w.QueryValueEx(k, name)[0]
    except FileNotFoundError:
        return None


DELAY_S = 90          # 開機後等一下再開（v0.14.0，「⋯」可以關）：不跟其他開機程式搶


def delay_args(delay=0):
    """--delay 90：YeepHub.pyw 開機那次先等這麼久再開（只有開機自動啟動的指令有）。"""
    d = int(delay or 0)
    return ["--delay", str(d)] if d > 0 else []


def run_command(exe=None, root=ROOT, delay=0):
    """登錄值裡的指令：pythonw（不開黑色視窗）＋ YeepHub.pyw ＋ --background（＋ --delay 90）。"""
    return " ".join([f'"{_pythonw(exe)}" "{os.path.join(root, "YeepHub.pyw")}" --background'] + delay_args(delay))


def parse_delay(argv, limit=600):
    """main 用：argv 裡的 --delay N → 秒數（0～600）；沒有或寫錯 → 0。"""
    try:
        i = list(argv).index("--delay")
        return max(0, min(limit, int(argv[i + 1])))
    except (ValueError, IndexError):
        return 0


def enabled(platform=None, env=None, reg=None):
    if _use_registry(platform, env):
        try:
            return _reg_read(VALUE, RUN_KEY, reg) is not None
        except OSError:
            return False
    return os.path.isfile(path(platform, env))


def disabled_by_windows(reg=None):
    """你在工作管理員的「啟動應用程式」把它關掉了（那裡的選擇優先）。"""
    try:
        data = _reg_read(VALUE, APPROVED_KEY, reg)
    except OSError:
        return False
    return bool(data) and isinstance(data, (bytes, bytearray)) and bool(data[0] & 1)


def _old_lnk(env=None):
    """v0.11.0 放在「啟動」資料夾的捷徑（換成登錄值後刪掉，免得開兩次）。"""
    env = os.environ if env is None else env
    return os.path.join(env.get("APPDATA") or os.path.expanduser("~"), "Microsoft", "Windows", "Start Menu",
                        "Programs", "Startup", NAME + ".lnk")


def refresh_if_enabled(exe=None, root=ROOT, reg=None, env=None, platform=None, delay=0):
    """每次打開、改「開機時等一下再開」時呼叫：開機自動啟動開著，但指令跟現在的不一樣（資料夾搬了、Python 換了、
    延後的設定改了）→ 改成現在的。回傳有沒有改。只改指令，不動工作管理員那邊的開／關。
    Mac、Linux 的檔案：開著就照現在的重寫一次。"""
    if not _use_registry(platform, env):
        if _platform(platform) == "win" or not enabled(platform, env):
            return False
        try:
            target = path(platform, env)
            with open(target, encoding="utf-8") as f:
                old = f.read()
            enable(platform, env, exe, root, delay=delay)
            with open(target, encoding="utf-8") as f:
                return f.read() != old
        except OSError:
            return False
    try:
        cur = _reg_read(VALUE, RUN_KEY, reg)
        want = run_command(exe, root, delay)
        if cur is None or cur == want:
            return False
        w = reg or _winreg()
        with w.CreateKeyEx(w.HKEY_CURRENT_USER, RUN_KEY, 0, w.KEY_SET_VALUE) as k:
            w.SetValueEx(k, VALUE, 0, w.REG_SZ, want)
        return True
    except OSError:
        return False


def _stamp(data_dir):
    return os.path.join(data_dir, "background_start.txt")


def note_background_start(data_dir):
    try:
        with open(_stamp(data_dir), "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n")
    except OSError:
        pass


def last_background_start(data_dir):
    try:
        with open(_stamp(data_dir), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _pythonw(exe=None):
    exe = exe or sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.isfile(cand) else exe


def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def command(exe=None, root=ROOT, delay=0):
    """開機時跑的：[python, YeepHub.pyw, --background（, --delay, 90）]。"""
    return [exe or sys.executable, os.path.join(root, "YeepHub.pyw"), "--background"] + delay_args(delay)


def enable(platform=None, env=None, exe=None, root=ROOT, run=None, reg=None, delay=0):
    """打開開機自動啟動。回傳寫在哪裡（登錄值或檔案路徑）；失敗丟 OSError。"""
    plat = _platform(platform)
    if _use_registry(platform, env):
        w = reg or _winreg()
        with w.CreateKeyEx(w.HKEY_CURRENT_USER, RUN_KEY, 0, w.KEY_SET_VALUE) as k:
            w.SetValueEx(k, VALUE, 0, w.REG_SZ, run_command(exe, root, delay))
        try:                                     # 以前在工作管理員關掉過：清掉那個選擇（你現在說要開）
            with w.OpenKey(w.HKEY_CURRENT_USER, APPROVED_KEY, 0, w.KEY_SET_VALUE) as k:
                w.DeleteValue(k, VALUE)
        except OSError:
            pass
        try:
            os.remove(_old_lnk(env))
        except OSError:
            pass
        return "HKCU\\" + RUN_KEY + "\\" + VALUE
    target = path(platform, env)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    script = os.path.join(root, "YeepHub.pyw")
    if plat == "win":
        icon = os.path.join(root, "assets", "yeephub.ico")
        ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_ps_quote(target)});"
              f"$s.TargetPath={_ps_quote(_pythonw(exe))};"
              f"$s.Arguments={_ps_quote(' '.join([chr(34) + script + chr(34), '--background'] + delay_args(delay)))};"
              f"$s.WorkingDirectory={_ps_quote(root)};"
              f"$s.IconLocation={_ps_quote(icon + ',0')};"
              f"$s.WindowStyle=7;"
              f"$s.Description={_ps_quote('Yeep Hub：開機時在背景開好')};"
              "$s.Save()")
        r = (run or subprocess.run)(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                     "-Command", ps], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    creationflags=CREATE_NO_WINDOW)
        if getattr(r, "returncode", 1) != 0 or (run is None and not os.path.isfile(target)):
            out = getattr(r, "stdout", b"") or b""
            raise OSError("建不了開機捷徑：" + (out.decode("utf-8", "replace") if isinstance(out, bytes) else out)[-200:])
        return target
    cmd = command(exe, root, delay)
    if plat == "mac":
        args = "".join(f"\n    <string>{_xml(a)}</string>" for a in cmd)
        text = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                f'<plist version="1.0">\n<dict>\n  <key>Label</key>\n  <string>{MAC_ID}</string>\n'
                f'  <key>ProgramArguments</key>\n  <array>{args}\n  </array>\n'
                f'  <key>RunAtLoad</key>\n  <true/>\n</dict>\n</plist>\n')
    else:
        text = ("[Desktop Entry]\nType=Application\nName=Yeep Hub\n"
                "Exec=" + " ".join('"' + a.replace('"', '\\"') + '"' for a in cmd) + "\n"
                "X-GNOME-Autostart-enabled=true\n")
    with open(target, "w", encoding="utf-8") as f:
        f.write(text)
    return target


def _xml(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def disable(platform=None, env=None, reg=None):
    """關掉開機自動啟動。回傳有沒有關到。"""
    if _use_registry(platform, env):
        done = False
        try:
            w = reg or _winreg()
            with w.OpenKey(w.HKEY_CURRENT_USER, RUN_KEY, 0, w.KEY_SET_VALUE) as k:
                w.DeleteValue(k, VALUE)
            done = True
        except OSError:
            pass
        try:
            os.remove(_old_lnk(env))
            done = True
        except OSError:
            pass
        return done
    try:
        os.remove(path(platform, env))
        return True
    except OSError:
        return False
