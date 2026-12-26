"""整個視窗沒有反應、或突然不見的時候，記下那時候停在哪裡（v0.87.0）。

為什麼：畫面停頓（stalls.py）要等畫面回來才記得到。真的整個停住、只能從工作管理員關掉的那種，什麼都沒有留下來，只能猜。
怎麼做：主視窗每 BEAT_S 秒跟 Python 內建的看門的（faulthandler）說一聲「還在」。超過 AFTER_S 秒沒說，看門的就把每個執行緒停在
        哪個檔、第幾行寫進 logs/hang.log；畫面回來時、或下次打開時併進 logs/error.log，體檢裡看得到、可以複製。
        突然不見（當掉）的那一刻也由它寫進同一個檔，下次打開時看得到。
記什麼：只有程式的檔名、行號、函式名；沒有資料、沒有畫面上的字，只存在這台電腦。
不算的：電腦睡著、被系統暫停（主程式停在「等你動」的地方，不是停在某個函式裡）、開著系統的對話框等你按、Windows 自己處理掉的小錯。
        正常結束就把檔案刪掉。
"""
from __future__ import annotations

import faulthandler
import os
import time

AFTER_S, BEAT_S = 30, 5
STUCK = "Timeout ("            # 看門的寫的第一行
CRASH = ("Fatal Python error", "access violation", "stack overflow", "Segmentation fault", "Aborted")
WAITING = ("messagebox.py", "commondialog.py", "filedialog.py")          # 系統的對話框開著：是在等使用者，不是停住


def really(text):
    """看門的寫的是不是真的停住：主視窗那個執行緒最裡面那一行就是 mainloop＝它在等使用者動（電腦睡著、被暫停），不算；停在對話框也不算。"""
    if STUCK not in text or any(w in text for w in WAITING):
        return False
    for block in text.split("\n\n"):
        lines = [ln for ln in block.splitlines() if ln.lstrip().startswith("File ")]
        if any(ln.endswith(" in mainloop") for ln in lines):
            return not lines[0].endswith(" in mainloop")
    return True                                          # 還沒開始等使用者動（打開的時候就停住）


class Watch:
    def __init__(self, root, folder, note, after=AFTER_S, beat=BEAT_S):
        self.root, self.note, self.after, self.beat = root, note, after, beat
        self.path = os.path.join(folder, "hang.log")
        self.f = self.job = None
        self.last = time.monotonic()

    def _take(self):
        """看門的寫了什麼（沒有 → ""）。"""
        try:
            with open(self.path, encoding="utf-8", errors="replace") as f:
                return f.read().strip()
        except OSError:
            return ""

    def _open(self):
        if self.f is not None:
            self.f.close()
        self.f = open(self.path, "w", encoding="utf-8")
        faulthandler.enable(file=self.f)                 # 當掉的那一刻也寫在這裡

    def start(self):
        """先看上次有沒有停住就沒回來過，再開始看著。寫不了檔就算了。"""
        left = self._take()
        if any(w in left for w in CRASH):
            self.note(f"Yeep Hub 上次突然不見（當掉了），那時候在：\n{left}")
        elif really(left):
            self.note(f"Yeep Hub 上次整個沒有反應（超過 {self.after:g} 秒），停在：\n{left}")
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self._open()
        except OSError:
            self.f = None
            return self
        self._tick()
        return self

    def _tick(self):
        self.job = None
        if self.f is None:
            return
        try:
            faulthandler.cancel_dump_traceback_later()
            if os.fstat(self.f.fileno()).st_size:
                text = self._take()
                if really(text):
                    self.note(f"Yeep Hub 有 {time.monotonic() - self.last:.0f} 秒整個沒有反應，後來又好了。那時候停在：\n{text}")
                self._open()
            self.last = time.monotonic()
            faulthandler.dump_traceback_later(self.after, file=self.f)
        except (OSError, ValueError, RuntimeError):
            pass
        self.job = self.root.after(int(self.beat * 1000), self._tick)

    def stop(self):
        """正常結束：不看了，檔案刪掉（留著的話下次會以為是停住）。"""
        faulthandler.cancel_dump_traceback_later()
        if self.f is not None:
            faulthandler.disable()
        if self.job is not None:
            try:
                self.root.after_cancel(self.job)
            except Exception:  # noqa: BLE001 — 視窗已經關了
                pass
            self.job = None
        if self.f is not None:
            self.f.close()
            self.f = None
            try:
                os.remove(self.path)
            except OSError:
                pass
