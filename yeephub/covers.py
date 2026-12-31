"""封面（v0.67.0 首頁「封面牆」）：每個軟體一張圖，圖就是它在做的事。只用標準函式庫，沒有 Pillow 也畫得出來。

  ‧ 封面是一個很小的 SVG 檔（`docs/covers/<id>.svg`，網站和桌面版共用同一份）。瀏覽器直接看得懂；
    桌面版用這裡的小畫圖程式把它畫成剛好那麼大的圖（自己算反鋸齒），放大縮小、高解析度螢幕都不會糊，也不用附一大堆不同大小的圖檔。
  ‧ 沒有自己封面的軟體（以後新加的、自己加進來的）：`auto` 照它的顏色和 id 挑一種圖樣，一樣有封面。
  ‧ `raster` 是純計算，不碰 Tk，可以放在背景執行緒。

看得懂的 SVG（故意只有這些，寫別的會被略過）：
  最外層 <svg>：第一個 <rect width="100%" height="100%" fill="#…"/> 是底色；裡面每個 <svg viewBox preserveAspectRatio> 是一層，
  照 SVG 的規矩放進這張封面（slice 蓋滿、meet 整個放得下、none 拉滿），所以同一個檔直的、橫的、方的都能用。
  圖形：path、rect（rx）、circle、ellipse、polygon、polyline、line、g；屬性：fill、stroke、stroke-width、transform、opacity（整塊一個值）。
  <text data-live="day">：不畫，交給畫面放字（Daybook 封面上的今天幾號）。
  fill="…" data-night="…"（v0.74.0）：晚上 6 點到早上 6 點換成 data-night 的顏色（白天的 fill 寫 none＝晚上才出現，例如星星）；
  最外面的 data-strip-night 是放名字那一條晚上的顏色。沒寫的白天晚上一樣。
"""
from __future__ import annotations

import colorsys
import functools
import math
import os
import re
import time
import xml.etree.ElementTree as ET
import zlib

from . import ROOT

FOLDER = os.path.join(ROOT, "docs", "covers")
MAX_BYTES = 200_000                  # 一個封面檔最大多少：正常的只有幾 KB
MAX_PX = 6_000_000                   # 一張圖最多幾個像素（4K 螢幕整個畫面 830 萬）：算錯大小時不要把記憶體吃光


class CoverError(ValueError):
    pass


# ---------------------------------------------------------------------------
# 顏色
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=512)
def rgb(c):
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(x * 2 for x in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def hexed(r, g, b):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in (r, g, b))


def mix(a, b, t):
    (r1, g1, b1), (r2, g2, b2) = rgb(a), rgb(b)
    return hexed(r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t)


def shift(color, light=0.0, hue=0.0, sat=0.0):
    """同一個顏色調亮／暗、轉一點色相（light、sat：加減多少，0～1；hue：轉幾度）。"""
    h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in rgb(color)))
    h = (h + hue / 360) % 1.0
    l = max(0.0, min(1.0, l + light))
    s = max(0.0, min(1.0, s + sat))
    return hexed(*(v * 255 for v in colorsys.hls_to_rgb(h, l, s)))


INKS = ("#ffffff", "#171226")


def luminance(c):
    r, g, b = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (x / 255 for x in rgb(c)))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    """兩個顏色的對比（WCAG）：1 是一樣，21 是黑配白。"""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def ink(bg):
    """放名字那一條上面寫白字還是深色字（桌面版、網站同一套）。"""
    return INKS[0] if contrast(INKS[0], bg) >= 3.4 else mix(bg, INKS[1], 0.92)


# ---------------------------------------------------------------------------
# 讀 SVG
# ---------------------------------------------------------------------------
_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_CMD = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")
_FN = re.compile(r"(translate|rotate|scale)\s*\(([^)]*)\)")
_COLOR = re.compile(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?$")
IDENT = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _mul(m, n):
    """先做 n 再做 m。(a, b, c, d, e, f)：x' = a x + c y + e、y' = b x + d y + f。"""
    a, b, c, d, e, f = m
    g, h, i, j, k, l = n
    return a * g + c * h, b * g + d * h, a * i + c * j, b * i + d * j, a * k + c * l + e, b * k + d * l + f


def _matrix(text):
    m = IDENT
    for name, args in _FN.findall(text or ""):
        v = [float(x) for x in _NUM.findall(args)]
        if name == "translate":
            m = _mul(m, (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0))
        elif name == "scale":
            m = _mul(m, (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0))
        else:
            a = math.radians(v[0])
            cx, cy = (v[1], v[2]) if len(v) > 2 else (0.0, 0.0)
            r = (math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0)
            m = _mul(_mul(_mul(m, (1, 0, 0, 1, cx, cy)), r), (1, 0, 0, 1, -cx, -cy))
    return m


def _path(d):
    """path 的 d → [("M"|"L"|"C", [(x, y), …])…]（全部換成絕對座標，弧和二次曲線換成三次曲線）；一段一段（M 開頭）。"""
    toks, out = _CMD.findall(d or ""), []
    i, cmd, cur, start, last = 0, None, (0.0, 0.0), (0.0, 0.0), None

    def nums(n):
        nonlocal i
        v = []
        while len(v) < n:
            if i >= len(toks) or toks[i][0]:
                raise CoverError("path 的數字不夠")
            v.append(float(toks[i][1]))
            i += 1
        return v
    while i < len(toks):
        if toks[i][0]:
            cmd = toks[i][0]
            i += 1
        elif cmd is None:
            raise CoverError("path 要從 M 開始")
        c, rel = cmd.upper(), cmd.islower()
        ox, oy = cur if rel else (0.0, 0.0)
        if c == "Z":
            out.append(("Z", []))
            cur, last, cmd = start, None, None
            continue
        if c == "M":
            x, y = nums(2)
            cur = start = (ox + x, oy + y)
            out.append(("M", [cur]))
            last, cmd = None, "l" if rel else "L"
        elif c in "LHV":
            if c == "L":
                x, y = nums(2)
                cur = (ox + x, oy + y)
            elif c == "H":
                cur = (ox + nums(1)[0], cur[1])
            else:
                cur = (cur[0], oy + nums(1)[0])
            out.append(("L", [cur]))
            last = None
        elif c in "CS":
            if c == "C":
                x1, y1, x2, y2, x, y = nums(6)
                p1 = (ox + x1, oy + y1)
            else:
                x2, y2, x, y = nums(4)
                p1 = (2 * cur[0] - last[1][0], 2 * cur[1] - last[1][1]) if last and last[0] == "C" else cur
            p2, end = (ox + x2, oy + y2), (ox + x, oy + y)
            out.append(("C", [p1, p2, end]))
            cur, last = end, ("C", p2)
        elif c in "QT":
            if c == "Q":
                x1, y1, x, y = nums(4)
                q = (ox + x1, oy + y1)
            else:
                x, y = nums(2)
                q = (2 * cur[0] - last[1][0], 2 * cur[1] - last[1][1]) if last and last[0] == "Q" else cur
            end = (ox + x, oy + y)
            out.append(("C", [(cur[0] + 2 / 3 * (q[0] - cur[0]), cur[1] + 2 / 3 * (q[1] - cur[1])),
                              (end[0] + 2 / 3 * (q[0] - end[0]), end[1] + 2 / 3 * (q[1] - end[1])), end]))
            cur, last = end, ("Q", q)
        else:                                                # A
            rx, ry, rot, big, sweep, x, y = nums(7)
            end = (ox + x, oy + y)
            for seg in _arc(cur, end, abs(rx), abs(ry), rot, bool(big), bool(sweep)):
                out.append(("C", seg))
            cur, last = end, None
    return out


def _arc(p0, p1, rx, ry, rot, big, sweep):
    """SVG 的弧 → 幾段三次曲線。"""
    if rx == 0 or ry == 0 or p0 == p1:
        return [[p0, p1, p1]]
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    dx, dy = (p0[0] - p1[0]) / 2, (p0[1] - p1[1]) / 2
    x, y = ca * dx + sa * dy, -sa * dx + ca * dy
    k = (x / rx) ** 2 + (y / ry) ** 2
    if k > 1:
        rx, ry = rx * math.sqrt(k), ry * math.sqrt(k)
    den = (rx * y) ** 2 + (ry * x) ** 2
    s = math.sqrt(max(0.0, ((rx * ry) ** 2 - den) / den)) * (-1 if big == sweep else 1)
    cx0, cy0 = s * rx * y / ry, -s * ry * x / rx
    cx, cy = ca * cx0 - sa * cy0 + (p0[0] + p1[0]) / 2, sa * cx0 + ca * cy0 + (p0[1] + p1[1]) / 2
    t0 = math.atan2((y - cy0) / ry, (x - cx0) / rx)
    dt = math.atan2((-y - cy0) / ry, (-x - cx0) / rx) - t0
    if sweep and dt < 0:
        dt += 2 * math.pi
    elif not sweep and dt > 0:
        dt -= 2 * math.pi
    n = max(1, math.ceil(abs(dt) / (math.pi / 2) - 1e-9))
    out, d = [], dt / n
    h = 4 / 3 * math.tan(d / 4)

    def at(u, v):
        u, v = u * rx, v * ry
        return ca * u - sa * v + cx, sa * u + ca * v + cy
    for j in range(n):
        a0, a1 = t0 + j * d, t0 + (j + 1) * d
        c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
        out.append([at(c0 - h * s0, s0 + h * c0), at(c1 + h * s1, s1 - h * c1), at(c1, s1)])
    return out


def _ellipse(cx, cy, rx, ry):
    k = 0.5522847498
    return [("M", [(cx + rx, cy)]),
            ("C", [(cx + rx, cy + k * ry), (cx + k * rx, cy + ry), (cx, cy + ry)]),
            ("C", [(cx - k * rx, cy + ry), (cx - rx, cy + k * ry), (cx - rx, cy)]),
            ("C", [(cx - rx, cy - k * ry), (cx - k * rx, cy - ry), (cx, cy - ry)]),
            ("C", [(cx + k * rx, cy - ry), (cx + rx, cy - k * ry), (cx + rx, cy)]), ("Z", [])]


def _rect(x, y, w, h, r):
    r = max(0.0, min(r, w / 2, h / 2))
    if not r:
        return [("M", [(x, y)]), ("L", [(x + w, y)]), ("L", [(x + w, y + h)]), ("L", [(x, y + h)]), ("Z", [])]
    k = r * (1 - 0.5522847498)
    return [("M", [(x + r, y)]), ("L", [(x + w - r, y)]), ("C", [(x + w - k, y), (x + w, y + k), (x + w, y + r)]),
            ("L", [(x + w, y + h - r)]), ("C", [(x + w, y + h - k), (x + w - k, y + h), (x + w - r, y + h)]),
            ("L", [(x + r, y + h)]), ("C", [(x + k, y + h), (x, y + h - k), (x, y + h - r)]),
            ("L", [(x, y + r)]), ("C", [(x, y + k), (x + k, y), (x + r, y)]), ("Z", [])]


class Shape:
    __slots__ = ("cmds", "fill", "stroke", "width", "matrix", "alpha")

    def __init__(self, cmds, fill, stroke, width, matrix, alpha):
        self.cmds, self.fill, self.stroke, self.width, self.matrix, self.alpha = cmds, fill, stroke, width, matrix, alpha


class Text:
    __slots__ = ("live", "x", "y", "size", "fill", "matrix", "anchor", "text")

    def __init__(self, live, x, y, size, fill, matrix, anchor, text):
        self.live, self.x, self.y, self.size, self.fill, self.matrix, self.anchor, self.text = \
            live, x, y, size, fill, matrix, anchor, text


class Layer:
    __slots__ = ("box", "align", "how", "shapes", "texts")

    def __init__(self, box, align, how):
        self.box, self.align, self.how, self.shapes, self.texts = box, align, how, [], []


class Cover:
    """讀好的一張封面：bg 底色、layers；strip 放名字的那一條是什麼顏色；bleed 圖可以延伸到名字後面（圖那一塊要是淡的、不會蓋住字）。"""

    def __init__(self, bg, layers, strip=None, bleed=False):
        self.bg, self.layers, self.strip, self.bleed = bg, layers, strip or bg, bleed
        self.key = 0                 # 內容的指紋：畫好的圖用它記


def _f(el, key, default=0.0):
    m = _NUM.search(el.get(key) or "")
    return float(m.group(0)) if m else default


def _paint(v, inherit):
    v = (v or "").strip()
    if not v:
        return inherit
    if v == "none":
        return None
    if not _COLOR.match(v):
        raise CoverError(f"顏色只能寫 #rrggbb：{v[:20]}")
    return hexed(*rgb(v))


def parse(text):
    """SVG 文字 → Cover。看不懂就丟 CoverError（呼叫的人改用自動封面）。"""
    if len(text) > MAX_BYTES or "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise CoverError("封面檔太大，或有不該有的東西")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise CoverError(f"SVG 讀不懂：{e}") from None
    name = lambda el: str(el.tag).rsplit("}", 1)[-1]       # noqa: E731
    bg, layers = None, []

    def walk(el, layer, m, st):
        for ch in el:
            tag = name(ch)
            fill = _paint(ch.get("fill"), st[0])
            stroke = _paint(ch.get("stroke"), st[1])
            width = _f(ch, "stroke-width", st[2])
            alpha = max(0.0, min(1.0, _f(ch, "opacity", 1.0) * st[3]))
            mm = _mul(m, _matrix(ch.get("transform"))) if ch.get("transform") else m
            if tag == "g":
                walk(ch, layer, mm, (fill, stroke, width, alpha))
                continue
            if tag == "text":
                if ch.get("data-live"):
                    layer.texts.append(Text(ch.get("data-live"), _f(ch, "x"), _f(ch, "y"), _f(ch, "font-size", 40), fill or "#000000", mm,
                                            ch.get("text-anchor") or "start", (ch.text or "").strip()))
                continue
            if tag == "path":
                cmds = _path(ch.get("d"))
            elif tag == "rect":
                cmds = _rect(_f(ch, "x"), _f(ch, "y"), _f(ch, "width"), _f(ch, "height"), _f(ch, "rx"))
            elif tag == "circle":
                cmds = _ellipse(_f(ch, "cx"), _f(ch, "cy"), _f(ch, "r"), _f(ch, "r"))
            elif tag == "ellipse":
                cmds = _ellipse(_f(ch, "cx"), _f(ch, "cy"), _f(ch, "rx"), _f(ch, "ry"))
            elif tag in ("polygon", "polyline"):
                v = [float(x) for x in _NUM.findall(ch.get("points") or "")]
                pts = list(zip(v[::2], v[1::2]))
                cmds = [("M", pts[:1])] + [("L", [p]) for p in pts[1:]] + ([("Z", [])] if tag == "polygon" else [])
            elif tag == "line":
                cmds = [("M", [(_f(ch, "x1"), _f(ch, "y1"))]), ("L", [(_f(ch, "x2"), _f(ch, "y2"))])]
                fill = None
            else:
                continue
            if fill or stroke:
                layer.shapes.append(Shape(cmds, fill, stroke, width, mm, alpha))

    for ch in root:
        tag = name(ch)
        if tag == "rect" and bg is None and ch.get("width") == "100%":
            bg = _paint(ch.get("fill"), "#808080")
        elif tag == "svg":
            v = [float(x) for x in _NUM.findall(ch.get("viewBox") or "")]
            if len(v) != 4 or v[2] <= 0 or v[3] <= 0:
                raise CoverError("每一層都要有 viewBox")
            par = (ch.get("preserveAspectRatio") or "xMidYMid meet").split()
            layer = Layer(tuple(v), par[0], par[1] if len(par) > 1 else "meet")
            walk(ch, layer, IDENT, ("#000000", None, 1.0, 1.0))
            layers.append(layer)
    if bg is None or not layers:
        raise CoverError("要有底色和至少一層")
    return Cover(bg, layers, _paint(root.get("data-strip"), bg), root.get("data-bleed") == "1")


# ---------------------------------------------------------------------------
# 每個軟體是哪一張
# ---------------------------------------------------------------------------
PATTERNS = ("waves", "rings", "bars", "quilt", "peaks", "dots", "rays", "cubes", "ribbons", "orbit")     # docs/covers/auto/<名字>.svg
# 圖樣檔裡固定用這六個顏色（單獨打開也看得懂），`auto` 換成那個軟體的
_TOKENS = {"bg": "#404a63", "mid": "#5b6785", "light": "#8b98b8", "pop": "#ffd36b", "dark": "#2a3145", "strip": "#333c53"}


def pattern_of(app):
    """沒有自己封面的軟體用哪一種圖樣：自己指定的（cover: "waves"），不然照 id 固定挑一種（每次打開都一樣）。"""
    if app.get("cover") in PATTERNS:
        return app["cover"]
    return PATTERNS[zlib.crc32(str(app.get("id")).encode("utf-8")) % len(PATTERNS)]


def palette(color):
    """一個顏色 → 圖樣要的六個（底、亮一點、很亮、跳出來的、深的、放名字的那一條）。"""
    h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in rgb(color)))
    deg = h * 360
    warm = 22 <= deg <= 75 and s > 0.35                 # 橘、黃：調暗會變咖啡色，所以用亮的底配深色字
    s = min(s, 0.78) if s < 0.12 else max(0.34, min(0.72, s))

    def at(light, sat=s, turn=0.0):
        return hexed(*(v * 255 for v in colorsys.hls_to_rgb((h + turn / 360) % 1, light, max(0.0, min(1.0, sat)))))
    if warm:
        return {"bg": at(0.60, 0.92), "mid": at(0.52, 0.86, -8), "light": at(0.80, 0.95), "pop": "#fffaf0", "dark": at(0.30, 0.55, -14),
                "strip": at(0.55, 0.88)}
    pop = "#ffd36b" if not (deg < 22 or deg > 335) or s < 0.12 else "#ffe7c4"
    return {"bg": at(0.42), "mid": at(0.53, s * 0.95, 6), "light": at(0.70, s * 0.95, 10), "pop": pop, "dark": at(0.24, s, -8), "strip": at(0.32)}


@functools.lru_cache(maxsize=32)
def _read(path, _stamp):
    with open(path, encoding="utf-8") as f:
        return f.read(MAX_BYTES + 1)


def _text(path):
    st = os.stat(path)
    if st.st_size > MAX_BYTES:
        raise CoverError("封面檔太大")
    return _read(path, (st.st_mtime_ns, st.st_size))


def auto_svg(name, color):
    """圖樣＋顏色 → SVG 文字（tools/add_app.py 用它幫新軟體先做一張封面檔）。"""
    text = _text(os.path.join(FOLDER, "auto", name + ".svg"))
    pal = palette(color)
    return re.sub("|".join(_TOKENS.values()), lambda m: pal[_NAMES[m.group(0)]], text)


_NAMES = {v: k for k, v in _TOKENS.items()}


@functools.lru_cache(maxsize=128)
def _parsed(text):
    cover = parse(text)
    cover.key = zlib.crc32(text.encode("utf-8"))
    return cover


def file_of(app):
    """這個軟體自己的封面檔在哪；沒有 → None。"""
    own = app.get("cover_file")                         # 自己加的軟體：yeep.json 的 cover
    if own and os.path.isfile(own):
        return own
    if app.get("cover") in PATTERNS:                    # 自己說要用哪一種圖樣
        return None
    aid = str(app.get("id") or "")
    p = os.path.join(FOLDER, aid + ".svg")
    return p if re.fullmatch(r"[a-z0-9-]{2,40}", aid) and os.path.isfile(p) else None


def index(folder=None):
    """網站要的小索引（docs/covers/index.json，`python tools/cover_preview.py --index` 產生）：
    每張封面放名字那一條的顏色、字的顏色、有沒有會變的字（今天幾號）。圖本身瀏覽器直接讀 SVG。"""
    folder, out = folder or FOLDER, {}
    for n in sorted(os.listdir(folder)):
        if n.endswith(".svg"):
            text = _text(os.path.join(folder, n))
            cover, it = parse(text), {}
            out[n[:-4]] = it
            it.update(strip=cover.strip, ink=ink(cover.strip))
            if any(t.live for layer in cover.layers for t in layer.texts):
                it["live"] = True
            if "data-night" in text:
                dark = parse(at_night(text)).strip
                it.update(live=True, night={"strip": dark, "ink": ink(dark)})
    return out


_NIGHT = re.compile(r'fill="[^"]*" data-night="([^"]*)"')
_NIGHT_STRIP = re.compile(r'data-strip="[^"]*" data-strip-night="([^"]*)"')
NIGHT = None                 # True／False：固定晚上或白天（截圖、測試用）；None＝看現在幾點


def is_night(now=None):
    """現在是晚上嗎（18:00～06:00；封面上的太陽換成月亮）。"""
    return NIGHT if NIGHT is not None else not 6 <= time.localtime(now).tm_hour < 18


def at_night(text):
    """晚上的樣子：標了 data-night 的換成晚上的顏色（網站的 app.js liveSvg 做一樣的事）。"""
    return _NIGHT_STRIP.sub(r'data-strip="\1"', _NIGHT.sub(r'fill="\1"', text)) if "data-night" in text else text


def next_change(now=None):
    """再過幾秒封面會變：天亮、天黑、換一天。"""
    t = time.localtime(now)
    past = t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec
    return next(h * 3600 - past for h in (6, 18, 24) if h * 3600 > past)


def good_pick(pick):
    """使用者自己選的封面 (圖樣, 顏色) 能不能用（設定檔可能是別台電腦來的，一律先看過）。"""
    return isinstance(pick, (list, tuple)) and len(pick) == 2 and pick[0] in PATTERNS and \
        isinstance(pick[1], str) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", pick[1]))


def cover_for(app, default="#4f6bed"):
    """→ Cover。使用者自己選的 → 那個軟體的封面檔 → 自動的（一定有東西可以畫）。"""
    pick = app.get("cover_pick")
    if good_pick(pick):
        return _parsed(auto_svg(*pick))
    path = file_of(app)
    if path:
        try:
            text = _text(path)
            return _parsed(at_night(text) if is_night() else text)
        except (OSError, ValueError):
            pass
    return _parsed(auto_svg(pattern_of(app), app.get("color") or default))


# ---------------------------------------------------------------------------
# 畫
# ---------------------------------------------------------------------------
def place(layer, box):
    """這一層怎麼放進 box（x, y, w, h）：照 preserveAspectRatio 的規矩 → 變換。"""
    vx, vy, vw, vh = layer.box
    x, y, w, h = box
    if layer.align == "none":
        return w / vw, 0, 0, h / vh, x - vx * w / vw, y - vy * h / vh
    k = (max if layer.how == "slice" else min)(w / vw, h / vh)
    fx = {"xMin": 0.0, "xMid": 0.5, "xMax": 1.0}.get(layer.align[:4], 0.5)
    fy = {"YMin": 0.0, "YMid": 0.5, "YMax": 1.0}.get(layer.align[4:], 0.5)
    return k, 0, 0, k, x + (w - vw * k) * fx - vx * k, y + (h - vh * k) * fy - vy * k


def _flatten(cmds, m):
    """→ [[(x, y)…], …]（一段一個，曲線切成夠短的直線），和每段有沒有封口。"""
    a, b, c, d, e, f = m
    out, closed, cur = [], [], None

    def at(p):
        return a * p[0] + c * p[1] + e, b * p[0] + d * p[1] + f
    for op, pts in cmds:
        if op == "M":
            cur = [at(pts[0])]
            out.append(cur)
            closed.append(False)
        elif op == "Z":
            if closed:
                closed[-1] = True
            if cur:
                cur = [cur[0]]                        # Z 之後接著畫：從這一段的起點開始（很少用到）
        elif cur is None:
            continue
        else:
            if closed and closed[-1] and cur is not out[-1]:
                out.append(cur)
                closed.append(False)
            if op == "L":
                cur.append(at(pts[0]))
            else:
                (x0, y0), (x1, y1), (x2, y2), (x3, y3) = cur[-1], at(pts[0]), at(pts[1]), at(pts[2])
                size = math.hypot(x1 - x0, y1 - y0) + math.hypot(x2 - x1, y2 - y1) + math.hypot(x3 - x2, y3 - y2)
                n = max(2, min(64, int(math.sqrt(size) * 0.9) + 1))
                for i in range(1, n):
                    t = i / n
                    u = 1 - t
                    k0, k1, k2, k3 = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
                    cur.append((k0 * x0 + k1 * x1 + k2 * x2 + k3 * x3, k0 * y0 + k1 * y1 + k2 * y2 + k3 * y3))
                cur.append((x3, y3))
    return out, closed


def _outline(lines, closed, width):
    """線條 → 一堆同方向的多邊形（每段一個長方形、每個轉角一個圓）：蓋在一起就是圓頭、圓角的線。"""
    r, out = width / 2, []
    n = max(8, min(40, int(r * 2.2) + 6))
    ring = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    for pts, shut in zip(lines, closed):
        if shut and pts and pts[0] != pts[-1]:
            pts = pts + pts[:1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            size = math.hypot(x1 - x0, y1 - y0)
            if size < 1e-6:
                continue
            nx, ny = -(y1 - y0) / size * r, (x1 - x0) / size * r
            out.append([(x0 - nx, y0 - ny), (x1 - nx, y1 - ny), (x1 + nx, y1 + ny), (x0 + nx, y0 + ny)])
        if r > 0.6:
            out += [[(x + u, y + v) for u, v in ring] for x, y in pts]
    return out


class Raster:
    """一列一個 bytearray（RGB）。fill 一次畫一個圖形：先算每一列的邊界蓋住多少（精確面積），中間整段直接填。"""

    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        line = bytes(rgb(bg)) * w
        self.rows = [bytearray(line) for _ in range(h)]
        self._solid = {}

    def fill(self, polys, color, alpha=1.0, clip=None):
        """clip：(x0, y0, x1, y1) 只畫在這個框裡（整數像素）。"""
        cx0, cy0, cx1, cy1 = clip or (0, 0, self.w, self.h)
        cx0, cy0, cx1, cy1 = max(0, cx0), max(0, cy0), min(self.w, cx1), min(self.h, cy1)
        if cx1 <= cx0 or cy1 <= cy0:
            return
        table = {}                       # 列 → {第幾格: 從這一格開始多蓋住多少}
        floor = math.floor
        for pts in polys:
            if len(pts) < 2:
                continue
            x0, y0 = pts[-1]
            for x1, y1 in pts:
                ax, ay, bx, by, sign = (x0, y0, x1, y1, 1.0) if y0 <= y1 else (x1, y1, x0, y0, -1.0)
                x0, y0 = x1, y1
                if ay == by or by <= cy0 or ay >= cy1:
                    continue
                k = (bx - ax) / (by - ay)
                if ay < cy0:
                    ax, ay = ax + k * (cy0 - ay), cy0
                if by > cy1:
                    by = cy1
                r, y, x = int(ay), ay, ax
                while y < by:
                    ny = r + 1 if r + 1 < by else by
                    nx = x + k * (ny - y)
                    d = (ny - y) * sign
                    cells = table.get(r)
                    if cells is None:
                        cells = table[r] = {}
                    xa, xb = (x, nx) if x <= nx else (nx, x)
                    if xb <= cx0:                                    # 全部在左邊外面：這一列從頭就蓋著
                        cells[cx0] = cells.get(cx0, 0.0) + d
                    elif xa < cx1:
                        ia, ib = floor(xa), floor(xb)
                        if ia == ib:
                            u = (xa + xb) / 2 - ia
                            i = ia if ia > cx0 else cx0
                            j = ia + 1 if ia + 1 > cx0 else cx0
                            cells[i] = cells.get(i, 0.0) + d * (1 - u)
                            cells[j] = cells.get(j, 0.0) + d * u
                        else:                                        # 很斜：跨好幾格，每一格各蓋住多少
                            s = d / (xb - xa)
                            before, i = 0.0, ia
                            stop = ib if ib < cx1 else cx1
                            while i <= stop:
                                lo = xa if i == ia else i
                                hi = xb if i == ib else i + 1
                                part = s * (hi - lo)                 # 這一格裡走了多高
                                cov = before + part * (i + 1 - (lo + hi) / 2)
                                j = i if i > cx0 else cx0
                                cells[j] = cells.get(j, 0.0) + cov - before
                                before += part
                                j = i + 1 if i + 1 > cx0 else cx0
                                cells[j] = cells.get(j, 0.0) + before - cov
                                i += 1
                    x, y, r = nx, ny, r + 1
        col = rgb(color)
        solid = self._solid.get(color)
        if solid is None:
            solid = self._solid[color] = bytes(col) * self.w
        cr, cg, cb = col
        rows = self.rows
        for r, cells in table.items():
            row, acc, prev = rows[r], 0.0, None
            for i in sorted(cells):
                if prev is not None and (acc > 0.004 or acc < -0.004):
                    a = (acc if acc > 0 else -acc) * alpha if -1 < acc < 1 else alpha
                    end = i if i < cx1 else cx1
                    if end > prev:
                        if a > 0.996:
                            row[prev * 3:end * 3] = solid[:(end - prev) * 3]
                        elif end - prev == 1:
                            q = prev * 3
                            p = row[q]
                            row[q] = int(p + (cr - p) * a + 0.5)
                            p = row[q + 1]
                            row[q + 1] = int(p + (cg - p) * a + 0.5)
                            p = row[q + 2]
                            row[q + 2] = int(p + (cb - p) * a + 0.5)
                        else:
                            _blend(row, prev, end, col, a)
                acc += cells[i]
                prev = i
                if prev >= cx1:
                    break
            if prev is not None and prev < cx1 and (acc > 0.004 or acc < -0.004):
                a = (acc if acc > 0 else -acc) * alpha if -1 < acc < 1 else alpha
                if a > 0.996:
                    row[prev * 3:cx1 * 3] = solid[:(cx1 - prev) * 3]
                else:
                    _blend(row, prev, cx1, col, a)

    def ring(self, r, color, k):
        """貼著邊緣一圈 1 像素的細線（圓角跟著彎），k：多不透明。深色外觀用：深藍的封面才不會融進後面。"""
        w, h, col = self.w, self.h, rgb(color)
        r = max(1, min(r, w // 2, h // 2))
        for y in (0, h - 1):
            _blend(self.rows[y], r, w - r, col, k)
        for y in range(r, h - r):
            for x in (0, w - 1):
                _blend(self.rows[y], x, x + 1, col, k)
        for j in range(r):
            for i in range(r):
                d = math.hypot(r - i - 0.5, r - j - 0.5)
                a = min(d + 0.5, r) - max(d - 0.5, r - 1)
                if a <= 0:
                    continue
                for y in (j, h - 1 - j):
                    for x in (i, w - 1 - i):
                        _blend(self.rows[y], x, x + 1, col, k * a)

    def corners(self, r, color):
        """四個角切成圓的：外面是 color（封面後面的顏色）。"""
        r = min(r, self.w // 2, self.h // 2)
        out = rgb(color)
        for j in range(r):
            for i in range(r):
                a = math.hypot(r - i - 0.5, r - j - 0.5) - r + 0.5
                if a <= 0:
                    break
                a = min(1.0, a)
                for y in (j, self.h - 1 - j):
                    row = self.rows[y]
                    for x in (i, self.w - 1 - i):
                        for n in range(3):
                            p = row[x * 3 + n]
                            row[x * 3 + n] = int(p + (out[n] - p) * a + 0.5)

    def ppm(self):
        """Tk 的 PhotoImage(data=…, format="PPM") 直接讀得懂。"""
        return b"P6\n%d %d\n255\n" % (self.w, self.h) + b"".join(self.rows)

    def png(self):
        def chunk(kind, data):
            return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")
        head = self.w.to_bytes(4, "big") + self.h.to_bytes(4, "big") + b"\x08\x02\x00\x00\x00"
        raw = b"".join(b"\x00" + bytes(row) for row in self.rows)
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def _blend(row, a, b, col, k):
    """一整段一樣的透明度：下面是同一個顏色（常見）就算一次、整段填；不然一個一個算。"""
    n = b - a
    seg = row[a * 3:b * 3]
    first = seg[:3]
    if seg == first * n:
        row[a * 3:b * 3] = bytes(int(p + (c - p) * k + 0.5) for p, c in zip(first, col)) * n
        return
    for ch in range(3):
        c = col[ch]
        seg[ch::3] = bytes(int(p + (c - p) * k + 0.5) for p in seg[ch::3])
    row[a * 3:b * 3] = seg


def raster(cover, w, h, label=0, radius=0, page="#ffffff", tone=None, edge=0.0):
    """把封面畫成 w×h。label：最下面留多高放名字（那一條是 cover.strip 的顏色，圖在它上面；bleed 的圖延伸到後面）。
    radius、page：圓角外面露出來的顏色。edge：邊緣一圈白色細線多不透明（0＝不畫；深色外觀用）。tone(顏色) → 顏色：深色、韓系外觀換調子。
    回傳 (Raster, [字])；字＝(live, x, y, 大小, 顏色, 角度, 對齊, 原本的字)。"""
    for done in steps(cover, w, h, label, radius, page, tone, edge):
        pass
    return done


# 數字的筆畫（10×14 的格子）：小圖示上的日期。Tk 的圖不能寫字，自己畫就不用管字型
_DIGITS = {
    "0": "M5 1.2C8.2 1.2 8.8 4.2 8.8 7S8.2 12.8 5 12.8 1.2 9.8 1.2 7 1.8 1.2 5 1.2Z",
    "1": "M2.4 3.8L6 1.4V12.8",
    "2": "M1.6 4.2C1.6 2.3 3 1.2 5 1.2S8.4 2.4 8.4 4.2C8.4 7.2 1.8 9.4 1.6 12.6H8.8",
    "3": "M1.8 2.4C2.6 1.6 3.8 1.2 5 1.2 7 1.2 8.2 2.3 8.2 3.9 8.2 5.6 6.8 6.6 4.6 6.6 7.2 6.6 8.7 7.8 8.7 9.6 8.7 11.6 7.1 12.8 4.9 12.8 3.4 12.8 2.2 12.3 1.4 11.5",
    "4": "M6.8 12.8V1.4L1.2 9.4H9.2",
    "5": "M8 1.4H2.6L2 6.4C2.8 5.8 3.8 5.5 4.8 5.5 7.2 5.5 8.7 7 8.7 9.1 8.7 11.3 7.1 12.8 4.8 12.8 3.4 12.8 2.3 12.4 1.4 11.6",
    "6": "M7.8 2C7 1.5 6.2 1.2 5.3 1.2 2.6 1.2 1.2 3.8 1.2 7.6 1.2 11 2.6 12.8 5 12.8S8.8 11.2 8.8 9 7.3 5.4 5.2 5.4C3.4 5.4 1.9 6.4 1.3 8",
    "7": "M1.4 1.4H8.8L4 12.8",
    "8": "M5 6.6C3 6.6 1.9 5.4 1.9 3.9S3.1 1.2 5 1.2 8.1 2.3 8.1 3.9 7 6.6 5 6.6C2.7 6.6 1.3 7.9 1.3 9.7S2.8 12.8 5 12.8 8.7 11.6 8.7 9.7 7.3 6.6 5 6.6Z",
    "9": "M2.2 12C3 12.5 3.8 12.8 4.7 12.8 7.4 12.8 8.8 10.2 8.8 6.4 8.8 3 7.4 1.2 5 1.2S1.2 2.8 1.2 5 2.7 8.6 4.8 8.6C6.6 8.6 8.1 7.6 8.7 6",
}


def _write(img, text, x, y, size, color, angle):
    """在 (x, y) 寫數字：y 是底線、x 是中間（跟 SVG 的 text-anchor="middle" 一樣）。"""
    k, step = size * 0.72 / 14, 11.6
    m = _mul(_mul((1, 0, 0, 1, x, y), _matrix(f"rotate({-angle})")), (k, 0, 0, k, -k * (step * len(text) - 1.6) / 2, -k * 12.8))
    for i, ch in enumerate(text):
        lines, closed = _flatten(_path(_DIGITS[ch]), _mul(m, (1, 0, 0, 1, i * step, 0)))
        img.fill(_outline(lines, closed, 2.6 * k), color)


def badge(cover, size, words=None, tone=None, dark=False):
    """清單前面的小圖示（v0.70.0）：和首頁同一張封面，圓角、外面透明，邊緣描一圈淡淡的線（白的封面放在白底、深的放在深底，才看得出邊）。
    words：{"day": "27"}；dark：後面是深色的。→ [一列一列的 RGBA bytes]。"""
    s = max(8, int(size))
    img, texts = raster(cover, s, s, tone=tone)
    for live, x, y, px_, color, angle, _anchor, raw in texts:
        text = str((words or {}).get(live, raw))
        if text and all(c in _DIGITS for c in text):
            _write(img, text, x, y, px_, color, angle)
    r, line, ring = s * 0.27, max(1.0, s / 34), 255 if dark else 0

    def cover_at(i, j, grow):
        """這個像素有多少在圓角方形裡（grow：往內縮多少）。"""
        a, b, rr = i + 0.5 - grow, j + 0.5 - grow, r - grow
        w = s - 2 * grow
        a, b = min(a, w - a), min(b, w - b)
        if a < rr and b < rr:
            d = rr - math.hypot(rr - a, rr - b)
        else:
            d = min(a, b)
        return max(0.0, min(1.0, d + 0.5))
    rows = []
    for j in range(s):
        src, out = img.rows[j], bytearray(4 * s)
        for i in range(s):
            q, edge = 3 * i, min(i, j, s - 1 - i, s - 1 - j)
            if edge > r:
                out[4 * i:4 * i + 4] = src[q:q + 3] + b"\xff"
                continue
            full = cover_at(i, j, 0)
            t = 0.2 * max(0.0, full - cover_at(i, j, line))
            out[4 * i:4 * i + 4] = bytes([int(v + (ring - v) * t) for v in src[q:q + 3]] + [int(255 * full + 0.5)])
        rows.append(bytes(out))
    return rows


def steps(cover, w, h, label=0, radius=0, page="#ffffff", tone=None, edge=0.0):
    """raster 的分段版：每畫完一個圖形 yield None，最後 yield (Raster, [字])。很大的一張（4K 螢幕）要 0.1 秒，分段做中間滑鼠還能動。"""
    w, h = max(1, int(w)), max(1, int(h))
    if w * h > MAX_PX:
        raise CoverError(f"圖太大了：{w}×{h}")
    tone = tone or (lambda c: c)
    label = max(0, min(int(label), h - 1))
    img = Raster(w, h, tone(cover.bg))
    clip = (0, 0, w, h if cover.bleed else h - label)
    texts = []
    for layer in cover.layers:
        base = place(layer, (0, 0, w, h - label))
        k = math.sqrt(abs(base[0] * base[3]))
        for s in layer.shapes:
            m = _mul(base, s.matrix)
            lines, closed = _flatten(s.cmds, m)
            if s.fill:
                img.fill(lines, tone(s.fill), s.alpha, clip)
            if s.stroke and s.width > 0:
                kk = k * math.sqrt(abs(s.matrix[0] * s.matrix[3] - s.matrix[1] * s.matrix[2]))
                img.fill(_outline(lines, closed, s.width * kk), tone(s.stroke), s.alpha, clip)
            yield None
        for t in layer.texts:
            m = _mul(base, t.matrix)
            texts.append((t.live, m[0] * t.x + m[2] * t.y + m[4], m[1] * t.x + m[3] * t.y + m[5],
                          t.size * math.hypot(m[0], m[1]), tone(t.fill), -math.degrees(math.atan2(m[1], m[0])), t.anchor, t.text))
    if label and not cover.bleed and cover.strip != cover.bg:
        line = bytes(rgb(tone(cover.strip))) * w
        for r in range(h - label, h):
            img.rows[r][:] = line
    if edge:
        img.ring(int(radius), "#ffffff", edge)
    if radius:
        img.corners(int(radius), page)
    yield img, texts
