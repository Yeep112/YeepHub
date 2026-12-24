"""AI 連線不給個人的東西（使用者 2026-12-24「務必守住我的隱私」）：把記號放進每個可能露出來的地方，
再把每一個「只看」的工具都叫一次，記號一個都不能出現。加了新工具會自動一起測。"""
import json
import os
import unittest
from unittest import mock

from yeephub import demo
from yeephub.ai import mcp_server as MS
from yeephub.ai import tools as TL

SECRET = ("祕密結餘987654", "祕密最近一筆", "祕密樣品Z99", "祕密訊息內容", "祕密輸出內容", "祕密參數檔名")
READ = sorted(n for n, t in TL.TOOLS.items() if t["perm"] == "read" and n != "check_updates")       # check_updates 只回「已經按下」


class PrivacyTest(unittest.TestCase):
    def setUp(self):
        self.hub, d = demo.make(owner_mode=True)
        self.d = d
        self.addCleanup(demo.cleanup, d)
        hub, real = self.hub, self.hub.view

        def view(app):                                    # 每張卡片都放祕密
            v = dict(real(app))
            v["data"] = {"items": [("本月結餘", SECRET[0], "info")], "line": SECRET[1], "updated": 1, "stale": False, "context": {"sample": SECRET[2]}}
            v["context"] = {"sample": SECRET[2]}
            return v
        p = mock.patch.object(hub, "view", side_effect=view)
        p.start()
        self.addCleanup(p.stop)
        for kind in ("open", "msg", "msgs", "set", "add", "folder", "portable", "look", "以後新加的種類"):
            hub.log_event(kind, "tallomi", SECRET[3])
        hub.log_event("open", "tallomi", "打開（參數 " + SECRET[5] + "）")
        os.makedirs(os.path.dirname(hub.log_path("tallomi", new=False)), exist_ok=True)
        with open(hub.log_path("tallomi", new=False), "w", encoding="utf-8") as f:
            f.write(SECRET[4] + "\n")

    def text(self, name, **args):
        ctx = TL.OfflineCtx(self.hub)
        for k in ("hidden", "close_mode", "check_every", "check_label"):       # get_connection 會問視窗這幾件事
            setattr(ctx.win, k, lambda *a: "x")
        return json.dumps(TL.TOOLS[name]["run"](ctx, args), ensure_ascii=False)

    def test_no_read_tool_shows_personal_things(self):
        for name in READ:
            args = {"app_id": "tallomi"} if "app_id" in (TL.TOOLS[name]["schema"].get("required") or []) else {}
            with self.subTest(name=name):
                got = self.text(name, **args)
                self.assertEqual([s for s in SECRET if s in got], [], got[:400])

    WHO = ("C:\\Users\\王小明\\AppData\\Local\\MagicTool\\logs\\receive.log", "wang.xiaoming@example.com", "D:\\論文\\祕密計畫\\x.py")

    def test_no_read_tool_shows_paths_or_who_this_is(self):
        """v0.59.0：收更新紀錄、錯誤訊息、體檢裡的路徑有 Windows 使用者名稱。每個工具都叫一次，加新工具會自動一起測。"""
        line = f"存在 {self.WHO[0]}，寄給 {self.WHO[1]}；File \"{self.WHO[2]}\", line 3"
        hub = self.hub
        hub.log_event("receive", "tallomi", line)
        hub.mark_open_failed("tallomi", 1)
        with open(hub.log_path("tallomi", new=False), "a", encoding="utf-8") as f:
            f.write(line + "\n")
        hub.store.section("receive_log")
        rows = [{"app": "tallomi", "version": "1.1.1", "at": 1000.0, "done": False, "tail": [line], "why": {"title": line, "next": line}}]
        issue = {"app": "tallomi", "name": "Tallomi", "level": "bad", "text": line}
        with mock.patch.object(hub, "receive_log", return_value=rows), mock.patch.object(hub, "receive_tail", return_value=[line]), \
                mock.patch.object(hub, "health", return_value=[issue]):
            seen = 0
            for name in READ:
                args = {"app_id": "tallomi"} if "app_id" in (TL.TOOLS[name]["schema"].get("required") or []) else {}
                with self.subTest(name=name):
                    got = self.text(name, **args)
                    for bad in ("王小明", "xiaoming", "祕密計畫", "論文", "AppData", "C:\\\\", "D:\\\\", self.d):
                        self.assertNotIn(bad, got, got[:600])
                    seen += "receive.log" in got
            self.assertGreaterEqual(seen, 4)                 # 檔名還在：看得出是哪個檔

    def test_errors_are_cleaned_too(self):
        from yeephub.ai.bridge import Bridge

        def boom(ctx, args):
            raise OSError(2, "No such file", self.WHO[0])
        b = Bridge(None, lambda fn, timeout=None: fn())
        with mock.patch.dict(TL.TOOLS, {"boom": {"perm": "read", "run": boom, "schema": {}, "desc": ""}}):
            got = b.handle({"op": "call", "tool": "boom"})
        self.assertFalse(got["ok"])
        self.assertNotIn("王小明", got["error"])
        self.assertIn("receive.log", got["error"])

    def test_only_recent_notes_unless_asked(self):
        """v0.59.0：以前一次給十版的更新說明。"""
        hist = [[f"0.{i}.0", "2026-12-01", [f"第 {i} 版的說明 {k}" for k in range(20)]] for i in range(30, 0, -1)]
        view = self.hub.view

        def more(app):
            v = view(app)
            v["published"] = dict(v.get("published") or {}, history=hist, notes=["新"] * 3)
            return v
        with mock.patch.object(self.hub, "view", side_effect=more):
            one = json.loads(json.loads(self.text("get_app", app_id="magictool"))[0]["text"])
            six = json.loads(json.loads(self.text("get_app", app_id="magictool", history=6))[0]["text"])
            bad = json.loads(json.loads(self.text("get_app", app_id="magictool", history="很多"))[0]["text"])
        self.assertEqual([h[0] for h in one["history"]], ["0.30.0"])
        self.assertEqual(len(one["history"][0][2]), TL.NOTES_MAX + 1)
        self.assertEqual(one["older_versions"][0], "0.29.0")
        self.assertEqual(len(six["history"]), 6)
        self.assertEqual(len(bad["history"]), 1)

    def test_state_only_has_known_keys(self):
        """新欄位預設不給：要加先想清楚是不是個人的東西，再加進這裡。"""
        st = json.loads(TL.t_get_state(TL.OfflineCtx(self.hub), {})[0]["text"])
        self.assertEqual(set(st), {"hub", "version", "owner_computer", "privacy", "apps"})
        allowed = {"id", "name", "group", "pinned", "role", "installed", "installed_version", "folder", "latest_version", "latest_date",
                   "update_available", "skipped_version", "paused_until", "checked_at", "busy", "activity", "card_message", "added_by_user",
                   "open_button", "owner_dev_folder", "pending", "receive_button", "last_receive_failed", "not_published_yet"}
        for a in st["apps"]:
            self.assertLessEqual(set(a), allowed, a["id"])

    def test_versions_and_updates_still_there(self):
        st = json.loads(TL.t_get_state(TL.OfflineCtx(self.hub), {})[0]["text"])
        nb = [a for a in st["apps"] if a["id"] == "notebook"][0]
        self.assertEqual(nb["pending"]["version"], "1.1.6")
        self.assertIn("沒有錯誤要看", self.text("get_open_log", app_id="tallomi"))
        self.hub.mark_open_failed("tallomi", 1)
        self.assertIn(SECRET[4], self.text("get_open_log", app_id="tallomi"))          # 沒開起來：要看得到錯誤訊息才修得了
        self.assertIn("一打開就結束了", self.text("get_activity"))

    def test_launch_arguments_are_not_shown(self):
        class Msg:
            def cget(self, _k):
                return "啟動參數：" + SECRET[5]

        class Card:
            msg = Msg()
        self.assertEqual(TL._card_text(Card()), "")

    def test_offline_answer_is_the_same(self):
        with mock.patch.object(MS, "hub_status", return_value="off"):
            got = json.dumps(MS.offline_call("get_state", {}, hub=self.hub), ensure_ascii=False)
        self.assertEqual([s for s in SECRET if s in got], [])
        self.assertIn("latest_version", got)


if __name__ == "__main__":
    unittest.main()
