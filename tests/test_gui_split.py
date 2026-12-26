"""gui.py 拆檔（v0.33.0）：gui_base ← gui_preview ← gui_dialogs ← gui_progress ← gui_ai ← gui_welcome ← gui_notes ← gui_coverpick ← gui_cards ← gui_wall ← gui_fridge ← gui，只能往左 import；對外照舊用 yeephub.gui。"""
import ast
import os
import unittest
from unittest import mock

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "yeephub")
PARTS = ["gui_base", "gui_preview", "gui_dialogs", "gui_progress", "gui_ai", "gui_welcome", "gui_notes", "gui_coverpick", "gui_cards", "gui_wall", "gui_fridge"]
# v0.36.0 三個、v0.37.0 再兩個、v0.67.0 封面牆：HubWindow 的 mixin，彼此不 import
MIXINS = ["gui_win_receive", "gui_win_background", "gui_win_menu", "gui_win_layout", "gui_win_keys", "gui_win_wall"]
ORDER = PARTS + MIXINS + ["gui"]


def imports_of(name):
    with open(os.path.join(HERE, name + ".py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.level == 1:
            out |= {n.module} if n.module else {a.name for a in n.names}
    return {m for m in out if m in ORDER}


class SplitTest(unittest.TestCase):
    def test_parts_only_import_lower_layers(self):
        for i, name in enumerate(ORDER[:-1]):
            allowed = set(PARTS) if name in MIXINS else set(ORDER[:i])
            self.assertLessEqual(imports_of(name), allowed, name)

    def test_window_is_built_from_mixins(self):
        from yeephub import gui, gui_win_background, gui_win_keys, gui_win_layout, gui_win_menu, gui_win_receive, gui_win_wall
        for base in (gui_win_receive.ReceiveMixin, gui_win_background.BackgroundMixin, gui_win_menu.MenuMixin,
                     gui_win_layout.LayoutMixin, gui_win_keys.KeysMixin, gui_win_wall.WallMixin):
            self.assertTrue(issubclass(gui.HubWindow, base), base.__name__)
        self.assertIs(gui.Palette, gui_win_keys.Palette)
        for name in ("start_receive", "tell_news", "settings_items", "refresh_cards", "on_key", "draw_dock", "layout", "wall_open"):
            self.assertTrue(callable(getattr(gui.HubWindow, name)), name)
        seen = {}
        for cls in gui.HubWindow.__mro__[:-1]:              # 同一個方法不能在兩個地方都有（搬的時候漏刪）
            for k, v in vars(cls).items():
                if callable(v) and not k.startswith("__"):
                    self.assertNotIn(k, seen, f"{k}: {cls.__name__} 和 {seen.get(k)}")
                    seen[k] = cls.__name__

    def test_facade_keeps_every_name_and_patches_reach_the_parts(self):
        from yeephub import gui, gui_ai, gui_base, gui_cards, gui_coverpick, gui_dialogs, gui_fridge, gui_notes, gui_preview, gui_progress, gui_wall, gui_welcome
        for mod in (gui_base, gui_preview, gui_dialogs, gui_progress, gui_ai, gui_welcome, gui_notes, gui_coverpick, gui_cards, gui_wall, gui_fridge):
            for n in mod.__all__:
                self.assertIs(getattr(gui, n), getattr(mod, n), n)       # 以前在 gui 的名字都還在
        orig = gui_base.open_path
        with mock.patch.object(gui, "open_path") as fake:                # 測試一直是這樣換的
            self.assertIs(gui_dialogs.open_path, fake)
            self.assertIs(gui_cards.open_path, fake)
            self.assertIs(gui_base.open_path, fake)
        self.assertIs(gui_cards.open_path, orig)
        self.assertIs(gui.open_path, orig)

    def test_no_file_is_huge_again(self):
        for name in ORDER[:-1]:
            with open(os.path.join(HERE, name + ".py"), encoding="utf-8") as f:
                self.assertLess(sum(1 for _ in f), 2500, name)


if __name__ == "__main__":
    unittest.main()
