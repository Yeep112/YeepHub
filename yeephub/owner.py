"""擁有者模式：只在有開發資料夾的電腦上出現（例如 D:\\MagicTool 是 GitHub Desktop 的資料夾、旁邊有收更新.bat）。

先決條件（v0.64.0）：這台電腦要有驗證得過的發佈私鑰（this_is_owner）；沒有的話下面都不看，一律是一般使用者的畫面。
每個軟體的判斷方式：apps.json 的 owner.clone 資料夾存在、裡面有 .git 和收更新的 bat；有寫 signing_key 的軟體
（Tallomi、LowTempAnalysis）還要那個簽章金鑰檔在這台電腦上。不要密碼。
「收更新」按鈕：在新視窗執行那個資料夾的收更新 bat（跟你自己雙擊一樣），Yeep Hub 等它結束、記下花了多久。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

from . import config

CREATE_NEW_CONSOLE = 0x00000010
CREATE_NO_WINDOW = 0x08000000


def needs_git(app):
    """開發資料夾要不要是 git 副本：pending 是 GitHub 分支的要（收更新用 git）；
    Tallomi（pending 是更新包 update.json）的「開發資料夾」就是程式資料夾 D:\\pennyworth，不是 git 副本（2026-12-14：卡片上因此沒有收更新）。"""
    kind = (((app.get("owner") or {}).get("pending")) or {}).get("kind", "branch")
    return kind != "tallomi_update_json"


def dev_folder_ok(app, clone, exists=os.path.exists):
    if not clone:
        return False
    return exists(os.path.join(clone, ".git")) if needs_git(app) else exists(clone)


def detect(app, exists=os.path.exists):
    """這台電腦是不是這個軟體的擁有者 → {clone, receive, key} 或 None。"""
    own = app.get("owner") or {}
    clone = config.expand(own.get("clone", ""))
    if not dev_folder_ok(app, clone, exists):
        return None
    receive = os.path.join(clone, own.get("receive", "收更新.bat"))
    if not exists(receive):
        return None
    key = own.get("signing_key")
    if key and not exists(config.expand(key)):
        return None
    return {"clone": clone, "receive": receive, "key": bool(key)}


def this_is_owner(apps, exists=os.path.exists):
    """這台電腦是不是擁有者的（v0.64.0，使用者 2026-12-26「分享出去的軟體都是使用者介面」）：至少有一個軟體的發佈私鑰驗證得過。
    只有開發資料夾不算：公開 repo 誰都能下載，放到一樣的位置就會有 .git 和收更新.bat。"""
    return any(key_verified(a, exists) for a in apps)


def key_verified(app, exists=os.path.exists):
    """這台電腦有沒有這個軟體「真的」發佈私鑰：私鑰算出的公鑰要和 apps.json 寫的公鑰一樣
    （只放一個同名的假檔案不算；跟 LowTempAnalysis 判斷擁有者的方式一樣）。
    給 AI 連線判斷「是不是擁有者的電腦」用：只有擁有者的 AI 能打開軟體、收更新，其他人的 AI 只能看。
    私鑰只在這台電腦上讀、算完就丟，不存、不傳出去。"""
    own = app.get("owner") or {}
    pub = (((app.get("published") or {}).get("signature")) or {}).get("pubkey")
    path = config.expand(own.get("signing_key", ""))
    if not pub or not path or not exists(path):
        return False
    from . import signing
    try:
        with open(path, encoding="utf-8") as f:
            secret = signing.read_pubkey_text(f.read())      # 同樣是「第一個不是 # 的那行，32 bytes 的 hex」
        return bool(secret) and signing.public_key(secret) == bytes.fromhex(pub)
    except (OSError, ValueError):
        return False


def can_receive(pend):
    """(可以按嗎, 原因)。雲端測試沒過 → 不能按。"""
    if not pend:
        return False, "沒有待收的更新"
    if pend.get("same_as_main"):
        return False, "這一版已經發佈過了"
    if pend.get("main_relation") == "diverged":
        return False, "pending 沒有接在最新的 main 後面（收更新會停下來）：請 Claude 重新整理 pending"
    state = pend.get("ci_state")
    if state == "failure":
        return False, "雲端測試沒有通過，不能收"
    if state == "running":
        return True, "雲端測試還在跑：收更新會等它跑完（最多 15 分鐘）"
    if state == "none":
        return True, "還沒有雲端測試紀錄：收更新會等，沒有紀錄就不發佈"
    if state == "no_cloud":                    # v0.20.0：照更新包寫的原因說（額度用完／runner 沒在跑…），不再一律說額度用完
        return True, pend.get("ci_text") or "這一版沒跑雲端測試：收更新會在你電腦上完整測試，要你按 Y 才發佈"
    return True, ""


RECEIVE_END = "===== 收更新結束。看完上面的訊息後，按任意鍵關閉這個視窗 ====="
AUTO_CLOSE_S = 20
RECEIVE_END_AUTO = "===== 收更新結束。20 秒後自動關閉，按任意鍵馬上關 ====="     # 一次收好幾個時（v0.9.0）


CONSOLE_TAIL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "console_tail.ps1")


def _tail_part(log):
    """bat 跑完、視窗停下來之前：同一個視窗的 PowerShell 把畫面最後幾十行存起來（v0.10.0；收更新沒發佈時看得到原因）。
    bat 本身不動（還是不帶參數）；PowerShell 出錯也不影響（2>nul，腳本自己也吃掉錯誤）。"""
    if not log:
        return ""
    return (f' & powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{CONSOLE_TAIL}"'
            f' -Out "{log}" 2>nul')


def decode_line(raw):
    """一行輸出 → 文字：先試 UTF-8（Python 的字），不行就用這台電腦的編碼（cmd、git 的字，例如 cp950）。"""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    for enc in ("cp950", "mbcs"):          # 先 cp950（繁中 Windows）；英文 Windows 的 mbcs 是 cp1252，幾乎什麼都「讀得懂」，放後面
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace")


def pump_output(stream, log=None, on_line=None):
    """把背景收更新的輸出一行一行存進 log（UTF-8），每一行也交給 on_line。讀到結束才回來。"""
    f = None
    try:
        if log:
            os.makedirs(os.path.dirname(log) or ".", exist_ok=True)
            f = open(log, "w", encoding="utf-8")
        for raw in iter(stream.readline, b""):
            text = decode_line(raw.rstrip(b"\r\n"))
            if f is not None:
                f.write(text + "\n")
                f.flush()
            if on_line is not None and text.strip():
                try:
                    on_line(text)
                except Exception:  # noqa: BLE001 — 顯示進度出錯不能讓收更新停下來
                    pass
    finally:
        if f is not None:
            f.close()


CONFIRM_ENV = "YEEP_RECEIVE_CONFIRMED"


def honors_confirm(clone, marker):
    """開發資料夾裡的收更新程式認不認得 YEEP_RECEIVE_CONFIRMED（v0.13.0）：檔案裡有這個字才算。
    舊版的收更新（還沒收到新版之前）不認得 → 照舊開視窗問你。"""
    if not clone or not marker or ".." in str(marker).replace("\\", "/").split("/"):
        return False
    try:
        with open(os.path.join(clone, marker), "rb") as f:
            return CONFIRM_ENV.encode("ascii") in f.read(2 * 1024 * 1024)
    except OSError:
        return False


def background_command(info, platform=None):
    """收更新在背景跑（v0.12.0，Windows）：不開視窗，輸出由 Yeep Hub 接走存成紀錄。bat 一樣不帶參數、不加 pause。
    只用在收更新程式不會問你任何問題的軟體（apps.json 的 owner.receive_asks 不是 true）。"""
    bat = info["receive"]
    return f'cmd /d /s /c "call "{bat}""', {"creationflags": CREATE_NO_WINDOW}


def receive_command(info, platform=None, auto_close=False, log=None):
    """收更新要跑的指令 → (指令, Popen 的額外參數)。

    只跑 bat 本身、不帶任何參數（跟你雙擊一樣）。v0.1.0 用 `start 收更新 /wait ...`：start 把沒加引號的
    「收更新」當成要執行的程式，後面的 /wait cmd /c ... 全部變成 bat 的參數，Inspectr、Notebook Launcher
    的收更新（PowerShell，會讀參數）就因為參數不對而停下來。

    Windows 上 bat 跑完後視窗不會馬上關掉（v0.4.0）：多印一行「收更新結束」再等你按任意鍵，
    沒發佈成功時看得到最後的訊息。cmd /s /c 會拿掉最外面一對引號，其他照原樣執行。
    """
    platform = platform or sys.platform
    bat = info["receive"]
    if platform.startswith("win"):
        if auto_close:
            # 一次收好幾個（v0.9.0）：跑完 20 秒自己關，下一個才接得下去；沒發佈的話 Yeep Hub 會停下來說，
            # 按那張卡片的收更新可以再跑一次、看完整的訊息（那時候照舊等你按鍵）。bat 本身一樣不帶參數。
            line = (f'cmd /d /s /c "call "{bat}"{_tail_part(log)} & echo. & echo {RECEIVE_END_AUTO}'
                    f' & timeout /t {AUTO_CLOSE_S} >nul"')
        else:
            line = f'cmd /d /s /c "call "{bat}"{_tail_part(log)} & echo. & echo {RECEIVE_END} & pause >nul"'
        return line, {"creationflags": CREATE_NEW_CONSOLE}
    if platform == "darwin":
        return ["open", "-W", "-a", "Terminal", bat], {}
    return ["bash", bat], {}


FINISH_POLL_S = 2.0      # 開視窗收更新時：每 2 秒看一下收更新程式是不是已經寫了「收完」（v0.23.0）
TAIL_WAIT_S = 10.0       # 寫了「收完」之後最多再等 10 秒，讓視窗把最後幾行存成紀錄（沒發佈時看原因）


def wait_receive(proc, finished=None, log=None, poll=FINISH_POLL_S, tail_wait=TAIL_WAIT_S,
                 clock=time.monotonic, sleep=time.sleep):
    """等收更新結束 → 結束代碼；收更新程式已經寫了「收完」（receivemark 的 done）、視窗還停在「按任意鍵」時回傳 None（v0.23.0）。

    以前一定等到視窗關掉才算收完：收更新早就發佈了，你沒去按那個視窗，卡片和動態島就一直寫「收更新視窗執行中」，
    看起來像跑了好幾個小時。現在看到「收完」就不等了，視窗留著讓你看，之後自己關（或按任意鍵）。"""
    if finished is None:
        return proc.wait()
    while True:
        try:
            return proc.wait(timeout=poll)
        except subprocess.TimeoutExpired:
            pass
        except TypeError:                # 測試用的假程式不收 timeout：照舊等它結束
            return proc.wait()
        try:
            done = bool(finished())
        except Exception:  # noqa: BLE001 — 讀不到紀錄就照舊等視窗關掉
            done = False
        if done:
            end = clock() + tail_wait
            while log and not os.path.exists(log) and clock() < end and proc.poll() is None:
                sleep(0.5)
            return proc.poll()


def run_receive(info, popen=None, platform=None, auto_close=False, mark=True, log=None, background=False,
                on_line=None, confirmed=False, finished=None):
    """在新的視窗執行收更新 bat（看得到、可以按 Y），等它結束。回傳 (結束代碼, 秒)。
    log：Windows 上把收更新視窗最後幾十行存到這個檔（v0.10.0）。
    background（v0.12.0，只有 Windows）：不開視窗，整個輸出存到 log、每一行也交給 on_line（卡片顯示進度）。
    finished（v0.23.0）：開視窗時用；回傳 True＝收更新程式已經寫了「收完」，不用等你關視窗（見 wait_receive）。"""
    popen = popen or subprocess.Popen
    t0 = time.monotonic()
    background = bool(background and (platform or sys.platform).startswith("win"))
    if background:
        cmd, extra = background_command(info, platform)
    else:
        cmd, extra = receive_command(info, platform, auto_close, log=log)
    # 讓收更新知道是 Yeep Hub 叫它跑的（yeep-core receivemark：資料夾那邊之後看得到「上次從 Yeep Hub 收了 …」）。
    # 只多一個環境變數，bat 本身不帶參數；直接雙擊沒有這個變數，就記成「資料夾的收更新」。
    env = dict(os.environ, YEEP_RECEIVE_BY="yeephub")
    env.pop("YEEP_RECEIVE_CONFIRMED", None)
    if confirmed:
        # 你在 Yeep Hub 按「收更新」時已經確認過（不是 AI 叫的，v0.13.0）：認得這個變數的收更新程式就不再問「收下並發佈？」
        env["YEEP_RECEIVE_CONFIRMED"] = "1"
    if background:
        env["PYTHONIOENCODING"] = "utf-8"          # 輸出接到 Yeep Hub（不是主控台）：Python 的字用 UTF-8，紀錄才不會亂碼
        extra = dict(extra, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    extra = dict(extra, env=env)
    from .yeep_core import receivemark as RM
    # Mac 的 Terminal 傳不了環境變數：留一次性標記（收更新開始時讀到就刪）。只放在 git 副本的 .git 裡：
    # Tallomi 的程式資料夾（沒有 .git）不放，免得收更新檢查檔案時多一個不認得的檔
    marked = mark and os.path.isdir(os.path.join(info["clone"], ".git")) and RM.mark_hub(info["clone"])
    try:
        proc = popen(cmd, cwd=info["clone"], **extra)
        if background and getattr(proc, "stdout", None) is not None:
            pump_output(proc.stdout, log, on_line)
        code = proc.wait() if background else wait_receive(proc, finished, log)
    finally:
        if marked:
            RM.clear_hub_mark(info["clone"])     # 舊版的收更新不會刪：這裡收尾，之後在資料夾雙擊不會被誤記成 Yeep Hub
    return code, time.monotonic() - t0
