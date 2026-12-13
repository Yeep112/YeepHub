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
    "Magpie…）的入口，看版本、更新、打開軟體。先用 get_state 了解目前畫面再回答。"
    "收更新、打開軟體只有擁有者本人的電腦能用，而且要使用者開放；收更新一定會跳確認視窗，發佈前要使用者自己按 Y，"
    "AI 不能代替。其他人的電腦上 AI 只能看、回答問題、給建議。")


def _bridge(req, timeout=120):
    from . import read_info
    from .bridge import HEADER
    info = read_info()
    if not info:
        raise ConnectionError("Yeep Hub 沒有開啟 AI 連線：請使用者打開 Yeep Hub → 標題列「🤖 AI」→ 開啟。")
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
        raise ConnectionError(f"連不到 Yeep Hub（{e}）：Yeep Hub 可能已經關掉，或 AI 連線被中斷了。"
                              "請使用者重新打開 Yeep Hub 並在「🤖 AI」開啟。")


def _tools_list():
    from . import tools as TL
    try:
        res = _bridge({"op": "list"}, timeout=5)
        if res.get("ok"):
            return res["tools"]
    except ConnectionError:
        pass
    return TL.specs("read", False)              # Yeep Hub 沒開：先列只看的工具，呼叫時再說明


def _call(name, args):
    try:
        res = _bridge({"op": "call", "tool": name, "args": args or {}}, timeout=660)
    except ConnectionError as e:
        return {"content": [{"type": "text", "text": str(e)}], "isError": True}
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
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": f"{type(e).__name__}: {e}"}}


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
    if sys.platform.startswith("win"):
        return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Claude", "claude_desktop_config.json")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Claude/claude_desktop_config.json")
    return os.path.expanduser("~/.config/Claude/claude_desktop_config.json")


def desktop_entry():
    exe, args, env = server_command()
    return {"command": exe, "args": args, "env": env}


def add_to_desktop_config(path=None):
    """把 Yeep Hub 加進 Claude Desktop 的設定檔（保留其他設定；改之前先備份 .bak）。回傳設定檔路徑。
    只有你在「🤖 AI」按「加進 Claude Desktop」時才會做。"""
    import shutil
    from . import SERVER_NAME
    path = path or desktop_config_path()
    cfg = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            text = f.read().strip()
        cfg = json.loads(text) if text else {}
        shutil.copy2(path, path + ".bak")
    cfg.setdefault("mcpServers", {})[SERVER_NAME] = desktop_entry()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return path


def claude_code_command():
    from . import SERVER_NAME
    exe, args, env = server_command()
    envs = " ".join(f'-e {k}="{v}"' for k, v in env.items())
    return f'claude mcp add {SERVER_NAME} {envs} -- "{exe}" {" ".join(args)}'
