"""v0.24.0：AI 連線也轉 Magic Tool 只能看的工具；首頁「今天」一列；卡片的更新收成一行；深色標題列；篩選列分清楚。"""
import json
import os
import socket
import threading
import unittest

from tests.helpers import write
from yeephub import demo
from yeephub.ai import mcp_server as MS

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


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


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class HomeV0240Test(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
        self.root = tk.Tk()
        self.root.geometry("1280x800")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 6)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_today_row_dedup(self):
        rows = self.win.dock_rows()
        keys = [k for k, _t, _i in rows]
        self.assertEqual(keys[-1], "pins")
        if "today" in keys:
            items = rows[0][2]
            ids = [a["id"] for a, _s, _k in items]
            self.assertEqual(len(ids), len(set(ids)))                     # 同一個軟體只出現一次
            kinds = [k for _a, _s, k in items]
            self.assertEqual(kinds, sorted(kinds, key=lambda k: k != "updates"))   # 有新版的排前面

    def test_update_note_is_count(self):
        for app in self.hub.apps():
            note = self.win.update_highlight(app)
            if note:
                self.assertRegex(note, r"^\d+ 條說明$")

    def test_update_block_one_line(self):
        card = next(c for c in self.win.cards.values() if c.update_btn is not None)
        self.assertFalse(card.notes_open)
        texts = []

        def walk(w):
            for c in w.winfo_children():
                try:
                    texts.append(str(c.cget("text")))
                except tk.TclError:
                    pass
                walk(c)
        walk(card)
        self.assertNotIn("先不要這一版", texts)                         # 收進 ▾
        self.assertEqual([t for t, _f in card.update_menu_items()], ["稍後", "先不要這一版", "暫停更新 1 週"])
        card.toggle_notes()
        self.gui._pump(self.root, 3)
        texts.clear()
        walk(card)
        self.assertIn("先不要這一版", texts)                            # 展開：照舊排出來
        self.assertIn("▴ 收起", texts)
        self.assertTrue(any(t.startswith("下載 ") for t in texts))

    def test_dark_header(self):
        self.assertNotEqual(self.gui.THEMES["dark"]["glass"].lower(), "#ffffff")
        self.win.set_theme("dark")
        self.gui._pump(self.root, 4)
        self.assertEqual(self.win.search_entry.cget("bg"), self.gui.THEMES["dark"]["field"])
        self.win.set_theme("light")
        self.gui._pump(self.root, 4)
        self.assertNotEqual(self.win.island.BG.lower(), "#ffffff")              # v0.50.0：比標題列深一點，不是一整塊白
        self.win.set_theme("anime")
        self.gui._pump(self.root, 4)
        self.assertEqual(self.win.island.BG, self.gui.THEMES["anime"]["glass"])

    def test_filters_actions_ghost(self):
        kinds = {b.cget("text"): b.kind for b in self.win.filters.winfo_children() if hasattr(b, "kind")}
        self.assertEqual(kinds.get("◷ 版本紀錄"), "ghost")
        self.assertTrue(self.win.health_btn.cget("text").startswith("♥ 體檢"))


if __name__ == "__main__":
    unittest.main()
