"""連 GitHub 的地方都在這裡（測試換成假的 opener，不連網）。

  NetError.offline     True = 沒有網路（找不到主機、逾時…），False = GitHub 有回應但出錯（404、403…）
  Net.refs(repo)       各分支最新的 commit（git 的 info/refs，不算 GitHub API 的每小時 60 次額度）
  Net.raw(repo, ref, path)        分支或 commit 上的某個檔案（raw.githubusercontent.com，也不算額度；讀不到換 API 再試一次）
  Net.releases(repo)              GitHub Releases（API）
  Net.check_runs(repo, sha)       雲端測試結果（API）→ summarize_runs
  Net.compare(repo, base, head)   head 跟 base 比是 ahead / behind / identical / diverged（API；同一組只問一次）
  Net.tree_size(repo, sha)        那一版所有檔案加起來多大（API；同一個 sha 只問一次，結果存快取）
  Net.download(url, path, ...)    下載到檔案，邊下載邊算 SHA-256，回傳 (位元組, 秒)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from .yeep_core import ghauth, netstate

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"


class NetError(Exception):
    def __init__(self, msg, offline=False, status=None):
        super().__init__(msg)
        self.offline = offline
        self.status = status


def _default_opener(req, timeout):
    if os.environ.get("YEEPHUB_TEST_NO_NETWORK"):          # 測試時保證不連網
        raise OSError("測試中不連網")
    return urllib.request.urlopen(req, timeout=timeout)


class Net:
    DONE_KEEP = 80

    def __init__(self, opener=None, user_agent="YeepHub", done=None):
        self.opener = opener or _default_opener
        self.user_agent = user_agent
        self.api_calls = 0
        self._compare = {}
        self._files = {}                       # 用 commit 讀過的檔案（內容不會變）：只在記憶體，開著的時候再檢查就不用再讀（v0.90.2）
        # 跑完的雲端測試結果不會再變：記住（Hub 傳 state.json 的一節進來，下次打開也不用再問；v0.9.0）。
        # 沒登入的 GitHub API 一小時只有 60 次，Yeep Hub 和各軟體的收更新一起用，省下來收更新才不會「讀不到測試結果」。
        self.done = done if done is not None else {}
        self.use_token = not os.environ.get("YEEPHUB_TEST_NO_NETWORK")    # 測試不借用（也不會去問 git）

    def _open(self, url, timeout=15, accept=None, extra=None):
        headers = {"User-Agent": self.user_agent, "Cache-Control": "no-cache"}
        if accept:
            headers["Accept"] = accept
        if extra:
            headers.update(extra)
        if url.startswith(API):
            self.api_calls += 1
            if self.use_token:
                headers = ghauth.headers(url, headers)       # 借用這台電腦已登入的 GitHub 帳號（v0.9.0，使用者同意）
        req = urllib.request.Request(url, headers=headers)
        try:
            return self.opener(req, timeout)
        except urllib.error.HTTPError as e:
            if e.code == 401 and "Authorization" in headers:
                ghauth.forget()                                # 登入過期：這次不借用，再問一次
                self.use_token = False
                return self._open(url, timeout, accept, extra)
            reset = ghauth.rate_limited(e)
            if reset:
                err = NetError(f"GitHub 每小時的查詢次數用完了，{ghauth.reset_text(reset)} 恢復", offline=False, status=e.code)
                err.ratelimit = True
                err.reset = reset
                raise err
            raise NetError(f"GitHub 回應 {e.code}（{url}）", offline=False, status=e.code)
        except Exception as e:  # noqa: BLE001  — 分成「沒網路」和「其他錯誤」兩種
            raise NetError(f"連不上（{e}）", offline=netstate.is_offline_error(e))

    def probe(self, timeout=4):
        """連得上 GitHub 嗎（收更新前問一下；測試時一律當沒有網路）。"""
        if os.environ.get("YEEPHUB_TEST_NO_NETWORK"):
            return False
        from .yeep_core import netstate
        return bool(netstate.probe(timeout=timeout))

    def get(self, url, timeout=15, accept=None):
        r = self._open(url, timeout, accept)
        try:
            return r.read()
        finally:
            close = getattr(r, "close", None)
            if close:
                close()

    def get_json(self, url, timeout=15):
        data = self.get(url, timeout, accept="application/vnd.github+json")
        try:
            return json.loads(data.decode("utf-8"))
        except ValueError:
            raise NetError(f"讀到的不是 JSON（{url}）")

    # ---- GitHub ----
    def refs(self, repo):
        """{分支名稱: sha}；repo 不存在或私人 → NetError。GitHub 有回應但不給（429、5xx）→ 換 API 再試一次（v0.90.2）。"""
        try:
            data = self.get(f"https://github.com/{repo}.git/info/refs?service=git-upload-pack", timeout=15)
        except NetError as e:
            if e.offline or e.status in (None, 401, 404):
                raise
            rows = self._again(e, f"{API}/repos/{repo}/git/matching-refs/heads?per_page=100", "application/vnd.github+json")
            return {r["ref"][len("refs/heads/"):]: r["object"]["sha"] for r in json.loads(rows.decode("utf-8"))}
        return parse_refs(data)

    def _again(self, first, url, accept, timeout=15):
        """第一條路讀不到（first）→ 換這條再試一次。也不行 → 照第一次的原因說；第一次說「沒有」、這次不知道的 → 照這次的（不能當成真的沒有）。"""
        try:
            return self.get(url, timeout, accept=accept)
        except NetError as e:
            raise e if first.status == 404 and e.status != 404 else first

    def heads_and_tags(self, repo):
        """({分支: sha}, {標籤: sha})，一次 info/refs（不算 API 額度）。v0.21.0：新版一發佈就通知用。"""
        data = self.get(f"https://github.com/{repo}.git/info/refs?service=git-upload-pack", timeout=15)
        return parse_refs(data), parse_tags(data)

    def default_branch(self, repo):
        """GitHub 上的預設分支（v0.27.0）：從 info/refs 第一行的 symref=HEAD:refs/heads/<名字> 讀（不算 API 額度）。讀不到 → None。"""
        data = self.get(f"https://github.com/{repo}.git/info/refs?service=git-upload-pack", timeout=15)
        return parse_default_branch(data)

    FILES_KEEP, FILE_MAX = 60, 400_000

    def raw(self, repo, ref, path, timeout=15):
        """raw.githubusercontent.com 有時候讀不到：沒登入的有次數限制（429），剛推上去的那幾分鐘會說沒有（404）。
        → 馬上換 GitHub API 讀同一個檔再試一次（v0.90.2；使用者電腦 2026-12-27 一晚上好幾次）。"""
        key, name = (repo, ref, path), urllib.parse.quote(path)
        if key in self._files:
            return self._files[key]
        try:
            data = self.get(f"{RAW}/{repo}/{ref}/{name}", timeout)
        except NetError as e:
            data = self._again(e, f"{API}/repos/{repo}/contents/{name}?ref={ref}", "application/vnd.github.raw+json", timeout)
        if is_sha(ref) and len(data) <= self.FILE_MAX:
            self._files[key] = data
            while len(self._files) > self.FILES_KEEP:
                self._files.pop(next(iter(self._files)))
        return data

    def raw_json(self, repo, ref, path, timeout=15):
        try:
            return json.loads(self.raw(repo, ref, path, timeout).decode("utf-8"))
        except ValueError:
            raise NetError(f"{path} 不是正確的 JSON")

    def releases(self, repo, n=10):
        return self.get_json(f"{API}/repos/{repo}/releases?per_page={n}")

    def check_runs(self, repo, sha, fresh=False):
        """fresh：不用記住的。同一個 commit 後來又多跑了別的（發佈時做安裝檔的那一次），記住的裡面沒有（v0.91.0）。"""
        key = f"runs:{repo}@{sha}"
        if key in self.done and not fresh:
            return list(self.done[key])
        data = self.get_json(f"{API}/repos/{repo}/commits/{sha}/check-runs?per_page=100")
        runs = data.get("check_runs", [])
        if runs and all(r.get("status") == "completed" for r in runs):
            # 看起來都跑完了：再問有沒有整個 workflow 還在排隊（它的 job 還沒建出來，check-runs 裡看不到；
            # 2026-12-14 Yeep Hub 的「截圖」跑完、「測試」還在排隊時，差點當成全部通過）
            wf = self.get_json(f"{API}/repos/{repo}/actions/runs?head_sha={sha}&per_page=50")
            runs = runs + queued_workflows(wf)
        if runs and all(r.get("status") == "completed" for r in runs):
            self._remember(key, [{k: r.get(k) for k in ("name", "status", "conclusion", "started_at", "completed_at")}
                                 for r in runs])
        return runs

    def _remember(self, key, value):
        self.done[key] = value
        while len(self.done) > self.DONE_KEEP:
            self.done.pop(next(iter(self.done)))

    def compare(self, repo, base, head):
        """head 跟 base 比：ahead / behind / identical / diverged。sha 不會變，所以同一組只問 GitHub 一次。"""
        key = (repo, base, head)
        pkey = f"cmp:{repo}@{base}...{head}"
        both_sha = is_sha(base) and is_sha(head)
        if key not in self._compare and both_sha and pkey in self.done:
            self._compare[key] = self.done[pkey]
        if key not in self._compare:
            data = self.get_json(f"{API}/repos/{repo}/compare/{base}...{head}")
            self._compare[key] = str(data.get("status", ""))
            if both_sha:                       # 兩邊都是 sha（不是分支名稱）：結果永遠一樣，記下來
                self._remember(pkey, self._compare[key])
        return self._compare[key]

    def tree_size(self, repo, sha):
        data = self.get_json(f"{API}/repos/{repo}/git/trees/{sha}?recursive=1")
        return sum(int(t.get("size") or 0) for t in data.get("tree", []) if t.get("type") == "blob")

    def download(self, url, path, progress=None, expected_sha256=None, expected_size=None, timeout=60,
                 cancel=None, resume=False):
        """下載到 path。expected_sha256 / expected_size 對不上 → NetError（檔案刪掉）。回傳 (位元組, 秒)。
        resume（v0.16.0）：path 已經有下載到一半的 → 先問伺服器能不能從那裡接著下載（Range）；
        伺服器不肯（回 200 而不是 206）就從頭來。中途斷線時檔案留著（NetError.partial = True），給下一次接著用。"""
        t0 = time.monotonic()
        h = hashlib.sha256()
        have = 0
        if resume:
            try:
                have = os.path.getsize(path)
            except OSError:
                have = 0
            if expected_size and have >= int(expected_size):
                have = 0                                         # 比應該的還大：一定是壞的，從頭來
        r = self._open(url, timeout, extra={"Range": f"bytes={have}-"} if have else None)
        resumed = bool(have) and getattr(r, "status", getattr(r, "code", 200)) == 206
        if resumed:
            with open(path, "rb") as old:                        # 前面那段也要算進指紋
                for chunk in iter(lambda: old.read(1024 * 1024), b""):
                    h.update(chunk)
        else:
            have = 0
        total = expected_size or ((_content_length(r) or 0) + have) or None
        done = have
        try:
            with open(path, "ab" if resumed else "wb") as f:
                while True:
                    if cancel and cancel():
                        raise NetError("已取消")
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    h.update(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
        except NetError:
            _silent_remove(path)
            raise
        except Exception as e:  # noqa: BLE001
            err = NetError(f"下載中斷（{e}）", offline=netstate.is_offline_error(e))
            err.partial = done > 0                    # 檔案留著：再試一次時可以接著下載
            err.done = done
            if not err.partial:
                _silent_remove(path)
            raise err
        finally:
            close = getattr(r, "close", None)
            if close:
                close()
        if expected_size and done != int(expected_size):
            _silent_remove(path)
            raise NetError(f"下載的大小不對（{done} bytes，應該是 {expected_size}）")
        if expected_sha256 and h.hexdigest().lower() != expected_sha256.lower():
            _silent_remove(path)
            raise NetError("下載的檔案指紋（SHA-256）對不上，可能下載壞了或被改過，已經刪掉")
        return done, max(time.monotonic() - t0, 1e-6)


def _content_length(r):
    try:
        n = int(getattr(r, "headers", {}).get("Content-Length") or 0)
        return n or None
    except (TypeError, ValueError, AttributeError):
        return None


def _silent_remove(path):
    import os
    try:
        os.remove(path)
    except OSError:
        pass


_REF_RE = re.compile(rb"([0-9a-f]{40}) refs/heads/([^\x00\n]+)")


def is_sha(ref):
    """是 commit（內容不會變），不是分支名稱。"""
    return len(str(ref)) == 40 and all(c in "0123456789abcdef" for c in str(ref))


def parse_refs(data):
    return {m.group(2).decode("utf-8", "replace"): m.group(1).decode("ascii") for m in _REF_RE.finditer(data)}


_HEAD_RE = re.compile(rb"symref=HEAD:refs/heads/([^\s\x00]+)")


def parse_default_branch(data):
    """info/refs → 預設分支名稱（v0.27.0）；沒有 symref（空的 repo、舊伺服器）→ None。"""
    m = _HEAD_RE.search(data or b"")
    return m.group(1).decode("utf-8", "replace") if m else None


_TAG_RE = re.compile(rb"([0-9a-f]{40}) refs/tags/([^\x00\n^ ]+)(?=[\x00\n])")   # 附註標籤的「^{}」那一行不算


def parse_tags(data):
    """{標籤名: sha}（附註標籤的 ^{} 那一行不另外算）。"""
    return {m.group(2).decode("utf-8", "replace"): m.group(1).decode("ascii") for m in _TAG_RE.finditer(data)}


def queued_workflows(data):
    """actions/runs 的結果 → 還沒跑完的 workflow，做成 check-run 的樣子（status 不是 completed），summarize_runs 就會說「還在跑」。"""
    out = []
    for w in (data or {}).get("workflow_runs", []) or []:
        if w.get("status") != "completed":
            out.append({"name": f"{w.get('name') or 'workflow'}（{'排隊中' if w.get('status') in ('queued', 'waiting', 'pending', 'requested') else '執行中'}）",
                        "status": w.get("status") or "queued", "conclusion": None})
    return out


def summarize_runs(runs):
    """GitHub check-runs → (狀態, 說明, 最長那一台跑了幾秒)。狀態：success / running / failure / none。"""
    longest = 0.0
    for r in runs:
        a, b = _ts(r.get("started_at")), _ts(r.get("completed_at"))
        if a and b and b > a:
            longest = max(longest, b - a)
    if not runs:
        return "none", "這一版還沒有雲端測試紀錄", longest
    names = lambda rs: "、".join(sorted({r.get("name", "?") for r in rs}))  # noqa: E731
    waiting = [r for r in runs if r.get("status") != "completed"]
    bad = [r for r in runs if r.get("status") == "completed"
           and r.get("conclusion") not in ("success", "skipped", "neutral")]
    if bad:
        return "failure", f"沒有通過：{names(bad)}", longest
    if waiting:
        return "running", f"還在跑：{names(waiting)}", longest
    return "success", f"全部通過（{len(runs)} 項）", longest


def _ts(s):
    if not s:
        return None
    try:
        return time.mktime(time.strptime(s.replace("Z", ""), "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return None
