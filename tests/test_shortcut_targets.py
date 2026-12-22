"""讀 Windows 捷徑（.lnk）指到哪裡。

從 test_v080.py 搬來（v0.39.0：測試檔依功能命名，內容沒改）。原本的說明：
v0.8.0：每週回顧、卡片拖曳換位置（自訂順序）、外掛「我的資料夾」帶樣品編號、迷你列左右／高度／記住位置、
體檢查 Python 和捷徑、網站的「接上 Yeep Hub」頁（tests/site.test.js）。
"""
import os
import struct
import time
import unittest
from unittest import mock

from tests.helpers import isolate_marks, tempdir, write
from yeephub import demo, owner, plugins, shortcuts, status
from yeephub.yeep_core import receivemark as RM


try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


def make_lnk(target, unicode_path=False, workdir=None):
    """做一個最小的 .lnk（只有 LinkInfo 的本機路徑，或只有工作資料夾）：測試 shortcuts.target_of 用。"""
    flags = 0x80
    body = b""
    if workdir is None:
        flags |= 0x2
        vol = struct.pack("<IIII", 17, 3, 0, 16) + b"\x00"
        hsize = 0x24 if unicode_path else 0x1C
        base_off = hsize + len(vol)
        ansi = (target.encode("latin-1", "replace") if not unicode_path else b"") + b"\x00"
        suffix_off = base_off + len(ansi)
        uoff = suffix_off + 1
        head = struct.pack("<7I", 0, hsize, 1, hsize, base_off, 0, suffix_off)
        if unicode_path:
            head += struct.pack("<II", uoff, 0)
        li = head + vol + ansi + b"\x00" + (target.encode("utf-16-le") + b"\x00\x00" if unicode_path else b"")
        li = struct.pack("<I", len(li)) + li[4:]
        body += li
    else:
        flags |= 0x10
        s = workdir.encode("utf-16-le")
        body += struct.pack("<H", len(workdir)) + s
    header = struct.pack("<I", 0x4C) + bytes.fromhex("0114020000000000C000000000000046") + struct.pack("<I", flags)
    header += b"\x00" * (0x4C - len(header))
    return header + body + b"\x00\x00\x00\x00"


class ShortcutTargetTest(unittest.TestCase):
    def test_read_targets(self):
        self.assertEqual(shortcuts.target_of(make_lnk("C:\\Old\\MagicTool\\run.bat")), "C:\\Old\\MagicTool\\run.bat")
        self.assertEqual(shortcuts.target_of(make_lnk("D:\\量測\\run.bat", unicode_path=True)), "D:\\量測\\run.bat")
        self.assertEqual(shortcuts.target_of(make_lnk("", workdir="D:\\Tool")), "D:\\Tool")
        self.assertIsNone(shortcuts.target_of(b"nope"))
        self.assertIsNone(shortcuts.target_of(make_lnk("C:\\x")[:0x50]))


if __name__ == "__main__":
    unittest.main()
