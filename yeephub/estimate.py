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


def receive_range(receive_history, ci_seconds):
    if receive_history:
        return min(receive_history), max(receive_history) * 1.2, f"依這台電腦前 {len(receive_history)} 次收更新"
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
    return a if a == b else f"約 {a} ～ {b}"


def fmt_bytes(n):
    if n is None:
        return "?"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"
