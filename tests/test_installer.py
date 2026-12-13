import os
import subprocess
import unittest
import zipfile

from yeephub import installer, signing
from yeephub.installer import InstallError, Installer
from tests.helpers import app_cfg, make_zip, public_key, signed_files, tempdir, write

SECRET = bytes(range(32))          # 測試用臨時金鑰，不是任何真的金鑰


def magictool_files(version):
    return {"run_magic.bat": "echo run\r\n", "release.json": '{"version": "%s"}' % version,
            "magic/core.py": "print('v%s')\n" % version}


class SigningTest(unittest.TestCase):
    def test_sign_and_verify(self):
        files = {k: v.encode() for k, v in magictool_files("1.0.0").items()}
        signed = signed_files(files, SECRET)
        pub = public_key(SECRET)
        signing.verify_files(signed, pub)
        # 換行不同（Windows 的 CRLF）也算一樣
        crlf = dict(signed)
        crlf["magic/core.py"] = files["magic/core.py"].replace(b"\n", b"\r\n")
        signing.verify_files(crlf, pub)
        changed = dict(signed)
        changed["magic/core.py"] = b"evil"
        with self.assertRaises(ValueError):
            signing.verify_files(changed, pub)
        extra = dict(signed)
        extra["new.py"] = b"x"
        with self.assertRaises(ValueError):
            signing.verify_files(extra, pub)
        with self.assertRaises(ValueError):
            signing.verify_files(signed, public_key(bytes(32)))

    def test_read_pubkey_text(self):
        self.assertEqual(signing.read_pubkey_text("# 公鑰\n" + "ab" * 32 + "\n"), bytes.fromhex("ab" * 32))
        self.assertIsNone(signing.read_pubkey_text("zz"))


class VerifyTest(unittest.TestCase):
    def test_signed_app_needs_trusted_key(self):
        app = app_cfg("lowtempanalysis")
        pub = public_key(SECRET)
        app["published"]["signature"]["pubkey"] = pub.hex()
        files = {"run_analysis.bat": b"x", "release.json": b'{"version": "2.52.0"}', "lta/release_key.pub": pub.hex().encode()}
        with tempdir() as d:
            z = make_zip(os.path.join(d, "a.zip"), signed_files(files, SECRET))
            self.assertEqual(installer.verify(app, z, None, "2.52.0"), "2.52.0")
            with self.assertRaises(InstallError):
                installer.verify(app, z, None, "2.53.0")             # 版本對不上
            # 已經裝好的那一份有自己的公鑰時，以它為準；zip 自己帶的公鑰不算
            folder = os.path.join(d, "inst")
            write(os.path.join(folder, "lta", "release_key.pub"), public_key(bytes(32)).hex())
            with self.assertRaises(InstallError):
                installer.verify(app, z, folder, "2.52.0")

    def test_unsigned_zip_for_signed_app_refused(self):
        app = app_cfg("lowtempanalysis")
        with tempdir() as d:
            z = make_zip(os.path.join(d, "a.zip"), {"run_analysis.bat": "x", "release.json": '{"version": "1"}'})
            with self.assertRaises(InstallError):
                installer.verify(app, z, None)

    def test_wrong_content_refused(self):
        with tempdir() as d:
            z = make_zip(os.path.join(d, "a.zip"), {"README.md": "x"})
            with self.assertRaises(InstallError):
                installer.verify(app_cfg("magictool"), z, None)

    def test_unsafe_paths_refused(self):
        with tempdir() as d:
            z = os.path.join(d, "a.zip")
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("top/../../evil.txt", "x")
                zf.writestr("top/run_magic.bat", "x")
            with self.assertRaises(InstallError):
                installer.zip_members(z)


class InstallTest(unittest.TestCase):
    def test_apply_keeps_settings_and_rollback_restores(self):
        app = app_cfg("magictool")
        with tempdir() as d:
            folder = os.path.join(d, "MagicTool")
            for rel, text in magictool_files("1.0.0").items():
                write(os.path.join(folder, *rel.split("/")), text)
            write(os.path.join(folder, "settings.toml"), "mine = 1\n")
            write(os.path.join(folder, ".installed_commit"), "old-sha")
            new = magictool_files("1.1.0")
            new["settings.toml"] = "theirs = 1\n"
            new["magic/added.py"] = "new\n"
            z = make_zip(os.path.join(d, "new.zip"), new)
            inst = Installer(os.path.join(d, "data"))
            res = inst.apply(app, z, folder, "1.1.0", "new-sha")
            self.assertEqual(installer.installed_version(app, folder), "1.1.0")
            with open(os.path.join(folder, "settings.toml"), encoding="utf-8") as f:
                self.assertEqual(f.read(), "mine = 1\n")             # 使用者的設定不蓋掉
            with open(os.path.join(folder, ".installed_commit"), encoding="utf-8") as f:
                self.assertEqual(f.read(), "new-sha")
            self.assertTrue(os.path.exists(os.path.join(folder, "magic", "added.py")))
            self.assertGreater(res["rollback_bytes"], 0)
            info = inst.rollback_info("magictool")
            self.assertEqual((info["version"], info["new_version"]), ("1.0.0", "1.1.0"))

            self.assertEqual(inst.rollback(app, folder), "1.0.0")
            self.assertEqual(installer.installed_version(app, folder), "1.0.0")
            self.assertFalse(os.path.exists(os.path.join(folder, "magic", "added.py")))
            with open(os.path.join(folder, ".installed_commit"), encoding="utf-8") as f:
                self.assertEqual(f.read(), "old-sha")
            self.assertIsNone(inst.rollback_info("magictool"))       # 還原後備份清掉
            with self.assertRaises(InstallError):
                inst.rollback(app, folder)

    def test_failure_midway_restores(self):
        app = app_cfg("magictool")
        with tempdir() as d:
            folder = os.path.join(d, "MagicTool")
            for rel, text in magictool_files("1.0.0").items():
                write(os.path.join(folder, *rel.split("/")), text)
            new = magictool_files("1.1.0")
            new["zzz/blocked"] = "x"
            write(os.path.join(folder, "zzz"), "a file where a folder must go")   # 讓寫檔中途失敗
            z = make_zip(os.path.join(d, "new.zip"), new)
            inst = Installer(os.path.join(d, "data"))
            with self.assertRaises(InstallError):
                inst.apply(app, z, folder, "1.1.0", "sha")
            self.assertEqual(installer.installed_version(app, folder), "1.0.0")
            with open(os.path.join(folder, "magic", "core.py"), encoding="utf-8") as f:
                self.assertIn("1.0.0", f.read())

    def test_dev_folder_refused(self):
        app = app_cfg("magictool")
        with tempdir() as d:
            folder = os.path.join(d, "MagicTool")
            os.makedirs(os.path.join(folder, ".git"))
            z = make_zip(os.path.join(d, "new.zip"), magictool_files("1.1.0"))
            with self.assertRaises(InstallError):
                Installer(os.path.join(d, "data")).apply(app, z, folder)

    def test_disk_free_and_size(self):
        with tempdir() as d:
            write(os.path.join(d, "a.txt"), "x" * 100)
            self.assertEqual(installer.folder_size(d), 100)
            self.assertGreater(installer.disk_free(d), 0)


if __name__ == "__main__":
    unittest.main()
