"""開機自動啟動 Yeep Hub（v0.11.0；使用者 2026-12-14：開機就在背景開好，AI 連線一直都在）。

只在你從「⋯」→「開機時在背景開 Yeep Hub」打勾時才做，取消就刪掉。開起來是藏在背景的（`--background`：
Windows 在右下角、Mac／Linux 縮到 Dock／工作列），不跳視窗。

- Windows：「啟動」資料夾（%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup）裡一個「Yeep Hub.lnk」，
  用 PowerShell 的 WScript.Shell 建（跟 tools/shortcut.py 一樣，不裝任何東西）。
- Mac：~/Library/LaunchAgents/tw.yeep.yeephub.plist（RunAtLoad）。
- Linux：~/.config/autostart/yeephub.desktop。
測試用 YEEPHUB_AUTOSTART_DIR 指到暫存資料夾，不碰真的開機設定；Windows 建捷徑的指令可以換掉（run=）。
"""
from __future__ import annotations

import os
import subprocess
import sys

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


def enabled(platform=None, env=None):
    return os.path.isfile(path(platform, env))


def _pythonw(exe=None):
    exe = exe or sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.isfile(cand) else exe


def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def command(exe=None, root=ROOT):
    """開機時跑的：[python, YeepHub.pyw, --background]。"""
    return [exe or sys.executable, os.path.join(root, "YeepHub.pyw"), "--background"]


def enable(platform=None, env=None, exe=None, root=ROOT, run=None):
    """打開開機自動啟動。回傳寫好的檔案路徑；失敗丟 OSError。"""
    plat = _platform(platform)
    target = path(platform, env)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    script = os.path.join(root, "YeepHub.pyw")
    if plat == "win":
        icon = os.path.join(root, "assets", "yeephub.ico")
        ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_ps_quote(target)});"
              f"$s.TargetPath={_ps_quote(_pythonw(exe))};"
              f"$s.Arguments={_ps_quote(chr(34) + script + chr(34) + ' --background')};"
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
    cmd = command(exe, root)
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


def disable(platform=None, env=None):
    """關掉開機自動啟動（刪那個檔）。回傳有沒有刪到。"""
    try:
        os.remove(path(platform, env))
        return True
    except OSError:
        return False
