"""做 Yeep Hub 的 Windows 免安裝版：下載一個檔、解壓縮、雙擊就開，不用先裝 Python；
裡面的 Python 帶著分析要用的套件，所以從 Yeep Hub 安裝的 LowTempAnalysis、Magic Tool、Daybook 也能直接打開（yeephub/bundled.py）。

  python tools/make_portable.py [--out dist]                        做 dist/YeepHub-Windows.zip
  python tools/make_portable.py --check dist/YeepHub-Windows.zip    （Windows）解開來，當作電腦沒有 Python，真的打開那些軟體

python.org 官方的 Python（比對 SHA-256，雲端另外驗數位簽章；只拿掉 DROP 那幾個沒簽章、用不到的檔），套件用 portable-packages.txt 固定的版本和指紋。
不打包成自己的 .exe：官方 python.exe 有簽章，自己做的沒有，反而容易被 Windows 擋。
只有做安裝檔的時候（雲端）會下載；使用者那邊不會跑這支。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON = "3.12.10"
SHA256 = "8649692de846c56a7189d6dae5c322ab20deb1b5908b6f39426b62a36f39415d"       # python.org 的 windows-3.12.10.json
URL = f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-amd64.zip"
PACKAGES = ROOT / "tools" / "portable-packages.txt"
NAME = "YeepHub-Windows.zip"
KEEP = ("yeephub", "docs", "assets", "YeepHub.pyw", "release.json", "yeep.json", "README.md", "LICENSE", "安裝捷徑.bat", "tools/shortcut.py", "tools/set_app_id.ps1")
SKIP = ("docs/worklog.md", "docs/rules.md", "docs/rules-archive.md", "docs/交接.md")
DROP = re.compile(r"(^|/)(tix\d+\.dll|[^/]*nmakehlp\.exe)$|(^|/)tix[\d.]+/", re.I)      # 官方 zip 裡沒有簽章、也用不到的（Tix、編譯用的小工具）
FIRST = """Yeep Hub v{version}（Windows 免安裝版）

1. 把整個 YeepHub 資料夾放到你想放的地方（例如 D:\\YeepHub）。不要直接在壓縮檔裡面打開。
2. 雙擊 YeepHub.bat。Windows 第一次可能會問要不要執行：按「其他資訊」→「仍要執行」。
3. 在 Yeep Hub 裡找到要用的軟體，按「安裝」，裝好按「開啟」。不用另外裝 Python 或套件。
4. 想要桌面圖示：雙擊「安裝捷徑.bat」。

裡面的 python 資料夾是 python.org 官方的 Python {python} 加上常用的科學套件，只給 Yeep Hub 打開的軟體用，
不會動到你電腦上別的 Python 或 Anaconda。用 Yeep Hub 裝的軟體在用它，所以這個資料夾請留著。
"""


def set_id(text=None) -> str:
    """這一組 Python 和套件的指紋（yeephub/bundled.py 的 SET 要一樣）。"""
    text = PACKAGES.read_text(encoding="utf-8") if text is None else text
    rows = [x.strip() for x in text.splitlines() if x.strip() and not x.startswith("#")]
    return hashlib.sha256("\n".join([PYTHON] + rows).encode("utf-8")).hexdigest()[:12]


def version(root=ROOT) -> str:
    return json.loads((Path(root) / "release.json").read_text(encoding="utf-8"))["version"]


def program_files(root=ROOT) -> list:
    root, out = Path(root), []
    for name in KEEP:
        p = root / name
        for f in sorted(p.rglob("*")) if p.is_dir() else [p]:
            rel = f.relative_to(root).as_posix()
            if f.is_file() and "__pycache__" not in rel and rel not in SKIP:
                out.append(rel)
    return out


def package_names(path=PACKAGES) -> list:
    return [line.split("==")[0] for line in Path(path).read_text(encoding="utf-8").splitlines() if "==" in line]


def fetch(url=URL, sha256=SHA256) -> bytes:
    with urllib.request.urlopen(url, timeout=300) as r:
        return checked(r.read(), sha256)


def checked(data: bytes, sha256=SHA256) -> bytes:
    got = hashlib.sha256(data).hexdigest()
    if got != sha256:
        raise ValueError(f"下載的 Python 和預期的不一樣，不能用（SHA-256 {got}）")
    return data


def install_packages(target):
    """套件下載成 Windows 用的，放進 target。指紋不對 pip 會停下來。"""
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-compile", "--no-deps", "--require-hashes", "--only-binary=:all:",
                    "--platform", "win_amd64", "--python-version", "3.12", "--implementation", "cp", "--target", str(target), "-r", str(PACKAGES)], check=True)


def wanted(rel) -> bool:
    """套件自己的測試檔不放（省一半的檔案數）。"""
    return "__pycache__" not in rel and not re.search(r"^(numpy|scipy|pandas|matplotlib|openpyxl)/(.*/)?tests/", rel) and not rel.startswith("bin/")


def build(python_zip: bytes, packages, out, root=ROOT) -> Path:
    """python_zip：官方 zip 的內容；packages：裝好套件的資料夾。"""
    out, root, packages = Path(out), Path(root), Path(packages)
    out.mkdir(parents=True, exist_ok=True)
    made, tmp, base = out / NAME, out / (NAME + ".tmp"), out / "python.tmp"
    base.write_bytes(python_zip)
    try:
        with zipfile.ZipFile(base) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for info in src.infolist():
                rel = info.filename.replace("\\", "/")
                if not info.is_dir() and not DROP.search(rel):
                    z.writestr("YeepHub/python/" + rel, src.read(info))
            for f in sorted(packages.rglob("*")):
                rel = f.relative_to(packages).as_posix()
                if f.is_file() and wanted(rel):
                    z.write(f, "YeepHub/python/Lib/site-packages/" + rel)
            z.writestr("YeepHub/python/yeephub-set.txt", set_id())
            for rel in program_files(root):
                z.write(root / rel, "YeepHub/" + rel)
            z.write(root / "開啟 Yeep Hub.bat", "YeepHub/YeepHub.bat")
            first = FIRST.format(version=version(root), python=PYTHON).replace("\n", "\r\n")
            z.writestr("YeepHub/請先看這裡.txt", b"\xef\xbb\xbf" + first.encode("utf-8"))
        os.replace(tmp, made)
    finally:
        for p in (base, tmp):
            if p.exists():
                p.unlink()
    return made


# ---------------------------------------------------------------------------
# 真的試（Windows）
# ---------------------------------------------------------------------------
APPS = {"LowTempAnalysis": ("lta_env.bat", ["-m", "lta", "selftest", "--no-gui"]), "MagicTool": ("magic_env.bat", ["-m", "magic", "selftest", "--no-gui"])}
TEST_MAX = 30 * 60              # LowTempAnalysis 的自我測試會越加越長：2026-12 是 14 分鐘，2027-01-01 超過 15 分鐘就被切掉（v0.96.0）
HUB = ("import tkinter, numpy, scipy.optimize, pandas, matplotlib, openpyxl, PIL.Image, gspread, google.oauth2.service_account; tkinter.Tk().destroy();"
       "import sys; sys.path.insert(0, '.');"
       "from yeephub import bundled, gui, config; assert bundled.use();"
       "print('OK', sys.version.split()[0], numpy.__version__, len(config.load()['apps']))")


def check(path, apps=APPS) -> int:
    tmp = Path(tempfile.mkdtemp(prefix="yeephub-portable-"))
    me = tmp / "使用 者"
    sysdir = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    keep = ("SystemRoot", "SystemDrive", "windir", "ComSpec", "PATHEXT", "TEMP", "TMP", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")
    env = {k: os.environ[k] for k in keep if k in os.environ}                     # 乾淨的電腦：沒有 conda、沒有 Python 的環境變數
    env.update(USERPROFILE=str(me), LOCALAPPDATA=str(me / "Local"), APPDATA=str(me / "Roaming"), ProgramData=str(tmp / "pd"), ProgramFiles=str(tmp / "pf"),
               PATH=sysdir, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", YEEP_NO_GH_TOKEN="1")
    try:
        for d in ("Local", "Roaming"):
            (me / d).mkdir(parents=True)
        with zipfile.ZipFile(path) as z:
            z.extractall(tmp / "我的 軟體")
        hub = tmp / "我的 軟體" / "YeepHub"
        py = hub / "python" / "python.exe"
        subprocess.run([str(py), "-c", HUB], cwd=str(hub), env=env, check=True, timeout=300)
        env["PATH"] = os.pathsep.join([str(hub / "python"), str(hub / "python" / "Scripts"), sysdir])        # 和 bundled.use 做的一樣
        bad = 0
        for name, (finder, test) in apps.items():
            with urllib.request.urlopen(f"https://codeload.github.com/Yeep112/{name}/zip/refs/heads/main", timeout=300) as r:
                (tmp / "app.zip").write_bytes(r.read())
            with zipfile.ZipFile(tmp / "app.zip") as z:
                z.extractall(tmp / name)
            folder = next((tmp / name).iterdir())
            probe = folder / "yeephub_probe.bat"
            probe.write_bytes(f'@echo off\r\nchcp 65001 >nul\r\ncall "%~dp0{finder}"\r\necho FOUND=%PYEXE%\r\n'.encode("ascii"))
            r = subprocess.run(["cmd", "/d", "/c", str(probe)], cwd=str(folder), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
            out = r.stdout.decode("utf-8", "replace")
            found = re.search(r"FOUND=(.*?)\s*$", out, re.M)
            ok = bool(found) and os.path.isfile(found.group(1)) and os.path.samefile(found.group(1), py)       # 暫存資料夾有長短兩種寫法（RUNNER~1），不能比文字
            print(("✓" if ok else "✗"), name, "找到的 Python：", found.group(1) if found else out[-400:], flush=True)
            bad += not ok
            t0 = time.time()
            try:
                code = subprocess.run([str(py)] + test, cwd=str(folder), env=env, stdin=subprocess.DEVNULL, timeout=TEST_MAX).returncode
            except subprocess.TimeoutExpired:
                code = -1
            took = time.time() - t0
            print(("✓" if code == 0 else "✗"), name, "用這份 Python 跑它自己的自我測試" + ("：太久，停掉了" if code == -1 else ""), f"（{took / 60:.0f} 分鐘，最多等 {TEST_MAX // 60} 分鐘）", flush=True)
            bad += code != 0
        return 1 if bad else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="做 Yeep Hub 的 Windows 免安裝版")
    p.add_argument("--out", default="dist")
    p.add_argument("--check")
    a = p.parse_args(argv)
    if a.check:
        return check(a.check)
    tmp = tempfile.mkdtemp(prefix="yeephub-packages-")
    try:
        install_packages(tmp)
        made = build(fetch(), tmp, a.out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"✓ {made}（{made.stat().st_size / 1048576:.0f} MB，Yeep Hub v{version()}，Python {PYTHON}，{len(package_names())} 個套件）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
