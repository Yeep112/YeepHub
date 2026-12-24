"""把這台電腦的私人路徑、使用者名稱、信箱遮掉（v0.59.0，使用者 2026-12-24「規則和詢問不算保障」）。

用在「會給 AI 看」的文字：AI 連線的回答（`ai/tools._text`、錯誤訊息）、「複製給 Claude」、匯出的動態。
資料夾只留最後一段（`C:\\Users\\王小明\\…\\receive.log` → `…\\receive.log`），看得出是哪個檔、看不出是誰的電腦。
你自己在畫面上看到的不變。拿不準就多遮一點，不要漏。
"""
from __future__ import annotations

import os
import re

_BAD = r'\\/:*?"<>|\r\n\t'                                  # Windows 檔名不能有的字
_CH = rf"(?:[^{_BAD}、]|、(?![\\/]|[A-Za-z]:))"                # 「甲路徑、乙路徑」是兩個；資料夾名稱裡的「、」不是
_DIR = rf"{_CH}+[\\/]+"
_END = rf"[^{_BAD}\s，。、；：（）「」『』()\[\]{{}}']*"
WIN = re.compile(rf"(?<![A-Za-z])[A-Za-z]:[\\/]+(?:{_DIR})*{_END}")
UNC = re.compile(rf"(?<![\\\w:])\\\\(?:{_DIR})+{_END}")
UNIX = re.compile(rf"(?<![\w:/.~])/+(?:Users|home|root|Volumes|private|tmp|var|mnt|media|opt|srv)(?:/+(?:{_CH}+/+)*{_END}|(?![\w-]))")
MAIL = re.compile(r"(?<![A-Za-z0-9_.+-])[A-Za-z0-9_.+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})+")        # 長度有上限：很長的一行才不會卡住
HOMES = ("users", "home", "volumes")
COMMON = {"user", "users", "admin", "administrator", "root", "home", "guest", "public", "default", "owner", "test", "runner"}      # 太普通的名字：遮了反而看不懂


def _names(env=None):
    """這台電腦的使用者名稱、電腦名稱（太短、太普通的不算；路徑裡的照樣會遮）。"""
    env = os.environ if env is None else env
    got = [env.get("USERNAME"), env.get("USER"), env.get("LOGNAME"), env.get("COMPUTERNAME"),
           os.path.basename(os.path.normpath(env.get("USERPROFILE") or env.get("HOME") or os.path.expanduser("~")))]
    out = {n for n in got if n and len(n) >= 3 and n.lower() not in COMMON and re.search(r"\w", n)}
    return sorted(out, key=len, reverse=True)


def _short(m):
    parts = [p for p in re.split(r"[\\/]+", m.group(0)) if p]
    sep = "\\" if "\\" in m.group(0) else "/"
    low = [p.lower() for p in parts]
    if len(parts) < 2 or low[-1] in HOMES or low[-2] in HOMES:           # 只有磁碟、或最後一段就是使用者名稱
        return "…"
    return "…" + sep + parts[-1]


def text(s, env=None):
    for pat in (WIN, UNC, UNIX):
        s = pat.sub(_short, s)
    s = MAIL.sub("（信箱）", s)
    for n in _names(env):
        s = re.sub(rf"(?<![A-Za-z0-9]){re.escape(n)}(?![A-Za-z0-9])", "（使用者）", s, flags=re.IGNORECASE)
    return s


def clean(obj, env=None):
    """文字、清單、字典都可以；數字、True／False 照舊。"""
    if isinstance(obj, str):
        return text(obj, env)
    if isinstance(obj, dict):
        return {k: clean(v, env) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v, env) for v in obj]
    return obj
