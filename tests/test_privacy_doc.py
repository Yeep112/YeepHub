"""docs/隱私.md（v0.59.0）：「技術上擋得住」的每一列都要對到真的有的自動測試；沒有測試就不能寫在那張表。"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class PrivacyDocTest(unittest.TestCase):
    def setUp(self):
        self.doc = read("docs", "隱私.md")

    def test_every_promise_has_a_real_test(self):
        part = self.doc.split("## 技術上擋得住的", 1)[1].split("\n## ", 1)[0]
        rows = [x for x in part.splitlines() if x.startswith("|")][2:]
        self.assertGreaterEqual(len(rows), 8)
        for row in rows:
            last = row.rstrip("| ").rsplit(" | ", 1)[1]
            py = re.findall(r"`(tests/\w+\.py)::(\w+)`", last)
            js = re.findall(r"`(tests/[\w.]+\.js)`「(.+?)」(?=、`|$)", last)
            self.assertTrue(py or js, row)
            for path, name in py:
                self.assertRegex(read(*path.split("/")), rf"def {name}\(self", f"{path}::{name}")
            for path, name in js:
                self.assertIn(f'test("{name}"', read(*path.split("/")), name)

    def test_what_is_not_protected_is_said(self):
        for word in ("## 擋不住的", "## 只是答應不做的", "沒有加密", "lta__"):
            self.assertIn(word, self.doc)


if __name__ == "__main__":
    unittest.main()
