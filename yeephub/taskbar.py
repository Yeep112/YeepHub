"""Windows 工作列：Yeep Hub 用自己的身分（AppUserModelID），不和其他 pythonw 程式併成一格。"""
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
