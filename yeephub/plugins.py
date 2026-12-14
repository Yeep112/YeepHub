"""外掛（v0.7.0）：一個 JSON 檔，幫某個（或每個）軟體的卡片加按鈕、指定即時數據從哪裡讀。

**外掛只能「宣告」，不能執行程式**（跟 AI 連線一樣的原則：不能刪檔、不能跑任意指令）：
  · 按鈕只能打開 https 網址、資料夾、或資料夾裡的文件（PDF、圖片、文字、Office、CSV…；.exe、.bat、.py 這類程式檔一律不行）。
  · 即時數據只能指定「讀哪個 JSON 檔」（格式見 status.py）。
放在 Yeep Hub 資料夾的 plugins\\（「⋯」→「外掛…」→「打開外掛資料夾」），可以在同一個視窗停用。

  {
    "yeep_plugin": 1,
    "name": "實驗室連結",
    "for": ["magictool", "lowtempanalysis"],        或 "*"（每個軟體）
    "actions": [{"label": "儀器預約", "url": "https://…"},
                {"label": "量測資料夾", "open": "D:\\\\Data"},
                {"label": "SOP", "open": "D:\\\\Lab\\\\SOP.pdf"}],
    "status": {"magictool": "D:\\\\Lab\\\\magictool_status.json"}     （可省略）
  }
yeep.json 裡的 actions 是同一種格式，但 open 是相對於那個軟體的資料夾。
"""
from __future__ import annotations

import json
import os
import re

FORMAT = 1
MAX_BYTES = 64 * 1024
MAX_ACTIONS = 8
DOC_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".txt", ".md", ".csv", ".tsv", ".json", ".xlsx", ".xls",
           ".docx", ".doc", ".pptx", ".ppt", ".html", ".htm", ".log", ".gds", ".dxf", ".tif", ".tiff",
           ".ipynb", ".db"}


class PluginError(ValueError):
    pass


def clean_actions(actions):
    """檢查按鈕：label 必填（30 字內），url 只收 https，open 只收資料夾或文件（不收程式檔）。不合格的丟掉。"""
    out = []
    for a in actions or []:
        if not isinstance(a, dict) or not isinstance(a.get("label"), str) or not a["label"].strip():
            continue
        label = a["label"].strip()[:30]
        if isinstance(a.get("url"), str) and re.match(r"^https://[^\s\"'<>]+$", a["url"]):
            out.append({"label": label, "url": a["url"]})
        elif isinstance(a.get("open"), str) and a["open"].strip() and ".." not in a["open"].replace("\\", "/").split("/"):
            out.append({"label": label, "open": a["open"].strip()})
        if len(out) >= MAX_ACTIONS:
            break
    return out


PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]{0,23})\}")
SAFE_VALUE = re.compile(r"^[\w.\- ]{1,80}$", re.UNICODE)


def placeholders(action):
    """按鈕裡用到的 {名字}（v0.8.0「我的資料夾」：{sample} 換成軟體現在選的樣品編號）。"""
    keys = []
    for field in ("label", "open", "url"):
        for k in PLACEHOLDER.findall(str(action.get(field, ""))):
            if k not in keys:
                keys.append(k)
    return keys


def fill(action, ctx):
    """把 {名字} 換成值 → (新的按鈕, 還缺哪些)。值只能是字母、數字、底線、點、減號、空白
    （不能有 / \\ ..，路徑跑不出去）；網址裡的值會先編碼。"""
    from urllib.parse import quote
    missing, bad = [], []
    out = dict(action)
    for field in ("label", "open", "url"):
        if field not in action:
            continue

        def sub(m, field=field):
            k = m.group(1)
            v = str(ctx.get(k, "")).strip()
            if not v:
                missing.append(k)
                return m.group(0)
            if not SAFE_VALUE.match(v) or ".." in v:
                bad.append(k)
                return m.group(0)
            return quote(v) if field == "url" else v
        out[field] = PLACEHOLDER.sub(sub, str(action[field]))
    if bad:
        raise PluginError("「" + "、".join(sorted(set(bad))) + "」的值只能有字母、數字、底線、點、減號")
    return out, sorted(set(missing))


def resolve_open(action, base=None):
    """open 的實際路徑：相對路徑接在 base（軟體的資料夾）後面。只允許資料夾或文件；不行回傳 (None, 原因)。"""
    p = action.get("open", "")
    if not os.path.isabs(p):
        if not base:
            return None, "這個按鈕的路徑要寫完整（外掛裡的 open 要用完整路徑）"
        p = os.path.join(base, *p.replace("\\", "/").split("/"))
    p = os.path.normpath(p)
    if os.path.isdir(p):
        return p, None
    if not os.path.isfile(p):
        return None, f"找不到 {p}"
    if os.path.splitext(p)[1].lower() not in DOC_EXT:
        return None, "外掛和 yeep.json 的按鈕只能打開資料夾或文件，不能打開程式"
    return p, None


def folder(data_dir):
    return os.path.join(data_dir, "plugins")


def load_all(data_dir, off=()):
    """[(檔名, 外掛 dict 或 None, 錯誤訊息)]；off 是停用的檔名。"""
    d = folder(data_dir)
    out = []
    try:
        names = sorted(n for n in os.listdir(d) if n.lower().endswith(".json"))
    except OSError:
        return out
    for n in names:
        try:
            out.append((n, read(os.path.join(d, n)), None))
        except PluginError as e:
            out.append((n, None, str(e)))
    return out


def read(path):
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise PluginError("太大了（最多 64 KB）")
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise PluginError(f"讀不了：{e}")
    if not isinstance(data, dict) or data.get("yeep_plugin") is None:
        raise PluginError("不是 Yeep Hub 的外掛（少了 \"yeep_plugin\": 1）")
    if int(data.get("yeep_plugin") or 0) > FORMAT:
        raise PluginError("比較新的外掛格式：先把 Yeep Hub 更新到最新版")
    target = data.get("for", "*")
    if target != "*":
        if isinstance(target, str):
            target = [target]
        if not isinstance(target, list) or not all(isinstance(x, str) for x in target):
            raise PluginError("for 要是軟體 id 的清單，或 \"*\"")
    status = {}
    for aid, p in (data.get("status") or {}).items():
        if isinstance(aid, str) and isinstance(p, str) and os.path.isabs(p) and p.lower().endswith(".json"):
            status[aid] = p
    name = data.get("name") if isinstance(data.get("name"), str) else ""
    return {"name": name.strip()[:40] or "沒有名字的外掛", "for": target,
            "actions": clean_actions(data.get("actions")), "status": status,
            "about": str(data.get("about", ""))[:200]}


def for_app(plugins, app_id):
    """這個軟體從外掛拿到的按鈕和即時數據檔：(actions, status_file 或 None)。"""
    acts, status = [], None
    for _name, p, _err in plugins:
        if not p:
            continue
        if p["for"] == "*" or app_id in p["for"]:
            acts += [dict(a, plugin=p["name"]) for a in p["actions"]]
        status = status or p["status"].get(app_id)
    return acts[:MAX_ACTIONS], status


EXAMPLE = {
    "yeep_plugin": 1,
    "name": "範例：實驗室連結",
    "about": "改成你自己的連結和資料夾後存檔，回到 Yeep Hub 按「重新讀取」。",
    "for": "*",
    "actions": [{"label": "Yeep Hub 網站", "url": "https://yeep112.github.io/YeepHub/"}],
}
