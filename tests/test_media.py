"""自己的圖片：複製進 Yeep Hub 的資料夾、影片和不支援的格式給清楚的說明、讀 GIF 每一格的時間。不需要螢幕。"""
import os
import shutil
import tempfile
import unittest

from yeephub import demo, media


class MediaTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="yeephub-media-")
        self.data = os.path.join(self.d, "data")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_import_copies_and_replaces_old(self):
        gif = demo.demo_gif(os.path.join(self.d, "src", "a.gif"))
        first = media.import_picture(gif, self.data, "header", now=1)
        self.assertTrue(os.path.isfile(first))
        self.assertEqual(os.path.dirname(first), media.folder(self.data))
        second = media.import_picture(gif, self.data, "header", now=2)
        self.assertNotEqual(first, second)
        self.assertFalse(os.path.exists(first), "換新圖後舊的要刪掉")
        other = media.import_picture(gif, self.data, "card-magpie", now=3)
        self.assertTrue(os.path.exists(second), "別的用途的圖片不能被刪")
        media.forget(self.data, "card-magpie")
        self.assertFalse(os.path.exists(other))
        os.remove(gif)
        self.assertTrue(os.path.exists(second), "原檔刪了，複製進來的還在")

    def test_video_and_unknown_types_explain(self):
        for name in ("clip.mp4", "clip.MOV", "a.webm"):
            path = os.path.join(self.d, name)
            open(path, "wb").close()
            with self.assertRaises(media.MediaError) as cm:
                media.import_picture(path, self.data, "header")
            self.assertIn("GIF", str(cm.exception))
        path = os.path.join(self.d, "a.txt")
        open(path, "wb").close()
        with self.assertRaises(media.MediaError):
            media.import_picture(path, self.data, "header")

    def test_jpg_needs_pillow_or_says_so(self):
        path = os.path.join(self.d, "a.jpg")
        open(path, "wb").close()
        with self.assertRaises(media.MediaError) as cm:
            media.import_picture(path, self.data, "header", pil=None)
        self.assertIn("PNG", str(cm.exception))

    def test_too_big(self):
        path = os.path.join(self.d, "big.png")
        with open(path, "wb") as f:
            f.truncate(media.MAX_BYTES + 1)
        with self.assertRaises(media.MediaError) as cm:
            media.import_picture(path, self.data, "header")
        self.assertIn("太大", str(cm.exception))

    def test_gif_delays(self):
        gif = demo.demo_gif(os.path.join(self.d, "a.gif"), frames=4, delay=5)
        self.assertEqual(media.gif_delays(gif), [50, 50, 50, 50])
        fast = demo.demo_gif(os.path.join(self.d, "b.gif"), frames=2, delay=0)
        self.assertEqual(media.gif_delays(fast), [media.DEFAULT_DELAY] * 2)
        self.assertEqual(media.gif_delays(os.path.join(self.d, "none.gif")), [])

    def test_demo_gif_is_valid(self):
        gif = demo.demo_gif(os.path.join(self.d, "a.gif"), frames=3)
        try:
            from PIL import Image
        except Exception:  # noqa: BLE001
            self.skipTest("沒有 Pillow")
        with Image.open(gif) as im:
            self.assertEqual(im.n_frames, 3)
            self.assertEqual(im.size, (48, 24))


if __name__ == "__main__":
    unittest.main()
