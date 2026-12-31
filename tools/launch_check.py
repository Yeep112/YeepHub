"""給別人用之前要確認的 20 件事（v0.95.0，使用者 2026-12-31「我希望以後任何的軟體確認這些」）。

    python tools/launch_check.py D:\\NewTool            看清單填了沒、查得到的自己查（什麼都不改；有問題 → 結束碼 1）
    python tools/launch_check.py D:\\NewTool --new      還沒有清單：放一份空的（docs/上線檢查.md，20 項都是「還沒」）
    python tools/launch_check.py D:\\NewTool --first    第一次給別人之前：還有一項「還沒」就不行

清單照實寫：「有」（在哪裡）、「不適用」（為什麼）、「還沒」（缺什麼）。沒查過的寫「還沒」，不要寫「有」。
程式查得到的只有一部分（追蹤碼、從別的網站載入的東西、圖片沒有替代文字、字型沒有授權檔）；其他要人（或 Claude）真的去看。
這是一般的確認清單，不是法律意見。只讀檔案，不連網、不跑那個軟體的任何東西。
"""
import argparse
import os
import re
import sys

ITEMS = ("隱私權政策", "服務條款", "退款政策", "Cookie 政策", "Cookie 同意視窗", "表單同意勾選", "不收多餘資料", "檢查第三方 SDK", "移除誘導設計", "移除隱藏費用",
         "移除假評論", "移除沒根據的說法", "圖片替代文字", "文字背景對比", "只用鍵盤也能操作", "寫上是誰做的", "兒童資料要同意", "取消訂閱連結", "字型圖片授權", "可以刪除資料")
STATES = ("有", "不適用", "還沒")
WHERE = os.path.join("docs", "上線檢查.md")
SKIP = {".git", "node_modules", "vendor", "tests", "test", "__pycache__", ".venv", "dist", "build", "downloads"}
FONTS = (".ttf", ".otf", ".woff", ".woff2", ".ttc")
TRACK = re.compile(r"googletagmanager|google-analytics\.com|\bgtag\(|connect\.facebook\.net|\bfbq\(|mixpanel|hotjar|clarity\.ms|browser\.sentry|segment\.com/analytics")
COOKIE = re.compile(r"document\.cookie\s*=")
OUTSIDE = re.compile(r"<script[^>]+src=[\"'](https?:)?//|<link[^>]+rel=[\"']stylesheet[\"'][^>]+href=[\"'](https?:)?//|@import\s+(url\()?[\"']?(https?:)?//|url\([\"']?(https?:)?//[^)]*\.(woff2?|ttf|otf)", re.I)
IMG = re.compile(r"<img\s[^>]*src[^>]*>", re.I)
ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*$", re.M)

HEAD = """# 給別人用之前的 20 件事

規則在 `CLAUDE.md`「給別人用之前，確認這 20 件事」。照實寫：**有**（在哪裡）、**不適用**（為什麼）、**還沒**（缺什麼）。沒查過的寫「還沒」。
這是一般的確認清單，不是法律意見。檢查：`python <YeepHub>/tools/launch_check.py <這個資料夾>`。

上次全部看過：{day}

| # | 項目 | 狀態 | 說明 |
|---|---|---|---|
"""


def _read(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def rows(text):
    """→ {第幾項: (名稱, 狀態, 說明)}"""
    return {int(n): (name, state, why) for n, name, state, why in ROW.findall(text.replace("\r\n", "\n"))}


def check_list(text, first=False):
    """清單本身有沒有填好 → 問題（一行一個）。"""
    got, out = rows(text), []
    for n, name in enumerate(ITEMS, 1):
        if n not in got:
            out.append(f"第 {n} 項「{name}」不見了")
            continue
        have, state, why = got[n]
        if have != name:
            out.append(f"第 {n} 項應該是「{name}」，寫成「{have}」")
        if state not in STATES:
            out.append(f"第 {n} 項「{name}」的狀態只能寫：{'、'.join(STATES)}")
        elif not why:
            out.append(f"第 {n} 項「{name}」沒有寫{'在哪裡' if state == '有' else '為什麼' if state == '不適用' else '缺什麼'}")
        elif first and state == "還沒":
            out.append(f"第 {n} 項「{name}」還沒好：{why}")
    return out


def _files(folder):
    for here, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for n in sorted(names):
            yield os.path.join(here, n)


def look(folder):
    """程式看得出來的 → [(第幾項, 說明)]。"""
    out = []
    for path in _files(folder):
        rel, low = os.path.relpath(path, folder).replace(os.sep, "/"), path.lower()
        if low.endswith(FONTS):
            near = [n.lower() for n in os.listdir(os.path.dirname(path))]
            if not any(k in n for n in near for k in ("ofl", "license", "licence", "授權")):
                out.append((19, f"{rel}：旁邊沒有這個字型的授權檔"))
        elif low.endswith((".html", ".htm", ".js", ".css")):
            text = _read(path)
            if TRACK.search(text):
                out.append((8, f"{rel}：有追蹤、統計的程式碼"))
            if COOKIE.search(text):
                out.append((4, f"{rel}：會寫 cookie"))
            if OUTSIDE.search(text):
                out.append((8, f"{rel}：打開時從別的網站載入程式、樣式或字型（那個網站會知道誰來過）"))
            for tag in IMG.findall(text):
                if not re.search(r"\balt\s*=", tag, re.I):
                    out.append((13, f"{rel}：圖片沒有 alt：{tag[:60]}"))
    return out


def check(folder, first=False):
    """→ 問題（空的＝都好）。"""
    path = os.path.join(folder, WHERE)
    if not os.path.isfile(path):
        return [f"沒有 {WHERE.replace(os.sep, '/')}：python tools/launch_check.py <資料夾> --new 放一份，一項一項真的看過再填"]
    text = _read(path)
    got = rows(text)
    found = [f"第 {n} 項清單寫「{got[n][1]}」，但是 {why}" for n, why in look(folder) if n in got and got[n][1] != "還沒"]
    return check_list(text, first) + found


def new(folder, day="（還沒）"):
    path = os.path.join(folder, WHERE)
    if os.path.exists(path):
        raise FileExistsError(f"已經有 {WHERE.replace(os.sep, '/')}，沒有動它")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(HEAD.format(day=day) + "".join(f"| {n} | {name} | 還沒 | 還沒看 |\n" for n, name in enumerate(ITEMS, 1)))
    return path


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(description="給別人用之前的 20 件事")
    ap.add_argument("folder")
    ap.add_argument("--new", action="store_true", help="放一份空的清單")
    ap.add_argument("--first", action="store_true", help="第一次給別人之前：一項「還沒」都不能有")
    a = ap.parse_args(argv)
    if a.new:
        try:
            out("✓ 放好了：" + new(a.folder))
        except FileExistsError as e:
            out(f"✗ {e}")
            return 1
        return 0
    bad = check(a.folder, a.first)
    for b in bad:
        out("✗ " + b)
    path = os.path.join(a.folder, WHERE)
    if os.path.isfile(path):
        todo = [f"{n}. {name}：{why}" for n, (name, state, why) in sorted(rows(_read(path)).items()) if state == "還沒"]
        if todo and not a.first:
            out(f"還沒好的 {len(todo)} 項（不擋平常的更新）：")
            for x in todo:
                out("  " + x)
    if not bad:
        out("✓ 20 項都填了" + ("，可以給別人了" if a.first else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
