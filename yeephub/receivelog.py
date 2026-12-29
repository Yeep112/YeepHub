"""收更新沒發佈的原因（v0.10.0）。

收更新視窗是各軟體自己的 bat（不帶參數，跟雙擊一樣）。Windows 上 Yeep Hub 在 bat 跑完、視窗停下來之前，
用同一個視窗的 PowerShell（`console_tail.ps1`）把畫面最後幾十行存成文字檔：bat 本身完全不動，
直接在資料夾雙擊也照舊。這裡讀那個檔、看出是哪一種原因，給白話的說明和下一步。

只讀這台電腦的檔案，不連網。各軟體收更新的訊息寫法不一樣，所以用關鍵字分類；認不出來就說「看紀錄最後幾行」。
"""
from __future__ import annotations

import os
import re

from . import config, scrub

TAIL_LINES = 30            # 存在收更新紀錄裡（卡片、AI 看得到）的行數
TAIL_BYTES = 6000

# (代號, 關鍵字（正規表示式，不分大小寫）, 白話原因, 下一步, 卡片上的按鈕)
# 按鈕：retry（再收一次）、log（看紀錄）、wait（等一下再收）、claude（跟 Claude 說）
REASONS = (
    ("busy", r"正在收|另一邊.*收|already receiving",
     "另一邊正在收這個軟體", "等那邊收完（Yeep Hub 會提醒你），再按「收更新」", "wait"),
    ("version", r"版本(號)?沒有比|已經發佈過|改成新的版本號|版本號.*(重複|已經用過)|version .*not newer|tag .*already exists",
     "這個版本號已經用過了", "跟 Claude 說一聲：它會換下一個版本號重新放上 pending", "claude"),
    ("diverged", r"沒有接在|不是接在|分岔|diverged|non-fast-forward|rebase",
     "待收的版本沒有接在最新的 main 後面", "跟 Claude 說一聲：它會把 pending 接到最新的 main 後面再推", "claude"),
    ("cloud_fail", r"雲端測試(（[^）]*）)?[：:\s]*(沒有(全部)?通過|沒過|失敗)|GitHub 上[有的]?測試(沒有(全部)?通過|沒過|失敗)|CI (failed|failure)|重新跑 CI",
     "雲端測試沒有通過", "跟 Claude 說一聲：它會看雲端的紀錄、修好再推", "claude"),
    ("cloud_wait", r"(雲端|GitHub 上的)測試(還在跑|還沒跑完|跑完之前|排隊)|(還|一直)沒有雲端測試紀錄|GitHub 上找不到.{0,20}測試結果|還在排隊|in_progress|queued|等雲端",
     "雲端測試還沒跑完", "等卡片上的雲端測試變成 ✓，再按「收更新」", "wait"),
    ("changed", r"跟 Claude 拿到的版本不一樣|你可能另外改過|local changes|would be overwritten|未提交的修改",
     "你電腦上的檔案改過，和 Claude 的版本不一樣", "把收更新視窗列出的檔案傳給 Claude，讓它合併後重新放上 pending", "claude"),
    ("tests", r"測試(沒有全部通過|沒過|沒有通過|失敗)|沒過的測試|(?-i:FAILED)|\d+ failed",
     "這台電腦上的測試沒過", "把紀錄給 Claude 看（AI 連線開著的話，它自己讀得到）；修好會推新的 pending", "log"),
    ("cancel", r"已取消|你按了.*(取消|N)|cancell?ed|aborted",
     "收更新被取消了（例如按了 N）", "準備好了再按「收更新」", "retry"),
    ("network", r"連不上|讀不到(雲端測試| GitHub 上的測試結果)|無法連線|沒有網路|timed? ?out|Could not resolve|getaddrinfo|ConnectionError|URLError",
     "連不上 GitHub", "網路好了再按「收更新」", "retry"),
    ("rate", r"查詢次數|rate limit|API rate",
     "GitHub 查詢次數暫時用完了", "過一陣子（卡片會寫幾點恢復）再按「收更新」", "wait"),
    ("missing", r"沒有 pytest|找不到 (python|git|pytest)|is not recognized|不是內部或外部命令|No module named",
     "這台電腦少了收更新要用的東西", "把紀錄給 Claude 看，它會說要裝什麼", "log"),
    ("nothing", r"沒有(待收|要收|新的版本|東西可以收)|pending (是空的|不存在)|已經是最新|nothing to receive",
     "沒有東西可以收", "Claude 推了新版本之後再收", "retry"),
)

# 測試沒過，但只是「量速度」的那幾項、而且軟體自己說電腦這次比平常慢很多（v0.55.0，使用者 2026-12-24）。
# 2026-12-24 Magic Tool v0.105.0：電腦同時在跑 Tallomi 的測試，慢了 5.4 倍 → 以前說「再收也會一樣」、不給按，其實晚點再收就過。
PC_BUSY = ("pc_busy", "", "電腦忙，等一下再收一次",
           "不是程式壞掉，是量速度時電腦太忙。等別的測試或很吃電腦的程式跑完，再按「再收一次」", "retry")
PC_SLOW = re.compile(r"電腦.{0,8}比平常慢\s*(\d+(?:\.\d+)?)\s*倍")
PC_SLOW_MIN = 1.5
FAILED_ITEMS = re.compile(r"✗.*?項沒有通過：(.+)")
SPEED_ITEM = re.compile(r"流暢度|速度|效能|卡頓")


def pc_busy(text):
    """沒過的「全部」都是量速度的項目，而且那次電腦比平常慢 1.5 倍以上 → True。有別的項目沒過、看不出是哪幾項 → False（照舊當成測試沒過）。"""
    slow = [float(x) for x in PC_SLOW.findall(text)]
    items = [x.strip() for m in FAILED_ITEMS.findall(text) for x in m.split("、") if x.strip()]
    return bool(slow and max(slow) >= PC_SLOW_MIN and items and all(SPEED_ITEM.search(x) for x in items))


UNKNOWN = ("unknown", "", "沒有認出原因", "按「看紀錄」看收更新視窗最後幾行；看不懂就給 Claude 看", "log")
NO_TAIL = ("no_tail", "", "這次沒有存到收更新視窗的內容",
           "按「再收一次」，視窗留著的時候看最後幾行（Mac、舊的 Windows 存不到）", "retry")


def logs_dir():
    return os.path.join(config.data_dir(), "logs")


def tail_path(app_id):
    """這個軟體最近一次收更新視窗的內容（只留最近一次）。"""
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(app_id))
    return os.path.join(logs_dir(), f"receive-{safe}.txt")


def clear(app_id):
    try:
        os.remove(tail_path(app_id))
    except OSError:
        pass


def read_tail(app_id, lines=TAIL_LINES, path=None):
    """最後幾行（list）；沒有檔 → []。PowerShell 5 可能寫 BOM，用 utf-8-sig 讀；讀不懂的字換成 ?。"""
    path = path or tail_path(app_id)
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 64 * 1024))
            data = f.read()
    except OSError:
        return []
    text = data.decode("utf-8-sig", "replace")
    out = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]
    while out and not out[-1]:
        out.pop()
    out = out[-lines:]
    # 太長的截掉（AI、卡片看得到就夠了）
    total, keep = 0, []
    for ln in reversed(out):
        total += len(ln) + 1
        if total > TAIL_BYTES:
            break
        keep.append(ln)
    return list(reversed(keep))


# 收更新到一半一定會印的話（「雲端測試還沒跑完：每 30 秒查一次…」）：後面如果有別的結論，要看後面那個。
# 2026-12-25 00:04 Magic Tool：等了 7 分鐘，最後是「雲端測試：沒有通過：Mac」，卡片卻寫「還沒跑完，等變成 ✓ 再收」（v0.59.0）。
PASSING = ("cloud_wait", "cloud_fail")


def _last(pattern, lines):
    return max((i for i, ln in enumerate(lines) if re.search(pattern, ln, re.IGNORECASE)), default=-1)


def _conclusion(item, lines):
    """item 是「到一半的話」→ 換成最後說的那一種原因（同一行的話照 REASONS 的順序）。"""
    best, at = item, _last(item[1], lines)
    for other in REASONS:
        i = _last(other[1], lines) if other[0] not in ("busy", "nothing") else -1
        if i > at:
            best, at = other, i
    return best


def diagnose(lines, published=False):
    """收更新視窗最後幾行 → {key, title, next, action}。發佈了 → None。
    每一種原因照 REASONS 的順序比；雲端測試那兩種是中途就會印的，後面有別的結論就用後面的。"""
    if published:
        return None
    lines = [ln for ln in (lines or []) if not ln.startswith("(console_tail:")]   # 讀不到畫面時 ps1 留的說明
    if not lines:
        return _pack(NO_TAIL)
    lines = lines[-TAIL_LINES:]
    text = "\n".join(lines)
    for item in REASONS:
        if re.search(item[1], text, re.IGNORECASE):
            if item[0] in PASSING:
                item = _conclusion(item, lines)
            return _pack(PC_BUSY if item[0] == "tests" and pc_busy(text) else item)
    return _pack(UNKNOWN)


def local_only(why, ci_state):
    """雲端測試過了、只有這台電腦上的測試沒過（v0.29.0）：說清楚「不用做別的，把紀錄給 Claude」。其他原因照舊。"""
    if not why or why.get("key") != "tests" or ci_state != "success":
        return why
    return dict(why, key="tests_local", title="雲端測試過了，只有這台電腦上的測試沒過",
                next="你不用做別的：按「看紀錄」→「複製給 Claude」貼給它，修好會推新的 pending")


def for_claude(name, version, why, lines, keep=40):
    """貼給 Claude 的一段：哪個軟體、哪一版、原因、收更新最後 keep 行（v0.29.0）。"""
    lines = [ln.rstrip() for ln in (lines or []) if not ln.startswith("(console_tail:")]
    head = f"{name} v{version} 收更新沒有發佈" + (f"：{why['title']}" if why else "")
    return scrub.text(head + f"\n收更新最後 {min(keep, len(lines))} 行：\n" + "\n".join(lines[-keep:]))      # 貼給 AI 的：路徑、使用者名稱遮掉（v0.59.0）


def _pack(item):
    key, _pat, title, nxt, action = item
    return {"key": key, "title": title, "next": nxt, "action": action}


def describe(why):
    """卡片、動態島用的一句話。"""
    if not why:
        return ""
    return f"{why['title']}：{why['next']}"
