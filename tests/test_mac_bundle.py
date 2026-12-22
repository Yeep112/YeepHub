"""Mac 的 .app 裡的 yeep.json。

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


class MacBundleTest(unittest.TestCase):
    """Mac 的 .app 裡的 yeep.json（Contents/Resources/yeep.json，v0.8.0）。"""

    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, self.d)
        self.apps_dir = os.path.join(self.d, "Applications")

    def bundle(self, name, aid, version="1.2.3"):
        app = os.path.join(self.apps_dir, name + ".app")
        res = os.path.join(app, "Contents", "Resources")
        write(os.path.join(res, "tool.py"), f'VERSION = "{version}"\n')
        write(os.path.join(app, "Contents", "MacOS", "Tool"), "#!/bin/sh\n")
        import json
        write(os.path.join(res, "yeep.json"), json.dumps(
            {"yeep": 1, "id": aid, "name": name, "launch": ["Contents/MacOS/Tool"],
             "version": {"file": "Contents/Resources/tool.py", "regex": r'^VERSION = "([0-9.]+)"'}}))
        return app

    def test_read_bundle(self):
        from yeephub import localapps
        app = self.bundle("My Tool", "my-mac-tool")
        man = localapps.read(app)
        self.assertEqual(man["_bundle"], "My Tool.app")
        self.assertEqual(localapps.install_folder(app, man), self.apps_dir)
        a = localapps.to_app(man, app)
        self.assertEqual(a["install"]["launch"], ["My Tool.app"])              # 用 .app 本身打開
        self.assertEqual(a["install"]["version_probe"][0]["file"], "My Tool.app/Contents/Resources/tool.py")
        self.assertEqual(a["local_folder"], os.path.abspath(self.apps_dir))
        self.assertIsNone(localapps.read(self.apps_dir))                       # .app 所在的資料夾本身沒有
        self.assertEqual(localapps.candidates([self.apps_dir]), [app])

    def test_known_app_in_bundle(self):
        app = self.bundle("Notebook Launcher", "notebook")
        kind, aid = self.hub.add_folder(app)
        self.assertEqual((kind, aid), ("known", "notebook"))
        self.assertEqual(self.hub.folder(self.hub.app("notebook")), os.path.abspath(self.apps_dir))
        n = len(self.hub.events())
        self.assertEqual(self.hub.discover(roots=[self.apps_dir]), [])             # 已經是它：不再加、不再記
        self.assertEqual(len(self.hub.events()), n)

    def test_local_bundle_gets_card(self):
        app = self.bundle("Lab Clock", "lab-clock", "2.0.1")
        self.assertEqual(self.hub.discover(roots=[self.apps_dir]), ["lab-clock"])
        a = self.hub.app("lab-clock")
        self.assertEqual(self.hub.installed_version(a), "2.0.1")


if __name__ == "__main__":
    unittest.main()
