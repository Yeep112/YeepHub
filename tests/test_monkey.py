"""亂按一小段（tests/monkey.py）：每種首頁一輪，不能有任何例外。只在 Linux 的虛擬螢幕跑（雲端、Claude 自己）；
Windows、Mac 上假的滑鼠事件和真的視窗會互相干擾，那邊靠其他測試。"""
import sys
import unittest

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


@unittest.skipUnless(HAVE_TK and sys.platform.startswith("linux"), "只在 Linux 的虛擬螢幕跑")
class MonkeyTest(unittest.TestCase):
    ACTIONS = 140

    def go(self, seed, **kw):
        from tests.monkey import Monkey
        m = Monkey(seed, **kw)
        try:
            m.run(actions=self.ACTIONS)
            self.assertEqual(m.finish(), [], f"種子 {seed} {kw}：有做到一半的停在那裡")
            self.assertFalse(m.errors, f"種子 {seed} {kw}\n" + m.report())
            self.assertGreaterEqual(m.n, self.ACTIONS)
        finally:
            m.close()

    def test_wall(self):
        self.go(1, home="wall", owner=True)

    def test_fridge(self):
        self.go(2, home="fridge", owner=False)

    def test_cards(self):
        self.go(3, home="cards", owner=True)

    def test_many_apps(self):
        self.go(4, home="wall", owner=False, extra=30)


if __name__ == "__main__":
    unittest.main()
