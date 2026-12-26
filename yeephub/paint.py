"""畫按鈕、圓角、圖示、中文換行（v0.50.0）。只用 tkinter（標準函式庫），不靠 Pillow。

Tk 的元件只有直角，Windows 上 Canvas 的圓弧也沒有反鋸齒。這裡自己算每個像素蓋住多少，做成 PhotoImage：
  ‧ Painter.rounded：圓角的底圖（漸層、外框、底邊、進度、圖示），同樣的只做一次。
  ‧ Painter.corner：一個角（貼在方框的四個角上，看起來就是圓角）。
  ‧ ICONS：自己畫的線條圖示。以前用 ⟳ ✿ ☰ 這些符號，每台電腦的字型畫出來都不一樣，有的甚至是空格。
  ‧ break_text：中文換行。Tk 只在空白斷行，「Claude 準備好…」會變成 Claude 自己一行；
    這裡照中文的規則：字和字中間都可以斷，標點不放在行首，英文單字不拆開。
"""
from __future__ import annotations

import functools
import math
import re
import tkinter as tk
import zlib

from .covers import contrast, luminance  # noqa: F401  — 別的檔用 paint.contrast（同一套算法只寫一次）


# ---- 顏色 ----
@functools.lru_cache(maxsize=4096)
def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


@functools.lru_cache(maxsize=30000)
def _mix255(c1, c2, k):
    (r1, g1, b1), (r2, g2, b2) = rgb(c1), rgb(c2)
    return "#%02x%02x%02x" % (r1 + (r2 - r1) * k // 255, g1 + (g2 - g1) * k // 255, b1 + (b2 - b1) * k // 255)


def mix(c1, c2, t):
    """c1 和 c2 之間（t＝0～1）。圓角、圖示的邊會叫好幾萬次，所以同樣的組合記著。"""
    if t <= 0 or c1 == c2:
        return c1
    if t >= 1:
        return c2
    return _mix255(c1, c2, round(t * 255))


@functools.lru_cache(maxsize=256)
def readable(color, on="#ffffff", ratio=4.5):
    """把顏色調深（字是亮的）或調亮（字是深的），直到上面的字看得清楚（WCAG 對比 4.5）。"""
    to = "#000000" if luminance(on) > 0.4 else "#ffffff"
    for i in range(0, 20):
        c = mix(color, to, i * 0.05)
        if contrast(c, on) >= ratio:
            return c
    return to


INK = "#1c2333"


@functools.lru_cache(maxsize=256)
def on_color(color):
    """在這個顏色上放字：→ (底色, 字的顏色)。中等以上的顏色調深一點配白字；很亮的（黃、橘）不硬調成咖啡色，改配深色字。"""
    if contrast(color, "#ffffff") >= 2.7:
        return readable(color), "#ffffff"
    return readable(color, INK), INK


# ---- 圖示：24×24 的格子，線條寬 2、圓頭。("line", [(x, y), …])、("fill", [(x, y), …])、("dot", x, y, r) ----
def _arc(cx, cy, r, a0, a1, n=20):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _star():
    pts = []
    for i in range(10):
        r = 9.2 if i % 2 == 0 else 4.1
        a = math.radians(-90 + 36 * i)
        pts.append((12 + r * math.cos(a), 12.6 + r * math.sin(a)))
    return pts + pts[:1]


ICONS = {
    "refresh": [("line", _arc(12, 12, 8, -30, 270)), ("line", [(19.6, 3.6), (19, 8.4), (14.2, 7.6)])],
    "receive": [("line", [(12, 3), (12, 14)]), ("line", [(7.5, 9.8), (12, 14.3), (16.5, 9.8)]),
                ("line", [(4, 15), (4, 20), (20, 20), (20, 15)])],
    "looks": [("line", _arc(12, 12, 8.5, 0, 360, 36)), ("fill", _arc(12, 12, 8.5, -90, 90, 20))],
    "cards": [("line", [(4, 4), (10, 4), (10, 10), (4, 10), (4, 4)]), ("line", [(14, 4), (20, 4), (20, 10), (14, 10), (14, 4)]),
              ("line", [(4, 14), (10, 14), (10, 20), (4, 20), (4, 14)]),
              ("line", [(14, 14), (20, 14), (20, 20), (14, 20), (14, 14)])],
    "wall": [("line", [(3.5, 4), (13.5, 4), (13.5, 20), (3.5, 20), (3.5, 4)]), ("fill", [(3.5, 4), (13.5, 4), (13.5, 20), (3.5, 20)]),
             ("line", [(17.5, 4), (20.5, 4), (20.5, 10), (17.5, 10), (17.5, 4)]), ("line", [(17.5, 14), (20.5, 14), (20.5, 20), (17.5, 20), (17.5, 14)])],
    "compact": [("line", [(4, 5), (20, 5), (20, 10.5), (4, 10.5), (4, 5)]),
                ("line", [(4, 14), (20, 14), (20, 19.5), (4, 19.5), (4, 14)])],
    "list": [("line", [(9, 6), (20, 6)]), ("line", [(9, 12), (20, 12)]), ("line", [(9, 18), (20, 18)]),
             ("dot", 4.6, 6, 1.5), ("dot", 4.6, 12, 1.5), ("dot", 4.6, 18, 1.5)],
    "more": [("dot", 5, 12, 1.9), ("dot", 12, 12, 1.9), ("dot", 19, 12, 1.9)],
    "health": [("line", [(2.5, 12.5), (7, 12.5), (10, 5), (14, 19), (17, 12.5), (21.5, 12.5)])],
    "command": [("line", [(5, 7), (10, 12), (5, 17)]), ("line", [(12.5, 17.5), (19.5, 17.5)])],
    "history": [("line", _arc(12, 12, 8.5, 0, 360, 36)), ("line", [(12, 7), (12, 12.4), (15.6, 14.4)])],
    "search": [("line", _arc(10.5, 10.5, 6.5, 0, 360, 32)), ("line", [(15.4, 15.4), (20.5, 20.5)])],
    "folder": [("line", [(3, 19), (3, 5), (9, 5), (11.5, 8), (21, 8), (21, 19), (3, 19)])],
    "link": [("line", [(7, 17), (17.5, 6.5)]), ("line", [(9, 6), (18, 6), (18, 15)])],
    "play": [("fill", [(7, 4.2), (20, 12), (7, 19.8)]), ("line", [(7, 4.6), (19.4, 12), (7, 19.4), (7, 4.6)])],
    "star": [("line", _star())],
    "star_on": [("fill", _star()), ("line", _star())],
    "down": [("line", [(6, 9.5), (12, 15.5), (18, 9.5)])],
    "up": [("line", [(6, 14.5), (12, 8.5), (18, 14.5)])],
    "close": [("line", [(6, 6), (18, 18)]), ("line", [(18, 6), (6, 18)])],
    "check": [("line", [(4.5, 12.5), (10, 18), (19.5, 6.5)])],
    "plus": [("line", [(12, 5), (12, 19)]), ("line", [(5, 12), (19, 12)])],
    "fridge": [("line", [(12, 2.5), (12, 21.5)]), ("line", [(3.8, 7.2), (20.2, 16.8)]), ("line", [(3.8, 16.8), (20.2, 7.2)]),
               ("line", [(9.4, 4.4), (12, 6.8), (14.6, 4.4)]), ("line", [(9.4, 19.6), (12, 17.2), (14.6, 19.6)])],
    "spark": [("fill", [(12, 2.5), (14.2, 9.8), (21.5, 12), (14.2, 14.2), (12, 21.5), (9.8, 14.2), (2.5, 12), (9.8, 9.8)])],
}

# 按鈕文字開頭的符號 → 換成自己畫的圖示（文字本身不變：cget("text") 照舊，讀螢幕的程式和測試都認得）
GLYPHS = {"⟳": "refresh", "⇩": "receive", "✿": "looks", "◧": "wall", "❄": "fridge", "▦": "cards", "☰": "compact", "≡": "list", "⋯": "more",
          "♥": "health", "⌘": "command", "◷": "history", "⌕": "search", "▤": "folder", "↗": "link", "▶": "play", "☆": "star",
          "★": "star_on", "▾": "down", "▴": "up", "✕": "close", "✓": "check", "＋": "plus", "✦": "spark"}


def split_glyph(text):
    """「⟳ 檢查更新」→ ("refresh", "檢查更新")；沒有認得的符號 → (None, 原字)。"""
    text = str(text or "")
    if text and text[0] in GLYPHS and (len(text) == 1 or text[1] in " 　"):
        return GLYPHS[text[0]], text[1:].strip()
    return None, text


def _inside(pts, x, y):
    hit, j = False, len(pts) - 1
    for i, (xi, yi) in enumerate(pts):
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


@functools.lru_cache(maxsize=256)
def icon_mask(name, size, weight=2.0):
    """圖示每個像素蓋住多少（0～1），size×size。"""
    k = size / 24.0
    hw = max(0.62, weight * k / 2)
    segs, fills, dots = [], [], []
    for item in ICONS[name]:
        if item[0] == "line":
            pts = [(x * k, y * k) for x, y in item[1]]
            segs += list(zip(pts, pts[1:]))
        elif item[0] == "fill":
            fills.append([(x * k, y * k) for x, y in item[1]])
        else:
            dots.append((item[1] * k, item[2] * k, max(0.8, item[3] * k)))
    out = []
    for py in range(size):
        row = []
        for px in range(size):
            cx, cy, best = px + 0.5, py + 0.5, 0.0
            for (x0, y0), (x1, y1) in segs:
                dx, dy = x1 - x0, y1 - y0
                n = dx * dx + dy * dy
                u = 0.0 if n == 0 else max(0.0, min(1.0, ((cx - x0) * dx + (cy - y0) * dy) / n))
                best = max(best, hw + 0.5 - math.hypot(cx - x0 - u * dx, cy - y0 - u * dy))
                if best >= 1:
                    break
            for x, y, r in dots:
                best = max(best, r + 0.5 - math.hypot(cx - x, cy - y))
            if best < 1:
                for pts in fills:
                    hit = sum(_inside(pts, px + (i + 0.5) / 4, py + (j + 0.5) / 4) for i in range(4) for j in range(4))
                    best = max(best, hit / 16)
            row.append(min(1.0, max(0.0, best)))
        out.append(tuple(row))
    return tuple(out)


@functools.lru_cache(maxsize=128)
def corner_mask(r, inset=0.0):
    """左上角 r×r：圓心 (r, r)、半徑 r − inset 的圓蓋住每個像素多少。"""
    rad = r - inset
    return tuple(tuple(min(1.0, max(0.0, rad + 0.5 - math.hypot(r - x - 0.5, r - y - 0.5))) for x in range(r))
                 for y in range(r))


def alpha_png(w, h, rows):
    """有透明度的 PNG（每列是 RGBA 的 bytes）：疊在封面上的膠囊、外框要透得出下面的圖（v0.67.0）。"""
    def chunk(kind, data):
        return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")
    head = w.to_bytes(4, "big") + h.to_bytes(4, "big") + b"\x08\x06\x00\x00\x00"
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + r for r in rows), 6)) + chunk(b"IEND", b"")


class Painter:
    """做好的圖都記著（同樣大小、顏色只做一次）；換外觀時整個丟掉重來。"""

    MAX = 900                    # 記太多就清掉最舊的一半（一直改大小、很多不同寬度的按鈕）

    def __init__(self, master=None):
        self.master, self.cache = master, {}

    def _keep(self, key, img):
        if len(self.cache) >= self.MAX:
            for k in list(self.cache)[:self.MAX // 2]:
                del self.cache[k]                 # 還在用的元件自己有留一份（Btn._img），不會消失
        self.cache[key] = img
        return img

    def rounded(self, w, h, r, fill, bg, border=None, top=None, edge=None, progress=None, icon=None):
        """圓角底圖。top：上緣的顏色（到 fill 的直向漸層）；edge：最底下那條線（按鈕的厚度）；
        progress：(0～1, 顏色) 從左邊填滿；icon：(名字, 顏色, 大小, x)，直的置中。"""
        w, h = max(1, int(w)), max(1, int(h))
        r = max(0, min(int(r), w // 2, h // 2))
        key = ("r", w, h, r, fill, bg, border, top, edge, progress, icon)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        img = tk.PhotoImage(master=self.master, width=w, height=h)
        border = border or None
        rows = [mix(top, fill, y / max(1, h - 1)) if top else fill for y in range(h)]
        if top:
            for y, c in enumerate(rows):
                img.put(c, to=(0, y, w, y + 1))
        else:
            img.put(fill, to=(0, 0, w, h))
        pw = 0
        if progress and progress[0] > 0:
            pw = max(2, min(w, int(round(w * min(1.0, progress[0])))))
            img.put(progress[1], to=(0, 0, pw, h))
        if border:
            img.put(border, to=(0, 0, w, 1))
            img.put(border, to=(0, 0, 1, h))
            img.put(border, to=(w - 1, 0, w, h))
        if border or edge:
            img.put(edge or border, to=(0, h - 1, w, h))
        if r:
            outer, inner = corner_mask(r), corner_mask(r, 1.0) if (border or edge) else corner_mask(r)

            def at(x, y):
                return progress[1] if pw and x < pw else rows[y]
            for right in (False, True):
                for bottom in (False, True):
                    line = (edge or border) if bottom else border
                    data = []
                    for j in range(r):
                        yy = h - r + j if bottom else j
                        my = r - 1 - j if bottom else j
                        row = []
                        for i in range(r):
                            mx = r - 1 - i if right else i
                            xx = w - r + i if right else i
                            body = at(xx, yy)
                            row.append(mix(bg, mix(line, body, inner[my][mx]) if line else body, outer[my][mx])
                                       if outer[my][mx] else bg)
                        data.append("{" + " ".join(row) + "}")
                    img.put(" ".join(data), to=(w - r if right else 0, h - r if bottom else 0))
        if icon:
            name, color, size, x = icon
            y0 = (h - size) // 2
            data = []
            for j, row in enumerate(icon_mask(name, size)):
                yy = min(h - 1, max(0, y0 + j))
                data.append("{" + " ".join(
                    mix(progress[1] if pw and x + i < pw else rows[yy], color, m) for i, m in enumerate(row)) + "}")
            img.put(" ".join(data), to=(int(x), max(0, y0)))
        return self._keep(key, img)

    def corner(self, r, which, fill, bg, border=None):
        """一個角 r×r（which："nw"、"ne"、"sw"、"se"）。"""
        key = ("c", r, which, fill, bg, border)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        img = tk.PhotoImage(master=self.master, width=r, height=r)
        img.put(self._corner_data(r, which, lambda x, y: fill, bg, border))
        return self._keep(key, img)

    def corner_over(self, r, which, picture, x0, y0, bg, border=None):
        """蓋在一張圖上的角：圓角裡面是那張圖的像素（卡片上緣的截圖）。x0、y0：這個角對到圖的哪裡。"""
        key = ("o", r, which, str(picture), x0, y0, bg, border)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        w, h = picture.width(), picture.height()

        def body(x, y):
            return "#%02x%02x%02x" % tuple(picture.get(min(w - 1, max(0, x0 + x)), min(h - 1, max(0, y0 + y)))[:3])
        img = tk.PhotoImage(master=self.master, width=r, height=r)
        img.put(self._corner_data(r, which, body, bg, border))
        return self._keep(key, img)

    @staticmethod
    def _corner_data(r, which, body, bg, border):
        outer, inner = corner_mask(r), corner_mask(r, 1.0) if border else corner_mask(r)
        data = []
        for y in range(r):
            my = r - 1 - y if which[0] == "s" else y
            row = []
            for x in range(r):
                mx = r - 1 - x if which[1] == "e" else x
                o, k = outer[my][mx], inner[my][mx]
                if not o:                                  # 完全在外面、只有外框的像素不用問裡面是什麼顏色（問截圖的像素很慢）
                    row.append(bg)
                    continue
                c = border if border and not k else mix(border, body(x, y), k) if border else body(x, y)
                row.append(mix(bg, c, o))
            data.append("{" + " ".join(row) + "}")
        return " ".join(data)

    def glass(self, w, h, r, color, alpha=1.0):
        """圓角的一塊，後面是透明的（放在封面、照片上面）。alpha：整塊多透明（1＝不透明）。"""
        w, h = max(1, int(w)), max(1, int(h))
        r = max(0, min(int(r), w // 2, h // 2))
        key = ("g", w, h, r, color, alpha)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        body, full = bytes(rgb(color)), round(255 * alpha)
        mid = (body + bytes([full])) * w
        rows = [mid] * h
        mask = corner_mask(r) if r else ()
        for j in range(r):
            side = [body + bytes([round(full * m)]) for m in mask[j]]
            row = b"".join(side) + (body + bytes([full])) * (w - 2 * r) + b"".join(reversed(side))
            rows[j] = rows[h - 1 - j] = row
        return self._keep(key, tk.PhotoImage(master=self.master, data=alpha_png(w, h, rows), format="png"))

    def ring(self, r, t, color, which):
        """圓角外框的一個角（粗 t），裡外都透明。"""
        key = ("q", r, t, color, which)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        body, outer, inner = bytes(rgb(color)), corner_mask(r), corner_mask(r, float(t))
        rows = []
        for y in range(r):
            my = r - 1 - y if which[0] == "s" else y
            row = b""
            for x in range(r):
                mx = r - 1 - x if which[1] == "e" else x
                row += body + bytes([round(255 * max(0.0, outer[my][mx] - inner[my][mx]))])
            rows.append(row)
        return self._keep(key, tk.PhotoImage(master=self.master, data=alpha_png(r, r, rows), format="png"))

    def dotted(self, icon, d, color, ring, bg):
        """圖示右下角疊一個狀態點（外面一圈底色，看起來是分開的）：直接畫進圖裡，邊緣不會有方形的底。"""
        key = ("d", str(icon), d, color, ring, bg)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        over, gap = max(2, d // 4), max(1.5, d / 6)
        w, h = icon.width() + over, icon.height() + over
        img = tk.PhotoImage(master=self.master, width=w, height=h)
        img.put(bg, to=(0, 0, w, h))
        img.tk.call(img, "copy", icon, "-to", 0, 0)
        cx, cy, r = w - d / 2, h - d / 2, d / 2
        x0, y0 = max(0, int(w - d - gap - 1)), max(0, int(h - d - gap - 1))
        data = []
        for y in range(y0, h):
            row = []
            for x in range(x0, w):
                dist = math.hypot(cx - x - 0.5, cy - y - 0.5)
                c = "#%02x%02x%02x" % tuple(img.get(x, y)[:3])
                c = mix(c, ring, min(1.0, max(0.0, r + gap + 0.5 - dist)))
                row.append(mix(c, color, min(1.0, max(0.0, r + 0.5 - dist))))
            data.append("{" + " ".join(row) + "}")
        img.put(" ".join(data), to=(x0, y0))
        return self._keep(key, img)

    def outline(self, w, h, r, th, color):
        """只有外框的圓角方形（r 是一半就是圓圈），其他地方透明：選中的那一格外面一圈（v0.71.0）。"""
        key = ("frame", w, h, r, th, color)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        c, rows = bytes(rgb(color)), []
        for y in range(h):
            qy, row = abs(y + 0.5 - h / 2) - (h / 2 - r), bytearray(4 * w)
            for x in range(w):
                qx = abs(x + 0.5 - w / 2) - (w / 2 - r)
                d = (math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0)) - r
                a = max(0.0, min(1.0, 0.5 - d)) - max(0.0, min(1.0, 0.5 - d - th))
                if a > 0:
                    row[4 * x:4 * x + 4] = c + bytes((int(255 * a + 0.5),))
            rows.append(bytes(row))
        return self._keep(key, tk.PhotoImage(master=self.master, data=alpha_png(w, h, rows), format="png"))

    def icon(self, name, size, color, bg):
        """單獨一個圖示（放在 Label 上）。"""
        key = ("i", name, size, color, bg)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        img = tk.PhotoImage(master=self.master, width=size, height=size)
        img.put(" ".join("{" + " ".join(mix(bg, color, m) for m in row) + "}" for row in icon_mask(name, size)))
        return self._keep(key, img)


# ---- 中文換行 ----
_NO_START = set("，。、；：？！）」』】》〉…・·,.!?:;)]}%～”’")
_NO_END = set("（「『【《〈([{“‘")
# 不拆成兩行的詞（v0.73.0）：以前會變成「照片和影」換行「片存到手機」。只列畫面上常出現的，沒列到的照舊一個字一段。
_KEEP = ("實驗室 記事本 工作列 標題列 資料夾 捷徑 影片 照片 圖片 手機 電腦 軟體 網站 網路 網址 數據 資料 檔案 結果 樣品 實驗 量測 分析 數值 紀錄 日誌 待辦 "
         "筆記 記帳 帳本 預算 月曆 封面 首頁 畫面 視窗 按鈕 卡片 設定 選單 版本 更新 安裝 下載 打開 開啟 關掉 還原 備份 檢查 通知 自動 背景 雲端 測試 發佈 "
         "自己 什麼 怎麼 這裡 那裡 這個 那個 可以 不用 不會 已經 還是 以後 以前 現在 時候 時間 問題 說明 按鍵 滑鼠 鍵盤 螢幕 顏色 樣子 快速 直接 一起 一次 分鐘 小時").split()
_WORD = re.compile("|".join(_KEEP) + r"|[^\s\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\u3000-\u303f]+|\s+|.", re.S)


def _pieces(line):
    """一行字拆成不能再斷的小段。英文單字、數字、版本號一段；中文一個字一段；標點黏在前一個字後面、左括號黏在後一個字前面。"""
    out, hold = [], ""
    for tok in _WORD.findall(line):
        if len(tok) > 24 and not tok.isspace():          # 很長的路徑、網址：斜線、底線後面可以斷
            parts = [p for p in re.split(r"(?<=[/\\_\-.])", tok) if p]
        else:
            parts = [tok]
        for p in parts:
            if hold:
                p, hold = hold + p, ""
            if p[-1] in _NO_END and not p.isspace():
                hold = p
            elif out and p[0] in _NO_START and not out[-1].isspace():
                out[-1] += p
            elif len(out) > 1 and p in ("✓", "✗") and out[-1] == " ":          # 「v1.2.3 ✓」的勾不要自己跑到下一行最前面（v0.87.0）
                out.pop()
                out[-1] += " " + p
            else:
                out.append(p)
    if hold:
        out.append(hold)
    return _glue(out)


_UNIT = re.compile(r"(?:[A-Za-zµμΩ°%][A-Za-z0-9/]{0,5}|[秒分時天次版片個週月年點度條項件筆張檔格列層台種組])(?![A-Za-z0-9])")
_TWO = {"分": "鐘", "小": "時"}


def _glue(parts):
    """數字和單位（8.6 MB、5～11 分鐘）黏在一起（v0.70.0）：以前會變成「約 5～11」換行「分鐘」。"""
    out, i = [], 0
    while i < len(parts):
        p = parts[i]
        i += 1
        while i < len(parts):
            here = parts[i]
            after = parts[i + 1] if i + 1 < len(parts) else ""
            if p[-1:] == "約" and here == " " and after[:1].isdigit():
                p += here + after
                i += 2
            elif p[-1:] == "約" and here[:1].isdigit() or p[-1:] in "～~–" and p[-2:-1].isdigit() and here[:1].isdigit():
                p += here
                i += 1
            elif p[-1:].isdigit() and here == " " and (_UNIT.match(after) or after[:1] == "小"):
                p += here + after
                i += 2
            elif p[-1:] in _TWO and p[-3:-2].isdigit() and here[:1] == _TWO[p[-1:]]:
                p += here
                i += 1
            else:
                break
        out.append(p)
    return out


_DOT = "·"
_SEP = "　·　"              # 「下載 2 MB　·　約 3 秒」：放不下就先在這裡換行，不留這個點，換行本身就分開了


def _finish(pieces):
    """一行寫完：後面的空白、落單的分隔點不要。"""
    while pieces and (pieces[-1].isspace() or pieces[-1] == _DOT):
        pieces = pieces[:-1]
    return pieces


def break_text(measure, text, width):
    """照中文的規則把字斷成幾行（插入換行）。measure(字) → 像素寬。放得下就原樣還你。"""
    if width <= 0:
        return text
    done = []
    for line in str(text).split("\n"):
        if measure(line) <= width:
            done.append(line)
            continue
        if _SEP in line:
            facts = line.split(_SEP)
            packed = [facts[0]]
            for f in facts[1:]:
                if measure(packed[-1] + _SEP + f) <= width:
                    packed[-1] += _SEP + f
                else:
                    packed.append(f)
            done += [break_text(measure, x, width) for x in packed]
            continue
        rows, cur, cur_w = [], [], 0
        for p in _pieces(line):
            w = measure(p)
            if cur and cur_w + w > width and not p.isspace():
                rows.append(_finish(cur))
                cur, cur_w = [], 0
            if not cur and (p == " " or rows and (p.isspace() or p == _DOT)):
                continue
            while w > width and len(p) > 1:               # 一段就比一行還寬：只好拆開
                n = max(1, int(len(p) * width / w))
                while n > 1 and measure(p[:n]) > width:
                    n -= 1
                rows.append([p[:n]])
                p = p[n:]
                w = measure(p)
            cur.append(p)
            cur_w += w
        cur = _finish(cur) if rows else cur
        if len(cur) == 1 and rows and len(rows[-1]) > 5 and len(cur[0].strip("".join(_NO_START))) == 1:
            cur.insert(0, rows[-1].pop())                 # 最後一行只剩一個字：上一行分一個下來
            rows[-1] = _finish(rows[-1])
        done += ["".join(r).rstrip(" ") for r in rows + ([cur] if cur else [])]
    return "\n".join(done)


_STOP = {"，": 0.3, "。": 0.3, "；": 0.3, "：": 0.3, "！": 0.3, "？": 0.3, "、": 0.15}        # 斷在後面有多好


def balance(measure, text, width):
    """短的說明剛好要兩行時，斷在標點後面、兩行差不多長（v0.73.0）：以前第二行常常只剩「手上」兩個字。其他（一行、三行以上）和 break_text 一樣。"""
    got = break_text(measure, text, width)
    if got.count("\n") != 1 or "\n" in str(text):
        return got
    pieces = _pieces(str(text))
    wide = [measure(p) for p in pieces]
    best, left = None, 0
    for i in range(1, len(pieces)):
        left += wide[i - 1]
        right = sum(wide[i:]) - (wide[i] if pieces[i].isspace() else 0)
        if left > width or right > width or pieces[i] == _DOT:
            continue
        score = abs(left - right) - width * _STOP.get(pieces[i - 1][-1], 0) + (width * 0.04 if right > left else 0)
        if best is None or score < best[0]:
            best = score, i
    if best is None:
        return got
    rows = ["".join(_finish(pieces[:best[1]])), "".join(pieces[best[1]:]).strip()]
    return "\n".join(rows) if all(rows) and max(measure(r) for r in rows) <= width else got


def _join(rows):
    """斷開的幾行接回去：英文單字中間補回空白。"""
    out = ""
    for r in rows:
        out += (" " if out and r and out[-1].isascii() and r[0].isascii() and out[-1] not in "/\\_-" else "") + r
    return out


def clip_lines(measure, clip, text, width, lines, even=False):
    """最多 lines 行（一行一行的 list），放不下的截掉加「…」。clip(字, 寬)＝截短；even：兩行的用 balance。"""
    got = (balance if even else break_text)(measure, text, width).split("\n")
    return got if len(got) <= lines else got[:lines - 1] + [clip(_join(got[lines - 1:]), width)]
