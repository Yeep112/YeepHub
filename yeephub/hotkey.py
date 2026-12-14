"""全域快捷鍵（只有 Windows，只在 Yeep Hub 開著的時候）：在任何地方按 Ctrl+Alt+Y → 把 Yeep Hub 叫到前面、打開指令面板。

做法：另開一個執行緒，用 Windows 的 RegisterHotKey 註冊（不給視窗，熱鍵訊息送到這個執行緒），
GetMessage 等到 WM_HOTKEY 就呼叫 callback（callback 只能把事情丟進畫面的佇列，不能直接碰 Tk）。
關 Yeep Hub 時 stop()：送 WM_QUIT 給執行緒，它會 UnregisterHotKey 再結束。
只在 Yeep Hub 開著時有（v0.10.0 起 Yeep Hub 可以一直在背景開著，熱鍵也就一直在）；真的結束 Yeep Hub，熱鍵就沒了。
別的程式已經用了這組鍵：註冊失敗，ok 是 False，畫面上說明（不會搶）。
"""
from __future__ import annotations

import sys
import threading

MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
KEY_TEXT = "Ctrl+Alt+Y"
VK = ord("Y")
HOTKEY_ID = 0xB0B


class GlobalHotkey:
    def __init__(self, callback, mods=MOD_CONTROL | MOD_ALT, vk=VK):
        self.callback, self.mods, self.vk = callback, mods, vk
        self.ok = None              # None：還沒試；True：註冊好了；False：沒有（不是 Windows，或被別的程式用了）
        self.error = ""
        self._tid = None
        self._thread = None
        self._ready = threading.Event()

    @staticmethod
    def supported():
        return sys.platform.startswith("win")

    def start(self, timeout=3.0):
        if not self.supported():
            self.ok, self.error = False, "只有 Windows 有全域快捷鍵"
            return False
        self._thread = threading.Thread(target=self._run, name="yeephub-hotkey", daemon=True)
        self._thread.start()
        self._ready.wait(timeout)
        return bool(self.ok)

    def _run(self):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._tid = kernel32.GetCurrentThreadId()
        ok = bool(user32.RegisterHotKey(None, HOTKEY_ID, self.mods | MOD_NOREPEAT, self.vk))
        if not ok:
            ok = bool(user32.RegisterHotKey(None, HOTKEY_ID, self.mods, self.vk))     # 舊版 Windows 不認得 NOREPEAT
        self.ok = ok
        if not ok:
            self.error = f"{KEY_TEXT} 已經被別的程式用了"
            self._ready.set()
            return
        self._ready.set()
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    try:
                        self.callback()
                    except Exception:  # noqa: BLE001  （callback 出錯不能讓熱鍵執行緒停掉）
                        pass
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)

    def stop(self, timeout=2.0):
        if self._thread is None:
            return
        if self._tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        self._thread.join(timeout)
        self._thread = None
