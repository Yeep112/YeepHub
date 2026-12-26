"""讀 docs/apps.json（每個軟體只寫一次的清單），和這台電腦上 Yeep Hub 自己的資料夾。

apps.json 同時給桌面版和網站用（GitHub Pages 只能放在 docs/，所以清單放在那裡）。
軟體名稱 hub.name 只寫在這裡：改名只改 apps.json 一個地方。
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

from . import ROOT
from .covers import PATTERNS

APPS_FILE = os.path.join(ROOT, "docs", "apps.json")
KNOWN_PUBLISHED = {"main_release_json", "github_release", "tallomi_manifest"}
KNOWN_PENDING = {"branch", "tallomi_update_json"}


class ConfigError(ValueError):
    pass


def load(path=None):
    path = path or APPS_FILE
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    validate(cfg)
    return cfg


def validate(cfg):
    """擋掉寫錯的 apps.json（id 重複、少欄位、不認得的發佈方式）。測試也用這個。"""
    if not isinstance(cfg.get("hub"), dict) or not cfg["hub"].get("name"):
        raise ConfigError("apps.json 少了 hub.name")
    seen = set()
    for app in cfg.get("apps", []):
        aid = app.get("id")
        if not aid or aid in seen:
            raise ConfigError(f"apps.json 的 id 重複或空白：{aid!r}")
        seen.add(aid)
        for key in ("name", "repo", "published", "install"):
            if key not in app:
                raise ConfigError(f"{aid} 少了 {key}")
        kind = app["published"].get("kind")
        if kind not in KNOWN_PUBLISHED:
            raise ConfigError(f"{aid} 的 published.kind 不認得：{kind}")
        if kind == "github_release" and not app["published"].get("assets"):
            raise ConfigError(f"{aid} 是 github_release，要寫 assets")
        pend = (app.get("owner") or {}).get("pending")
        if pend and pend.get("kind") not in KNOWN_PENDING:
            raise ConfigError(f"{aid} 的 owner.pending.kind 不認得：{pend.get('kind')}")
        added = app.get("added")                   # 哪一天加進清單（v0.44.0）：兩週內卡片和網站標「新加入」
        if added is not None and not (isinstance(added, str) and parse_day(added)):
            raise ConfigError(f"{aid} 的 added 要寫成 2026-12-23 這種日期")
        if app.get("cover") is not None and app["cover"] not in PATTERNS:      # 沒有自己封面檔時用哪一種自動圖樣（v0.67.0，可省略）
            raise ConfigError(f"{aid} 的 cover 要是這幾種圖樣之一：{'、'.join(PATTERNS)}")
        acc = app.get("accepts")                   # 帶資料打開時認得哪幾個 key（v0.17.0，和即時數據的 context 一樣）
        if acc is not None and (not isinstance(acc, list) or not all(
                isinstance(k, str) and re.match(r"^[a-z][a-z0-9_]{0,23}$", k) for k in acc)):
            raise ConfigError(f"{aid} 的 accepts 要是 key 的清單（小寫英文開頭）")
    return True


def parse_day(text):
    """'2026-12-23' → 那天 0 點（這台電腦的時區）的時間；不是日期 → None。"""
    try:
        return time.mktime(time.strptime(text, "%Y-%m-%d"))
    except (TypeError, ValueError, OverflowError):
        return None


def hub_name(cfg):
    return cfg["hub"]["name"]


def apps(cfg, include_hub=True):
    return [a for a in cfg.get("apps", []) if include_hub or a.get("role") != "hub"]


def find(cfg, app_id):
    for a in cfg.get("apps", []):
        if a["id"] == app_id:
            return a
    raise KeyError(app_id)


def platform_key():
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "mac"
    return "linux"


def expand(path):
    """%LOCALAPPDATA% / ~ 展開；Windows 以外的電腦上，D:\\ 這種路徑原樣回傳（不會存在，當作沒有）。"""
    if not path:
        return ""
    return os.path.normpath(os.path.expanduser(os.path.expandvars(path)))


PORTABLE_DIR = "YeepHubData"


def portable_dir(root=None):
    """「整包搬家」模式（v0.7.0）：程式資料夾旁邊有 YeepHubData 資料夾就把資料放在那裡（整個資料夾搬到別台電腦、別的磁碟都帶著走）。"""
    return os.path.join(root or ROOT, PORTABLE_DIR)


def data_dir():
    """Yeep Hub 在這台電腦的資料夾（快取、略過的版本、上一版的備份、計時紀錄）。測試用 YEEPHUB_DATA 換位置；
    程式資料夾裡有 YeepHubData 資料夾時用它（整包搬家模式）。"""
    env = os.environ.get("YEEPHUB_DATA")
    if env:
        base = env
    elif os.path.isdir(portable_dir()):
        base = portable_dir()
    else:
        base = default_data_dir()
    os.makedirs(base, exist_ok=True)
    return base


def default_data_dir():
    """平常的位置（不是整包搬家模式時）。"""
    if sys.platform.startswith("win"):
        base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "YeepHub")
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "YeepHub")
    else:
        base = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local",
                                                                               "share"), "YeepHub")
    return base
