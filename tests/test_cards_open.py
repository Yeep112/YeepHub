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
        self.assertIn("安裝到", v["open_note"])
        with self.assertRaises(HubError) as e:
            hub.open("inspectr", opener=lambda *a: None)
        self.assertIn("開發資料夾", str(e.exception))
        issue = [i for i in hub.health() if i["app"] == "inspectr" and "啟動檔" in i["text"]]
        self.assertTrue(issue and "安裝到" in issue[0]["text"])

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
        self.assertIn("安裝到…", texts)
        opened = []
        self.win.open_app = lambda c: opened.append(c)
        card.on_open()
        self.assertEqual(opened, [])                               # 灰掉的按了沒反應，不會跳「打不開」

    def test_short_card_is_not_stretched_next_to_a_tall_one(self):
        win = self.win
        if win.columns() < 2:
            self.skipTest("這個螢幕只排得下一欄")
        self.gui._pump(self.root, 3)
        before = win.even_rows()
        rows = {}
        for aid, card in win.cards.items():
            if card.winfo_manager() == "grid":
                rows.setdefault((str(card.master), int(card.grid_info()["row"])), []).append(card)
        row = next(cards for cards in rows.values()
                   if len(cards) >= 2 and not {c.app["id"] for c in cards[:2]} & before)      # 本來差不多高的一列
        a, b = row[0], row[1]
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


if __name__ == "__main__":
    unittest.main()
