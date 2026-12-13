"""Windows 工作列的右鍵選單（Jump List）：列出最近用過的軟體，點一下就打開。

點選單裡的軟體 → pythonw YeepHub.pyw --open <軟體> → 在背景打開那個軟體，不開 Yeep Hub 的視窗
（打不開時才開 Yeep Hub，卡片上會寫原因）。
選單由 jumplist.ps1 寫給 Windows（只放 ASCII；中文的名字放在 JSON 檔裡傳過去）。
只在打開 Yeep Hub、從 Yeep Hub 打開軟體之後更新，背景不跑任何東西。
"""
import json
import os
import subprocess
import sys

from . import APP_ID, ROOT

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jumplist.ps1")
CATEGORY = "最近用過"
MAX_ITEMS = 6
CREATE_NO_WINDOW = 0x08000000


def pythonw(exe=None):
    exe = exe or sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.isfile(cand) else exe


def recent(hub, limit=MAX_ITEMS):
    """最近從 Yeep Hub 打開過、而且現在還找得到資料夾的軟體（新的在前）。"""
    opens = hub.store.section("opens")
    out = []
    for app in hub.apps(include_hub=False):
        rec = opens.get(app["id"]) or {}
        if not rec.get("at"):
            continue
        folder = hub.folder(app)
        if not folder or not os.path.isdir(folder):
            continue
        out.append((float(rec["at"]), app))
    out.sort(key=lambda x: -x[0])
    return [app for _, app in out[:limit]]


def spec(hub, app_id=APP_ID, exe=None, root=ROOT, limit=MAX_ITEMS):
    script = os.path.join(root, "YeepHub.pyw")
    icon = os.path.join(root, "assets", "yeephub.ico")
    items = [{"title": app["name"], "target": pythonw(exe), "args": f'"{script}" --open {app["id"]}',
              "cwd": root, "icon": icon, "desc": f"打開 {app['name']}"} for app in recent(hub, limit)]
    return {"app_id": app_id, "category": CATEGORY, "items": items}


def command(spec_path, delete=False):
    cmd = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", SCRIPT,
           "-Spec", spec_path]
    return cmd + (["-Delete"] if delete else [])


def write(data, spec_path, run=subprocess.run, delete=False):
    """把選單交給 Windows。回傳 (成功嗎, 訊息)。"""
    os.makedirs(os.path.dirname(os.path.abspath(spec_path)), exist_ok=True)
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    kw = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "timeout": 120}
    if sys.platform.startswith("win"):
        kw["creationflags"] = CREATE_NO_WINDOW
    try:
        r = run(command(spec_path, delete), **kw)
    except Exception as e:  # noqa: BLE001
        return False, str(e)
    out = r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, bytes) else (r.stdout or "")
    return getattr(r, "returncode", 1) == 0 and "ok" in out, out.strip()


def update(hub, platform=None, run=subprocess.run, exe=None):
    """更新工作列的右鍵選單（只在 Windows）。失敗不影響任何東西，只回傳 False。"""
    if not (platform or sys.platform).startswith("win"):
        return False
    try:
        data = spec(hub, exe=exe)
        ok, _ = write(data, os.path.join(hub.data_dir, "jumplist.json"), run=run)
        return ok
    except Exception:  # noqa: BLE001
        return False


def update_in_background(hub, platform=None):
    import threading
    threading.Thread(target=update, args=(hub, platform), daemon=True).start()
