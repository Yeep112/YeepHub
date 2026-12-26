"""重排的時候先不畫，排好了一次換過去（v0.62.0，使用者 2026-12-25「頁面刷新造成卡片需要重新載入、頁面放大縮小時的卡頓」）。

Windows 上 Tk 的每個小元件都是一個視窗：一邊搬、一邊畫，中間每一個半成品都看得到（空白格、色塊，一塊一塊補回來）。
Hold 做兩件事：
  1. 請 Windows 先不要畫這一塊（WM_SETREDRAW），搬完才一次重畫。
  2. 重畫本身也要幾十毫秒、一塊一塊來：先把「剛剛的畫面」蓋在上面，底下畫好才拿掉。看到的就是舊的直接換成新的。
蓋著的那張只是自己這個視窗的樣子，只在記憶體裡、不到半秒就丟掉；滑鼠點得穿過去。
只用在自己的視窗裡、一小段純粹排版的程式；中間有沒有出錯，出來一定恢復。不是 Windows、或叫不到系統函式時什麼都不做。"""
import sys
import time

WM_SETREDRAW = 0x000B
RDW = 0x0001 | 0x0080 | 0x0100          # INVALIDATE | ALLCHILDREN | UPDATENOW
RDW_NOW = 0x0080 | 0x0100               # 只把還沒畫的現在畫掉，不用全部重畫
WS_POPUP = 0x80000000
WS_EX = 0x00080000 | 0x20 | 0x80 | 0x08000000        # LAYERED | TRANSPARENT（點得穿）| TOOLWINDOW（不在工作列）| NOACTIVATE
LIFT_MS = 12                            # 畫完之後多等一下才拿掉

_api = None


class _Win:
    """要用的幾個系統函式。用自己的一份 WinDLL：設參數型別不會影響別的地方。"""

    def __init__(self):
        import ctypes
        from ctypes import wintypes as w
        self.c, self.w = ctypes, w
        u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
        P, L = ctypes.c_void_p, ctypes.c_ssize_t
        i = ctypes.c_int

        def fn(lib, name, res, *args):
            f = getattr(lib, name)
            f.restype, f.argtypes = res, args
            return f
        self.send = fn(u, "SendMessageW", L, P, w.UINT, ctypes.c_size_t, L)
        self.redraw = fn(u, "RedrawWindow", i, P, P, P, w.UINT)
        self.rect = fn(u, "GetWindowRect", i, P, P)
        self.root = fn(u, "GetAncestor", P, P, w.UINT)
        self.create = fn(u, "CreateWindowExW", P, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, i, i, i, i, P, P, P, P)
        self.destroy = fn(u, "DestroyWindow", i, P)
        self.near = fn(u, "GetWindow", P, P, w.UINT)
        self.style = fn(u, "GetWindowLongW", w.LONG, P, i)
        self.place = fn(u, "SetWindowPos", i, P, P, i, i, i, i, w.UINT)
        self.layered = fn(u, "UpdateLayeredWindow", i, P, P, P, P, P, P, w.DWORD, P, w.DWORD)
        self.getdc = fn(u, "GetDC", P, P)
        self.dropdc = fn(u, "ReleaseDC", i, P, P)
        self.memdc = fn(g, "CreateCompatibleDC", P, P)
        self.bitmap = fn(g, "CreateCompatibleBitmap", P, P, i, i)
        self.select = fn(g, "SelectObject", P, P, P)
        self.blt = fn(g, "BitBlt", i, P, i, i, i, i, P, i, i, w.DWORD)
        self.dropobj = fn(g, "DeleteObject", i, P)
        self.deldc = fn(g, "DeleteDC", i, P)

    def cover(self, hwnd):
        """在 hwnd 上面蓋一張它現在的樣子。回傳那張的 hwnd；做不出來 → None。"""
        c, w = self.c, self.w
        r = w.RECT()
        if not self.rect(hwnd, c.byref(r)):
            return None
        wd, ht = r.right - r.left, r.bottom - r.top
        if wd < 2 or ht < 2:
            return None
        src = self.getdc(hwnd)
        mem = self.memdc(src)
        bmp = self.bitmap(src, wd, ht)
        old = self.select(mem, bmp)
        top = None
        try:
            if self.blt(mem, 0, 0, wd, ht, src, 0, 0, 0x00CC0020):               # SRCCOPY
                top = self.create(WS_EX, "Static", None, WS_POPUP, r.left, r.top, wd, ht, self.root(hwnd, 2), None, None, None)
                pos, size, zero = w.POINT(r.left, r.top), w.SIZE(wd, ht), w.POINT(0, 0)
                if top and not self.layered(top, None, c.byref(pos), c.byref(size), mem, c.byref(zero), 0, None, 4):    # ULW_OPAQUE
                    self.destroy(top)
                    top = None
                if top:
                    # 剛好放在主視窗上面一層：開著的設定、別的軟體的視窗照舊在它上面；不搶焦點
                    main = self.root(hwnd, 2)
                    above = -1 if self.style(main, -20) & 8 else self.near(main, 3) or 0       # 主視窗是「最上層」的話這張也要
                    stay = 0x0004 if above == top else 0         # 剛建好就在主視窗正上面：不用換位置（叫它排在自己後面的話，Windows 說好、卻不顯示；v0.88.0）
                    self.place(top, above, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0040 | stay)
        finally:
            self.select(mem, old)
            self.dropobj(bmp)
            self.deldc(mem)
            self.dropdc(hwnd, src)
        return top


def api():
    global _api
    if _api is None:
        _api = False
        if sys.platform.startswith("win"):
            try:
                _api = _Win()
            except Exception:  # noqa: BLE001
                _api = False
    return _api


class Hold:
    """with Hold(元件): …　可以一層包一層（只有最外面那層真的停、真的畫）。"""

    def __init__(self, widget, clock=None, ready=None, wait=1.0):
        """clock：「拿掉蓋著的那張」的計時掛在誰身上。要用主視窗本身：widget 換外觀時會被拆掉，掛在它身上的計時跟著沒了，
        那張就一直蓋著；而且它的名字可能剛好被新的按鈕用到，取消的時候取消到別人的（v0.87.0，Windows 的雲端測試抓到）。
        ready（v0.88.0）：ready() 說底下都畫好了才拿掉；最多等 wait 秒，中間又停了幾次也不超過兩倍。"""
        self.widget, self.clock = widget, clock if clock is not None else widget
        self.ready, self.wait, self.since, self.until = ready, wait, None, 0.0
        self.depth, self.hwnd, self.top, self.job = 0, None, None, None

    def __enter__(self):
        self.depth += 1
        if self.depth == 1:
            self.hwnd = None
            a = api()
            try:
                # 沒有顯示的不能停：恢復的時候 Windows 會把它變成看得見
                if a and self.widget.winfo_viewable():
                    self._cancel()                          # 上一張還蓋著：接著用，不要重拍（底下可能才畫一半）
                    if self.top is None:
                        self.top, self.since = a.cover(self.widget.winfo_id()), None
                    hwnd = self.widget.winfo_id()
                    a.send(hwnd, WM_SETREDRAW, 0, 0)
                    self.hwnd = hwnd
            except Exception:  # noqa: BLE001
                pass
        return self

    def __exit__(self, *_exc):
        self.depth -= 1
        if self.depth == 0:
            hwnd, self.hwnd = self.hwnd, None
            try:
                if hwnd is not None:
                    a = api()
                    a.send(hwnd, WM_SETREDRAW, 1, 0)
                    a.redraw(hwnd, None, None, RDW)
            except Exception:  # noqa: BLE001
                pass
            if self.top is not None:
                now = time.monotonic()
                if self.since is None:
                    self.since = now
                self.until = min(now + self.wait, self.since + 2 * self.wait)
                try:
                    # 計時器排在「畫出來」後面：輪到它的時候底下都畫好了
                    self.job = self.clock.after(LIFT_MS, self._idle)
                except Exception:  # noqa: BLE001
                    self.lift()
        return False

    def _idle(self):
        try:
            if self.ready is not None:
                if time.monotonic() < self.until and not self.ready():
                    self.job = self.clock.after(LIFT_MS, self._idle)
                    return
                api().redraw(self.widget.winfo_id(), None, None, RDW_NOW)       # 剛放上去的元件，Windows 要等閒下來才叫它們畫：現在就叫
                self.job = self.clock.after(1, self._last)
                return
            self._last()
        except Exception:  # noqa: BLE001
            self.lift()

    def _last(self):
        """排著要畫的都畫完，才輪到「拿掉」。"""
        try:
            self.job = self.clock.after_idle(self.lift)
        except Exception:  # noqa: BLE001
            self.lift()

    def _cancel(self):
        if self.job is not None:
            job, self.job = self.job, None
            try:
                self.clock.after_cancel(job)
            except Exception:  # noqa: BLE001
                pass

    def lift(self):
        """把蓋著的那張拿掉。"""
        self._cancel()
        top, self.top = self.top, None
        if top is not None:
            try:
                api().destroy(top)
            except Exception:  # noqa: BLE001
                pass
