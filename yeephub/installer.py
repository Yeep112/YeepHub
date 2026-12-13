"""安裝／更新／還原（使用者模式）。

做法（和各軟體自己的自動更新一樣「蓋上去」，不整個資料夾換掉，使用者自己的檔案不會不見）：
  1. 下載的 zip 先驗證：zip 沒壞、路徑安全、版本號對得上；有簽章的軟體（LowTempAnalysis）先驗簽章
  2. 要被蓋掉的檔案先複製一份到 %LOCALAPPDATA%\\YeepHub\\rollback\\<軟體>\\（只留上一版一份）
  3. 新檔案寫進安裝資料夾（apps.json 的 preserve 列的第一層檔案／資料夾不碰，例如設定檔、jobs）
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

from . import signing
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
class Installer:
    def __init__(self, data_dir):
        self.data_dir = data_dir

    def rollback_dir(self, app_id):
        return os.path.join(self.data_dir, "rollback", app_id)

    def rollback_info(self, app_id):
        try:
            with open(os.path.join(self.rollback_dir(app_id), "rollback.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def apply(self, app, zpath, folder, version=None, sha=None, progress=None):
        """把 zip 蓋到 folder。回傳 {files, added, rollback_bytes, seconds}。"""
        if is_dev_folder(folder):
            raise InstallError("這是開發資料夾（有 .git），不用 Yeep Hub 更新；請用收更新.bat 或 GitHub Desktop")
        t0 = time.monotonic()
        preserve = set(app["install"].get("preserve", []))
        marker = app["install"].get("marker")
        if marker:
            preserve.add(marker)
        members = [(n, rel) for n, rel in zip_members(zpath) if rel.split("/", 1)[0] not in preserve]
        os.makedirs(folder, exist_ok=True)

        rb = self.rollback_dir(app["id"])
        shutil.rmtree(rb, ignore_errors=True)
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
            shutil.rmtree(rb, ignore_errors=True)
            if isinstance(e, PermissionError):
                raise InstallError("有檔案正在使用中，寫不進去（軟體是不是還開著？）已經恢復原狀")
            raise InstallError(f"安裝到一半失敗，已經恢復原狀：{e}")
        return {"files": len(members), "added": len(added), "rollback_bytes": backed,
                "seconds": time.monotonic() - t0}

    def _restore(self, app, folder, info):
        rb = self.rollback_dir(app["id"])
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

    def rollback(self, app, folder):
        """還原上一版。回傳還原後的版本號（不知道就是 None）。"""
        info = self.rollback_info(app["id"])
        if not info:
            raise InstallError("沒有上一版的備份")
        if info.get("folder") and os.path.normcase(os.path.abspath(folder)) != os.path.normcase(info["folder"]):
            raise InstallError(f"備份是 {info['folder']} 的，不是這個資料夾")
        try:
            self._restore(app, folder, info)
        except PermissionError:
            raise InstallError("有檔案正在使用中（軟體是不是還開著？）先關掉再還原")
        shutil.rmtree(self.rollback_dir(app["id"]), ignore_errors=True)
        return info.get("version")
