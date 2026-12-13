"""舊捷徑提醒：直接讀 .lnk 的工作列身分、找出舊的捷徑、提醒的文字、重建。"""
import os
import shutil
import struct
import sys
import tempfile
import unittest

from tests.helpers import ROOT  # noqa: F401
from yeephub import APP_ID, shortcuts


def fake_lnk(app_id=None, args="--x", other_fmtid=False):
    """做一個最小的 .lnk：表頭＋參數字串＋（可以有）PropertyStoreDataBlock。"""
    header = bytearray(0x4C)
    struct.pack_into("<I", header, 0, 0x4C)
    struct.pack_into("<I", header, 0x14, 0x80 | 0x20)          # IsUnicode | HasArguments
    data = bytes(header) + struct.pack("<H", len(args)) + args.encode("utf-16-le")
    if app_id is not None:
        text = (app_id + "\x00").encode("utf-16-le")
        text += b"\0" * (-len(text) % 4)
        value = struct.pack("<IIBHH", 0, shortcuts.PID, 0, shortcuts.VT_LPWSTR, 0) + \
            struct.pack("<I", len(app_id) + 1) + text
        value = struct.pack("<I", len(value)) + value[4:]
        fmtid = bytes(16) if other_fmtid else shortcuts.FMTID
        storage = b"1SPS" + fmtid + value + struct.pack("<I", 0)
        storage = struct.pack("<I", len(storage) + 4) + storage
        block_body = storage + struct.pack("<I", 0)
        data += struct.pack("<II", len(block_body) + 8, shortcuts.PROPERTY_STORE_BLOCK) + block_body
    return data + struct.pack("<I", 0)


class ReadTest(unittest.TestCase):
    def test_reads_app_id(self):
        self.assertEqual(shortcuts.app_id_of(fake_lnk(APP_ID)), APP_ID)
        self.assertEqual(shortcuts.app_id_of(fake_lnk("Other.App", args="中文 參數")), "Other.App")

    def test_missing_or_broken(self):
        self.assertEqual(shortcuts.app_id_of(fake_lnk(None)), "")
        self.assertEqual(shortcuts.app_id_of(fake_lnk(APP_ID, other_fmtid=True)), "")
        self.assertEqual(shortcuts.app_id_of(b""), "")
        self.assertEqual(shortcuts.app_id_of(b"not a shortcut at all" * 10), "")
        good = fake_lnk(APP_ID)
        for cut in (10, 0x4C, len(good) - 30, len(good) - 9):
            shortcuts.app_id_of(good[:cut])          # 截斷的檔案不能出錯
        self.assertEqual(shortcuts.read_app_id(os.path.join(tempfile.gettempdir(), "yeephub-nope.lnk")), "")

    @unittest.skipUnless(sys.platform.startswith("win"), "只有 Windows 有捷徑")
    def test_real_shortcut(self):
        from tools import shortcut
        d = tempfile.mkdtemp(prefix="yeephub-lnk-")
        try:
            lnk = shortcut.make(d)
            self.assertEqual(shortcuts.read_app_id(lnk), APP_ID)
            # 舊版（v0.2.0）的捷徑：不設身分
            old = os.path.join(d, "old")
            calls = []

            def no_id(cmd, **kw):
                if "-File" in cmd:
                    calls.append(cmd)
                    return shortcut.subprocess.CompletedProcess(cmd, 0, b"")
                return shortcut.subprocess.run(cmd, **kw)
            lnk2 = shortcut.make(old, run=no_id)
            self.assertEqual(len(calls), 1)
            self.assertEqual(shortcuts.read_app_id(lnk2), "")
        finally:
            shutil.rmtree(d, ignore_errors=True)


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="yeephub-home-")
        self.env = {"USERPROFILE": self.home, "APPDATA": os.path.join(self.home, "AppData", "Roaming")}

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def put(self, kind, app_id):
        folder = dict(shortcuts.places(self.env))[kind]
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, shortcuts.NAME), "wb") as f:
            f.write(fake_lnk(app_id))

    def test_places(self):
        kinds = [k for k, _ in shortcuts.places(dict(self.env, OneDrive=os.path.join(self.home, "OneDrive")))]
        self.assertEqual(kinds, ["desktop", "desktop", "start", "pinned"])

    def test_nothing_to_say(self):
        self.assertIsNone(shortcuts.message(shortcuts.check(self.env)))       # 沒有捷徑
        self.put("desktop", APP_ID)
        self.put("pinned", APP_ID)
        r = shortcuts.check(self.env)
        self.assertEqual((r["found"], r["pinned"], r["old"]), (2, True, []))
        self.assertIsNone(shortcuts.message(r))

    def test_old_desktop_and_pin(self):
        self.put("desktop", None)
        self.put("start", APP_ID)
        self.put("pinned", None)
        r = shortcuts.check(self.env)
        self.assertEqual([k for k, _ in r["old"]], ["desktop", "pinned"])
        text, can = shortcuts.message(r)
        self.assertTrue(can)
        self.assertIn("重建捷徑", text)
        self.assertIn("重新釘選", text)

    def test_only_pin_is_old(self):
        self.put("desktop", APP_ID)
        self.put("pinned", "Something.Else")
        text, can = shortcuts.message(shortcuts.check(self.env))
        self.assertFalse(can)
        self.assertIn("取消釘選", text)

    def test_rebuild_skips_pinned(self):
        self.put("desktop", None)
        self.put("pinned", None)
        made = []

        def make(folder, warn=print):
            made.append(folder)
            with open(os.path.join(folder, shortcuts.NAME), "wb") as f:
                f.write(fake_lnk(APP_ID))
        errors = shortcuts.rebuild(shortcuts.check(self.env), make=make)
        self.assertEqual(errors, [])
        self.assertEqual(made, [dict(shortcuts.places(self.env))["desktop"]])
        after = shortcuts.check(self.env)
        self.assertEqual([k for k, _ in after["old"]], ["pinned"])
        self.assertIn("最後一步", shortcuts.after_rebuild(after))

    def test_after_rebuild_texts(self):
        self.assertIn("釘選到工作列", shortcuts.after_rebuild({"old": [], "pinned": False}))
        self.assertIn("自己一格", shortcuts.after_rebuild({"old": [], "pinned": True}))
        self.assertIn("安裝捷徑", shortcuts.after_rebuild({"old": [("desktop", "x")], "pinned": False}))

    def test_rebuild_reports_failures(self):
        def boom(folder, warn=print):
            raise OSError("no powershell")

        def warns(folder, warn=print):
            warn("沒設好工作列身分")
        old = {"old": [("desktop", os.path.join(self.home, "a", shortcuts.NAME))]}
        self.assertEqual(len(shortcuts.rebuild(old, make=boom)), 1)
        self.assertEqual(shortcuts.rebuild(old, make=warns), ["沒設好工作列身分"])

    def test_real_make_is_importable(self):
        from tools.shortcut import make  # rebuild() 在 Yeep Hub 裡會用到它
        self.assertTrue(callable(make))


if __name__ == "__main__":
    unittest.main()
