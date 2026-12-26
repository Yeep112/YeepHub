"""擁有者的畫面只有擁有者的電腦才有（v0.64.0，使用者 2026-12-26「分享出去的軟體都是使用者介面」）。金鑰是測試當場做的。"""
import inspect
import os
import shutil
import tempfile
import unittest
from unittest import mock

from yeephub import config, owner, signing
from yeephub.ai import tools as TL
from yeephub.hub import Hub
from yeephub.installer import Installer
from yeephub.store import Store


class OwnerOnlyTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.key = os.path.join(self.d, "release_signing_key.txt")
        self.secret = bytes(range(32))
        cfg = config.load()
        self.app = next(a for a in cfg["apps"] if a["id"] == "lowtempanalysis")
        self.app["owner"]["signing_key"] = self.key
        self.app["published"]["signature"]["pubkey"] = signing.public_key(self.secret).hex()
        self.cfg = cfg

    def write(self, secret):
        with open(self.key, "w", encoding="utf-8") as f:
            f.write("# 測試用\n" + secret.hex() + "\n")

    def hub(self):
        """每個軟體的開發資料夾、收更新.bat 都在；私鑰照真的檔案。"""
        def exists(p):
            return os.path.exists(p) if p == self.key else "owner_profile" not in p
        hub = Hub(cfg=self.cfg, store=Store(os.path.join(self.d, "s", "state.json")), net=mock.Mock(), inst=Installer(os.path.join(self.d, "data")),
                  exists=exists, offline_mode=True, proc_runner=lambda *a, **k: None, status_dir=self.d)
        hub.marks = False
        return hub

    def test_a_copy_of_the_repos_is_an_ordinary_user(self):
        for name, secret in (("沒有金鑰", None), ("同名的假金鑰", b"x" * 32)):
            with self.subTest(name):
                if secret:
                    self.write(secret)
                hub = self.hub()
                self.assertFalse(hub.owner_mode or hub.show_owner or hub.ai_owner)
                self.assertTrue(hub.owner_unproven)
                hub.store.put_cache("magictool", "pending", {"version": "9.9.9", "ci_state": "success"})
                v = hub.view(hub.app("magictool"))
                self.assertIsNone(v["owner"])
                self.assertIsNone(v["pending"])
                self.assertTrue(any("照一般使用者" in r["text"] for r in hub.health_ok()))
                names = {t["name"] for t in TL.specs("write", hub.ai_owner)}
                self.assertFalse(names & {"receive_update", "open_app"})
                self.assertNotIn("擁有者模式", str(TL.t_get_state(TL.OfflineCtx(hub), {})))

    def test_the_real_key_is_the_owner(self):
        self.write(self.secret)
        hub = self.hub()
        self.assertTrue(hub.owner_mode and hub.ai_owner and hub.owners["magictool"])
        self.assertFalse(hub.owner_unproven)

    def test_no_switch_can_turn_it_on(self):
        """沒有設定、環境變數可以跳過；程式自己建 Hub 時也不會帶 owner_check。"""
        src = inspect.getsource(owner.this_is_owner) + inspect.getsource(owner.key_verified) + inspect.getsource(Hub.__init__)
        self.assertNotIn("environ", src)
        self.assertNotIn("ui_get(\"owner", src)
        root = os.path.dirname(owner.__file__)
        used = []
        for base, _d, files in os.walk(root):
            for f in files:
                if f.endswith(".py"):
                    with open(os.path.join(base, f), encoding="utf-8") as fh:
                        used += [f] * ("owner_check" in fh.read())
        self.assertEqual(sorted(used), ["demo.py", "hub.py"])
        hub = self.hub()
        for key in ("owner", "owner_mode", "show_owner", "owner_check"):
            hub.ui_set(key, True)
        self.assertFalse(self.hub().owner_mode)


if __name__ == "__main__":
    unittest.main()
