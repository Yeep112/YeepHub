"""Yeep Hub 裡的 AI 連線：一個只聽 127.0.0.1 的小 HTTP 伺服器（和 LowTempAnalysis 的 lta/ai/bridge.py 同一個做法）。

安全：
  • 預設關閉，你在「🤖 AI」按開啟才開；關掉 Yeep Hub 或按「中斷」就停。
  • 只綁 127.0.0.1（別台電腦連不到），每次開啟產生新的隨機金鑰，存在 Yeep Hub 自己的資料夾（ai_bridge.json）。
  • 不是擁有者的電腦：只能看（工具清單裡也不會出現打開、收更新）。
  • 擁有者的電腦：權限分「只能看 / 可以操作（每次先問）/ 可以操作」；操作都是按 Yeep Hub 原本的按鈕，
    收更新一樣先跳確認視窗、發佈前還要你在收更新視窗按 Y。沒有刪檔、沒有執行任意指令。
"""
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .. import scrub
from . import PERMS, info_path

HEADER = "X-YeepHub-Token"


class Ctx:
    """工具執行時用的環境。main(fn) 在畫面執行緒執行（Tk 只能在主執行緒動）。"""

    def __init__(self, bridge):
        self.bridge = bridge
        self.win = bridge.win

    @property
    def hub(self):
        return self.win.hub

    def main(self, fn, timeout=60):
        return self.bridge.run_on_main(fn, timeout)


class Bridge:
    def __init__(self, win, run_on_main, perm="read", owner=False, data_dir=None, version="", on_event=None,
                 confirm=None):
        self.win = win
        self.run_on_main = run_on_main          # (fn, timeout) -> 結果；由 Yeep Hub 提供
        self.owner = bool(owner)                # 擁有者的電腦嗎（開啟時決定，連線期間不變）
        self.perm = perm if (perm in PERMS and self.owner) else "read"
        self.data_dir = data_dir
        self.version = version
        self.on_event = on_event or (lambda *a: None)
        self.confirm = confirm or (lambda name, args: False)   # 「每次先問」時問你；在畫面執行緒跑
        self.token = secrets.token_urlsafe(24)
        self.httpd = None
        self.thread = None
        self.calls = 0
        self.last_seen = None                   # Claude 最後一次來問的時間（v0.10.0，AI 連線視窗顯示）
        self.last_what = ""

    def set_perm(self, perm):
        """非擁有者永遠只能看。"""
        self.perm = perm if (perm in PERMS and self.owner) else "read"
        return self.perm

    # ---- 開 / 關 ----
    STOP_S = 2.0

    def start(self):
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):          # 不要印到主控台
                pass

            def _send(self, code, obj):
                data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._send(403, {"ok": False, "error": "只接受本機連線"})
                if not secrets.compare_digest(self.headers.get(HEADER, ""), bridge.token):
                    return self._send(403, {"ok": False, "error": "金鑰不對（Yeep Hub 重新開啟過 AI 連線？請重新連線）"})
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    req = json.loads(self.rfile.read(min(n, 1_000_000)).decode("utf-8") or "{}")
                except (ValueError, UnicodeDecodeError):
                    return self._send(400, {"ok": False, "error": "格式錯誤"})
                self._send(200, bridge.handle(req if isinstance(req, dict) else {}))

            def do_GET(self):
                self._send(404, {"ok": False, "error": "請用 MCP 連線（python -m yeephub mcp）"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="yeephub-ai-bridge", daemon=True)
        self.thread.start()
        self._write_info()
        return self.port

    def _write_info(self):
        info = {"port": self.port, "token": self.token, "pid": os.getpid(), "version": self.version,
                "started": time.time()}
        path = info_path(self.data_dir)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(info, f)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)

    def stop(self):
        if self.httpd is not None:
            httpd, self.httpd = self.httpd, None
            try:                                    # 等它停下來最多 STOP_S 秒：那邊剛好在等畫面的話，兩邊會永遠等下去（v0.86.0）
                t = threading.Thread(target=httpd.shutdown, name="yeephub-ai-bridge-stop", daemon=True)
                t.start()
                t.join(self.STOP_S)
                httpd.server_close()
            except Exception:  # noqa: BLE001
                pass
        try:
            from . import read_info
            info = read_info(self.data_dir)
            if info and info.get("token") == self.token:
                os.remove(info_path(self.data_dir))
        except OSError:
            pass

    @property
    def port(self):
        return self.httpd.server_address[1] if self.httpd else None

    # ---- 處理要求 ----
    def handle(self, req):
        from . import tools as TL
        op = req.get("op")
        self.last_seen = time.time()
        self.last_what = str(req.get("tool") or op or "")[:40]
        if op == "hello":
            return {"ok": True, "version": self.version, "perm": self.perm, "owner": self.owner}
        if op == "list":
            return {"ok": True, "tools": TL.specs(self.perm, self.owner)}
        if op != "call":
            return {"ok": False, "error": f"不認得的要求：{op}"}
        name, args = req.get("tool"), req.get("args") or {}
        if not isinstance(args, dict):
            args = {}
        tool = TL.TOOLS.get(name)
        if tool is None:
            return {"ok": False, "error": f"沒有這個工具：{name}"}
        if tool["perm"] == "write":
            if not self.owner:
                self.on_event("denied", name, args, "不是擁有者的電腦")
                return {"ok": False, "error": TL.NOT_OWNER}
            if self.perm == "read":
                self.on_event("denied", name, args, "目前只開放「只能看」")
                return {"ok": False, "error": "使用者只開放「只能看」：這個動作要操作權限。"
                                              "請使用者到 Yeep Hub 標題列的「🤖 AI」改權限。"}
            if self.perm == "ask" and not tool.get("confirms"):
                if not self.run_on_main(lambda: self.confirm(name, args), 300):
                    self.on_event("denied", name, args, "使用者拒絕")
                    return {"ok": False, "error": "使用者拒絕了這個動作。"}
        self.calls += 1
        try:
            content = tool["run"](Ctx(self), args)
            self.on_event("call", name, args, "ok")
            return {"ok": True, "content": content}
        except TL.ToolError as e:
            self.on_event("call", name, args, f"沒有做：{e}")
            return {"ok": False, "error": scrub.text(str(e))}
        except Exception as e:  # noqa: BLE001 — 工具出錯不能讓 Yeep Hub 掛掉
            self.on_event("call", name, args, f"錯誤：{e}")
            return {"ok": False, "error": scrub.text(f"{type(e).__name__}: {e}")}
