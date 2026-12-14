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
                # 1 = system aware：整個程式用開啟時主螢幕的 DPI（Tk 8.6 不會處理視窗搬到別的螢幕時的 DPI 變化）
                if shcore.SetProcessDpiAwareness(1) in (0, -2147024891):   # S_OK、E_ACCESSDENIED（已經設過）
                    return True
            except (AttributeError, OSError):
                pass
        return bool(user32 and user32.SetProcessDPIAware())            # Windows 7、8
    except Exception:  # noqa: BLE001
        return False
