"""建立 Yeep Hub 的捷徑（桌面＋開始功能表），雙擊 安裝捷徑.bat 會跑這個。只建捷徑，不裝任何套件。

建好之後：在桌面的「Yeep Hub」捷徑上按右鍵 → 釘選到工作列（Windows 11：顯示其他選項 → 釘選到工作列）。
捷徑帶著 Yeep Hub 自己的工作列身分（AppUserModelID），所以 Yeep Hub 在工作列上是自己一格、用自己的圖示，
不會和其他用 pythonw 開的程式併在一起。v0.3.0 以前建的捷徑：再雙擊一次 安裝捷徑.bat，然後重新釘選。
Mac：在 Finder 把 YeepHub 資料夾裡的 YeepHub.command 拖到 Dock。
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "Yeep Hub"
APP_ID = "Yeep112.YeepHub"  # 和 yeephub.APP_ID 一樣（這支工具不 import yeephub，測試會確認兩個一致）
SET_ID = os.path.join(os.path.dirname(os.path.abspath(__file__)), "set_app_id.ps1")


def pythonw(exe=None):
    exe = exe or sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.isfile(cand) else exe


def targets(env=None):
    env = env or os.environ
    out = []
    desk = os.path.join(env.get("USERPROFILE", os.path.expanduser("~")), "Desktop")
    if os.path.isdir(desk):
        out.append(desk)
    appdata = env.get("APPDATA")
    if appdata:
        out.append(os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs"))
    return out


def ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def set_id_command(lnk, app_id=APP_ID, read=False):
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", SET_ID, "-Lnk", lnk]
    return cmd + (["-Read"] if read else ["-Id", app_id])


def set_app_id(lnk, app_id=APP_ID, run=subprocess.run):
    """把捷徑的工作列身分設成 Yeep Hub 的，釘選後才會和開著的 Yeep Hub 視窗是同一格。
    設不成功只回傳 False：捷徑照樣能用，只是工作列可能多一格。"""
    try:
        r = run(set_id_command(lnk, app_id), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return getattr(r, "returncode", 1) == 0
    except Exception:  # noqa: BLE001
        return False


def read_app_id(lnk, run=subprocess.run):
    r = run(set_id_command(lnk, read=True), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, bytes) else (r.stdout or "")
    return out.strip().splitlines()[-1].strip() if out.strip() else ""


def make(folder, root=ROOT, exe=None, run=subprocess.run, warn=print):
    """在 folder 建 Yeep Hub.lnk，並設好工作列身分。回傳捷徑路徑。"""
    os.makedirs(folder, exist_ok=True)
    lnk = os.path.join(folder, NAME + ".lnk")
    script = os.path.join(root, "YeepHub.pyw")
    icon = os.path.join(root, "assets", "yeephub.ico")
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({ps_quote(lnk)});"
          f"$s.TargetPath={ps_quote(pythonw(exe))};"
          f"$s.Arguments={ps_quote(chr(34) + script + chr(34))};"
          f"$s.WorkingDirectory={ps_quote(root)};"
          f"$s.IconLocation={ps_quote(icon + ',0')};"
          f"$s.Description={ps_quote('Yeep Hub：打開、更新 Yeep 的軟體')};"
          "$s.Save()")
    run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], check=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if not set_app_id(lnk, run=run):
        warn("！捷徑建好了，但沒設好工作列身分：釘選後工作列可能會多一格 Yeep Hub。")
    return lnk


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not sys.platform.startswith("win"):
        print("這個只在 Windows 用。Mac：把 YeepHub.command 拖到 Dock。")
        return 0
    try:
        import tkinter  # noqa: F401
    except Exception:  # noqa: BLE001
        print("✗ 這個 Python 沒有 tkinter（畫面用的），請用 python.org 或 Anaconda 的 Python。")
        return 1
    folders = argv or targets()
    for f in folders:
        try:
            print("✓ 建好捷徑：", make(f))
        except Exception as e:  # noqa: BLE001
            print("✗ 建不了捷徑：", f, e)
            return 1
    print("\n要釘選到工作列：在桌面的「Yeep Hub」捷徑上按右鍵 → 釘選到工作列"
          "（Windows 11 要先按「顯示其他選項」）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
