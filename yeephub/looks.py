"""外觀用的小工具（v0.4.0）：自己的圖片（會動的 GIF）、標題列的動態島、標題列的裝飾。

只用 tkinter（標準函式庫）：Python 3.9 可以跑，量測電腦上不另外裝套件。
  ‧ Picture：讀 PNG／GIF（會動的 GIF 每一格都讀；有省略重複部分的 GIF 會一格一格疊起來），
    縮放成「整張放得進去」（卡片）或「蓋滿」（標題列）。
  ‧ Anim：讓一張會動的圖在某個元件上一格一格換；元件不見了就自己停。
  ‧ Island：標題列中間的黑色膠囊（像手機的動態島）。平常顯示總覽；有軟體在下載、安裝、打開時，
    膠囊會慢慢變長、顯示進度；不只一件事時，滑鼠移過去會展開看全部。
  ‧ draw_deco：各風格的標題列裝飾（圓、星星、細線），畫在漸層上面。
"""
from __future__ import annotations

import math
import tkinter as tk

from . import media, paint


def mix(c1, c2, t):
    t = min(1.0, max(0.0, t))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def fit_fraction(target, max_zoom=3, max_sub=8):
    """不超過 target 的最大 a/b（整張放得進去）；target ≥ 1 時不放大。"""
    if target >= 1:
        return 1, 1
    best = (1, max_sub)
    for b in range(1, max_sub + 1):
        for a in range(1, max_zoom + 1):
            if a < b and a / b <= target + 1e-9 and a / b > best[0] / best[1]:
                best = (a, b)
    return best


def cover_fraction(target, max_zoom=3, max_sub=8):
    """不小於 target 的最小 a/b（蓋滿）；要放大超過 max_zoom 倍時就放大 max_zoom 倍（剩下的露出底下的漸層）。"""
    if target > max_zoom:
        return max_zoom, 1
    best = (max_zoom, 1)
    for b in range(1, max_sub + 1):
        for a in range(1, max_zoom + 1):
            if a / b >= target - 1e-9 and a / b < best[0] / best[1]:
                best = (a, b)
    return best


class Picture:
    """一張使用者的圖片：frames（PhotoImage）、delays（毫秒）。讀不到時 ok 是 False。"""

    def __init__(self, path, max_frames=media.MAX_FRAMES):
        self.path = path
        self.frames, self.delays = [], []
        self.cache = {}
        try:
            self._load(max_frames)
        except Exception:  # noqa: BLE001  — 圖壞了就當沒有圖
            self.frames, self.delays = [], []

    @property
    def ok(self):
        return bool(self.frames)

    @property
    def animated(self):
        return len(self.frames) > 1

    def _load(self, max_frames):
        if not self.path:
            return
        if not self.path.lower().endswith(".gif"):
            self.frames = [tk.PhotoImage(file=self.path)]
            self.delays = [0]
            return
        raws = []
        while len(raws) < 1000:
            try:
                raws.append(tk.PhotoImage(file=self.path, format=f"gif -index {len(raws)}"))
            except tk.TclError:
                break
        if not raws:
            return
        info = media.gif_frames(self.path)
        delays = [d for d, _disp in info] + [media.DEFAULT_DELAY] * len(raws)
        disposal = [disp for _d, disp in info] + [0] * len(raws)
        w, h = raws[0].width(), raws[0].height()
        # 有些 GIF 每一格只存「跟上一格不一樣的地方」：一格一格疊起來才是完整的畫面
        frames, base = [], None
        for i, raw in enumerate(raws):
            comp = tk.PhotoImage(width=w, height=h)
            if base is not None:
                comp.tk.call(comp, "copy", base)
            comp.tk.call(comp, "copy", raw, "-compositingrule", "overlay")
            frames.append(comp)
            base = None if disposal[i] == 2 else comp
        step = max(1, math.ceil(len(frames) / max_frames))
        self.frames = frames[::step]
        self.delays = [sum(delays[i:i + step]) or media.DEFAULT_DELAY for i in range(0, len(frames), step)]

    def size(self):
        return (self.frames[0].width(), self.frames[0].height()) if self.frames else (0, 0)

    def scaled(self, a, b):
        key = (a, b)
        if key not in self.cache:
            out = []
            for f in self.frames:
                img = f.zoom(a, a) if a > 1 else f
                out.append(img.subsample(b, b) if b > 1 else img)
            self.cache[key] = out
        return self.cache[key]

    def fit(self, max_w, max_h):
        """整張放得進去；小圖會放大整數倍（最多 4 倍）。"""
        w, h = self.size()
        if not w:
            return []
        target = min(max_w / w, max_h / h)
        if target >= 2:
            return self.scaled(min(4, int(target)), 1)
        return self.scaled(*fit_fraction(target))

    def cover(self, box_w, box_h):
        """蓋滿整個框（多出來的被切掉）；小圖會一直放大到蓋滿。"""
        w, h = self.size()
        if not w:
            return []
        target = max(box_w / w, box_h / h)
        return self.scaled(*cover_fraction(target, max_zoom=max(3, min(40, math.ceil(target)))))

    def paste(self, out, i, w, h):
        """第 i 格蓋滿 out 的 (0, 0, w, h)，多的切掉（v0.67.0 封面牆）。只做這一格、不留下來：
        會動的 GIF 每一格都放大存著的話，一張大封面就要上百 MB。"""
        f = self.frames[i % len(self.frames)]
        fw, fh = f.width(), f.height()
        target = max(w / fw, h / fh)
        a, b = cover_fraction(target, max_zoom=max(3, min(40, math.ceil(target))))
        nw, nh = min(fw, math.ceil(w * b / a)), min(fh, math.ceil(h * b / a))
        x, y = (fw - nw) // 2, (fh - nh) // 2
        call, part = out.tk.call, ("-from", x, y, x + nw, y + nh)
        if a > 1 and b > 1 and nw * nh * a * a < 12_000_000:        # 先放大再抽樣才不會一格一格的；太大的照片就直接抽樣
            big = tk.PhotoImage(master=out.tk, width=nw * a, height=nh * a)
            call(big, "copy", f, *part, "-zoom", a, a)
            call(out, "copy", big, "-to", 0, 0, w, h, "-subsample", b, b)
        else:
            call(out, "copy", f, *part, "-to", 0, 0, w, h, "-zoom", a, a, "-subsample", b, b)


class Anim:
    """一格一格換圖。show(frame) 負責把圖放上去；元件被刪掉就停。"""

    def __init__(self, widget, frames, delays, show):
        self.widget, self.frames, self.delays, self.show = widget, frames, delays, show
        self.i, self.job = 0, None
        if frames:
            show(frames[0])
            if len(frames) > 1:
                self.job = widget.after(self._delay(0), self.tick)

    def _delay(self, i):
        return max(20, int(self.delays[i] if i < len(self.delays) else media.DEFAULT_DELAY))

    def tick(self):
        self.job = None
        try:
            if not self.widget.winfo_exists():
                return
            self.i = (self.i + 1) % len(self.frames)
            self.show(self.frames[self.i])
            self.job = self.widget.after(self._delay(self.i), self.tick)
        except tk.TclError:
            pass

    def stop(self):
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None


def clip_text(font, text, width):
    """放不下就從後面截掉、加「…」（畫在 Canvas 上的字不會自己換行）。"""
    if width <= 0:
        return ""
    if font.measure(text) <= width:
        return text
    fits, over = 0, len(text)                    # 對半找放得下的最多幾個字（一個字一個字刪，長的說明要量幾十次）
    while over - fits > 1:
        mid = (fits + over) // 2
        if font.measure(text[:mid] + "…") <= width:
            fits = mid
        else:
            over = mid
    return text[:fits] + "…" if fits else ""


def clip_lines(font, text, width, lines, even=False):
    """最多 lines 行，放不下的截掉加「…」→ [一行, 一行]。even：剛好兩行時斷在標點、兩行差不多長（封面上的一句話）。"""
    return paint.clip_lines(font.measure, lambda s, w: clip_text(font, s, w), text, width, lines, even)


def pill(c, x0, y0, x1, y1, fill, tags, r=None, painter=None, under=None):
    """圓角長方形（高度剛好是兩倍半徑時就是膠囊）。給 painter 和 under（後面的顏色：x → 顏色）時，四個角用算好的圖，邊緣不會鋸齒。"""
    r = min(r or (y1 - y0) / 2, (y1 - y0) / 2, (x1 - x0) / 2)
    kw = {"fill": fill, "outline": fill, "tags": tags}
    if painter is not None and under is not None and r >= 3:
        r = int(r)
        c.create_rectangle(x0, y0, x1 - 1, y1 - 1, **kw)
        for which, x, y in (("nw", x0, y0), ("ne", x1 - r, y0), ("sw", x0, y1 - r), ("se", x1 - r, y1 - r)):
            c.create_image(x, y, image=painter.corner(r, which, fill, under(x + r / 2)), anchor="nw", tags=tags)
        return
    c.create_rectangle(x0 + r, y0, x1 - r, y1, **kw)
    c.create_rectangle(x0, y0 + r, x1, y1 - r, **kw)
    for cx, cy in ((x0, y0), (x1 - 2 * r, y0), (x0, y1 - 2 * r), (x1 - 2 * r, y1 - 2 * r)):
        c.create_oval(cx, cy, cx + 2 * r, cy + 2 * r, **kw)


DOTS = {"ok": "#4ade80", "update": "#fbbf24", "busy": "#7cc4ff", "done": "#c4b5fd", "bad": "#ff8a8a"}


class Island:
    """動態島：畫在標題列的 Canvas 上（tag "island"）。lines = [(種類, 文字, 進度 0~1 或 None)]。"""

    BG, FG, SUB, TRACK = "#0b0b10", "#ffffff", "#a9b0c2", "#2b2f3a"
    LINE = 22
    TAG = "island"

    def __init__(self, canvas, font, small, on_resize=None):
        self.c, self.font, self.small = canvas, font, small
        self.painter = self.under = None    # 圓角用算好的圖畫（v0.50.0）；標題列放自己的圖片時是 None，退回 Canvas 的圓弧
        self.align = "center"               # "right"：寬的視窗放在搜尋框右邊，靠右伸縮
        self.on_resize = on_resize          # 展開／收起（高度變了）時請標題列重排
        self.lines = []
        self.cur_w = None
        self.target_w = 0
        self.cx = self.y = 0
        self.max_w = 300
        self.room = None
        self.hidden = False                 # 標題列決定這次不畫（平常、沒有新的話要說；v0.61.0）
        self.expanded = False
        self._job = None
        canvas.tag_bind(self.TAG, "<Enter>", lambda e: self._hover(True))
        canvas.tag_bind(self.TAG, "<Leave>", lambda e: self._hover(False))

    @property
    def base_h(self):
        return max(32, self.font.metrics("linespace") + 14)

    def height(self, lines=None):
        lines = self.lines if lines is None else lines
        n = len(lines) if (self.expanded and len(lines) > 1) else 1
        return self.base_h + (n - 1) * self.LINE

    def _left(self, w):
        return int(self.cx - w) if self.align == "right" else int(self.cx - w / 2)

    def natural_w(self):
        shown = self.lines if self.expanded else self.lines[:1]
        w = 0
        for kind, text, pct in shown:
            w = max(w, self.font.measure(text) + (self.small.measure(" 100%") if pct is not None else 0))
        if not self.expanded and len(self.lines) > 1:
            w += self.small.measure(f"  +{len(self.lines) - 1}")
        return w + 52

    def quiet(self):
        """只有一句、而且是別的地方已經有的（種類 "quiet"）。"""
        return len(self.lines) == 1 and self.lines[0][0] == "quiet"

    def hide(self):
        self.hidden = True
        self.stop()
        try:
            self.c.delete(self.TAG)
        except Exception:  # noqa: BLE001 — 標題列已經關掉
            pass

    def set(self, lines):
        """換內容：行數變了（高度跟著變）就請標題列重排；不然只重畫膠囊（寬度慢慢變）。"""
        lines = list(lines) or [("ok", "", None)]
        was = self.quiet() if self.lines else None
        resize = len(lines) != len(self.lines) and (self.expanded or len(lines) == 1 or len(self.lines) <= 1)
        self.lines = lines
        resize = resize or (was is not None and was != self.quiet()) or (self.hidden and not self.quiet())
        if len(lines) <= 1:
            self.expanded = False
        self.target_w = min(self.natural_w(), self.max_w)
        room = self.room                    # 和搜尋框同一排時，搜尋框留給它多寬（v0.57.0）：以前字變長了搜尋框沒有讓開，左半邊被蓋住
        moved = room and (self.target_w > room + 1 or self.target_w < room * 0.5)
        if (resize or moved) and self.on_resize:
            self.on_resize()
        else:
            self._animate()

    def place(self, cx, y, max_w):
        """標題列重畫時呼叫：膠囊的中心 x、上緣 y、最寬多少。"""
        resized = abs(max(120, max_w) - self.max_w) > 1
        self.cx, self.y, self.max_w = cx, y, max(120, max_w)
        self.target_w = min(self.natural_w(), self.max_w)
        if self.cur_w is None or resized:
            self.cur_w = self.target_w            # 視窗大小變了：直接到位；內容變了才慢慢伸縮
        self.cur_w = min(self.cur_w, self.max_w)
        self.draw()
        self._animate()

    def _hover(self, on):
        if on == self.expanded or (on and len(self.lines) <= 1):
            return
        self.expanded = on
        self.target_w = min(self.natural_w(), self.max_w)
        if self.on_resize:
            self.on_resize()

    def _animate(self):
        if self._job is None and self.cur_w is not None and abs(self.cur_w - self.target_w) > 0.5:
            self._job = self.c.after(16, self._step)

    def _step(self):
        self._job = None
        try:
            if not self.c.winfo_exists():
                return
        except tk.TclError:
            return
        d = self.target_w - self.cur_w
        self.cur_w = self.target_w if abs(d) < 1.5 else self.cur_w + d * 0.3
        self.draw()
        self._animate()

    def stop(self):
        if self._job is not None:
            try:
                self.c.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def draw(self):
        c = self.c
        try:
            c.delete(self.TAG)
        except tk.TclError:
            return
        if not self.lines or self.cur_w is None or self.hidden:
            return
        w, h = int(self.cur_w), self.height()
        x0, y0 = self._left(w), self.y
        x1 = x0 + w
        pill(c, x0, y0, x1, y0 + h, self.BG, (self.TAG,), r=self.base_h // 2, painter=self.painter, under=self.under)
        shown = self.lines if (self.expanded and len(self.lines) > 1) else self.lines[:1]
        more = "" if self.expanded or len(self.lines) <= 1 else f"+{len(self.lines) - 1}"
        more_w = self.small.measure("  " + more) if more else 0
        for i, (kind, text, pct) in enumerate(shown):
            cy = y0 + self.base_h / 2 + i * self.LINE
            dot = DOTS.get(kind, DOTS["ok"])
            c.create_oval(x0 + 14, cy - 4, x0 + 22, cy + 4, fill=dot, outline=dot, tags=(self.TAG,))
            right = x1 - 16 - (more_w if i == 0 else 0)
            pct_text = f"{int(pct * 100)}%" if pct is not None else ""
            if pct_text:
                c.create_text(right, cy, text=pct_text, font=self.small, fill=self.SUB, anchor="e", tags=(self.TAG,))
                right -= self.small.measure(" " + pct_text)
            c.create_text(x0 + 30, cy, text=clip_text(self.font, text, right - x0 - 34), font=self.font,
                          fill=self.FG, anchor="w", tags=(self.TAG,))
            if pct is not None:
                by = cy + self.font.metrics("linespace") / 2 + 3
                bx0, bx1 = x0 + 30, x1 - 16
                c.create_line(bx0, by, bx1, by, fill=self.TRACK, width=2, tags=(self.TAG,))
                c.create_line(bx0, by, bx0 + max(2, (bx1 - bx0) * min(1.0, pct)), by, fill=dot, width=2,
                              tags=(self.TAG,))
        if more:
            c.create_text(x1 - 16, y0 + self.base_h / 2, text=more, font=self.small, fill=self.SUB, anchor="e",
                          tags=(self.TAG,))

    def box(self):
        if self.cur_w is None:
            return None
        w = int(self.cur_w)
        x0 = self._left(w)
        return x0, self.y, x0 + w, self.y + self.height()


def draw_deco(c, style, w, h, grad, tags="bg"):
    """標題列的裝飾（在漸層上面、字和按鈕下面）。位置固定，不用亂數：每次重畫都一樣。"""
    a, b = grad
    if style == "sparkle":                     # 日系動漫：大大小小的星星（v0.50.0 拿掉光暈：按鈕的圓角配不到它的顏色）
        stars = [(0.08, 0.80, 10, "✦"), (0.22, 0.18, 7, "✧"), (0.36, 0.70, 8, "✦"), (0.55, 0.12, 12, "✧"),
                 (0.63, 0.86, 7, "✦"), (0.74, 0.30, 9, "✦"), (0.88, 0.66, 14, "✧"), (0.95, 0.18, 8, "✦"),
                 (0.47, 0.42, 6, "✧"), (0.30, 0.95, 6, "✦")]
        for fx, fy, size, ch in stars:
            col = mix("#ffffff", b, 0.15 if size > 9 else 0.3)
            c.create_text(w * fx, h * fy, text=ch, fill=col, font=("TkDefaultFont", size), tags=tags)
    elif style == "soft":                      # 韓系：淡淡的大圓圈線條和幾個小點
        line = mix(a, "#ffffff", 0.45)
        c.create_oval(w - 300, -180, w + 60, 180, outline=line, width=1, tags=tags)
        c.create_oval(w - 250, -130, w + 10, 130, outline=line, width=1, tags=tags)
        c.create_oval(w * 0.30, h - 40, w * 0.30 + 220, h + 180, fill=mix(b, "#ffffff", 0.35), outline="",
                      tags=tags)
        for fx, fy in ((0.12, 0.25), (0.15, 0.32), (0.86, 0.78), (0.6, 0.2)):
            c.create_oval(w * fx - 3, h * fy - 3, w * fx + 3, h * fy + 3, fill=mix(b, "#ffffff", 0.2),
                          outline="", tags=tags)
    elif style == "plain":                     # 清爽／深色：不放裝飾（v0.50.0）：顏色留給下面的啟動磚
        return
    else:                                      # 兩個淡淡的圓
        c.create_oval(w - 240, -140, w + 80, 150, fill=mix(b, "#ffffff", 0.12), outline="", tags=tags)
        c.create_oval(w * 0.42, h - 46, w * 0.42 + 280, h + 160, fill=mix(a, "#ffffff", 0.08), outline="",
                      tags=tags)
