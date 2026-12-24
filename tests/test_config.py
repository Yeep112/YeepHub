import copy
import json
import os
import unittest

from yeephub import config


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load()

    def test_real_apps_json_is_valid(self):
        config.validate(self.cfg)
        ids = [a["id"] for a in config.apps(self.cfg)]
        # 新的加在最後（示範資料照順序排狀態）：前面這幾個的順序不能變，後面加幾個都可以（v0.44.0）
        first = ["yeephub", "tallomi", "magictool", "lowtempanalysis", "magpie", "inspectr", "notebook", "daybook"]
        self.assertEqual(ids[:len(first)], first)

    def test_name_lives_in_one_place(self):
        """改名只要改 apps.json 的 hub.name：程式碼和網站都不寫死名字。"""
        self.assertEqual(config.hub_name(self.cfg), self.cfg["hub"]["name"])
        root = config.ROOT
        for rel in ("yeephub/gui.py", "yeephub/hub.py", "docs/app.js"):
            with open(os.path.join(root, rel), encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn('title("Yeep Hub', text, rel)

    def test_daybook_entry(self):
        """v0.43.0：Daybook（每天的待辦、實驗日誌、記事本）。手機版＋電腦版；資料不在程式資料夾，所以更新時沒有要保留的資料檔。"""
        d = config.find(self.cfg, "daybook")
        self.assertEqual([e["label"] for e in d["entries"]], ["先玩示範", "Windows 免安裝版", "手機版", "Mac、已經有 Python 的電腦"])
        self.assertTrue(all(e["url"].startswith(("https://yeep112.github.io/Daybook/", "https://github.com/Yeep112/Daybook/releases/")) for e in d["entries"][:3]))
        self.assertEqual(d["entries"][3]["download"], "main_zip")
        self.assertEqual((d["group"], d["color"], d["repo"]), ("life", "#d8455f", "Yeep112/Daybook"))
        self.assertEqual(d["accepts"], ["date", "sample", "tag", "view"])
        self.assertEqual(d["install"]["launch"], ["Daybook.pyw"])
        self.assertEqual(d["install"]["preserve"], [".git", "__pycache__"])
        self.assertEqual((d["owner"]["clone"], d["owner"]["receive"]), ("D:\\Daybook", "收更新.bat"))
        self.assertNotIn("receive_asks", d["owner"])                       # 它的收更新不問問題：可以在背景收
        self.assertNotIn("signing_key", d["owner"])
        for rel in (d["icon"], d["screenshot"]):
            self.assertTrue(os.path.isfile(os.path.join(config.ROOT, "docs", rel)), rel)

    def test_magpie_has_two_entries_and_disclaimer(self):
        m = config.find(self.cfg, "magpie")
        self.assertEqual([e["label"] for e in m["entries"]], ["iPhone 捷徑", "電腦版"])
        self.assertIn("著作權", m["disclaimer"])
        self.assertIn("使用者自行負責", m["disclaimer"])

    def test_launchers_are_unofficial_and_say_what_to_install(self):
        for aid, need in (("inspectr", "plottr"), ("notebook", "Jupyter")):
            a = config.find(self.cfg, aid)
            self.assertTrue(a.get("unofficial"))
            self.assertIn(need, a["requires"])

    def test_tallomi_links_to_its_website(self):
        t = config.find(self.cfg, "tallomi")
        self.assertEqual(t["published"]["kind"], "tallomi_manifest")
        self.assertTrue(t["published"]["website"].startswith("https://"))

    def test_validation_errors(self):
        bad = copy.deepcopy(self.cfg)
        bad["apps"].append(copy.deepcopy(bad["apps"][1]))
        with self.assertRaises(config.ConfigError):
            config.validate(bad)
        bad = copy.deepcopy(self.cfg)
        bad["apps"][2]["published"]["kind"] = "ftp"
        with self.assertRaises(config.ConfigError):
            config.validate(bad)
        bad = copy.deepcopy(self.cfg)
        del bad["hub"]["name"]
        with self.assertRaises(config.ConfigError):
            config.validate(bad)

    def test_data_dir_override(self):
        from tests.helpers import tempdir
        old = os.environ.get("YEEPHUB_DATA")
        with tempdir() as d:
            os.environ["YEEPHUB_DATA"] = os.path.join(d, "data")
            try:
                self.assertEqual(config.data_dir(), os.path.join(d, "data"))
                self.assertTrue(os.path.isdir(os.path.join(d, "data")))
            finally:
                os.environ["YEEPHUB_DATA"] = old

    def test_urls_are_https(self):
        text = json.dumps(self.cfg)
        self.assertNotIn("http://", text)

    def test_icons_and_screenshots_exist_and_stay_small(self):
        """每張卡片的圖示、截圖都在 docs/ 裡；截圖 640×400 以內、每張不超過 120 KB（Yeep Hub 的更新包不要變太大）。"""
        import struct
        cfg = config.load()
        for app in cfg["apps"]:
            for key, limit, size in (("icon", 40_000, (128, 128)), ("screenshot", 120_000, (640, 400))):
                rel = app.get(key)
                if not rel:
                    continue
                path = os.path.join(config.ROOT, "docs", *rel.split("/"))
                self.assertTrue(os.path.isfile(path), f"{app['id']}: 找不到 {rel}")
                self.assertLessEqual(os.path.getsize(path), limit, f"{app['id']}: {rel} 太大")
                with open(path, "rb") as f:
                    head = f.read(24)
                self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n", rel)        # tk 讀得了 PNG，讀不了 jpg
                w, h = struct.unpack(">II", head[16:24])
                self.assertTrue(w <= size[0] and h <= size[1], f"{rel}: {w}×{h}")
                if key == "screenshot":                                      # 拍到空白頁的圖只有幾百位元組（v0.51.0 差點放上去）
                    self.assertGreater(os.path.getsize(path), 6_000, f"{rel} 太小：是不是拍到空白？")

    def test_hd_screenshots_match_sizes_json(self):
        """高解析度截圖（v0.8.0）：docs/shots/sizes.json 列的檔都在、尺寸對、不會太大；沒列的不能偷放。"""
        import struct
        shots = os.path.join(config.ROOT, "docs", "shots")
        path = os.path.join(shots, "sizes.json")
        sizes = {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                sizes = json.load(f)
        from tools import shots_from_log
        limits = {(480, ".png"): 250_000, (800, ".png"): 600_000, (480, ".webp"): 80_000, (800, ".webp"): 160_000,
                  (960, ".webp"): 250_000, (1280, ".webp"): 400_000}   # 網站用 WebP、桌面 480／800 另有 PNG（v0.9.0）
        listed = set()
        for aid, widths in sizes.items():
            for w in widths:
                self.assertIn(w, shots_from_log.HD_WIDTHS)
                for ext in shots_from_log.exts_for(f"{aid}-w{w}"):
                    name = f"{aid}-w{w}{ext}"
                    listed.add(name)
                    p = os.path.join(shots, name)
                    self.assertTrue(os.path.isfile(p), name)
                    self.assertLessEqual(os.path.getsize(p), limits[(w, ext)], name)
                    self.assertGreater(os.path.getsize(p), 3_000, f"{name} 太小：是不是拍到空白？")
                    with open(p, "rb") as f:
                        head = f.read(32)
                    size = shots_from_log.webp_size(head) if ext == ".webp" else struct.unpack(">II", head[16:24])
                    self.assertEqual(size, (w, w * 400 // 640), name)
        extra = [n for n in os.listdir(shots) if "-w" in n and n not in listed]
        self.assertEqual(extra, [], "有高解析度截圖沒列在 sizes.json（用 tools/shots_from_log.py 放，會自動更新）")


if __name__ == "__main__":
    unittest.main()
