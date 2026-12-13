"""軟體是不是正在開著、怎麼請它關掉、怎麼打開。

正在開著 = 有程式的指令列或執行檔在這個安裝資料夾裡（Windows 用 PowerShell 的 Win32_Process 讀，
只讀不改；讀不到就回傳 None = 不知道，畫面會照實說）。
關掉 = 送「請關閉」給它（Windows：taskkill 不加 /F，等於按視窗的 ×，軟體自己會問要不要存檔），不強制結束。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

CREATE_NO_WINDOW = 0x08000000


def _norm(p):
    return os.path.normcase(os.path.abspath(p)).rstrip("\\/")


def list_processes(runner=None):
    """[(pid, 指令列)]；讀不到回傳 None。"""
    runner = runner or subprocess.run
    try:
        if sys.platform.startswith("win"):
            ps = ("Get-CimInstance Win32_Process | ForEach-Object { \"$($_.ProcessId)`t$($_.ExecutablePath) "
                  "$($_.CommandLine)\" }")
            p = runner(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=15, creationflags=CREATE_NO_WINDOW)
        else:
            p = runner(["ps", "-eo", "pid=,args="], capture_output=True, text=True, timeout=15)
        if p is None or getattr(p, "returncode", 1) != 0:
            return None
    except (OSError, subprocess.SubprocessError):
        return None
    out = []
    for line in p.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        head, _, rest = line.replace("\t", " ", 1).partition(" ")
        if head.isdigit():
            out.append((int(head), rest))
    return out


def running_in(folder, procs, me=None):
    """procs 裡在 folder 裡面跑的程式的 pid（不含 Yeep Hub 自己）。"""
    if not folder:
        return []
    me = os.getpid() if me is None else me
    key = _norm(folder).lower()
    hits = []
    for pid, cmd in procs or []:
        if pid == me:
            continue
        low = os.path.normcase(cmd).lower()
        if key + os.sep in low or key + "\\" in low or key + "/" in low or low.endswith(key):
            hits.append(pid)
    return hits


def is_running(folder, runner=None):
    """True / False；不知道 → None。"""
    procs = list_processes(runner)
    if procs is None:
        return None
    return bool(running_in(folder, procs))


def ask_close(pids, runner=None):
    """請這些程式關掉（不強制）。"""
    runner = runner or subprocess.run
    for pid in pids:
        try:
            if sys.platform.startswith("win"):
                runner(["taskkill", "/PID", str(pid)], capture_output=True, timeout=10, creationflags=CREATE_NO_WINDOW)
            else:
                os.kill(pid, 15)
        except (OSError, subprocess.SubprocessError):
            pass


def wait_closed(folder, seconds=30, runner=None, sleep=time.sleep):
    """等到資料夾裡沒有程式在跑（最多 seconds 秒）；回傳 True = 都關了。"""
    end = time.monotonic() + seconds
    while True:
        if is_running(folder, runner) is False:
            return True
        if time.monotonic() >= end:
            return False
        sleep(1)


def launch(folder, launch_list, opener=None):
    """打開軟體：apps.json 的 launch 清單裡第一個存在的檔案。回傳用了哪個檔；都沒有 → None。"""
    for rel in launch_list:
        path = os.path.join(folder, *rel.split("/"))
        if not os.path.exists(path):
            continue
        if opener:
            opener(path, folder)
        elif sys.platform.startswith("win"):
            if path.lower().endswith((".bat", ".cmd")):
                subprocess.Popen(["cmd", "/c", "start", "", "/min", path], cwd=folder, creationflags=CREATE_NO_WINDOW)
            else:
                os.startfile(path)  # noqa: S606 — 打開使用者自己裝的軟體
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path], cwd=folder)
        else:
            subprocess.Popen(["xdg-open", path], cwd=folder)
        return rel
    return None
