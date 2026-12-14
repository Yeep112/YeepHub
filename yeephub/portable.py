"""整包搬家（v0.7.0，學 Stability Matrix、Flow Launcher 的可攜版）：把 Yeep Hub 的資料（設定、釘選、圖片、備份、紀錄）
放進程式資料夾的 YeepHubData\\，整個資料夾複製到別的磁碟、隨身碟、別台電腦，打開就是原本的樣子。

  · 開發資料夾（有 .git，例如擁有者的 D:\\YeepHub）不能用：資料夾裡的東西會被 git 看到，有不小心推上 GitHub 的風險。
    （.gitignore 也擋了 YeepHubData*/，雙重保險。）
  · 搬的時候：下載暫存不搬；state.json 裡指到舊資料夾的路徑（圖片、排好的更新）一起改成新的。
  · 改好後要重新打開 Yeep Hub 才會用新的位置（現在開著的還在用舊的）。
"""
from __future__ import annotations

import json
import os
import shutil
import time

from . import ROOT, config, fsutil, installer

SKIP = {"downloads", "__pycache__"}


class PortableError(Exception):
    pass


def is_portable(root=None):
    return os.path.isdir(config.portable_dir(root))


def _rewrite(obj, old, new):
    """state.json 裡所有以 old 開頭的路徑換成 new 開頭。"""
    if isinstance(obj, dict):
        return {k: _rewrite(v, old, new) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_rewrite(v, old, new) for v in obj]
    if isinstance(obj, str):
        a = os.path.normcase(os.path.abspath(obj)) if os.path.isabs(obj) else None
        o = os.path.normcase(os.path.abspath(old))
        if a and (a == o or a.startswith(o + os.sep)):
            return os.path.join(new, os.path.relpath(obj, old))
    return obj


def _copy(src, dst):
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(src):
        if name in SKIP:
            continue
        s, d = os.path.join(src, name), os.path.join(dst, name)
        if os.path.isdir(s):
            shutil.copytree(s, d, dirs_exist_ok=True)
        else:
            shutil.copy2(s, d)
    st = os.path.join(dst, "state.json")
    if os.path.isfile(st):
        with open(st, encoding="utf-8") as f:
            data = json.load(f)
        data = _rewrite(data, src, dst)
        data.pop("staged", None)                 # 排好的更新是下載暫存（沒搬）：不要留著指到不存在的檔
        tmp = st + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, st)


def make_portable(data_dir, root=None):
    """把現在的資料複製進程式資料夾的 YeepHubData\\。回傳新的位置。"""
    root = root or ROOT
    if installer.is_dev_folder(root):
        raise PortableError("這是開發資料夾（有 .git）：資料放進來可能不小心被推上 GitHub，所以不能用整包搬家。"
                            "要換電腦請用「匯出設定」。")
    dst = config.portable_dir(root)
    if os.path.isdir(dst):
        raise PortableError("已經是整包搬家模式了")
    try:
        _copy(data_dir, dst)
        with open(os.path.join(dst, "說明.txt"), "w", encoding="utf-8") as f:
            f.write("這是 Yeep Hub 的資料（設定、釘選、圖片、上一版的備份、紀錄）。\n"
                    "整個 Yeep Hub 資料夾（連這個 YeepHubData）一起複製，就能在別的地方用。\n"
                    "不想用了：在 Yeep Hub 按「⋯」→「整包搬家」→「改回放在這台電腦」。\n")
    except OSError as e:
        fsutil.rmtree(dst)
        raise PortableError(f"複製失敗（{e}），什麼都沒有改")
    return dst


def leave_portable(root=None, target=None, now=None):
    """改回放在這台電腦：資料複製回平常的位置，YeepHubData 改名成 YeepHubData-停用-日期（確認沒問題再自己刪）。"""
    root = root or ROOT
    src = config.portable_dir(root)
    if not os.path.isdir(src):
        raise PortableError("現在不是整包搬家模式")
    target = target or config.default_data_dir()
    try:
        _copy(src, target)
    except OSError as e:
        raise PortableError(f"複製失敗（{e}），什麼都沒有改")
    stamp = time.strftime("%Y%m%d-%H%M", time.localtime(now or time.time()))
    old = src + f"-停用-{stamp}"
    try:
        os.replace(src, old)
    except OSError as e:
        raise PortableError(f"資料已經複製回 {target}，但 YeepHubData 改不了名（{e}）：關掉 Yeep Hub 後自己改名或刪掉")
    return target, old
