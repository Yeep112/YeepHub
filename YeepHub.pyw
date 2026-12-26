"""雙擊打開 Yeep Hub（Windows 用 pythonw，不會跳黑色視窗）。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def run(argv):
    from yeephub import bundled
    bundled.use()                      # 免安裝版：打開的軟體也找得到帶著的 Python
    from yeephub import gui
    if "--selftest" in argv:
        return gui.selftest_main(argv[argv.index("--selftest") + 1:])
    return gui.main(argv)


def note(text):
    """把錯誤寫進 logs/error.log（連那裡都寫不了就放暫存資料夾）→ 寫在哪個檔。"""
    import tempfile
    import time
    places = [os.path.join(tempfile.gettempdir(), "yeephub-error.log")]
    try:
        from yeephub import config
        places.insert(0, os.path.join(config.data_dir(), "logs", "error.log"))
    except Exception:  # noqa: BLE001
        pass
    for path in places:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text.rstrip() + "\n\n")
            return path
        except OSError:
            continue
    return ""


def words(text, path):
    """開不起來時跟使用者說的話：怎麼了、可以怎麼做。"""
    last = (text.strip().splitlines() or [""])[-1][:200]
    dev = os.path.isdir(os.path.join(HERE, ".git"))
    todo = ("雙擊這個資料夾裡的「收更新」收下一版；還沒有下一版的話，把紀錄貼給 Claude。" if dev else
            "到 Yeep Hub 的網站重新下載一次，蓋過這個資料夾就好；設定和裝好的軟體都不會不見。")
    return f"Yeep Hub 打不開。\n\n可以怎麼做：{todo}\n\n錯誤：{last}" + (f"\n紀錄在：{path}" if path else "")


def show(text):
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror("Yeep Hub", text, parent=root)
    root.destroy()


def start(argv, run=run, show=show):
    """打開；整個開不起來時一定要讓人看得到（v0.86.0）：pythonw 沒有黑色視窗，以前是點了什麼都沒有。"""
    try:
        return run(argv)
    except Exception:  # noqa: BLE001
        import traceback
        text = traceback.format_exc()
    path = note(text)
    if "--selftest" in argv or "--shot" in argv:        # 自我測試是給測試機看的：印出來，不跳視窗
        print(text)
        return 1
    try:
        show(words(text, path))
    except Exception:  # noqa: BLE001
        print(text)
    return 1


if __name__ == "__main__":
    sys.exit(start(sys.argv[1:]))
