"""右下角（系統匣）的 Yeep Hub 小圖示（v0.11.0，只有 Windows；使用者 2026-12-14）。

Yeep Hub 一直在背景開著時可以藏到這裡、不佔工作列：點一下打開，右鍵選單有「打開 Yeep Hub／收更新前檢查／一個一個收／結束」。
另外用它跳 Windows 通知（氣球）：背景開著時，另一邊（資料夾雙擊的收更新）收完會說一聲。

做法跟 hotkey.py 一樣：另開一個執行緒，用 Windows 內建的 API（ctypes，不用裝任何套件）建一個看不到的視窗收訊息，
Shell_NotifyIcon 放圖示；選單選了什麼只丟回畫面的佇列（callback 不能直接碰 Tk）。
Yeep Hub 結束時 stop()：拿掉圖示、關掉那個執行緒。檔案總管重開（TaskbarCreated）時自己把圖示加回去。
Mac、Linux 沒有這個（supported() 是 False），Yeep Hub 就縮到工作列／Dock。
"""
from __future__ import annotations

import queue
import sys
import threading

WM_APP = 0x8000
WM_TRAY = WM_APP + 1          # 圖示被點了
WM_NOTIFY_ME = WM_APP + 2     # 要跳通知（文字放在 _notes 佇列裡）
WM_SET_TIP = WM_APP + 3       # 滑鼠移到圖示上的字改了（v0.14.0：背景收更新的進度）
TIP_MAX = 127                 # szTip 最多 128 個字（含結尾）
WM_CLOSE, WM_DESTROY, WM_COMMAND, WM_QUIT = 0x0010, 0x0002, 0x0111, 0x0012
WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP, WM_CONTEXTMENU = 0x0202, 0x0203, 0x0205, 0x007B
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x1, 0x2, 0x4, 0x10
NIIF_INFO = 0x1
MF_STRING, MF_SEPARATOR, MF_GRAYED = 0x0, 0x800, 0x1
TPM_RIGHTBUTTON, TPM_RETURNCMD, TPM_NONOTIFY = 0x2, 0x100, 0x80
IMAGE_ICON, LR_LOADFROMFILE, LR_DEFAULTSIZE = 1, 0x10, 0x40
IDI_APPLICATION = 32512
WM_TIMER, RETRY_TIMER_ID = 0x0113, 1
NIN_BALLOONUSERCLICK = 0x0405


def retry_interval_ms(tries):
    """剛登入 Windows 時工作列可能還沒出來，放圖示會失敗（和 Tallomi 一樣的做法）：前一分鐘每 2 秒試一次，
    再來大約五分鐘每 10 秒；之後就不試了（工作列出來時 Windows 也會送 TaskbarCreated）。"""
    if tries < 30:
        return 2000
    if tries < 60:
        return 10000
    return None


def progress_tip(name, jobs):
    """滑鼠移到右下角圖示上的字（v0.14.0）。jobs：[(軟體名字, 那一行進度)]，沒在收 → 只有名字。
    進度那行有「3/4」這種步驟就只留步驟（「正在收 LowTempAnalysis 3/4」），沒有就留前面幾個字。"""
    import re
    if not jobs:
        return str(name)[:TIP_MAX]
    parts = []
    for app_name, line in jobs:
        line = str(line or "").strip()
        m = re.search(r"(?<![\d/])(\d{1,2})\s*[/／]\s*(\d{1,2})(?![\d/])", line)
        step = f"{m.group(1)}/{m.group(2)}" if m else line[:24]
        parts.append(f"正在收 {app_name}" + (f" {step}" if step else ""))
    text = f"{name}：" + "；".join(parts)
    return text if len(text) <= TIP_MAX else text[:TIP_MAX - 1] + "…"


def menu_items(owner=False):
    """右鍵選單：[(id, 文字)]，(0, None) 是分隔線。動作都是畫面上本來就有的按鈕（收更新一樣會先問你）。"""
    items = [(1, "打開 Yeep Hub")]
    if owner:
        items += [(2, "收更新前檢查…"), (3, "一個一個收…")]
    items += [(4, "檢查更新"), (5, "1 小時內不要通知新版（再按一次取消）"), (0, None), (9, "結束 Yeep Hub")]
    return items


ACTIONS = {1: "show", 2: "check", 3: "batch", 4: "refresh", 5: "quiet", 9: "quit"}
# 另外：點了通知 → "balloon"（畫面跳到通知說的那張卡片）


class Tray:
    def __init__(self, callback, tip="Yeep Hub", icon_path=None, owner=False):
        self.callback, self.tip, self.icon_path, self.owner = callback, tip[:TIP_MAX], icon_path, owner
        self.ok = None
        self.error = ""
        self.hwnd = None
        self._thread = None
        self._ready = threading.Event()
        self._notes = queue.Queue()
        self._wndproc = None      # 要留著參考，不然 ctypes 的 callback 會被回收
        self.icon_shown = False   # 圖示真的放上去了（剛登入時可能晚一點）

    @staticmethod
    def supported():
        return sys.platform.startswith("win")

    def start(self, timeout=3.0):
        if not self.supported():
            self.ok, self.error = False, "只有 Windows 有右下角的小圖示"
            return False
        self._thread = threading.Thread(target=self._run, name="yeephub-tray", daemon=True)
        self._thread.start()
        self._ready.wait(timeout)
        return bool(self.ok)

    # ---- 給畫面用（任何執行緒都可以呼叫）----
    def notify(self, title, text):
        """跳一個 Windows 通知。圖示還沒好 → False。"""
        if not self.ok or not self.hwnd:
            return False
        self._notes.put((str(title)[:60], str(text)[:250]))
        import ctypes
        ctypes.windll.user32.PostMessageW(self.hwnd, WM_NOTIFY_ME, 0, 0)
        return True

    def set_tip(self, text):
        """改滑鼠移到圖示上的字（任何執行緒都可以呼叫）；一樣的字不再送。"""
        text = str(text or "")[:TIP_MAX]
        if text == self.tip:
            return False
        self.tip = text
        if not self.ok or not self.hwnd:
            return False
        import ctypes
        ctypes.windll.user32.PostMessageW(self.hwnd, WM_SET_TIP, 0, 0)
        return True

    def stop(self):
        if self.hwnd:
            import ctypes
            ctypes.windll.user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        if self._thread is not None:
            self._thread.join(2.0)
        self.hwnd = None

    # ---- 那個執行緒 ----
    def _run(self):
        try:
            self._loop()
        except Exception as e:  # noqa: BLE001 — 圖示放不上去不影響 Yeep Hub
            self.ok, self.error = False, f"{type(e).__name__}: {e}"
            self._ready.set()

    def _loop(self):
        import ctypes
        from ctypes import wintypes
        user32, shell32, kernel32 = ctypes.windll.user32, ctypes.windll.shell32, ctypes.windll.kernel32
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                           wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int,
                                      ctypes.c_int, wintypes.UINT]
        user32.LoadIconW.restype = wintypes.HICON
        user32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPVOID]
        user32.CreatePopupMenu.restype = wintypes.HMENU
        user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
        user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                          wintypes.HWND, wintypes.LPVOID]
        user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
        user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE

        class GUID(ctypes.Structure):
            _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

        class NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                        ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                        ("szTip", ctypes.c_wchar * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                        ("szInfo", ctypes.c_wchar * 256), ("uVersion", wintypes.UINT),
                        ("szInfoTitle", ctypes.c_wchar * 64), ("dwInfoFlags", wintypes.DWORD),
                        ("guidItem", GUID), ("hBalloonIcon", wintypes.HICON)]

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        hinst = kernel32.GetModuleHandleW(None)
        hicon = None
        if self.icon_path:
            hicon = user32.LoadImageW(None, self.icon_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
        if not hicon:
            hicon = user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))
        taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")
        tray = self

        def nid(flags=0):
            d = NOTIFYICONDATAW()
            d.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            d.hWnd, d.uID, d.uFlags = tray.hwnd, 1, flags
            return d

        def add_icon():
            d = nid(NIF_MESSAGE | NIF_ICON | NIF_TIP)
            d.uCallbackMessage, d.hIcon, d.szTip = WM_TRAY, hicon, tray.tip
            return bool(shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(d)))

        tries = [0]

        def retry_later(hwnd):
            ms = retry_interval_ms(tries[0])
            tries[0] += 1
            if ms is not None:
                user32.SetTimer(hwnd, RETRY_TIMER_ID, ms, None)

        def show_menu(hwnd):
            m = user32.CreatePopupMenu()
            for mid, text in menu_items(tray.owner):
                if mid == 0:
                    user32.AppendMenuW(m, MF_SEPARATOR, 0, None)
                else:
                    user32.AppendMenuW(m, MF_STRING, mid, text)
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            user32.SetForegroundWindow(hwnd)            # 不先這樣，點別的地方選單不會關
            cmd = user32.TrackPopupMenu(m, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY, pt.x, pt.y, 0, hwnd, None)
            user32.DestroyMenu(m)
            if cmd in ACTIONS:
                tray.callback(ACTIONS[cmd])

        def wndproc(hwnd, msg, wparam, lparam):
            try:
                if msg == WM_TIMER and wparam == RETRY_TIMER_ID:
                    user32.KillTimer(hwnd, RETRY_TIMER_ID)
                    if add_icon():
                        tray.icon_shown = True
                    else:
                        retry_later(hwnd)
                    return 0
                if msg == WM_TRAY:
                    ev = lparam & 0xFFFF
                    if ev == NIN_BALLOONUSERCLICK:          # 點了通知：交給畫面（跳到那張卡片）
                        tray.callback("balloon")
                        return 0
                    if ev in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                        tray.callback("show")
                    elif ev in (WM_RBUTTONUP, WM_CONTEXTMENU):
                        show_menu(hwnd)
                    return 0
                if msg == WM_NOTIFY_ME:
                    while True:
                        try:
                            title, text = tray._notes.get_nowait()
                        except queue.Empty:
                            break
                        d = nid(NIF_INFO)
                        d.szInfoTitle, d.szInfo, d.dwInfoFlags = title, text, NIIF_INFO
                        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(d))
                    return 0
                if msg == WM_SET_TIP:
                    d = nid(NIF_TIP)
                    d.szTip = tray.tip
                    shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(d))
                    return 0
                if msg == taskbar_created:                 # 檔案總管重開（或剛登入、工作列剛出來）：圖示要重新加
                    tray.icon_shown = add_icon()
                    return 0
                if msg == WM_CLOSE:
                    shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid()))
                    user32.DestroyWindow(hwnd)
                    return 0
                if msg == WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
            except Exception:  # noqa: BLE001
                pass
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc = WNDPROC(wndproc)
        wc = WNDCLASSW()
        wc.lpfnWndProc, wc.hInstance, wc.lpszClassName = self._wndproc, hinst, "YeepHubTray"
        user32.RegisterClassW(ctypes.byref(wc))         # 已經註冊過（同一個程式第二次）也沒關係
        self.hwnd = user32.CreateWindowExW(0, "YeepHubTray", "Yeep Hub", 0, 0, 0, 0, 0, None, None, hinst, None)
        if not self.hwnd:
            self.ok, self.error = False, "建不了收訊息的視窗"
            self._ready.set()
            return
        self.icon_shown = add_icon()
        if not self.icon_shown:
            retry_later(self.hwnd)        # 剛登入、工作列還沒出來：等一下再放（開機自動啟動時常常這樣）
        self.ok = True
        self._ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
