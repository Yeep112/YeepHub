"""AI 連線：沒連上時說是哪一段、離線的工具只能看、轉給 LowTempAnalysis 和 Magic Tool 的只有唯讀工具。

從 test_v0150、test_v0170、test_v0240 搬來（v0.53.0：測試檔依功能命名，內容沒改）。"""
import json
import os
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tests.helpers import tempdir, write
from yeephub import demo, instance
from yeephub.ai import mcp_server as MS, tools as TL

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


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


class FakeMagic:
    """像 Magic Tool 的 AI 連線：一行 JSON 進、一行 JSON 出（v0.75.0 起 op=list 回工具清單）。"""

    def __init__(self, token="t0k"):
        self.token, self.calls = token, []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.sock.settimeout(0.3)
        self.stop_ev = threading.Event()
        threading.Thread(target=self.loop, daemon=True).start()
        write(os.environ["YEEP_PEER_MT_INFO"], json.dumps({"port": self.sock.getsockname()[1], "token": token}))

    def loop(self):
        while not self.stop_ev.is_set():
            try:
                c, _a = self.sock.accept()
            except (socket.timeout, OSError):
                continue
            with c:
                buf = b""
                while b"\n" not in buf:
                    chunk = c.recv(65536)
                    if not chunk:
                        break
                    buf += chunk
                req = json.loads(buf.split(b"\n")[0].decode("utf-8"))
                if req.get("token") != self.token:
                    rep = {"ok": False, "error": "token 不對"}
                elif req.get("op") == "list":
                    rep = {"ok": True, "result": [
                        {"name": "get_state", "description": "畫面", "inputSchema": {"type": "object"},
                         "annotations": {"readOnlyHint": True}},
                        {"name": "set_params", "description": "改參數", "inputSchema": {"type": "object"},
                         "annotations": {"readOnlyHint": False}}]}
                else:
                    self.calls.append(req)
                    rep = {"ok": True, "result": [{"type": "text", "text": "Magic Tool 畫面"}]}
                c.sendall(json.dumps(rep, ensure_ascii=False).encode("utf-8") + b"\n")

    def stop(self):
        self.stop_ev.set()
        self.sock.close()
        os.remove(os.environ["YEEP_PEER_MT_INFO"])


class ConnectionTest(unittest.TestCase):
    def test_which_one_is_off(self):
        with tempdir() as d:
            self.assertEqual(MS.hub_status(d), "off")                       # 沒有 instance.json
            self.assertIn("沒有開著", MS.why_not_connected(d, ask=False))
            got = []
            srv = instance.Server(d, lambda a, arg: got.append(a)).start()
            try:
                self.assertEqual(MS.hub_status(d), "no_ai")                 # Yeep Hub 開著、AI 連線沒開
                self.assertEqual(got, [])                                   # 只是看：不打擾
                MS._asked["t"] = 0.0
                self.assertEqual(MS.hub_status(d, ask=True), "no_ai")
                import time
                end = time.time() + 20
                while not got and time.time() < end:
                    time.sleep(0.02)
                self.assertEqual(got, ["ai_ask"])                           # 請它提醒一次
                self.assertEqual(MS.hub_status(d, ask=True), "no_ai")
                time.sleep(0.2)
                self.assertEqual(got, ["ai_ask"])                           # 十分鐘內不再提醒
                self.assertIn("AI 連線沒有開", MS.why_not_connected(d, ask=False))
            finally:
                srv.stop()
                MS._asked["t"] = 0.0
            self.assertEqual(MS.hub_status(d), "off")

    def test_read_tools_answer_when_hub_is_closed(self):
        hub, dd = demo.make(owner_mode=True)
        try:
            with tempdir() as d:
                content = MS.offline_call("get_state", {}, data_dir=d, hub=hub)
                self.assertIn("沒有開著", content[0]["text"])
                self.assertIn("上次存的資料", content[0]["text"])
                state = json.loads(content[1]["text"])
                self.assertEqual(len(state["apps"]), len(hub.apps()))
                self.assertTrue(all("installed_version" in a for a in state["apps"]))
                self.assertIsNotNone(MS.offline_call("get_health", {}, data_dir=d, hub=hub))
                self.assertIsNotNone(MS.offline_call("get_receive_log", {}, data_dir=d, hub=hub))
                # 會改東西的、要連網的：沒開就不做
                for name in ("open_app", "receive_update", "check_updates"):
                    self.assertIsNone(MS.offline_call(name, {"app_id": "magictool"}, data_dir=d, hub=hub), name)
                conn = json.loads(MS.offline_call("get_connection", {}, data_dir=d, hub=hub)[0]["text"])
                self.assertEqual((conn["hub_running"], conn["ai_connection"]), (False, False))
            with self.assertRaises(TL.ToolError):
                TL.run_offline("open_app", {}, hub)
        finally:
            demo.cleanup(dd)

    def test_offline_tools_are_read_only(self):
        for name in TL.OFFLINE_OK:
            self.assertEqual(TL.TOOLS[name]["perm"], "read", name)
        self.assertEqual(TL.TOOLS["get_connection"]["perm"], "read")
        self.assertIn("get_connection", [t["name"] for t in TL.specs("read", False)])


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class AskedTest(unittest.TestCase):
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

    def test_ai_asked_only_reminds(self):
        win = self.win
        self.assertIsNone(win.ai)
        win.on_instance("ai_ask")
        self.assertIsNone(win.ai)                                            # 不會自己開
        self.assertIn("Claude 想連線", win.notice_state["text"])
        self.assertEqual([b[0] for b in win.notice_state["buttons"]], ["開啟 AI 連線", "只開這一次", "不用"])
        win.notice_state["buttons"][2][1]()
        self.assertIsNone(win.notice_state)

    def test_connection_tool(self):
        conn = TL.connection(self.win)
        self.assertTrue(conn["hub_running"] and conn["ai_connection"])
        s = conn["settings_read_only"]
        self.assertIn("ai_follows_hub（AI 連線跟著 Yeep Hub 一起開）", s)
        self.assertFalse(s["ai_follows_hub（AI 連線跟著 Yeep Hub 一起開）"])
        self.hub.ui_set("ai_auto", True)
        self.assertTrue(TL.connection(self.win)["settings_read_only"]["ai_follows_hub（AI 連線跟著 Yeep Hub 一起開）"])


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


class MagicPeerTest(unittest.TestCase):
    def peer(self):
        return next(p for p in MS.PEERS if p["id"] == "magictool")

    def test_only_read_only_forwarded(self):
        peer = self.peer()
        self.assertEqual(MS.peer_tools(peer), [])
        fm = FakeMagic()
        try:
            self.assertEqual([t["name"] for t in MS.peer_tools(peer)], ["mt__get_state"])
            self.assertIn("mt__get_state", [t["name"] for t in MS._tools_list()])
            res = MS._call("mt__get_state", {})
            self.assertEqual((res["isError"], res["content"][0]["text"]), (False, "Magic Tool 畫面"))
            res = MS._call("mt__set_params", {"params": {"a": 1}})
            self.assertTrue(res["isError"])
            self.assertIn("只轉只能看的", res["content"][0]["text"])
            self.assertEqual([c["tool"] for c in fm.calls], ["get_state"])
            self.assertTrue(all(c.get("content") for c in fm.calls))        # 要 Magic Tool 回 MCP 的 content
        finally:
            fm.stop()
        self.assertTrue(MS._call("mt__get_state", {})["isError"])

    def test_path(self):
        peer = self.peer()
        env = {}
        p = MS.peer_info_path(peer, env={"LOCALAPPDATA": "C:\\U\\AppData\\Local"}, platform="win32")
        self.assertTrue(p.endswith(os.path.join("MagicTool", "ai_link.json")))
        self.assertEqual(MS.peer_info_path(peer, env=env, platform="linux", home="/h"),
                         os.path.join("/h", ".magictool", "ai_link.json"))
        lta = MS.PEERS[0]
        self.assertTrue(MS.peer_info_path(lta, env=env, platform="linux", home="/h").endswith("ai_bridge.json"))


if __name__ == "__main__":
    unittest.main()
