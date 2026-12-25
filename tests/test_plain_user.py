"""沒有技術背景的人看到的畫面（v0.52.0，使用者 2026-12-24）：字看得懂、按鈕找得到、不出現用不到的東西。"""
import unittest
from unittest import mock

from yeephub import demo

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False


def flat(items):
    out = []
    for it in items:
        if it is not None:
            out += [it[1]] + flat(it[2]) if it[0] == "sub" else [it[0]]
    return out


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class _WinCase(unittest.TestCase):
    OWNER = False

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=self.OWNER)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 4)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def texts(self, w):
        return [str(x.cget("text")) for x in self.gui._descendants(w) if x.winfo_class() == "Label" and x.cget("text")]

    def buttons(self, card):
        return [b.cget("text") for b in card.actions.items if b.cget("text")]


class PlainUserTest(_WinCase):
    def test_installed_card_has_two_buttons_and_no_path(self):
        for card in self.win.cards.values():
            if card.app.get("role") == "hub":
                continue
            self.assertEqual(self.buttons(card), ["▶ 開啟", "⋯ 更多"], card.app["id"])
            self.assertFalse([t for t in self.texts(card) if self.d in t], card.app["id"])          # 不寫資料夾路徑
            self.assertNotIn("免安裝版", " ".join(self.texts(card)))                                 # 裝好了就不用再看怎麼裝

    def test_not_installed_card_leads_with_install(self):
        card = self.win.cards["magpie"]
        card.refresh(dict(card.v, is_installed=False, installed=None, update=False))
        self.assertEqual(self.buttons(card)[0], "安裝")
        self.assertIsNone(card.open_btn)                                                          # 沒有一顆灰的「開啟」
        self.assertIn("安裝到別的地方…", [t for t, _f in card.all_more_items()])
        with mock.patch.object(card, "on_install_new") as ask, mock.patch.object(self.win, "start_update") as go, \
                mock.patch.object(self.hub, "default_install_folder", return_value=self.d + "/x"):
            card.on_install_default()
        ask.assert_not_called()                                                                    # 不用先選資料夾
        go.assert_called_once()

    def test_everyday_words(self):
        """首頁、設定看不到只有寫程式的人才懂的字（「⋯」→「進階」裡可以有）。"""
        w = self.win
        dlg = w.open_settings()
        words = " ".join(self.texts(w.root)) + " ".join(self.texts(dlg.top))
        for bad in ("分支", "pending", "yeep.json", "開發資料夾", "worklog", "收更新"):
            self.assertNotIn(bad, words)
        dlg.close()

    def test_header_has_no_ai_button_until_used(self):
        w = self.win
        self.assertNotIn(w.ai_btn, w.hdr_btns)
        self.assertTrue(any("AI 連線" in t for t in flat(w.menu_items())))                          # 選單裡還在
        w.ai = object()
        try:
            w._ai_refresh_ui()
            self.assertIn(w.ai_btn, w.hdr_btns)
        finally:
            w.ai = None

    def test_menu_is_short_and_complete(self):
        items = self.win.menu_items()
        top = [it for it in items if it]
        self.assertLessEqual(len(top), 15)
        self.assertEqual([it[1] for it in top if it[0] == "sub" and it[1] in self.win.MENU_GROUPS], list(self.win.MENU_GROUPS))
        self.assertEqual(sorted(t for t in flat(items) if t not in self.win.MENU_GROUPS), sorted(flat(self.win.settings_items())))
        for card in self.win.cards.values():
            self.assertLessEqual(len([it for it in card.more_items() if it]), 10, card.app["id"])

    def test_open_failure_says_what_to_do(self):
        card = self.win.cards["magpie"]
        card.fail = {"code": 1, "tail": "Traceback (most recent call last): ModuleNotFoundError: No module named 'x'"}
        card.refresh(card.v)
        words = " ".join(self.texts(card))
        self.assertNotIn("Traceback", words)
        self.assertIn("傳給作者", words)
        self.assertIn("看紀錄", words)

    def test_health_has_no_dead_button(self):
        dlg = self.win.open_health()
        self.assertEqual(dlg.fix_btn in dlg.foot.items, bool(dlg.auto_fixable()))
        dlg.close()

    def test_first_install_says_what_to_do_next(self):
        w, card = self.win, self.win.cards["magpie"]
        with mock.patch.object(self.hub, "preflight", return_value={"ok": True, "running": False, "problems": []}), \
                mock.patch.object(self.hub, "update", return_value={"version": "1.0.4", "files": 3}):
            w.run_bg = lambda c, fn, cb, text=None: cb(c, fn(), None)
            w.start_update(card, folder=self.d + "/x", new=True)
        self.assertIn("裝好了", card.msg.cget("text"))
        self.assertIn("開啟", card.msg.cget("text"))
        self.assertNotIn("個檔案", card.msg.cget("text"))


class LooksTest(_WinCase):
    """「外觀」：選之前就看得到樣子。"""

    def test_pick_and_keep_open(self):
        w = self.win
        dlg = w.on_looks()
        self.assertEqual(set(dlg.tiles), {"auto"} | {k for k, _n in self.gui.THEME_ORDER})
        self.assertIs(w.on_looks(), dlg)                             # 再按一次不會開兩個
        dlg.pick("dark" if w.theme_pref != "dark" else "light")
        self.assertIsNot(w.looks_dlg, dlg)
        self.assertTrue(w.looks_dlg.top.winfo_exists())              # 換了還留著，可以再換
        w.looks_dlg.close()
        self.assertIsNone(w.looks_dlg)

    def test_settings_still_opens_after_changing_look(self):
        """設定開著時換外觀，主視窗重畫會把設定一起拆掉；以前再按「設定」就沒反應。"""
        w = self.win
        w.open_settings()
        w.set_theme("dark")
        self.assertIsNone(w.settings_dlg)
        dlg = w.open_settings()
        self.assertTrue(dlg.top.winfo_exists())
        dlg.close()


class RestartTest(_WinCase):
    """收完 Yeep Hub 自己的新版：最上面提醒重新打開（v0.52.0）。"""

    def test_notice_and_restart(self):
        w = self.win
        with mock.patch.object(self.gui, "_disk_version", return_value="99.0.0"):
            self.assertTrue(w.check_outdated())
            self.assertIn("重新打開", w.notice_state["text"])
            texts = [b[0] for b in w.notice_state["buttons"]]
            self.assertEqual(texts, ["⟳ 重新打開", "稍後"])
            card = w.cards["yeephub"]
            card.busy = True                                         # 正在收自己：檔案可能會換回去，先不說
            self.assertFalse(w.check_outdated())
            self.assertIsNone(w.notice_state)
            card.busy = False
            w.set_notice("別的提醒")
            self.assertFalse(w.check_outdated())                     # 不蓋掉別的提醒
            w.set_notice(None)
            self.assertTrue(w.check_outdated())
            w._restart_not_now()
            self.assertIsNone(w.notice_state)
            self.assertFalse(w.check_outdated())                     # 按了稍後：這一版不再吵
            other = w.cards["magpie"]
            other.busy = True
            started = []
            self.assertFalse(w.restart_now(spawn=lambda: started.append(1)))     # 有東西在跑：不重開
            other.busy = False
            quit_ = []
            w.on_quit = lambda: quit_.append(1)
            self.assertTrue(w.restart_now(spawn=lambda: started.append(list(quit_))))
            self.assertEqual(started, [[1]])                         # 先放掉「只開一個」才開新的
            self.assertTrue(w._closed)


class OwnerTest(_WinCase):
    """擁有者看到的還是有版本號、路徑和 AI 連線。"""
    OWNER = True

    def test_owner_still_sees_details(self):
        self.assertIn(self.win.ai_btn, self.win.hdr_btns)
        self.assertIn("有新版 v1.0.4", self.texts(self.win.cards["magpie"]))
        card = self.win.cards["magpie"]
        self.assertFalse([t for t in self.texts(card) if self.d in t])                 # v0.61.0：路徑收進「⋯ 更多」
        self.assertTrue([it[0] for it in card.more_items() if it and it[0] != "sub" and self.d in it[0]])


if __name__ == "__main__":
    unittest.main()
