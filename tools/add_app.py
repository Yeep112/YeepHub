"""把一個新軟體加進 Yeep Hub 的清單（v0.44.0）。讀那個軟體自己的 yeep.json，會做的都做，剩下要人看的列出來。

    python tools/add_app.py D:\\NewTool                看會加什麼（什麼都不改）
    python tools/add_app.py D:\\NewTool --write        真的寫
    python tools/add_app.py Yeep112/NewTool --write    從 GitHub 的 main 抓（暫存，用完就刪）
        --clone D:\\資料夾       擁有者的開發資料夾（預設 D:\\<repo 名字>）
        --description "…"       網站卡片上的說明（預設用 yeep.json 的 tagline）
        --key "路徑"            有簽章的軟體：私鑰放在那台電腦的哪裡（只寫位置，不讀、不碰私鑰）

會做：docs/apps.json 加在最後一個（示範資料照順序，插中間會讓一堆測試跟著變）、docs/icons/<id>.png（128×128）、
docs/covers/<id>.svg（封面牆上的那張圖：它自己的 cover，或先用自動圖樣）、docs/交接.md 一列、README 和 CLAUDE.md 第一段的軟體名單。
測試裡的軟體數量照清單算，不用改。
不會做（印出來）：那個軟體的共用規則（隱私、測試；tools/privacy_rule.py）、截圖和 tools/capture_shots.py 的一步、更新說明、版本號、worklog。不 commit、不 push。
yeep.json 是別人寫的資料：用 localapps.validate 檢查過才用，不執行那個資料夾裡的任何東西。
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from yeephub import config, covers, fsutil, localapps  # noqa: E402
from tools import cover_preview, launch_check, privacy_rule  # noqa: E402

REPO_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_.-]*/[A-Za-z0-9_-][A-Za-z0-9_.-]*$")
ASKS = re.compile(r"\binput\s*\(|Read-Host|set\s+/p\b", re.I)        # 收更新會問問題的寫法（docs/rules.md 第 51 條）
COMMENT = re.compile(r"^\s*(#|rem\b|::)", re.I)


class AddError(ValueError):
    pass


def _read(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def receive_bat(folder):
    for name in ("收更新.bat", "receive_update.bat"):
        if os.path.isfile(os.path.join(folder, name)):
            return name
    return None


def receive_asks(folder, bat):
    """收更新會不會停下來問問題：會（或有可能）→ 那幾行。寧可多說：背景收更新時沒有人回答。"""
    hits = []
    paths = [os.path.join(folder, bat)] + [os.path.join(folder, "tools", n) for n in ("receive.py", "receive_update.py", "receive.ps1")]
    for p in paths:
        for i, line in enumerate(_read(p).splitlines(), 1):
            if ASKS.search(line) and not COMMENT.match(line):
                hits.append(f"{os.path.relpath(p, folder)}:{i}")
    return hits


def build_entry(man, folder, clone=None, description=None, key=None, today=None):
    """yeep.json（檢查過的）＋資料夾 → (apps.json 的一筆, 要人看的事)。"""
    todo = []
    for k in ("repo", "version"):
        if not man.get(k):
            raise AddError(f"yeep.json 少了 {k}：清單裡的軟體一定要有")
    name = man["repo"].split("/")[1]
    clone = clone or "D:\\" + name
    app = {"id": man["id"], "name": man["name"]}
    if man.get("accepts"):
        app["accepts"] = list(man["accepts"])
    app["tagline"] = man.get("tagline", "")
    if man.get("plain"):                               # 卡片上給完全不懂的人看的那一句：yeep.json 有寫就一定要帶過來（不然比對會說不一樣，加不進去）
        app["plain"] = man["plain"]
    app["description"] = description or man.get("tagline", "")
    if not description:
        todo.append("description 先用 tagline：網站上的說明想寫長一點就改 docs/apps.json")
    app["repo"] = man["repo"]
    app["icon"] = f"icons/{man['id']}.png"
    launch = list(man["launch"])
    mac = any(x.lower().endswith((".command", ".app")) for x in launch) or \
        any(n.endswith(".command") for n in os.listdir(folder))
    if man.get("release"):
        app["platforms"] = [p for p in ("windows", "mac") if p in man["release"]] or ["windows"]
        app["published"] = {"kind": "github_release", "assets": dict(man["release"])}
        entry = None                                   # 下載連結由 published.assets 來（和兩個 launcher 一樣）
    else:
        if not os.path.isfile(os.path.join(folder, "release.json")):
            raise AddError("repo 沒有 release.json（main_release_json 要讀它的 version、notes），yeep.json 也沒有寫 release")
        app["platforms"] = ["windows"] + (["mac"] if mac else [])
        app["published"] = {"kind": "main_release_json"}
        entry = {"label": "電腦版", "download": "main_zip", "note": f"下載後解壓縮，雙擊 {launch[0]}。"}
    if entry:
        app["entries"] = [entry]
        dirs = [clone, "%USERPROFILE%\\" + name]
    else:                                              # Release 裝在自己的位置：開發資料夾只有原始碼（docs/rules.md 第 83 條）
        dirs = ["%LOCALAPPDATA%\\Programs\\" + name, "%USERPROFILE%\\" + name]
    app["install"] = {"folder_name": name, "default_dirs": dirs, "launch": launch,
                      "version_probe": [dict(man["version"])], "preserve": [".git", "__pycache__"] + list(man.get("keep", []))}
    if not man.get("keep"):
        todo.append("install.preserve：這個軟體的設定、資料如果放在程式資料夾裡，要加進去（不然更新會蓋掉）")
    bat = receive_bat(folder)
    if bat:
        own = {"clone": clone, "receive": bat, "pending": {"kind": "branch", "version_from": dict(man["version"])}}
        asks = receive_asks(folder, bat)
        if asks:
            own["receive_asks"] = True
            todo.append("收更新好像會問問題（" + "、".join(asks[:4]) + "）→ 先寫 receive_asks: true（一定開視窗）；確定不會問才拿掉")
        if key:
            own["signing_key"] = key
        app["owner"] = own
        if "receivemark" not in _read(os.path.join(folder, "tools", "receive.py")):
            todo.append("它的收更新還沒接 receivemark（兩邊收更新互相提醒，docs/rules.md 第 44 條）")
        if not os.path.isfile(os.path.join(folder, "tools", "gate.json")):
            todo.append("它的收更新還沒有「舊版檢查新版」（yeep-core 的 updategate 加 tools/gate.json；CLAUDE.md「更新不能自己放寬保護」，新軟體第一版就要有）")
    else:
        todo.append("沒有收更新 bat：清單會加，但卡片上不會有「收更新」")
    app["screenshot"] = f"shots/{man['id']}.png"
    if man.get("group"):
        app["group"] = man["group"]
    else:
        todo.append("yeep.json 沒有 group：會放在「其他」")
    if man.get("color"):
        app["color"] = man["color"]
    app["added"] = (today or datetime.date.today()).isoformat()
    return app, todo


def insert_app(text, app):
    """apps.json 的文字後面加一筆，其他一個字都不動。"""
    end = text.rstrip()
    tail = "\n  }\n ]\n}"
    if not end.endswith(tail):
        raise AddError("docs/apps.json 結尾的格式和預期的不一樣，不敢自動改")
    body = "\n".join("  " + ln for ln in json.dumps(app, ensure_ascii=False, indent=1).splitlines())
    return end[:-len("\n ]\n}")] + ",\n" + body + "\n ]\n}\n"


def insert_handover(text, app):
    """docs/交接.md 的表格（每個軟體）最後加一列。"""
    lines = text.splitlines()
    head = next((i for i, ln in enumerate(lines) if ln.startswith("| 軟體 | 開發資料夾")), None)
    if head is None:
        raise AddError("docs/交接.md 找不到「每個軟體」的表格")
    end = head
    while end + 1 < len(lines) and lines[end + 1].startswith("|"):
        end += 1
    own = app["owner"]
    key = f"`{own['signing_key']}`" if own.get("signing_key") else "沒有"
    lines.insert(end + 1, f"| {app['name']} | `{own['clone']}` | `{own['receive']}` | {key} | 公開 repo `{app['repo']}` |")
    return "\n".join(lines) + "\n"


def insert_name(text, name, last):
    """README、CLAUDE.md 第一段「…、Daybook、Inspectr…」：接在清單上一個軟體的名字後面。找不到就不改。"""
    m = re.search(r"^一個地方打開、更新 Yeep 的所有軟體.*$", text, re.M)
    if not m or f"、{last}" not in m.group(0) or f"、{name}" in m.group(0):
        return text
    line = re.sub("、" + re.escape(last) + r"(（[^）]*）)?", lambda g: g.group(0) + "、" + name, m.group(0), count=1)
    return text[:m.start()] + line + text[m.end():]


def make_icon(src, dst):
    """縮成 128×128 的 PNG。要 Pillow（只有這個工具用；Yeep Hub 本身不裝）。"""
    try:
        from PIL import Image
    except ImportError:
        raise AddError("做圖示要 Pillow：python -m pip install pillow（只在跑這個工具的電腦上要）")
    with Image.open(src) as im:
        im = im.convert("RGBA")
        im.thumbnail((128, 128), Image.LANCZOS)
        out = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        out.paste(im, ((128 - im.width) // 2, (128 - im.height) // 2))
        out.save(dst, optimize=True)


def cover_of(man, folder):
    """封面檔 → (SVG 文字, 要人看的事)。yeep.json 自己帶的（看得懂才用），沒有就照顏色先做一張自動圖樣。"""
    own = man.get("cover")
    if own and own not in covers.PATTERNS:
        text = _read(os.path.join(folder, *own.replace("\\", "/").split("/")))
        try:
            covers.parse(text)
            return text, []
        except ValueError as e:
            note = f"yeep.json 的 cover 看不懂（{e or own}）：先用自動圖樣"
    else:
        note = "封面先用自動圖樣"
    text = covers.auto_svg(covers.pattern_of(man), man.get("color") or "#4f6bed")
    return text, [f"{note}。想要自己的圖就改 docs/covers/{man['id']}.svg（格式在 yeephub/covers.py 最上面；"
                  f"python tools/cover_preview.py {man['id']} 看畫出來的樣子）"]


def plan(folder, root=ROOT, **kw):
    """→ (app, {相對路徑: 新內容}, 圖示的來源, 要人看的事)。只讀，不寫。"""
    try:
        with open(os.path.join(folder, localapps.MANIFEST), encoding="utf-8-sig") as f:
            raw = json.load(f)
    except (OSError, ValueError) as e:
        raise AddError(f"讀不到 {localapps.MANIFEST}：{e}")
    try:
        man = localapps.validate(raw)
    except ValueError as e:
        raise AddError(f"yeep.json 有問題：{e}")
    if isinstance(raw.get("accepts"), list):          # validate 不收 accepts（只有清單裡的用得到）；格式由 config.validate 檢查
        man["accepts"] = raw["accepts"]
    app, todo = build_entry(man, folder, **kw)
    apps_path = os.path.join(root, "docs", "apps.json")
    old = _read(apps_path)
    cfg = json.loads(old)
    if any(a["id"] == app["id"] for a in cfg["apps"]):
        raise AddError(f"清單裡已經有 {app['id']} 了")
    files = {"docs/apps.json": insert_app(old, app)}
    new = json.loads(files["docs/apps.json"])
    config.validate(new)
    diffs = localapps.compare(app, raw)
    if diffs:
        raise AddError("寫出來的和 yeep.json 不一樣：" + localapps.compare_text(diffs))
    files[f"docs/covers/{app['id']}.svg"], more = cover_of(man, folder)
    todo += more
    if app.get("owner"):
        files["docs/交接.md"] = insert_handover(_read(os.path.join(root, "docs", "交接.md")), app)
    last = cfg["apps"][-1]["name"]
    for rel in ("README.md", "CLAUDE.md"):
        text = _read(os.path.join(root, rel))
        got = insert_name(text, app["name"], last)
        if got != text:
            files[rel] = got
        else:
            todo.append(f"{rel} 第一段的軟體名單沒有自動加上，手動加一下")
    icon = man.get("icon")
    src = os.path.join(folder, *icon.split("/")) if icon and icon.lower().endswith(".png") else None
    if not src or not os.path.isfile(src):
        src = None
        todo.append(f"圖示：yeep.json 沒有寫 PNG 圖示 → 自己放一張 128×128 的 docs/icons/{app['id']}.png")
    if privacy_rule.plan(folder):
        todo.insert(0, "那個軟體的 repo 還沒有（最新的）共用規則（隱私、測試）：在它的開發資料夾跑 python tools/privacy_rule.py <資料夾> --write，"
                       "跟著它的下一版推 pending（使用者 2026-12-24：每個軟體都要有，新加的也是）")
    bad = launch_check.check(folder, first=True)
    if bad:
        todo.insert(1 if todo and "privacy_rule.py" in todo[0] else 0, f"給別人用之前的 20 件事還有 {len(bad)} 項沒好（使用者 2026-12-31：以後任何軟體都要確認）：跑 python tools/launch_check.py <資料夾> --first，"
                       "一項一項真的看過，沒有「還沒」才發佈、才放進 Yeep Hub。第一個：" + bad[0])
    todo += [f"截圖：tools/capture_shots.py 加一步 {app['id']}()（用假資料），commit 第一行加 [shots] 拍，再用 tools/shots_from_log.py 放進來",
             "release.json（版本號、給使用者看的說明）、docs/worklog.md",
             "跑全部測試和排版自我測試；那個軟體發佈到 main 之後才收 Yeep Hub 這一版"]
    return app, files, src, todo


def fetch(repo, dst):
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "main", f"https://github.com/{repo}.git", dst], check=True)


def main(argv=None, root=ROOT, out=print, fetcher=fetch):
    ap = argparse.ArgumentParser(description="把一個新軟體加進 Yeep Hub 的清單")
    ap.add_argument("source", help="那個軟體的資料夾，或 GitHub 的 Owner/Repo")
    ap.add_argument("--write", action="store_true", help="真的寫（不加就只印）")
    ap.add_argument("--clone")
    ap.add_argument("--description")
    ap.add_argument("--key")
    a = ap.parse_args(argv)
    tmp = None
    try:
        folder = a.source
        if not os.path.isdir(folder):
            if not REPO_RE.match(folder):
                raise AddError(f"找不到資料夾，也不像 Owner/Repo：{folder}")
            tmp = tempfile.mkdtemp(prefix="yeephub-add-")
            folder = os.path.join(tmp, "repo")
            try:
                fetcher(a.source, folder)
            except (OSError, subprocess.CalledProcessError) as e:
                raise AddError(f"抓不到 {a.source} 的 main：{e}")
        app, files, icon, todo = plan(folder, root, clone=a.clone, description=a.description, key=a.key)
        out(json.dumps(app, ensure_ascii=False, indent=1))
        if a.write:
            if icon:                       # 先做最可能失敗的：圖示做不出來就什麼都不寫
                make_icon(icon, os.path.join(root, "docs", "icons", app["id"] + ".png"))
            for rel, text in files.items():
                os.makedirs(os.path.dirname(os.path.join(root, *rel.split("/"))), exist_ok=True)
                with open(os.path.join(root, *rel.split("/")), "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
            cover_preview.write_index(os.path.join(root, "docs", "covers"))          # 網站的封面索引跟著加
        out(("寫好了：" if a.write else "會改（加 --write 才真的寫）：") + "、".join(list(files) + ([f"docs/icons/{app['id']}.png"] if icon else [])))
        out("還要做：")
        for t in todo:
            out("  - " + t)
        return 0
    except AddError as e:
        out(f"✗ {e}")
        return 1
    finally:
        if tmp:
            fsutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
