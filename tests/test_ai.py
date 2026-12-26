"""AI 連線（MCP）：擁有者判斷、權限、本機連線、MCP 伺服器。

規則（使用者 2026-12-13）：更新只有擁有者本人能收；別人的電腦上 AI 只能看。
測試不碰真的 Claude 設定檔、不碰真的 Yeep Hub 資料夾（YEEPHUB_DATA 換成暫存資料夾）。"""
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from unittest import mock

from yeephub import ROOT, owner, signing
from yeephub.ai import bridge as AB
from yeephub.ai import mcp_server as MS
from yeephub.ai import read_info
from yeephub.ai import tools as TL

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

# RFC 8032 第一組測試向量
RFC_SECRET = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
RFC_PUBLIC = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"


def post(data_dir, req, token=None):
    info = read_info(data_dir)
    r = urllib.request.Request(f"http://127.0.0.1:{info['port']}/", data=json.dumps(req).encode(), method="POST",
                               headers={AB.HEADER: info["token"] if token is None else token})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(r, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


class OwnerKeyTest(unittest.TestCase):
    def test_public_key_matches_rfc8032(self):
        self.assertEqual(signing.public_key(bytes.fromhex(RFC_SECRET)).hex(), RFC_PUBLIC)

    def test_only_the_real_key_counts(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "key.txt")
            app = {"owner": {"signing_key": path}, "published": {"signature": {"pubkey": RFC_PUBLIC}}}
            self.assertFalse(owner.key_verified(app))                       # 沒有私鑰
            with open(path, "w", encoding="utf-8") as f:
                f.write("# 私鑰\n" + "11" * 32 + "\n")
            self.assertFalse(owner.key_verified(app))                       # 同名的假檔案
            with open(path, "w", encoding="utf-8") as f:
                f.write("不是金鑰\n")
            self.assertFalse(owner.key_verified(app))
            with open(path, "w", encoding="utf-8") as f:
                f.write("# 私鑰\n" + RFC_SECRET + "\n")
            self.assertTrue(owner.key_verified(app))
            self.assertFalse(owner.key_verified({"owner": {"signing_key": path}}))   # 沒有公鑰可以對


class FakeWin:
    hub = None


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="yeephub-ai-")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.d, ignore_errors=True))
        self.ran = []
        self.asked = []
        # 操作類工具換成只記錄（這裡只測閘門，不開畫面）
        for name in ("open_app", "receive_update"):
            p = mock.patch.dict(TL.TOOLS[name], {"run": lambda ctx, args, n=name: self.ran.append(n) or TL._text("ok")})
            p.start()
            self.addCleanup(p.stop)

    def bridge(self, owner_pc, perm="read", confirm_answer=False):
        def confirm(name, args):
            self.asked.append(name)
            return confirm_answer
        b = AB.Bridge(FakeWin(), lambda fn, timeout=60: fn(), perm=perm, owner=owner_pc, data_dir=self.d,
                      version="0.4.0", confirm=confirm)
        b.start()
        self.addCleanup(b.stop)
        return b

    def test_not_owner_can_only_read(self):
        b = self.bridge(False, perm="write")
        self.assertEqual(b.perm, "read")
        self.assertEqual(b.set_perm("write"), "read")
        code, res = post(self.d, {"op": "list"})
        names = {t["name"] for t in res["tools"]}
        self.assertIn("get_state", names)
        self.assertNotIn("receive_update", names)
        self.assertNotIn("open_app", names)
        for tool in ("receive_update", "open_app"):
            code, res = post(self.d, {"op": "call", "tool": tool, "args": {"app_id": "magictool"}})
            self.assertFalse(res["ok"])
            self.assertIn("不是軟體擁有者的電腦", res["error"])
        self.assertEqual(self.ran, [])

    def test_owner_permission_levels(self):
        b = self.bridge(True, perm="read")
        code, res = post(self.d, {"op": "call", "tool": "open_app", "args": {"app_id": "magictool"}})
        self.assertIn("只能看", res["error"])
        b.set_perm("ask")
        code, res = post(self.d, {"op": "call", "tool": "open_app", "args": {"app_id": "magictool"}})
        self.assertEqual((res["ok"], self.asked), (False, ["open_app"]))      # 問了、你拒絕
        # 收更新自己就會跳確認視窗（跟按按鈕一樣），不另外再問一次
        code, res = post(self.d, {"op": "call", "tool": "receive_update", "args": {"app_id": "magictool"}})
        self.assertTrue(res["ok"])
        self.assertEqual(self.asked, ["open_app"])
        b.set_perm("write")
        code, res = post(self.d, {"op": "call", "tool": "open_app", "args": {"app_id": "magictool"}})
        self.assertTrue(res["ok"])
        self.assertEqual(self.ran, ["receive_update", "open_app"])
        names = {t["name"] for t in post(self.d, {"op": "list"})[1]["tools"]}
        self.assertIn("receive_update", names)

    def test_token_and_cleanup(self):
        b = self.bridge(True, perm="write")
        self.assertEqual(b.httpd.server_address[0], "127.0.0.1")                # 別台電腦連不到
        code, res = post(self.d, {"op": "list"}, token="wrong")
        self.assertEqual(code, 403)
        self.assertEqual(oct(os.stat(os.path.join(self.d, "ai_bridge.json")).st_mode & 0o077) if os.name != "nt"
                         else "0o0", "0o0")
        b.stop()
        self.assertIsNone(read_info(self.d))

    def test_switching_off_never_waits_forever(self):
        """連線那邊卡住（例如正在等畫面）：關掉照樣關得掉，畫面不會跟著當掉（v0.86.0）。"""
        b = self.bridge(True)
        b.STOP_S, real, go = 0.05, b.httpd, threading.Event()
        stop = real.shutdown
        with mock.patch.object(real, "shutdown", go.wait):
            t = time.monotonic()
            b.stop()
            self.assertLess(time.monotonic() - t, 3)
        go.set()
        stop()
        self.assertIsNone(b.port)
        self.assertIsNone(read_info(self.d))

    def test_unknown_tool_and_bad_request(self):
        self.bridge(False)
        self.assertIn("沒有這個工具", post(self.d, {"op": "call", "tool": "rm_rf"})[1]["error"])
        self.assertIn("不認得", post(self.d, {"op": "nope"})[1]["error"])


class McpServerTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="yeephub-ai-")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.d, ignore_errors=True))
        p = mock.patch.dict(os.environ, {"YEEPHUB_DATA": self.d})
        p.start()
        self.addCleanup(p.stop)

    def rpc(self, method, params=None, mid=1):
        out = io.BytesIO()
        line = json.dumps({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}).encode() + b"\n"
        MS.main(io.BytesIO(line), out)
        return json.loads(out.getvalue().decode())

    def test_hub_closed_lists_read_tools_and_explains(self):
        init = self.rpc("initialize", {"protocolVersion": "2025-06-18"})["result"]
        self.assertEqual(init["serverInfo"]["name"], "yeep-hub")
        names = {t["name"] for t in self.rpc("tools/list")["result"]["tools"]}
        self.assertEqual(names, {n for n, t in TL.TOOLS.items() if t["perm"] == "read"})
        res = self.rpc("tools/call", {"name": "receive_update", "arguments": {"app_id": "magictool"}})["result"]
        self.assertTrue(res["isError"])
        self.assertIn("Yeep Hub 現在沒有開著", res["content"][0]["text"])     # v0.15.0：分清楚是沒開還是 AI 連線沒開

    def test_through_bridge_non_owner_cannot_receive(self):
        b = AB.Bridge(FakeWin(), lambda fn, timeout=60: fn(), perm="write", owner=False, version="0.4.0")
        b.start()
        self.addCleanup(b.stop)
        res = self.rpc("tools/call", {"name": "receive_update", "arguments": {"app_id": "magictool"}})["result"]
        self.assertTrue(res["isError"])
        self.assertIn("更新只有擁有者本人能收", res["content"][0]["text"])

    def test_notification_gets_no_answer(self):
        out = io.BytesIO()
        MS.main(io.BytesIO(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'), out)
        self.assertEqual(out.getvalue(), b"")

    def test_python_m_yeephub_mcp(self):
        line = json.dumps({"jsonrpc": "2.0", "id": 7, "method": "initialize", "params": {}}) + "\n"
        env = dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8", YEEPHUB_DATA=self.d)
        p = subprocess.run([sys.executable, "-m", "yeephub", "mcp"], input=line.encode(), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=env, cwd=self.d, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace"))
        res = json.loads(p.stdout.decode("utf-8").splitlines()[0])
        self.assertEqual((res["id"], res["result"]["serverInfo"]["title"]), (7, "Yeep Hub"))
        self.assertNotIn(b"tkinter", p.stderr)

    def test_desktop_config_keeps_other_servers(self):
        path = os.path.join(self.d, "Claude", "claude_desktop_config.json")
        os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"mcpServers": {"lowtemp-analysis": {"command": "x"}}, "other": 1}, f)
        MS.add_to_desktop_config(path)
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertEqual(cfg["other"], 1)
        self.assertIn("lowtemp-analysis", cfg["mcpServers"])
        self.assertEqual(cfg["mcpServers"]["yeep-hub"]["args"], ["-m", "yeephub", "mcp"])
        self.assertTrue(os.path.exists(path + ".bak"))
        self.assertIn("claude mcp add yeep-hub", MS.claude_code_command())


@unittest.skipUnless(HAVE_TK, "沒有螢幕可以開視窗")
class AiWindowTest(unittest.TestCase):
    """真的開 Yeep Hub 視窗（示範資料），從另一個執行緒經過本機連線呼叫工具。"""

    def setUp(self):
        from yeephub import demo, gui
        self.gui = gui
        self.hub, d = demo.make(owner_mode=True)
        self.root = tk.Tk()
        self.root.geometry("1100x760")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root)
        self.received = []
        self.hub.receive = lambda aid, popen=None, **kw: self.received.append(aid) or (False, 1.0)
        self.hub.online = lambda probe=None: True        # 收更新前會先問有沒有網路（v0.6.0）：這裡當作有

        def done():
            self.win.close()
            self.root.destroy()
            demo.cleanup(d)
        self.addCleanup(done)

    def call(self, tool, **args):
        out = {}

        def work():
            out["res"] = post(self.hub.data_dir, {"op": "call", "tool": tool, "args": args})[1]
        th = threading.Thread(target=work, daemon=True)
        th.start()
        while th.is_alive():
            self.root.update()
            th.join(0.02)
        for _ in range(15):                     # AI 做了什麼的紀錄由畫面每 0.1 秒收一次
            self.root.update()
            threading.Event().wait(0.02)
        return out["res"]

    def test_read_tools_and_non_owner_blocked(self):
        self.hub._ai_owner = False
        self.hub.ui_set("ai_perm", "write")
        self.win.ai_start()
        self.assertEqual(self.win.ai.perm, "read")
        st = json.loads(self.call("get_state")["content"][0]["text"])
        self.assertFalse(st["owner_computer"])
        ids = [a["id"] for a in st["apps"]]
        self.assertIn("magictool", ids)
        nb = [a for a in st["apps"] if a["id"] == "notebook"][0]
        self.assertEqual(nb["pending"]["version"], "1.1.6")
        res = self.call("get_app", app_id="Magic Tool")
        self.assertTrue(res["ok"], res)
        self.assertIn("release_notes", json.loads(res["content"][0]["text"]))
        self.assertIn("找不到", self.call("get_app", app_id="nope")["error"])
        self.assertTrue(self.call("get_receive_log")["ok"])
        with mock.patch.object(self.gui.messagebox, "askokcancel", return_value=True) as ask:
            res = self.call("receive_update", app_id="notebook")
            self.assertFalse(res["ok"])
            self.assertIn("不是軟體擁有者的電腦", res["error"])
            self.assertFalse(self.call("open_app", app_id="magictool")["ok"])
            ask.assert_not_called()
        self.assertEqual(self.received, [])
        self.assertTrue(any("擋下" in text for _ts, text in self.win.ai_events))

    def test_owner_presses_the_same_buttons(self):
        self.hub._ai_owner = True
        self.hub.ui_set("ai_perm", "write")
        self.win.ai_start()
        # 雲端測試沒過：按鈕是灰的，AI 也不能收
        res = self.call("receive_update", app_id="tallomi")
        self.assertFalse(res["ok"])
        self.assertIn("不能按", res["error"])
        self.assertIn("開發資料夾", self.call("receive_update", app_id="lowtempanalysis")["error"])
        with mock.patch.object(self.gui.messagebox, "askokcancel", return_value=False) as ask:
            res = self.call("receive_update", app_id="notebook")
        self.assertIn("取消", res["content"][0]["text"])
        self.assertEqual((ask.call_count, self.received), (1, []))
        with mock.patch.object(self.gui.messagebox, "askokcancel", return_value=True):
            res = self.call("receive_update", app_id="notebook")
        self.assertIn("確定", res["content"][0]["text"])
        for _ in range(100):
            self.root.update()
            if self.received:
                break
            threading.Event().wait(0.02)
        self.assertEqual(self.received, ["notebook"])
        opened = []
        with mock.patch.object(self.win, "open_app", side_effect=lambda card: opened.append(card.app["id"])):
            self.assertTrue(self.call("open_app", app_id="magictool")["ok"])
        self.assertEqual(opened, ["magictool"])

    def test_dialog_builds_in_every_style(self):
        for key, _name in self.gui.THEME_ORDER:
            self.win.set_theme(key)
            self.gui._pump(self.root)
            self.win.on_ai()
            dlg = self.win.ai_dlg
            self.gui._pump(self.root)
            dlg.on_toggle()
            self.assertIsNotNone(self.win.ai)
            self.assertIn("已開啟", dlg.state.cget("text"))
            self.assertEqual(self.win.ai_btn.cget("text"), "AI 已連線")
            dlg.on_toggle()
            self.assertIsNone(self.win.ai)
            self.assertLessEqual(dlg.top.winfo_reqwidth(), 620)
            dlg.close()
