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

import json
import os
import re

from . import config, owner, sources
from .net import NetError
from .yeep_core import receivemark as RM

MARK = {"ready": "✓ 可以收", "wait": "… 等雲端", "none": "－ 不用收", "bad": "✗ 不能收", "unknown": "？ 查不到"}


def check(app, net):
    """GitHub 的部分 → (狀態, 說明)。狀態：ready（可以收）/ wait（雲端還在跑，等一下）/ none（沒有待收）/ bad（不能收）
    / unknown（v0.52.0：GitHub 沒回答，例如 403、沒網路 → 不知道能不能收；以前寫成「不能收」，其實那一版沒問題）。"""
    bad_head = default_branch_problem(app, net)
    if bad_head:
        return "bad", bad_head
    try:
        pend = sources.pending(app, net)
    except NetError as e:
        return "unknown", _unread(e)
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
            return "unknown", f"v{ver}：pending 有沒有接在 main 後面查不到——{_unread(e)}"
        if rel not in ("ahead", "identical"):
            return "bad", f"v{ver}：pending 沒有接在 main 後面（{rel}），收更新會停下來；要先接到最新的 main"
        bat = (app.get("owner") or {}).get("receive")
        if bat:
            try:
                net.raw(repo, pend["sha"], bat)
            except NetError as e:
                if e.status not in (None, 404) or e.offline:
                    return "unknown", f"v{ver}：pending 上有沒有 {bat} 查不到——{_unread(e)}"
                return "bad", f"v{ver}：pending 上找不到 {bat}"
    state = pend.get("ci_state")
    text = pend.get("ci_text") or ""
    if state == "success":
        return "ready", f"v{ver}：雲端測試 {text}"
    if state == "no_cloud":
        return "ready", f"v{ver}：{text}"
    return "wait", f"v{ver}：{text or why}"


DOCS_ONLY = re.compile(r"(\.md|/version\.js|(^|/)release\.json)$", re.I)


def really_quiet(files):
    """GitHub compare 的 files → 不是規則、說明、版本號的檔案 [檔名]（空的＝真的只改規則）。
    程式檔只准版本號那幾個數字不一樣（兩個 launcher、Magpie 的版本號寫在程式裡）。看不到內容的（太大、二進位）也列出來。"""
    out = []
    for f in files or []:
        name = str(f.get("filename") or "")
        if DOCS_ONLY.search(name):
            continue
        same = {"+": [], "-": []}
        for ln in str(f.get("patch") or "").splitlines():
            if ln[:1] in same:
                same[ln[0]].append(re.sub(r"\d+([.,]\d+)+", "X", ln[1:]))
        if not same["+"] or same["+"] != same["-"]:
            out.append(name)
    return out


def quiet_note(app, net):
    """標成「只改規則」的版本 → 說明後面加的字（v0.55.0；只有 tools/check_receive.py 用，Yeep Hub 不多查）。不是、查不到 → ""。"""
    try:
        pend = sources.pending(app, net) or {}
        pub = sources.published(app, net) or {}
        if not sources.rules_only(pend, pub.get("version")):
            return ""
        data = net.get_json(f"https://api.github.com/repos/{app['repo']}/compare/main...{pend['sha']}")
    except (NetError, AttributeError, KeyError):
        return ""
    bad = really_quiet(data.get("files"))
    if bad:
        return "\n⚠ worklog 寫「只改規則」，但這些檔案也改了：" + "、".join(bad[:5]) + " → 請那個對話拿掉標題的「（只改規則）」"
    return f"（{sources.QUIET_TEXT}）"


def _unread(e):
    """GitHub 沒回答的白話原因（不放整條網址）。"""
    if getattr(e, "status", None) in (401, 403):
        return f"這裡沒有權限讀這個 repo 的測試結果（GitHub 回應 {e.status}）"
    return re.sub(r"（https?://[^）]*）", "", str(e))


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
    if reason and state in ("ready", "wait", "unknown"):
        return "bad", f"{text}\n但是這台電腦：{reason}"
    return state, text


def parse_pc(text):
    """使用者電腦上的 Yeep Hub 怎麼說（v0.44.0）：AI 連線 `get_state`（JSON）或 `get_pending_summary`（一行一個軟體）的輸出
    → {軟體的 id 或名字: {"version", "can", "why", "failed"}}。failed＝這一版在那台電腦收過、沒收成。看不懂 → ValueError。"""
    text = (text or "").lstrip("\ufeff").strip()
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    rows = {}
    if isinstance(data, dict) and isinstance(data.get("apps"), list):
        for a in data["apps"]:
            if not isinstance(a, dict) or not a.get("id"):
                continue
            p, last = a.get("pending") or {}, a.get("last_receive_failed") or {}
            ver = p.get("version")
            rows[a["id"]] = {"version": ver, "can": bool(p.get("can_receive")), "why": p.get("note") or last.get("reason") or "",
                             "failed": bool(ver and last and str(last.get("version")) == str(ver))}
    else:
        lines = data if isinstance(data, list) else text.splitlines()
        for ln in lines:
            m = PC_LINE.match(str(ln).strip().strip('",'))
            if m:
                rest = m.group("rest") or ""
                why = re.search(r"不能收：(.*?)(?:　上次沒發佈：|$)", rest)
                rows[m.group("name")] = {"version": m.group("ver"), "can": "　可以收" in rest, "why": why.group(1) if why else "",
                                         "failed": "上次沒發佈：" in rest}
    if not rows:
        raise ValueError("看不懂：要是 get_state 或 get_pending_summary 的輸出")
    return rows


PC_LINE = re.compile(r"^(?P<name>[^：]+)：(?:沒有待收(?:，但是.*)?|剛才讀不到 GitHub.*|待收 v(?P<ver>[0-9][^\s（　]*)(?P<rest>.*))$")


def with_pc(remote, app, rows, version=None):
    """GitHub 的結果再加上使用者電腦的狀態（v0.44.0）。同一版在那台電腦收過沒收成 → bad（再收也一樣）。
    那台電腦還沒看到這一版（舊的狀態、還沒檢查）→ 不改結果，只註明。"""
    state, text = remote
    row = rows.get(app["id"]) or rows.get(app["name"])
    if state == "unknown":                     # v0.52.0：這裡讀不到，改說那台電腦查到什麼（它用同一套判斷）；還是算「查不到」，要自己再確認
        if row and row["version"]:
            return state, f"{text}\n你電腦上的 Yeep Hub 查到 v{row['version']}：" + (
                "可以收" if row["can"] else f"不能收{'，' + row['why'] if row['why'] else ''}")
        return state, text
    if state not in ("ready", "wait"):
        return state, text
    if row is None:
        return state, text + "（你電腦上的 Yeep Hub 清單裡還沒有這個軟體：先收 Yeep Hub，或到資料夾雙擊收）"
    ver = version or (re.match(r"v([^：\s]+)：", text) or [None, None])[1]
    if str(row["version"]) != str(ver):
        return state, text + "（你電腦上的 Yeep Hub 還沒看到這一版，會在下次檢查時出現）"
    if not row["can"] and row["failed"]:
        return "bad", f"{text}\n但是你電腦上：{row['why'] or '這一版上次沒收成'}"
    if not row["can"] and row["why"]:
        return state, f"{text}\n你電腦上的卡片寫：{row['why']}"
    return state, text


def apps_with_pending(cfg_apps):
    return [a for a in cfg_apps if (a.get("owner") or {}).get("pending")]
