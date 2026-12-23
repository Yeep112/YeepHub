"""自己加的軟體（yeep.json）從 GitHub Release 更新（v0.42.0；docs/rules.md 第 84 條）。

四個條件：yeep.json 寫了 repo＋version＋release、使用者同意過那個 repo、GitHub 有給 SHA-256、和清單裡的軟體同一條安裝路（留上一版）。"""
import hashlib
import json
import os
import shutil
import tempfile
import unittest

from tests.helpers import FakeNet, write, zip_bytes
from yeephub import config, localapps
from yeephub.hub import Hub
from yeephub.hub_util import HubError
from yeephub.installer import Installer
from yeephub.store import Store

REPO = "Someone/sample-tool"
ASSET = "SampleTool-windows.zip"
URL = "https://github.com/Someone/sample-tool/releases/download/v1.1.0/" + ASSET


def manifest(**extra):
    man = {"yeep": 1, "id": "sample-tool", "name": "樣品工具", "launch": ["run.bat"], "repo": REPO,
           "version": {"file": "release.json", "json": "version"},
           "release": {"windows": ASSET, "mac": "SampleTool-macos.zip"}, "keep": ["settings.json", "data"]}
    man.update(extra)
    return man


def files(version, man=None):
    return {"yeep.json": json.dumps(man or manifest(), ensure_ascii=False), "run.bat": "@echo off\n",
            "release.json": json.dumps({"version": version}), "tool.py": f"V = '{version}'\n"}


def github(version="1.1.0", digest=True, data=None, man=None):
    data = data if data is not None else zip_bytes(files(version, man), top="SampleTool")
    asset = {"name": ASSET, "browser_download_url": URL, "size": len(data)}
    if digest:
        asset["digest"] = "sha256:" + hashlib.sha256(zip_bytes(files(version, man), top="SampleTool")).hexdigest()
    rel = {"tag_name": "v" + version, "published_at": "2026-12-23T01:00:00Z", "body": "新功能", "assets": [asset]}
    return FakeNet(releases={REPO: [rel]}, files={URL: data})


class LocalUpdateTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="yeephub-test-")
        self.folder = os.path.join(self.d, "SampleTool")
        for rel, text in files("1.0.0").items():
            write(os.path.join(self.folder, rel), text)
        write(os.path.join(self.folder, "settings.json"), '{"mine": true}')
        write(os.path.join(self.folder, "data", "a.txt"), "我的資料")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def hub(self, net=None):
        cfg = config.load()
        cfg["apps"] = [a for a in cfg["apps"] if a["id"] == "magictool"]
        hub = Hub(cfg=cfg, store=Store(os.path.join(self.d, "data", "state.json")), net=net or github(),
                  inst=Installer(os.path.join(self.d, "data")), platform="windows", exists=lambda p: False,
                  offline_mode=False, proc_runner=lambda *a, **k: None)
        hub.marks = False
        hub.add_folder(self.folder)
        return hub

    # ---- yeep.json ----
    def test_manifest_fields_are_validated(self):
        ok = localapps.validate(manifest())
        self.assertEqual(ok["release"], {"windows": ASSET, "mac": "SampleTool-macos.zip"})
        self.assertEqual(ok["keep"], ["settings.json", "data"])
        for bad in ("../evil.zip", "a/b.zip", "tool.exe", "https://x/y.zip", "", 5):
            got = localapps.validate(manifest(release={"windows": bad}))
            self.assertNotIn("release", got, bad)
        self.assertNotIn("release", localapps.validate({k: v for k, v in manifest().items() if k != "repo"}))
        self.assertNotIn("release", localapps.validate({k: v for k, v in manifest().items() if k != "version"}))
        self.assertEqual(localapps.validate(manifest(keep=["../x", "/abs", "ok.txt", "C:\\\\x"]))["keep"], ["ok.txt"])

    # ---- 同意之前 ----
    def test_nothing_happens_until_the_user_allows_it(self):
        net = github()
        hub = self.hub(net)
        app = hub.app("sample-tool")
        self.assertEqual(app["published"], {"kind": "local"})
        self.assertEqual(hub.local_update_offer(app), REPO)
        v = hub.view(app)
        self.assertEqual((v["update_offer"], v["local_updates"], v["update"]), (REPO, False, False))
        hub.refresh(auto=False)
        self.assertNotIn(("releases", REPO), net.calls)                 # 沒同意：不會去查那個 repo
        with self.assertRaises(HubError):
            hub.update("sample-tool")

    def test_allow_check_update_keep_and_rollback(self):
        net = github()
        hub = self.hub(net)
        self.assertEqual(hub.allow_local_updates("sample-tool"), REPO)
        app = hub.app("sample-tool")
        self.assertEqual(app["published"]["kind"], "github_release")
        self.assertEqual(hub.local_update_offer(app), "")
        hub.refresh(auto=False)
        v = hub.view(app)
        self.assertTrue(v["update"] and v["local_updates"] and v["local"])
        self.assertEqual(v["published"]["version"], "1.1.0")
        self.assertFalse(hub.auto_update_for("sample-tool"))            # 不自動更新
        hub.ui_set("auto_update", True)
        self.assertFalse(hub.auto_update_for("sample-tool"))
        res = hub.update("sample-tool")
        self.assertEqual(res["version"], "1.1.0")
        self.assertEqual(hub.installed_version(hub.app("sample-tool")), "1.1.0")
        with open(os.path.join(self.folder, "settings.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"mine": true}')                # keep 的不動
        with open(os.path.join(self.folder, "data", "a.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "我的資料")
        self.assertTrue(hub.view(hub.app("sample-tool"))["rollback"])    # 上一版留著
        hub.rollback("sample-tool")
        self.assertEqual(hub.installed_version(hub.app("sample-tool")), "1.0.0")
        self.assertTrue(any(e.get("kind") == "local_updates" for e in hub.events()))

    def test_keep_inside_a_folder_is_kept(self):
        """v0.44.0：keep 可以寫子資料夾裡的檔。v0.42.0 只比最上層的名字，寫 config/my.json 也會被 zip 裡同名的檔蓋掉。"""
        man = manifest(keep=["config/my.json", "Data"])
        new = dict(files("1.1.0", man), **{"config/my.json": "新的預設", "config/other.json": "新", "data/a.txt": "新的預設"})
        write(os.path.join(self.folder, "yeep.json"), json.dumps(man, ensure_ascii=False))
        write(os.path.join(self.folder, "config", "my.json"), "我的設定")
        write(os.path.join(self.folder, "config", "other.json"), "舊")
        data = zip_bytes(new, top="SampleTool")
        net = github(man=man)
        asset = net.releases_[REPO][0]["assets"][0]
        asset["digest"], asset["size"], net.files[URL] = "sha256:" + hashlib.sha256(data).hexdigest(), len(data), data
        hub = self.hub(net)
        hub.allow_local_updates("sample-tool")
        hub.refresh(auto=False)
        hub.update("sample-tool")

        def read(*p):
            with open(os.path.join(self.folder, *p), encoding="utf-8") as f:
                return f.read()
        self.assertEqual(read("config", "my.json"), "我的設定")
        self.assertEqual(read("data", "a.txt"), "我的資料")                  # 大小寫不同也算
        self.assertEqual(read("config", "other.json"), "新")                 # 沒列的照常更新

    def test_no_sha256_means_no_install(self):
        hub = self.hub(github(digest=False))
        hub.allow_local_updates("sample-tool")
        hub.refresh(auto=False)
        with self.assertRaises(HubError) as e:
            hub.update("sample-tool")
        self.assertIn("SHA-256", str(e.exception))
        self.assertEqual(hub.installed_version(hub.app("sample-tool")), "1.0.0")

    def test_tampered_download_is_refused(self):
        hub = self.hub(github(data=zip_bytes(dict(files("1.1.0"), **{"tool.py": "import os  # 被換過\n"}), top="SampleTool")))
        hub.allow_local_updates("sample-tool")
        hub.refresh(auto=False)
        with self.assertRaises(Exception):
            hub.update("sample-tool")
        with open(os.path.join(self.folder, "tool.py"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "V = '1.0.0'\n")

    def test_consent_is_for_one_repo_and_can_be_withdrawn(self):
        hub = self.hub()
        hub.allow_local_updates("sample-tool")
        write(os.path.join(self.folder, "yeep.json"), json.dumps(manifest(repo="Other/place"), ensure_ascii=False))
        hub.reload_local()
        app = hub.app("sample-tool")
        self.assertEqual(app["published"], {"kind": "local"})            # repo 換了：之前的同意不算
        self.assertEqual(hub.local_update_offer(app), "Other/place")
        write(os.path.join(self.folder, "yeep.json"), json.dumps(manifest(), ensure_ascii=False))
        hub.reload_local()
        self.assertEqual(hub.app("sample-tool")["published"]["kind"], "github_release")
        hub.refresh(auto=False)
        hub.forbid_local_updates("sample-tool")
        app = hub.app("sample-tool")
        self.assertEqual(app["published"], {"kind": "local"})
        self.assertFalse(hub.view(app)["update"])

    def test_dev_folder_is_never_updated(self):
        write(os.path.join(self.folder, ".git", "HEAD"), "ref: refs/heads/main\n")
        hub = self.hub()
        hub.allow_local_updates("sample-tool")
        hub.refresh(auto=False)
        with self.assertRaises(HubError) as e:
            hub.update("sample-tool")
        self.assertIn("開發資料夾", str(e.exception))

    def test_ai_has_no_tool_to_allow_it(self):
        from yeephub.ai import tools
        names = " ".join(str(t) for t in getattr(tools, "TOOLS", []))
        self.assertNotIn("allow_local_updates", names)
        self.assertNotIn("local_update", names)


try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class LocalUpdateCardTest(unittest.TestCase):
    def setUp(self):
        from yeephub import demo, gui
        self.gui, self.demo = gui, demo
        self.hub, self.d = demo.make(owner_mode=False)
        self.folder = os.path.join(self.d, "SampleTool")
        for rel, text in files("1.0.0").items():
            write(os.path.join(self.folder, rel), text)
        self.hub.add_folder(self.folder)
        self.root = tk.Tk()
        self.root.geometry("1500x900")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        self.demo.cleanup(self.d)

    def texts(self, card):
        return [w.cget("text") for w in self.gui._descendants(card.actions) if isinstance(w, self.gui.Btn)]

    def test_card_asks_once_and_cancel_changes_nothing(self):
        from unittest import mock
        win, hub = self.win, self.hub
        card = win.cards["sample-tool"]
        self.assertIn("允許從 GitHub 更新…", self.texts(card))
        self.assertIn("允許從 GitHub 更新…", [i[0] for i in card.more_items() if i])
        with mock.patch.object(self.gui.messagebox, "askokcancel", return_value=False) as ask:
            self.assertFalse(card.on_allow_updates())
        msg = ask.call_args[0][1]
        for must in (REPO, "SHA-256", "不會自動更新", "還原", "信任"):
            self.assertIn(must, msg)
        self.assertEqual(hub.app("sample-tool")["published"], {"kind": "local"})
        ran = []
        win.run_bg = lambda c, fn, done, busy_text="": ran.append(fn)
        with mock.patch.object(self.gui.messagebox, "askokcancel", return_value=True):
            self.assertTrue(card.on_allow_updates())
        self.assertEqual(hub.app("sample-tool")["published"]["kind"], "github_release")
        self.assertEqual(len(ran), 1)                                   # 馬上查一次那個軟體
        self.gui._pump(self.root, 3)
        card = win.cards["sample-tool"]                                 # 重畫過的新卡片
        self.assertNotIn("允許從 GitHub 更新…", self.texts(card))
        self.assertIn("不要再從 GitHub 更新這個軟體", [i[0] for i in card.more_items() if i])
        self.assertNotIn("自動更新這個軟體", " ".join(str(i[1]) for i in card.more_items() if i and i[0] == "sub"))
        card.on_forbid_updates()
        self.assertEqual(hub.app("sample-tool")["published"], {"kind": "local"})


if __name__ == "__main__":
    unittest.main()
