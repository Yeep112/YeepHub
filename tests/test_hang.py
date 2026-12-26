"""整個視窗沒有反應：記下停在哪裡（v0.87.0）。"""
import faulthandler
import os
import time
import unittest

from tests.helpers import tempdir, write
from yeephub import hang


class FakeRoot:
    """只記下排了什麼，要跑的時候自己叫。"""

    def __init__(self):
        self.jobs = []

    def after(self, ms, fn):
        self.jobs.append((ms, fn))
        return len(self.jobs)

    def after_cancel(self, _job):
        self.jobs.append("取消")

    def beat(self):
        self.jobs[-1][1]()


def stuck_here(secs):
    """畫面停住的那個函式：記下來的字裡要有這個名字。"""
    time.sleep(secs)


class HangTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(faulthandler.cancel_dump_traceback_later)
        self.addCleanup(faulthandler.enable) if faulthandler.is_enabled() else self.addCleanup(faulthandler.disable)
        self.root, self.said = FakeRoot(), []

    def watch(self, d, **kw):
        w = hang.Watch(self.root, os.path.join(d, "logs"), self.said.append, **dict(dict(after=0.2, beat=5), **kw)).start()
        self.addCleanup(w.stop)
        return w

    def test_stuck_and_back(self):
        with tempdir() as d:
            w = self.watch(d)
            stuck_here(0.8)
            self.root.beat()
            self.assertEqual(len(self.said), 1)
            self.assertIn("後來又好了", self.said[0])
            self.assertIn("stuck_here", self.said[0])
            self.root.beat()                                                       # 說過一次就好
            self.assertEqual(len(self.said), 1)
            w.stop()
            self.assertFalse(os.path.exists(w.path))
            self.assertEqual(self.root.jobs[-1], "取消")

    def test_never_came_back(self):
        """使用者只好從工作管理員關掉：下次打開時記下來，只記一次。"""
        with tempdir() as d:
            write(os.path.join(d, "logs", "hang.log"), "Timeout (0:00:30)!\n  File \"store.py\", line 93 in save\n")
            w = self.watch(d)
            self.assertIn("上次整個沒有反應", self.said[0])
            self.assertIn("store.py", self.said[0])
            w.stop()
            self.watch(d).stop()
            self.assertEqual(len(self.said), 1)

    def test_gone_all_of_a_sudden(self):
        with tempdir() as d:
            write(os.path.join(d, "logs", "hang.log"), "Windows fatal exception: access violation\n\n  File \"gui.py\", line 5 in x\n")
            self.watch(d).stop()
            self.assertIn("突然不見", self.said[0])
            write(os.path.join(d, "logs", "hang.log"), "Windows fatal exception: code 0x8001010d\n")         # Windows 自己處理掉的
            self.watch(d).stop()
            self.assertEqual(len(self.said), 1)

    IDLE = """Timeout (0:00:30)!
Thread 0x01 (most recent call first):
  File "threading.py", line 355 in wait
  File "threading.py", line 1030 in _bootstrap

Thread 0x02 (most recent call first):
  File "tkinter/__init__.py", line 1504 in mainloop
  File "gui.py", line 2477 in main
"""

    def test_what_does_not_count(self):
        """電腦睡著（主視窗在等使用者動）、對話框開著等你按：不算停住。睡著以後就沒電了，下次打開也不說。"""
        dialog = self.IDLE.replace('"tkinter/__init__.py", line 1504 in mainloop', '"tkinter/messagebox.py", line 76 in _show\n  File "tkinter/__init__.py", line 1504 in mainloop')
        with tempdir() as d:
            w = self.watch(d, after=60)
            self.root.beat()                                                       # 好好的
            for text in (self.IDLE, dialog, "Windows fatal exception: code 0x8001010d\n"):
                w.f.write(text)
                w.f.flush()
                self.root.beat()
                self.assertEqual(os.path.getsize(w.path), 0)
            w.stop()
            write(w.path, self.IDLE)
            self.watch(d).stop()
            self.assertEqual(self.said, [])
        self.assertTrue(hang.really(self.IDLE.replace("  File \"tkinter", "  File \"store.py\", line 93 in save\n  File \"tkinter")))

    def test_no_place_to_write(self):
        with tempdir() as d:
            write(os.path.join(d, "logs"), "這裡有一個同名的檔")
            w = self.watch(d)
            self.assertIsNone(w.f)
            w.stop()
            self.assertEqual((self.said, self.root.jobs), ([], []))


if __name__ == "__main__":
    unittest.main()
