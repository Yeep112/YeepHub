"""封面牆怎麼排（v0.67.0）：給幾張封面、多寬多高的地方 → 每一張的位置和大小。純計算，不碰 Tk。

規矩（使用者 2026-12-26「未來會有更多軟體喔」）：
  ‧ 幾張都排得滿：第一排是一張大的加旁邊幾張，下面一排一排；每一排兩邊切齊、沒有洞。
  ‧ 一個畫面放得下就剛好填滿；太多了每張不會縮到看不清楚，改成往下捲。
  ‧ 大小跟著螢幕縮放（k：150% ＝ 1.5）。
"""
from __future__ import annotations

import functools
import math

MIN_W, MIN_H = 150, 176            # 一張最小（100%）：名字放得下、圖還看得出來
ROW_H = 208                        # 要捲動時一排多高
HERO_H = 372                       # 要捲動時最上面那一排多高
HERO_MAX_W = 940
GRID_W, GRID_H = 212, 196          # 搜尋、篩選時：大小固定，打字的時候不會一直變大變小

# 一排 k 張的寬度比例：先試有大有小的，太窄就用平均的
MIXES = {1: ((1,),), 2: ((3, 2), (2, 3), (1, 1)), 3: ((2, 1, 1), (1, 1, 2), (1, 2, 1), (4, 3, 3), (3, 3, 4), (1, 1, 1)),
         4: ((2, 2, 1, 1), (1, 1, 2, 2), (1, 2, 2, 1), (4, 3, 3, 4), (1, 1, 1, 1)),
         5: ((2, 1, 1, 1, 2), (1, 2, 1, 2, 1), (2, 1, 2, 1, 1), (4, 3, 3, 3, 4), (1, 1, 1, 1, 1))}


def _split(total, weights, gap):
    """total 照比例分成幾段（中間留 gap），剛好分完：[(從哪裡, 多長)]。"""
    room, all_ = total - gap * (len(weights) - 1), sum(weights)
    out, at, used = [], 0, 0
    for i, w in enumerate(weights):
        used += w
        end = round(room * used / all_) + gap * i
        out.append((at, end - at))
        at = end + gap
    return out


def _shape_cost(w, h, k):
    """一張封面的長寬好不好看：接近 1.25：1 最好；太扁、太長、太小都扣分。"""
    a = math.log(max(1, w) / max(1, h) / 1.25)
    cost = a * a
    if w > 1.9 * h or h > 1.75 * w:
        cost += 1.2
    if w < MIN_W * k or h < MIN_H * k:
        cost += 30 * (max(0.0, MIN_W * k / max(1, w) - 1) + max(0.0, MIN_H * k / max(1, h) - 1)) + 4
    return cost


def _mixes(n):
    if n in MIXES:
        return MIXES[n]
    a = tuple(2 if i % 3 == 0 else 1 for i in range(n))
    return a, a[::-1], (1,) * n


@functools.lru_cache(maxsize=4096)
def _row(n, w, h, gap, k, skip=None):
    """一排 n 張：→ (分數, 比例)。skip：上一排用過的比例，這一排盡量不要一樣。"""
    best = None
    for i, mix in enumerate(_mixes(n)):
        parts = _split(w, mix, gap)
        cost = sum(_shape_cost(pw, h, k) for _x, pw in parts) / n + 0.05 * i + (0.25 if mix == skip and n > 1 else 0.0)
        if best is None or cost < best[0]:
            best = (cost, mix)
    return best


def _counts(m, q):
    """m 張分成 q 排：差不多多，多的放在下面。"""
    base, extra = divmod(m, q)
    return [base + (1 if i >= q - extra else 0) for i in range(q)]


@functools.lru_cache(maxsize=256)
def plan(n, width, height, gap=12, k=1.0):
    """→ (tuple((x, y, w, h), …), 全部多高)。第 0 張是最大的那一張。"""
    if n <= 0 or width <= 0:
        return (), 0
    width, height, gap = int(width), max(1, int(height)), int(gap)
    if n == 1:
        h = int(max(MIN_H * k, min(height, width * 0.72)))
        return ((0, 0, width, h),), h
    per_row = max(1, int((width + gap) // (MIN_W * k + gap)))
    many = n > 12                                     # 很多張：每種排法差不多好，少試幾種
    ideal = max(1, min(per_row, round((width + gap) / (200 * k + gap))))        # 一排放幾張最剛好
    best = None
    max_cols = max(0, min(4, int((width - 300 * k) // (MIN_W * k + gap)))) if width > 520 * k else 0
    for cols in range(0, max_cols + 1):
        for share in ((1.0,) if cols == 0 else (0.44, 0.56, 0.66) if many else (0.44, 0.5, 0.56, 0.62, 0.68)):
            hero_w = width if cols == 0 else int(width * share)
            side_w = 0 if cols == 0 else width - hero_w - gap
            if cols and (side_w - gap * (cols - 1)) / cols < MIN_W * k:
                continue
            for side in ((0,) if cols == 0 else range(cols, min(cols * 3, n - 1) + 1, cols if many else 1)):
                m = n - 1 - side
                lo = -(-m // per_row)
                near = -(-m // ideal)                 # 只看「一排剛好」前後幾種
                rows = (0,) if m == 0 else range(max(lo, near - 1), min(m, max(lo, near + 1)) + 1) if many else \
                    range(lo, min(m, -(-m // max(1, min(2, per_row)))) + 1)
                for q in rows:
                    got = _score(n, width, height, gap, k, cols, hero_w, side_w, side, m, q)
                    if got is not None and (best is None or got[0] < best[0]):
                        best = got
    if best is None:                                  # 窄到連兩張都放不下：一張一排
        h, y, out = int(MIN_H * k), 0, []
        for _i in range(n):
            out.append((0, y, width, h))
            y += h + gap
        return tuple(out), y - gap
    return tuple(best[1]), best[2]


def _score(n, width, height, gap, k, cols, hero_w, side_w, side, m, q):
    stacks = _counts(side, cols)[::-1] if cols else []
    deep = max(stacks) if stacks else 1
    see = max(MIN_H * k, height * 0.94)                                 # 很矮的視窗：第一排不要比看得到的還高，名字才看得到
    low = max(min(1.45 * MIN_H * k, see), (deep * (MIN_H * k + gap) - gap))     # 上面那一排至少多高
    room = height - q * gap
    best = None
    if q == 0:
        tops = [max(low, height)] if height >= low else [low]
        plans = [(int(t), 0) for t in tops]
    else:
        plans = []
        for part in (0.42, 0.48, 0.54, 0.6, 0.66):
            top = room * part
            row = (room - top) / q
            if top >= low and row >= MIN_H * k:
                plans.append((int(top), int(row)))
        if not plans or n > 14:                       # 一個畫面放不下（或太多張了）：每張不縮，往下捲
            top, row = int(max(low, min(HERO_H * k, height * 0.62), min(1.6 * MIN_H * k, see))), int(ROW_H * k)
            spare = height - (top + q * (row + gap))
            if spare > 0:                             # 結果放得下、還空一點：每一排都拉高一點，剛好填滿
                more = int(spare * top / (top + q * row))
                top, row = top + more, row + (spare - more) // q
            plans.append((top, row))
    for top, row in plans:
        cost = 1.6 * _shape_cost(hero_w, top, k)
        if hero_w > HERO_MAX_W * k:
            cost += (hero_w / (HERO_MAX_W * k) - 1) * 3
        rects = [(0, 0, hero_w, top)]
        areas = []
        for c, (sx, sw) in enumerate(_split(side_w, (1,) * cols, gap) if cols else []):
            t = stacks[c]
            mix = (1,) if t == 1 else ((6, 5) if c % 2 == 0 else (5, 6)) if t == 2 else (1,) * t
            for sy, sh in _split(top, mix, gap):
                rects.append((hero_w + gap + sx, sy, sw, sh))
                cost += _shape_cost(sw, sh, k) / max(1, n - 1) * 2.2
                areas.append(sw * sh)
        y, last = top + gap, None
        for cnt in _counts(m, q) if q else []:
            c, mix = _row(cnt, width, row, gap, k, last)
            cost += c * cnt / max(1, n - 1) * 2.2
            for x, w in _split(width, mix, gap):
                rects.append((x, y, w, row))
                areas.append(w * row)
            y, last = y + row + gap, mix
        total = y - gap if q else top
        if q and total < height and height - total <= q + 2:           # 四捨五入少的那幾個像素給最後一排
            fix = height - total
            rects = [(x, yy, w, h + fix) if yy == rects[-1][1] else (x, yy, w, h) for x, yy, w, h in rects]
            total = height
        if total > height:
            cost += 0.9 + 0.35 * (total / height - 1)
        elif total < height:
            cost += 3 * (1 - total / height)
        if areas:
            cost += 0.5 * max(0.0, math.log(max(areas) / max(1, min(areas))) - 0.8)       # 小的跟大的差太多
            first = min(height, total) * width
            hero = hero_w * top / max(1, first)
            want = 0.42 if n <= 8 else 0.3
            cost += 2.2 * (hero - want) ** 2 * 4
            cost += 0.8 * max(0.0, max(areas) / (hero_w * top) - 0.72)                    # 最大的那張要看得出來最大
        if best is None or cost < best[0]:
            best = (cost, rects, int(total))
    return best


def grid(n, width, gap=12, k=1.0):
    """搜尋、篩選的結果：每張一樣大，靠左上一排一排。"""
    if n <= 0:
        return (), 0
    cols = max(1, int((width + gap) // (GRID_W * k + gap)))
    parts, h = _split(int(width), (1,) * cols, gap), int(GRID_H * k)
    out = [(parts[i % cols][0], (i // cols) * (h + gap), parts[i % cols][1], h) for i in range(n)]
    return tuple(out), out[-1][1] + h
