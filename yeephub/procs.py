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


TEST_RUNNER = "Runner.Worker"       # GitHub 的 runner 真的在跑一個測試時才有這個程式（在等工作的是 Runner.Listener）


def tests_running(runner=None):
    """這台電腦正在跑別的測試嗎（v0.57.0）。只問「有沒有叫這個名字的程式」，不讀它在跑什麼、不連網；看不出來 → False（不擋收更新）。"""
    if os.environ.get("YEEPHUB_NO_RUNNER_CHECK") and runner is None:     # 測試：雲端和使用者的電腦上可能真的有 runner
        return False
    try:
        if sys.platform.startswith("win"):
            p = (runner or subprocess.run)(["tasklist", "/FI", f"IMAGENAME eq {TEST_RUNNER}.exe", "/NH", "/FO", "CSV"],
                                           capture_output=True, text=True, errors="replace", timeout=15, creationflags=CREATE_NO_WINDOW)
            return TEST_RUNNER.lower() in (p.stdout or "").lower()
        p = (runner or subprocess.run)(["pgrep", "-x", TEST_RUNNER], capture_output=True, text=True, timeout=15)
        return p.returncode == 0
    except (OSError, subprocess.SubprocessError, AttributeError):
        return False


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


CREATE_NEW_CONSOLE = 0x00000010
CREATE_NEW_PROCESS_GROUP = 0x00000200


def launch_command(path, platform=None):
    """怎麼在背景打開這個檔案 → (指令清單, Popen 的額外參數)；None = 交給系統（exe、.app）。

    Windows 的 .bat／.cmd：用 cmd /c 直接跑、不開黑色視窗（CREATE_NO_WINDOW）。舊版用 start，
    start 遇到 bat 會用 cmd /k 開一個留著提示字元的視窗，所以每次都多一個黑色視窗。
    .pyw／.py：用 pythonw（沒有主控台）。Mac 的 .command：用 bash 在背景跑，不開「終端機」。
    """
    platform = platform or sys.platform
    low = path.lower()
    if platform.startswith("win"):
        if low.endswith((".bat", ".cmd")):
            return ["cmd", "/d", "/c", path], {"creationflags": CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP}
        if low.endswith((".pyw", ".py")):
            return [_pythonw(), path], {"creationflags": CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP}
        return None
    if low.endswith((".command", ".sh")):
        return ["/bin/bash", path], {"start_new_session": True}
    if low.endswith((".pyw", ".py")):
        return [sys.executable, path], {"start_new_session": True}
    return None


def _pythonw(exe=None):
    exe = exe or sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.isfile(cand) else exe


def find_launch(folder, launch_list):
    for rel in launch_list:
        path = os.path.join(folder, *rel.split("/"))
        if os.path.exists(path):
            return rel, path
    return None, None


def split_args(text, platform=None):
    """「啟動參數」那一行 → 參數清單。用空白分開，"有空白的 參數" 用雙引號包起來算一個（Windows、Mac 都一樣）。"""
    text = (text or "").strip()
    if not text:
        return []
    out, cur, quoted, inq = [], "", False, False
    for ch in text:
        if ch == '"':
            inq = not inq
            quoted = True
        elif ch.isspace() and not inq:
            if cur or quoted:
                out.append(cur)
            cur, quoted = "", False
        else:
            cur += ch
    if cur or quoted:
        out.append(cur)
    return out


def launch(folder, launch_list, opener=None, log_path=None, popen=None, platform=None, args=None):
    """在背景打開軟體：apps.json 的 launch 清單裡第一個存在的檔案。

    回傳 (用了哪個檔, 程序或 None)；都沒有 → (None, None)。輸出寫進 log_path（開不起來時給你看）。
    args：「啟動參數」（v0.6.0），接在啟動檔後面；exe 有參數時改用 Popen 開（os.startfile 不能帶參數）。
    """
    rel, path = find_launch(folder, launch_list)
    if not rel:
        return None, None
    if opener:
        opener(path, folder)
        return rel, None
    platform = platform or sys.platform
    args = list(args or [])
    spec = launch_command(path, platform)
    if spec is None and args and platform.startswith("win"):
        spec = [path], {"creationflags": CREATE_NEW_PROCESS_GROUP}
    if spec is None:
        if platform.startswith("win"):
            os.startfile(path)  # noqa: S606 — 打開使用者自己裝的軟體（exe）
        elif platform == "darwin":
            subprocess.Popen(["open", path], cwd=folder)
        else:
            subprocess.Popen(["xdg-open", path], cwd=folder)
        return rel, None
    cmd, extra = spec
    if args and cmd[:3] == ["cmd", "/d", "/c"]:
        # bat 加參數：cmd /c 遇到兩對以上的引號會把頭尾的引號吃掉，所以整串再包一層、用 /s（照字面去掉最外層）
        cmd = 'cmd /d /s /c "' + subprocess.list2cmdline([path] + args) + '"'
    else:
        cmd = list(cmd) + args
    out = subprocess.DEVNULL
    if log_path:
        try:
            out = open(log_path, "w", encoding="utf-8", errors="replace")
        except OSError:
            out = subprocess.DEVNULL
    try:
        proc = (popen or subprocess.Popen)(cmd, cwd=folder, stdin=subprocess.DEVNULL, stdout=out,
                                           stderr=subprocess.STDOUT, **extra)
    finally:
        if out is not subprocess.DEVNULL:
            out.close()           # 子程式自己還開著這個檔
    return rel, proc


def launch_visible(folder, launch_list, platform=None, popen=None):
    """「用一般視窗開」：開不起來時，用看得到的視窗再跑一次，才看得到錯誤訊息。"""
    rel, path = find_launch(folder, launch_list)
    if not rel:
        return None
    platform = platform or sys.platform
    popen = popen or subprocess.Popen
    if platform.startswith("win") and path.lower().endswith((".bat", ".cmd")):
        popen(["cmd", "/d", "/k", path], cwd=folder, creationflags=CREATE_NEW_CONSOLE)
    elif platform == "darwin":
        popen(["open", "-a", "Terminal", path], cwd=folder)
    else:
        popen(["xdg-open" if not platform.startswith("win") else "explorer", path], cwd=folder)
    return rel


def wait_early_exit(proc, seconds=20):
    """剛打開的程式在 seconds 秒內就結束而且回報錯誤 → 回傳結束代碼；還在跑或正常結束 → None。"""
    if proc is None:
        return None
    try:
        code = proc.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return None
    except Exception:  # noqa: BLE001
        return None
    return code if code else None


def tail(path, lines=15):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-lines:]).strip()
    except OSError:
        return ""
