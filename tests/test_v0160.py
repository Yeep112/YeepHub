"""v0.16.0：留好幾版備份可以選要還原到哪一版、下載斷線自動再試一次並接著下載、更新前看跳過的每一版改了什麼、
收更新用最近 5 次估時間（大約還要多久）、排時間提醒收更新、打開速度進體檢、Ctrl+K 找更新說明和動態、
一鍵打開一組軟體、動態匯出、網站顯示待收（tests/site.test.js）。"""
import hashlib
import io
import os
import time
import unittest

from tests.helpers import app_cfg, make_zip, tempdir, write
from yeephub import demo, estimate, housekeep, installer, sources
from yeephub import net as netmod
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


class NotesAndEstimateTest(unittest.TestCase):
    def test_notes_between(self):
        pub = {"version": "1.3.0", "date": "d3", "notes": ["c"],
               "history": [["1.2.0", "d2", ["b1", "b2"]], ["1.1.0", "d1", ["a"]], ["1.0.0", "d0", ["old"]]]}
        self.assertEqual([v for v, _d, _n in sources.notes_between(pub, "1.0.0")], ["1.3.0", "1.2.0", "1.1.0"])
        self.assertEqual([v for v, _d, _n in sources.notes_between(pub, "1.2.0")], ["1.3.0"])
        self.assertEqual([v for v, _d, _n in sources.notes_between(pub, None)], ["1.3.0"])
        self.assertEqual(sources.notes_between({"version": "1"}, "0.9")[0], ("1", "", []))

    def test_receive_estimate_uses_recent_five(self):
        hist = [1000, 1000, 1000, 60, 70, 80, 90, 100]
        lo, hi, basis = estimate.receive_range(hist, None)
        self.assertEqual((lo, round(hi)), (60, 120))
        self.assertIn("最近 5 次", basis)
        self.assertEqual(estimate.expected(hist), 80)
        self.assertEqual(estimate.expected([], 300), 300)
        self.assertEqual(estimate.expected([10, 20]), 15)
        self.assertEqual(estimate.remaining_text(600, 360), "大約還要 4 分鐘")
        self.assertEqual(estimate.remaining_text(600, 590), "快好了")
        self.assertEqual(estimate.remaining_text(600, 800), "比平常久一點")
        self.assertEqual(estimate.remaining_text(None, 10), "")


class HubV0160Test(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)

    def tearDown(self):
        demo.cleanup(self.d)

    def test_app_sets(self):
        hub = self.hub
        self.assertEqual(hub.app_sets(), [])
        hub.add_to_set("量測", "lowtempanalysis")
        hub.add_to_set("量測", "inspectr")
        hub.add_to_set("量測", "inspectr")                                    # 不會重複
        self.assertEqual(hub.app_sets(), [{"name": "量測", "apps": ["lowtempanalysis", "inspectr"]}])
        self.assertEqual(hub.sets_of("inspectr"), ["量測"])
        with self.assertRaises(KeyError):
            hub.add_to_set("量測", "nope")
        hub.remove_from_set("量測", "inspectr")
        hub.remove_from_set("量測", "lowtempanalysis")                        # 空了：整個組合不見
        self.assertEqual(hub.app_sets(), [])

    def test_report_text(self):
        hub = self.hub
        hub.log_event("open", "magictool", "打開 Magic Tool")
        hub.write_error("ValueError: 測試")
        text = hub.report_text()
        for part in ("== 各軟體", "== 體檢", "== 動態", "打開 Magic Tool", "Magic Tool："):
            self.assertIn(part, text)
        self.assertNotIn("token", text.lower())

    def test_startup_stats_and_health(self):
        hub = self.hub
        self.assertIsNone(hub.startup_stats())
        for s_ in (0.8, 0.9, 1.0):
            hub.note_startup(s_)
        hub.note_startup(30, background=True)                                  # 開機那次不算進一般的
        self.assertEqual(hub.startup_stats(), (1.0, 0.9, 3))
        self.assertTrue(any(x["name"] == "打開速度" and x["all"] for x in hub.health_ok()))
        self.assertFalse([i for i in hub.health() if i["fix"] == "housekeep"])
        hub.note_startup(5.0)
        slow = [i for i in hub.health() if i["fix"] == "housekeep"]
        self.assertEqual(len(slow), 1)
        self.assertIn("5.0 秒", slow[0]["text"])


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class GuiV0160Test(unittest.TestCase):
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

    def test_next_time(self):
        nt = self.gui.next_time
        t = time.mktime((2026, 12, 14, 22, 0, 0, 0, 0, -1))
        self.assertEqual(time.localtime(nt("23:00", t))[2:4], (14, 23))
        self.assertEqual(time.localtime(nt("21:00", t))[2:4], (15, 21))       # 過了：明天

    def test_receive_reminder_only_reminds(self):
        win = self.win
        self.assertIsNone(win.ask_receive_remind(answer="亂打"))
        at = win.ask_receive_remind(answer="23:00")
        self.assertEqual(win.receive_remind_at(), at)
        self.assertIsNotNone(win._remind_job)
        win.hub.ui_set("receive_remind_at", time.time() - 3600)               # 錯過了（那時沒開）：12 小時內還會提醒
        self.assertEqual(win.schedule_receive_remind(), 0)
        win.hub.ui_set("receive_remind_at", time.time() - 13 * 3600)          # 太久：算了
        self.assertIsNone(win.schedule_receive_remind())
        self.assertIsNone(win.receive_remind_at())
        receives = []
        win.start_batch = lambda *a, **k: receives.append(a)
        self.assertTrue(win.receive_remind())
        self.assertEqual(receives, [])                                         # 只提醒，不會自己收
        self.assertIn("等你收", win.notice_state["text"])
        self.assertEqual([b[0] for b in win.notice_state["buttons"]], ["開始收…", "晚 1 小時", "不用"])
        win.notice_state["buttons"][1][1]()                                    # 晚 1 小時
        self.assertAlmostEqual(win.receive_remind_at(), time.time() + 3600, delta=5)
        win.set_receive_remind(None)
        self.assertIsNone(win.receive_remind_at())

    def test_receive_dialog_has_schedule(self):
        win, g = self.win, self.gui
        dlg = win.open_receive_batch()
        labels = [b.cget("text") for b in dlg.foot.items if isinstance(b, g.Btn)]
        self.assertIn("排時間提醒…", labels)
        self.assertIsNotNone(dlg.schedule(answer="7:30"))
        self.assertIsNone(win.receive_dlg)
        dlg = win.open_receive_batch()
        labels = [b.cget("text") for b in dlg.foot.items if isinstance(b, g.Btn)]
        self.assertIn("取消 07:30 的提醒", labels)
        dlg.close()

    def test_receive_left(self):
        card = next(c for c in self.win.receive_cards())
        self.assertEqual(card.receive_left(), "")
        for s_ in (600, 600, 600):
            self.hub.store.add_timing(card.app["id"], "receive_s", s_)
        card.recv_t0 = time.time() - 360
        self.assertEqual(card.receive_left(), "大約還要 4 分鐘")
        card.recv_t0 = None

    def test_open_app_set_one_by_one(self):
        win = self.win
        ids = [aid for aid, c in win.cards.items() if c.open_btn is not None and not c.open_btn.instate(["disabled"])][:2]
        self.assertEqual(len(ids), 2)
        win.ask_add_to_set(ids[0], answer="量測")
        win.ask_add_to_set(ids[1], answer="量測")
        self.assertIn("量測", win.set_btns)
        later, opened = [], []
        win.open_app = lambda card: opened.append(card.app["id"])
        got = win.open_app_set("量測", later=lambda ms, fn: later.append((ms, fn)))
        self.assertEqual(got, ids)
        self.assertEqual([ms for ms, _f in later], [0, win.SET_GAP_MS])          # 一個一個，不同時搶
        for _ms, fn in later:
            fn()
        self.assertEqual(opened, ids)
        self.assertTrue(any(it["text"] == "打開組合：量測" for it in win.palette_items()))
        items = [it[0] for it in win.cards[ids[0]].more_items() if it]
        self.assertIn("從組合「量測」拿掉", items)

    def test_palette_finds_notes_and_activity(self):
        win = self.win
        self.hub.log_event("receive", "magictool", "收更新 v9.9.9：已發佈（測試用的字）")
        pal = self.gui.Palette(win)
        try:
            hits = pal.matches("測試用的字")
            self.assertTrue(any(h.get("hint") == "動態" for h in hits))
            notes = [it for it in win.palette_deep_items() if it["hint"] == "更新說明"]
            self.assertTrue(notes)
            word = notes[0]["text"].split("：", 1)[1][:4]
            self.assertTrue(any(h["hint"] == "更新說明" for h in pal.matches(word)))
            self.assertEqual(pal.matches("x"), [h for h in pal.matches("x") if h.get("hint") not in ("動態", "更新說明")])
        finally:
            pal.close()

    def test_rollback_choose_version(self):
        win, g = self.win, self.gui
        card = next(iter(win.cards.values()))
        backs = [{"version": "1.2.0", "bytes": 1000, "at": time.time(), "steps": 1},
                 {"version": "1.1.0", "bytes": 2000, "at": time.time() - 86400, "steps": 2}]
        card.v = dict(card.v, backups=backs, rollback=backs[0])
        dlg = win.start_rollback(card)
        self.assertIsInstance(dlg, g.RollbackDialog)
        self.assertEqual(len(dlg.btns), 2)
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

    def test_settings_keep_versions_and_export(self):
        win, g = self.win, self.gui
        dlg = win.open_settings()
        self.assertIn("還沒有備份", dlg.backup_lbl.cget("text"))
        win.set_rollback_keep(3)
        self.assertEqual(self.hub.ui_get("rollback_keep"), 3)
        dlg.close()
        act = win.open_activity()
        with tempdir() as d:
            p = act.export(path=os.path.join(d, "紀錄.txt"))
            with open(p, encoding="utf-8") as f:
                self.assertIn("== 各軟體", f.read())
        self.assertIn("== 體檢", act.copy())
        act.close()


if __name__ == "__main__":
    unittest.main()
