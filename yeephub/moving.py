"""搬家檔：換電腦、或電腦壞掉時，把發佈私鑰救回來（v0.65.0，使用者 2026-12-26 兩次同意；docs/rules.md 第 104 條）。

裡面只有 apps.json 寫了 owner.signing_key 的那幾個檔（Tallomi 的私人設定檔、LowTempAnalysis 的私鑰），**加密之後**才存到使用者選的位置。
帳本、日誌、量測資料都不讀、不放。

‧ 打開要兩樣東西：這個檔＋一組隨機的救援密語（28 個字，130 位元的亂數）。密語只在畫面上出現一次，這裡不存、不印、不寫紀錄。
‧ 只有使用者在畫面上按才會做。沒有 AI 工具、沒有命令列、不排程、不連網、不放進設定備份。
‧ 還原：檔案要放哪裡照這台 Yeep Hub 自己的 apps.json，不看搬家檔裡寫的；電腦上已經有的不蓋掉；私鑰對不上公鑰的不放。
‧ 加密只用標準函式庫（雲端和量測電腦都不用裝東西）：PBKDF2-HMAC-SHA256 → 兩把鑰匙；HMAC-SHA256 當亂數的計數器模式加密；
  整份再用 HMAC-SHA256 驗證（先驗證才解開），密語打錯、檔案被改過都打不開。每次用新的 salt。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time

from . import config, owner, signing

FORMAT, VERSION, SUFFIX = "yeephub-move", 1, ".yeepmove"
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"          # 沒有 I、L、O、U：抄的時候不會看錯
WORDS, GROUP, CHECK = 26, 4, 2
ROUNDS = 300_000
PAD = 4096
MAX_FILE = 4 * 1024 * 1024
MAX_ITEM = 1024 * 1024
CLOUD = ("onedrive", "dropbox", "google drive", "googledrive", "我的雲端硬碟", "synologydrive", "synology drive", "icloud", "box sync", "nextcloud")


class MoveError(Exception):
    """要給使用者看的原因（裡面不能有密語、私鑰、檔案內容）。"""


# ------------------------------------------------------------------------------------------ 救援密語
def _check(body):
    n = int.from_bytes(hashlib.sha256(("yeep-move:" + body).encode()).digest()[:4], "big")
    return ALPHABET[n % 32] + ALPHABET[(n >> 5) % 32]


def new_phrase():
    """28 個字，4 個一組：ABCD-EFGH-…（最後兩個字是檢查碼，抄錯看得出來）。"""
    body = "".join(secrets.choice(ALPHABET) for _ in range(WORDS))
    return pretty(body + _check(body))


def pretty(code):
    return "-".join(code[i:i + GROUP] for i in range(0, len(code), GROUP))


def clean_phrase(text):
    """使用者打的 → 28 個字；大小寫、空格、短線都沒關係，O 當 0、I 和 L 當 1。不對就說哪裡不對。"""
    code = re.sub(r"[\s\-‐-―－_.]", "", str(text or "")).upper().translate(str.maketrans("OIL", "011"))
    code = "".join(chr(ord(c) - 0xFEE0) if "！" <= c <= "～" else c for c in code)          # 全形
    code = code.upper().translate(str.maketrans("OIL", "011"))
    if not code:
        raise MoveError("還沒有輸入救援密語")
    if len(code) != WORDS + CHECK:
        raise MoveError(f"救援密語是 {WORDS + CHECK} 個字，你輸入了 {len(code)} 個")
    if any(c not in ALPHABET for c in code) or not hmac.compare_digest(_check(code[:WORDS]), code[WORDS:]):
        raise MoveError("救援密語有字打錯了：跟手機或紙上的再對一次")
    return code


# ------------------------------------------------------------------------------------------ 加密
def _keys(code, salt):
    raw = hashlib.pbkdf2_hmac("sha256", code.encode("ascii"), b"yeephub-move-1" + salt, ROUNDS, 64)
    return raw[:32], raw[32:]


def _stream(key, data):
    out = bytearray()
    for i in range(0, len(data), 32):
        block = hmac.new(key, i.to_bytes(8, "big"), hashlib.sha256).digest()
        out += bytes(a ^ b for a, b in zip(data[i:i + 32], block))
    return bytes(out)


def _tag(key, made, salt, body):
    head = f"{FORMAT}\n{VERSION}\n{made}\n".encode("utf-8")
    return hmac.new(key, head + salt + body, hashlib.sha256).digest()


def seal(items, phrase, made=None):
    """{id: bytes} ＋ 密語 → 搬家檔的 bytes。"""
    code, salt = clean_phrase(phrase), secrets.token_bytes(16)
    made = made or time.strftime("%Y-%m-%d")
    plain = json.dumps({k: base64.b64encode(v).decode("ascii") for k, v in sorted(items.items())}).encode("ascii")
    plain += b" " * (-len(plain) % PAD)                     # 補到整塊：從檔案大小看不出內容多長
    ekey, mkey = _keys(code, salt)
    body = _stream(ekey, plain)
    b64 = lambda b: base64.b64encode(b).decode("ascii")     # noqa: E731
    return json.dumps({"format": FORMAT, "v": VERSION, "made": made, "說明": "Yeep Hub 的搬家檔（加密）。在新電腦的 Yeep Hub 按「⋯」→「從搬家檔還原」，要有救援密語才打得開。",
                       "salt": b64(salt), "body": b64(body), "tag": b64(_tag(mkey, made, salt, body))}, ensure_ascii=False, indent=1).encode("utf-8")


def unseal(data, phrase):
    """→ ({id: bytes}, 哪一天做的)。打不開一律是 MoveError。"""
    code = clean_phrase(phrase)
    try:
        d = json.loads(data.decode("utf-8-sig"))
        if d["format"] != FORMAT:
            raise ValueError
        if d["v"] != VERSION:
            raise MoveError("這個搬家檔是比較新的 Yeep Hub 做的：先把 Yeep Hub 更新再試")
        made = str(d["made"])
        salt, body, tag = (base64.b64decode(d[k], validate=True) for k in ("salt", "body", "tag"))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise MoveError("這不是 Yeep Hub 的搬家檔，或檔案壞了")
    ekey, mkey = _keys(code, salt)
    if not hmac.compare_digest(_tag(mkey, made, salt, body), tag):
        raise MoveError("打不開：救援密語不是這個檔的，或檔案被改過。搬家檔做過好幾次的話，每個檔有自己的密語")
    items = json.loads(_stream(ekey, body).decode("ascii"))
    return {str(k): base64.b64decode(v) for k, v in items.items()}, made


# ------------------------------------------------------------------------------------------ 哪些檔、對不對
def _places(apps):
    """[(app, 檔案路徑)]：只看這台 Yeep Hub 的 apps.json。"""
    out = []
    for a in apps:
        path = config.expand((a.get("owner") or {}).get("signing_key", ""))
        if path:
            out.append((a, path))
    return out


def _public_of(app, path):
    """這個軟體的公鑰（64 個 hex）：apps.json 寫的；沒寫的（Tallomi）看程式資料夾裡同一層的 update_pubkey.txt。沒有 → None。"""
    pub = (((app.get("published") or {}).get("signature")) or {}).get("pubkey")
    if pub:
        return pub.lower()
    try:
        with open(os.path.join(os.path.dirname(path), "update_pubkey.txt"), encoding="utf-8") as f:
            m = re.search(r"\b[0-9a-fA-F]{64}\b", f.read(MAX_ITEM))
        return m.group(0).lower() if m else None
    except (OSError, ValueError):
        return None


def _secret_in(data, path):
    """檔案內容 → 32 bytes 的私鑰；沒有 → None。"""
    try:
        text = data.decode("utf-8-sig")
        if path.lower().endswith(".json"):
            key = str(json.loads(text).get("update_signing_key") or "")
            return bytes.fromhex(key) if re.fullmatch(r"[0-9a-fA-F]{64}", key) else None
        return signing.read_pubkey_text(text)
    except (ValueError, AttributeError):
        return None


def judge(app, path, data):
    """這份內容是不是這個軟體真的私鑰 → "ok" / "bad" / "unknown"（這台電腦還沒有公鑰可以對）。"""
    secret = _secret_in(data, path)
    if not secret:
        return "bad"
    pub = _public_of(app, path)
    if not pub:
        return "unknown"
    return "ok" if signing.public_key(secret).hex() == pub else "bad"


def _read(path):
    try:
        if os.path.getsize(path) > MAX_ITEM:
            return None
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def found(apps):
    """這台電腦上有哪些可以放進去 → [(app, 路徑, bytes)]：私鑰是真的才算。"""
    out = []
    for app, path in _places(apps):
        data = _read(path)
        if data and judge(app, path, data) == "ok":
            out.append((app, path, data))
    return out


# ------------------------------------------------------------------------------------------ 做、還原
def place_problem(path):
    """存在這裡好不好 → (要不要擋, 原因) 或 None。"""
    d = os.path.abspath(os.path.dirname(path) or ".")
    up = d
    while True:
        if os.path.exists(os.path.join(up, ".git")):
            return True, "這個資料夾會放到 GitHub 上，不能存在這裡：請選隨身碟"
        parent = os.path.dirname(up)
        if parent == up:
            break
        up = parent
    low = d.lower().replace("\\", "/")
    if any(c in low for c in CLOUD):
        return False, "這個資料夾看起來會同步到雲端。檔案有加密，但建議存在隨身碟，跟密語分開放"
    return None


def make(apps, path, phrase):
    """做搬家檔 → {"apps": [名字], "path"}。寫完讀回來打開一次，確定真的救得回來才算好。"""
    if not owner.this_is_owner(apps):                       # 藏按鈕不算保護：做事的地方再看一次
        raise MoveError("這台電腦沒有可以搬的東西")
    bad = place_problem(path)
    if bad and bad[0]:
        raise MoveError(bad[1])
    got = found(apps)
    if not got:
        raise MoveError("這台電腦沒有可以搬的東西")
    items = {a["id"]: data for a, _p, data in got}
    tmp = path + ".part"
    try:
        with open(tmp, "wb") as f:
            f.write(seal(items, phrase))
            f.flush()
            os.fsync(f.fileno())
        if unseal(_read_move(tmp), phrase)[0] != items:
            raise MoveError("存好之後讀回來不一樣，這個檔不能用：換一個隨身碟再試")
        os.replace(tmp, path)
    except OSError as e:
        raise MoveError(f"存不進去：{e.strerror or '寫入失敗'}")
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return {"apps": [a["name"] for a, _p, _d in got], "path": path}


def _read_move(path):
    try:
        if os.path.getsize(path) > MAX_FILE:
            raise MoveError("這不是 Yeep Hub 的搬家檔，或檔案壞了")
        with open(path, "rb") as f:
            return f.read()
    except OSError as e:
        raise MoveError(f"讀不到這個檔：{e.strerror or '開不起來'}")


PUT, HAVE, KEPT, WAIT, WRONG = "put", "have", "kept", "wait", "wrong"


def restore(apps, path, phrase):
    """→ {"made", "rows": [(軟體名字, 結果, 說明)], "put": 放回幾個}。已經有的不蓋掉。"""
    items, made = unseal(_read_move(path), phrase)
    rows, places = [], {a["id"]: (a, p) for a, p in _places(apps)}
    for aid, data in items.items():
        if aid not in places:
            rows.append((aid, WRONG, "這一版 Yeep Hub 不認得這個軟體，沒有放"))
            continue
        app, dest = places[aid]
        name, folder = app["name"], os.path.dirname(dest)
        good = judge(app, dest, data)
        if good == "bad":
            rows.append((name, WRONG, "搬家檔裡的私鑰和這個軟體的公鑰對不上（可能換過金鑰），沒有放"))
        elif os.path.exists(dest):
            same = _read(dest) == data
            rows.append((name, HAVE if same else KEPT, "這台電腦已經有，內容一樣" if same
                         else f"這台電腦已經有一份不一樣的，沒有蓋掉。要用搬家檔的，先把原本那個檔改名：{dest}"))
        elif good == "unknown":                             # Tallomi：要先有程式資料夾才對得了，也才有地方放
            rows.append((name, WAIT, f"先把 {name} 的程式資料夾放好（{os.path.dirname(folder)}），再還原一次"))
        else:
            try:
                os.makedirs(folder, exist_ok=True)
                with open(dest, "xb") as f:                 # x：剛好有人先放了也不蓋
                    f.write(data)
                rows.append((name, PUT, "放回去了，私鑰核對過是真的"))
            except OSError as e:
                rows.append((name, WRONG, f"放不進去：{e.strerror or '寫入失敗'}"))
    return {"made": made, "rows": rows, "put": sum(1 for r in rows if r[1] == PUT)}


def file_name(now=None):
    return "YeepHub 搬家檔 " + time.strftime("%Y%m%d", now or time.localtime()) + SUFFIX
