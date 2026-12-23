"""回報問題、提建議（v0.40.0）：只帶版本和作業系統，不帶路徑；Yeep Hub 自己不送任何東西。"""
import os
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


class FeedbackTextTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)

    def tearDown(self):
        demo.cleanup(self.d)

    def test_text_has_versions_and_no_paths(self):
        hub = self.hub
        text = hub.feedback_text()
        from yeephub import __version__
        self.assertIn(f"v{__version__}", text)
        self.assertIn("Python ", text)
        for app in hub.apps(include_hub=False):
            if (app.get("published") or {}).get("kind") != "local":
                self.assertIn(app["name"], text)
            folder = hub.folder(app)
            if folder:
                self.assertNotIn(folder, text)                       # 資料夾路徑不放
        self.assertNotIn(self.d, text)
        self.assertNotIn(os.path.expanduser("~"), text)
        self.assertLessEqual(len(text), hub.FEEDBACK_MAX)

    def test_url_is_the_hub_repo_issue_page_with_the_text(self):
        hub = self.hub
        url = hub.feedback_url("樣品 P038 打不開 & 其他=1")
        u = urlparse(url)
        self.assertEqual((u.scheme, u.netloc, u.path), ("https", "github.com", "/Yeep112/YeepHub/issues/new"))
        self.assertEqual(parse_qs(u.query)["body"], ["樣品 P038 打不開 & 其他=1"])
        self.assertLessEqual(len(parse_qs(urlparse(hub.feedback_url("x" * 9000)).query)["body"][0]), hub.FEEDBACK_MAX)
        hub.cfg["hub"]["repo"] = "不是 repo/../x?"
        self.assertEqual(hub.feedback_url("a"), "")                      # 看不懂的 repo：不組網址


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class FeedbackWindowTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 3)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_menu_opens_browser_and_copies(self):
        win = self.win
        self.assertTrue(any(isinstance(i, tuple) and i[0].startswith("回報問題") and i[1] == win.send_feedback
                            for i in win.settings_items()))
        said = []
        win.show_flash = lambda text, *a, **k: said.append(text)
        self.hub._offline_mode = False
        with mock.patch.object(self.gui.webbrowser, "open") as op:
            url = win.send_feedback()
        op.assert_called_once_with(url)
        self.assertTrue(url.startswith("https://github.com/Yeep112/YeepHub/issues/new?body="))
        self.assertEqual(self.root.clipboard_get(), self.hub.feedback_text())
        self.assertIn("送出前", said[-1])

    def test_offline_mode_only_copies(self):
        win = self.win
        said = []
        win.show_flash = lambda text, *a, **k: said.append(text)
        self.hub._offline_mode = True
        with mock.patch.object(self.gui.webbrowser, "open") as op:
            self.assertIsNone(win.send_feedback())
        op.assert_not_called()
        self.assertIn("離線模式", said[-1])
        self.assertEqual(self.root.clipboard_get(), self.hub.feedback_text())


if __name__ == "__main__":
    unittest.main()
