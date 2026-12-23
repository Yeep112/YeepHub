"""安裝／更新／還原（使用者模式）。

做法（和各軟體自己的自動更新一樣「蓋上去」，不整個資料夾換掉，使用者自己的檔案不會不見）：
  1. 下載的 zip 先驗證：zip 沒壞、路徑安全、版本號對得上；有簽章的軟體（LowTempAnalysis）先驗簽章
  2. 要被蓋掉的檔案先複製一份到 %LOCALAPPDATA%\\YeepHub\\rollback\\<軟體>\\（只留上一版一份）
  3. 新檔案寫進安裝資料夾（apps.json 的 preserve、yeep.json 的 keep 列的檔案／資料夾不碰，例如設定檔、jobs、config/my.json）
  4. 中途失敗 → 馬上恢復成原本的樣子
「還原上一版」= 把備份的檔案放回去、刪掉這一版新加的檔案。
開發資料夾（有 .git，例如 D:\\MagicTool）不會被 Yeep Hub 更新：那邊用收更新.bat。
"""
from __future__ import annotations

import json
import os
import shutil
import time
import zipfile

from . import fsutil, signing
from .sources import read_version_from


class InstallError(Exception):
    pass


# ---------------------------------------------------------------------------
# 安裝資料夾的狀態
# ---------------------------------------------------------------------------
def is_dev_folder(folder):
    return bool(folder) and os.path.exists(os.path.join(folder, ".git"))


def installed_version(app, folder):
    """讀軟體自己寫的版本號（apps.json 的 version_probe）；讀不到回傳 None。"""
    if not folder or not os.path.isdir(folder):
        return None
    for spec in app["install"].get("version_probe", []):
        path = os.path.join(folder, *spec["file"].split("/"))
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                v = read_version_from(f.read(), spec)
        except OSError:
            continue
        if v:
            return v
    return None


def looks_installed(app, folder):
    if not folder or not os.path.isdir(folder):
        return False
    return any(os.path.exists(os.path.join(folder, *p.split("/"))) for p in app["install"].get("launch", [])) \
        or installed_version(app, folder) is not None


def folder_size(folder, skip=(".git", "__pycache__")):
    total = 0
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in skip]
        for f in files:
            try:
                total += os.path.getsize(os.path.join(base, f))
            except OSError:
                pass
    return total


def disk_free(path):
    p = os.path.abspath(path or ".")
    while not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return None


# ---------------------------------------------------------------------------
# zip
# ---------------------------------------------------------------------------
def _safe_rel(rel):
    parts = rel.replace("\\", "/").split("/")
    if not rel or rel.startswith(("/", "\\")) or any(p in ("..", "") for p in parts) or ":" in parts[0]:
        return None
    return "/".join(parts)


def zip_members(zpath):
    """[(zip 裡的名字, 相對路徑)]；只有一個最上層資料夾時把它拿掉（GitHub 的 repo-sha/ …）。不安全的路徑 → InstallError。"""
    try:
        with zipfile.ZipFile(zpath) as z:
            bad = z.testzip()
            if bad:
                raise InstallError(f"下載的 zip 壞掉了（{bad}）")
            names = [n for n in z.namelist() if not n.endswith("/")]
    except zipfile.BadZipFile:
        raise InstallError("下載的檔案不是正確的 zip")
    if not names:
        raise InstallError("下載的 zip 是空的")
    tops = {n.split("/", 1)[0] for n in names}
    strip = len(tops) == 1 and all("/" in n for n in names)
    out = []
    for n in names:
        rel = _safe_rel(n.split("/", 1)[1] if strip else n)
        if rel is None:
            raise InstallError(f"zip 裡有不安全的路徑：{n}")
        out.append((n, rel))
    return out


def read_zip_files(zpath):
    with zipfile.ZipFile(zpath) as z:
        return {rel: z.read(name) for name, rel in zip_members(zpath)}


# ---------------------------------------------------------------------------
# 驗證
# ---------------------------------------------------------------------------
def trusted_pubkey(app, folder):
    """信任的公鑰：已經裝好的那一份的公鑰；還沒裝過才用 apps.json 寫的。"""
    sig = app["published"].get("signature") or {}
    if folder and sig.get("pubkey_file"):
        path = os.path.join(folder, *sig["pubkey_file"].split("/"))
        try:
            with open(path, encoding="utf-8") as f:
                key = signing.read_pubkey_text(f.read())
            if key:
                return key
        except OSError:
            pass
    return signing.read_pubkey_text(sig.get("pubkey", ""))


def verify(app, zpath, folder, expected_version=None):
    """沒問題回傳 zip 裡的版本號；有問題丟 InstallError（說明原因）。"""
    members = zip_members(zpath)
    rels = {rel for _, rel in members}
    if app["published"].get("signature"):
        key = trusted_pubkey(app, folder)
        if not key:
            raise InstallError("找不到可以信任的公鑰，不安裝")
        try:
            signing.verify_files(read_zip_files(zpath), key)
        except ValueError as e:
            raise InstallError(f"簽章驗證沒過，不安裝：{e}")
    version = None
    with zipfile.ZipFile(zpath) as z:
        names = dict((rel, n) for n, rel in members)
        for spec in app["install"].get("version_probe", []):
            if spec["file"] in names:
                version = read_version_from(z.read(names[spec["file"]]).decode("utf-8", "replace"), spec)
                if version:
                    break
    if expected_version and version and version.lstrip("vV") != str(expected_version).lstrip("vV"):
        raise InstallError(f"下載的版本是 v{version}，不是說好的 v{expected_version}，不安裝")
    launch = app["install"].get("launch", [])
    if launch and not any(p in rels or any(r.startswith(p + "/") for r in rels) for p in launch):
        raise InstallError("下載的內容不像這個軟體（找不到啟動檔），不安裝")
    return version


# ---------------------------------------------------------------------------
# 安裝與還原
# ---------------------------------------------------------------------------
KEEP_MIN, KEEP_MAX, KEEP_DEFAULT = 1, 3, 2


def is_preserved(rel, preserve):
    """zip 裡的 rel（用 / 分開）是不是「更新時不動」的：就是 preserve 裡的那個檔，或在那個資料夾底下。
    v0.44.0 起可以寫子資料夾裡的檔（config/my.json）；以前只比最上層的名字，寫了也沒用、會被蓋掉。
    大小寫不同也算（Windows、Mac 上是同一個檔）。"""
    rel = rel.lower()
    for p in preserve:
        p = str(p).replace("\\", "/").strip("/").lower()
        if p and (rel == p or rel.startswith(p + "/")):
            return True
    return False


class Installer:
    """備份（v0.16.0 起可以留好幾版）：最新的一份在 rollback/<id>/（rollback.json＋files/，和以前一樣），
    更早的在 rollback/<id>/older/1、older/2…（1 是第二新的）。每一份只存「那次更新蓋掉的檔＋新加的檔名」，
    所以要還原到兩版前，就是先還原最新的一份、再還原 older/1，一份一份往回。"""

    def __init__(self, data_dir, keep=None):
        self.data_dir = data_dir
        self.keep = keep            # 留幾版：None → 預設 2；可以是函式（Hub 傳 lambda 讀設定）

    def keep_count(self):
        k = self.keep() if callable(self.keep) else self.keep
        try:
            return max(KEEP_MIN, min(KEEP_MAX, int(k if k is not None else KEEP_DEFAULT)))
        except (TypeError, ValueError):
            return KEEP_DEFAULT

    def rollback_dir(self, app_id):
        return os.path.join(self.data_dir, "rollback", app_id)

    def _slot(self, app_id, i):
        """第 i 份（0 = 最新的）放在哪裡。"""
        return self.rollback_dir(app_id) if i == 0 else os.path.join(self.rollback_dir(app_id), "older", str(i))

    @staticmethod
    def _read_info(slot):
        try:
            with open(os.path.join(slot, "rollback.json"), encoding="utf-8") as f:
                info = json.load(f)
            return info if isinstance(info, dict) else None
        except (OSError, ValueError):
            return None

    def rollback_info(self, app_id):
        return self._read_info(self._slot(app_id, 0))

    def backups(self, app_id):
        """留著的備份，新的在前：[{version（還原後是哪一版）, from_version, bytes, at, steps}]。中間斷掉（某一份壞了）就只算到那裡。"""
        out = []
        for i in range(KEEP_MAX + 2):
            info = self._read_info(self._slot(app_id, i))
            if not info:
                break
            out.append(dict(info, steps=i + 1, bytes=int(info.get("bytes") or 0)))
        return out

    def _move_slot(self, app_id, src_i, dst_i):
        src, dst = self._slot(app_id, src_i), self._slot(app_id, dst_i)
        fsutil.rmtree(os.path.join(dst, "files"))
        for name in ("rollback.json",):
            try:
                os.remove(os.path.join(dst, name))
            except OSError:
                pass
        os.makedirs(dst, exist_ok=True)
        if os.path.isdir(os.path.join(src, "files")):
            os.replace(os.path.join(src, "files"), os.path.join(dst, "files"))
        if os.path.isfile(os.path.join(src, "rollback.json")):
            os.replace(os.path.join(src, "rollback.json"), os.path.join(dst, "rollback.json"))
        if src_i > 0:
            fsutil.rmtree(src)

    def _shift_older(self, app_id, keep):
        """要放新的一份之前：最舊的超過 keep 就丟，其他往後挪一格（最新的那份變成 older/1）。"""
        older = os.path.join(self.rollback_dir(app_id), "older")
        if keep <= 1 or not self.rollback_info(app_id):
            fsutil.rmtree(older)
            fsutil.rmtree(self.rollback_dir(app_id))
            return
        for i in range(KEEP_MAX + 2, keep - 1, -1):          # 超過的丟掉
            fsutil.rmtree(self._slot(app_id, i))
        for i in range(keep - 2, -1, -1):                     # older/(keep-2) → older/(keep-1)，…，最新 → older/1
            if self._read_info(self._slot(app_id, i)):
                self._move_slot(app_id, i, i + 1)

    def trim(self, app_id, keep=None):
        """只留 keep 份（設定改小了、整理空間時）。回傳丟掉的位元組。"""
        keep = keep or self.keep_count()
        freed = 0
        for i in range(keep, KEEP_MAX + 3):
            slot = self._slot(app_id, i)
            info = self._read_info(slot)
            if info:
                freed += int(info.get("bytes") or 0)
            if i > 0:
                fsutil.rmtree(slot)
        return freed

    def apply(self, app, zpath, folder, version=None, sha=None, progress=None):
        """把 zip 蓋到 folder。回傳 {files, added, rollback_bytes, seconds}。"""
        if is_dev_folder(folder):
            raise InstallError("這是開發資料夾（有 .git），不用 Yeep Hub 更新；請用收更新.bat 或 GitHub Desktop")
        t0 = time.monotonic()
        preserve = set(app["install"].get("preserve", []))
        marker = app["install"].get("marker")
        if marker:
            preserve.add(marker)
        members = [(n, rel) for n, rel in zip_members(zpath) if not is_preserved(rel, preserve)]
        os.makedirs(folder, exist_ok=True)

        rb = self.rollback_dir(app["id"])
        cur = self.rollback_info(app["id"])
        same_folder = bool(cur and os.path.normcase(cur.get("folder") or "") == os.path.normcase(os.path.abspath(folder)))
        self._shift_older(app["id"], self.keep_count() if same_folder else 1)   # 換了資料夾：舊的備份接不上，丟掉
        fsutil.rmtree(os.path.join(rb, "files"))
        os.makedirs(os.path.join(rb, "files"), exist_ok=True)
        prev_marker = None
        if marker:
            try:
                with open(os.path.join(folder, marker), encoding="utf-8") as f:
                    prev_marker = f.read().strip() or None
            except OSError:
                pass
        added, backed, n_backed = [], 0, 0
        for _, rel in members:
            dst = os.path.join(folder, *rel.split("/"))
            if os.path.isfile(dst):
                keep = os.path.join(rb, "files", *rel.split("/"))
                os.makedirs(os.path.dirname(keep), exist_ok=True)
                shutil.copy2(dst, keep)
                backed += os.path.getsize(dst)
                n_backed += 1
            else:
                added.append(rel)
        info = {"app": app["id"], "version": installed_version(app, folder), "new_version": version,
                "marker": prev_marker, "added": added, "bytes": backed, "files": n_backed, "at": time.time(),
                "folder": os.path.abspath(folder)}
        with open(os.path.join(rb, "rollback.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=1)

        done = 0
        try:
            with zipfile.ZipFile(zpath) as z:
                for name, rel in members:
                    dst = os.path.join(folder, *rel.split("/"))
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    tmp = dst + ".yeephub-new"
                    with z.open(name) as src, open(tmp, "wb") as out:
                        shutil.copyfileobj(src, out)
                    os.replace(tmp, dst)
                    done += 1
                    if progress:
                        progress(done, len(members))
            if marker and sha:
                with open(os.path.join(folder, marker), "w", encoding="utf-8") as f:
                    f.write(sha)
        except Exception as e:  # noqa: BLE001 — 任何錯誤都要先恢復原狀
            self._restore(app, folder, info)
            self._drop_newest(app["id"])
            if isinstance(e, PermissionError):
                raise InstallError("有檔案正在使用中，寫不進去（軟體是不是還開著？）已經恢復原狀")
            raise InstallError(f"安裝到一半失敗，已經恢復原狀：{e}")
        return {"files": len(members), "added": len(added), "rollback_bytes": backed,
                "seconds": time.monotonic() - t0}

    def _drop_newest(self, app_id):
        """最新的一份用掉了（或這次更新失敗、它沒用了）：丟掉，older/1 變成最新的，其他往前挪。"""
        fsutil.rmtree(os.path.join(self.rollback_dir(app_id), "files"))
        try:
            os.remove(os.path.join(self.rollback_dir(app_id), "rollback.json"))
        except OSError:
            pass
        i = 1
        while self._read_info(self._slot(app_id, i)):
            self._move_slot(app_id, i, i - 1)
            i += 1
        if not self.rollback_info(app_id):
            fsutil.rmtree(self.rollback_dir(app_id))

    def _restore(self, app, folder, info, slot=None):
        rb = slot or self.rollback_dir(app["id"])
        files = os.path.join(rb, "files")
        for base, _dirs, names in os.walk(files):
            for name in names:
                src = os.path.join(base, name)
                rel = os.path.relpath(src, files)
                dst = os.path.join(folder, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
        for rel in info.get("added", []):
            p = os.path.join(folder, *rel.split("/"))
            for path in (p, p + ".yeephub-new"):
                try:
                    os.remove(path)
                except OSError:
                    pass
        marker = app["install"].get("marker")
        if marker:
            mp = os.path.join(folder, marker)
            if info.get("marker"):
                with open(mp, "w", encoding="utf-8") as f:
                    f.write(info["marker"])
            else:
                try:
                    os.remove(mp)
                except OSError:
                    pass

    def rollback(self, app, folder, steps=1):
        """還原 steps 版（1 = 上一版）。一份一份往回還原；中間出錯就停在那一版、說清楚。回傳還原後的版本號（不知道就是 None）。"""
        have = self.backups(app["id"])
        if not have:
            raise InstallError("沒有上一版的備份")
        steps = max(1, min(int(steps or 1), len(have)))
        version = None
        for n in range(steps):
            info = self.rollback_info(app["id"])
            if info.get("folder") and os.path.normcase(os.path.abspath(folder)) != os.path.normcase(info["folder"]):
                raise InstallError(f"備份是 {info['folder']} 的，不是這個資料夾")
            try:
                self._restore(app, folder, info)
            except PermissionError:
                done = f"（已經還原到 v{version}）" if version else ""
                raise InstallError("有檔案正在使用中（軟體是不是還開著？）先關掉再還原" + done)
            version = info.get("version")
            self._drop_newest(app["id"])
        return version
