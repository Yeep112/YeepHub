"""設定備份：釘選、外觀、排序、自己取的名字和圖示、啟動參數…匯出成一個檔，換電腦時一鍵匯入（v0.6.0）。

檔案是一般的 JSON（副檔名 .yeephub.json），圖片用 base64 放在裡面，一個檔就帶得走。
**不放**：安裝資料夾（每台電腦不一樣）、AI 連線的權限（安全）、擁有者的任何東西、GitHub 讀到的快取、私鑰。
匯入：只收認得的欄位、型別不對的跳過，先檢查完再一次寫進去；圖片照「換圖片」一樣的規則檢查（PNG／GIF、20 MB 以下）。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import tempfile
import time

from . import __version__, media

KIND = "yeephub_settings"
FORMAT = 1
UI_KEYS = {"pins": list, "big_tiles": list, "home": str, "wall_style": str, "cover_picks": dict, "theme": str, "sort": str, "compact": bool, "shelf_updates": bool, "shelf_recent": bool,
           "hotkey": bool, "list": bool, "groups_closed": list, "reduce_motion": bool, "auto_check_time": str,
           "rollback_keep": int, "share_look": bool, "share_font": float, "quick_check": bool, "quick_every": str, "welcomed": bool, "use_for": str, "auto_offered": bool, "pin_hinted": bool, "auto_update_apps": dict, "palette_recent": list, "auto_update": bool}
# 不放進備份、但也要是這個樣子的（clean 用）
UI_SHAPES = dict(UI_KEYS, card_pics=dict, card_data_hidden=list, dlg_geo=dict, focus_until=(int, float))
# 不放進備份的畫面設定：dlg_geo、win_geo（小視窗、主視窗的位置，換一台電腦螢幕不一樣）、autostart_*（那台電腦自己的開機設定）
PIC_MAX = 5 * 1024 * 1024          # 一張圖超過這個就不放進備份（說明裡會講）
FILE_MAX = 60 * 1024 * 1024


class PrefsError(ValueError):
    pass


def clean(ui):
    """記住的畫面設定裡型別不對的（檔案被改壞、以前的寫法不一樣）→ 當作沒設過（v0.86.0）；以前有一項怪的，整個 Yeep Hub 就打不開。
    空的（None）：清單、對照表不能是空的，其他的可以（例如沒有在專注）。回傳拿掉了哪幾項。"""
    gone = []
    for k, want in UI_SHAPES.items():
        if k in ui:
            v = ui[k]
            ok = want not in (list, dict) if v is None else isinstance(v, (int, float) if want is float else want)
            if not ok:
                gone.append(k)
                del ui[k]
    return gone


def _pic(path):
    if not path or not os.path.isfile(path):
        return None
    if os.path.getsize(path) > PIC_MAX:
        return "too_big"
    with open(path, "rb") as f:
        return {"ext": os.path.splitext(path)[1].lower(), "data": base64.b64encode(f.read()).decode("ascii")}


def build(hub, now=None):
    """設定檔的內容（dict）和沒放進去的說明。digest 只算設定本身（不含時間、哪台電腦），設定一樣 → digest 一樣。"""
    ui = hub.store.section("ui")
    out = {"kind": KIND, "format": FORMAT, "from_version": __version__,
           "exported_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now or time.time())),
           "ui": {k: ui[k] for k in UI_KEYS if k in ui},
           "launch_args": dict(hub.store.section("launch_args")),
           "names": {aid: c["name"] for aid, c in hub.store.section("custom").items()
                     if isinstance(c, dict) and c.get("name")},
           "skip": dict(hub.store.section("skip")), "pause": dict(hub.store.section("pause")),
           "pictures": {}}
    skipped = []
    pics = {"header": ui.get("header_pic")}
    pics.update({f"card-{aid}": p for aid, p in (ui.get("card_pics") or {}).items()})
    pics.update({f"icon-{aid}": c.get("icon") for aid, c in hub.store.section("custom").items()
                 if isinstance(c, dict)})
    for key, p in pics.items():
        enc = _pic(p)
        if enc == "too_big":
            skipped.append(f"{key} 的圖片超過 5 MB，沒有放進去（換電腦後再選一次）")
        elif enc:
            out["pictures"][key] = enc
    body = {k: out[k] for k in ("ui", "launch_args", "names", "skip", "pause", "pictures")}
    out["digest"] = hashlib.sha1(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    out["machine"] = machine_name()
    return out, skipped


def machine_name():
    try:
        return platform.node() or "另一台電腦"
    except Exception:  # noqa: BLE001
        return "另一台電腦"


def _write(out, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def export(hub, path, now=None):
    """寫出設定檔。回傳 {path, skipped:[說明], digest}。"""
    out, skipped = build(hub, now)
    _write(out, path)
    return {"path": path, "skipped": skipped, "digest": out["digest"]}


# ---- 同步資料夾（v0.25.0）：設定自動存到你指定的資料夾（例如 Synology Drive），另一台電腦打開就問要不要套用 ----
# 資料夾是本機的（同步軟體自己去傳），所以沒網路也照樣存；資料夾不在（隨身碟沒插）就跳過。
SYNC_NAME = "YeepHub 設定.yeephub.json"


def sync_dir(hub):
    d = hub.ui_get("sync_dir") or ""
    return d if isinstance(d, str) else ""


def sync_path(hub):
    d = sync_dir(hub)
    return os.path.join(d, SYNC_NAME) if d else ""


def set_sync_dir(hub, folder):
    """設定（或用 "" 關掉）同步資料夾。設定時順便看那裡有沒有別台電腦存的：回傳 sync_incoming 的結果。"""
    hub.ui_set("sync_dir", folder or "")
    return sync_incoming(hub) if folder else None


def _peek(path):
    try:
        data = read(path)
    except PrefsError:
        return None
    return data if isinstance(data.get("digest"), str) else None


def sync_incoming(hub):
    """同步資料夾裡有別台電腦存的、和這台上次存／套用的不一樣 → {path, machine, at, digest}；不然 None。"""
    p = sync_path(hub)
    if not p or not os.path.isfile(p):
        return None
    data = _peek(p)
    if not data or data["digest"] == hub.ui_get("sync_seen"):
        return None
    if data.get("machine") == machine_name() and hub.ui_get("sync_seen"):
        return None             # 這台自己上次存的（之後在這台改過設定，下次存會蓋過去）
    mine, _ = build(hub)
    if mine["digest"] == data["digest"]:
        hub.ui_set("sync_seen", data["digest"])
        return None
    return {"path": p, "machine": data.get("machine") or "另一台電腦", "at": data.get("exported_at", ""),
            "digest": data["digest"]}


def sync_seen(hub, digest):
    hub.ui_set("sync_seen", digest)


def sync_save(hub, now=None):
    """把這台的設定存到同步資料夾。→ 'saved'、'same'（沒變）、'waiting'（別台存的還沒問過你，不蓋掉）、
    'nodir'（沒設定）、'missing'（資料夾不在）、'error'。"""
    d = sync_dir(hub)
    if not d:
        return "nodir"
    if not os.path.isdir(d):
        return "missing"
    if sync_incoming(hub):
        return "waiting"
    out, _skipped = build(hub, now)
    p = os.path.join(d, SYNC_NAME)
    old = _peek(p) if os.path.isfile(p) else None
    if old and old.get("digest") == out["digest"]:
        hub.ui_set("sync_seen", out["digest"])
        return "same"
    try:
        _write(out, p)
    except OSError:
        return "error"
    hub.ui_set("sync_seen", out["digest"])
    return "saved"


def read(path):
    try:
        if os.path.getsize(path) > FILE_MAX:
            raise PrefsError("檔案太大，不像 Yeep Hub 的設定檔")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise PrefsError(f"讀不了這個檔：{e}")
    if not isinstance(data, dict) or data.get("kind") != KIND:
        raise PrefsError("這不是 Yeep Hub 的設定檔")
    if int(data.get("format", 0) or 0) > FORMAT:
        raise PrefsError("這個設定檔是比較新的 Yeep Hub 做的：先把 Yeep Hub 更新到最新版再匯入")
    return data


def import_(hub, path):
    """匯入。回傳給使用者看的清單（做了什麼、跳過什麼）。"""
    data = read(path)
    ids = {a["id"] for a in hub.apps(include_hub=True)}
    done, skipped = [], []
    ui_in = data.get("ui") if isinstance(data.get("ui"), dict) else {}
    ui_new = {}
    for k, typ in UI_KEYS.items():
        if k not in ui_in:
            continue
        val = ui_in[k]
        if not isinstance(val, typ):
            skipped.append(f"{k} 的格式不對")
            continue
        if k == "pins":
            val = [p for p in val if isinstance(p, str) and p in ids]
        ui_new[k] = val
    args = {aid: str(v)[: hub.ARGS_MAX] for aid, v in (data.get("launch_args") or {}).items()
            if aid in ids and isinstance(v, str)}
    names = {aid: " ".join(v.split())[: hub.NAME_MAX] for aid, v in (data.get("names") or {}).items()
             if aid in ids and isinstance(v, str) and v.strip()}
    skip = {aid: v for aid, v in (data.get("skip") or {}).items() if aid in ids and isinstance(v, str)}
    pause = {aid: float(v) for aid, v in (data.get("pause") or {}).items()
             if aid in ids and isinstance(v, (int, float)) and v > time.time()}
    # 圖片：先解出來、檢查，全部沒問題的才用
    pics = {}
    for key, enc in (data.get("pictures") or {}).items():
        if not isinstance(enc, dict) or not isinstance(enc.get("data"), str):
            continue
        aid = key.split("-", 1)[1] if "-" in key else None
        if key != "header" and (not key.startswith(("card-", "icon-")) or aid not in ids):
            continue
        ext = str(enc.get("ext", ""))
        if ext not in (".png", ".gif"):
            skipped.append(f"{key}：只收 PNG／GIF")
            continue
        try:
            raw = base64.b64decode(enc["data"], validate=True)
        except (ValueError, TypeError):
            skipped.append(f"{key}：圖片壞掉了")
            continue
        fd, tmp = tempfile.mkstemp(prefix="yeephub-import-", suffix=ext)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
            pics[key] = media.import_picture(tmp, hub.data_dir, key)
        except media.MediaError as e:
            skipped.append(f"{key}：{e}")
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    # 都檢查過了，一次寫進去
    ui = hub.store.section("ui")
    ui.update(ui_new)
    if ui_new:
        done.append("外觀、排序、釘選" + (f"（常用 {len(ui_new.get('pins', []))} 個）" if "pins" in ui_new else ""))
    if args:
        hub.store.section("launch_args").update(args)
        done.append(f"啟動參數 {len(args)} 個")
    cus = hub.store.section("custom")
    for aid, nm in names.items():
        cus.setdefault(aid, {})["name"] = nm
    if names:
        done.append(f"自己取的名字 {len(names)} 個")
    if skip or pause:
        hub.store.section("skip").update(skip)
        hub.store.section("pause").update(pause)
        done.append("先不要的版本、暫停更新")
    card_pics = dict(ui.get("card_pics") or {})
    for key, dest in pics.items():
        if key == "header":
            ui["header_pic"] = dest
        elif key.startswith("card-"):
            card_pics[key[5:]] = dest
        else:
            cus.setdefault(key[5:], {})["icon"] = dest
    ui["card_pics"] = card_pics
    if pics:
        done.append(f"圖片 {len(pics)} 張")
    hub.store.save()
    return {"done": done, "skipped": skipped, "from": data.get("exported_at", "")}
