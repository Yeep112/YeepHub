"""看封面畫出來長什麼樣子（v0.67.0），不用開 Yeep Hub；大的、橫的、直的、小的各畫一張（首頁上真的會出現的大小）。

    python tools/cover_preview.py magictool               清單裡的軟體（docs/covers/<id>.svg）
    python tools/cover_preview.py D:\\NewTool\\cover.svg    一個 SVG 檔；看不懂的話會說哪裡
    python tools/cover_preview.py --auto "#2f6fdb"        十種自動圖樣配這個顏色
        --out 檔名.png    存到哪（預設 cover_preview.png）
    python tools/cover_preview.py --index                 封面檔改過之後：重做網站要的 docs/covers/index.json（測試會檢查有沒有忘記）

只用標準函式庫，圖是 Yeep Hub 自己的畫圖程式（yeephub/covers.py）畫的，和首頁上看到的一樣。
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from yeephub import covers  # noqa: E402

SIZES = ((652, 432), (300, 432), (300, 210), (420, 210), (180, 210))
GAP = 14


def sheet(items, width):
    """[(cover, w, h)] → 一張 Raster：從左到右排，放不下就換行。"""
    x = y = GAP
    tall, places = 0, []
    for cover, w, h in items:
        if x > GAP and x + w + GAP > width:
            x, y, tall = GAP, y + tall + GAP, 0
        places.append((cover, x, y, w, h))
        x, tall = x + w + GAP, max(tall, h)
    page = "#ffffff"
    out = covers.Raster(width, y + tall + GAP, page)
    for cover, x, y, w, h in places:
        img, _texts = covers.raster(cover, w, h, label=int(h * 0.22), radius=20, page=page)
        for j, row in enumerate(img.rows):
            out.rows[y + j][x * 3:(x + w) * 3] = row
    return out


def index_text(folder=None):
    return json.dumps(covers.index(folder), ensure_ascii=False, indent=1) + "\n"


def write_index(folder=None):
    with open(os.path.join(folder or covers.FOLDER, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(index_text(folder))


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(description="看封面畫出來長什麼樣子")
    ap.add_argument("source", nargs="?", help="軟體的 id，或一個 SVG 檔")
    ap.add_argument("--auto", metavar="顏色", help="十種自動圖樣配這個顏色，例如 #2f6fdb")
    ap.add_argument("--out", default="cover_preview.png")
    ap.add_argument("--index", action="store_true", help="重做 docs/covers/index.json")
    a = ap.parse_args(argv)
    if a.index:
        write_index()
        out("✓ docs/covers/index.json")
        return 0
    try:
        if a.auto:
            if not covers._COLOR.match(a.auto):
                raise ValueError("顏色要寫成 #2f6fdb 這樣")
            img = sheet([(covers.parse(covers.auto_svg(n, a.auto)), 300, 210) for n in covers.PATTERNS], 5 * 314 + GAP)
            out("從左到右、從上到下：" + "、".join(covers.PATTERNS))
        else:
            if not a.source:
                raise ValueError("要給軟體的 id、SVG 檔，或 --auto 顏色")
            path = a.source if a.source.lower().endswith(".svg") else os.path.join(covers.FOLDER, a.source + ".svg")
            with open(path, encoding="utf-8") as f:
                cover = covers.parse(f.read())
            img = sheet([(cover, w, h) for w, h in SIZES], 1000)
    except (OSError, ValueError) as e:
        out(f"✗ {e}")
        return 1
    with open(a.out, "wb") as f:
        f.write(img.png())
    out(f"✓ 存成 {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
