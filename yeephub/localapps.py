"""yeep.json：每個軟體自己帶一份說明檔，Yeep Hub 讀到就加一張卡片（v0.7.0，學 Pinokio 的 JSON、Unity Hub 的 Locate）。

一個資料夾裡有 yeep.json → 這個資料夾是一個軟體。內容（format 1；只有 yeep、id、name、launch 一定要）：

  {
    "yeep": 1,
    "id": "sample-tool",                 小寫英文、數字、- ，2～40 個字
    "name": "樣品工具",
    "tagline": "一句話說明",  "description": "長一點的說明",
    "icon": "icon.png",                  資料夾裡的 PNG／GIF（相對路徑）
    "color": "#7c5cff",  "group": "lab",
    "launch": ["run.bat", "run.command"],    第一個存在的檔案用來打開（跟 apps.json 一樣）
    "version": {"file": "release.json", "json": "version"}    或 {"file": "x.py", "regex": "VERSION = \"(.+)\""}
    "repo": "Owner/Repo",                GitHub（只拿來放連結）
    "status": "yeep_status.json",        卡片上的即時數據（見 status.py；不寫就用共用的位置）
    "actions": [{"label": "使用說明", "open": "docs/說明.pdf"}, {"label": "網站", "url": "https://…"}]
  }

自己加的軟體（不在 apps.json 裡）只能打開、看版本和即時數據；**不從 Yeep Hub 更新**（沒有發佈的地方）。
id 跟 apps.json 裡的軟體一樣 → 當作「那個軟體裝在這裡」（等於「選資料夾」），不另外加卡片。
"""
from __future__ import annotations

import json
import os
import re

MANIFEST = "yeep.json"
FORMAT = 1
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_BYTES = 64 * 1024


class ManifestError(ValueError):
    pass


def _rel_ok(rel):
    """資料夾裡的相對路徑（不能 .. 跑出去、不能是絕對路徑）。"""
    if not isinstance(rel, str) or not rel.strip():
        return False
    parts = rel.replace("\\", "/").split("/")
    return not (os.path.isabs(rel) or rel.startswith(("/", "\\")) or ".." in parts or ":" in rel)


def read(folder):
    """讀資料夾裡的 yeep.json → 檢查過的 dict；沒有回傳 None；寫錯丟 ManifestError（訊息給使用者看）。"""
    path = os.path.join(folder, MANIFEST)
    if not os.path.isfile(path):
        return None
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise ManifestError("yeep.json 太大了（最多 64 KB）")
        with open(path, encoding="utf-8-sig") as f:
            man = json.load(f)
    except (OSError, ValueError) as e:
        raise ManifestError(f"yeep.json 讀不了：{e}")
    return validate(man)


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
    for k, n in (("tagline", 120), ("description", 600)):
        if isinstance(man.get(k), str):
            out[k] = man[k].strip()[:n]
    if _rel_ok(man.get("icon")):
        out["icon"] = man["icon"]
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
    from . import plugins
    out["actions"] = plugins.clean_actions(man.get("actions"))
    return out


def to_app(man, folder):
    """yeep.json → Yeep Hub 裡一個軟體（跟 apps.json 的格式一樣，published.kind = local）。"""
    folder = os.path.abspath(folder)
    app = {"id": man["id"], "name": man["name"], "tagline": man.get("tagline", ""),
           "description": man.get("description", ""), "repo": man.get("repo", ""),
           "published": {"kind": "local"}, "local": True, "local_folder": folder,
           "install": {"folder_name": os.path.basename(folder), "default_dirs": [folder],
                       "launch": list(man["launch"]),
                       "version_probe": [man["version"]] if man.get("version") else []},
           "actions": list(man.get("actions", []))}
    for k in ("color", "group"):
        if man.get(k):
            app[k] = man[k]
    if man.get("icon"):
        p = os.path.join(folder, *man["icon"].replace("\\", "/").split("/"))
        if os.path.isfile(p) and p.lower().endswith((".png", ".gif")):
            app["icon_file"] = p
    if man.get("status"):
        app["status_file"] = os.path.join(folder, *man["status"].replace("\\", "/").split("/"))
    return app


def example(app):
    """把 apps.json 裡的一個軟體寫成 yeep.json 的樣子（tools/make_yeep_json.py 用：各軟體的 repo 放一份）。"""
    out = {"yeep": FORMAT, "id": app["id"], "name": app["name"]}
    for k in ("tagline", "color", "group", "repo"):
        if app.get(k):
            out[k] = app[k]
    out["launch"] = list(app["install"].get("launch", []))
    probes = app["install"].get("version_probe", [])
    if probes:
        out["version"] = {k: v for k, v in probes[0].items() if k in ("file", "json", "regex")}
    return out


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
            if os.path.isfile(os.path.join(p, MANIFEST)):
                out.append(p)
    return out
