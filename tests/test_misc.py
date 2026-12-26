import gc
import json
import os
import tempfile
import threading
import unittest
from unittest import mock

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
            s = Store(p)
            self.assertEqual((s.data, s.recovered), ({}, "lost"))

    def test_broken_file_uses_the_last_good_one(self):
        """突然斷電把 state.json 弄壞（v0.86.0）：用備份，壞掉的留著；備份不能被壞掉的蓋過去。"""
        with tempdir() as d:
            p = os.path.join(d, "state.json")
            s = Store(p)
            self.assertIsNone(s.recovered)                                    # 第一次用：不是壞掉
            s.section("ui")["pins"] = ["magictool"]
            s.save()
            self.assertFalse(os.path.exists(s.beside("bak")))                 # 還沒有上一份
            s = Store(p)
            s.section("ui")["pins"] = ["magictool", "daybook"]
            s.save()                                                            # 存之前先把原本好的那份留下來
            s.section("ui")["theme"] = "dark"
            s.save()                                                            # 一天一次，不是每次
            with open(s.beside("bak"), encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"ui": {"pins": ["magictool"]}})
            for junk in ("", "\x00" * 500, '{"ui": {"pins": ["mag', "[1, 2]"):
                with open(p, "w", encoding="utf-8") as f:
                    f.write(junk)
                for _ in range(2):                                              # AI 連線那邊也會讀一次：讀了不能讓下一個人讀不到
                    s = Store(p)
                    self.assertEqual((s.data, s.recovered), ({"ui": {"pins": ["magictool"]}}, "bak"), junk[:20])
                s.save()
                with open(s.beside("bak"), encoding="utf-8") as f:
                    self.assertEqual(json.load(f)["ui"]["pins"], ["magictool"])
                self.assertIsNone(Store(p).recovered)
                self.assertTrue(os.path.exists(s.beside("broken")))

    def test_saving_from_two_places_at_once(self):
        """畫面和背景同時存：不會存到一半、不會丟錯；背景正在改也一樣。"""
        with tempdir() as d:
            s, bad = Store(os.path.join(d, "state.json")), []

            def work(name):
                try:
                    for i in range(60):
                        s.section(name)[f"k{i}"] = "字" * 50
                        s.save()
                except Exception as e:  # noqa: BLE001
                    bad.append(repr(e))
            jobs = [threading.Thread(target=work, args=(n,), daemon=True) for n in ("a", "b", "c", "d")]
            gc.collect()                    # 別的測試留下的 Tk 圖片：在背景收垃圾時會等畫面那邊，這裡沒有畫面在跑
            gc.disable()
            try:
                for j in jobs:
                    j.start()
                for j in jobs:
                    j.join(60)
            finally:
                gc.enable()
            self.assertEqual(bad, [])
            self.assertEqual({k: len(v) for k, v in Store(s.path).data.items()}, dict.fromkeys("abcd", 60))
            self.assertEqual(sorted(os.listdir(d)), ["state.bak.json", "state.json"])          # 暫存檔都收掉了

    def test_saving_never_waits_forever(self):
        """背景拿著鎖卡住（例如正在等畫面）：畫面這邊等一下就不等了，照樣存好。沒有期限的話兩邊會永遠等下去，整個視窗當掉。"""
        with tempdir() as d:
            s = Store(os.path.join(d, "state.json"))
            s.LOCK_S = 0.05
            s._lock.acquire()
            s.section("a")["b"] = 1
            s.save()
            self.assertEqual(Store(s.path).data, {"a": {"b": 1}})

    def test_a_slow_save_does_not_put_old_things_back(self):
        with tempdir() as d:
            s = Store(os.path.join(d, "state.json"))
            s.section("a")["n"] = 1
            real = s._text

            def slow():                                                       # 第一次存排好字之後，別人又改了、先存好了
                text = real()
                s._text = real
                s.section("a")["n"] = 2
                s.save()
                return text
            s._text = slow
            s.save()
            self.assertEqual(Store(s.path).data, {"a": {"n": 2}})

    def test_someone_else_has_the_file_open(self):
        """Windows 上防毒軟體剛好在讀 → 等一下再換過去。"""
        with tempdir() as d:
            s = Store(os.path.join(d, "state.json"))
            real, n = os.replace, []

            def busy(a, b):
                n.append(1)
                if len(n) < 3:
                    raise PermissionError("[WinError 32]")
                return real(a, b)
            with mock.patch("yeephub.store.os.replace", busy), mock.patch("yeephub.store.time.sleep"):
                s.section("a")["b"] = 1
                s.save()
            self.assertEqual(Store(s.path).data, {"a": {"b": 1}})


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
