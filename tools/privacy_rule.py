"""把「會涉及使用者隱私的改動」這一節放進一個軟體的 CLAUDE.md／AGENTS.md（v0.54.0，使用者 2026-12-24）。

    python tools/privacy_rule.py D:\\NewTool            看有沒有（什麼都不改；沒有或不一樣 → 結束碼 1）
    python tools/privacy_rule.py D:\\NewTool --write    放進去，已經有的換成最新的；那個軟體自己多寫的留著
    python tools/privacy_rule.py --github             每個公開 repo 的是不是最新的（雲端測試跑這個；v0.55.0）
    python tools/privacy_rule.py --private            旁邊資料夾裡的私人 repo（tallomi-dev、yeep-core；tools/prepush.py 會跑）

--github、--private 只提醒、結束碼一定是 0：別的軟體漏了規則，不該擋住 Yeep Hub 發佈。Claude 看到提醒就去那個 repo 補。
只改規則不單獨出一版（使用者 2026-12-27）：放在那個 repo 的 claude/rules 分支，跟著下一個有功能的版本收；--github 也看那個分支，放好了就不提醒。
隱私、更新的保護這幾種照舊馬上出一版，那一版 worklog 的標題要寫「（只改規則）」，Yeep Hub 的卡片才會寫「沒有功能改變，可以晚點收」。

那個軟體自己多寫的行（v0.58.0）：不算「不是最新的」，--write 也不會蓋掉，只提醒「共用的規則沒有這幾行」——
常常是使用者在那個對話說的（2026-12-24 Daybook 的「規則和詢問不算保障」），看要不要放進共用的。
內容只有一份：Yeep Hub 自己的 CLAUDE.md 那一節。要改先改那裡，再對每個軟體跑一次。
AGENTS.md 是整份規則的（有「固定規則」那一節）放一樣的一節，只有重點的加一行。不 commit、不 push。

v0.90.1（使用者 2026-12-27）：「測試：通過的不重跑，被打斷只補跑剩下的」也是每個軟體都一樣的一節（MORE），一起放、一起檢查。以後再有共用的一節，加進 MORE 就好。
"""
import argparse
import difflib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
PRIVATE = (("tallomi-dev", "Tallomi"), ("yeep-core", "yeep-core"))       # 私人 repo：雲端讀不到
KEEP = "先看是不是使用者在那個對話說的：每個軟體都該有的話，加進 Yeep Hub 的 CLAUDE.md 那一節，再放到每個 repo；不要刪掉"
RULES = "claude/rules"           # 只改規則放的分支，等下一個有功能的版本一起收
FIX = "到那個 repo 的 claude/rules 分支跑 python <YeepHub>/tools/privacy_rule.py <資料夾> --write，跟著它的下一版收（隱私的馬上出一版）"
TITLE = "## 會涉及使用者隱私的改動"
SHORT = "- **會涉及使用者隱私的改動**：先在對話寫「這樣做會涉及我的隱私」，再三確認（至少兩次）；沒有明確同意就略過不做；修改時用自己編的測試檔測、用完刪掉（詳見 CLAUDE.md 那一節）。"
MORE = ("## 測試：通過的不重跑", "## 測試跑起來以後，新加的功能併進下一版", "## 只改規則，不單獨出一版", "## 給別人用之前，確認這 20 件事")         # 其他每個軟體都一樣的節（標題的開頭）；原稿也在 Yeep Hub 的 CLAUDE.md


def _section_re(title):
    return re.compile(r"^" + re.escape(title) + r".*?(?=^## |\Z)", re.S | re.M)


SECTION = _section_re(TITLE)


def _read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return f.read()


def block(root=ROOT, title=TITLE):
    return _section_re(title).search(_read(os.path.join(root, "CLAUDE.md")).replace("\r\n", "\n")).group(0).strip() + "\n"


def more_blocks(root=ROOT):
    """→ [(標題的開頭, 內容)]：隱私以外、每個軟體都一樣的節。"""
    return [(t, block(root, t)) for t in MORE]


ALIKE = 0.6          # 這麼像＝同一條的舊寫法（換成最新的）；比這個不像＝那個軟體自己多寫的（留著）


def _diff(old, rule):
    """→ ([(多寫的行, 前面是哪一條規則)], [舊寫法])。old、rule 都是一行一行。空白行不算。"""
    missing = [x for x in rule if x.strip() and x not in old]
    extra, stale, after = [], [], rule[0]
    for x in old:
        if not x.strip():
            continue
        if x in rule:
            after = x
            continue
        near = max(missing, key=lambda y: difflib.SequenceMatcher(None, x, y, autojunk=False).ratio(), default=None)
        if near is not None and difflib.SequenceMatcher(None, x, near, autojunk=False).ratio() >= ALIKE:
            missing.remove(near)
            stale.append(x)
            after = near
        else:
            extra.append((x, after))
    return extra, stale


def _section(text):
    got = SECTION.search(text.replace("\r\n", "\n"))
    return got.group(0).strip().split("\n") if got else None


def merge(old, rule):
    """最新的規則＋那個軟體自己多寫的行（留在原本那一條後面）。"""
    out = rule.strip().split("\n")
    last = {}
    for line, after in _diff(old, out)[0]:
        at = last.get(after, out.index(after)) + 1
        out.insert(at, line)
        last = {k: (v + 1 if v >= at else v) for k, v in last.items()}
        last[after] = at
    return "\n".join(out) + "\n"


def extras(read, rule):
    """這個軟體多寫的行（CLAUDE.md 和整份規則的 AGENTS.md 一樣的只算一次）。"""
    out = []
    for name in ("CLAUDE.md", "AGENTS.md"):
        old = _section(read(name) or "")
        for line, _after in _diff(old, rule.strip().split("\n"))[0] if old else ():
            if line not in out:
                out.append(line)
    return out


def _short(line, n=34):
    line = line.strip().lstrip("- ").replace("**", "")
    return line if len(line) <= n else line[:n] + "…"


def extra_text(lines):
    return f"多寫了 {len(lines)} 行，共用的規則沒有：「{_short(lines[0])}」" + ("等" if len(lines) > 1 else "") if lines else ""


def put(text, rule, full=True, section=SECTION):
    """→ 放好的全文（已經是最新的就原樣）。放在「好幾個對話」那一節前面，沒有那一節就放最後。"""
    crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")
    if not full:
        lines = [x for x in text.rstrip("\n").split("\n") if not x.startswith("- **會涉及使用者隱私的改動**")]
        old = text.rstrip("\n").split("\n")
        new = text if SHORT in old else "\n".join(lines + ([""] if not lines[-1].startswith(("- ", "  ")) else []) + [SHORT]) + "\n"
    elif section.search(text):
        got = section.search(text)
        rule = merge(got.group(0).strip().split("\n"), rule)
        new = text[:got.start()] + rule + ("\n" + text[got.end():] if got.end() < len(text) else "")
    else:
        at = re.search(r"^## 好幾個對話", text, re.M)
        new = text[:at.start()] + rule + "\n" + text[at.start():] if at else text.rstrip("\n") + "\n\n" + rule
    return new.replace("\n", "\r\n") if crlf else new


def plan(folder, root=ROOT):
    """→ {檔名: 新內容}：要改的才有。沒有 CLAUDE.md 時給一份只有這一節的。"""
    def read(name):
        path = os.path.join(folder, name)
        return _read(path) if os.path.isfile(path) else None
    return changes(read, block(root), more_blocks(root))


def changes(read, rule, more=()):
    """read(檔名) → 內容或 None（沒有這個檔）。資料夾、GitHub、git 分支都用同一套比法。more：more_blocks()，只放整份規則的檔。"""
    out = {}
    for name in ("CLAUDE.md", "AGENTS.md"):
        text = read(name)
        if text is None:
            if name == "CLAUDE.md":
                out[name] = "\n".join(["# 給 Claude 的專案說明\n", rule] + [sec for _t, sec in more])
            continue
        full = name == "CLAUDE.md" or bool(re.search(r"^## .*固定規則", text, re.M))
        new = put(text, rule, full)
        for title, sec in more if full else ():
            new = put(new, sec, section=_section_re(title))
        if new != text:
            out[name] = new
    return out


def _problem(read, rule, more=()):
    """→ 要提醒的一句；都是最新的 → ""。"""
    text = read("CLAUDE.md")
    if text is None or not SECTION.search(text.replace("\r\n", "\n")):
        return "沒有隱私規則（CLAUDE.md）"
    bad = changes(read, rule)
    if bad:
        return "隱私規則不是最新的，或被改過：" + "、".join(bad)
    late = [t.lstrip("# ") for t, sec in more if changes(read, rule, [(t, sec)])]
    return "少了共用的規則，或不是最新的：" + "、".join(f"「{t}」" for t in late) if late else ""


def _look(name, where, read, rule, out, others=(), waiting=None):
    """看一個 repo → 要提醒的 [(名字, 說明, 怎麼做)]。waiting：讀 claude/rules 分支的 read（有那個分支才給）；最新的在那裡等下一版，就不用提醒。"""
    why = _problem(read, rule, others)
    if why and waiting and not _problem(waiting, rule, others):
        read, where, why = waiting, f"{RULES}，等下一版一起收", ""
    more = extra_text(extras(read, rule))
    out(f"{'⚠' if why else '✓'} {name}（{where}）：{why or '隱私規則是最新的'}" + (f"；{more}" if more else ""))
    return ([(name, why, FIX)] if why else []) + ([(name, more, KEEP)] if more else [])


def check_github(apps, net, rule, out=print, more=()):
    """每個公開 repo：有待收的看 pending，沒有就看 main。→ 要提醒的 [(名字, 說明, 怎麼做)]；讀不到的只說讀不到。"""
    from yeephub.net import NetError
    found, private, read_ok = [], {name for _d, name in PRIVATE}, 0
    for app in apps:
        if not app.get("repo") or app["name"] in private:
            continue
        try:
            refs = net.refs(app["repo"])
            branch = "pending" if refs.get("pending") else "main"

            def reader(sha, repo=app["repo"]):
                def read(name):
                    try:
                        return net.raw(repo, sha, name).decode("utf-8-sig", "replace")
                    except NetError as e:
                        if e.status == 404:
                            return None
                        raise
                return read
            lines = []
            got = _look(app["name"], branch, reader(refs.get(branch)), rule, lines.append, more, reader(refs[RULES]) if refs.get(RULES) else None)
        except NetError as e:
            out(f"… {app['name']}：讀不到 GitHub（{e}），這次不比")
            continue
        read_ok += 1
        out(lines[0])
        found += got
    if not read_ok:                        # 一個都沒讀到＝等於沒檢查，不能看起來像通過
        found.append(("GitHub", "一個 repo 都讀不到，這次等於沒有檢查", ""))
    return found


def _git(folder, *args):
    r = subprocess.run(["git", "-C", folder] + list(args), capture_output=True, timeout=60)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def check_private(parent, rule, out=print, fetch=True, more=()):
    """旁邊的私人 repo：看 GitHub 上最新的那個分支（不是這裡可能還沒推的檔案）。資料夾不在 → 只說沒查。"""
    found = []
    for folder, name in PRIVATE:
        path = os.path.join(parent, folder)
        if not os.path.isdir(path):
            out(f"… {name}：旁邊沒有 {folder} 資料夾，這次沒查（私人 repo，雲端也讀不到）")
            continue
        if fetch:
            _git(path, "fetch", "-q", "origin")
        ref = next((r for r in ("origin/pending", "origin/main") if _git(path, "rev-parse", "-q", "--verify", r)), None)
        if ref:
            found += _look(name, ref, lambda n, r=ref, p=path: _git(p, "show", f"{r}:{n}"), rule, out, more)
        else:
            out(f"⚠ {name}：看不到 GitHub 的分支")
            found.append((name, "看不到 GitHub 的分支", ""))
    return found


def remind(found, out=print):
    for name, why, fix in found:
        text = f"{name}：{why}" + (f"。{fix}" if fix else "")
        out(f"::warning title=共用規則::{text}" if os.environ.get("GITHUB_ACTIONS") else f"⚠ 提醒：{text}")


def main(argv=None, root=ROOT, out=print, net=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["--github"]:
        from yeephub import config
        from yeephub.net import Net
        remind(check_github(config.load()["apps"], net or Net(), block(root), out, more_blocks(root)), out)
        return 0
    if argv == ["--private"]:
        remind(check_private(os.path.dirname(root), block(root), out, more=more_blocks(root)), out)
        return 0
    ap = argparse.ArgumentParser(description="把共用的規則（隱私、測試）放進一個軟體的 CLAUDE.md／AGENTS.md")
    ap.add_argument("folder")
    ap.add_argument("--write", action="store_true", help="真的寫（不加就只看）")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.folder):
        out(f"✗ 找不到資料夾：{a.folder}")
        return 2
    files = plan(a.folder, root)

    def read(name):
        path = os.path.join(a.folder, name)
        return _read(path) if os.path.isfile(path) else None
    rule = block(root)
    more = extras(read, rule)
    if more:                    # 不蓋掉，但要說：可能是使用者說的、每個軟體都該有
        out("⚠ " + extra_text(more) + "。會留著。" + KEEP)
    if not files:
        out("✓ 共用的規則（隱私、測試）已經有了，是最新的")
        return 0
    for name in files:
        for line in _diff(_section(read(name) or "") or [], rule.strip().split("\n"))[1]:
            out(f"  {name} 會換成最新寫法的：{_short(line, 60)}")
    if not a.write:
        out("✗ 沒有共用的規則，或不是最新的：" + "、".join(files) + "（加 --write 放進去）")
        return 1
    for name, text in files.items():
        with open(os.path.join(a.folder, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)
    out("✓ 放好了：" + "、".join(files))
    out(f"  只改規則：推到 {RULES} 分支，不要單獨出一版（隱私、更新的保護這幾種照舊馬上出，worklog 的標題寫「（只改規則）」）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
