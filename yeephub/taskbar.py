"""Windows 工作列：Yeep Hub 用自己的身分（AppUserModelID），不和其他 pythonw 程式併成一格。"""
import os
import sys

from . import APP_ID


def set_app_id(app_id=APP_ID, platform=None, shell32=None):
    """Windows：這個程式在工作列上用自己的身分（要在開視窗之前呼叫）。回傳有沒有設成功。
    只影響 Yeep Hub 自己；從 Yeep Hub 打開的軟體是另外的程式，不會跟著變。"""
    if not (platform or sys.platform).startswith("win"):
        return False
    try:
        if shell32 is None:
            import ctypes
            shell32 = ctypes.windll.shell32
        return shell32.SetCurrentProcessExplicitAppUserModelID(str(app_id)) == 0
    except Exception:  # noqa: BLE001  — 舊的 Windows 沒有這個函式也沒關係
        return False


def set_dpi_aware(platform=None, shcore=None, user32=None, environ=None):
    """Windows：告訴系統 Yeep Hub 自己會處理高解析度（要在開 Tk 視窗之前呼叫）。

    沒呼叫的話，Windows 在 125%、150%、200% 縮放的螢幕上會把整個視窗當成 96 DPI 的圖片放大，
    文字和圖都會糊（使用者 2026-12-14 回報「文字解析度不夠高」）。呼叫後 Tk 會依螢幕的 DPI 自己算字的大小
    （tk scaling），字是真的用高解析度畫的；卡片的寬度另外用 HubWindow.ui_scale 放大。
    環境變數 YEEPHUB_NO_DPI=1 可以關掉（萬一哪台電腦排版怪怪的）。回傳有沒有設成功。"""
    env = os.environ if environ is None else environ
    if not (platform or sys.platform).startswith("win") or env.get("YEEPHUB_NO_DPI"):
        return False
    try:
        if shcore is None and user32 is None:
            import ctypes
            shcore = getattr(ctypes.windll, "shcore", None)
            user32 = ctypes.windll.user32
        if shcore is not None:
            try:
                # 2 = per-monitor aware：每個螢幕都用它自己的解析度畫。Tk 8.6 不會自己處理換螢幕，
                # 所以 HubWindow 在視窗移動後用 window_dpi() 查，變了就改 tk scaling、重排（v0.8.0）。
                if shcore.SetProcessDpiAwareness(2) in (0, -2147024891):   # S_OK、E_ACCESSDENIED（已經設過）
                    return True
            except (AttributeError, OSError):
                pass
        return bool(user32 and user32.SetProcessDPIAware())            # Windows 7、8
    except Exception:  # noqa: BLE001
        return False


def window_dpi(root, platform=None, user32=None, shcore=None):
    """這個視窗現在所在螢幕的 DPI（96 = 100%）；不是 Windows 或查不到 → None。"""
    if not (platform or sys.platform).startswith("win"):
        return None
    try:
        if user32 is None:
            import ctypes
            user32 = ctypes.windll.user32
            shcore = getattr(ctypes.windll, "shcore", None)
        hwnd = user32.GetAncestor(root.winfo_id(), 2)          # GA_ROOT：Tk 的最外層視窗
        try:
            dpi = int(user32.GetDpiForWindow(hwnd))             # Windows 10 1607 起
            if dpi > 0:
                return dpi
        except (AttributeError, OSError):
            pass
        if shcore is not None:                                 # Windows 8.1
            import ctypes
            mon = user32.MonitorFromWindow(hwnd, 2)            # MONITOR_DEFAULTTONEAREST
            x, y = ctypes.c_uint(), ctypes.c_uint()
            if shcore.GetDpiForMonitor(mon, 0, ctypes.byref(x), ctypes.byref(y)) == 0 and x.value:
                return int(x.value)
    except Exception:  # noqa: BLE001
        pass
    return None
