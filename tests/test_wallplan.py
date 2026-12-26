"""封面牆的排法（v0.67.0）：幾張都排得滿、不重疊、不會太小；以後軟體變多也一樣（使用者 2026-12-26「未來會有更多軟體喔」）。"""
import time
import unittest

from yeephub import wallplan as W

SIZES = [(1040, 780), (640, 480), (520, 380), (520, 230), (1500, 860), (980, 640), (3000, 1900), (760, 1200)]
COUNTS = list(range(1, 20)) + [27, 40, 60]


class PlanTest(unittest.TestCase):
    def each(self):
        for k in (1.0, 1.25, 1.5, 2.0):
            for w, h in SIZES:
                for n in COUNTS:
                    yield n, int(w * k), int(h * k), int(12 * k), k

    def test_no_overlap_no_hole_nothing_too_small(self):
        for n, w, h, gap, k in self.each():
            rects, total = W.plan(n, w, h, gap, k)
            where = (n, w, h, k)
            self.assertEqual(len(rects), n, where)
            for i, (x, y, tw, th) in enumerate(rects):
                self.assertTrue(x >= 0 and y >= 0 and x + tw <= w and y + th <= total, where)
                self.assertGreaterEqual(tw, W.MIN_W * k * 0.82 - 1, where)
                self.assertGreaterEqual(th, W.MIN_H * k * 0.9 - 1, where)
                for x2, y2, w2, h2 in rects[i + 1:]:
                    self.assertFalse(x < x2 + w2 and x2 < x + tw and y < y2 + h2 and y2 < y + th, where)
            # 沒有洞：每一條橫線上的封面加上中間的空隙要剛好等於寬度
            for y in sorted({r[1] for r in rects}):
                row = sorted(r for r in rects if r[1] <= y < r[1] + r[3])
                self.assertEqual(sum(r[2] for r in row) + gap * (len(row) - 1), w, (where, y))
            self.assertEqual(rects[0][:2], (0, 0), where)

    def test_first_one_is_the_biggest_and_fits_one_screen(self):
        for n in range(2, 11):
            rects, total = W.plan(n, 1040, 780, 12, 1.0)
            area = [w * h for _x, _y, w, h in rects]
            self.assertEqual(max(area), area[0], n)
            self.assertEqual(total, 780, n)                       # 十個軟體以內、一般的視窗：剛好填滿，不用捲
        rects, total = W.plan(47, 960, 640, 12, 1.0)
        self.assertGreater(total, 640)                            # 很多個：往下捲，不縮小
        self.assertGreater(rects[0][3], 200)

    def test_low_window_still_shows_the_first_name(self):
        for n in (7, 47):
            rects, _total = W.plan(n, 840, 345, 18, 1.5)
            self.assertLessEqual(rects[0][3], 345, n)

    def test_search_results_keep_one_size(self):
        """打字的時候結果變少，封面不會跟著變大變小。"""
        sizes = {(r[2], r[3]) for n in (1, 2, 5, 9) for r in W.grid(n, 1000)[0]}
        self.assertLessEqual(len({h for _w, h in sizes}), 1)
        self.assertLessEqual(max(w for w, _h in sizes) - min(w for w, _h in sizes), 1)
        self.assertEqual(W.grid(0, 1000), ((), 0))

    def test_fast_enough_to_do_while_resizing(self):
        t = time.perf_counter()
        for w in range(900, 1000, 5):
            W.plan(60, w, 700, 12, 1.0)
        self.assertLess(time.perf_counter() - t, 4)               # 20 種寬度、60 個軟體（這裡約 0.3 秒）


if __name__ == "__main__":
    unittest.main()
