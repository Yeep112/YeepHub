"""MCP 伺服器（stdio）：`python -m yeephub mcp`（和 LowTempAnalysis 的 `python -m lta mcp` 同一個做法）。

Claude Desktop / Claude Code 用 MCP 啟動這個程式；它把 AI 的要求轉給「已經開著、而且你按了開啟 AI 連線」的 Yeep Hub。
Yeep Hub 沒開、或沒開 AI 連線時，每個工具都回傳說明（請你打開），不會自己去讀資料。

協定：一行一個 JSON-RPC 2.0 訊息（MCP stdio transport）。只用標準函式庫。
"""
import json
import os
import sys
import urllib.error
import urllib.request

PROTOCOL = "2025-06-18"
INSTRUCTIONS = (
    "這是使用者自己的 Yeep Hub（Windows / Mac 的 Tkinter 程式）：Yeep 各軟體（Tallomi、Magic Tool、LowTempAnalysis、"
    "Magpie…）的入口，看版本、更新、打開軟體。先用 get_state 了解目前畫面再回答；連不上或想知道設定時用 get_connection。"
    "收更新、打開軟體只有擁有者本人的電腦能用，而且要使用者開放；收更新一定會跳確認視窗，發佈前要使用者自己按 Y，"
    "AI 不能代替。其他人的電腦上 AI 只能看、回答問題、給建議。"
    "名字是 lta__ 開頭的工具是轉給開著的 LowTempAnalysis 的、mt__ 開頭的是轉給開著的 Magic Tool 的"
    "（只轉只能看的工具；要修改請用那個軟體自己的連線）。")


# ---- 一個 AI 連線看全部（v0.17.0）：把其他開著的 Yeep 軟體「只能看」的工具也列出來，轉過去 ----
# 只轉對方標了 annotations.readOnlyHint = true 的工具；呼叫時再問一次對方的清單確認（對方改了也不會漏掉）。
PEERS = (
    {"id": "lowtempanalysis", "name": "LowTempAnalysis", "prefix": "lta__", "header": "X-LTA-Token",
     "folder": "LowTempAnalysis", "env": "YEEP_PEER_LTA_INFO"},
    # Magic Tool（v0.24.0）：它的 AI 連線是一行 JSON 的本機連線（不是 HTTP），連線資訊檔是 ai_link.json；
    # Linux 放在 ~/.magictool（和 Magic Tool 的 core/settings.data_dir 一樣）。要 Magic Tool v0.75.0 起才答得出工具清單。
    {"id": "magictool", "name": "Magic Tool", "prefix": "mt__", "proto": "line", "file": "ai_link.json",
     "folder": "MagicTool", "unix_dir": ".magictool", "env": "YEEP_PEER_MT_INFO"},
)


def peer_info_path(peer, env=None, platform=None, home=None):
    """對方軟體的 AI 連線資訊檔（它開了 AI 連線才有）。環境變數可以指到別處（測試用）。"""
    env = os.environ if env is None else env
    if env.get(peer["env"]):
        return env[peer["env"]]
    home = home or os.path.expanduser("~")
    if env.get("LOCALAPPDATA"):
        base = os.path.join(env["LOCALAPPDATA"], peer["folder"])
    elif (platform or sys.platform) == "darwin":
        base = os.path.join(home, "Library", "Application Support", peer["folder"])
    elif peer.get("unix_dir"):
        base = os.path.join(home, peer["unix_dir"])
    else:
        base = os.path.join(home, ".local", "share", peer["folder"])
    return os.path.join(base, peer.get("file") or "ai_bridge.json")


LINE_MAX = 64 << 20          # Magic Tool 回覆（含截圖）最多 64 MB


def _peer_line(peer, info, req, timeout):
    """Magic Tool 的連線：送一行 {"token", "op"…}，收一行 {"ok", "result"|"error"}；換成和 HTTP 那種一樣的回覆。"""
    import socket
    msg = dict(req, token=str(info.get("token", "")))
    if req.get("op") == "call":
        msg["content"] = True              # 請 Magic Tool 直接回 MCP 的 content（文字、截圖）
    try:
        s = socket.create_connection(("127.0.0.1", int(info["port"])), timeout=min(3.0, timeout))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    try:
        with s:
            s.settimeout(timeout)
            s.sendall(json.dumps(msg, ensure_ascii=False).encode("utf-8") + b"\n")
            buf = bytearray()
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                i = chunk.find(b"\n")
                if i >= 0:
                    buf += chunk[:i]
                    break
                buf += chunk
                if len(buf) > LINE_MAX:
                    return None
        rep = json.loads(bytes(buf).decode("utf-8")) if buf else None
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(rep, dict):
        return None
    if not rep.get("ok"):
        return {"ok": False, "error": str(rep.get("error") or "")}
    res = rep.get("result")
    if req.get("op") == "list":
        return {"ok": True, "tools": res if isinstance(res, list) else []}
    return {"ok": True, "content": res if isinstance(res, list) else
            [{"type": "text", "text": res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)}]}


def _peer_post(peer, req, timeout=30):
    """送到對方的 AI 連線；對方沒開 → None。"""
    if peer.get("proto") == "line":
        try:
            with open(peer_info_path(peer), encoding="utf-8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            return None
        return _peer_line(peer, info if isinstance(info, dict) else {}, req, timeout)
    try:
        with open(peer_info_path(peer), encoding="utf-8") as f:
            info = json.load(f)
        port = int(info["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    data = json.dumps(req, ensure_ascii=False).encode("utf-8")
    r = urllib.request.Request(f"http://127.0.0.1:{port}/", data=data, method="POST",
                               headers={"Content-Type": "application/json", peer["header"]: str(info.get("token", ""))})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(r, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return None
    except (urllib.error.URLError, OSError, ValueError):
        return None


def peer_tools(peer, timeout=5):
    """對方「只能看」的工具（名字前面加 prefix），對方沒開就是 []。"""
    res = _peer_post(peer, {"op": "list"}, timeout=timeout)
    out = []
    for t in (res or {}).get("tools") or []:
        if not isinstance(t, dict) or not (t.get("annotations") or {}).get("readOnlyHint") is True:
            continue
        name = str(t.get("name") or "")
        if not name:
            continue
        out.append({"name": peer["prefix"] + name, "description": f"（{peer['name']}，只能看）" + str(t.get("description") or ""),
                    "inputSchema": t.get("inputSchema") or {"type": "object", "properties": {}},
                    "annotations": {"readOnlyHint": True}})
    return out


def peer_call(name, args):
    """lta__xxx → 轉給 LowTempAnalysis 的 xxx（mt__xxx → Magic Tool）。不是只能看的、對方沒開 → 說明（isError）。"""
    for peer in PEERS:
        if not name.startswith(peer["prefix"]):
            continue
        real = name[len(peer["prefix"]):]
        allowed = {t["name"] for t in peer_tools(peer)}
        if name not in allowed:
            return {"content": [{"type": "text", "text": f"{peer['name']} 沒有開 AI 連線，或 {real} 不是只能看的工具："
                                                         f"Yeep Hub 只轉只能看的（要修改請用 {peer['name']} 自己的連線）。"}],
                    "isError": True}
        res = _peer_post(peer, {"op": "call", "tool": real, "args": args or {}}, timeout=300)
        if res and res.get("ok"):
            return {"content": res.get("content") or [{"type": "text", "text": "完成"}], "isError": False}
        return {"content": [{"type": "text", "text": (res or {}).get("error") or f"{peer['name']} 沒有回應"}],
                "isError": True}
    return None


HUB_OFF = "Yeep Hub 現在沒有開著。請使用者打開 Yeep Hub（開著以後按 ✕ 只是藏到背景，不用關）。"
AI_OFF = ("Yeep Hub 開著，但 AI 連線沒有開。請使用者在 Yeep Hub 標題列按「AI」→「開啟」；"
          "想要以後都自動開：「⋯」→「AI 連線跟著 Yeep Hub 一起開」。Yeep Hub 上面已經跳了一行提醒。")
_asked = {"t": 0.0}
ASK_EVERY_S = 600


def hub_status(data_dir=None, ask=False):
    """連不上 AI 連線時分清楚是哪一種（v0.15.0）："off" Yeep Hub 沒開、"no_ai" 開著但 AI 連線沒開。
    看的是「只開一個」的紀錄（instance.json：pid 還活著、連得上、金鑰對）。ask=True：順便請開著的 Yeep Hub
    提醒使用者「Claude 想連線」（最多十分鐘一次；按不按開啟是使用者的事，AI 不能自己開）。"""
    import time
    from .. import config, instance
    from ..yeep_core import receivemark as RM
    data_dir = data_dir or config.data_dir()
    action = "ping"
    if ask and time.time() - _asked["t"] > ASK_EVERY_S:
        action = "ai_ask"
    try:
        alive = instance.hand_over(data_dir, action, pid_alive=RM.pid_alive)
        if not alive and action != "ping":          # 舊版的 Yeep Hub 不認得 ai_ask：改用 ping 看開著沒
            alive = instance.hand_over(data_dir, "ping", pid_alive=RM.pid_alive)
        elif alive and action == "ai_ask":
            _asked["t"] = time.time()
    except Exception:  # noqa: BLE001
        alive = False
    return "no_ai" if alive else "off"


def why_not_connected(data_dir=None, ask=True):
    return AI_OFF if hub_status(data_dir, ask=ask) == "no_ai" else HUB_OFF


def _offline_hub():
    """Yeep Hub 沒開時讀這台電腦上次存的資料用的 Hub：不連網、不存檔（免得和開著的 Yeep Hub 搶同一個 state.json）。"""
    from ..hub import Hub
    hub = Hub()
    hub.store.save = lambda *a, **k: None
    hub.marks = False
    return hub


def offline_call(name, args, data_dir=None, hub=None):
    """連不上時：只看的工具改讀這台電腦存的資料，前面註明是哪種情況、資料是什麼時候的。不能離線做的 → None。"""
    import time
    from . import tools as TL
    status = hub_status(data_dir, ask=True)
    head = AI_OFF if status == "no_ai" else HUB_OFF
    if name == "get_connection":
        from .. import __version__
        return TL._text({"hub_running": status == "no_ai", "ai_connection": False, "files_version": __version__,
                         "next_step": head})
    if name not in TL.OFFLINE_OK:
        return None
    try:
        hub = hub or _offline_hub()
        content = TL.run_offline(name, args, hub)
        checked = [hub.store.get_cache(a["id"], "published")[1] for a in hub.apps()]
        last = max([t for t in checked if t] or [0])
    except Exception:  # noqa: BLE001 — 讀不到就照舊只說明
        return None
    when = time.strftime("%m/%d %H:%M", time.localtime(last)) if last else "不知道什麼時候"
    note = (head + f"\n下面是這台電腦上次存的資料（上次檢查更新：{when}），不是即時的；"
            "「正在做什麼」、按鈕能不能按這些看不到。")
    return [{"type": "text", "text": note}] + list(content)


def _bridge(req, timeout=120):
    from . import read_info
    from .bridge import HEADER
    info = read_info()
    if not info:
        raise ConnectionError("")
    data = json.dumps(req, ensure_ascii=False).encode("utf-8")
    r = urllib.request.Request(f"http://127.0.0.1:{int(info['port'])}/", data=data, method="POST",
                               headers={"Content-Type": "application/json", HEADER: info.get("token", "")})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # 本機連線不走代理伺服器
    try:
        with opener.open(r, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return {"ok": False, "error": f"HTTP {e.code}"}
    except (urllib.error.URLError, OSError) as e:
        raise ConnectionError("")


def _tools_list():
    from . import tools as TL
    own = None
    try:
        res = _bridge({"op": "list"}, timeout=5)
        if res.get("ok"):
            own = res["tools"]
    except ConnectionError:
        pass
    if own is None:
        own = TL.specs("read", False)            # Yeep Hub 沒開：先列只看的工具，呼叫時再說明
    peers = []
    for peer in PEERS:                           # 其他開著的軟體只能看的工具（v0.17.0）
        peers += peer_tools(peer)
    return list(own) + peers


def _call(name, args):
    hit = peer_call(str(name or ""), args)
    if hit is not None:
        return hit
    try:
        res = _bridge({"op": "call", "tool": name, "args": args or {}}, timeout=660)
    except ConnectionError:
        content = offline_call(name, args)
        if content is not None:                  # 只看的：讀上次存的資料回答，並說清楚不是即時的
            return {"content": content, "isError": False}
        return {"content": [{"type": "text", "text": why_not_connected(ask=False)}], "isError": True}
    if res.get("ok"):
        return {"content": res.get("content") or [{"type": "text", "text": "完成"}], "isError": False}
    return {"content": [{"type": "text", "text": res.get("error") or "失敗"}], "isError": True}


def handle(msg):
    """一個 JSON-RPC 訊息 → 回應（通知回傳 None）。"""
    mid = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}
    if mid is None:                              # notifications/initialized 等通知：不用回
        return None
    try:
        if method == "initialize":
            from .. import __version__
            from . import SERVER_NAME
            result = {"protocolVersion": params.get("protocolVersion") or PROTOCOL,
                      "capabilities": {"tools": {"listChanged": False}},
                      "serverInfo": {"name": SERVER_NAME, "title": "Yeep Hub", "version": __version__},
                      "instructions": INSTRUCTIONS}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": _tools_list()}
        elif method == "tools/call":
            result = _call(params.get("name"), params.get("arguments"))
        elif method in ("resources/list", "prompts/list"):
            result = {method.split("/")[0]: []}
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"不支援：{method}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    except Exception as e:  # noqa: BLE001
        from .. import scrub
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": scrub.text(f"{type(e).__name__}: {e}")}}


def main(stdin=None, stdout=None):
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    for raw in stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            out = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            if isinstance(msg, list):
                outs = [o for o in (handle(m) for m in msg if isinstance(m, dict)) if o]
                out = outs or None
            else:
                out = handle(msg) if isinstance(msg, dict) else None
        if out is not None:
            stdout.write(json.dumps(out, ensure_ascii=False).encode("utf-8") + b"\n")
            stdout.flush()
    return 0


# ---- 設定 Claude ----
def server_command():
    """給 Claude Desktop / Claude Code 的啟動指令：(python 執行檔, 參數, 環境變數)。"""
    from .. import ROOT
    exe = sys.executable
    base = os.path.basename(exe).lower()
    if base.startswith("pythonw"):               # stdio 要用有主控台的 python.exe
        cand = os.path.join(os.path.dirname(exe), base.replace("pythonw", "python"))
        if os.path.exists(cand):
            exe = cand
    return exe, ["-m", "yeephub", "mcp"], {"PYTHONPATH": ROOT, "PYTHONIOENCODING": "utf-8"}


def desktop_config_path():
    """Claude Desktop 主要的設定檔（v0.10.0 起由 yeep-core mcpconfig 找；Store 版的位置也找）。"""
    from ..yeep_core import mcpconfig as MC
    return MC.config_path()


def desktop_entry():
    exe, args, env = server_command()
    return {"command": exe, "args": args, "env": env}


def add_to_desktop_config(path=None):
    """把 Yeep Hub 加進 Claude Desktop 的設定檔（只動 yeep-hub 那一項；改之前先備份 .bak；寫完再讀一次確認）。
    回傳設定檔路徑（寫了好幾份時回傳第一份）。只有你在「AI 連線」按「加進 Claude Desktop」時才會做。
    Claude Desktop 開著的時候會把設定存回去、蓋掉這一項（v0.10.0）：先確認它關著是呼叫的人（畫面）的事。"""
    from ..yeep_core import mcpconfig as MC
    from . import SERVER_NAME
    done = MC.add_server(SERVER_NAME, desktop_entry(), path=path)
    return done[0]


def desktop_has_us(path=None, exact=False):
    """Claude Desktop 的設定裡還有沒有 Yeep Hub（exact：連指令都要跟現在的一樣）。"""
    from ..yeep_core import mcpconfig as MC
    from . import SERVER_NAME
    return MC.has_server(SERVER_NAME, desktop_entry() if exact else None, path=path)


def claude_code_command():
    from . import SERVER_NAME
    exe, args, env = server_command()
    envs = " ".join(f'-e {k}="{v}"' for k, v in env.items())
    return f'claude mcp add {SERVER_NAME} {envs} -- "{exe}" {" ".join(args)}'
