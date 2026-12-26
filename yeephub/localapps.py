"""yeep.json：每個軟體自己帶一份說明檔，Yeep Hub 讀到就加一張卡片（v0.7.0，學 Pinokio 的 JSON、Unity Hub 的 Locate）。

一個資料夾裡有 yeep.json → 這個資料夾是一個軟體。內容（format 1；只有 yeep、id、name、launch 一定要）：

  {
    "yeep": 1,
    "id": "sample-tool",                 小寫英文、數字、- ，2～40 個字
    "name": "樣品工具",
    "tagline": "一句話說明",  "plain": "給完全不懂的人看的一句話（可以不寫）",  "description": "長一點的說明",
    "icon": "icon.png",                  資料夾裡的 PNG／GIF（相對路徑）
    "cover": "cover.svg",                封面牆上的那張圖（v0.67.0）：資料夾裡的 SVG，或自動圖樣的名字（covers.PATTERNS，例如 "waves"）；不寫就自動挑一種
    "color": "#7c5cff",  "group": "lab",
    "launch": ["run.bat", "run.command"],    第一個存在的檔案用來打開（跟 apps.json 一樣）
    "version": {"file": "release.json", "json": "version"}    或 {"file": "x.py", "regex": "VERSION = \"(.+)\""}
    "repo": "Owner/Repo",                GitHub（放連結；有 release 時也是更新的來源）
    "release": {"windows": "Tool-windows.zip", "mac": "Tool-macos.zip"}    v0.42.0：可以從這個 repo 的 GitHub Release 更新（見下面）
    "keep": ["settings.json", "data"],   更新時不動的檔案、資料夾（使用者的設定和資料）
    "status": "yeep_status.json",        卡片上的即時數據（見 status.py；不寫就用共用的位置）
    "actions": [{"label": "使用說明", "open": "docs/說明.pdf"}, {"label": "網站", "url": "https://…"}]
  }

Mac 的 .app（v0.8.0）：yeep.json 放在 `<名字>.app/Contents/Resources/yeep.json`，裡面的路徑相對於 .app 本身
（例如 version.file = "Contents/Resources/x.py"）。選資料夾時選 .app 或它所在的資料夾都可以；
Yeep Hub 把 .app 所在的資料夾當成「裝在哪」，用 .app 本身打開（和 apps.json 寫 "X.app" 一樣）。

自己加的軟體（不在 apps.json 裡）預設只能打開、看版本和即時數據，不檢查更新。
v0.42.0 起可以更新，四個條件都要有（docs/rules.md 第 84 條）：
  · yeep.json 寫了 repo、version、release（每個系統一個 zip 的檔名）；
  · 使用者在卡片上按過「允許從 GitHub 更新…」（記的是那個 repo；yeep.json 之後換了 repo 要再問一次）；
  · 只收那個 repo **最新的正式 Release** 裡那個檔名的 zip，而且 GitHub 有給它的 SHA-256（下載後比對，沒有就不裝）；
  · 和清單裡的軟體同一條路：驗證版本號和啟動檔 → 逐檔覆蓋（keep 的不動）→ 留上一版可以一鍵還原。
不會自動更新（一定是使用者按「更新」），開發資料夾（有 .git）一樣不更新。
id 跟 apps.json 裡的軟體一樣 → 當作「那個軟體裝在這裡」（等於「選資料夾」），不另外加卡片。
"""
from __future__ import annotations

import json
import os
import re

from .covers import PATTERNS

MANIFEST = "yeep.json"
FORMAT = 1
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_BYTES = 64 * 1024
ASSET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._()+-]{0,79}\.zip$")     # Release 裡的檔名：只能是簡單的 .zip 檔名
RELEASE_OS = ("windows", "mac", "linux")
KEEP_MAX = 20


class ManifestError(ValueError):
    pass


def _rel_ok(rel):
    """資料夾裡的相對路徑（不能 .. 跑出去、不能是絕對路徑）。"""
    if not isinstance(rel, str) or not rel.strip():
        return False
    parts = rel.replace("\\", "/").split("/")
    return not (os.path.isabs(rel) or rel.startswith(("/", "\\")) or ".." in parts or ":" in rel)


IN_BUNDLE = ("Contents", "Resources", MANIFEST)


def manifest_path(folder):
    """這個資料夾的 yeep.json 在哪：資料夾裡的，或（Mac）.app 裡的 Contents/Resources/yeep.json；沒有回傳 None。"""
    p = os.path.join(folder, MANIFEST)
    if os.path.isfile(p):
        return p
    if folder.rstrip("/\\").lower().endswith(".app"):
        p = os.path.join(folder, *IN_BUNDLE)
        if os.path.isfile(p):
            return p
    return None


def install_folder(folder, man):
    """「裝在哪」：一般就是那個資料夾；.app 裡的 yeep.json → .app 所在的資料夾。"""
    if man and man.get("_bundle"):
        return os.path.dirname(os.path.abspath(folder.rstrip("/\\")))
    return folder


def read(folder):
    """讀資料夾裡的 yeep.json → 檢查過的 dict；沒有回傳 None；寫錯丟 ManifestError（訊息給使用者看）。"""
    path = manifest_path(folder)
    if not path:
        return None
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise ManifestError("yeep.json 太大了（最多 64 KB）")
        with open(path, encoding="utf-8-sig") as f:
            man = json.load(f)
    except (OSError, ValueError) as e:
        raise ManifestError(f"yeep.json 讀不了：{e}")
    out = validate(man)
    if os.path.basename(path) == MANIFEST and path != os.path.join(folder, MANIFEST):
        out["_bundle"] = os.path.basename(folder.rstrip("/\\"))          # 從 .app 裡讀到的
    return out


def validate(man):
    if not isinstance(man, dict) or man.get("yeep") is None:
        raise ManifestError("yeep.json 少了 \"yeep\": 1")
    if int(man.get("yeep") or 0) > FORMAT:
        raise ManifestError("這份 yeep.json 是比較新的格式：先把 Yeep Hub 更新到最新版")
    aid = man.get("id")
    if not isinstance(aid, str) or not ID_RE.match(aid):
        raise ManifestError("yeep.json 的 id 要是小寫英文、數字或 -（2～40 個字）")
    if not isinstance(man.get("name"), str) or not man["name"].strip():
        raise ManifestError("yeep.json 少了 name")
    launch = man.get("launch")
    if isinstance(launch, str):
        launch = [launch]
    if not isinstance(launch, list) or not launch or not all(_rel_ok(x) for x in launch):
        raise ManifestError("yeep.json 的 launch 要是資料夾裡的檔案（例如 [\"run.bat\"]）")
    out = {"yeep": FORMAT, "id": aid, "name": man["name"].strip()[:60], "launch": launch[:4]}
    for k, n in (("tagline", 120), ("plain", 80), ("description", 600)):
        if isinstance(man.get(k), str):
            out[k] = man[k].strip()[:n]
    if _rel_ok(man.get("icon")):
        out["icon"] = man["icon"]
    cover = man.get("cover")
    if isinstance(cover, str) and (cover in PATTERNS or _rel_ok(cover) and cover.lower().endswith(".svg")):
        out["cover"] = cover
    if isinstance(man.get("color"), str) and COLOR_RE.match(man["color"]):
        out["color"] = man["color"]
    if isinstance(man.get("group"), str) and ID_RE.match(man["group"]):
        out["group"] = man["group"]
    if isinstance(man.get("repo"), str) and re.match(r"^[\w.-]+/[\w.-]+$", man["repo"]):
        out["repo"] = man["repo"]
    ver = man.get("version")
    if isinstance(ver, dict) and _rel_ok(ver.get("file")) and (isinstance(ver.get("json"), str)
                                                              or isinstance(ver.get("regex"), str)):
        spec = {"file": ver["file"]}
        if isinstance(ver.get("json"), str):
            spec["json"] = ver["json"]
        else:
            try:
                re.compile(ver["regex"])
            except re.error:
                raise ManifestError("yeep.json 的 version.regex 寫錯了")
            spec["regex"] = ver["regex"]
        out["version"] = spec
    if _rel_ok(man.get("status")):
        out["status"] = man["status"]
    rel = man.get("release")
    if isinstance(rel, dict) and out.get("repo") and out.get("version"):     # 沒有 repo、看不出版本就不能更新
        assets = {k: rel[k] for k in RELEASE_OS if isinstance(rel.get(k), str) and ASSET_RE.match(rel[k])}
        if assets:
            out["release"] = assets
    keep = man.get("keep")
    if isinstance(keep, list):
        out["keep"] = [k.replace("\\", "/").strip("/") for k in keep if _rel_ok(k)][:KEEP_MAX]
    from . import plugins
    out["actions"] = plugins.clean_actions(man.get("actions"))
    return out


def to_app(man, folder):
    """yeep.json → Yeep Hub 裡一個軟體（跟 apps.json 的格式一樣，published.kind = local）。"""
    folder = os.path.abspath(folder)
    bundle = man.get("_bundle")
    if bundle:
        # .app 裡的 yeep.json：裝在 .app 所在的資料夾、用 .app 打開，路徑改成相對於那個資料夾
        folder = install_folder(folder, man)
        man = dict(man, launch=[bundle])
        if man.get("version"):
            man["version"] = dict(man["version"], file=bundle + "/" + man["version"]["file"])
        for k in ("icon", "status", "cover"):
            if man.get(k) and man[k] not in PATTERNS:
                man[k] = bundle + "/" + man[k]
    app = {"id": man["id"], "name": man["name"], "tagline": man.get("tagline", ""), "plain": man.get("plain", ""),
           "description": man.get("description", ""), "repo": man.get("repo", ""),
           "published": {"kind": "local"}, "local": True, "local_folder": folder,
           "install": {"folder_name": os.path.basename(folder), "default_dirs": [folder],
                       "launch": list(man["launch"]),
                       "version_probe": [man["version"]] if man.get("version") else [],
                       "preserve": list(man.get("keep", []))},
           "actions": list(man.get("actions", []))}
    if man.get("release") and not bundle:           # .app 裡的 yeep.json 先不支援（zip 的結構不一樣）
        app["update_from"] = {"repo": man["repo"], "assets": dict(man["release"])}
    for k in ("color", "group"):
        if man.get(k):
            app[k] = man[k]
    if man.get("icon"):
        p = os.path.join(folder, *man["icon"].replace("\\", "/").split("/"))
        if os.path.isfile(p) and p.lower().endswith((".png", ".gif")):
            app["icon_file"] = p
    if man.get("cover") in PATTERNS:
        app["cover"] = man["cover"]
    elif man.get("cover"):                           # 檔案不在、看不懂 → 畫的時候自己換成自動的圖樣（covers.cover_for）
        app["cover_file"] = os.path.join(folder, *man["cover"].replace("\\", "/").split("/"))
    if man.get("status"):
        app["status_file"] = os.path.join(folder, *man["status"].replace("\\", "/").split("/"))
    return app


def one_line(app):
    """卡片上的那一句（v0.53.0）：有 plain（白話，沒學過這行的人也看得懂）就用它，沒有才用 tagline（給內行人看的）。"""
    return app.get("plain") or app.get("tagline") or ""


def example(app):
    """把 apps.json 裡的一個軟體寫成 yeep.json 的樣子（tools/make_yeep_json.py 用：各軟體的 repo 放一份）。"""
    out = {"yeep": FORMAT, "id": app["id"], "name": app["name"]}
    for k in ("tagline", "plain", "color", "group", "repo", "accepts"):
        if app.get(k):
            out[k] = app[k]
    out["launch"] = list(app["install"].get("launch", []))
    probes = app["install"].get("version_probe", [])
    if probes:
        out["version"] = {k: v for k, v in probes[0].items() if k in ("file", "json", "regex")}
    return out


# apps.json 和各軟體自己的 yeep.json 都有的欄位（v0.26.0）：以 yeep.json 為準，apps.json 跟著改
SHARED = ("name", "tagline", "plain", "color", "group", "repo", "accepts", "launch", "version")


def compare(app, man):
    """apps.json 的一個軟體 vs 那個軟體 repo 裡的 yeep.json（原始 dict，沒經過 validate）→ [(欄位, apps.json 的, yeep.json 的)]。
    只比 yeep.json 有寫的欄位（apps.json 可以多寫 install、owner 這些 yeep.json 沒有的）；id 不同直接回一筆。"""
    if not isinstance(man, dict):
        return [("yeep.json", None, man)]
    if man.get("id") != app.get("id"):
        return [("id", app.get("id"), man.get("id"))]
    ex = example(app)
    out = []
    for k in SHARED:
        if k not in man:
            continue
        mine, theirs = ex.get(k), man[k]
        if k == "launch" and isinstance(theirs, str):
            theirs = [theirs]
        if k == "version" and isinstance(theirs, dict):
            theirs = {a: b for a, b in theirs.items() if a in ("file", "json", "regex")}
        if k == "accepts" and isinstance(theirs, list) and isinstance(mine, list):
            mine, theirs = sorted(mine), sorted(theirs)
        if mine != theirs:
            out.append((k, mine, theirs))
    return out


def compare_text(diffs):
    """compare 的結果 → 一行給人看的字（例如「name：apps.json 寫 A，yeep.json 寫 B」）。"""
    def show(x):
        return "沒寫" if x is None else json.dumps(x, ensure_ascii=False)
    return "；".join(f"{k}：apps.json {show(a)}，yeep.json {show(b)}" for k, a, b in diffs)


def candidates(roots):
    """這些資料夾底下一層，有 yeep.json 的子資料夾（打開時自動找新軟體用；只看一層，很快）。"""
    out = []
    seen = set()
    for root in roots:
        try:
            names = sorted(os.listdir(root))
        except OSError:
            continue
        for n in names:
            p = os.path.join(root, n)
            key = os.path.normcase(os.path.abspath(p))
            if key in seen:
                continue
            seen.add(key)
            if manifest_path(p):
                out.append(p)
    return out
