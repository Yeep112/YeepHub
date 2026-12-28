"""雲端分兩半跑（tests/part.py，v0.91.0）：不能漏掉任何一個測試檔。"""
import os
import re
import unittest

from tests import part

FLOW = os.path.join(os.path.dirname(part.HERE), ".github", "workflows", "test.yml")


class PartTest(unittest.TestCase):
    def test_every_file_is_in_exactly_one_half(self):
        names = part.files()
        a, b = part.split(names)
        self.assertEqual(sorted(a + b), sorted(names + [part.LAST]))
        self.assertEqual((a[-1], b[-1]), (part.LAST, part.LAST))                  # 清理檢查兩半都是最後
        self.assertEqual(part.split(names + ["test_new_one"])[0][-1], part.LAST)
        self.assertLess(abs(len(a) - len(b)), len(names))

    def test_new_files_and_other_numbers(self):
        got = part.split(["test_a", "test_b", "test_c", part.LAST], 3)
        self.assertEqual(sorted(sum(got, [])), ["test_a", "test_b", "test_c"] + [part.LAST] * 3)
        with self.assertRaises(SystemExit):
            part.main(["3/2"])

    def test_the_cloud_runs_both_halves_everywhere(self):
        """每一種電腦兩半都要在；少一行，那一半就沒有人測。"""
        with open(FLOW, encoding="utf-8") as f:
            flow = f.read()
        rows = re.findall(r"- os: (\S+).*?\n\s+label: (.+)\n\s+python: \"([\d.]+)\"\n\s+part: \"(.+)\"", flow)
        got = {}
        for system, _label, python, which in rows:
            got.setdefault((system, python), []).append(which)
        self.assertEqual(got, {("windows-latest", "3.9"): ["1/2", "2/2"], ("windows-latest", "3.12"): ["1/2", "2/2"],
                               ("macos-latest", "3.12"): ["1/2", "2/2"], ("ubuntu-latest", "3.12"): ["1/1"]})
        self.assertEqual(len({label for _s, label, _p, _w in rows}), 7)           # 名字不能一樣：截圖會互相蓋掉
        self.assertIn("run: python -m tests.part ${{ matrix.part }} -v", flow)


if __name__ == "__main__":
    unittest.main()
