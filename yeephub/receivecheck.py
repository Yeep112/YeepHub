"""收更新前檢查（v0.9.1）：Yeep Hub 上的「收更新」對每個軟體現在真的能用嗎？

兩個地方用同一套判斷：
- Claude 在雲端跑 `python tools/check_receive.py`（只看 GitHub）；
- 使用者在 Yeep Hub「⋯」→「收更新前檢查」（GitHub ＋ 這台電腦：卡片上有沒有收更新按鈕、另一邊是不是正在收）。
  （2026-12-14：雲端說 Tallomi 可以收，但這台電腦的卡片上根本沒有收更新按鈕——只看 GitHub 看不出來。）

GitHub 的部分（和卡片上的收更新按鈕一樣：sources.pending、owner.can_receive）：
  1. pending 上的版本號讀得到，而且比 main 上的新（已經發佈過 → 不用收）
  2. 雲端測試：全部通過才算「可以收」；還在跑 → 等；沒過 → 不能收
  3. pending 接在 main 後面（GitHub compare：ahead）；分岔了收更新會停下來
  4. pending 上有收更新的 bat（Yeep Hub 按收更新就是跑這個）
  0. （v0.27.0）repo 的預設分支要是 main：不是的話網頁、下載 ZIP、新的 clone 都會拿到還沒簽章的 pending
     （2026-12-20 YeepHub 的預設分支被設成 pending，只看上面四項看不出來）。讀不到就跳過這一項。
  Tallomi 的 pending 是更新包（update.json），只看 1、2。
這台電腦的部分（local_reason）：開發資料夾在不在、是不是 git 副本（Tallomi 不用）、收更新 bat、簽章金鑰、另一邊正在收。
只讀，不改任何東西。
"""
from __future__ import annotations

import os

from . import config, owner, sources
from .net import NetError
from .yeep_core import receivemark as RM

MARK = {"ready": "✓ 可以收", "wait": "… 等雲端", "none": "－ 不用收", "bad": "✗ 不能收"}


def check(app, net):
    """GitHub 的部分 → (狀態, 說明)。狀態：ready（可以收）/ wait（雲端還在跑，等一下）/ none（沒有待收）/ bad（不能收）。"""
    bad_head = default_branch_problem(app, net)
    if bad_head:
        return "bad", bad_head
    try:
        pend = sources.pending(app, net)
    except NetError as e:
        return "bad", f"讀不到 GitHub：{e}"
    if not pend:
        return "none", "沒有待收的版本"
    ver = pend.get("version") or "?"
    if pend.get("same_as_main"):
        return "none", f"v{ver} 已經發佈過了"
    ok, why = owner.can_receive(pend)
    if not ok:
        return "bad", f"v{ver}：{why}"
    spec = (app.get("owner") or {}).get("pending") or {}
    if spec.get("kind") == "branch":
        repo = app["repo"]
        try:
            rel = net.compare(repo, "main", pend["sha"])
        except NetError as e:
            return "bad", f"v{ver}：問不到 pending 和 main 的關係（{e}）"
        if rel not in ("ahead", "identical"):
            return "bad", f"v{ver}：pending 沒有接在 main 後面（{rel}），收更新會停下來；要先接到最新的 main"
        bat = (app.get("owner") or {}).get("receive")
        if bat:
            try:
                net.raw(repo, pend["sha"], bat)
            except NetError:
                return "bad", f"v{ver}：pending 上找不到 {bat}"
    state = pend.get("ci_state")
    text = pend.get("ci_text") or ""
    if state == "success":
        return "ready", f"v{ver}：雲端測試 {text}"
    if state == "no_cloud":
        return "ready", f"v{ver}：{text}"
    return "wait", f"v{ver}：{text or why}"


def default_branch_problem(app, net):
    """預設分支不是 main → 說明（v0.27.0）；是 main、讀不到（沒網路、私人 repo、假的 Net）→ None。只讀。"""
    spec = (app.get("owner") or {}).get("pending") or {}
    if spec.get("kind") != "branch" or not app.get("repo"):
        return None
    get = getattr(net, "default_branch", None)
    if get is None:
        return None
    try:
        head = get(app["repo"])
    except NetError:
        return None
    if head and head != "main":
        return (f"GitHub 上的預設分支是「{head}」，不是 main：網頁、下載 ZIP、新的 clone 都會拿到還沒簽章的版本。"
                f"到 repo 的 Settings → General → Default branch 按 ⇄ 改成 main")
    return None


def local_reason(app, exists=os.path.exists, marks=True):
    """這台電腦的部分 → 卡片上為什麼沒有收更新／現在不能按（可以收 → None）。"""
    own = app.get("owner") or {}
    clone = config.expand(own.get("clone", ""))
    if not clone or not exists(clone):
        return f"這台電腦沒有開發資料夾（{clone or '沒設定'}）"
    if not owner.dev_folder_ok(app, clone, exists):
        return f"{clone} 不是用 GitHub Desktop Clone 的（沒有 .git）"
    bat = os.path.join(clone, own.get("receive", "收更新.bat"))
    if not exists(bat):
        return f"找不到收更新：{bat}"
    key = own.get("signing_key")
    if key and not exists(config.expand(key)):
        return f"找不到發佈金鑰：{config.expand(key)}"
    busy = RM.busy(clone) if marks else None
    if busy:
        return RM.describe(busy) + "：等它跑完再收"
    return None


def combine(remote, reason):
    """GitHub 和這台電腦合起來 → (狀態, 說明)。GitHub 說可以收、這台電腦卻收不了 → bad。"""
    state, text = remote
    if reason and state in ("ready", "wait"):
        return "bad", f"{text}\n但是這台電腦：{reason}"
    return state, text


def apps_with_pending(cfg_apps):
    return [a for a in cfg_apps if (a.get("owner") or {}).get("pending")]
