import json
import unittest

from yeephub import net, sources
from yeephub.net import NetError
from tests.helpers import FakeNet, app_cfg

SHA_MAIN = "a" * 40
SHA_PEND = "b" * 40


def rel(version, notes=("改了一點",), history=()):
    return json.dumps({"version": version, "date": "2026-12-01", "notes": list(notes),
                       "history": list(history)}).encode("utf-8")


class RefsAndRunsTest(unittest.TestCase):
    def test_parse_refs(self):
        data = (b"001e# service=git-upload-pack\n0000"
                b"00ab" + SHA_MAIN.encode() + b" HEAD\x00multi_ack\n"
                b"003f" + SHA_MAIN.encode() + b" refs/heads/main\n"
                b"0042" + SHA_PEND.encode() + b" refs/heads/pending\n0000")
        self.assertEqual(net.parse_refs(data), {"main": SHA_MAIN, "pending": SHA_PEND})

    def test_summarize_runs(self):
        self.assertEqual(net.summarize_runs([])[0], "none")
        ok = {"name": "win", "status": "completed", "conclusion": "success",
              "started_at": "2026-12-01T00:00:00Z", "completed_at": "2026-12-01T00:05:00Z"}
        state, text, secs = net.summarize_runs([ok])
        self.assertEqual((state, secs), ("success", 300))
        self.assertEqual(net.summarize_runs([ok, {"name": "mac", "status": "in_progress"}])[0], "running")
        self.assertEqual(net.summarize_runs([ok, {"name": "mac", "status": "completed",
                                                  "conclusion": "failure"}])[0], "failure")


class PublishedTest(unittest.TestCase):
    def test_main_release_json(self):
        app = app_cfg("magictool")
        fake = FakeNet(refs={"Yeep112/MagicTool": {"main": SHA_MAIN}},
                       raw={("Yeep112/MagicTool", SHA_MAIN, "release.json"):
                            rel("0.63.0", ["- 新功能"], [{"version": "0.62.0", "date": "2026-11-30", "notes": ["舊"]}])},
                       tree={("Yeep112/MagicTool", SHA_MAIN): 10_000_000})
        sizes = {}
        p = sources.published(app, fake, "windows", sizes)
        self.assertEqual(p["version"], "0.63.0")
        self.assertEqual(p["notes"], ["新功能"])
        self.assertEqual(p["history"][0][0], "0.62.0")
        self.assertIn(SHA_MAIN, p["download"]["url"])          # 下載固定在讀到的那個 commit
        self.assertEqual(p["download"]["sha"], SHA_MAIN)
        self.assertEqual(p["unpacked_size"], 10_000_000)
        self.assertEqual(sizes[SHA_MAIN], 10_000_000)
        # 第二次：大小從快取拿，不再問 GitHub API
        fake.calls.clear()
        sources.published(app, fake, "windows", sizes)
        self.assertNotIn(("tree", "Yeep112/MagicTool", SHA_MAIN), fake.calls)

    def test_no_main_yet(self):
        with self.assertRaises(NetError):
            sources.published(app_cfg("yeephub"), FakeNet(refs={"Yeep112/YeepHub": {"pending": SHA_PEND}}))

    def test_github_release_picks_platform_asset(self):
        app = app_cfg("inspectr")
        rels = [{"tag_name": "v1.5.4", "published_at": "2026-12-01T00:00:00Z", "body": "- 修好\n- 加速",
                 "assets": [{"name": "Inspectr-windows.zip", "size": 1000, "browser_download_url": "https://x/w.zip",
                             "digest": "sha256:" + "c" * 64},
                            {"name": "Inspectr-macos.zip", "size": 2000, "browser_download_url": "https://x/m.zip"}]},
                {"tag_name": "v1.5.3", "published_at": "2026-11-01T00:00:00Z", "body": "舊的", "assets": []},
                {"tag_name": "v2.0.0-beta", "prerelease": True, "assets": []}]
        fake = FakeNet(releases={"Yeep112/inspectr-launcher": rels})
        p = sources.published(app, fake, "windows")
        self.assertEqual(p["version"], "1.5.4")
        self.assertEqual(p["download"]["url"], "https://x/w.zip")
        self.assertEqual(p["download"]["sha256"], "c" * 64)
        self.assertEqual(p["history"][0][0], "1.5.3")
        self.assertEqual(sources.published(app, fake, "mac")["download"]["url"], "https://x/m.zip")
        self.assertEqual(sources.published(app, fake, "linux")["download"]["kind"], "none")

    def test_tallomi_is_website_only(self):
        app = app_cfg("tallomi")
        man = json.dumps({"version": "1.81.23", "released": "2026-12-13", "notes": ["修正"], "size": 3000}).encode()
        p = sources.published(app, FakeNet(raw={("Yeep112/tallomi", "main", "manifest.json"): man}))
        self.assertEqual(p["version"], "1.81.23")
        self.assertEqual(p["download"]["kind"], "website")


class PendingTest(unittest.TestCase):
    def test_branch_pending_with_ci(self):
        app = app_cfg("magictool")
        runs = [{"name": "windows", "status": "completed", "conclusion": "failure"}]
        fake = FakeNet(refs={"Yeep112/MagicTool": {"main": SHA_MAIN, "pending": SHA_PEND}},
                       raw={("Yeep112/MagicTool", SHA_PEND, "release.json"): rel("0.64.0")},
                       runs={("Yeep112/MagicTool", SHA_PEND): runs})
        p = sources.pending(app, fake)
        self.assertEqual((p["version"], p["ci_state"], p["same_as_main"]), ("0.64.0", "failure", False))

    def test_waiting_version_says_what_is_new_for_the_user_not_the_worklog(self):
        """待收的那一句（v0.67.0）：用寫給使用者看的更新說明；沒有才用 worklog（開發紀錄）。不多連一次網路。"""
        app, repo = app_cfg("magictool"), "Yeep112/MagicTool"
        log = "## v0.64.0（2026-12-26）— 重構 receivemark｜狀態：已推\n\n- 改 `tools/receive.py`\n".encode("utf-8")
        for notes, want in ((["- 按鈕變大了", "# 標題不算", "修好閃退"], ["按鈕變大了", "修好閃退"]), ([], []), ("不是清單", []), (None, [])):
            body = {"version": "0.64.0"}
            if notes is not None:
                body["notes"] = notes
            fake = FakeNet(refs={repo: {"main": SHA_MAIN, "pending": SHA_PEND}}, runs={(repo, SHA_PEND): []},
                           raw={(repo, SHA_PEND, "release.json"): json.dumps(body).encode(), (repo, SHA_PEND, sources.WORKLOG): log})
            p = sources.pending(app, fake)
            self.assertEqual(p["notes"], want)
            self.assertEqual(sources.pending_line(p), want[0] if want else "重構 receivemark")
            self.assertEqual(sources.pending_said(p)["points"], want or ["改 tools/receive.py"])
        self.assertEqual(sources.pending_line(None), "")
        self.assertEqual(sources.pending_line({"version": "1.0.0"}), "")

    def test_older_waiting_versions_are_kept_short(self):
        """前面疊的那幾版（v0.77.0）：每版最多五條、每條三百字、最多十四版（存在這台電腦的檔不要變大）；history 寫壞了，這一版的說明照樣有。"""
        long = {"version": "3.0.0", "notes": ["新"], "history": [{"version": f"2.{i}.0", "notes": ["a" * 500, "b", "c", "d", "e", "f"]} for i in range(30, 0, -1)]}
        notes, older = sources._release_in(json.dumps(long))
        self.assertEqual((notes, len(older)), (["新"], sources.OLDER_VERSIONS))
        self.assertEqual(older[0][0], "2.30.0")
        self.assertEqual(older[0][2][1:], ["b", "c", "d", "e"])
        self.assertEqual(len(older[0][2][0]), sources.OLDER_CHARS)
        for bad in ("字串", [1, 2], [{"version": "1.0.0", "notes": "不是清單"}], {"a": 1}, None):
            self.assertEqual(sources._release_in(json.dumps({"version": "3.0.0", "notes": ["新"], "history": bad})), (["新"], []), bad)
        self.assertEqual(sources._release_in("不是 JSON"), ([], []))
        self.assertEqual(sources._release_in("[1]"), ([], []))

    def test_pending_already_in_main_counts_as_released(self):
        """LowTempAnalysis：main 在 pending 上面多一個簽章 commit，pending 沒刪 → 算發佈過了（v0.3.0 誤判）。"""
        app = app_cfg("lowtempanalysis")
        repo = app["repo"]
        src = app["owner"]["pending"]["version_from"]["file"]
        base = dict(refs={repo: {"main": SHA_MAIN, "pending": SHA_PEND}},
                    raw={(repo, SHA_PEND, src): rel("2.51.0")},
                    runs={(repo, SHA_PEND): [{"name": "w", "status": "completed", "conclusion": "success"}]})
        for status, released in (("behind", True), ("identical", True), ("ahead", False), ("diverged", False)):
            fake = FakeNet(compare={(repo, SHA_MAIN, SHA_PEND): status}, **base)
            self.assertEqual(sources.pending(app, fake)["same_as_main"], released, status)
        # 問不到 GitHub（額度用完等）→ 只比 sha，當成還沒收，不會擋住真的新版
        self.assertFalse(sources.pending(app, FakeNet(**base))["same_as_main"])
        # 一樣的 sha 不用問
        fake = FakeNet(refs={repo: {"main": SHA_PEND, "pending": SHA_PEND}}, raw=base["raw"], runs=base["runs"])
        self.assertTrue(sources.pending(app, fake)["same_as_main"])
        self.assertFalse([c for c in fake.calls if c[0] == "compare"])

    def test_diverged_pending_cannot_be_received(self):
        """v0.9.0：pending 沒接在 main 後面（分岔）→ 卡片的收更新按鈕不能按、體檢說（收更新會停下來）。"""
        from yeephub import owner
        app = app_cfg("magictool")
        repo = "Yeep112/MagicTool"
        base = dict(refs={repo: {"main": SHA_MAIN, "pending": SHA_PEND}},
                    raw={(repo, SHA_PEND, "release.json"): b'{"version": "9.9.9"}'},
                    runs={(repo, SHA_PEND): [{"name": "Windows", "status": "completed", "conclusion": "success"}]})
        for rel, ok in (("ahead", True), ("diverged", False), ("behind", False)):
            p = sources.pending(app, FakeNet(compare={(repo, SHA_MAIN, SHA_PEND): rel}, **base))
            self.assertEqual(p["main_relation"], rel)
            self.assertEqual(owner.can_receive(p)[0], ok, rel)
        self.assertIn("main 後面", owner.can_receive({"version": "1", "main_relation": "diverged"})[1])
        p = sources.pending(app, FakeNet(**base))               # 問不到 → 不擋
        self.assertIsNone(p["main_relation"])
        self.assertTrue(owner.can_receive(p)[0])

    def test_net_compare_asks_once(self):
        from yeephub import net as netmod
        seen = []

        class R:
            def __init__(self, b): self.b = b
            def read(self): return self.b

        def opener(req, timeout):
            seen.append(req.full_url)
            return R(b'{"status": "behind"}')
        n = netmod.Net(opener=opener)
        self.assertEqual(n.compare("Yeep112/X", "a" * 40, "b" * 40), "behind")
        self.assertEqual(n.compare("Yeep112/X", "a" * 40, "b" * 40), "behind")
        self.assertEqual(len(seen), 1)
        self.assertTrue(seen[0].endswith("/repos/Yeep112/X/compare/" + "a" * 40 + "..." + "b" * 40))

    def test_queued_workflow_is_not_success(self):
        """2026-12-14：「截圖」的 job 都跑完了，「測試」整個 workflow 還在排隊（job 還沒建出來）→ 不能說全部通過，也不能記下來。"""
        from yeephub import net as netmod
        seen = []
        wf = {"body": json.dumps({"workflow_runs": [{"name": "截圖", "status": "completed"},
                                             {"name": "測試", "status": "queued"}]}).encode()}

        class R:
            def __init__(self, b): self.b = b
            def read(self): return self.b

        def opener(req, timeout):
            seen.append(req.full_url)
            if "/actions/runs?head_sha=" in req.full_url:
                return R(wf["body"])
            return R(json.dumps({"check_runs": [{"name": "要不要拍", "status": "completed", "conclusion": "success"},
                                                {"name": "拍截圖", "status": "completed", "conclusion": "skipped"}]}).encode())
        done = {}
        sha = "9" * 40
        st, text, _ = netmod.summarize_runs(netmod.Net(opener=opener, done=done).check_runs("Yeep112/X", sha))
        self.assertEqual(st, "running")
        self.assertIn("測試（排隊中）", text)
        self.assertEqual(done, {})
        wf["body"] = b'{"workflow_runs": [{"name": "t", "status": "completed"}]}'   # 測試開跑、跑完（job 也會出現）
        st, _, _ = netmod.summarize_runs(netmod.Net(opener=opener, done=done).check_runs("Yeep112/X", sha))
        self.assertEqual(st, "success")
        self.assertEqual(len(done), 1)

    def test_net_remembers_finished_runs(self):
        """v0.9.0：跑完的雲端測試結果、兩邊都是 sha 的 compare 記在 done（Hub 存在 state.json），下次不再問 GitHub。"""
        from yeephub import net as netmod
        seen = []
        body = {"runs": b'{"check_runs": [{"name": "Windows", "status": "completed", "conclusion": "success"}]}'}

        class R:
            def __init__(self, b): self.b = b
            def read(self): return self.b

        def opener(req, timeout):
            seen.append(req.full_url)
            if "/compare/" in req.full_url:
                return R(b'{"status": "ahead"}')
            return R(body["runs"])
        done = {}
        n = netmod.Net(opener=opener, done=done)
        sha = "c" * 40
        self.assertEqual(n.check_runs("Yeep112/X", sha)[0]["conclusion"], "success")
        n2 = netmod.Net(opener=opener, done=done)                         # 下次打開 Yeep Hub
        self.assertEqual(n2.check_runs("Yeep112/X", sha)[0]["conclusion"], "success")
        self.assertEqual(n2.compare("Yeep112/X", "a" * 40, sha), "ahead")
        netmod.Net(opener=opener, done=done).compare("Yeep112/X", "a" * 40, sha)
        self.assertEqual(len(seen), 3)                                    # 測試結果（check-runs＋排隊中的 workflow）、compare 各問一次
        netmod.Net(opener=opener, done=done).compare("Yeep112/X", "main", sha)
        self.assertEqual(len(seen), 4)                                    # 分支名稱會變：不記
        body["runs"] = b'{"check_runs": [{"name": "Mac", "status": "in_progress", "conclusion": null}]}'
        n3 = netmod.Net(opener=opener, done=done)
        n3.check_runs("Yeep112/X", "d" * 40)
        n3.check_runs("Yeep112/X", "d" * 40)
        self.assertEqual(len(seen), 6)                                    # 還在跑的每次都問（沒跑完不用再問 workflow）
        for i in range(100):
            n3._remember(f"k{i}", 1)
        self.assertLessEqual(len(done), netmod.Net.DONE_KEEP)

    def test_rate_limit_message(self):
        import email.message
        import urllib.error
        from yeephub import net as netmod

        def opener(req, timeout):
            h = email.message.Message()
            h["X-RateLimit-Remaining"] = "0"
            h["X-RateLimit-Reset"] = "1797220800"
            raise urllib.error.HTTPError(req.full_url, 403, "rate limit", h, None)
        with self.assertRaises(netmod.NetError) as cm:
            netmod.Net(opener=opener).check_runs("Yeep112/X", "e" * 40)
        self.assertIn("查詢次數用完", str(cm.exception))
        self.assertTrue(getattr(cm.exception, "ratelimit", False))

    def test_net_uses_login_only_for_api(self):
        from unittest import mock
        from yeephub import net as netmod
        from yeephub.yeep_core import ghauth
        seen = []

        class R:
            def read(self): return b'{"check_runs": []}'

        def opener(req, timeout):
            seen.append((req.full_url, req.get_header("Authorization")))
            return R()
        n = netmod.Net(opener=opener)
        n.use_token = True
        with mock.patch.object(ghauth, "token", return_value="tok"):
            n.check_runs("Yeep112/X", "f" * 40)
            n.get("https://raw.githubusercontent.com/Yeep112/X/main/release.json")
        self.assertEqual(seen[0][1], "Bearer tok")
        self.assertIsNone(seen[1][1])                       # 別的網址不帶登入
        self.assertFalse(netmod.Net(opener=opener).use_token)   # 測試環境預設不借用

    def test_no_pending(self):
        fake = FakeNet(refs={"Yeep112/MagicTool": {"main": SHA_MAIN}})
        self.assertIsNone(sources.pending(app_cfg("magictool"), fake))

    def test_tallomi_update_json(self):
        app = app_cfg("tallomi")
        for result, state in (("passed", "success"), ("no_cloud", "no_cloud"), ("failed", "failure")):
            upd = json.dumps({"version": "1.81.24", "ci": {"result": result, "passed": 900}}).encode()
            fake = FakeNet(refs={"Yeep112/tallomi": {"main": SHA_MAIN, "pending": SHA_PEND}},
                           raw={("Yeep112/tallomi", SHA_PEND, "update.json"): upd})
            p = sources.pending(app, fake)
            self.assertEqual((p["version"], p["ci_state"]), ("1.81.24", state))

    def test_tallomi_topped_up(self):
        """v0.91.1（2026-12-29 Tallomi 1.81.123）：完整那一輪 4 項沒過、修好測試補跑通過，Tallomi 自己收得了，這裡卻說「雲端測試沒有通過」。"""
        app, names = app_cfg("tallomi"), ["tests/test_a.py::test_x", "tests/test_b.py::test_y[phone]"]
        good = {"result": "failed", "passed": 2790, "commit": "c" * 40, "runner": "self-hosted", "failed": names,
                "topup": {"result": "passed", "base": "c" * 40, "fixed": names + ["tests/test_a.py::test_z"], "passed": 30}}

        def read(ci):
            fake = FakeNet(refs={"Yeep112/tallomi": {"main": SHA_MAIN, "pending": SHA_PEND}},
                           raw={("Yeep112/tallomi", SHA_PEND, "update.json"): json.dumps({"version": "1.81.24", "ci": ci}).encode()})
            return sources.pending(app, fake)

        p = read(good)
        self.assertEqual(p["ci_state"], "success")
        self.assertIn("2790 項通過", p["ci_text"])
        self.assertIn("2 項修好測試後補跑通過", p["ci_text"])
        top = good["topup"]
        for bad in ({**good, "topup": {**top, "result": "failed"}},                    # 補跑也沒過
                    {**good, "topup": {**top, "fixed": names[:1]}},                      # 有一項補跑沒跑到
                    {**good, "topup": {**top, "base": "d" * 40}},                        # 補的不是這一輪
                    {**good, "topup": None}, {**good, "failed": []}, {**good, "failed": None},
                    {**good, "failed": [f"tests/test_a.py::t{i}" for i in range(6)]},     # 太多項
                    {**good, "failed": ["app/book.py"], "topup": {**top, "fixed": ["app/book.py"]}},
                    {**good, "commit": None}, {**good, "topup": "passed"}):
            self.assertEqual(read(bad)["ci_state"], "failure", bad)

    def test_newer(self):
        self.assertTrue(sources.newer("1.10.0", "1.9.9"))
        self.assertTrue(sources.newer("1.0.0", None))
        self.assertFalse(sources.newer("1.0.0", "1.0.0"))
        self.assertFalse(sources.newer(None, "1.0.0"))


if __name__ == "__main__":
    unittest.main()
