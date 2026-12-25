"""卡片的「開啟」（v0.41.0）：開發資料夾只有原始碼時從裝好的那一份開；打不開就先灰掉、寫原因。同一列的卡片高度。"""
import os
import unittest

from tests.helpers import write
from yeephub import demo
from yeephub.hub_util import HubError

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAVE_TK = True
except Exception:  # noqa: BLE001
    HAVE_TK = False

SRC = 'VERSION = "1.6.1"\n'


def source_only(hub, d, installed=True, chosen=False):
    """把 Inspectr 弄成使用者電腦上的樣子：開發資料夾只有原始碼（沒有 exe），發佈版裝（或沒裝）在平常的位置。"""
    dev = os.path.join(d, "dev", "inspectr-launcher")
    inst = os.path.join(d, "Programs", "Inspectr")
    write(os.path.join(dev, ".git", "HEAD"), "ref: refs/heads/main\n")
    write(os.path.join(dev, "inspectr_launcher.py"), SRC)
    if installed:
        write(os.path.join(inst, "inspectr_launcher.py"), SRC)
        write(os.path.join(inst, "Inspectr.exe"), "MZ")
    app = next(a for a in hub.cfg["apps"] if a["id"] == "inspectr")
    app["install"]["default_dirs"] = [inst]
    hub.owners["inspectr"] = dict(hub.owners.get("inspectr") or {}, clone=dev)
    hub.store.section("dirs").pop("inspectr", None)
    if chosen:
        hub.set_folder("inspectr", dev)
    return dev, inst


class LaunchFolderTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.d = demo.make(owner_mode=True)

    def tearDown(self):
        demo.cleanup(self.d)

    def test_card_uses_the_copy_that_can_open(self):
        hub = self.hub
        dev, inst = source_only(hub, self.d)
        app = hub.app("inspectr")
        self.assertEqual(hub.folder(app), inst)                  # 兩邊都「裝了」：有啟動檔的那一份
        self.assertEqual(hub.launch_folder(app), inst)
        self.assertEqual(hub.owners["inspectr"]["clone"], dev)   # 收更新照舊用開發資料夾
        v = hub.view(app)
        self.assertTrue(v["can_open"])
        self.assertEqual(v["open_note"], "")
        self.assertFalse(v["dev_folder"])

    def test_finding_apps_does_not_swap_between_two_copies(self):
        """安裝的一份和開發資料夾都有 yeep.json：每次打開都找一次，不能輪流換（v0.50.0；使用者電腦的 Inspectr 一次開得了、一次開不了）。"""
        import json
        hub = self.hub
        dev, inst = source_only(hub, self.d)
        for folder in (dev, inst):
            with open(os.path.join(folder, "yeep.json"), "w", encoding="utf-8") as f:
                json.dump({"yeep": 1, "id": "inspectr", "name": "Inspectr", "launch": ["Inspectr.exe"]}, f)
        roots = sorted({os.path.dirname(dev), os.path.dirname(inst)})
        same = lambda a, b: self.assertEqual(os.path.normcase(os.path.abspath(a)), os.path.normcase(os.path.abspath(b)))  # noqa: E731
        hub.set_folder("inspectr", dev)                              # 上次被換到打不開的那一份：找一次就換回來
        for _ in range(3):
            hub.discover(roots=roots)
            same(hub.folder(hub.app("inspectr")), inst)
        n = sum(1 for e in hub.events() if e["kind"] == "folder" and e.get("app") == "inspectr")
        self.assertLessEqual(n, 1)                                   # 也不會每次都記一筆

    def test_chosen_dev_folder_still_opens_from_the_installed_copy(self):
        hub = self.hub
        dev, inst = source_only(hub, self.d, chosen=True)
        app = hub.app("inspectr")
        self.assertEqual(hub.folder(app), dev)                   # 你選的資料夾不改
        self.assertEqual(hub.launch_folder(app), inst)
        used = []
        res = hub.open("inspectr", opener=lambda path, folder: used.append((path, folder)))
        self.assertEqual(res["used"], "Inspectr.exe")
        self.assertEqual(used, [(os.path.join(inst, "Inspectr.exe"), inst)])
        self.assertTrue(hub.view(app)["can_open"])

    def test_source_only_says_why_before_you_click(self):
        hub = self.hub
        dev, _inst = source_only(hub, self.d, installed=False)
        app = hub.app("inspectr")
        self.assertEqual(hub.folder(app), dev)
        self.assertIsNone(hub.launch_folder(app))
        v = hub.view(app)
        self.assertTrue(v["is_installed"])
        self.assertFalse(v["can_open"])
        self.assertIn("開發資料夾", v["open_note"])
        self.assertIn("安裝發佈版", v["open_note"])
        with self.assertRaises(HubError) as e:
            hub.open("inspectr", opener=lambda *a: None)
        self.assertIn("開發資料夾", str(e.exception))
        issue = [i for i in hub.health() if i["app"] == "inspectr" and "啟動檔" in i["text"]]
        self.assertTrue(issue and "安裝發佈版" in issue[0]["text"])

    def test_installed_by_yeep_hub_elsewhere_is_found(self):
        hub = self.hub
        dev, _inst = source_only(hub, self.d, installed=False, chosen=True)
        other = os.path.join(self.d, "elsewhere", "Inspectr")
        write(os.path.join(other, "Inspectr.exe"), "MZ")
        hub.store.section("installed")["inspectr"] = {"version": "1.6.1", "folder": other}
        self.assertEqual(hub.launch_folder(hub.app("inspectr")), other)

    def test_other_apps_unchanged(self):
        hub = self.hub
        for app in hub.apps(include_hub=False):
            v = hub.view(app)
            if v["is_installed"]:
                self.assertTrue(v["can_open"], app["id"])
                self.assertEqual(hub.launch_folder(app), hub.folder(app), app["id"])


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class CardTest(unittest.TestCase):
    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=True)
        self.dev, _ = source_only(self.hub, self.d, installed=False)
        self.root = tk.Tk()
        self.root.geometry("1500x900")
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 5)

    def tearDown(self):
        if not self.win._closed:
            self.win.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        demo.cleanup(self.d)

    def test_open_is_greyed_with_reason_and_install_is_offered(self):
        card = self.win.cards["inspectr"]
        self.assertTrue(card.open_btn.instate(["disabled"]))
        self.assertIn("開發資料夾", card.open_btn.reason)
        texts = [w.cget("text") for w in self.gui._descendants(card.actions) if isinstance(w, self.gui.Btn)]
        self.assertIn("安裝發佈版", texts)
        self.assertNotIn("安裝到…", texts)                           # 要選別的位置：在「⋯ 更多」
        self.assertIn("安裝發佈版到別的資料夾…", [t for t, _fn in card.all_more_items()])
        opened = []
        self.win.open_app = lambda c: opened.append(c)
        card.on_open()
        self.assertEqual(opened, [])                               # 灰掉的按了沒反應，不會跳「打不開」

    def test_install_release_goes_to_the_usual_place_in_one_click(self):
        win, hub = self.win, self.hub
        card = win.cards["inspectr"]
        inst = os.path.join(self.d, "Programs", "Inspectr")
        self.assertEqual(hub.default_install_folder(hub.app("inspectr")), inst)
        started = []
        win.start_update = lambda c, folder=None, new=False: started.append((c.app["id"], folder, new))
        self.assertEqual(card.on_install_default(), inst)
        self.assertEqual(started, [("inspectr", inst, True)])
        os.makedirs(inst)
        with open(os.path.join(inst, "別人的檔案.txt"), "w", encoding="utf-8") as f:
            f.write("x")
        self.assertIsNone(hub.default_install_folder(hub.app("inspectr")))      # 那裡已經有別的東西：不蓋，改成讓你選
        asked = []
        card.on_install_new = lambda: asked.append(1)
        card.on_install_default()
        self.assertEqual(asked, [1])
        app = next(a for a in hub.cfg["apps"] if a["id"] == "inspectr")
        app["install"]["default_dirs"] = [self.dev]
        self.assertIsNone(hub.default_install_folder(hub.app("inspectr")))      # 不會裝進開發資料夾

    def test_owner_card_shows_both_folders_when_they_differ(self):
        win, hub = self.win, self.hub
        inst = os.path.join(self.d, "Programs", "Inspectr")
        write(os.path.join(inst, "inspectr_launcher.py"), SRC)
        write(os.path.join(inst, "Inspectr.exe"), "MZ")
        win.refresh_cards()
        self.gui._pump(self.root, 2)
        card = win.cards["inspectr"]
        # v0.61.0：路徑不寫在卡片上了（每張佔兩行、平常用不到），在「⋯ 更多」裡，兩個不一樣時兩個都有
        text = "\n".join(str(w.cget("text")) for w in self.gui._descendants(card) if w.winfo_class() == "Label")
        self.assertNotIn(self.d, text)
        menu = [it[0] for it in card.more_items() if it and it[0] != "sub"]
        self.assertIn(f"打開資料夾（{hub.display_folder(inst)}）", menu)
        self.assertIn(f"打開收更新用的資料夾（{hub.display_folder(self.dev)}）", menu)
        hub.owners["inspectr"]["clone"] = inst                        # 同一個資料夾：照舊只寫一個
        win.refresh_cards()
        self.gui._pump(self.root, 2)
        menu = [it[0] for it in win.cards["inspectr"].more_items() if it and it[0] != "sub"]
        self.assertFalse([m for m in menu if "收更新用" in m])

    def test_short_card_is_not_stretched_next_to_a_tall_one(self):
        win = self.win
        self.gui._pump(self.root, 3)
        # 不靠視窗剛好排成幾欄（雲端 Linux 有時還是一欄）：挑同一個分組裡的兩張卡片，自己把它們放在同一列
        groups = {}
        for card in win.cards.values():
            if card.winfo_manager() == "grid":
                groups.setdefault(str(card.master), []).append(card)
        two = next((cards[:2] for cards in groups.values() if len(cards) >= 2), None)
        self.assertIsNotNone(two, "示範資料裡要有一個分組有兩個以上的軟體")
        two[0].grid_configure(row=90, column=0)
        two[1].grid_configure(row=90, column=1)
        self.root.update_idletasks()
        row = sorted(two, key=lambda c: -c.winfo_reqheight())
        a, b = row[0], row[1]                                      # a 是這一列最高的
        # 字型、螢幕不同時卡片本來差多少不一定（雲端 Linux 就沒有「剛好差不多高」的一列）：把門檻設成「現在的差距再多一點」
        gap = a.winfo_reqheight() - b.winfo_reqheight()
        win.ROW_SLACK = int((gap + 60) / win.ui_scale()) + 1
        self.assertNotIn(b.app["id"], win.even_rows())
        for i in range(30):                                        # 讓 a 變得很高（像字很多的卡片）
            tk.Label(a.body, text=f"第 {i} 行").grid(row=100 + i, column=0, sticky="w")
        self.root.update_idletasks()
        short = win.even_rows()
        self.assertIn(b.app["id"], short)
        self.assertEqual(set(str(b.grid_info()["sticky"])), set("new"))
        self.assertEqual(set(str(a.grid_info()["sticky"])), set("nsew"))
        self.root.update_idletasks()
        self.assertLess(b.winfo_height(), a.winfo_height() - win.ROW_SLACK // 2)    # 沒有被拉成一樣高
        for w in a.body.grid_slaves():
            if int(w.grid_info()["row"]) >= 100:
                w.destroy()
        self.root.update_idletasks()
        self.assertNotIn(b.app["id"], win.even_rows())             # 差不多高：照舊拉齊，按鈕對得齊
        self.assertEqual(set(str(b.grid_info()["sticky"])), set("nsew"))


@unittest.skipUnless(HAVE_TK, "沒有 tkinter")
class OpeningTest(unittest.TestCase):
    """按了「開啟」：按鈕直接寫「打開中…」，視窗還沒出現的那幾秒不會開兩次（v0.53.0）。"""

    def setUp(self):
        from yeephub import gui
        self.gui = gui
        self.hub, self.d = demo.make(owner_mode=False)
        self.root = tk.Tk()
        self.win = gui.HubWindow(self.root, self.hub)
        gui._pump(self.root, 3)
        self.opened = []
        self.hub.apply_staged = lambda aid, progress=None: None
        self.hub.open = lambda aid, **k: (self.opened.append(aid), {"proc": None, "log": None})[1]
        self.jobs = []
        self.win.run_bg = lambda card, fn, done, text="": (card.set_busy(True, text), self.jobs.append((card, fn, done)))

    def tearDown(self):
        self.win.close()
        self.root.destroy()
        demo.cleanup(self.d)

    def finish(self, err=None):
        card, fn, done = self.jobs.pop()
        res = None if err else fn()
        card.set_busy(False)
        done(card, res, err)

    def test_button_says_opening_and_second_click_does_nothing(self):
        win = self.win
        card = win.cards["magpie"]
        card.open_btn.invoke()
        self.assertEqual(card.open_btn.cget("text"), "打開中…")
        self.assertTrue(card.open_btn.instate(["disabled"]))
        self.finish()
        self.assertEqual(self.opened, ["magpie"])
        self.assertEqual(card.open_btn.cget("text"), "打開中…")          # 叫起來了、視窗還沒出現：還是寫著
        card.on_open()
        win.dock_open("magpie")
        win.open_app(card)
        self.assertEqual((self.opened, self.jobs), (["magpie"], []))
        win._opened("magpie")
        self.assertIn("開啟", card.open_btn.cget("text"))
        self.assertFalse(card.open_btn.instate(["disabled"]))
        self.assertLessEqual(win.OPENING_MS, 10000)

    def test_failure_gives_the_button_back(self):
        card = self.win.cards["magpie"]
        card.open_btn.invoke()
        self.finish(err=OSError("找不到檔案"))
        self.assertFalse(card.opening)
        self.assertFalse(card.open_btn.instate(["disabled"]))
        self.assertIn("打不開", card.msg.cget("text"))

    def test_look_changed_while_opening(self):
        self.win.cards["magpie"].open_btn.invoke()
        self.finish()
        self.win.set_theme("dark")
        self.win._opened("magpie")                                       # 卡片是新的：不出錯、可以再按
        self.assertFalse(self.win.cards["magpie"].opening)


if __name__ == "__main__":
    unittest.main()
