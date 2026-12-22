"""動態和體檢。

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


class EventsHealthTest(unittest.TestCase):
    def test_events_and_health(self):
        hub, d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d)
        hub.open("magictool", opener=lambda p, f: None)
        hub.mark_open_failed("inspectr", 3)
        hub.store.section("dirs")["magpie"] = os.path.join(d, "gone")
        evs = hub.events()
        self.assertEqual([e["kind"] for e in evs[:2]], ["openfail", "open"])
        self.assertEqual(len(hub.events("magictool")), 1)
        hub.log_event("a", None, "1", now=100.0, save=False)        # 同一個時間：後記的排前面（Windows 時鐘解析度）
        hub.log_event("b", None, "2", now=100.0, save=False)
        self.assertEqual([e["kind"] for e in hub.events(kinds=("a", "b"))], ["b", "a"])
        for i in range(hub.EVENTS_KEEP + 20):
            hub.log_event("x", None, str(i), save=False)
        self.assertEqual(len(hub.store.section("events")["items"]), hub.EVENTS_KEEP)
        issues = {(i["app"], i["fix"]) for i in hub.health()}
        self.assertIn(("magpie", "folder"), issues)
        self.assertIn(("inspectr", "log"), issues)
        hub.open("inspectr", opener=lambda p, f: None)         # 打開成功 → 不再列
        self.assertNotIn(("inspectr", "log"), {(i["app"], i["fix"]) for i in hub.health()})


if __name__ == "__main__":
    unittest.main()
