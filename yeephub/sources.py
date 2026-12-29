"""每個軟體「已經發佈的版本」和（擁有者）「Claude 準備好、還沒收的版本」。

發佈方式（apps.json 的 published.kind）：
  main_release_json   main 上的 release.json（Magic Tool、LowTempAnalysis、Magpie、Yeep Hub 自己）。
                      main 只有收更新.bat 發佈過的版本，所以 main = 已發佈。下載固定在那個 commit 的 zip。
  github_release      GitHub Releases（兩個 launcher）：最新一個正式 Release 的 zip；GitHub 給的 SHA-256 拿來驗證。
  tallomi_manifest    Tallomi 網站上的 manifest.json：只顯示版本和說明，下載／安裝在 Tallomi 自己的網站做。

待收的版本（apps.json 的 owner.pending.kind）：
  branch              repo 的 pending 分支：版本號從 version_from 指定的檔案讀，雲端測試看 GitHub 的 check-runs
  tallomi_update_json Yeep112/tallomi 的 pending 分支上的 update.json（版本、ci.result）
"""
from __future__ import annotations

import json
import re

from .net import NetError, summarize_runs
from .yeep_core import updater_base as UB

CODELOAD = "https://codeload.github.com"
ZIP_RATIO = 0.45          # 原始碼 zip 大約是解壓後的 45%（只用來估計，畫面上會寫「約」）


def version_tuple(v):
    return UB.parse_version(v)


def newer(a, b):
    """a 比 b 新？（b 是空的 → True）"""
    if not a:
        return False
    if not b:
        return True
    return UB.parse_version(a) > UB.parse_version(b)


def notes_between(pub, installed):
    """這台電腦的版本 → 最新版之間每一版改了什麼（v0.16.0，「更新前先看改了什麼」）：[(版本, 日期, [說明…])]，新的在前。
    只有最新一版、或不知道這台電腦是哪一版 → 只有最新那一版。history 是 [[版本, 日期, [說明]]]。"""
    pub = pub or {}
    out = [(str(pub.get("version") or ""), pub.get("date") or "", list(pub.get("notes") or []))]
    if not installed:
        return out
    for row in pub.get("history") or []:
        try:
            ver, date, notes = row[0], row[1], row[2]
        except (TypeError, IndexError, KeyError):
            continue
        if not ver or not newer(ver, installed):
            break
        out.append((str(ver), date or "", list(notes or [])))
    return out


# 這幾個字開頭的說明，冒號前面不是重點（「修正：…」的重點在後面）
_NOT_A_LEAD = ("修正", "修好", "新功能", "新的", "新增", "改進", "改善", "改變", "優化", "內部", "其他", "另外", "電腦", "手機", "網站", "注意")


def _kind_only(head):
    """冒號前面只是「修正」「改善（依你 12/13 的想法）」這種種類，重點在後面。"""
    return re.sub(r"（[^）]*）", "", head).strip() in _NOT_A_LEAD


def _marks(s):
    """一條說明裡可以斷開的地方：[(第幾個字, 標點)]。引號、括號裡面不算；「（補充）」後面接標點或結束的，記開頭那個括號和它後面的位置。"""
    out, stack = [], []
    for i, ch in enumerate(s):
        if ch in "「（(":
            stack.append(i)
        elif ch in "」）)" and stack:
            at = stack.pop()
            if not stack and s[at] == "（" and (i + 1 == len(s) or s[i + 1] in "，。；："):
                out.append((at, "（", i + 1))
        elif not stack and ch in "，：。；":
            out.append((i, ch, i + 1))
    return sorted(out)


def _half(clause):
    """只說了一半的一段（「開著微分時」「如果電腦很慢」）：不能停在這裡。"""
    return clause.endswith(("時", "時候", "後", "的話")) or clause.startswith(("如果", "因為", "雖然"))


def _join(text, room):
    """照逗號一段一段接，放得下就接；第一段就太長、或停下來只說了一半的，斷在頓號、後面寫「…」。"""
    out, was = "", 0
    for i in [i for i, ch, _e in _marks(text) if ch == "，"] + [len(text)]:
        if i > room:
            break
        if not _half(text[was:i].strip("，")) or i == len(text):
            out = text[:i]
        was = i
    if out:
        return out
    cut = text[:room].rfind("、")
    return text[:cut if cut >= max(8, was + 2) else room] + "…"


def brief(text, most=30):
    """一條更新說明縮成一小段（v0.73.0；v0.78.0 重寫）：只留第一句、拿掉括號裡的補充；冒號前面自己就說完了的只留前面。不會切在半句話。"""
    s = str(text or "").strip()
    end = next((i for i, ch, _e in _marks(s) if ch in "。；"), len(s))
    s = s[:end]
    for i, ch, e in reversed(_marks(s)):
        if ch == "（" and i >= 2:
            s = s[:i] + s[e:]
    colon = next((i for i, ch, _e in _marks(s) if ch == "："), None)
    if colon is None or colon >= len(s) - 1:
        return s if len(s) <= most else _join(s, most)
    head, tail = s[:colon], s[colon + 1:].strip()
    if len(head) > 5 and head not in _NOT_A_LEAD:
        return head if len(head) <= most else _join(head, most)
    return f"{head}：{tail if len(tail) + colon < most else _join(tail, max(8, most - colon - 1))}"


def lead(text, most=44):
    """一條說明拆成（開頭那句, 後面的）（v0.78.0）：開頭那句用粗的，掃過去就知道有哪幾件，後面的是細節。引號、括號裡面不拆。"""
    s = str(text or "").strip()
    marks = _marks(s)
    end = next((i for i, ch, _e in marks if ch in "。；"), len(s))
    for i, ch, e in marks:
        if i > end:
            break
        if ch == "：" and 3 <= i <= most and not _kind_only(s[:i]):
            return s[:i], s[e:].strip()
        if ch == "（" and 8 <= i <= most:                         # 後面整段都是括號裡的補充：括號拿掉
            return s[:i], (s[i + 1:-1] if e == len(s) else s[i:]).strip()
    if end > most:                                               # 第一句很長：斷在逗號（不停在「…時」這種只說了一半的地方）
        commas = [i for i, ch, _e in marks if ch == "，" and i < end]
        good = [i for k, i in enumerate(commas) if i >= 8 and not _half(s[(commas[k - 1] + 1 if k else 0):i])]
        near = [i for i in good if i <= most] or good[:1]
        if near:
            return s[:near[-1]], s[near[-1] + 1:].strip()
    return s[:end], s[end + 1:].strip()


def _clean_notes(lines, limit=20):
    out = []
    for line in lines:
        s = str(line).strip()
        if not s or s.startswith("#"):
            continue
        s = re.sub(r"^[-*•]\s+", "", s)
        out.append(s)
    return out[:limit]


def read_version_from(text, spec):
    """spec = {"json": key} 或 {"regex": pattern}；讀不到回傳 None。"""
    if text is None:
        return None
    if "json" in spec:
        try:
            v = json.loads(text).get(spec["json"])
            return str(v) if v else None
        except (ValueError, AttributeError):
            return None
    m = re.search(spec.get("regex", r"$^"), text, re.M)
    return m.group(1) if m else None


def published(app, net, platform="windows", sizes=None):
    """已發佈的版本 → dict（見檔案開頭）。sizes：{sha: bytes} 的快取，同一版不用再問 GitHub。"""
    kind = app["published"]["kind"]
    repo = app["repo"]
    if kind == "main_release_json":
        refs = net.refs(repo)
        sha = refs.get("main")
        if not sha:
            raise NetError(f"{repo} 還沒有發佈過的版本（沒有 main）")
        rel = net.raw_json(repo, sha, "release.json")
        unpacked = (sizes or {}).get(sha)
        if unpacked is None:
            try:
                unpacked = net.tree_size(repo, sha)
                if sizes is not None:
                    sizes[sha] = unpacked
            except NetError:
                unpacked = None
        history = [[v, d, list(n or [])] for v, d, n in UB.all_notes(rel)[1:]]
        return {
            "version": str(rel.get("version", "")),
            "date": rel.get("date", ""),
            "notes": _clean_notes(rel.get("notes", [])),
            "history": history[:20],
            "download": {"kind": "zip", "url": f"{CODELOAD}/{repo}/zip/{sha}", "sha": sha,
                         "size": None, "size_estimate": int(unpacked * ZIP_RATIO) if unpacked else None,
                         "sha256": None},
            "unpacked_size": unpacked,
        }
    if kind == "github_release":
        rels = [r for r in net.releases(repo) if not r.get("draft") and not r.get("prerelease")]
        if not rels:
            raise NetError(f"{repo} 還沒有正式的 Release")
        top = rels[0]
        want = app["published"]["assets"].get(platform)
        asset = next((a for a in top.get("assets", []) if a.get("name") == want), None)
        digest = (asset or {}).get("digest") or ""
        dl = {"kind": "zip", "url": asset.get("browser_download_url"), "name": want, "size": asset.get("size"),
              "sha256": digest.split(":", 1)[1] if digest.startswith("sha256:") else None, "sha": None} \
            if asset else {"kind": "none", "why": f"這一版沒有給這個系統的檔案（{want or platform}）"}
        return {
            "version": str(top.get("tag_name", "")).lstrip("vV"),
            "date": (top.get("published_at") or "")[:10],
            "notes": _clean_notes((top.get("body") or "").splitlines()),
            "history": [[str(r.get("tag_name", "")).lstrip("vV"), (r.get("published_at") or "")[:10],
                         _clean_notes((r.get("body") or "").splitlines(), 8)] for r in rels[1:10]],
            "download": dl,
            "unpacked_size": int(asset["size"] * 2.2) if asset and asset.get("size") else None,
        }
    if kind == "tallomi_manifest":
        # v0.20.0：用 main 的 commit 讀（refs 不快取）。用分支名字讀會拿到 GitHub 快取最多 5 分鐘的舊檔，
        # 剛發佈時卡片就說「比網站新・還沒發佈」
        try:
            ref = net.refs(repo).get("main") or "main"
        except NetError as e:
            if getattr(e, "offline", False):    # 沒網路就直接停（不要每一步都再試一次）
                raise
            ref = "main"
        man = net.raw_json(repo, ref, app["published"].get("manifest", "manifest.json"))
        return {
            "version": str(man.get("version", "")),
            "date": man.get("released", ""),
            "notes": _clean_notes(man.get("notes", [])),
            "history": [],
            "download": {"kind": "website", "url": app["published"].get("website"), "size": man.get("size"),
                         "sha256": man.get("sha256")},
            "unpacked_size": None,
        }
    raise NetError(f"不認得的發佈方式：{kind}")


NO_CLOUD_WHY = {   # Tallomi 更新包 ci.reason（1.81.27 起）→ 照實說為什麼沒跑雲端（v0.20.0；以前一律寫「雲端額度用完」）
    "actions_quota": "GitHub 這個月的雲端測試額度用完，雲端沒有開跑",
    "self_runner_not_running": "雲端測試交給你電腦上的 runner，但 runner 沒在跑（電腦沒開或 runner 沒開），工作一直排隊沒有開跑",
}


FEW = 5                                     # 和 Tallomi 的收更新一樣：最多這麼多項沒過才能用補跑的


def made_good(ci):
    """完整那一輪有 1～5 項沒過、修好那幾個測試後補跑通過（v0.91.1，Tallomi 1.81.117 起會有）→ 那幾項的名字；不是這樣、寫得不完整 → []。
    這裡只決定卡片怎麼說、能不能按「收更新」；程式有沒有被改、補跑的是不是同一份，還是由 Tallomi 自己的收更新逐檔比對。"""
    top, names = ci.get("topup"), ci.get("failed")
    if ci.get("result") != "failed" or not isinstance(top, dict) or not isinstance(names, list) or not 0 < len(names) <= FEW:
        return []
    fixed = top.get("fixed")
    if top.get("result") != "passed" or not ci.get("commit") or top.get("base") != ci.get("commit") or not isinstance(fixed, list):
        return []
    if not all(isinstance(n, str) and n.startswith("tests/") and "::" in n and n in fixed for n in names):
        return []
    return names


def no_cloud_text(reason):
    """沒跑雲端測試的那一版：原因＋收更新時會怎樣。認不得的原因照原樣寫出來，沒寫原因就說沒寫。"""
    reason = str(reason or "").strip()
    why = NO_CLOUD_WHY.get(reason) or (f"雲端沒有開跑（原因：{reason[:60]}）" if reason else "雲端沒有開跑（更新包沒寫原因）")
    return f"{why}；這一版只在 Claude 那邊測過，收更新時在你電腦上完整測試、要你按 Y"


def main_relation(net, repo, main, sha):
    """pending 跟 main 比：ahead（接在 main 後面，可以收）／behind、identical（發佈過了）／diverged（分岔，收更新會停）；
    問不到或沒有 main → None（不擋）。兩邊都是 sha，Net 會記住結果（v0.9.0）。"""
    if not main or not sha:
        return None
    if main == sha:
        return "identical"
    try:
        return net.compare(repo, main, sha) or None
    except NetError:
        return None


def already_released(net, repo, main, sha):
    """pending 這一版是不是已經在 main 裡（發佈過了）。

    LowTempAnalysis 發佈時會在 pending 上面多一個「vX 簽章」commit 才放上 main，pending 分支不刪：
    main 和 pending 的 sha 不一樣，但 pending 已經包含在 main 裡。只比 sha 會以為還沒收（v0.3.0 的誤判）。
    問 GitHub 比較兩個 commit：pending 落後或等於 main → 發佈過了。問不到（沒網路、額度用完）就只比 sha。"""
    if not main or not sha:
        return False
    if main == sha:
        return True
    try:
        return net.compare(repo, main, sha) in ("behind", "identical")
    except NetError:
        return False


WORKLOG = "docs/worklog.md"


def worklog_points(text, version, limit=8):
    """從 docs/worklog.md 找這一版的那一段，回傳 {title, points}；找不到 → None。
    標題是含版本號的 # 行（例如「## v0.4.0（2026-12-14）— 常用列…｜狀態：已推 pending」），重點是那一段的條列（- 或 *）。"""
    if not text or not version:
        return None
    pat = re.compile(r"(?<![0-9A-Za-z.])v?" + re.escape(str(version)) + r"(?![0-9.])")
    lines = text.splitlines()
    start = level = None
    for i, line in enumerate(lines):
        m = re.match(r"^(#+)\s+(.*)", line)
        if m and pat.search(m.group(2)):
            start, level = i, len(m.group(1))
            break
    if start is None:
        return None
    head = re.match(r"^#+\s+(.*)", lines[start]).group(1)
    title = re.split(r"[｜|]\s*狀態", head)[0]
    title = re.sub(r"^v?" + re.escape(str(version)) + r"\s*(（[^）]*）)?\s*[—–\-：:]*\s*", "", title).strip()
    points, para = [], []
    for line in lines[start + 1:]:
        m = re.match(r"^(#+)\s", line)
        if m and len(m.group(1)) <= level:
            break
        if line.strip() == "---":
            break
        b = re.match(r"^[-*]\s+(.*)", line)
        if b:
            points.append(b.group(1))
        elif points and line.startswith("  ") and line.strip():
            points[-1] += " " + line.strip()        # 條列的下一行（縮排）接在同一點
        elif not points and line.strip() and not line.startswith(" "):
            para.append(_plain(line))
    pts = [_plain(p) for p in points if p.strip()][:limit] or [p for p in para if p][:3]
    return {"title": title, "points": pts}


QUIET_MARK = "（只改規則）"
QUIET_TEXT = "沒有功能改變，可以晚點收"


def worklog_versions(text, limit=12):
    """worklog 每一版的標題（新的在前）→ [[版本, 標題有沒有寫「（只改規則）」], …]（v0.55.0）。只看「## v1.2.3…」這種。"""
    out = []
    for m in re.finditer(r"^##\s+v?(\d+(?:\.\d+)+)(?![0-9.])(.*)$", text or "", re.M):
        out.append([m.group(1), QUIET_MARK in m.group(2)])
    return out[:limit]


def rules_only(pend, published):
    """待收的這一版（和疊在下面、還沒發佈的每一版）都只改規則 → True。不知道現在發佈到哪一版、worklog 找不到這一版 → False。"""
    rows = ((pend or {}).get("worklog") or {}).get("versions") or []
    todo = [r for r in rows if published and newer(r[0], published)]
    return bool(todo) and str(todo[0][0]) == str((pend or {}).get("version")) and all(r[1] for r in todo)


def pending_said(pend):
    """待收那一版給使用者看的說明（v0.67.0）→ {title, points}：有更新說明（release.json 的 notes，寫給使用者看的）就用它；
    沒有才用 worklog 那一段（開發紀錄，寫給其他對話看的；完整的在「版本紀錄 → 待收」）。"""
    pend = pend or {}
    if pend.get("notes"):
        return {"title": "", "points": list(pend["notes"])}
    wl = pend.get("worklog") or {}
    return {"title": wl.get("title") or "", "points": list(wl.get("points") or [])}


def pending_versions(pend, latest):
    """這一次會一起收到哪幾版（v0.77.0）：[(版本, 日期, [說明])]，新的在前。好幾個對話疊了好幾版時才會有兩個以上；
    前面的只有 release.json 留著 history 的軟體知道，不知道的就只有最新這一版。"""
    return notes_between(dict(pend or {}, notes=pending_said(pend)["points"]), latest)


def pending_line(pend, latest=None):
    """這版多了什麼，一句話；一次好幾版的前面寫幾版（latest：現在發佈到哪一版）。沒有說明 → ""。"""
    said = pending_said(pend)
    line = brief(said["title"] or (said["points"] or [""])[0], 48)
    n = len(pending_versions(pend, latest)) if latest else 1
    return f"{n} 版一起收：{line}" if n > 1 and line else line


OLDER_VERSIONS, OLDER_NOTES, OLDER_CHARS = 14, 5, 300


def _release_in(text):
    """release.json 的文字 → (這一版的更新說明, 前面幾版 [[版本, 日期, [說明]]])；讀不懂、沒有 → 空的。前面的每版只留五條、每條三百字（存在這台電腦的檔不要變大）。"""
    try:
        rel = json.loads(text)
        notes = rel.get("notes")
    except (TypeError, ValueError, AttributeError):
        return [], []
    try:
        old = [[str(v), str(d or ""), [_plain(x, OLDER_CHARS) for x in _clean_notes(n, OLDER_NOTES)]] for v, d, n in UB.all_notes(rel)[1:OLDER_VERSIONS + 1] if isinstance(n, list)]
    except (TypeError, AttributeError):                    # history 寫壞了：這一版的說明照樣有
        old = []
    return (_clean_notes(notes, 8) if isinstance(notes, list) else []), old


def _plain(s, n=140):
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def pending(app, net, worklogs=None, before=None):
    """Claude 準備好、還沒收的版本：None（沒有）或 {version, sha, ci_state, ci_text, ci_seconds}。
    ci_state：success（全部通過）/ running / failure / none（還沒紀錄）/ no_cloud（雲端額度用完，只有本機測過）。
    before（v0.90.2）：上次看到的那一份。讀不到的時候，還是同一個 commit 就用上次的（內容不會變）；已經換了一版 → NetError（newer = True），
    呼叫的人留著上次的。以前讀不到會變成「版本不知道」蓋過去，畫面就寫「沒有待收」，其實有一版在等（2026-12-27 使用者電腦上四個軟體）。"""
    spec = (app.get("owner") or {}).get("pending")
    if not spec or spec["kind"] not in ("branch", "tallomi_update_json"):
        return None
    refs = net.refs(app["repo"])
    sha = refs.get("pending")
    if not sha:
        return None
    before = before or {}
    try:
        return _read_pending(app["repo"], spec, net, refs, sha, worklogs, before if before.get("sha") == sha and before.get("version") else None)
    except NetError as e:
        e.newer = bool(before.get("version")) and before.get("sha") != sha
        raise


def _read_pending(repo, spec, net, refs, sha, worklogs, same):
    """same：上次讀過同一個 commit 的那一份（沒有 → None）。"""
    if spec["kind"] == "branch":
        src = spec["version_from"]
        try:
            text = net.raw(repo, sha, src["file"]).decode("utf-8", "replace")
        except NetError:
            if same is None:
                raise
            text = None
        state, text_ci, secs = summarize_runs(net.check_runs(repo, sha))
        rel = main_relation(net, repo, refs.get("main"), sha)
        if text is None:
            version, notes, older = same["version"], same.get("notes") or [], same.get("history") or []
        else:
            version = read_version_from(text, src)
            notes, older = _release_in(text) if src.get("json") else ([], [])
        return {"version": version, "sha": sha, "ci_state": state, "ci_text": text_ci,
                "ci_seconds": secs, "same_as_main": rel in ("behind", "identical"), "main_relation": rel,
                "notes": notes, "history": older, "worklog": _worklog(net, repo, sha, version, worklogs) or (same or {}).get("worklog")}
    try:
        info = net.raw_json(repo, sha, spec.get("file", "update.json"))
    except NetError:
        if same is None:
            raise
        return dict(same)                      # 更新包是同一個 commit：測試結果也寫在裡面，整份都不會變
    ci = info.get("ci") if isinstance(info.get("ci"), dict) else {}
    result = ci.get("result")
    if result == "passed":
        where = "在你電腦的 runner 上" if ci.get("runner") == "self-hosted" else "雲端"
        tier = "（快速那一套，完整的在你電腦上跑）" if ci.get("tier") == "quick" else ""
        state, text_ci = "success", f"{where}測試通過（{ci.get('passed', '?')} 項）{tier}"
    elif result == "no_cloud":
        state, text_ci = "no_cloud", no_cloud_text(ci.get("reason"))
    elif made_good(ci):
        where = "在你電腦的 runner 上" if ci.get("runner") == "self-hosted" else "雲端"
        state, text_ci = "success", f"{where}測試 {ci.get('passed', '?')} 項通過，沒過的 {len(ci['failed'])} 項修好測試後補跑通過"
    elif result:
        state, text_ci = "failure", f"雲端測試沒有通過（{result}）"
    else:
        state, text_ci = "none", "還沒有雲端測試紀錄"
    notes = _clean_notes(info.get("notes") or [], 8) if isinstance(info.get("notes"), list) else []
    return {"version": str(info.get("version", "")), "sha": sha, "ci_state": state, "ci_text": text_ci,
            "ci_seconds": 0.0, "same_as_main": False, "notes": notes,
            "worklog": {"title": "", "points": notes} if notes else None}


def _worklog(net, repo, sha, version, cache=None):
    """pending 這一版在 worklog 裡的重點；同一個 sha 只抓一次（cache：{sha: 結果}）。抓不到 → None（不算錯）。"""
    if cache is not None and sha in cache and (cache[sha] is None or "versions" in cache[sha]):   # 舊的紀錄沒有 versions：再讀一次
        return cache[sha]
    try:
        text = net.raw(repo, sha, WORKLOG).decode("utf-8", "replace")
    except NetError as e:
        if cache is not None and e.status == 404:      # 這個 commit 真的沒有這個檔（兩條路都說沒有）：不用每次再問（v0.90.2）
            cache[sha] = None
        return None
    out = worklog_points(text, version)
    if out:
        out["versions"] = worklog_versions(text)
    if cache is not None:
        cache[sha] = out
        for k in list(cache)[:-30]:
            cache.pop(k, None)
    return out
