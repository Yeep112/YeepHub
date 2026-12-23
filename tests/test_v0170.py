"""v0.17.0：軟體之間（yeep-core yeepmsg）——帶資料打開別的軟體、收完更新跟開著的軟體說、動態「軟體間」、
訊息格式對不上時體檢說要先更新哪個、一個 AI 連線也看得到 LowTempAnalysis（只轉只能看的工具）。"""
import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tests.helpers import tempdir, write
from yeephub import config, demo
from yeephub.ai import mcp_server as MS
from yeephub.yeep_core import yeepmsg

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


def write_status(hub, app_id, context=None):
    d = hub.status.base                       # 示範資料的即時數據在它自己的資料夾
    data = {"updated": time.strftime("%Y-%m-%dT%H:%M:%S"), "items": [{"label": "a", "value": "b"}], "line": "x"}
    if context:
        data["context"] = context
    write(os.path.join(d, f"{app_id}.json"), json.dumps(data, ensure_ascii=False))


class MessagesTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)

    def tearDown(self):
        for a in ("lowtempanalysis", "magictool"):
            yeepmsg.take(a)
        demo.cleanup(self.d)

    def test_messages_go_to_the_shared_test_inbox(self):
        self.assertTrue(yeepmsg.base_dir().startswith(os.environ["YEEPHUB_DATA"]))

    def test_handoffs_follow_accepts(self):
        hub = self.hub
        self.assertEqual(hub.handoffs("magictool"), [])                        # 沒有即時數據：沒得帶
        write_status(self.hub, "magictool", {"sample": "P038", "other": "x"})
        hand = hub.handoffs("magictool")
        self.assertEqual(hand, [("lowtempanalysis", "LowTempAnalysis", {"sample": "P038"}),   # 只帶對方認得的
                                ("notebook", "Notebook Launcher", {"sample": "P038"}),          # v0.18.0：Notebook 也認得 sample
                                ("daybook", "Daybook", {"sample": "P038"})])                    # v0.43.0：Daybook 篩出有這個編號的日誌
        write_status(self.hub, "lowtempanalysis", {"db": "P038_RT", "run": "12", "folder": "Data", "sample": "P038"})
        self.assertEqual(hub.handoffs("lowtempanalysis"), [("magictool", "Magic Tool", {"sample": "P038"}),
                                                           ("inspectr", "Inspectr", {"db": "P038_RT"}),
                                                           ("notebook", "Notebook Launcher", {"sample": "P038"}),
                                                           ("daybook", "Daybook", {"sample": "P038"})])
        mid = hub.open_with("lowtempanalysis", {"sample": "P038"}, frm="magictool")
        got = yeepmsg.inbox("lowtempanalysis")
        self.assertEqual((got[-1]["id"], got[-1]["kind"], got[-1]["from"], got[-1]["context"]),
                         (mid, "open", "yeephub", {"sample": "P038"}))
        self.assertIn("從 Magic Tool", got[-1]["text"])
        self.assertTrue(any(e["kind"] == "msg" for e in hub.events()))

    def test_tell_updated_once_per_version(self):
        hub = self.hub
        self.assertTrue(hub.tell_updated("lowtempanalysis", "2.54.0"))
        self.assertIsNone(hub.tell_updated("lowtempanalysis", "2.54.0"))       # 同一版只說一次
        self.assertIsNone(hub.tell_updated("yeephub", "0.17.0"))               # 自己不用
        self.assertTrue(hub.tell_updated("lowtempanalysis", "2.55.0"))
        self.assertEqual([m["context"]["version"] for m in yeepmsg.inbox("lowtempanalysis")], ["2.54.0", "2.55.0"])
        rows = hub.msg_log()
        self.assertEqual((rows[0]["to_name"], rows[0]["from_name"], rows[0]["taken"]), ("LowTempAnalysis", "Yeep Hub", None))
        yeepmsg.take("lowtempanalysis")
        self.assertTrue(hub.msg_log()[0]["taken"])

    def test_compat_check(self):
        hub = self.hub
        self.assertEqual(hub._compat_issues(), [])
        say = lambda n: yeepmsg._write_json(os.path.join(yeepmsg.base_dir(), "_apps", "lowtempanalysis.json"),
                                            {"msg": n, "version": "2.54.0", "t": 1})
        self.assertTrue(yeepmsg.announce("lowtempanalysis", "2.54.0"))
        self.assertEqual(hub._compat_issues(), [])
        say(yeepmsg.FORMAT - 1)
        issues = hub._compat_issues()
        self.assertEqual(len(issues), 1)
        self.assertIn("先更新 LowTempAnalysis", issues[0]["text"])
        say(yeepmsg.FORMAT + 1)
        self.assertIn("先更新 Yeep Hub", hub._compat_issues()[0]["text"])
        self.assertEqual(hub._compat_issues()[0]["fix"], "check")
        self.assertTrue(any("格式對不上" in i["text"] for i in hub.health()))

    def test_accepts_validated(self):
        cfg = config.load()
        self.assertEqual(config.find(cfg, "magictool")["accepts"], ["sample"])
        bad = json.loads(json.dumps(cfg))
        bad["apps"][0]["accepts"] = ["../x"]
        with self.assertRaises(config.ConfigError):
            config.validate(bad)


class FakePeer:
    """假的 LowTempAnalysis AI 連線（只聽 127.0.0.1、要金鑰），測 Yeep Hub 只轉只能看的工具。"""

    def __init__(self, token="t0k"):
        self.calls = []
        peer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                req = json.loads(self.rfile.read(n).decode("utf-8"))
                if self.headers.get("X-LTA-Token") != token:
                    out = {"ok": False, "error": "金鑰不對"}
                elif req["op"] == "list":
                    out = {"ok": True, "tools": [
                        {"name": "get_state", "description": "看畫面", "inputSchema": {"type": "object"},
                         "annotations": {"readOnlyHint": True}},
                        {"name": "select_runs", "description": "選 run", "inputSchema": {"type": "object"},
                         "annotations": {"readOnlyHint": False}},
                        {"name": "old_tool", "description": "沒標的", "inputSchema": {"type": "object"}}]}
                else:
                    peer.calls.append(req)
                    out = {"ok": True, "content": [{"type": "text", "text": "LTA 畫面"}]}
                data = json.dumps(out).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        write(os.environ["YEEP_PEER_LTA_INFO"], json.dumps({"port": self.httpd.server_address[1], "token": token}))

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        os.remove(os.environ["YEEP_PEER_LTA_INFO"])


class AiProxyTest(unittest.TestCase):
    def test_only_read_only_tools_are_forwarded(self):
        peer = MS.PEERS[0]
        self.assertEqual(MS.peer_tools(peer), [])                              # 沒開：什麼都不列
        fp = FakePeer()
        try:
            names = [t["name"] for t in MS.peer_tools(peer)]
            self.assertEqual(names, ["lta__get_state"])
            self.assertIn("lta__get_state", [t["name"] for t in MS._tools_list()])
            res = MS._call("lta__get_state", {})
            self.assertEqual((res["isError"], res["content"][0]["text"]), (False, "LTA 畫面"))
            for bad in ("lta__select_runs", "lta__old_tool", "lta__nope"):
                res = MS._call(bad, {"run_ids": [1]})
                self.assertTrue(res["isError"], bad)
                self.assertIn("只轉只能看的", res["content"][0]["text"])
            self.assertEqual([c["tool"] for c in fp.calls], ["get_state"])     # 修改的從來沒送過去
        finally:
            fp.stop()
        self.assertTrue(MS._call("lta__get_state", {})["isError"])            # 關了：說明

    def test_peer_path(self):
        p = MS.peer_info_path(MS.PEERS[0], env={"LOCALAPPDATA": "C:\\U\\AppData\\Local"}, platform="win32")
        self.assertTrue(p.endswith(os.path.join("LowTempAnalysis", "ai_bridge.json")))
        self.assertIn(os.path.join("Library", "Application Support"),
                      MS.peer_info_path(MS.PEERS[0], env={}, platform="darwin", home="/Users/x"))


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class GuiV0170Test(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        yeepmsg.take("lowtempanalysis")
        demo.cleanup(self.d)

    def test_handoff_from_card_menu(self):
        win = self.win
        write_status(self.hub, "magictool", {"sample": "P038"})
        items = [it for it in win.cards["magictool"].more_items() if it]
        hit = [it for it in items if it[0].startswith("用 LowTempAnalysis 打開")]
        self.assertEqual(len(hit), 1)
        self.assertIn("sample P038", hit[0][0])
        opened = []
        win.open_app = lambda card: opened.append(card.app["id"])
        hit[0][1]()
        self.assertEqual([m["context"] for m in yeepmsg.inbox("lowtempanalysis")], [{"sample": "P038"}])
        card = win.cards["lowtempanalysis"]
        if card.open_btn is not None and not card.open_btn.instate(["disabled"]):
            self.assertEqual(opened, ["lowtempanalysis"])                      # 對方沒開：幫你打開
        self.assertTrue(any(i["text"].startswith("用 LowTempAnalysis 打開") for i in win.palette_items()))

    def test_activity_tab(self):
        win = self.win
        before = len(self.hub.msg_log())                      # 同一輪測試的紀錄是共用的：只看多了幾筆
        self.hub.tell_updated("lowtempanalysis", "9.9.9")
        dlg = win.open_activity()
        n = dlg.show_msgs()
        self.assertEqual(n, before + 1)
        self.assertIn("軟體間", [b.cget("text") for b in dlg.chips.items])
        dlg.close()
