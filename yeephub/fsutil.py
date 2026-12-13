"""刪資料夾的小工具：Windows 上 git 的檔案是唯讀的，shutil.rmtree 會刪不掉，這裡先拿掉唯讀再刪。"""
from __future__ import annotations

import os
import shutil
import stat
import sys
import time


def _retry(func, path, _exc):
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        func(path)
    except OSError:
        pass


def rmtree(path, tries=3):
    """盡量把整個資料夾刪乾淨（唯讀檔也刪）。刪不掉就算了，不丟錯誤。回傳是否刪乾淨。"""
    for i in range(tries):
        if not os.path.exists(path):
            return True
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(path, onexc=_retry)
            else:
                shutil.rmtree(path, onerror=_retry)
        except OSError:
            pass
        if not os.path.exists(path):
            return True
        time.sleep(0.2 * (i + 1))  # Windows 上剛關掉的檔案可能還被鎖住一下
    return not os.path.exists(path)
