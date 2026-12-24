"""把「會涉及使用者隱私的改動」這一節放進一個軟體的 CLAUDE.md／AGENTS.md（v0.54.0，使用者 2026-12-24）。

    python tools/privacy_rule.py D:\\NewTool            看有沒有（什麼都不改；沒有或不一樣 → 結束碼 1）
    python tools/privacy_rule.py D:\\NewTool --write    放進去，已經有的換成最新的

內容只有一份：Yeep Hub 自己的 CLAUDE.md 那一節。要改先改那裡，再對每個軟體跑一次。
AGENTS.md 是整份規則的（有「固定規則」那一節）放一樣的一節，只有重點的加一行。不 commit、不 push。
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TITLE = "## 會涉及使用者隱私的改動"
SHORT = "- **會涉及使用者隱私的改動**：先在對話寫「這樣做會涉及我的隱私」，再三確認（至少兩次）；沒有明確同意就略過不做；修改時用自己編的測試檔測、用完刪掉（詳見 CLAUDE.md 那一節）。"
SECTION = re.compile(r"^" + re.escape(TITLE) + r".*?(?=^## |\Z)", re.S | re.M)


def _read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return f.read()


def block(root=ROOT):
    return SECTION.search(_read(os.path.join(root, "CLAUDE.md")).replace("\r\n", "\n")).group(0).strip() + "\n"


def put(text, rule, full=True):
    """→ 放好的全文（已經是最新的就原樣）。放在「好幾個對話」那一節前面，沒有那一節就放最後。"""
    crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")
    if not full:
        lines = [x for x in text.rstrip("\n").split("\n") if not x.startswith("- **會涉及使用者隱私的改動**")]
        old = text.rstrip("\n").split("\n")
        new = text if SHORT in old else "\n".join(lines + ([""] if not lines[-1].startswith(("- ", "  ")) else []) + [SHORT]) + "\n"
    elif SECTION.search(text):
        got = SECTION.search(text)
        new = text[:got.start()] + rule + ("\n" + text[got.end():] if got.end() < len(text) else "")
    else:
        at = re.search(r"^## 好幾個對話", text, re.M)
        new = text[:at.start()] + rule + "\n" + text[at.start():] if at else text.rstrip("\n") + "\n\n" + rule
    return new.replace("\n", "\r\n") if crlf else new


def plan(folder, root=ROOT):
    """→ {檔名: 新內容}：要改的才有。沒有 CLAUDE.md 時給一份只有這一節的。"""
    rule, out = block(root), {}
    for name in ("CLAUDE.md", "AGENTS.md"):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            if name == "CLAUDE.md":
                out[name] = "# 給 Claude 的專案說明\n\n" + rule
            continue
        text = _read(path)
        full = name == "CLAUDE.md" or bool(re.search(r"^## .*固定規則", text, re.M))
        new = put(text, rule, full)
        if new != text:
            out[name] = new
    return out


def main(argv=None, root=ROOT, out=print):
    ap = argparse.ArgumentParser(description="把隱私規則放進一個軟體的 CLAUDE.md／AGENTS.md")
    ap.add_argument("folder")
    ap.add_argument("--write", action="store_true", help="真的寫（不加就只看）")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.folder):
        out(f"✗ 找不到資料夾：{a.folder}")
        return 2
    files = plan(a.folder, root)
    if not files:
        out("✓ 隱私規則已經有了，是最新的")
        return 0
    if not a.write:
        out("✗ 沒有隱私規則，或不是最新的：" + "、".join(files) + "（加 --write 放進去）")
        return 1
    for name, text in files.items():
        with open(os.path.join(a.folder, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)
    out("✓ 放好了：" + "、".join(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
