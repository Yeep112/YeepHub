"""整包搬家（YeepHubData）。

從 test_v070.py 搬來（v0.39.0：測試檔依功能命名，內容沒改）。原本的說明：
v0.7.0：yeep.json（自己加的軟體、加入既有資料夾、自動找）、外掛（只能宣告）、卡片即時數據、動態、體檢、
整包搬家、迷你列、閒置休眠、「有新版／最近開過」只排一行。
"""
import json
import os
import time
import unittest
from unittest import mock

from tests.helpers import tempdir, write
from yeephub import config, demo, localapps, plugins, portable, status


try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


def make_tool(base, aid="my-tool", name="我的工具", extra=None):
    folder = os.path.join(base, aid)
    man = {"yeep": 1, "id": aid, "name": name, "launch": ["run.bat"], "tagline": "一句話",
           "version": {"file": "release.json", "json": "version"}, "icon": "icon.gif",
           "actions": [{"label": "說明", "open": "說明.pdf"}, {"label": "網站", "url": "https://example.com"},
                       {"label": "壞的", "url": "http://insecure"}, {"label": "程式", "open": "evil.bat"}]}
    man.update(extra or {})
    write(os.path.join(folder, "yeep.json"), json.dumps(man, ensure_ascii=False))
    write(os.path.join(folder, "run.bat"), "echo\n")
    write(os.path.join(folder, "release.json"), json.dumps({"version": "2.3.4"}))
    write(os.path.join(folder, "說明.pdf"), b"%PDF-1.4")
    write(os.path.join(folder, "evil.bat"), "echo\n")
    demo.demo_gif(os.path.join(folder, "icon.gif"))
    return folder


def hub_act(hub, aid, label):
    return next(a for a in hub.actions(hub.app(aid)) if a["label"] == label)


class PortableTest(unittest.TestCase):
    def test_make_and_leave(self):
        with tempdir() as d:
            root = os.path.join(d, "YeepHub")
            data = os.path.join(d, "data")
            os.makedirs(root)
            write(os.path.join(data, "media", "header-1.png"), b"p")
            write(os.path.join(data, "downloads", "x.zip"), b"z")
            write(os.path.join(data, "state.json"), json.dumps(
                {"ui": {"header_pic": os.path.join(data, "media", "header-1.png")},
                 "staged": {"a": {"zip": os.path.join(data, "downloads", "x.zip")}}}))
            dst = portable.make_portable(data, root=root)
            self.assertTrue(portable.is_portable(root))
            self.assertFalse(os.path.exists(os.path.join(dst, "downloads")))
            with open(os.path.join(dst, "state.json"), encoding="utf-8") as f:
                st = json.load(f)
            self.assertEqual(st["ui"]["header_pic"], os.path.join(dst, "media", "header-1.png"))
            self.assertNotIn("staged", st)
            with self.assertRaises(portable.PortableError):
                portable.make_portable(data, root=root)           # 已經是了
            back = os.path.join(d, "back")
            target, old = portable.leave_portable(root=root, target=back)
            self.assertFalse(portable.is_portable(root))
            self.assertTrue(os.path.isdir(old))
            with open(os.path.join(back, "state.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["ui"]["header_pic"], os.path.join(back, "media", "header-1.png"))
            # 開發資料夾不行
            dev = os.path.join(d, "dev")
            os.makedirs(os.path.join(dev, ".git"))
            with self.assertRaises(portable.PortableError):
                portable.make_portable(data, root=dev)

    def test_gitignore_blocks_portable_data(self):
        with open(os.path.join(config.ROOT, ".gitignore"), encoding="utf-8") as f:
            self.assertIn("/YeepHubData*/", f.read())


if __name__ == "__main__":
    unittest.main()
