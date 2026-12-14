"""推 pending 之前的檢查（v0.9.1）：Claude 每次推 Yeep Hub 的 pending 之前跑一次。

    python tools/prepush.py            # 先 git fetch，再檢查；有問題就印 ✗ 並回傳 1（不要推）

檢查兩件事：
1. release.json 的版本號比 GitHub 上 main 的新：main 已經是這一版 = 使用者已經收了（發佈了），要往下一個號碼做
   （2026-12-14：v0.9.0 已經收了，又推了同版號的修正，雲端的「版本要比 main 新」才擋下來）。
2. 現在要推的 commit 接在 GitHub 上最新的 pending 後面（pending 只疊不蓋，multi-chat 規則第 2 條；別的對話剛推了就先 rebase）。
只讀 git，不改任何東西；離線（fetch 失敗）時說一聲、用上次抓到的資料檢查。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def parse_version(v):
    nums = [int(x) for x in re.findall(r"\d+", str(v))[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def _git(root, *args):
    p = subprocess.run(["git", *args], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout.strip()


def version_at(root, ref):
    code, out = _git(root, "show", f"{ref}:release.json")
    if code != 0:
        return None
    try:
        return json.loads(out).get("version")
    except ValueError:
        return None


def check(root=ROOT, fetch=True, log=print):
    """→ 問題清單（空的 = 可以推）。"""
    problems = []
    if fetch and _git(root, "fetch", "-q", "origin")[0] != 0:
        log("（git fetch 失敗：用上次抓到的 GitHub 資料檢查）")
    mine = version_at(root, "HEAD")
    if not mine:
        return ["讀不到這個 commit 的 release.json 版本號"]
    main = version_at(root, "origin/main")
    if main and parse_version(mine) <= parse_version(main):
        problems.append(f"release.json 是 v{mine}，GitHub 上的 main 已經是 v{main}（使用者收過了）："
                        f"改成下一個版本號（例如 v{_next(main)}），release notes 另開一版")
    if _git(root, "rev-parse", "--verify", "-q", "origin/pending")[0] == 0:
        if _git(root, "merge-base", "--is-ancestor", "origin/pending", "HEAD")[0] != 0:
            problems.append("沒有接在 GitHub 上最新的 pending 後面（別的對話剛推了？）：先 git rebase origin/pending，"
                            "重跑受影響的測試再推；永遠不要 --force")
    return problems


def _next(v):
    a, b, c = parse_version(v)
    return f"{a}.{b}.{c + 1}"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    problems = check(fetch="--no-fetch" not in argv)
    if problems:
        for p in problems:
            print(f"✗ {p}")
        return 1
    print("✓ 可以推 pending")
    return 0


if __name__ == "__main__":
    sys.exit(main())
