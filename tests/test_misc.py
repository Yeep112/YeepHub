import os
import tempfile
import unittest

from yeephub import estimate, net, owner, procs
from yeephub.store import Store
from tests.helpers import app_cfg, tempdir


class EstimateTest(unittest.TestCase):
    def test_update_range_without_history(self):
        lo, hi, basis = estimate.update_range(5_000_000, 10_000_000, [], [])
        self.assertLess(lo, hi)
        self.assertIn("一般網速", basis)

    def test_update_range_with_history(self):
        lo, hi, basis = estimate.update_range(5_000_000, None, [1e6, 2e6], [3.0, 5.0])
        self.assertAlmostEqual(lo, 2.5 + 3.0)
        self.assertIn("前 2 次", basis)

    def test_unknown_size(self):
        self.assertEqual(estimate.update_range(None, None, [], [])[:2], (None, None))
        self.assertEqual(estimate.fmt_range(None, None), "無法估計")

    def test_receive_range(self):
        self.assertEqual(estimate.receive_range([], 300)[0], 300)
        self.assertEqual(estimate.receive_range([100, 200], 300)[:2], (100, 240))

    def test_formats(self):
        self.assertEqual(estimate.fmt_bytes(2048), "2 KB")
        self.assertEqual(estimate.fmt_bytes(3 * 1024 * 1024), "3.0 MB")


class StoreTest(unittest.TestCase):
    def test_roundtrip_and_timings(self):
        with tempdir() as d:
            s = Store(os.path.join(d, "x", "state.json"))
            s.put_cache("a", "published", {"version": "1"}, now=123)
            for i in range(12):
                s.add_timing("a", "install_s", i)
            s.save()
            s2 = Store(s.path)
            self.assertEqual(s2.get_cache("a", "published"), ({"version": "1"}, 123))
            self.assertEqual(len(s2.timings("a", "install_s")), 8)
            self.assertEqual(s2.get_cache("b", "published"), (None, None))
            self.assertFalse(os.path.exists(s.path + ".tmp"))

    def test_broken_file_is_ignored(self):
        with tempdir() as d:
            p = os.path.join(d, "state.json")
            with open(p, "w", encoding="utf-8") as f:
                f.write("{broken")
            self.assertEqual(Store(p).data, {})


class ProcsTest(unittest.TestCase):
    def test_running_in(self):
        folder = os.path.abspath(os.path.join("x", "MagicTool"))
        plist = [(10, "python " + os.path.join(folder, "magic", "app.py")),
                 (11, "python " + os.path.abspath(os.path.join("x", "MagicTool2", "a.py"))),
                 (12, "notepad")]
        self.assertEqual(procs.running_in(folder, plist, me=1), [10])
        self.assertEqual(procs.running_in(folder, plist, me=10), [])
        self.assertEqual(procs.running_in(None, plist), [])

    def test_unknown_when_listing_fails(self):
        def boom(*a, **k):
            raise OSError("no ps")
        self.assertIsNone(procs.list_processes(boom))
        self.assertIsNone(procs.is_running("x", boom))

    def test_launch_picks_first_existing(self):
        with tempdir() as d:
            open(os.path.join(d, "b.command"), "w").close()
            seen = []
            self.assertEqual(procs.launch(d, ["a.bat", "b.command"], opener=lambda p, f: seen.append(p))[0], "b.command")
            self.assertEqual(procs.launch(d, ["zzz.bat"], opener=lambda p, f: None), (None, None))


class OwnerTest(unittest.TestCase):
    def test_detect_needs_clone_bat_and_key(self):
        app = app_cfg("lowtempanalysis")
        self.assertIsNone(owner.detect(app, lambda p: False))
        everything = owner.detect(app, lambda p: True)
        self.assertTrue(everything and everything["key"])
        no_key = owner.detect(app, lambda p: "release_signing_key" not in p)
        self.assertIsNone(no_key)

    def test_tallomi_program_folder_is_not_a_git_clone(self):
        """2026-12-14：D:\\pennyworth 是程式資料夾（收更新套用更新包），沒有 .git；以前因此卡片上沒有收更新按鈕。"""
        app = app_cfg("tallomi")
        self.assertFalse(owner.needs_git(app))
        no_git = owner.detect(app, lambda p: not p.endswith(".git"))
        self.assertTrue(no_git and no_git["key"])
        self.assertTrue(no_git["receive"].endswith("receive_update.bat"))
        self.assertIsNone(owner.detect(app, lambda p: "owner_profile" not in p and not p.endswith(".git")))   # 金鑰不在：不是擁有者
        self.assertTrue(owner.needs_git(app_cfg("magictool")))                     # 其他軟體照舊要 git 副本
        self.assertIsNone(owner.detect(app_cfg("magictool"), lambda p: not p.endswith(".git")))

    def test_can_receive(self):
        self.assertFalse(owner.can_receive(None)[0])
        self.assertFalse(owner.can_receive({"ci_state": "failure"})[0])
        self.assertFalse(owner.can_receive({"ci_state": "success", "same_as_main": True})[0])
        self.assertTrue(owner.can_receive({"ci_state": "success"})[0])
        self.assertTrue(owner.can_receive({"ci_state": "no_cloud"})[0])


class NetTest(unittest.TestCase):
    def test_no_network_in_tests(self):
        with self.assertRaises(net.NetError) as cm:
            net.Net().get("https://example.com/")
        self.assertTrue(cm.exception.offline or "測試" in str(cm.exception))

    def test_download_checks_sha_and_size(self):
        import hashlib
        import io

        class Resp(io.BytesIO):
            headers = {"Content-Length": "5"}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.close()

            def getheader(self, k, d=None):
                return self.headers.get(k, d)

        n = net.Net(opener=lambda req, timeout: Resp(b"hello"))
        with tempdir() as d:
            p = os.path.join(d, "f")
            got, secs = n.download("https://x/f", p, expected_sha256=hashlib.sha256(b"hello").hexdigest(),
                                   expected_size=5)
            self.assertEqual(got, 5)
            with self.assertRaises(net.NetError):
                n.download("https://x/f", p, expected_sha256="0" * 64)
            self.assertFalse(os.path.exists(p))                  # 不對的檔案不留下


if __name__ == "__main__":
    unittest.main()


class FsutilTest(unittest.TestCase):
    def test_rmtree_removes_read_only_files(self):
        """Windows 上 git 的檔案是唯讀的；刪資料夾一定要連唯讀檔一起刪掉（雲端 Windows 曾經留下暫存資料夾）。"""
        import stat
        from yeephub import fsutil
        d = tempfile.mkdtemp(prefix="yeephub-test-")
        p = os.path.join(d, "sub", "ro.txt")
        os.makedirs(os.path.dirname(p))
        with open(p, "w") as f:
            f.write("x")
        os.chmod(p, stat.S_IREAD)
        self.assertTrue(fsutil.rmtree(d))
        self.assertFalse(os.path.exists(d))
        self.assertTrue(fsutil.rmtree(d))  # 已經不在也沒關係
