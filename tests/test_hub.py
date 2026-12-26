import hashlib
import json
import os
import unittest

from yeephub import config, installer, sources
from yeephub.hub import Hub, HubError
from yeephub.installer import Installer
from yeephub.store import Store
from tests.helpers import FakeNet, tempdir, write, zip_bytes

SHA1, SHA2, SHAP = "1" * 40, "2" * 40, "3" * 40
REPO = "Yeep112/MagicTool"


def mt_files(v):
    return {"run_magic.bat": "echo\r\n", "release.json": json.dumps({"version": v}), "magic/x.py": v}


def make_hub(d, net=None, owner=False, procs=None, offline_mode=False):
    cfg = config.load()
    cfg["apps"] = [a for a in cfg["apps"] if a["id"] in ("magictool", "tallomi")]
    folder = os.path.join(d, "MagicTool")
    for rel, t in mt_files("1.0.0").items():
        write(os.path.join(folder, *rel.split("/")), t)
    store = Store(os.path.join(d, "data", "state.json"))
    store.section("dirs")["magictool"] = folder
    clone = config.expand(config.find(cfg, "magictool")["owner"]["clone"])
    exists = (lambda p: p.startswith(clone)) if owner else (lambda p: False)
    hub = Hub(cfg=cfg, store=store, net=net or FakeNet(), inst=Installer(os.path.join(d, "data")),
              platform="windows", exists=exists, offline_mode=offline_mode,
              proc_runner=procs or (lambda *a, **k: None), owner_check=lambda apps, ex: owner)      # 假的電腦沒有真的發佈私鑰
    hub.marks = False          # 開發資料夾是真的 D:\MagicTool：不讀寫那裡的收更新紀錄（v0.23.1；要測紀錄的用 isolate_marks）
    return hub, folder


def github(version="1.1.0", pending=None, runs=None):
    zdata = zip_bytes(mt_files(version))
    refs = {"main": SHA2}
    raw = {(REPO, SHA2, "release.json"): json.dumps({"version": version, "date": "2026-12-13",
                                                      "notes": ["新功能"]}).encode()}
    if pending:
        refs["pending"] = SHAP
        raw[(REPO, SHAP, "release.json")] = json.dumps({"version": pending}).encode()
    raw[("Yeep112/tallomi", SHA1, "manifest.json")] = b'{"version": "1.81.23", "notes": []}'
    return FakeNet(refs={REPO: refs, "Yeep112/tallomi": {"main": SHA1}}, raw=raw,
                   runs={(REPO, SHAP): runs or []}, tree={(REPO, SHA2): 50_000},
                   files={f"https://codeload.github.com/{REPO}/zip/{SHA2}": zdata})


class HubTest(unittest.TestCase):
    def test_refresh_view_update_rollback(self):
        with tempdir() as d:
            hub, folder = make_hub(d, github())
            app = hub.app("magictool")
            self.assertEqual(hub.refresh(auto=False), {})
            v = hub.view(app)
            self.assertTrue(v["update"])
            self.assertEqual((v["installed"], v["published"]["version"]), ("1.0.0", "1.1.0"))
            self.assertIsNotNone(v["time"][0])
            pf = hub.preflight(app)
            self.assertTrue(pf["ok"])
            self.assertIsNone(pf["running"])                       # 看不出來（測試裡沒有程式清單）
            res = hub.update("magictool")
            self.assertEqual(res["version"], "1.1.0")
            v = hub.view(app)
            self.assertFalse(v["update"])
            self.assertEqual(v["rollback"]["version"], "1.0.0")
            self.assertTrue(hub.store.timings("magictool", "install_s"))
            self.assertEqual(hub.rollback("magictool"), "1.0.0")
            self.assertEqual(installer.installed_version(app, folder), "1.0.0")

    def test_tallomi_card_is_website_only(self):
        with tempdir() as d:
            hub, _ = make_hub(d, github())
            hub.refresh(auto=False)
            v = hub.view(hub.app("tallomi"))
            self.assertTrue(v["website_only"])
            self.assertFalse(hub.preflight(hub.app("tallomi"))["ok"])

    def test_skip_and_later(self):
        with tempdir() as d:
            hub, _ = make_hub(d, github())
            hub.refresh(auto=False)
            hub.skip("magictool", "1.1.0")
            self.assertTrue(hub.view(hub.app("magictool"))["hidden"])
            hub.unskip("magictool")
            self.assertFalse(hub.view(hub.app("magictool"))["hidden"])
            hub.snooze("magictool")
            self.assertTrue(hub.view(hub.app("magictool"))["hidden"])
            # 略過的是 1.1.0；有更新的 1.2.0 時又會出現
            hub2, _ = make_hub(d, github("1.2.0"))
            hub2.store.section("skip")["magictool"] = "1.1.0"
            hub2.refresh(auto=False)
            self.assertFalse(hub2.view(hub2.app("magictool"))["hidden"])

    def test_offline_uses_cache_and_auto_check_respects_offline_mode(self):
        with tempdir() as d:
            hub, _ = make_hub(d, github())
            hub.refresh(auto=False)
            hub.net = FakeNet(offline=True)
            errors = hub.refresh(auto=False)
            self.assertIn("*", errors)
            self.assertEqual(len(hub.net.calls), 1)                 # 一沒網路就停，不每個軟體都試
            self.assertEqual(hub.view(hub.app("magictool"))["published"]["version"], "1.1.0")
            hub2, _ = make_hub(d, FakeNet(), offline_mode=True)
            self.assertIn("*", hub2.refresh(auto=True))
            self.assertEqual(hub2.net.calls, [])                    # 離線模式：打開時不連網

    def test_open_works_offline(self):
        with tempdir() as d:
            hub, folder = make_hub(d, FakeNet(offline=True))
            opened = []
            info = hub.open("magictool", opener=lambda path, *a: opened.append(path))
            self.assertEqual(info["used"], "run_magic.bat")
            self.assertEqual(len(opened), 1)

    def test_running_app_detected(self):
        with tempdir() as d:
            hub, folder = make_hub(d, github())

            class Done:
                returncode = 0
                stdout = f"123\tpython {os.path.join(folder, 'magic', 'x.py')}\n456\tnotepad.exe\n"

            hub.proc_runner = lambda *a, **k: Done()
            hub.refresh(auto=False)
            self.assertIs(hub.preflight(hub.app("magictool"))["running"], True)
            Done.stdout = "456\tnotepad.exe\n"
            self.assertIs(hub.preflight(hub.app("magictool"))["running"], False)

    def test_stage_then_apply_on_open(self):
        with tempdir() as d:
            hub, folder = make_hub(d, github())
            hub.refresh(auto=False)
            self.assertEqual(hub.stage("magictool"), "1.1.0")
            self.assertEqual(installer.installed_version(hub.app("magictool"), folder), "1.0.0")
            self.assertEqual(hub.apply_staged("magictool"), "1.1.0")
            self.assertEqual(installer.installed_version(hub.app("magictool"), folder), "1.1.0")
            self.assertIsNone(hub.apply_staged("magictool"))

    def test_bad_download_is_not_installed(self):
        with tempdir() as d:
            net = github()
            net.files = {k: zip_bytes({"README.md": "not the app"}) for k in net.files}
            hub, folder = make_hub(d, net)
            hub.refresh(auto=False)
            with self.assertRaises(Exception):
                hub.update("magictool")
            self.assertEqual(installer.installed_version(hub.app("magictool"), folder), "1.0.0")
            self.assertEqual(os.listdir(os.path.join(d, "data", "downloads")) if os.path.isdir(
                os.path.join(d, "data", "downloads")) else [], [])

    def test_owner_mode_pending(self):
        with tempdir() as d:
            runs = [{"name": "windows", "status": "completed", "conclusion": "failure"}]
            hub, _ = make_hub(d, github(pending="1.2.0", runs=runs), owner=True)
            self.assertTrue(hub.owner_mode)
            hub.refresh(auto=False)
            v = hub.view(hub.app("magictool"))
            self.assertEqual(v["pending"]["version"], "1.2.0")
            self.assertFalse(v["can_receive"])                       # 雲端測試沒過：不能收
            hub2, _ = make_hub(d, github(pending="1.2.0", runs=[dict(runs[0], conclusion="success")]), owner=True)
            hub2.refresh(auto=False)
            self.assertTrue(hub2.view(hub2.app("magictool"))["can_receive"])

    def test_user_mode_has_no_pending(self):
        with tempdir() as d:
            hub, _ = make_hub(d, github(pending="1.2.0"))
            self.assertFalse(hub.owner_mode)
            hub.refresh(auto=False)
            self.assertIsNone(hub.view(hub.app("magictool"))["pending"])
            self.assertFalse(any(c[0] == "runs" for c in hub.net.calls))

    def test_receive_judged_by_pending_gone(self):
        with tempdir() as d:
            net = github(pending="1.2.0", runs=[{"name": "w", "status": "completed", "conclusion": "success"}])
            hub, _ = make_hub(d, net, owner=True)
            hub.refresh(auto=False)

            class P:
                returncode = 0

                def __init__(self, *a, **k):
                    net.refs_[REPO] = {"main": SHAP}                 # 收更新把 pending 發佈到 main

                def wait(self):
                    return 0
            ok, secs = hub.receive("magictool", popen=P)
            self.assertTrue(ok)
            self.assertTrue(hub.store.timings("magictool", "receive_s"))

    def test_every_version_that_came_together(self):
        """一次換好幾版（v0.77.0）：收更新、更新之後都說得出這次一起過來的每一版多了什麼；不知道從哪一版來的只說這一版。"""
        def body(ver, *old):
            return json.dumps({"version": ver, "notes": [f"{ver} 的說明", "第二條"],
                               "history": [{"version": v, "date": "", "notes": [f"{v} 的說明"]} for v in old]}).encode()
        with tempdir() as d:
            net = github(pending="1.4.0", runs=[{"name": "w", "status": "completed", "conclusion": "success"}])
            net.raw_[(REPO, SHAP, "release.json")] = body("1.4.0", "1.3.0", "1.2.0", "1.1.0", "1.0.0")
            hub, _ = make_hub(d, net, owner=True)
            hub.refresh(auto=False)
            pend = hub.view(hub.app("magictool"))["pending"]
            self.assertEqual([(v, n) for v, _d, n in sources.pending_versions(pend, "1.1.0")],
                             [("1.4.0", ["1.4.0 的說明", "第二條"]), ("1.3.0", ["1.3.0 的說明"]), ("1.2.0", ["1.2.0 的說明"])])
            self.assertEqual(sources.pending_line(pend, "1.1.0"), "3 版一起收：1.4.0 的說明")
            self.assertEqual(sources.pending_line(pend, "1.3.0"), "1.4.0 的說明")                    # 只有一版：照舊

            class P:
                returncode = 0

                def __init__(self, *a, **k):
                    net.refs_[REPO] = {"main": SHAP}

                def wait(self):
                    return 0
            self.assertEqual(hub.whats_new("magictool", "1.1.0"), [("1.1.0", "2026-12-13", ["新功能"])])
            self.assertTrue(hub.receive("magictool", popen=P)[0])
            self.assertEqual([v for v, _d, _n in hub.whats_new("magictool", "1.4.0")], ["1.4.0", "1.3.0", "1.2.0"])
            self.assertEqual([v for v, _d, _n in hub.whats_new("magictool", "1.3.0")], ["1.3.0"])     # 還原回去的那一版：只說它自己
            self.assertEqual(hub.whats_new("magictool", "1.5.0"), [])                                  # 網站還沒跟上：不拿上一版的來充數
            self.assertEqual(hub.whats_new("magictool", None), [])
            # 沒有記到從哪一版來的（舊版 Yeep Hub 收的、在資料夾收的）：從動態裡找上一次成功的（v0.78.0）
            hub.store.section("jumps").clear()
            hub.store.section("events")["items"] = []
            self.assertEqual([v for v, _d, _n in hub.whats_new("magictool", "1.4.0")], ["1.4.0"])
            for text in ("收更新 v1.1.0：已發佈", "收更新 v1.2.0：沒有發佈（測試沒過）", "Magic Tool：12:40 從資料夾收了 v1.4.0（已發佈）", "收更新 v1.5.0：沒有發佈"):
                hub.log_event("receive", "magictool", text)
            self.assertEqual([v for v, _d, _n in hub.whats_new("magictool", "1.4.0")], ["1.4.0", "1.3.0", "1.2.0"])
        with tempdir() as d:
            net = github("1.4.0")
            net.raw_[(REPO, SHA2, "release.json")] = body("1.4.0", "1.3.0", "1.2.0", "1.1.0", "1.0.0", "0.9.0")
            hub, _ = make_hub(d, net)
            hub.refresh(auto=False)
            hub.update("magictool")                                                                   # 這台電腦本來是 1.0.0
            self.assertEqual([v for v, _d, _n in hub.whats_new("magictool", "1.4.0")], ["1.4.0", "1.3.0", "1.2.0", "1.1.0"])

    def test_disk_space_check(self):
        with tempdir() as d:
            hub, _ = make_hub(d, github())
            hub.refresh(auto=False)
            orig = installer.disk_free
            installer.disk_free = lambda p: 10
            try:
                pf = hub.preflight(hub.app("magictool"))
            finally:
                installer.disk_free = orig
            self.assertFalse(pf["ok"])
            self.assertIn("空間", pf["problems"][0])


if __name__ == "__main__":
    unittest.main()
