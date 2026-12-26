"""「改了什麼」（gui_notes.NotesDialog，v0.78.0）：一版一段，每一條先講重點、細節在下面；說明怎麼縮成一句（sources.brief、lead）。"""
import json
import os
import unittest
from unittest import mock

from yeephub import demo, sources

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

LONG = "開著「微分」「正規化」時，電阻、過剩電流、轉折點、指定位置切線這些功能以前會拿微分過的當成原本的去算，數字是錯的；現在先不套用"


class ShortTest(unittest.TestCase):
    """縮短的時候不能停在半句話、不能斷在括號或引號裡面。"""

    def test_brief(self):
        for text, want in (
                ("快速預覽：滑鼠停在小圖上，旁邊跳出大圖和一句話（「電阻在 7.2 K 附近掉到 0」），不用打開；按空白鍵也可以", "快速預覽：滑鼠停在小圖上，旁邊跳出大圖和一句話，不用打開"),
                ("背景在讀檔、擬合的時候畫圖也不會被拖慢（上一版反而變慢，最長停 1.2 秒；現在 0.2 秒）", "背景在讀檔、擬合的時候畫圖也不會被拖慢"),     # 以前會變成「背景在讀檔」
                ("開軟體快一倍：從按下去到看到視窗，1.8 → 0.9 秒", "開軟體快一倍"),                                                           # 冒號前面自己就說完了
                ("修正：處理流程的格子變少時下面留一塊空白；另外", "修正：處理流程的格子變少時下面留一塊空白"),
                (LONG, "開著「微分」「正規化」時，電阻、過剩電流、轉折點…"),
                ("新功能「正負對折（疊在一起：同一張）」：把負的那一半翻過來", "新功能「正負對折（疊在一起：同一張）」"),
                ("", ""), (None, "")):
            self.assertEqual(sources.brief(text, 36), want)

    def test_lead(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "lead_cases.json"), encoding="utf-8") as f:
            for text, want, short in json.load(f):                                            # 網站的 lead()、brief()（docs/app.js）用同一份：tests/site.test.js
                self.assertEqual(sources.lead(text), tuple(want))
                self.assertEqual(sources.brief(text, 36), short)
        self.assertEqual(sources.lead(None), ("", ""))
        first, rest = sources.lead(LONG)
        self.assertFalse(first.endswith("時"))                                                # 不停在「開著…時」
        self.assertTrue(LONG.startswith(first))
        for note in (LONG, "一" * 200, "（只有括號）", "：開頭就是冒號", "「沒有關起來的引號，後面還有", "a" * 90 + "，" + "b" * 90):      # 一個字都不能不見
            first, rest = sources.lead(note)
            keep = "".join(ch for ch in note if ch not in "，：。；（） ")
            self.assertEqual("".join(ch for ch in first + rest if ch not in "，：。；（） "), keep)

    def test_the_file_on_disk_stays_small(self):
        """每個軟體多存的那幾版不能讓狀態檔變很大。"""
        rel = {"version": "9.0.0", "notes": ["新"], "history": [{"version": f"8.{i}.0", "date": "2026-12-01", "notes": ["字" * 900] * 9} for i in range(60, 0, -1)]}
        _notes, older = sources._release_in(json.dumps(rel))
        self.assertLess(len(json.dumps(older, ensure_ascii=False)), 25000)


@unittest.skipUnless(HAVE_TK, "沒有 Tk")
class NotesTest(unittest.TestCase):
    def open(self, owner=True, home="wall"):
        from yeephub import gui, wallcheck
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=owner, home=home)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        wallcheck.sized(self.root, self.win, 1100, 760, at="+0+0")
        return self.win

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def text(self, dlg):
        self.gui._pump(self.root, 3)
        return "\n".join(self.gui._all_text(dlg.top))

    def test_waiting_versions(self):
        w = self.open()
        pend, _ = self.hub.store.get_cache("notebook", "pending")
        self.hub.store.put_cache("notebook", "pending", dict(pend, notes=[LONG, "修好閃退"]))
        w.refresh_cards()
        dlg = w.open_notes("notebook")
        said = self.text(dlg)
        self.assertEqual((dlg.kind, [v for v, _d, _n in dlg.vers]), ("receive", ["1.1.6", "1.1.5", "1.1.4"]))
        first, rest = sources.lead(LONG)
        for x in ("版一起收", "Notebook Launcher　v1.0.6 → v1.1.6", "v1.1.5", "12/12", first, rest, "修好閃退"):
            self.assertIn(x, said)
        self.assertTrue(dlg.go_btn.cget("text").startswith("收更新"))
        with mock.patch.object(w, "start_receive") as go:
            w.set_view_mode("fridge")                                                       # 開著的時候換過首頁：小視窗關掉，卡片是新的
            self.assertIsNone(w.notes_dlg)
            w.open_notes("notebook").go_btn.invoke()
            self.assertIs(go.call_args[0][0], w.cards["notebook"])
        self.assertIsNone(w.notes_dlg)
        dlg = w.open_notes("magictool")                                                     # 雲端還在跑：收更新會自己等，照樣能按
        self.assertFalse(dlg.go_btn.instate(["disabled"]))
        dlg = w.open_notes("magpie")                                                        # 雲端沒過：不能按，寫為什麼
        self.assertTrue(dlg.go_btn.instate(["disabled"]))
        self.assertIn("雲端測試沒有通過", dlg.go_btn.reason)
        self.assertIn("v1.1.4 多了什麼", self.text(dlg))
        w.set_theme("dark")                                                                 # 換顏色：主視窗重建，小視窗先關掉
        self.assertIsNone(w.notes_dlg)

    def test_updates_for_everyone_else(self):
        w = self.open(owner=False)
        pub, _ = self.hub.store.get_cache("magpie", "published")
        self.hub.store.put_cache("magpie", "published", dict(pub, history=[["1.0.0", "2026-12-01", ["能抓影片了"]], ["0.9.0", "", ["本來的"]]]))
        w.refresh_cards()
        row = next(r for r in w.side_rows()[2] if r.get("aid") == "magpie")
        self.assertTrue(row["text"].startswith("2 版一起換："))
        dlg = dict((b[0], b[3]) for b in row["btns"])["what"]()
        said = self.text(dlg)
        self.assertEqual(dlg.kind, "update")
        self.assertIn("能抓影片了", said)
        self.assertNotIn("本來的", said)
        self.assertEqual(dlg.go_btn.cget("text"), "更新")
        dlg.close()

    def test_one_version_on_its_own(self):
        """版本紀錄的「看全部」、指令面板找到的某一條：直接看那一版（v0.80.0）。"""
        w = self.open()
        pub, _ = self.hub.store.get_cache("magpie", "published")
        self.hub.store.put_cache("magpie", "published", dict(pub, history=[["1.0.0", "2026-12-01", ["可以抓影片了：貼上網址就好"]], ["0.9.0", "", ["本來的"]]]))
        w.refresh_cards()
        w.open_versions("released")
        self.gui._pump(self.root, 3)
        text = w.versions_dlg.txt.get("1.0", "end")
        self.assertIn("第一條說明", text)
        self.assertIn("・v1.0.0　可以抓影片了", text)                                            # 你裝的是 0.9.0：中間那版也列，只寫開頭
        self.assertNotIn("貼上網址就好", text)
        dlg = w.open_notes("magpie", "1.0.0")
        self.assertEqual((dlg.kind, [v for v, _d, _n in dlg.vers]), ("now", ["1.0.0"]))
        self.assertIn("貼上網址就好", self.text(dlg))
        self.assertIsNone(dlg.go_btn)                                                          # 只是看，沒有要收、要更新
        found = [x for x in w.palette_deep_items() if "可以抓影片了" in x["text"]]
        found[0]["run"]()
        self.assertEqual([v for v, _d, _n in w.notes_dlg.vers], ["1.0.0"])
        w.notes_dlg.close()
        w.versions_dlg.close()

    def test_tell_a_colleague(self):
        """「複製給同事」（v0.84.0）：一段貼得出去的話，只有公開的說明和網址；還沒發佈的、自己加的沒有。"""
        w = self.open()
        self.assertIsNone(w.open_notes("notebook").share_btn)                                  # 等你收的：大家還拿不到
        w.notes_dlg.close()
        demo.calm(self.hub)
        w.refresh_cards()
        dlg = w.open_notes("magictool")
        dlg.share_btn.invoke()
        text = self.root.clipboard_get()
        self.assertEqual(text.splitlines(), ["Magic Tool 更新到 v0.9.0", "・搜尋打想做的事就找得到", "・修好幾個小問題", "・停在小圖上就看得到大圖", "・按空白鍵也可以",
                                             "・樣品可以加照片", "完整說明和下載：https://yeep112.github.io/YeepHub/#app/magictool"])
        self.assertIn("已複製", dlg.share_btn.cget("text"))
        self.assertNotIn(self.d, text)
        dlg = w.open_notes("tallomi")
        dlg.share_btn.invoke()
        self.assertIn("https://yeep112.github.io/tallomi/", self.root.clipboard_get())          # 有自己的網站就給那一個
        self.assertNotIn("09:10", self.root.clipboard_get())                                    # 卡片上的數字不會跟著出去
        w.open_notes("yeephub").share_btn.invoke()
        self.assertTrue(self.root.clipboard_get().endswith("https://yeep112.github.io/YeepHub/"))
        app = dict(self.hub.app("magpie"))
        many = [("2.0.0", "", [f"第 {i} 件事" for i in range(9)])]
        self.assertIn("（還有 3 項）", self.gui.share_text(self.hub, app, many))
        w.notes_dlg.close()

    def test_twenty_versions_at_once(self):
        """很久沒收、或一個晚上疊了二十版（v0.85.0）：先列新的六版，前面的收成一行，點了才展開；字一樣不能被切掉。"""
        from yeephub.yeep_core import layoutcheck
        w = self.open()
        pend, _ = self.hub.store.get_cache("notebook", "pending")
        old = [[f"1.1.{i}", "2026-12-12", [f"第 {i} 版的重點：" + LONG]] for i in range(5, -1, -1)] + [[f"1.0.{i}", "2026-12-11", [f"更早的第 {i} 版"]] for i in range(15, 6, -1)]
        self.hub.store.put_cache("notebook", "pending", dict(pend, history=old))
        w.refresh_cards()
        dlg = w.open_notes("notebook")
        self.gui._pump(self.root, 5)
        self.assertEqual(len(dlg.vers), 16)
        head = next(x for x in dlg.inner.winfo_children() if "前面還有 10 版（v1.0.7 開始）" in " ".join(self.gui._all_text(x)))
        body = dlg._fold_bodies[0]
        self.assertFalse(body.winfo_ismapped())
        self.assertTrue(head.winfo_ismapped())
        body.flip()
        self.gui._pump(self.root, 6)
        self.assertTrue(body.winfo_ismapped())
        self.assertIn("更早的第 7 版", self.text(dlg))
        self.assertEqual(layoutcheck.audit(dlg.top, "二十版")[0], [])
        dlg.close()

    def test_keyboard_scrolls_long_notes(self):
        w = self.open()
        pend, _ = self.hub.store.get_cache("notebook", "pending")
        self.hub.store.put_cache("notebook", "pending", dict(pend, notes=[LONG] * 8))
        w.refresh_cards()
        dlg = w.open_notes("notebook")
        self.gui._pump(self.root, 5)
        event = mock.Mock(widget=dlg.top)
        self.assertEqual(dlg._key_scroll(event, 1.0), "break")
        self.assertGreater(dlg.canvas.yview()[0], 0.2)
        self.assertEqual(dlg._key_scroll(event, 0.0), "break")
        self.assertEqual(dlg.canvas.yview()[0], 0.0)
        self.assertIsNone(dlg._key_scroll(mock.Mock(widget=tk.Entry(dlg.top)), (2, "units")))   # 正在打字：不搶
        dlg.close()

    def test_updated_by_itself_while_you_were_away(self):
        """v0.83.0：自動更新裝好的，回來時上面寫一條、旁邊看得到多了什麼（以前說「卡片上有」，封面牆上沒有卡片）。"""
        w = self.open(owner=False)
        hub = self.hub
        demo.calm(hub)
        w.refresh_cards()
        hub.note_auto_updated("magictool", "0.9.0", ["搜尋打想做的事就找得到：打「量電阻」也可以", "第二條"])
        self.assertTrue(w.tell_auto_updated())
        self.assertEqual(w.notice_state["text"], "Magic Tool 自動更新到 v0.9.0 了：搜尋打想做的事就找得到。")
        say = {b[0]: b[1] for b in w.notice_state["buttons"]}
        self.assertEqual(list(say), ["多了什麼", "知道了"])
        say["多了什麼"]()
        self.gui._pump(self.root, 3)
        self.assertEqual(w.notes_dlg.aid, "magictool")
        self.assertIsNone(w.notice_state)
        w.notes_dlg.close()
        self.assertEqual(w.tell_auto_updated(), [])                                            # 只說一次
        for aid in ("magictool", "magpie", "inspectr", "notebook", "daybook"):
            hub.note_auto_updated(aid, "0.9.0", ["好了"])
        w.tell_auto_updated()
        self.assertIn("等 5 個", w.notice_state["text"])
        self.assertEqual([b[0] for b in w.notice_state["buttons"]], ["Magic Tool", "Magpie", "Inspectr", "知道了"])
        w.notice_state["buttons"][-1][1]()
        self.assertIsNone(w.notice_state)

    def test_nothing_written_opens_the_card(self):
        w = self.open(owner=False)
        self.hub.store.put_cache("magpie", "published", {"version": "0.9.0", "notes": []})
        w.refresh_cards()
        self.assertIsNone(w.open_notes("magpie"))
        self.assertEqual(w.side_aid, "magpie")

    def test_same_in_the_card_layouts(self):
        w = self.open(home="cards")
        card = w.cards["notebook"]
        card.toggle_owner_notes()
        self.gui._pump(self.root, 4)
        said = "\n".join(self.gui._all_text(card.body))
        self.assertIn("3 版一起收，收一次就好", said)
        self.assertIn("看全部…", said)
        dlg = w.open_notes("notebook")
        self.assertEqual(dlg.kind, "receive")
        dlg.close()

    def test_words_always_fit(self):
        """字多、視窗窄、放大的螢幕：都不能被切掉。"""
        from yeephub.yeep_core import layoutcheck
        w = self.open()
        pend, _ = self.hub.store.get_cache("notebook", "pending")
        self.hub.store.put_cache("notebook", "pending", dict(pend, notes=[LONG] * 6, history=[["1.1.5", "2026-12-12", [LONG, "Curie–Weiss：θ 的誤差比數值還大時不寫"]]]))
        w.refresh_cards()
        dlg = w.open_notes("notebook")
        self.gui._pump(self.root, 5)
        tall = dlg.top.winfo_height()
        self.assertGreater(tall, 600)
        for size in ("660x640", "400x420", "900x700"):
            dlg.top.geometry(size)
            self.gui._pump(self.root, 6)
            found, _n = layoutcheck.audit(dlg.top, size)
            self.assertEqual(found, [])
        dlg.close()
        self.hub.store.section("ui").pop("geo_notes_dlg", None)
        dlg = w.open_notes("yeephub")                                                       # 只有三條短的：視窗矮一點，全部看得到、不用捲
        self.gui._pump(self.root, 5)
        self.assertLess(dlg.top.winfo_height(), tall - 80)
        self.assertEqual(dlg.canvas.yview(), (0.0, 1.0))
        self.assertEqual(layoutcheck.audit(dlg.top, "短的")[0], [])
        w.remember_in_demo = True
        dlg.close()
        dlg = w.open_notes("notebook")                                                      # 縮矮的高度沒有記下來：說明多的照樣開那麼高
        self.gui._pump(self.root, 5)
        self.assertGreater(dlg.top.winfo_height(), tall - 40)
        dlg.close()


if __name__ == "__main__":
    unittest.main()
