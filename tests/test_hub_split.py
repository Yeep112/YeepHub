"""hub.py 拆成幾個檔（v0.40.0）：mixin 不能 import hub、彼此不 import；同一個方法只在一個地方；規則文件的數量。"""
import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIXINS = {"hub_receive": "ReceiveOps", "hub_update": "UpdateOps", "hub_health": "HealthOps"}


def _tree(name):
    with open(os.path.join(ROOT, "yeephub", name + ".py"), encoding="utf-8") as f:
        return ast.parse(f.read())


def _imports(tree):
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.level:
            out.add(n.module or "")
            if not n.module:
                out.update(a.name for a in n.names)
    return out


class HubSplitTest(unittest.TestCase):
    def test_mixins_import_neither_hub_nor_each_other(self):
        for name in list(MIXINS) + ["hub_util"]:
            got = _imports(_tree(name))
            for bad in ["hub", "gui"] + [m for m in MIXINS if m != name]:
                self.assertNotIn(bad, got, f"{name}.py 不能 import {bad}")

    def test_each_method_lives_in_one_place(self):
        seen = {}
        for name, cls in list(MIXINS.items()) + [("hub", "Hub")]:
            node = next(n for n in _tree(name).body if isinstance(n, ast.ClassDef) and n.name == cls)
            for m in node.body:
                if isinstance(m, ast.FunctionDef):
                    self.assertNotIn(m.name, seen, f"{m.name} 同時在 {seen.get(m.name)} 和 {name}")
                    seen[m.name] = name
        for must, where in (("receive", "hub_receive"), ("update", "hub_update"), ("health", "hub_health"), ("view", "hub")):
            self.assertEqual(seen[must], where)

    def test_hub_is_still_one_class_from_outside(self):
        from yeephub import hub, hub_health, hub_receive, hub_update, hub_util
        for base in (hub_receive.ReceiveOps, hub_update.UpdateOps, hub_health.HealthOps):
            self.assertTrue(issubclass(hub.Hub, base))
        self.assertIs(hub.HubError, hub_util.HubError)
        for name in ("receive", "update", "health", "quick_check", "report_text", "feedback_text", "FAIL_BLOCKS", "RETRY_WAIT_S"):
            self.assertTrue(hasattr(hub.Hub, name), name)


class RulesDocTest(unittest.TestCase):
    """CLAUDE.md 只留原則（不超過 30 條），完整的 82 條在 docs/rules.md、編號不重複。"""

    def read(self, *parts):
        with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
            return f.read()

    def test_principles_stay_short(self):
        text = self.read("CLAUDE.md")
        part = text[text.index("## Yeep Hub 自己的規則"):text.index("## 架構")]
        nums = [int(n) for n in re.findall(r"^(\d+)\. ", part, re.M)]
        self.assertEqual(nums, list(range(1, len(nums) + 1)))
        self.assertLessEqual(len(nums), 30, "原則不超過 30 條：細節寫進 docs/rules.md")
        self.assertIn("docs/rules.md", part)
        self.assertLess(len(text.splitlines()), 200, "CLAUDE.md 每個對話都會讀：保持短")

    def test_full_rules_keep_their_numbers(self):
        nums = [int(n) for n in re.findall(r"^(\d+)\. ", self.read("docs", "rules.md"), re.M)]
        self.assertEqual(len(nums), len(set(nums)), "編號重複了")
        self.assertEqual(set(nums), set(range(1, max(nums) + 1)) - self.MISSING, "編號要連續（拿掉的寫進 MISSING 和 rules-archive.md）")
        self.assertGreaterEqual(max(nums), 82)

    MISSING = set()


if __name__ == "__main__":
    unittest.main()
