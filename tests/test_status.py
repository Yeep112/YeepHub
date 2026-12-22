"""卡片的即時數據（status.py）：格式、上限、mtime 快取、隱藏。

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


class StatusTest(unittest.TestCase):
    def test_parse_and_limits(self):
        now = time.time()
        d = status.parse({"items": [{"label": "很長很長很長很長很長很長的標籤", "value": "x" * 50, "tone": "warn"},
                                    {"label": "b", "value": {"bad": 1}}, {"label": "c", "value": 3}] +
                         [{"label": str(i), "value": i} for i in range(10)], "line": "y" * 200,
                          "updated": "2026-01-01T00:00:00"}, now=now)
        self.assertEqual(len(d["items"]), 6)
        self.assertEqual(len(d["items"][0][0]), 12)
        self.assertEqual(len(d["items"][0][1]), 24)
        self.assertEqual(d["items"][1], ("c", "3", ""))
        self.assertEqual(len(d["line"]), 80)
        self.assertTrue(d["stale"])
        self.assertIsNone(status.parse({"items": []}))
        self.assertIsNone(status.parse([1, 2]))
        run = status.parse({"running": {"version": "1.81.23", "pid": 1234}})          # v0.9.1：只有正在跑的版本也算
        self.assertEqual(run["running"], {"version": "1.81.23", "pid": 1234})
        for bad in ({"version": "1", "pid": True}, {"version": "1", "pid": 0}, {"version": 1, "pid": 5}, "x"):
            self.assertIsNone(status.parse({"running": bad}))

    def test_reader_cache_and_changed(self):
        with tempdir() as d:
            r = status.Reader(d)
            app = {"id": "x"}
            self.assertIsNone(r.read(app))
            status.write("x", [("a", "1")], base=d)
            self.assertTrue(r.changed(app))
            self.assertEqual(r.read(app)["items"], [("a", "1", "")])
            self.assertFalse(r.changed(app))
            time.sleep(0.02)
            status.write("x", [("a", "22", "good")], "說明", base=d)
            os.utime(os.path.join(d, "x.json"), (time.time() + 5, time.time() + 5))
            self.assertTrue(r.changed(app))
            self.assertEqual(r.read(app)["items"], [("a", "22", "good")])
            write(os.path.join(d, "x.json"), "{broken")
            self.assertIsNone(r.read(app))

    def test_hub_card_data_and_hide(self):
        hub, d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d)
        self.assertEqual(hub.view(hub.app("tallomi"))["data"]["items"][0][0], "本月支出")
        hub.hide_card_data("tallomi")
        self.assertIsNone(hub.view(hub.app("tallomi"))["data"])
        hub.hide_card_data("tallomi", False)
        hub.ui_set("card_data", False)
        self.assertIsNone(hub.view(hub.app("magictool"))["data"])


if __name__ == "__main__":
    unittest.main()
