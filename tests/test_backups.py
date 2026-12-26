"""留好幾版備份、還原到哪一版、下載斷線接著下載。

從 test_v0160 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import hashlib
import io
import os
import time
import unittest

from tests.helpers import app_cfg, make_zip, tempdir, write
from yeephub import demo, housekeep, installer, net as netmod
from yeephub.installer import InstallError, Installer

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


def files(version):
    return {"run_magic.bat": "echo run\r\n", "release.json": '{"version": "%s"}' % version,
            "magic/core.py": "print('v%s')\n" % version, "magic/only_%s.py" % version.replace(".", "_"): "x\n"}


class Resp(io.BytesIO):
    def __init__(self, data, status=200, fail_after=None):
        super().__init__(data)
        self.status, self.fail_after, self.headers = status, fail_after, {"Content-Length": str(len(data))}

    def read(self, n=-1):
        if self.fail_after is not None and self.tell() >= self.fail_after:
            raise ConnectionResetError("網路斷了")
        if self.fail_after is not None and n and n > 0:
            n = min(n, self.fail_after - self.tell()) or 1
        return super().read(n)


class BackupsTest(unittest.TestCase):
    def setUp(self):
        self.app = app_cfg("magictool")

    def _update(self, inst, d, folder, ver):
        z = make_zip(os.path.join(d, f"{ver}.zip"), files(ver))
        inst.apply(self.app, z, folder, ver, "sha-" + ver)

    def _ver(self, folder):
        return installer.installed_version(self.app, folder)

    def test_keep_two_and_go_back_two_steps(self):
        with tempdir() as d:
            folder = os.path.join(d, "MagicTool")
            for rel, text in files("1.0.0").items():
                write(os.path.join(folder, *rel.split("/")), text)
            inst = Installer(os.path.join(d, "data"), keep=2)
            for v in ("1.1.0", "1.2.0", "1.3.0"):
                self._update(inst, d, folder, v)
            backs = inst.backups("magictool")
            self.assertEqual([b["version"] for b in backs], ["1.2.0", "1.1.0"])      # 只留 2 版（1.0.0 那份丟了）
            self.assertEqual([b["steps"] for b in backs], [1, 2])
            self.assertEqual(inst.rollback(self.app, folder, steps=2), "1.1.0")
            self.assertEqual(self._ver(folder), "1.1.0")
            self.assertTrue(os.path.isfile(os.path.join(folder, "magic", "only_1_1_0.py")))
            self.assertFalse(os.path.exists(os.path.join(folder, "magic", "only_1_2_0.py")))   # 1.2 加的檔拿掉了
            self.assertFalse(os.path.exists(os.path.join(folder, "magic", "only_1_3_0.py")))
            self.assertEqual(inst.backups("magictool"), [])
            with self.assertRaises(InstallError):
                inst.rollback(self.app, folder)

    def test_keep_three_one_step_at_a_time_and_trim(self):
        with tempdir() as d:
            folder = os.path.join(d, "MagicTool")
            for rel, text in files("1.0.0").items():
                write(os.path.join(folder, *rel.split("/")), text)
            keep = [3]
            inst = Installer(os.path.join(d, "data"), keep=lambda: keep[0])
            for v in ("1.1.0", "1.2.0", "1.3.0", "1.4.0"):
                self._update(inst, d, folder, v)
            self.assertEqual([b["version"] for b in inst.backups("magictool")], ["1.3.0", "1.2.0", "1.1.0"])
            self.assertEqual(inst.rollback(self.app, folder), "1.3.0")
            self.assertEqual([b["version"] for b in inst.backups("magictool")], ["1.2.0", "1.1.0"])  # 後面的往前挪
            self.assertGreater(inst.trim("magictool", 1), 0)                     # 設定改成留 1 版
            self.assertEqual([b["version"] for b in inst.backups("magictool")], ["1.2.0"])
            self.assertEqual(inst.rollback(self.app, folder), "1.2.0")
            self.assertEqual(self._ver(folder), "1.2.0")

    def test_failed_update_keeps_old_backups(self):
        with tempdir() as d:
            folder = os.path.join(d, "MagicTool")
            for rel, text in files("1.0.0").items():
                write(os.path.join(folder, *rel.split("/")), text)
            inst = Installer(os.path.join(d, "data"), keep=2)
            self._update(inst, d, folder, "1.1.0")
            bad = files("1.2.0")
            bad["magic/core.py/inside"] = "檔名和資料夾衝突 → 寫不進去"
            z = make_zip(os.path.join(d, "bad.zip"), bad)
            with self.assertRaises(InstallError):
                inst.apply(self.app, z, folder, "1.2.0", "sha")
            self.assertEqual(self._ver(folder), "1.1.0")
            self.assertEqual([b["version"] for b in inst.backups("magictool")], ["1.0.0"])   # 失敗那次的備份沒留

    def test_other_folder_drops_old_chain(self):
        with tempdir() as d:
            a, b = os.path.join(d, "A"), os.path.join(d, "B")
            for folder in (a, b):
                for rel, text in files("1.0.0").items():
                    write(os.path.join(folder, *rel.split("/")), text)
            inst = Installer(os.path.join(d, "data"), keep=3)
            self._update(inst, d, a, "1.1.0")
            self._update(inst, d, a, "1.2.0")
            self._update(inst, d, b, "1.2.0")                                     # 換了資料夾：舊的接不上
            self.assertEqual(len(inst.backups("magictool")), 1)

    def test_hub_keep_setting_summary_and_housekeep(self):
        hub, dd = demo.make()
        try:
            self.assertEqual(hub.inst.keep_count(), installer.KEEP_DEFAULT)
            folder = os.path.join(dd, "mt")
            for rel, text in files("1.0.0").items():
                write(os.path.join(folder, *rel.split("/")), text)
            for v in ("1.1.0", "1.2.0"):
                z = make_zip(os.path.join(dd, f"{v}.zip"), files(v))
                hub.inst.apply(self.app, z, folder, v, "s")
            rows = hub.backup_summary()
            self.assertEqual((rows[0][1], rows[0][3]), (2, ["1.1.0", "1.0.0"]))
            hub.ui_set("rollback_keep", 1)                                       # 只改設定、還沒丟
            res = housekeep.sweep(hub, temp_root=os.path.join(dd, "tmp"))
            self.assertIn("rollback", res["parts"])                              # 整理空間把多的丟掉
            self.assertEqual(len(hub.inst.backups("magictool")), 1)
            hub.set_rollback_keep(9)
            self.assertEqual(hub.inst.keep_count(), installer.KEEP_MAX)
        finally:
            demo.cleanup(dd)


class DownloadRetryTest(unittest.TestCase):
    DATA = bytes(range(256)) * 4000                    # 1 MB

    def test_resume_from_where_it_stopped(self):
        seen = []

        def opener(req, timeout):
            rng = req.headers.get("Range")
            seen.append(rng)
            if len(seen) == 1:
                return Resp(self.DATA, fail_after=300000)
            start = int(rng.split("=")[1].rstrip("-"))
            return Resp(self.DATA[start:], status=206)
        n = netmod.Net(opener=opener)
        sha = hashlib.sha256(self.DATA).hexdigest()
        with tempdir() as d:
            p = os.path.join(d, "x.zip")
            with self.assertRaises(netmod.NetError) as cm:
                n.download("https://x/y.zip", p, expected_sha256=sha, expected_size=len(self.DATA))
            self.assertTrue(cm.exception.partial)
            self.assertTrue(os.path.isfile(p))                                  # 下載一半的留著
            got, _secs = n.download("https://x/y.zip", p, expected_sha256=sha, expected_size=len(self.DATA), resume=True)
            self.assertEqual(got, len(self.DATA))
            self.assertEqual(seen[1], "bytes=300000-")                          # 從斷掉的地方接著
            with open(p, "rb") as f:
                self.assertEqual(f.read(), self.DATA)

    def test_server_without_range_starts_over(self):
        calls = []

        def opener(req, timeout):
            calls.append(req.headers.get("Range"))
            return Resp(self.DATA, fail_after=100000) if len(calls) == 1 else Resp(self.DATA, status=200)
        n = netmod.Net(opener=opener)
        with tempdir() as d:
            p = os.path.join(d, "x.zip")
            with self.assertRaises(netmod.NetError):
                n.download("https://x/y.zip", p)
            got, _ = n.download("https://x/y.zip", p, resume=True, expected_sha256=hashlib.sha256(self.DATA).hexdigest())
            self.assertEqual(got, len(self.DATA))

    def test_hub_retries_once_after_waiting(self):
        hub, dd = demo.make()
        try:
            calls, slept = [], []

            def opener(req, timeout):
                calls.append(req.headers.get("Range"))
                if len(calls) == 1:
                    return Resp(self.DATA, fail_after=50000)
                return Resp(self.DATA[50000:], status=206)
            hub.net = netmod.Net(opener=opener)
            with tempdir() as d:
                p = os.path.join(d, "x.zip")
                got, _ = hub._download_retry({"url": "https://x/y.zip"}, p, sleep=slept.append)
                self.assertEqual(got, len(self.DATA))
                self.assertEqual(sum(slept), hub.RETRY_WAIT_S)                   # 等 10 秒才再試
                self.assertEqual(calls, [None, "bytes=50000-"])
                # 再斷一次就不試了，檔案刪掉、說清楚
                calls.clear()
                hub.net = netmod.Net(opener=lambda req, t: (calls.append(1), Resp(self.DATA, fail_after=1000))[1])
                with self.assertRaises(netmod.NetError) as cm:
                    hub._download_retry({"url": "https://x/y.zip"}, p, sleep=lambda s: None)
                self.assertIn("再試一次還是斷", str(cm.exception))
                self.assertEqual(len(calls), 2)
                self.assertFalse(os.path.exists(p))
                # 指紋不對、取消：不重試
                calls.clear()
                hub.net = netmod.Net(opener=lambda req, t: (calls.append(1), Resp(b"abc"))[1])
                with self.assertRaises(netmod.NetError):
                    hub._download_retry({"url": "https://x/y.zip", "sha256": "0" * 64}, p, sleep=lambda s: None)
                self.assertEqual(len(calls), 1)
        finally:
            demo.cleanup(dd)


class LostTest(unittest.TestCase):
    """還原到那一版會少掉什麼：只讀存下來的更新說明。"""

    def test_what_is_missing_after_going_back(self):
        hub, d = demo.make(owner_mode=False)
        try:
            hub.store.put_cache("magpie", "published", {"version": "0.5.0", "notes": ["五"], "history": [
                ["0.4.0", "", ["四"]], ["0.3.0", "", ["三"]], ["0.2.0", "", ["二"]], ["0.1.0", "", ["一"]]]})
            self.assertEqual(hub.lost_by_rollback("magpie", "0.3.0"), ["五", "四"])
            self.assertEqual(hub.lost_by_rollback("magpie", "0.3.0", "0.4.0"), ["四"])          # 這台電腦還沒裝 0.5.0
            self.assertEqual(hub.lost_by_rollback("magpie", "0.0.9"), ["五", "四", "三", "還有 2 版的"])
            self.assertEqual(hub.lost_by_rollback("magpie", ""), [])
            self.assertEqual(hub.lost_by_rollback("沒有這個", "0.1.0"), [])
        finally:
            demo.cleanup(d)

    def test_brief(self):
        from yeephub.hub_util import brief
        self.assertEqual(brief("都收完的時候，右邊不再是一大塊空的：看得到這七天每天用了幾次、換了幾個新版，下面列出剛換好的"), "都收完的時候，右邊不再是一大塊空的")
        self.assertEqual(brief("短的。後面不要"), "短的")
        self.assertEqual(brief("一" * 60), "一" * 30 + "…")
        self.assertEqual(brief("短的（補充）。後面不要"), "短的（補充）")
        self.assertEqual(brief(None), "")


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class ChooseVersionTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_rollback_choose_version(self):
        win, g = self.win, self.gui
        card = next(iter(win.cards.values()))
        backs = [{"version": "1.2.0", "bytes": 1000, "at": time.time(), "steps": 1},
                 {"version": "1.1.0", "bytes": 2000, "at": time.time() - 86400, "steps": 2}]
        card.v = dict(card.v, backups=backs, rollback=backs[0])
        self.hub.store.put_cache(card.app["id"], "published", {
            "version": "1.3.0", "date": "2026-12-20", "notes": ["新的圖可以放大。第二句不列"], "download": None,
            "history": [["1.2.0", "2026-12-10", ["匯出 CSV 時記得上次的資料夾"]], ["1.1.0", "2026-12-01", ["更早的"]]]})
        card.v["installed"] = "1.3.0"
        dlg = win.start_rollback(card)
        self.assertIsInstance(dlg, g.RollbackDialog)
        self.assertEqual(len(dlg.btns), 2)
        said = "\n".join(g._all_text(dlg.top))                                  # 每一版寫回去會少掉什麼（v0.73.0）
        self.assertIn("回去就沒有：新的圖可以放大", said)
        self.assertIn("還會再少掉：匯出 CSV 時記得上次的資料夾", said)
        self.assertNotIn("第二句不列", said)
        self.assertNotIn("更早的", said)
        calls = []
        self.hub.rollback = lambda aid, steps=1: calls.append(steps) or "1.1.0"
        asked = []
        self.assertTrue(dlg.pick(2, ask=lambda text: asked.append(text) or True))
        self.assertIn("2 版前 v1.1.0", asked[0])
        g._pump(self.root, 6)
        for _ in range(20):
            if calls:
                break
            time.sleep(0.05)
            g._pump(self.root, 2)
        self.assertEqual(calls, [2])


if __name__ == "__main__":
    unittest.main()
