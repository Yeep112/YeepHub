"""一直在背景開著（v0.10.0，使用者 2026-12-14「yeephub 改成可以一直在背景執行 不用關」）：同一台電腦只開一個 Yeep Hub。

按視窗的 ✕ 不會結束，只是縮到工作列（或藏起來）；再從捷徑、工作列釘選、開始功能表打開時，
不會多開一個，而是叫已經開著的那個出來（`--open <id>` 也交給它開）。

做法：開著的 Yeep Hub 只聽 127.0.0.1 一個隨機的埠，位置和一次性的金鑰寫在資料夾的 `instance.json`；
新開的那個讀到、連得上、金鑰對 → 把要做的事（show / open）交過去就結束。對不上（當掉留下的舊檔）就自己開。
只接受這台電腦、帶對金鑰的一行 JSON；能做的事只有「叫出視窗」「打開某個軟體（跟按卡片的開啟一樣）」。
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import threading
import time

FILE = "instance.json"
ACTIONS = ("show", "open", "ping", "ai_ask")   # ping：開機的那一次看到已經開著就什麼都不做
#                                               ai_ask（v0.15.0）：AI 連線沒開時 Claude 想連進來 → 只提醒使用者，開不開是他的事
TIMEOUT = 2.0


def _path(data_dir):
    return os.path.join(data_dir, FILE)


def _read(data_dir):
    try:
        with open(_path(data_dir), encoding="utf-8") as f:
            info = json.load(f)
        return info if isinstance(info, dict) else None
    except (OSError, ValueError):
        return None


def hand_over(data_dir, action="show", arg=None, pid_alive=None):
    """已經有一個 Yeep Hub 開著 → 把 action 交給它、回傳 True（這個就不用開了）；沒有 → False。"""
    info = _read(data_dir)
    if not info or action not in ACTIONS:
        return False
    if pid_alive is not None and not pid_alive(info.get("pid")):
        return False
    try:
        with socket.create_connection(("127.0.0.1", int(info.get("port", 0))), timeout=TIMEOUT) as s:
            s.sendall((json.dumps({"token": info.get("token"), "action": action, "arg": arg}) + "\n").encode("utf-8"))
            s.settimeout(TIMEOUT)
            reply = s.recv(64)
        return reply.startswith(b"ok")
    except (OSError, ValueError, TypeError):
        return False


class Server:
    """開著的 Yeep Hub 這邊：收到 show / open 就呼叫 on_action(action, arg)（從背景執行緒，畫面那邊自己排回主執行緒）。"""

    def __init__(self, data_dir, on_action):
        self.data_dir, self.on_action = data_dir, on_action
        self.token = secrets.token_urlsafe(18)
        self.sock = None
        self.thread = None
        self._stop = False

    def start(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))
        s.listen(4)
        s.settimeout(0.5)
        self.sock = s
        os.makedirs(self.data_dir, exist_ok=True)
        tmp = _path(self.data_dir) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "port": s.getsockname()[1], "token": self.token}, f)
        os.replace(tmp, _path(self.data_dir))
        self.thread = threading.Thread(target=self._loop, name="yeephub-instance", daemon=True)
        self.thread.start()
        return self

    @property
    def port(self):
        return self.sock.getsockname()[1] if self.sock else None

    def _loop(self):
        bad = 0
        while not self._stop:
            try:
                conn, _addr = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:                              # 對方連到一半就斷、電腦剛醒來（v0.86.0）：以前從此不再聽，點捷徑就會多開一個
                bad += 1
                if self._stop or bad > 200 or self.sock.fileno() < 0:
                    break
                time.sleep(0.1)
                continue
            bad = 0
            with conn:
                try:
                    conn.settimeout(TIMEOUT)
                    data = b""
                    while b"\n" not in data and len(data) < 4096:
                        chunk = conn.recv(1024)
                        if not chunk:
                            break
                        data += chunk
                    msg = json.loads(data.decode("utf-8").strip() or "{}")
                    ok = (isinstance(msg, dict) and msg.get("token") == self.token and msg.get("action") in ACTIONS)
                    conn.sendall(b"ok\n" if ok else b"no\n")
                    if ok and msg["action"] != "ping":
                        arg = msg.get("arg")
                        self.on_action(msg["action"], str(arg)[:80] if arg is not None else None)
                except (OSError, ValueError):
                    pass

    def stop(self):
        """真的結束時：不再接、刪掉 instance.json（只刪自己寫的）。"""
        self._stop = True
        try:
            if self.sock is not None:
                self.sock.close()
        except OSError:
            pass
        info = _read(self.data_dir)
        if info and info.get("token") == self.token:
            try:
                os.remove(_path(self.data_dir))
            except OSError:
                pass
