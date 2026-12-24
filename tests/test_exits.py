"""資料從哪裡出得去（v0.59.0）：會連網的檔案、連到哪些網址，都要先登記；多一個就擋下來。說明在 docs/隱私.md。"""
import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "yeephub")

NETWORK = {"net.py": "連 GitHub，只下載",
           "instance.py": "同一台電腦只開一個（127.0.0.1）",
           "ai/bridge.py": "AI 連線（只聽 127.0.0.1）",
           "ai/mcp_server.py": "AI 連線的另一頭，和開著的 LowTempAnalysis、Magic Tool（127.0.0.1）",
           "yeep_core/netstate.py": "看有沒有網路",
           "yeep_core/updater_base.py": "從 yeep-core 複製來的，下載更新"}
MODULES = {"socket", "ssl", "http", "urllib.request", "ftplib", "smtplib", "imaplib", "poplib", "telnetlib", "xmlrpc", "socketserver", "asyncio"}
HOSTS = {"api.github.com", "raw.githubusercontent.com", "codeload.github.com", "github.com", "127.0.0.1",
         "yeep112.github.io", "www.apple.com", "example.invalid"}          # 後三個：網站連結、Mac 設定檔的格式宣告、示範資料


def sources():
    for base, dirs, names in os.walk(PKG):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for n in sorted(names):
            if n.endswith(".py"):
                p = os.path.join(base, n)
                with open(p, encoding="utf-8") as f:
                    yield os.path.relpath(p, PKG).replace(os.sep, "/"), f.read()


def imports(text):
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module
            for a in node.names:
                yield f"{node.module}.{a.name}"


class ExitsTest(unittest.TestCase):
    def test_only_known_files_can_use_the_network(self):
        got = {name for name, text in sources()
               if any(m == k or m.startswith(k + ".") for m in imports(text) for k in MODULES)}
        self.assertEqual(got, set(NETWORK), "登記的和真的不一樣（多了會連網的檔案：先看 docs/隱私.md 最後一節）")

    def test_github_is_download_only(self):
        """urllib 的要求有 data 或 method 才會是上傳；net.py 一個都沒有。"""
        with open(os.path.join(PKG, "net.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                 and getattr(n.func, "attr", getattr(n.func, "id", "")) in ("Request", "urlopen")]
        self.assertTrue(calls)
        for c in calls:
            self.assertEqual(len(c.args), 1, ast.dump(c))                 # 第二個位置就是 data
            self.assertEqual({k.arg for k in c.keywords} - {"headers", "timeout"}, set())

    def test_only_known_hosts(self):
        got = set()
        for name, text in sources():
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    got |= {h.lower() for h in re.findall(r"https?://([A-Za-z0-9.-]+\.[A-Za-z0-9-]+)", node.value)}
        self.assertEqual(got - HOSTS, set(), "多了網址：先看 docs/隱私.md 最後一節")


if __name__ == "__main__":
    unittest.main()
