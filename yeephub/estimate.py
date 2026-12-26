"""大約要多久：用這台電腦過去的速度；還沒有紀錄時，下載用一般網速估、收更新用雲端測試花的時間估。
回傳 (最少秒, 最多秒, 根據什麼)；不能估 → (None, None, 原因)。"""
from __future__ import annotations

SLOW_BPS = 0.5e6          # 還沒有紀錄時：慢的網路 0.5 MB/s
FAST_BPS = 5e6            #               快的網路 5 MB/s
INSTALL_BPS = 20e6        # 解壓縮、寫檔大約 20 MB/s（沒有紀錄時）


def update_range(download_bytes, unpacked_bytes, bps_history, install_history):
    if not download_bytes:
        return None, None, "還不知道要下載多少"
    if bps_history:
        lo_bps, hi_bps = max(bps_history), min(bps_history)
        basis = f"依這台電腦前 {len(bps_history)} 次的下載速度"
    else:
        lo_bps, hi_bps = FAST_BPS, SLOW_BPS
        basis = "這台電腦還沒有紀錄，用一般網速估"
    lo = download_bytes / lo_bps
    hi = download_bytes / hi_bps * 1.3
    if install_history:
        lo += min(install_history)
        hi += max(install_history) * 1.3
    else:
        inst = (unpacked_bytes or download_bytes * 2) / INSTALL_BPS
        lo += inst
        hi += inst * 3
    return max(lo, 1.0), max(hi, 2.0), basis


RECENT = 5                # 收更新只看最近 5 次（v0.16.0：電腦、測試變了以後，很久以前的不準）


OUTLIER = 4               # 比中位數大 4 倍以上的不算（v0.29.0：以前視窗停在「按任意鍵」的時間也算進去，一次 2 小時就把範圍拉得很寬）


def typical(history):
    """最近 5 次裡拿掉特別久的（> 中位數 × OUTLIER）。"""
    recent = list(history or [])[-RECENT:]
    if len(recent) >= 3:                       # v0.56.0：最近兩次都差很多（測試變輕了、換電腦了）→ 只看最近兩次
        new, old = recent[-2:], recent[:-2]    # 使用者的影片：39、45 分鐘之後是 3 分鐘、3 分鐘，還寫「大約還要 39 分鐘」
        if max(new) * 2 < min(old) or min(new) > max(old) * 2:
            return new
    if len(recent) < 3:
        return recent
    mid = sorted(recent)[len(recent) // 2]
    return [x for x in recent if x <= mid * OUTLIER] or recent


def receive_range(receive_history, ci_seconds):
    recent = typical(receive_history)
    if recent:
        return min(recent), max(recent) * 1.2, f"依這台電腦最近 {len(recent)} 次收更新"
    if ci_seconds:
        return ci_seconds, ci_seconds * 2 + 60, "這台電腦還沒有紀錄，用雲端測試花的時間估"
    return None, None, "還沒有紀錄"


def fmt_seconds(s):
    if s is None:
        return "?"
    s = int(round(s))
    if s < 60:
        return f"{max(s, 1)} 秒"
    m = (s + 30) // 60
    if m < 60:
        return f"{m} 分鐘"
    return f"{m // 60} 小時 {m % 60} 分"


def fmt_range(lo, hi):
    if lo is None:
        return "無法估計"
    a, b = fmt_seconds(lo), fmt_seconds(hi)
    for unit in (" 分鐘", " 秒"):                          # 單位一樣只寫一次：約 5～11 分鐘
        if a != b and a.endswith(unit) and b.endswith(unit):
            a = a[:-len(unit)]
    return a if a == b else f"約 {a}～{b}"


def fmt_bytes(n):
    if n is None:
        return "?"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def expected(history, fallback=None):
    """這次大概要多久：最近 5 次的中位數（一次特別慢不會把估計拉走）；沒有紀錄 → fallback。"""
    recent = sorted(typical(history))
    if not recent:
        return fallback
    mid = len(recent) // 2
    return recent[mid] if len(recent) % 2 else (recent[mid - 1] + recent[mid]) / 2


def remaining_text(expected_s, elapsed_s):
    """「大約還要 4 分鐘」；不知道要多久 → ""；超過預計 → 「比平常久一點」。"""
    if not expected_s or elapsed_s is None:
        return ""
    left = expected_s - elapsed_s
    if left <= -max(60, expected_s * 0.2):
        return "比平常久一點"
    if left < 30:
        return "快好了"
    return "大約還要 " + fmt_seconds(left)

