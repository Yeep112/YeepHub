"""重排的時候先不畫，排好了一次畫出來（v0.62.0，使用者 2026-12-25「頁面刷新造成卡片需要重新載入、頁面放大縮小時的卡頓」）。

Windows 上 Tk 的每個小元件都是一個視窗：一邊搬、一邊畫，中間每一個半成品都看得到（一波一波）。
Hold 請 Windows 先不要畫這一塊（WM_SETREDRAW），出來時一次畫完。只用在自己的視窗裡、一小段純粹排版的程式；
不管中間有沒有出錯，出來一定恢復。不是 Windows、或叫不到系統函式時什麼都不做（照舊邊排邊畫）。"""
import sys

WM_SETREDRAW = 0x000B
RDW = 0x0001 | 0x0080 | 0x0100          # INVALIDATE | ALLCHILDREN | UPDATENOW

_api = None


def api():
    """(SendMessage, RedrawWindow)；沒有 → False。用自己的一份 WinDLL：設參數型別不會影響別的地方。"""
    global _api
    if _api is None:
        _api = False
        if sys.platform.startswith("win"):
            try:
                import ctypes
                from ctypes import wintypes
                u = ctypes.WinDLL("user32")
                u.SendMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
                u.SendMessageW.restype = ctypes.c_ssize_t
                u.RedrawWindow.argtypes = (wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT)
                _api = (u.SendMessageW, u.RedrawWindow)
            except Exception:  # noqa: BLE001
                _api = False
    return _api


class Hold:
    """with Hold(元件): …　可以一層包一層（只有最外面那層真的停、真的畫）。"""

    def __init__(self, widget):
        self.widget, self.depth, self.hwnd = widget, 0, None

    def __enter__(self):
        self.depth += 1
        if self.depth == 1:
            self.hwnd = None
            fns = api()
            try:
                # 沒有顯示的不能停：恢復的時候 Windows 會把它變成看得見
                if fns and self.widget.winfo_viewable():
                    self.hwnd = self.widget.winfo_id()
                    fns[0](self.hwnd, WM_SETREDRAW, 0, 0)
            except Exception:  # noqa: BLE001
                pass
        return self

    def __exit__(self, *_exc):
        self.depth -= 1
        if self.depth == 0 and self.hwnd is not None:
            hwnd, self.hwnd = self.hwnd, None
            try:
                send, redraw = api()
                send(hwnd, WM_SETREDRAW, 1, 0)
                redraw(hwnd, None, None, RDW)
            except Exception:  # noqa: BLE001
                pass
        return False
