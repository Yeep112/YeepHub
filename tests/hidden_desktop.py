"""測試的視窗開在另一個看不見的桌面（只有 Windows，v0.49.0）。

使用者收更新時常在用電腦：四百多個測試視窗會一直跳出來、搶走正在打字的焦點。Windows 可以在同一個登入裡多開一個桌面
（CreateDesktop），這個執行緒之後開的視窗都在那裡：看不到、搶不到真的焦點。Tk 的視窗都在主執行緒，所以只換主執行緒。

一定要在第一個視窗之前叫（開過視窗的執行緒不能換桌面）。換不了就照舊開在畫面上，測試照跑。
"""
import sys

GENERIC_ALL = 0x10000000


def enter(name="YeepHubTests"):
    """換過去了 → True。"""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.CreateDesktopW.restype = wintypes.HANDLE
        u.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
        u.SetThreadDesktop.argtypes = [wintypes.HANDLE]
        u.SetThreadDesktop.restype = wintypes.BOOL
        desk = u.CreateDesktopW(name, None, None, 0, GENERIC_ALL, None)
        return bool(desk and u.SetThreadDesktop(desk))            # 桌面跟著這個程式一起消失，不用自己關
    except (OSError, AttributeError, ValueError):
        return False
