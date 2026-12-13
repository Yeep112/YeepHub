"""把截圖工作（GitHub Actions → 截圖）的 log 裡的圖拿出來，放進 docs/shots。

    python tools/shots_from_log.py 下載的log.txt [--out docs/shots] [--only inspectr,magpie]

log 取得方式：Actions → 截圖 → 點那一次 → 拍截圖 → 右上角齒輪 → Download log；
或 gh api repos/Yeep112/YeepHub/actions/jobs/<job id>/logs > log.txt。
只收 tools/capture_shots.py 印出來、名字是 <id>.png、640×400 的 PNG；其他一律不寫。
名字是 preview-… 的是給人看的大張預覽（例如 Yeep Hub 各種風格），尺寸照標頭寫的；
只有用 --only 指名時才寫出來（平常不會跑進 docs/shots）。
"""
import base64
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


def extract(lines):
    """回傳 {id: png bytes}（同一個 id 出現兩次，用後面那張）。"""
    found, name, buf, want = {}, None, [], 0
    for line in lines:
        line = STAMP.sub("", line.rstrip("\r\n"))
        m = HEAD.search(line)
        if m:
            name, buf, want = m.group(1), [], int(m.group(4))
            size = (int(m.group(2)), int(m.group(3)))
            if size != (640, 400) and not name.startswith(PREVIEW):
                name = None
            continue
        if line.endswith("==END=="):
            text = "".join(buf)
            if name and len(text) == want:
                data = base64.b64decode(text)
                if png_size(data) == size and (size == (640, 400) or name.startswith(PREVIEW)):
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
        shots = {k: v for k, v in shots.items() if k in only}
    else:
        shots = {k: v for k, v in shots.items() if not k.startswith(PREVIEW)}
    if not shots:
        print("log 裡沒有找到截圖")
        return 1
    os.makedirs(out, exist_ok=True)
    for name, data in sorted(shots.items()):
        with open(os.path.join(out, name + ".png"), "wb") as f:
            f.write(data)
        print(f"✓ {name}.png（{len(data) // 1024} KB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
