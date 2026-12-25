"""收更新（擁有者用，在你電腦的 GitHub Desktop 資料夾 D:\\YeepHub 執行；雙擊 收更新.bat 就會跑這個）。
（照其他軟體的收更新改的：版本號讀 release.json，第一次發佈時 main 還不存在也能收。）

1. 抓 GitHub 上 Claude 準備好的 pending 分支
2. 確認雲端測試（GitHub Actions：Windows Python 3.9、Windows 3.12、Linux）全部通過；還在跑就每 30 秒查一次，最多等 15 分鐘
3. 套用到你的資料夾，在你的電腦上再跑一次輕量測試（v0.52.0：不開視窗的全部跑，開視窗的只跑幾個；全部的在雲端跑，見 tests/light.py）
4. 都通過 → 推到 main（發佈）。網站（GitHub Pages）和大家電腦上的 Yeep Hub 都看 main
任何一步沒過：不發佈，資料夾恢復原狀。
第 2 步之後，用你電腦上現在這一版檢查新版（v0.60.0）：多了會連網、叫別的程式的地方，或動到檢查本身，才會停下來問你；
從 Yeep Hub 在背景收時直接跳出視窗問。
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "Yeep112/YeepHub"
WAIT_MAX = 15 * 60
WAIT_STEP = 30


def find_git():
    """找 git：PATH → Git for Windows → GitHub Desktop 內建的 git。"""
    path = shutil.which("git")
    if path:
        return path
    cands = []
    for env in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        base = os.environ.get(env)
        if base:
            cands.append(os.path.join(base, "Git", "cmd", "git.exe"))
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        cands.append(os.path.join(local, "Programs", "Git", "cmd", "git.exe"))
        cands += sorted(glob.glob(os.path.join(local, "GitHubDesktop", "app-*", "resources", "app", "git",
                                               "cmd", "git.exe")), reverse=True)
    return next((c for c in cands if os.path.isfile(c)), None)


def summarize_runs(runs):
    """GitHub check-runs → (狀態, 說明)。狀態：success / running / failure / none。"""
    if not runs:
        return "none", "這個版本還沒有雲端測試紀錄"
    names = lambda rs: "、".join(sorted({r.get("name", "?") for r in rs}))
    waiting = [r for r in runs if r.get("status") != "completed"]
    bad = [r for r in runs if r.get("status") == "completed"
           and r.get("conclusion") not in ("success", "skipped", "neutral")]
    if bad:
        return "failure", f"沒有通過：{names(bad)}"
    if waiting:
        return "running", f"還在跑：{names(waiting)}"
    return "success", f"全部通過：{names(runs)}"


RATE = {"reset": 0}           # GitHub 查詢次數用完時，幾點恢復（epoch 秒）


def _ghauth():
    """yeep-core 的 ghauth（借用這台電腦已登入 GitHub 的帳號，v0.9.0）；import 不到就不借用。"""
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from yeephub.yeep_core import ghauth
        return ghauth
    except Exception:  # noqa: BLE001
        return None


def _api_json(url, opener=None):
    """→ (資料, None) 或 (None, (狀態, 說明))。借用已登入的帳號，401 就不借用再問一次。"""
    base = {"User-Agent": "YeepHub-receive", "Accept": "application/vnd.github+json"}
    gh = _ghauth()
    for attempt in (0, 1):
        hdr = gh.headers(url, base) if gh and attempt == 0 else dict(base)
        try:
            req = urllib.request.Request(url, headers=hdr)
            with (opener or urllib.request.urlopen)(req, timeout=15) as r:
                return json.loads(r.read().decode("utf-8")), None
        except Exception as e:  # noqa: BLE001
            if getattr(e, "code", None) == 401 and gh and "Authorization" in hdr:
                gh.forget()                    # 登入過期：這次不借用，再問一次
                continue
            reset = gh.rate_limited(e) if gh else None
            if reset:
                RATE["reset"] = reset
                return None, ("ratelimit", f"GitHub 每小時的查詢次數用完了，{gh.reset_text(reset)} 恢復")
            return None, ("error", f"讀不到雲端測試結果（{e}）")
    return None, ("error", "讀不到雲端測試結果")


def ci_status(sha, opener=None):
    """→ (狀態, 說明)。狀態：success / running / failure / none / ratelimit（GitHub 查詢次數用完）/ error。
    check-runs 全部跑完時，再看 actions/runs 有沒有整個 workflow 還在排隊（job 還沒建出來，check-runs 看不到）。"""
    data, err = _api_json(f"https://api.github.com/repos/{REPO}/commits/{sha}/check-runs?per_page=100", opener)
    if err:
        return err
    runs = data.get("check_runs", [])
    if runs and all(r.get("status") == "completed" for r in runs):
        wf, err = _api_json(f"https://api.github.com/repos/{REPO}/actions/runs?head_sha={sha}&per_page=50", opener)
        if err:
            return err
        for w in wf.get("workflow_runs", []) or []:
            if w.get("status") != "completed":
                runs = runs + [{"name": f"{w.get('name') or 'workflow'}（排隊中）", "status": w.get("status") or "queued"}]
    return summarize_runs(runs)


def parse_version(v):
    nums = [int(x) for x in re.findall(r"\d+", str(v))[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


class Git:
    def __init__(self, exe, root):
        self.exe, self.root = exe, root

    def __call__(self, *args, check=True):
        p = subprocess.run([self.exe, *args], cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, encoding="utf-8", errors="replace")
        if check and p.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} 失敗：\n{p.stdout.strip()}")
        return p.stdout.strip()

    def ok(self, *args):
        return subprocess.run([self.exe, *args], cwd=self.root, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode == 0


def run_tests(root):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", YEEPHUB_TEST_NO_NETWORK="1")
    env.setdefault("YEEPHUB_TEST_LIGHT", "1")            # 走到這裡雲端一定全部通過了；要在這台電腦跑全部：先設成 0
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=root, env=env)
    return p.returncode == 0


def version_at(git, ref):
    text = git("show", f"{ref}:release.json", check=False)
    try:
        return str(json.loads(text).get("version") or "") or None
    except ValueError:
        return None


def _rm():
    """yeep-core 的 receivemark（兩邊收更新互相提醒，v0.9.0）；import 不到就不記（收更新照樣跑）。"""
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from yeephub.yeep_core import receivemark
        return receivemark
    except Exception:  # noqa: BLE001
        return None


def approve(git, version, log):
    """用這台電腦上現在這一版檢查新版（yeep-core updategate；使用者 2026-12-25）。一定要在執行新版的任何東西（包括測試）之前。
    多了會連網、叫別的程式的地方才會停下來問；檢查不了也不能當作沒事。沒有跳過的方法。"""
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from yeephub.yeep_core import updategate
        ok, _text = updategate.approve(str(git.root), "origin/main", "origin/pending", "Yeep Hub", version, log=log, git=git.exe)
        return ok
    except Exception as e:  # noqa: BLE001
        log(f"✗ 檢查新版的程式跑不起來（{type(e).__name__}: {e}），先不收。把這段貼給 Claude。")
        return False


def receive(log=print, wait=True, root=None, ci=None, tests=None, gate=None):
    """收更新。可以在資料夾雙擊收更新.bat，也可以從 Yeep Hub 收（同一個 bat，多一個環境變數 YEEP_RECEIVE_BY=yeephub）；
    兩邊用 .git/yeep-receive.json 互相提醒：另一邊正在收就不開始，收完記下誰收了哪一版。"""
    root = Path(root or ROOT)
    rm = _rm()
    prev = None
    if rm:
        try:
            prev = rm.start(str(root))
        except rm.Busy as e:
            log(f"✗ {e}")
            return 1
        if prev and prev.get("state") == "done":
            log(f"（上次收更新：{rm.describe(prev)}）")
    out = {}
    code = 1
    seen = []                      # 印出來的最後幾行（v0.11.0）：沒發佈時資料夾雙擊的這次，Yeep Hub 卡片和 AI 也看得到原因

    def tee(*parts):
        seen.append(" ".join(str(x) for x in parts))
        del seen[:-200]
        return log(*parts)
    try:
        code = _receive(tee, wait, root, ci, tests, out, gate or approve)
        return code
    finally:
        if rm:
            if out.get("version"):
                kw = {"tail": rm.clean_tail([ln for x in seen for ln in x.splitlines()])} \
                    if hasattr(rm, "clean_tail") else {}
                rm.finish(str(root), "published" if out.get("published") else "not_published", out["version"],
                          out.get("note", ""), **kw)
            else:
                rm.cancel(str(root), prev)       # 沒有東西可收：不蓋掉上一次的紀錄


def _receive(log, wait, root, ci, tests, out, gate):
    exe = find_git()
    if not exe:
        log("✗ 找不到 git。請先安裝 GitHub Desktop（https://desktop.github.com）。")
        return 1
    ci = ci or ci_status
    tests = tests or run_tests
    git = Git(exe, root)
    if git("status", "--porcelain", "--untracked-files=no"):
        log("✗ 資料夾裡有還沒 commit 的修改。先在 GitHub Desktop 裡 commit 或 Discard，再收更新。")
        return 1

    log("1/4 抓 GitHub 上的 pending…")
    git("fetch", "origin", "--prune")
    if not git.ok("rev-parse", "--verify", "origin/pending"):
        log("目前沒有待收的更新（GitHub 上沒有 pending 分支）。")
        return 0
    pending = git("rev-parse", "origin/pending")
    has_main = git.ok("rev-parse", "--verify", "origin/main")
    new_ver = version_at(git, "origin/pending")
    if has_main:
        if git("rev-parse", "origin/main") == pending:
            log(f"main 已經是這一版（v{new_ver}），不用再收。")
            if git.ok("push", "origin", "--delete", "pending"):
                log("（已把 GitHub 上用不到的 pending 分支清掉）")
            return 0
        if not git.ok("merge-base", "--is-ancestor", "origin/main", "origin/pending"):
            log("✗ pending 沒有接在最新的 main 後面（main 上有 pending 沒有的修改）。請 Claude 重新整理 pending。")
            return 1
        old_ver = version_at(git, "origin/main")
        if old_ver and new_ver and parse_version(new_ver) <= parse_version(old_ver):
            log(f"✗ pending 的版本 v{new_ver} 沒有比 main 的 v{old_ver} 新。請 Claude 改版本號。")
            return 1
    log(f"    pending = v{new_ver}（{pending[:7]}）")
    out["version"] = new_ver

    log("2/4 確認雲端測試…")
    waited = errors = 0
    while True:
        state, text = ci(pending)
        log(f"    {text}")
        if state == "success":
            break
        if state in ("running", "none") and wait and waited < WAIT_MAX:
            time.sleep(WAIT_STEP)
            waited += WAIT_STEP
            continue
        if state == "ratelimit" and wait:
            # 查詢次數用完（v0.9.0）：在等得到的時間內就等到恢復再查，不然說幾點再收
            left = max(5, int(RATE["reset"] - time.time()) + 5)
            if waited + left <= WAIT_MAX + 45 * 60:
                log(f"    先等到恢復（約 {max(1, left // 60)} 分鐘），什麼都還沒改…")
                time.sleep(left)
                waited += left
                continue
        if state == "error" and wait and errors < 5:
            errors += 1                        # 偶爾讀不到：再試幾次
            time.sleep(WAIT_STEP)
            waited += WAIT_STEP
            continue
        if state == "ratelimit":
            gh = _ghauth()
            at = gh.reset_text(RATE["reset"]) if gh and RATE["reset"] else "一小時"
            log(f"✗ GitHub 查詢次數用完了，這次先不發佈（什麼都沒改）。{at} 以後再收一次就好。")
            return 1
        log("✗ 雲端測試沒有全部通過，這一版不發佈。")
        out["note"] = "雲端測試沒有全部通過"
        return 1

    if has_main and not gate(git, new_ver, log):
        out["note"] = "你還沒同意這一版多出來的地方"
        return 1

    log("3/4 套用到你的資料夾並在你的電腦上測試…")
    unborn = not git.ok("rev-parse", "--verify", "HEAD")      # 在 repo 還是空的時候 clone 的：還沒有任何 commit
    start_branch = None if unborn else git("rev-parse", "--abbrev-ref", "HEAD")
    start_sha = None if unborn else git("rev-parse", "HEAD")
    try:
        git("checkout", "-B", "main", "origin/pending")
    except RuntimeError as e:
        log(f"✗ 套用失敗：{e}")
        return 1

    def restore():
        if has_main:
            git("checkout", "-B", "main", "origin/main", check=False)
        else:                                    # main 還不存在：不要留下指到沒發佈版本的 main
            git("checkout", "--detach", "origin/pending", check=False)
            git("branch", "-D", "main", check=False)
        if unborn:
            return
        if start_branch not in ("main", "HEAD"):
            git("checkout", start_branch, check=False)
        elif start_branch == "HEAD":
            git("checkout", start_sha, check=False)

    if not tests(root):
        log("✗ 你的電腦上測試沒過，這一版不發佈，資料夾已恢復。把上面的錯誤訊息貼給 Claude。")
        restore()
        return 1

    log("4/4 發佈到 main…")
    try:
        git("push", "origin", "main")
    except RuntimeError as e:
        log(f"✗ 推不上 GitHub：{e}\n  （GitHub Desktop 有登入 Yeep112 嗎？）資料夾已恢復。")
        restore()
        return 1
    out["published"] = True
    deleted = git.ok("push", "origin", "--delete", "pending")      # 收完就清掉，避免重複收
    git("branch", "--set-upstream-to=origin/main", "main", check=False)
    log(f"\n✓ 已發佈 Yeep Hub v{new_ver}。")
    log("  大家電腦上的 Yeep Hub 下次打開（或按「檢查更新」）就會看到這一版；網站幾分鐘內更新。")
    if not deleted:
        log("\n! GitHub 上的 pending 分支刪不掉：第一次發佈時 GitHub 把 pending 當成「預設分支」。")
        log("  請到 GitHub → YeepHub → Settings → General → Default branch，按旁邊的 ⇄ 改成 main → Update。")
        log("  改好之後再雙擊一次 收更新.bat（會說「main 已經是這一版」），pending 就會被清掉。")
    return 0


def main():
    try:
        return receive(wait="--no-wait" not in sys.argv)
    except RuntimeError as e:
        print(f"✗ {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
