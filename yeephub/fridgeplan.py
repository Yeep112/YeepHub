"""冰箱首頁的排法（v0.69.0，使用者 2026-12-26 選的「以後放進換樣子」）：一台剖開的稀釋冷凍機，每個軟體是一顆掛著的樣品，
掛在哪一層＝它現在的狀態：卡住的在室溫、雲端還在測的 50 K、等你收的 4 K、最新的在最底下 10 mK。

純計算，不 import tkinter：`plan` 決定每一層多高、每顆多大、在哪裡；`shapes` 是底圖要畫的東西（gui_fridge 和「換樣子」的預覽圖共用）。
以後軟體變多：先縮小，還放不下就往下捲（1～60 個都要成立，tests/test_fridge.py）。"""
from __future__ import annotations

# 名字: (溫度, 底色, 擁有者看到的一句話, 一般使用者看到的)
STAGES = {
    "hot": ("300 K", "#ff8f68", "卡住了，或還沒裝", "還沒裝，或沒開起來"),
    "warm": ("50 K", "#ffc684", "雲端還在測", ""),
    "cool": ("4 K", "#b5e0e2", "等你收，或有新版", "有新版"),
    "cold": ("1 K", "#4f9bd6", "只改規則，可以晚點收", ""),
    "base": ("10 mK", "#14275c", "最新的，隨時可以用", "最新的，隨時可以用"),
}
OWNER = ("hot", "warm", "cool", "cold", "base")
USER = ("hot", "cool", "base")
SIZES = (118, 104, 92, 82, 72, 62, 54, 46)            # 一顆多大（100% 的像素），放得下的最大那個
LABEL_W, WIDE = 206, 640                              # 左邊放溫度的寬度；視窗比 WIDE 窄就用下面那一種
SLIM_W, SLIM = 138, 450                               # 窄一點的：字小一點；再窄就寫在每一層上面
PLATE, TOP, BOTTOM, HEAD = 16, 14, 18, 29             # 銅板厚度；最上面、最下面留多少；溫度寫在上面時那一行多高
ROD = 30                                              # 兩邊的桿子佔多寬（從板子的邊算起）
STEEL, GOLD = ("#8fa0b8", "#dfe5ef"), ("#b8761f", "#ffdc8a")


class Plan:
    """w、h：整張多大；k：縮放；size：一顆的直徑；line：名字一行多高；left：左邊放溫度的寬度（0＝寫在每一層上面）。
    stages：[{"key", "y", "h", "x0", "x1", "n", "lines", "rows", "text"}]（y 是那層銅板的上緣；lines 是這一層的名字幾行；rows 是另外要一片薄板子的高度；
    text 是溫度從哪裡開始寫）；cells：{id: (x, y, w, h)}（吊桿＋樣品＋名字）。"""

    __slots__ = ("w", "h", "k", "size", "hang", "line", "left", "stages", "cells", "cx")

    @property
    def wide(self):
        return self.left > 0


def _cell(size, k):
    """size：100% 的像素。"""
    return max(size + 28, 106) * k          # 106：LowTempAnalysis 這麼長的名字還放得下


def plan(groups, w, h, k=1.0, lines=2):
    """groups：[(哪一層, [id…])]，從上到下，空的也要給。w、h：可以用的大小。k：螢幕縮放。lines：名字最多幾行（一個數字，或每一層各一個）。
    → Plan（h 可能比給的高：要捲）。溫度寫在左邊還是每一層上面：哪一種樣品大就用哪一種（v0.70.0；以前視窗窄一點就一律寫上面，樣品只剩 46 像素）。"""
    lines = [lines] * len(groups) if isinstance(lines, int) else list(lines)
    best = None
    for left, need in ((LABEL_W, WIDE), (SLIM_W, SLIM), (0, 0)):
        if w < need * k:
            continue
        p = _plan(groups, w, h, k, lines, left)
        if best is None or (p.h <= best.h and p.size > best.size) or p.h < best.h:
            best = p
    return best


def _plan(groups, w, h, k, lines, left):
    p = Plan()
    p.w, p.k, p.cells, p.left = int(w), k, {}, left * k
    p.line = round(17 * k)
    margin = 28 * k
    room = max(80 * k, w - p.left - 2 * margin)
    p.cx = p.left + margin + room / 2
    n = len(groups)
    widths = [room * (1 - 0.15 * i / max(1, n - 1)) for i in range(n)]            # 越冷的越窄，跟真的一樣
    inside = [max(60 * k, widths[min(i + 1, n - 1)] - 2 * (ROD if i < n - 1 else 14) * k) for i in range(n)]      # 兩邊的桿子中間才放樣品，字不會被桿子擋到；最底下那層沒有桿子
    head = 0 if left else HEAD * k
    empty = {LABEL_W: 74, SLIM_W: 62}.get(left, 44) * k                           # 沒有東西的那一層：放得下溫度和一句話
    fixed = (TOP + BOTTOM) * k

    def layout(size):
        cw, out, size = _cell(size, k), [], size * k
        for (key, ids), bw, ln in zip(groups, inside, lines):
            ch = 12 * k + size + 5 * k + ln * p.line + 8 * k
            cols = max(1, int(bw // cw))
            rows = -(-len(ids) // cols)
            out.append((cols, rows, ch, max(empty if left else 0, PLATE * k + head + rows * ch) if rows else empty))
        return cw, out, fixed + sum(x[3] for x in out)
    for size in SIZES:
        cw, stages, total = layout(size)
        if total <= h and size * k <= max(80 * k, room / 3):
            break
    else:
        size = 62                                                                  # 全部塞不下：用看得清楚的大小，往下捲
        cw, stages, total = layout(size)
    p.size, p.hang = int(size * k), round(12 * k)
    p.h = int(max(h, total))
    spare = p.h - total                                                            # 多出來的高度：有東西的分多一點
    weight = [1.0 + 0.6 * rows if rows else 0.55 for _c, rows, _ch, _h in stages]
    y, p.stages = TOP * k, []
    for (key, ids), bw, free_w, ln, (cols, rows, ch, sh), wt in zip(groups, widths, inside, lines, stages, weight):
        sh += spare * wt / sum(weight)
        x0, x1 = p.cx - bw / 2, p.cx + bw / 2
        free = max(0.0, sh - PLATE * k - head - rows * ch)
        gap = min(free / (rows + 1), 26 * k) if rows else 0                        # 高的時候一排一排散開一點，但還是掛在板子下面
        p.stages.append({"key": key, "y": round(y), "h": round(sh), "x0": round(x0), "x1": round(x1), "n": len(ids), "lines": ln,
                         "rows": [round(y + PLATE * k + head + r * (ch + gap)) for r in range(0 if head and rows else 1, rows)],
                         "text": round((22 if left == LABEL_W else 14) * k) if left else round(p.cx - free_w / 2)})
        for i, aid in enumerate(ids):
            row, col = divmod(i, cols)
            here = min(cols, len(ids) - row * cols)
            step = min(cw * 1.45, free_w / here) if here > 1 else 0
            x = p.cx + (col - (here - 1) / 2) * max(step, cw if here > 1 else 0)
            cy = y + PLATE * k + head + row * (ch + gap)
            p.cells[aid] = (round(x - cw / 2), round(cy), int(cw), int(ch))              # 往下取整：四捨五入也不會疊到隔壁
        y += sh
    p.stages[-1]["h"] = p.h - p.stages[-1]["y"]
    return p


def shapes(p, tone=lambda c: c, mix=None):
    """底圖：由下往上疊的 [("rect", x0, y0, x1, y1, 顏色) 或 ("corner", 角, x, y, r, 粗, 顏色)]。
    tone：深色、韓系外觀調過的顏色；mix(a, b, t)：兩個顏色混在一起。"""
    k, out, st = p.k, [], p.stages
    bands = [tone(STAGES[s["key"]][1]) for s in st]
    ends = [s["y"] for s in st[1:]] + [p.h]
    tops = [0] + ends[:-1]
    for color, y0, y1 in zip(bands, tops, ends):
        out.append(("rect", 0, y0, p.w, y1, color))
    white, steel, gold = tone("#ffffff"), [tone(c) for c in STEEL], [tone(c) for c in GOLD]
    # 一層一層的隔熱罐：從每層板子的兩端往下，底是圓的
    for i, s in enumerate(st[:-1]):
        th, r = max(2, round((4 if i == 0 else 2.5) * k)), round(26 * k)
        x0, x1, bottom = s["x0"] + round(10 * k * i * 0.4), s["x1"] - round(10 * k * i * 0.4), p.h - round((8 + 5 * i) * k)
        if x0 < 2 or bottom - r <= s["y"]:
            continue
        see = 0.75 - 0.12 * i                                                      # 越裡面越淡
        for color, y0, y1 in zip(bands, tops, ends):
            a, b = max(y0, s["y"]), min(y1, bottom - r)
            if b > a:
                line = mix(color, white, see) if mix else white
                out.append(("rect", x0, a, x0 + th, b, line))
                out.append(("rect", x1 - th, a, x1, b, line))
        line = mix(bands[-1], white, see) if mix else white
        out += [("corner", "sw", x0, bottom - r, r, th, line), ("corner", "se", x1 - r, bottom - r, r, th, line),
                ("rect", x0 + r, bottom - th, x1 - r, bottom, line)]
    # 吊著銅板的桿子（靠兩邊，不擋到樣品和字）
    for side in (0, 1):
        for s, nxt in zip(st, st[1:]):
            x = nxt["x0"] + round(16 * k) if side == 0 else nxt["x1"] - round(16 * k) - round(8 * k)
            out.append(("rect", x, s["y"], x + round(8 * k), nxt["y"], steel[0]))
            out.append(("rect", x, s["y"], x + max(1, round(3 * k)), nxt["y"], steel[1]))
    for i, s in enumerate(st):
        dark, light = steel if i == 0 else gold
        over = round(14 * k) if i == 0 else 0                                      # 最上面那片是外殼的蓋子，寬一點
        x0, x1, y, ph = max(0, s["x0"] - over), min(p.w, s["x1"] + over), s["y"], round(PLATE * k)
        out.append(("rect", x0, y, x1, y + ph, dark))
        out.append(("rect", x0, y, x1, y + max(2, round(6 * k)), light))
        nxt = st[min(i + 1, len(st) - 1)]
        for ry in s["rows"]:                                                       # 第二排以後（溫度寫在上面時第一排也是）：多一片薄的板子給它們掛
            out.append(("rect", nxt["x0"] + round(16 * k), ry - max(2, round(5 * k)), nxt["x1"] - round(16 * k), ry, gold[0]))
            out.append(("rect", nxt["x0"] + round(16 * k), ry - max(2, round(5 * k)), nxt["x1"] - round(16 * k), ry - max(1, round(3 * k)), gold[1]))
    return out
