"""tools/check_keys.py：三個地方的發佈公鑰要一樣。不連網，金鑰是編的。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check_keys as K  # noqa: E402

A, B = "ab" * 32, "cd" * 32
APPS = [{"name": "別的", "repo": "x/y"},
        {"name": "甲", "repo": "o/a", "published": {"signature": {"pubkey": A, "pubkey_file": "k.pub"}}}]


def run(**files):
    said = []

    def fetcher(repo, branch, path):
        got = files.get(("pub" if path == "k.pub" else "py") + "_" + branch)
        if isinstance(got, Exception):
            raise got
        return got
    return K.check(APPS, fetcher, said.append), "\n".join(said)


class CheckKeys(unittest.TestCase):
    def test_reads_the_key_from_both_kinds_of_file(self):
        self.assertEqual(K.key_in("k.pub", "# 說明\n" + A.upper() + "\n"), A)
        self.assertEqual(K.key_in("m.py", f'x = 1\nPUBKEY = "{A}"\n'), A)
        self.assertIsNone(K.key_in("m.py", f'# PUBKEY = "{A}"\nOTHER = "{A}"\n'))
        self.assertIsNone(K.key_in("k.pub", "ab" * 20))

    def test_the_same_everywhere(self):
        ok, said = run(pub_main=A + "\n", py_main=f'PUBKEY = "{A}"\n', py_pending=f"PUBKEY = '{A}'\n")
        self.assertTrue(ok)
        self.assertEqual(said.count("✓"), 3)

    def test_one_left_behind_fails_and_says_where(self):
        for files in ({"pub_main": B}, {"pub_main": A, "py_pending": f'PUBKEY = "{B}"\n'}, {"pub_main": A, "py_main": "沒有寫\n"}):
            ok, said = run(**files)
            self.assertFalse(ok, files)
            self.assertIn("要一起換", said)

    def test_no_network_or_no_file_is_only_a_note(self):
        ok, said = run(pub_main=OSError("連不上"))
        self.assertTrue(ok)
        self.assertNotIn("✗", said)

    def test_the_real_list(self):
        from yeephub import config
        hub, where = K.places(config.load()["apps"])
        self.assertEqual(len(hub), 64)
        self.assertEqual([w[2] for w in where], ["lta/release_key.pub", "magic/ai/ownerkey.py"])
        with open(os.path.join(ROOT, ".github", "workflows", "test.yml"), encoding="utf-8") as f:
            self.assertIn("python tools/check_keys.py --github", f.read())


if __name__ == "__main__":
    unittest.main()
