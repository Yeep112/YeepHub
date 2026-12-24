"""收更新時在使用者電腦上只跑輕量測試（v0.52.0）：什麼時候算、留下哪些；雲端一定跑全部。"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from tests import helpers, light
from tools import receive


class LightTest(unittest.TestCase):
    def test_when(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(light.is_light({}, d))                                 # 平常自己跑：全部
            self.assertTrue(light.is_light({"YEEPHUB_TEST_LIGHT": "1"}, d))
            os.mkdir(os.path.join(d, ".git"))
            mark = {"state": "running", "by": "yeephub", "pid": os.getpid(), "version": "9.9.9", "started": time.time()}
            helpers.write(os.path.join(d, ".git", "yeep-receive.json"), json.dumps(mark))
            self.assertTrue(light.is_light({}, d))                                  # 舊的收更新程式正在收
            self.assertFalse(light.is_light({"YEEPHUB_TEST_LIGHT": "0"}, d))         # 使用者要全部跑
            self.assertFalse(light.is_light({"GITHUB_ACTIONS": "true"}, d))          # 雲端永遠全部

    def test_receive_asks_for_light(self):
        with mock.patch.object(receive.subprocess, "run") as run:
            run.return_value.returncode = 0
            env = {k: v for k, v in os.environ.items() if k != "YEEPHUB_TEST_LIGHT"}
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertTrue(receive.run_tests("."))
                self.assertEqual(run.call_args[1]["env"]["YEEPHUB_TEST_LIGHT"], "1")
            with mock.patch.dict(os.environ, {"YEEPHUB_TEST_LIGHT": "0"}):
                receive.run_tests(".")
                self.assertEqual(run.call_args[1]["env"]["YEEPHUB_TEST_LIGHT"], "0")

    def test_keeps_what_depends_on_this_computer(self):
        """安裝、簽章、收更新、git 的測試一個都不能少；KEEP 寫的測試要真的存在（改名就會少跑）。"""
        ids, kept = [], []

        def walk(s):
            for t in s:
                if isinstance(t, unittest.TestSuite):
                    walk(t)
                else:
                    ids.append(t.id().replace("tests.", "", 1))
                    if light.keep(t):
                        kept.append(ids[-1])
        walk(unittest.defaultTestLoader.discover("tests", top_level_dir="."))
        for k in light.KEEP:
            self.assertTrue([i for i in ids if i == k or i.startswith(k + ".")], k)
        for mod in ("test_installer", "test_receive", "test_repo", "test_check_receive"):
            mine = [i for i in ids if i.startswith(mod + ".")]
            self.assertTrue(mine, mod)
            self.assertEqual([i for i in mine if i not in kept], [], mod)
        self.assertGreater(len(kept), len(ids) // 3)

    def test_really_skips(self):
        """真的跑一次：輕量時開視窗的那個類別不跑，結果還是算通過。"""
        env = dict(os.environ, YEEPHUB_TEST_LIGHT="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, "-m", "unittest", "tests.test_look", "tests.test_light.LightTest.test_when"],
                           cwd=str(light.ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        text = p.stdout.decode("utf-8", "replace")
        self.assertEqual(p.returncode, 0, text)
        self.assertIn("個開視窗的測試雲端已經跑過", text)


if __name__ == "__main__":
    unittest.main()
