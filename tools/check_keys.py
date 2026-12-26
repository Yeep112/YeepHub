"""發佈公鑰寫在三個地方，要是同一把（v0.64.0，使用者 2026-12-26 20:33）。

  Yeep Hub          docs/apps.json 的 published.signature.pubkey
  LowTempAnalysis   lta/release_key.pub（換金鑰時最先變的是這裡，當作標準）
  Magic Tool        magic/ai/ownerkey.py 的 PUBKEY（v0.113.0 起）

換金鑰時漏改一個地方，那個軟體就會把擁有者的電腦當成一般使用者（AI 只能看、沒有「收更新」）。
只看公鑰（本來就公開），不碰私鑰。

  python tools/check_keys.py --github      讀 GitHub 上的 main 和 pending（雲端測試跑這個）

不一樣 → 印出是哪一個、要改哪裡，結束碼 1。連不上、還沒有那個檔 → 只提醒，不算錯。
"""
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from yeephub import config  # noqa: E402

RAW = "https://raw.githubusercontent.com/{repo}/{branch}/{path}"
COPIES = [("Magic Tool", "Yeep112/MagicTool", "magic/ai/ownerkey.py")]
_HEX = r"([0-9a-fA-F]{64})"


def key_in(path, text):
    """從那個檔的文字找公鑰；找不到 → None。"""
    m = (re.search(r'^PUBKEY\s*=\s*["\']' + _HEX + r'["\']', text, re.M) if path.endswith(".py")
         else re.search(r"^\s*" + _HEX + r"\s*$", text, re.M))
    return m.group(1).lower() if m else None


def fetch(repo, branch, path, timeout=15):
    """→ 文字；沒有那個分支或檔案 → None；連不上 → OSError。"""
    req = urllib.request.Request(RAW.format(repo=repo, branch=branch, path=path), headers={"User-Agent": "YeepHub-check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8-sig")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise OSError(f"HTTP {e.code}")


def places(apps):
    """→ (apps.json 寫的公鑰, [(名字, repo, 檔案)])。第一個是標準。"""
    app = next(a for a in apps if ((a.get("published") or {}).get("signature") or {}).get("pubkey_file"))
    sig = app["published"]["signature"]
    return sig["pubkey"].lower(), [(app["name"], app["repo"], sig["pubkey_file"])] + COPIES


def check(apps, fetcher=fetch, out=print):
    hub, where = places(apps)
    ok = True
    for name, repo, path in where:
        for branch in ("main", "pending"):
            try:
                text = fetcher(repo, branch, path)
            except (OSError, ValueError) as e:
                out(f"… {name}（{branch}）：讀不到（{e}），這次不比")
                continue
            if text is None:
                out(f"… {name}（{branch}）：沒有 {path}，不比")
                continue
            key = key_in(path, text)
            if key == hub:
                out(f"✓ {name}（{branch}）：發佈公鑰和 docs/apps.json 一樣")
            else:
                ok = False
                out(f"✗ {name}（{branch}）的 {path} " + ("找不到公鑰" if key is None else "和 Yeep Hub docs/apps.json 不是同一把")
                    + "。換了金鑰的話，三個地方（lta/release_key.pub、docs/apps.json、magic/ai/ownerkey.py）要一起換")
    return ok


def main(argv):
    if argv != ["--github"]:
        print(__doc__)
        return 2
    return 0 if check(config.load()["apps"]) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
