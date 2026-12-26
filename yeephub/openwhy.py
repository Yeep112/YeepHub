"""軟體一打開就關掉：看它最後印的字，用白話說為什麼（v0.86.0）。

以前右邊只寫「一打開就關掉了，看紀錄」，紀錄是一段英文的 Traceback，不會寫程式的人看不懂，只能截圖問人
（使用者 2026-12-23：Inspectr、Notebook Launcher 打不開）。這裡和收更新的 `receivelog.diagnose` 一樣：
用關鍵字分類，認不出來就老實說認不出來、把最後那一行錯誤留著。只讀這台電腦的紀錄檔，不連網、純文字計算。
"""
from __future__ import annotations

import re

from . import scrub

# (關鍵字, 為什麼（{0}＝關鍵字抓到的名字）, 可以怎麼做（ASK 換成 WHO 的那一句）)。照順序，前面的先算
ASK, WHO = "{ask}", {True: "把紀錄給 Claude 看", False: "把紀錄傳給作者"}
WINDOW = "按「用一般視窗開」，它會問要不要幫你裝。量測電腦先不要裝，會動到別的套件"        # LowTempAnalysis、Magic Tool 的 bat 會問 Y/N；在背景開沒有人能回答
REASONS = (
    (r"No usable Python was found", "這台電腦沒有可以用的 Python", WINDOW),
    (r"missing required packages", "Python 有了，但少了它要用的套件", WINDOW),
    (r"Python not found|'py(?:thon)?' is not recognized|'py(?:thon)?' 不是內部", "這台電腦沒有 Python", "到 python.org 裝一個（安裝時「tcl/tk」要勾著），再開一次"),
    (r"No module named ['\"]?_?tkinter", "這台電腦的 Python 沒有畫面用的元件（tkinter）", "重裝 Python 時勾「tcl/tk」；不確定就" + ASK),
    (r"No module named ['\"]?([\w.\-]+)", "少了它要用的套件 {0}", ASK + "，就知道要裝什麼。量測電腦先不要自己裝，會動到別的套件"),
    (r"DLL load failed|binary incompatib|multiarray failed", "有一個套件裝壞了，或跟別的套件版本不合", ASK + "，就知道是哪一個"),
    (r"cannot import name ['\"]?([\w.\-]+)", "套件的版本不合，裡面沒有它要用的 {0}", ASK + "，就知道要換哪一版"),
    (r"FileNotFoundError", "找不到它要用的檔案", "檔案搬過或改過名字的話放回去；不確定就" + ASK),
    (r"can't open file|找不到指定的(?:檔案|路徑)|cannot find the (?:file|path) specified|No Python at|Unable to create process", "啟動要用的檔案不見了",
     "資料夾搬過或改過名字的話，按「⋯」重新選資料夾；沒有的話再安裝一次"),
    (r"Address already in use|WinError 10048|only one usage of each socket", "它可能已經開著了", "看看工作列、右下角有沒有它；找不到就重新開機再開"),
    (r"WinError 32\b|being used by another process|另一個程序正在使用|database is locked", "它要用的檔案正被別的程式開著", "把那個檔案或另一個視窗關掉，再開一次"),
    (r"PermissionError|WinError 5\b|Permission denied|Access is denied|存取被拒", "沒有權限讀寫它的檔案", "看看是不是有檔案設成唯讀、或正被別的程式開著；關掉再開一次"),
    (r"No space left|WinError 112\b|磁碟空間不足|not enough space", "磁碟滿了", "清出一些空間再開一次"),
    (r"MemoryError|Unable to allocate|not enough memory", "記憶體不夠", "關掉一些程式再開一次"),
    (r"JSONDecodeError|TOMLDecodeError|configparser\.\w*Error", "有一個設定檔壞掉了，讀不懂", ASK + "，就知道是哪一個檔"),
    (r"SyntaxError|requires Python|unsupported operand type\(s\) for \|", "這台電腦的 Python 可能太舊，看不懂它的寫法", ASK + "，改成舊的 Python 也能跑"),
    (r"UnicodeDecodeError|UnicodeEncodeError", "有一個檔案的文字編碼它看不懂", ASK + "，修好會出新版"),
    (r"no display name|couldn't connect to display|Can't find a usable (?:init|tk)\.tcl", "它的視窗畫不出來", "再開一次；還是不行就重新開機"),
)
ERROR = re.compile(r"^\s*(?:[\w.]+\.)?(\w*(?:Error|Exception|Interrupt|Exit))\b:?\s*(.*)$")


def last_error(text):
    """紀錄裡最後那一行錯誤（ModuleNotFoundError: …）；沒有 → ""。"""
    return next((ln.strip() for ln in reversed((text or "").splitlines()) if ERROR.match(ln)), "")


def explain(text, owner=True):
    """軟體印出來的字 → {title: 為什麼, next: 可以怎麼做, act, error: 最後那行錯誤}。
    act（最該按哪一顆）："retry" 自己弄好再開一次、"window" 用一般視窗開、"copy" 要給人看。
    認不出來：title 是空的，error 有就留著。
    只看最後那個錯誤：前面印過、已經處理好的不算；沒有錯誤那一行的（例如「can't open file」）才看最後 15 行。"""
    text = text or ""
    err, ask = last_error(text), WHO[bool(owner)]
    where = err or "\n".join(text.splitlines()[-15:])
    for pat, title, nxt in REASONS:
        m = re.search(pat, where, re.IGNORECASE)
        if m:
            return {"title": title.format(*m.groups()), "next": nxt.format(ask=ask), "act": "window" if nxt == WINDOW else "copy" if ASK in nxt else "retry", "error": err}
    return {"title": "", "next": "再開一次試試；還是不行就" + ask, "act": "retry", "error": err}


def for_claude(name, version, info, text, keep=40):
    """貼給 Claude（或作者）的一段：哪個軟體、哪一版、怎麼開的、最後 keep 行。路徑、使用者名稱、信箱遮掉。"""
    lines = [ln.rstrip() for ln in (text or "").splitlines()]
    why = explain(text)["title"]
    head = f"{name}{f' v{version}' if version else ''} 一打開就關掉" + (f"：{why}" if why else "")
    return scrub.text("\n".join(x for x in (head, (info or "").strip(), f"它最後印的 {min(keep, len(lines))} 行：") if x) + "\n" + "\n".join(lines[-keep:]))
