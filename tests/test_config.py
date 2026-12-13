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
        self.assertEqual(ids, ["yeephub", "tallomi", "magictool", "lowtempanalysis", "magpie", "inspectr", "notebook"])

    def test_name_lives_in_one_place(self):
        """改名只要改 apps.json 的 hub.name：程式碼和網站都不寫死名字。"""
        self.assertEqual(config.hub_name(self.cfg), self.cfg["hub"]["name"])
        root = config.ROOT
        for rel in ("yeephub/gui.py", "yeephub/hub.py", "docs/app.js"):
            with open(os.path.join(root, rel), encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn('title("Yeep Hub', text, rel)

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


if __name__ == "__main__":
    unittest.main()
