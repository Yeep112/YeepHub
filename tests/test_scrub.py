"""yeephub/scrub.py（v0.59.0）：給 AI 看的文字裡，路徑、使用者名稱、信箱遮掉。全部是編的名字。"""
import time
import unittest

from yeephub import receivelog as RL
from yeephub import scrub

ENV = {"USERNAME": "wangxm", "COMPUTERNAME": "LAB-PC-07", "USERPROFILE": r"C:\Users\wangxm"}


class ScrubTest(unittest.TestCase):
    CASES = [
        (r"完整的紀錄存在 C:\Users\王小明\AppData\Local\MagicTool\logs\receive.log）", r"完整的紀錄存在 …\receive.log）"),
        (r"工具資料夾：D:\MagicTool", r"工具資料夾：…\MagicTool"),
        (r'File "C:\Users\Wang Xiao Ming\a b\gui.py", line 3', r'File "…\gui.py", line 3'),
        ("C:/Users/王小明/x.txt 不見了", "…/x.txt 不見了"),
        (r"C:\\Users\\王小明\\x.txt", r"…\x.txt"),
        (r"資料夾 C:\Users\王小明", "資料夾 …"),
        (r"\\nas\lab\王小明\run.db 打不開", r"…\run.db 打不開"),
        ("/Users/wang/Library/Logs/a.log、/home/wang", "…/a.log、…"),
        ("file:///C:/Users/wang/a.html", "file:///…/a.html"),
        ("寄到 wang.xm+lab@example.com.tw。", "寄到 （信箱）。"),
        ("作者 wangxm，電腦 lab-pc-07", "作者 （使用者），電腦 （使用者）"),
    ]
    SAME = ["3/4 套用並測試", "https://github.com/Yeep112/MagicTool/actions", "v1.2.3：和/或、AFM/Flake", "已等 0 分鐘 23:59:42", "http://127.0.0.1:8000/home/x",
            "tests/test_x.py::test_a", "RuntimeError: 1/0", "wangxming 是別的字"]

    def test_cases(self):
        for before, after in self.CASES:
            self.assertEqual(scrub.text(before, ENV), after)
        for s in self.SAME:
            self.assertEqual(scrub.text(s, ENV), s)

    def test_long_lines_are_quick(self):
        """紀錄裡偶爾有很長的一行（進度條、壓縮過的程式）：以前找信箱的寫法，30 萬個字會卡好幾分鐘。"""
        t = time.time()
        for s in ("x" * 300000, "a.b" * 60000 + "@", "C:\\" + "資料、" * 40000, "\\\\" + "a" * 100000, "/home/" + "a/" * 50000):
            scrub.text(s, ENV)
        self.assertLess(time.time() - t, 10)

    def test_common_names_are_left_alone(self):
        self.assertEqual(scrub.text("User 按了取消", {"USERNAME": "User", "HOME": "/root"}), "User 按了取消")

    def test_nested(self):
        got = scrub.clean({"a": [r"D:\x\y.txt", 3, None, True], "b": {"c": "/tmp/q/z"}}, ENV)
        self.assertEqual(got, {"a": [r"…\y.txt", 3, None, True], "b": {"c": "…/z"}})

    def test_text_copied_for_claude(self):
        got = RL.for_claude("Magic Tool", "1.0", {"title": "測試沒過"}, [r"存在 C:\Users\王小明\logs\receive.log"])
        self.assertNotIn("王小明", got)
        self.assertIn("receive.log", got)


if __name__ == "__main__":
    unittest.main()
