"""把截圖工作（GitHub Actions → 截圖）的 log 裡的圖拿出來，放進 docs/shots。

    python tools/shots_from_log.py 下載的log.txt [--out docs/shots] [--only inspectr,magpie]

log 取得方式：Actions → 截圖 → 點那一次 → 拍截圖 → 右上角齒輪 → Download log；
或 gh api repos/Yeep112/YeepHub/actions/jobs/<job id>/logs > log.txt。
只收 tools/capture_shots.py 印出來、名字是 <id>.png、640×400 的 PNG，
和高解析度版 <id>-w480／-w800.png、<id>-w960／-w1280.webp（16:10，v0.8.0；960、1280 只給網站，
v0.9.0 起存成 WebP，要 Pillow）；其他一律不寫。
寫完會更新 docs/shots/sizes.json（每個軟體有哪幾種寬度，網站用來做 srcset）。
名字是 preview-… 的是給人看的大張預覽（例如 Yeep Hub 各種風格），尺寸照標頭寫的；
只有用 --only 指名時才寫出來（平常不會跑進 docs/shots）。
"""
import base64
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMP = re.compile(r"^﻿?\d{4}-\d\d-\d\dT[\d:.]+Z ")
HEAD = re.compile(r"==SHOT ([a-z0-9][a-z0-9_\-]*)\.png (\d+)x(\d+) (\d+)==$")
PREVIEW = "preview-"
B64 = re.compile(r"[A-Za-z0-9+/=]+")


def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


HD = re.compile(r"^([a-z0-9][a-z0-9_\-]*?)-w(\d{3,4})$")
HD_WIDTHS = (480, 800, 960, 1280)
WEBP_WIDTHS = (480, 800, 960, 1280)   # 網站一律用 WebP（v0.9.0，小 3～4 倍；手機也省流量）
DESKTOP_PNG = (480, 800)              # 桌面版只讀 PNG（Tk 讀不了 WebP）：這兩種另外留 PNG，最大用到 800
WEBP_QUALITY = 86


def exts_for(name):
    """這張截圖要存成哪幾種檔：<id> → .png；480、800 → .png（桌面）＋ .webp（網站）；960、1280 → 只有 .webp。"""
    m = HD.match(name)
    if not m:
        return [".png"]
    w = int(m.group(2))
    return ([".png"] if w in DESKTOP_PNG else []) + ([".webp"] if w in WEBP_WIDTHS else [])


def ext_for(name):
    """網站用的那一張的副檔名（舊的介面，給測試和工具用）。"""
    return exts_for(name)[-1]


def to_webp(data):
    """PNG bytes → WebP bytes（要 Pillow；只有 Claude 放截圖時跑，Yeep Hub 本身不用）。"""
    import io
    from PIL import Image
    with Image.open(io.BytesIO(data)) as img:
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "WEBP", quality=WEBP_QUALITY, method=6)
    return buf.getvalue()


def webp_size(data):
    """WebP 檔頭裡的寬高（VP8、VP8L、VP8X 三種）；不是 WebP 回傳 None。"""
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    kind = data[12:16]
    if kind == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
        return (int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF)
    if kind == b"VP8L" and data[20:21] == b"\x2f":
        b = int.from_bytes(data[21:25], "little")
        return ((b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1)
    if kind == b"VP8X":
        return (int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1)
    return None


def ok_size(name, size):
    """這個名字該是多大：<id> → 640×400；<id>-wNNN → NNN×(NNN×10/16)；預覽圖照標頭。"""
    if name.startswith(PREVIEW):
        return True
    m = HD.match(name)
    if m:
        w = int(m.group(2))
        return w in HD_WIDTHS and size == (w, w * 400 // 640)
    return size == (640, 400)


def base_id(name):
    m = HD.match(name)
    return m.group(1) if m else name


def extract(lines):
    """回傳 {id: png bytes}（同一個 id 出現兩次，用後面那張）。"""
    found, name, buf, want = {}, None, [], 0
    for line in lines:
        line = STAMP.sub("", line.rstrip("\r\n"))
        m = HEAD.search(line)
        if m:
            name, buf, want = m.group(1), [], int(m.group(4))
            size = (int(m.group(2)), int(m.group(3)))
            if not ok_size(name, size):
                name = None
            continue
        if line.endswith("==END=="):
            text = "".join(buf)
            if name and len(text) == want:
                data = base64.b64decode(text)
                if png_size(data) == size and ok_size(name, size):
                    found[name] = data
            name = None
            continue
        if name and B64.fullmatch(line):
            buf.append(line)
    return found


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out, only, src = os.path.join(ROOT, "docs", "shots"), set(), None
    rest = list(argv)
    while rest:
        a = rest.pop(0)
        if a == "--out":
            out = rest.pop(0)
        elif a == "--only":
            only = set(x.strip() for x in rest.pop(0).split(",") if x.strip())
        else:
            src = a
    if not src:
        print(__doc__)
        return 2
    with open(src, encoding="utf-8", errors="replace") as f:
        shots = extract(f)
    if only:
        shots = {k: v for k, v in shots.items() if k in only or (base_id(k) in only and not k.startswith(PREVIEW))}
    else:
        shots = {k: v for k, v in shots.items() if not k.startswith(PREVIEW)}
    if not shots:
        print("log 裡沒有找到截圖")
        return 1
    if any(".webp" in exts_for(k) for k in shots):
        try:
            import PIL  # noqa: F401
        except ImportError:
            print("要 Pillow 才能把高解析度截圖轉成 WebP：pip install pillow")
            return 1
    os.makedirs(out, exist_ok=True)
    for name, png in sorted(shots.items()):
        exts = exts_for(name)
        for old in (".png", ".webp"):                      # 不該有的格式拿掉（例如以前 960 是 PNG）
            p = os.path.join(out, name + old)
            if old not in exts and os.path.isfile(p):
                os.remove(p)
        for ext in exts:
            data = to_webp(png) if ext == ".webp" else png
            with open(os.path.join(out, name + ext), "wb") as f:
                f.write(data)
            print(f"✓ {name}{ext}（{len(data) // 1024} KB）")
    write_sizes(out)
    return 0


def write_sizes(out):
    """docs/shots/sizes.json：{軟體 id: [有的高解析度寬度]}（照資料夾裡真的有的檔重算）。"""
    sizes = {}
    for fn in sorted(os.listdir(out)):
        stem, ext = os.path.splitext(fn)
        m = HD.match(stem) if ext in (".png", ".webp") else None
        if m and int(m.group(2)) in HD_WIDTHS and ext == ".webp" and \
                all(os.path.isfile(os.path.join(out, stem + e)) for e in exts_for(stem)):
            sizes.setdefault(m.group(1), []).append(int(m.group(2)))     # 該有的檔都在才列
    path = os.path.join(out, "sizes.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({k: sorted(v) for k, v in sorted(sizes.items())}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return path


if __name__ == "__main__":
    sys.exit(main())
