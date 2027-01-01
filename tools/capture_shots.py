"""幫每個軟體拍介面截圖，做成 docs/shots/<id>.png（Yeep Hub 卡片和網站都用這些圖）。

    python tools/capture_shots.py 輸出資料夾 [--only inspectr,magpie]

平常不用自己跑：commit 訊息加 [shots] 推到 pending，或在 GitHub → Actions → 截圖 → Run workflow，
雲端的 Windows 會跑這支（字型和你電腦一樣）。拍好之後用 tools/shots_from_log.py 把圖放進 docs/shots。

每個軟體都用自己的範例或合成資料，不讀任何真實資料；暫存資料夾用完就刪。
輸出資料夾裡：<id>.png 是網站用的格式（640×400，256 色，舊版 Yeep Hub 也讀這張），
<id>-w480／-w800／-w960／-w1280.png 是高解析度螢幕用的全彩版（v0.8.0；原圖夠寬才做），raw/ 是原圖（960 寬）。
網站格式的圖會用 base64 印進 log（在下載不了 artifact 的地方也拿得到）。任何一個軟體拍不到不會影響其他的。
"""
import base64
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
WORK = None
RAW_WIDTH = 960
DOCS_SIZE = (640, 400)
HD_WIDTHS = (480, 800, 960, 1280)      # 全彩、寬:高 = 16:10；Yeep Hub 和網站依卡片寬度、螢幕縮放挑（不用 tk 縮放，字不會糊）


def log(*a):
    print(*a, flush=True)


def run(cmd, cwd=None, env=None, timeout=900):
    log("$", " ".join(cmd))
    e = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", **(env or {}))
    p = subprocess.run(cmd, cwd=cwd, env=e, timeout=timeout, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    tail = (p.stdout + p.stderr)[-3000:]
    log(tail)
    return p.returncode


def clone(repo):
    dst = os.path.join(WORK, repo.split("/")[1])
    if not os.path.isdir(dst):
        run(["git", "clone", "-q", "--depth", "1", f"https://github.com/{repo}", dst])
    return dst


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_http(url, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=3).read(100)
            return True
        except Exception:
            time.sleep(1)
    return False


def browser_shot(url, path, size=(1280, 800), wait_ms=2500, click=None, hide=None, scale=1, folder=None):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("SHOTS_CHROME") or None)
        pg = b.new_page(viewport={"width": size[0], "height": size[1]}, device_scale_factor=scale, locale="zh-TW")
        if folder:                                   # 網站的檔直接從資料夾給瀏覽器（不用另外開伺服器）
            def give(route):
                f = os.path.join(folder, *urllib.parse.unquote(urllib.parse.urlsplit(route.request.url).path).strip("/").split("/"))
                if os.path.isfile(f):
                    route.fulfill(path=f, content_type="text/javascript" if f.endswith((".js", ".mjs")) else None)
                else:
                    route.fulfill(status=404, body="")
            pg.route("**/*", give)
        pg.goto(url, wait_until="load", timeout=90000)
        pg.wait_for_timeout(wait_ms)
        for sel in (click or []):
            try:
                pg.click(sel, timeout=3000)
                pg.wait_for_timeout(800)
            except Exception as e:
                log("  （點不到", sel, e, "）")
        if hide:                                     # 會蓋住畫面的提示（例如「已更新到 v…」）
            pg.eval_on_selector_all(hide, "els => els.forEach(e => e.style.setProperty('display', 'none', 'important'))")     # 不用加樣式的寫法：Lemma、Daybook 的 CSP 會擋
        pg.screenshot(path=path)
        b.close()


def docs_image(src, size=DOCS_SIZE, colors=256):
    """一張截圖 → 網站和卡片用的格式：size（預設 640×400）、上方對齊（太長切掉下面，太短用最下面的顏色補）。
    colors=256 → 256 色 PNG（小）；None → 全彩（高解析度版）。"""
    from PIL import Image
    img = Image.open(src).convert("RGB")
    w, h = size
    img = img.resize((w, max(1, round(img.height * w / img.width))), Image.LANCZOS)
    if img.height >= h:
        img = img.crop((0, 0, w, h))
    else:
        canvas = Image.new("RGB", (w, h), img.getpixel((0, img.height - 1)))
        canvas.paste(img, (0, 0))
        img = canvas
    if not colors:
        return img
    return img.quantize(colors=colors, method=Image.MEDIANCUT, dither=Image.FLOYDSTEINBERG)


def hd_sizes(src):
    """原圖夠寬（不放大）才做的高解析度寬度。"""
    from PIL import Image
    with Image.open(src) as img:
        width = img.width
    return [w for w in HD_WIDTHS if w <= width]


def save_raw(app_id, files, out):
    from PIL import Image
    raw = os.path.join(out, "raw")
    os.makedirs(raw, exist_ok=True)
    for i, f in enumerate(files):
        img = Image.open(f).convert("RGB")
        if img.width > RAW_WIDTH:
            img = img.resize((RAW_WIDTH, round(img.height * RAW_WIDTH / img.width)), Image.LANCZOS)
        img.save(os.path.join(raw, f"{app_id}-{i}.png"), optimize=True)


def print_b64(name, path, size):
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    log(f"==SHOT {name} {size[0]}x{size[1]} {len(data)}==")
    for k in range(0, len(data), 4000):
        print(data[k:k + 4000])
    log("==END==")


def keep(app_id, files, out):
    """files 依偏好排好（第一張就是網站要用的）。回傳有沒有存到。"""
    files = [f for f in (files or []) if f and os.path.isfile(f)]
    if not files:
        log(f"{app_id}：沒有拍到圖")
        return False
    save_raw(app_id, files, out)
    path = os.path.join(out, app_id + ".png")
    docs_image(files[0]).save(path, optimize=True)
    print_b64(app_id + ".png", path, DOCS_SIZE)
    for w in hd_sizes(files[0]):
        size = (w, w * DOCS_SIZE[1] // DOCS_SIZE[0])
        hd = os.path.join(out, f"{app_id}-w{w}.png")
        docs_image(files[0], size, colors=None).save(hd, optimize=True)
        print_b64(os.path.basename(hd), hd, size)
    if app_id == "yeephub":
        # 各種風格的大張預覽（給人看；shots_from_log 只有指名時才寫出來）
        from PIL import Image
        for f in files:
            theme = os.path.splitext(os.path.basename(f))[0].replace("hub-", "")
            prev = os.path.join(out, f"preview-yeephub-{theme}.png")
            img = Image.open(f).convert("RGB")
            if img.width > RAW_WIDTH:
                img = img.resize((RAW_WIDTH, round(img.height * RAW_WIDTH / img.width)), Image.LANCZOS)
            img.save(prev, optimize=True)
            print_b64(os.path.basename(prev), prev, img.size)
    return True


# ---- 各軟體 ----
def magictool():
    d = clone("Yeep112/MagicTool")
    out = os.path.join(WORK, "mt_shots")
    run([PY, "tools/screenshot.py", out], cwd=d, timeout=900)
    return [os.path.join(out, n) for n in ("11_visual.png", "03_sample_overview.png", "21_flake_layout.png")]


def lowtempanalysis():
    d = clone("Yeep112/LowTempAnalysis")
    out = os.path.join(WORK, "lta_shots")
    run([PY, "-m", "lta", "screenshot", out, "--size", "1366x768"], cwd=d, timeout=1200)
    files = sorted(glob.glob(os.path.join(out, "*.png")))
    log("LTA 截圖：", [os.path.basename(f) for f in files])
    pick = [f for word in ("2D_雙閘極", "2D_切換電流_摺疊", "1D_曲線_標溫度") for f in files if word in f]
    return pick + [f for f in files if f not in pick][:2]


def magpie():
    d = clone("Yeep112/Magpie")
    out = os.path.join(WORK, "magpie.png")
    code = ("import sys; sys.path.insert(0, '.'); from magpie import gui; "
            f"gui.selftest(screenshot={out!r})")
    run([PY, "-c", code], cwd=d, timeout=600)
    return [out]


def daybook():
    """現在卡片上的那張（v0.51.0）是示範的今天頁（docs/index.html?demo，1280×800、1.5 倍、藏掉示範的提示列），在 Claude 的環境拍：雲端 Windows 沒有好看的中文字型。
    Daybook 自己帶假資料（python -m daybook --demo-data，全部是編的）：寫進暫存 → 照平常開起來（不開視窗）→ 拍電腦和手機兩種寬度。"""
    d = clone("Yeep112/Daybook")
    home = os.path.join(WORK, "daybook_home")
    extra = {"DAYBOOK_HOME": home, "YEEPHUB_STATUS_DIR": os.path.join(WORK, "daybook_status"),
             "YEEP_MSG_DIR": os.path.join(WORK, "daybook_inbox")}          # 不碰這台電腦真的 Daybook 和 Yeep Hub 的資料
    if run([PY, "-m", "daybook", "--demo-data", os.path.join(home, "data")], cwd=d, env=extra, timeout=120) != 0:
        log("Daybook：假資料寫不出來（main 上還沒有發佈的版本？）")
        return []
    proc = subprocess.Popen([PY, "-m", "daybook", "--no-window", "--seconds", "240"], cwd=d,
                            env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", **extra),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    try:
        url = daybook_url(proc.stdout.readline())
        if not url:
            log("Daybook 沒有開起來")
            return []
        got = []
        for i, size in enumerate(((1280, 800), (390, 844))):
            f = os.path.join(WORK, f"daybook{i}.png")
            browser_shot(url, f, size=size, wait_ms=1500, hide="#toast")
            got.append(f)
        return got
    finally:
        proc.terminate()


def lemma():
    """示範的書架（docs/index.html?demo，內容全部是編的，不會存）：畫面的檔直接從資料夾給瀏覽器，不開伺服器、不執行 Lemma 的電腦版。卡片上的那張在 Claude 的環境拍（1.5 倍），字型是它自己帶的，哪裡拍都一樣。"""
    d = clone("Yeep112/Lemma")
    got = []
    for i, size in enumerate(((1040, 650), (390, 844))):
        f = os.path.join(WORK, f"lemma{i}.png")
        browser_shot("http://127.0.0.1:1/index.html?demo", f, size=size, wait_ms=2500, hide="#banner, #toast", scale=1.5, folder=os.path.join(d, "docs"))
        got.append(f)
    return got


def daybook_url(line):
    """Daybook 開起來印的那一行 → 網址；只認這台電腦自己的位址（127.0.0.1）。"""
    line = (line or "").strip()
    head = "http://127.0.0.1:"
    return line if line.startswith(head) and "/?k=" in line and " " not in line else ""


def tallomi():
    d = clone("Yeep112/tallomi")
    zips = sorted(glob.glob(os.path.join(d, "Pennyworth-*.zip")))
    if not zips:
        log("Tallomi：找不到 zip")
        return []
    app = os.path.join(WORK, "tallomi_app")
    shutil.unpack_archive(zips[-1], app)
    pw = os.path.join(app, "pennyworth")
    run([PY, "-m", "pip", "install", "-q", "Flask>=3.0", "waitress>=3.0", "gspread>=6.0", "google-auth>=2.30"])
    port = free_port()
    data = os.path.join(WORK, "tallomi_data")
    os.makedirs(data)
    env = dict(os.environ, PENNYWORTH_DATA_DIR=data, PYTHONUTF8="1")
    proc = subprocess.Popen([PY, "run.py", "--no-open", "--port", str(port)], cwd=pw, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        if not wait_http(f"http://127.0.0.1:{port}/", 90):
            log("Tallomi 沒有開起來：", proc.stdout.read(3000) if proc.poll() is not None else "")
            return []
        got = []
        for i, size in enumerate(((1280, 800), (390, 844))):
            f = os.path.join(WORK, f"tallomi{i}.png")
            browser_shot(f"http://127.0.0.1:{port}/", f, size=size, wait_ms=3500, click=["text=之後再說"])
            got.append(f)
        return got
    finally:
        proc.terminate()


def notebook():
    nb_dir = os.path.join(WORK, "nb")
    os.makedirs(nb_dir)
    sample = {
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": ["# 量測筆記\n", "用 Notebook Launcher 一鍵打開 Jupyter Notebook。"]},
            {"cell_type": "code", "execution_count": 1, "metadata": {}, "outputs": [
                {"name": "stdout", "output_type": "stream", "text": ["R(T=2 K) = 12.3 Ω\n"]}],
             "source": ["import numpy as np\n", "T = np.linspace(2, 300, 50)\n", "print('R(T=2 K) = 12.3 Ω')"]},
        ],
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
        "nbformat": 4, "nbformat_minor": 5}
    with open(os.path.join(nb_dir, "量測筆記.ipynb"), "w", encoding="utf-8") as f:
        json.dump(sample, f, ensure_ascii=False)
    port = free_port()
    proc = subprocess.Popen([PY, "-m", "notebook", "--no-browser", f"--port={port}", "--ServerApp.token=",
                             "--ServerApp.password=", f"--ServerApp.root_dir={nb_dir}"], cwd=nb_dir,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        if not wait_http(f"http://127.0.0.1:{port}/tree", 90):
            log("Notebook 沒有開起來")
            return []
        f = os.path.join(WORK, "notebook.png")
        browser_shot(f"http://127.0.0.1:{port}/notebooks/%E9%87%8F%E6%B8%AC%E7%AD%86%E8%A8%98.ipynb", f,
                     wait_ms=6000)
        return [f]
    finally:
        proc.terminate()


def inspectr():
    """plottr 的 Inspectr：合成的 qcodes 資料庫，選好日期和一筆量測（見 tools/shot_inspectr.py）。"""
    f = os.path.join(WORK, "inspectr.png")
    run([PY, os.path.join(ROOT, "tools", "shot_inspectr.py"), f, "1024x640"], timeout=600)
    return [f]


def yeephub():
    out = os.path.join(WORK, "hub")
    run([PY, os.path.join(ROOT, "YeepHub.pyw"), "--shot", out], cwd=ROOT, timeout=300)
    files = sorted(glob.glob(os.path.join(out, "*.png")))
    return sorted(files, key=lambda f: "light" not in os.path.basename(f))  # 淺色的當網站用的那張


STEPS = [yeephub, magictool, lowtempanalysis, magpie, daybook, lemma, tallomi, notebook, inspectr]


def parse_args(argv):
    out, only = "shots", set()
    rest = list(argv)
    while rest:
        a = rest.pop(0)
        if a == "--only":
            only |= set(x.strip() for x in rest.pop(0).split(",") if x.strip())
        else:
            out = a
    only |= set(x.strip() for x in os.environ.get("SHOTS_ONLY", "").split(",") if x.strip())
    return os.path.abspath(out), only


def main(argv=None):
    global WORK
    out, only = parse_args(sys.argv[1:] if argv is None else argv)
    unknown = only - {s.__name__ for s in STEPS}
    if unknown:
        log("不認得的軟體：", ", ".join(sorted(unknown)))
        return 2
    os.makedirs(out, exist_ok=True)
    WORK = tempfile.mkdtemp(prefix="yeephub-shots-")
    got = []
    try:
        for step in STEPS:
            if only and step.__name__ not in only:
                continue
            log(f"\n===== {step.__name__} =====")
            t0 = time.time()
            try:
                if keep(step.__name__, step(), out):
                    got.append(step.__name__)
            except Exception as e:  # noqa: BLE001  一個拍不到不影響其他
                log(f"{step.__name__} 失敗：{type(e).__name__}: {e}")
            log(f"（{time.time() - t0:.0f} 秒）")
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    log("拍好：", ", ".join(got) or "（沒有）")
    return 0 if got else 1


if __name__ == "__main__":
    sys.exit(main())
