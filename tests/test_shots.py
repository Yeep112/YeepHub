"""截圖工具：拍好的圖轉成網站格式、從 log 拿回來、每個軟體都有一步。"""
import base64
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.helpers import ROOT
from tools import capture_shots, shots_from_log

try:
    from PIL import Image
except ImportError:  # 量測電腦上不用裝 Pillow；雲端有裝
    Image = None


def stamp(lines):
    return ["﻿2026-12-13T08:00:00.1234567Z " + x + "\n" for x in lines]


@unittest.skipIf(Image is None, "沒有 Pillow")
class ShotsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="yeephub-shots-test-")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def img(self, name, size, color=(40, 120, 200)):
        p = os.path.join(self.dir, name)
        im = Image.new("RGB", size, color)
        im.putpixel((0, size[1] - 1), (250, 250, 250))
        im.save(p)
        return p

    def test_docs_format(self):
        for size in ((1280, 800), (1366, 768), (390, 844), (2000, 300)):
            im = capture_shots.docs_image(self.img("a.png", size))
            self.assertEqual(im.size, (640, 400), size)
            self.assertEqual(im.mode, "P")
        short = capture_shots.docs_image(self.img("b.png", (1280, 200))).convert("RGB")
        # 太短：下面用同一個顏色補滿，不是黑邊
        self.assertEqual(short.getpixel((600, 399)), short.getpixel((10, 150)))
        self.assertNotEqual(short.getpixel((600, 399)), (0, 0, 0))

    def test_round_trip_through_log(self):
        out = os.path.join(self.dir, "out")
        os.makedirs(out)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ok = capture_shots.keep("inspectr", [self.img("x.png", (1280, 800)), self.img("y.png", (800, 600))], out)
            capture_shots.keep("magpie", [os.path.join(self.dir, "missing.png")], out)
        self.assertTrue(ok)
        self.assertTrue(os.path.isfile(os.path.join(out, "raw", "inspectr-1.png")))
        with open(os.path.join(out, "inspectr.png"), "rb") as f:
            want = f.read()
        got = shots_from_log.extract(stamp(buf.getvalue().splitlines()))
        hd = ["inspectr-w480", "inspectr-w800", "inspectr-w960", "inspectr-w1280"]   # 原圖 1280 寬：四種都做（v0.8.0）
        self.assertEqual(sorted(got), sorted(["inspectr"] + hd))
        self.assertEqual(got["inspectr"], want)
        self.assertLessEqual(len(want), 120 * 1024)
        big = Image.open(io.BytesIO(got["inspectr-w1280"]))
        self.assertEqual((big.size, big.mode), ((1280, 800), "RGB"))              # 全彩

        docs = os.path.join(self.dir, "docs")
        log = os.path.join(self.dir, "log.txt")
        with open(log, "w", encoding="utf-8") as f:
            f.writelines(stamp(buf.getvalue().splitlines()))
        os.makedirs(docs)
        with open(os.path.join(docs, "inspectr-w960.png"), "wb") as f:     # 以前的 PNG 版：換成 WebP 後要拿掉
            f.write(b"old")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(shots_from_log.main([log, "--out", docs]), 0)
            self.assertEqual(shots_from_log.main([log, "--out", docs, "--only", "magpie"]), 1)
        self.assertEqual(sorted(os.listdir(docs)), sorted(["inspectr.png", "sizes.json", "inspectr-w480.png",
                                                           "inspectr-w480.webp", "inspectr-w800.png",
                                                           "inspectr-w800.webp", "inspectr-w960.webp",
                                                           "inspectr-w1280.webp"]))   # 網站用 WebP、桌面 480／800 另有 PNG
        with open(os.path.join(docs, "inspectr-w1280.webp"), "rb") as f:
            self.assertEqual(shots_from_log.webp_size(f.read(32)), (1280, 800))
        with open(os.path.join(docs, "sizes.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"inspectr": [480, 800, 960, 1280]})

    def test_hd_only_when_source_is_wide_enough(self):
        self.assertEqual(capture_shots.hd_sizes(self.img("s.png", (1024, 640))), [480, 800, 960])
        self.assertEqual(capture_shots.hd_sizes(self.img("t.png", (390, 844))), [])
        im = capture_shots.docs_image(self.img("u.png", (1366, 768)), (960, 600), colors=None)
        self.assertEqual((im.size, im.mode), ((960, 600), "RGB"))

    def test_webp_size_reads_all_three_kinds(self):
        im = Image.new("RGB", (960, 600), (30, 90, 200))
        for kw in ({"quality": 80}, {"lossless": True}, {"quality": 80, "exif": b"Exif\x00\x00"}):
            buf = io.BytesIO()
            im.save(buf, "WEBP", **kw)
            self.assertEqual(shots_from_log.webp_size(buf.getvalue()[:32]), (960, 600), kw)
        self.assertIsNone(shots_from_log.webp_size(b"\x89PNG\r\n\x1a\n" + bytes(40)))
        self.assertEqual(shots_from_log.ext_for("magpie-w1280"), ".webp")
        self.assertEqual(shots_from_log.exts_for("magpie-w800"), [".png", ".webp"])
        self.assertEqual(shots_from_log.exts_for("magpie-w960"), [".webp"])
        self.assertEqual(shots_from_log.ext_for("magpie"), ".png")

    def test_hd_names_and_sizes_checked(self):
        ok = shots_from_log.ok_size
        self.assertTrue(ok("magpie-w960", (960, 600)))
        self.assertFalse(ok("magpie-w960", (640, 400)))
        self.assertFalse(ok("magpie-w700", (700, 437)))          # 不認得的寬度
        self.assertFalse(ok("magpie", (960, 600)))
        self.assertEqual(shots_from_log.base_id("lowtempanalysis-w1280"), "lowtempanalysis")

    def test_log_reader_refuses_odd_things(self):
        with open(self.make_docs(), "rb") as f:
            good = base64.b64encode(f.read()).decode()
        wrong_size = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + (10).to_bytes(4, "big") * 2).decode()
        lines = [
            f"==SHOT ../evil.png 640x400 {len(good)}==", good, "==END==",
            f"==SHOT Big.png 640x400 {len(good)}==", good, "==END==",
            f"==SHOT small.png 640x400 {len(wrong_size)}==", wrong_size, "==END==",
            f"==SHOT cut.png 640x400 {len(good) + 4}==", good, "==END==",
            f"==SHOT ok.png 640x400 {len(good)}==", good, "==END==",
        ]
        self.assertEqual(list(shots_from_log.extract(stamp(lines))), ["ok"])

    def make_docs(self):
        p = os.path.join(self.dir, "d.png")
        capture_shots.docs_image(self.img("s.png", (1280, 800))).save(p)
        return p


class StepsTest(unittest.TestCase):
    def test_every_app_has_a_step(self):
        with open(os.path.join(ROOT, "docs", "apps.json"), encoding="utf-8") as f:
            ids = {a["id"] for a in json.load(f)["apps"]}
        self.assertEqual({s.__name__ for s in capture_shots.STEPS}, ids)

    def test_daybook_step_uses_its_own_made_up_data_in_temp(self):
        """v0.43.0：Daybook 的那一步：叫它自己寫假資料到暫存、不開視窗開起來、拍兩種寬度；只認這台電腦自己的網址。"""
        from unittest import mock
        self.assertEqual(capture_shots.daybook_url("http://127.0.0.1:5123/?k=abc\n"), "http://127.0.0.1:5123/?k=abc")
        for bad in ("", "Traceback (most recent call last):", "http://example.com/?k=abc", "http://127.0.0.1:5123/",
                    "http://127.0.0.1:5123/?k=a b", "https://127.0.0.1.evil.example/?k=abc"):
            self.assertEqual(capture_shots.daybook_url(bad), "", bad)

        work = tempfile.mkdtemp(prefix="yeephub-shots-test-")
        self.addCleanup(shutil.rmtree, work, True)
        runs, shots, popens = [], [], []

        class Proc:
            def __init__(self, line):
                self.stdout = io.StringIO(line)
                self.stopped = False

            def terminate(self):
                self.stopped = True

        def popen(cmd, **kw):
            popens.append((cmd, kw))
            return popens_result[0]

        def run(cmd, cwd=None, env=None, timeout=900):
            runs.append((cmd, cwd, env))
            return run_code[0]

        popens_result, run_code = [Proc("http://127.0.0.1:5123/?k=abc\n")], [0]
        with mock.patch.object(capture_shots, "WORK", work), mock.patch.object(capture_shots, "clone", return_value="/repo/Daybook"), \
                mock.patch.object(capture_shots, "run", side_effect=run), mock.patch.object(capture_shots.subprocess, "Popen", side_effect=popen), \
                mock.patch.object(capture_shots, "browser_shot", side_effect=lambda url, path, **kw: shots.append((url, kw["size"]))), \
                contextlib.redirect_stdout(io.StringIO()):
            got = capture_shots.daybook()
            self.assertEqual([os.path.basename(f) for f in got], ["daybook0.png", "daybook1.png"])
            self.assertEqual(shots, [("http://127.0.0.1:5123/?k=abc", (1280, 800)), ("http://127.0.0.1:5123/?k=abc", (390, 844))])
            cmd, cwd, env = runs[0]
            self.assertEqual(cmd[1:4], ["-m", "daybook", "--demo-data"])
            self.assertEqual(cwd, "/repo/Daybook")
            for key in ("DAYBOOK_HOME", "YEEPHUB_STATUS_DIR", "YEEP_MSG_DIR"):          # 假資料、即時數據、訊息都在暫存裡
                self.assertTrue(env[key].startswith(work), key)
                self.assertTrue(popens[0][1]["env"][key].startswith(work), key)
            self.assertTrue(cmd[4].startswith(env["DAYBOOK_HOME"]))
            self.assertEqual(popens[0][0][1:4], ["-m", "daybook", "--no-window"])
            self.assertTrue(popens_result[0].stopped)                                    # 拍完關掉

            popens_result[0] = Proc("Traceback (most recent call last):\n")             # 沒開起來：不拍、也要關掉
            self.assertEqual(capture_shots.daybook(), [])
            self.assertTrue(popens_result[0].stopped)

            run_code[0], n = 1, len(popens)                                              # 還沒發佈（main 上沒有程式）：不往下做
            self.assertEqual(capture_shots.daybook(), [])
            self.assertEqual(len(popens), n)

    def test_args(self):
        out, only = capture_shots.parse_args(["x", "--only", "inspectr, magpie"])
        self.assertTrue(out.endswith("x"))
        self.assertEqual(only, {"inspectr", "magpie"})
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(capture_shots.main([os.path.join(tempfile.gettempdir(), "yeephub-noshots"),
                                                 "--only", "nope"]), 2)

    def test_workflow_never_blocks_receive(self):
        with open(os.path.join(ROOT, ".github", "workflows", "shots.yml"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("needs.gate.outputs.run == 'true'", text)
        self.assertIn("head -n 1", text)
        self.assertIn("workflow_dispatch", text)
        self.assertEqual(text.count("continue-on-error: true"), 3)
        self.assertIn("python tools/capture_shots.py shots", text)

    @unittest.skipUnless(shutil.which("bash") and not sys.platform.startswith("win"), "要有 bash")
    def test_gate_only_reads_first_line(self):
        """推送內容只有第一行（Summary）有 [shots] 才拍；內文裡提到不算。"""
        with open(os.path.join(ROOT, ".github", "workflows", "shots.yml"), encoding="utf-8") as f:
            lines = f.read().splitlines()
        start = next(i for i, ln in enumerate(lines) if ln.strip() == "run: |") + 1
        script = []
        for ln in lines[start:]:
            if ln.strip() and not ln.startswith(" " * 10):
                break
            script.append(ln[10:])
        script = "\n".join(script)
        cases = [("push", "YeepHub v0.4.0：重拍 [shots]\n內文", "true"),
                 ("push", "YeepHub v0.4.0：一般更新\n內文提到 [shots] 不算", "false"),
                 ("push", "YeepHub v0.4.0：一般更新", "false"),
                 ("workflow_dispatch", "", "true")]
        d = tempfile.mkdtemp()
        try:
            for event, message, want in cases:
                out = os.path.join(d, "out.txt")
                env = dict(os.environ, EVENT=event, MESSAGE=message, GITHUB_OUTPUT=out)
                subprocess.run(["bash", "-c", script], env=env, check=True, capture_output=True)
                with open(out, encoding="utf-8") as f:
                    self.assertIn(f"run={want}", f.read(), message)
                os.remove(out)
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
