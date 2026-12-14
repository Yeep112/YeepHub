"""看桌面、開始功能表、工作列上的「Yeep Hub」捷徑是不是舊的（沒有 Yeep Hub 的工作列身分）。

v0.3.0 以前建的捷徑沒有工作列身分（AppUserModelID），釘選後 Yeep Hub 會和其他 pythonw 程式擠在同一格。
這裡直接讀 .lnk 檔（只讀，不改；不用 PowerShell，打開 Yeep Hub 時一下就讀完）。
"""
import os
import struct

from . import APP_ID

NAME = "Yeep Hub.lnk"
# System.AppUserModel.ID 的屬性：{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}, 5
FMTID = bytes.fromhex("55284C9F799F394BA8D0E1D42DE1D5F3")
PID = 5
VT_LPWSTR = 0x1F
PROPERTY_STORE_BLOCK = 0xA0000009


def places(env=None):
    """[(種類, 資料夾)]：desktop、start、pinned（工作列釘選）。"""
    env = env if env is not None else os.environ
    out = []
    home = env.get("USERPROFILE") or os.path.expanduser("~")
    desks = [os.path.join(home, "Desktop")]
    if env.get("OneDrive"):
        desks.append(os.path.join(env["OneDrive"], "Desktop"))
    for d in desks:
        out.append(("desktop", d))
    appdata = env.get("APPDATA")
    if appdata:
        out.append(("start", os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs")))
        out.append(("pinned", os.path.join(appdata, "Microsoft", "Internet Explorer", "Quick Launch", "User Pinned",
                                           "TaskBar")))
    return out


def _read_values(data, pos, end):
    """一個 Serialized Property Storage 裡的值（數字 id 的那種）。回傳 {pid: str}。"""
    out = {}
    while pos + 4 <= end:
        size = struct.unpack_from("<I", data, pos)[0]
        if size == 0 or pos + size > end or size < 13:
            break
        pid = struct.unpack_from("<I", data, pos + 4)[0]
        vt = struct.unpack_from("<H", data, pos + 9)[0]
        if vt == VT_LPWSTR and size >= 17:
            n = struct.unpack_from("<I", data, pos + 13)[0]
            raw = data[pos + 17: min(pos + 17 + 2 * n, pos + size)]
            out[pid] = raw.decode("utf-16-le", "replace").split("\x00")[0]
        pos += size
    return out


def _storages(data, pos, end):
    """PropertyStoreDataBlock 裡的每一個 storage：產生 (fmtid, 開始, 結束)。"""
    while pos + 24 <= end:
        size = struct.unpack_from("<I", data, pos)[0]
        if size == 0 or pos + size > end or size < 24:
            break
        if data[pos + 4: pos + 8] == b"1SPS":
            yield data[pos + 8: pos + 24], pos + 24, pos + size
        pos += size


def _extra_start(data):
    """跳過 .lnk 的表頭、ID 清單、LinkInfo、字串，找到 ExtraData 開始的位置。"""
    if len(data) < 0x4C or struct.unpack_from("<I", data, 0)[0] != 0x4C:
        return None
    flags = struct.unpack_from("<I", data, 0x14)[0]
    pos = 0x4C
    if flags & 0x1:                                   # HasLinkTargetIDList
        pos += 2 + struct.unpack_from("<H", data, pos)[0]
    if flags & 0x2:                                   # HasLinkInfo
        pos += struct.unpack_from("<I", data, pos)[0]
    unit = 2 if flags & 0x80 else 1                   # IsUnicode
    for bit in (0x4, 0x8, 0x10, 0x20, 0x40):          # 名稱、相對路徑、工作資料夾、參數、圖示
        if flags & bit:
            pos += 2 + unit * struct.unpack_from("<H", data, pos)[0]
    return pos if pos <= len(data) else None


def _cstr(data, pos, wide=False):
    if wide:
        end = pos
        while end + 1 < len(data) and data[end:end + 2] != b"\x00\x00":
            end += 2
        return data[pos:end].decode("utf-16-le", "replace")
    end = data.find(b"\x00", pos)
    raw = data[pos:end if end >= 0 else len(data)]
    for enc in ("mbcs", "cp950", "latin-1"):
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("latin-1")


def target_of(data):
    """.lnk 的內容 → 它指到的檔案的完整路徑（v0.8.0 體檢用）；讀不到回傳 None。
    先看 LinkInfo 的本機路徑（有 Unicode 的用 Unicode），沒有再用「工作資料夾」。"""
    try:
        if len(data) < 0x4C or struct.unpack_from("<I", data, 0)[0] != 0x4C:
            return None
        flags = struct.unpack_from("<I", data, 0x14)[0]
        pos = 0x4C
        if flags & 0x1:
            pos += 2 + struct.unpack_from("<H", data, pos)[0]
        if flags & 0x2:
            li = pos
            size, hsize, liflags, _vol, base, _net, suffix = struct.unpack_from("<7I", data, li)
            if liflags & 0x1:
                path = None
                if hsize >= 0x24:
                    ubase = struct.unpack_from("<I", data, li + 0x1C)[0]
                    if ubase:
                        path = _cstr(data, li + ubase, wide=True)
                if not path and base:
                    path = _cstr(data, li + base) + (_cstr(data, li + suffix) if suffix else "")
                if path:
                    return path
            pos += size
        unit = 2 if flags & 0x80 else 1
        strings = {}
        for bit in (0x4, 0x8, 0x10, 0x20, 0x40):
            if flags & bit:
                n = struct.unpack_from("<H", data, pos)[0]
                raw = data[pos + 2: pos + 2 + unit * n]
                strings[bit] = raw.decode("utf-16-le" if unit == 2 else "latin-1", "replace")
                pos += 2 + unit * n
        return strings.get(0x10) or None
    except (struct.error, IndexError):
        return None


def read_target(path):
    try:
        with open(path, "rb") as f:
            return target_of(f.read(256 * 1024))
    except OSError:
        return None


def app_id_of(data):
    """.lnk 檔的內容 → 它的工作列身分（沒有就是 ""）。看不懂的檔案也回傳 ""。"""
    try:
        pos = _extra_start(data)
        if pos is None:
            return ""
        while pos + 8 <= len(data):
            size, sig = struct.unpack_from("<II", data, pos)
            if size < 8 or pos + size > len(data):
                break
            if sig == PROPERTY_STORE_BLOCK:
                for fmtid, a, b in _storages(data, pos + 8, pos + size):
                    if fmtid == FMTID:
                        value = _read_values(data, a, b).get(PID)
                        if value:
                            return value
            pos += size
    except (struct.error, ValueError):
        pass
    return ""


def read_app_id(path):
    try:
        with open(path, "rb") as f:
            return app_id_of(f.read(1 << 20))
    except OSError:
        return ""


def check(env=None, exists=os.path.isfile, reader=read_app_id):
    """回傳 {"old": [沒有身分的捷徑(種類, 路徑)], "pinned": 工作列上有沒有釘選 Yeep Hub, "found": 找到幾個}。"""
    old, found, pinned = [], 0, False
    for kind, folder in places(env):
        path = os.path.join(folder, NAME)
        if not exists(path):
            continue
        found += 1
        if kind == "pinned":
            pinned = True
        if reader(path) != APP_ID:
            old.append((kind, path))
    return {"old": old, "pinned": pinned, "found": found}


def message(result):
    """要顯示的提醒：(文字, 可以重建嗎)；不用提醒就回傳 None。"""
    old = result.get("old") or []
    if not old:
        return None
    rebuild = [p for k, p in old if k != "pinned"]
    old_pin = any(k == "pinned" for k, _ in old)
    repin = "在工作列的 Yeep Hub 上按右鍵 → 從工作列取消釘選，再從桌面的 Yeep Hub 捷徑重新釘選。"
    if rebuild:
        text = "你的 Yeep Hub 捷徑是舊版建的，所以工作列上會和其他軟體擠在同一格。按「重建捷徑」就會更新。"
        if old_pin:
            text += "重建後還要一步：" + repin
        return text, True
    return "工作列上釘選的 Yeep Hub 是舊的，所以會和其他軟體擠在同一格。" + repin, False


def after_rebuild(result):
    """重建之後要說的話（result 是重建後重新 check() 的結果）。"""
    if any(k == "pinned" for k, _ in result.get("old") or []):
        return "捷徑重建好了。最後一步：在工作列的 Yeep Hub 上按右鍵 → 從工作列取消釘選，再從桌面的 Yeep Hub 捷徑重新釘選。"
    if result.get("old"):
        return "有些捷徑沒有重建成功。可以雙擊 Yeep Hub 資料夾裡的「安裝捷徑.bat」再試一次。"
    if not result.get("pinned"):
        return "捷徑重建好了。要釘選到工作列：在桌面的 Yeep Hub 上按右鍵 → 釘選到工作列。"
    return "捷徑重建好了，工作列上的 Yeep Hub 會是自己一格。"


def rebuild(result, make=None):
    """重建桌面、開始功能表裡舊的捷徑（工作列釘選的那個只能由使用者重新釘選）。回傳失敗的訊息清單。"""
    if make is None:
        import sys
        from . import ROOT
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        from tools.shortcut import make
    errors = []
    for kind, path in result.get("old") or []:
        if kind == "pinned":
            continue
        warns = []
        try:
            make(os.path.dirname(path), warn=warns.append)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{path}：{e}")
            continue
        errors.extend(warns)
    return errors
