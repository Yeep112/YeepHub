"""tools/run_tests.py：分幾組同時跑測試（v0.47.0）。用暫存裡的小專案試，不跑真的測試。"""
import os
import sys
import unittest

from tests.helpers import tempdir

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import run_tests as R  # noqa: E402

GOOD = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n    def test_b(self):\n        pass\n"
BAD = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.fail('壞掉')\n"
# 第一次沒過、第二次過（同時跑時搶焦點就是這樣）
FLAKY = ("import os, unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        p = os.path.join(os.path.dirname(__file__), 'seen')\n"
         "        seen = os.path.exists(p)\n        open(p, 'w').close()\n        self.assertTrue(seen)\n")
EMPTY = "import unittest\n"


class RunTestsTest(unittest.TestCase):
    def go(self, d, **files):
        os.makedirs(os.path.join(d, "tests"))
        os.makedirs(os.path.join(d, ".git"))
        for name, text in dict(files, __init__="").items():
            with open(os.path.join(d, "tests", name + ".py"), "w", encoding="utf-8") as f:
                f.write(text)
        lines = []
        return R.run(d, workers=2, log=lines.append), "\n".join(lines)

    def test_all_pass_and_remembers_times(self):
        with tempdir() as d:
            ok, text = self.go(d, test_a=GOOD, test_b=GOOD, test_none=EMPTY, test_zz_cleanup=GOOD)
            self.assertTrue(ok, text)
            self.assertIn("Ran 6 tests", text)
            self.assertTrue(text.endswith("OK"))
            self.assertEqual(sorted(R.load_times(R.times_file(d))), ["test_a", "test_b", "test_none"])

    def test_real_failure_is_a_failure(self):
        with tempdir() as d:
            ok, text = self.go(d, test_a=GOOD, test_bad=BAD)
            self.assertFalse(ok)
            self.assertIn("壞掉", text)                       # 看得到真正的原因
            self.assertIn("FAILED (files=1): test_bad", text)

    def test_broken_file_is_a_failure(self):
        with tempdir() as d:
            ok, text = self.go(d, test_a=GOOD, test_bad="import 沒有這個東西\n")
            self.assertFalse(ok, text)

    def test_passes_alone_is_said_out_loud(self):
        with tempdir() as d:
            ok, text = self.go(d, test_a=GOOD, test_focus=FLAKY)
            self.assertTrue(ok, text)
            self.assertIn("單獨再跑一次過了：test_focus", text)

    def test_cleanup_runs_last_and_can_fail(self):
        with tempdir() as d:
            ok, text = self.go(d, test_a=GOOD, test_zz_cleanup=BAD)
            self.assertFalse(ok)
            self.assertNotIn("test_zz_cleanup：", text)        # 不和別的同時跑

    def test_workers_and_order(self):
        self.assertEqual([R.workers_for(n, {}) for n in (None, 1, 2, 4, 8, 32)], [1, 1, 1, 2, 4, 4])
        self.assertEqual(R.workers_for(8, {"YEEPHUB_TEST_WORKERS": "2"}), 2)
        self.assertEqual(R.order(["test_a", "test_gui", "test_b"], {"test_b": 90}), ["test_b", "test_gui", "test_a"])

    def test_knows_every_real_file(self):
        mods = R.modules(ROOT)
        self.assertIn(R.LAST, mods)
        self.assertTrue(set(R.FIRST_GUESS) <= set(mods))


if __name__ == "__main__":
    unittest.main()
