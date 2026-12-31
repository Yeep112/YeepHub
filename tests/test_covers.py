"""封面（v0.67.0）：小 SVG → 圖。每個軟體都有封面、名字看得清楚、寫壞的檔不會讓畫面空一塊。"""
import json
import os
import re
import time
import unittest
from unittest import mock

from tests.helpers import tempdir, write
from tools import cover_preview
from yeephub import config, covers, paint

RED = '<svg xmlns="http://www.w3.org/2000/svg" data-strip="#111111"><rect width="100%%" height="100%%" fill="#ffffff"/>' \
      '<svg viewBox="0 0 10 10" preserveAspectRatio="none">%s</svg></svg>'


def px(img, x, y):
    return tuple(img.rows[y][x * 3:x * 3 + 3])


def draw(shape, w=100, h=100, **kw):
    return covers.raster(covers.parse(RED % shape), w, h, **kw)[0]


class CoverFilesTest(unittest.TestCase):
    def files(self):
        for folder in (covers.FOLDER, os.path.join(covers.FOLDER, "auto")):
            for n in sorted(os.listdir(folder)):
                if n.endswith(".svg"):
                    yield os.path.join(folder, n)

    def test_every_app_has_its_own_cover_and_readable_name(self):
        for app in config.apps(config.load(), include_hub=False):
            path = covers.file_of(app)
            self.assertIsNotNone(path, f"{app['id']} 還沒有封面：放一個 docs/covers/{app['id']}.svg")
            strip = covers.cover_for(app).strip
            self.assertGreaterEqual(max(paint.contrast("#ffffff", strip), paint.contrast("#171226", strip)), 3.4, app["id"])

    def test_files_only_use_what_we_can_draw(self):
        """網站直接給瀏覽器畫、桌面版自己畫：兩邊要一樣，所以檔案裡不能有這裡看不懂的東西。"""
        for p in self.files():
            with open(p, encoding="utf-8") as f:
                text = f.read()
            self.assertLess(len(text), 30_000, p)
            tags = set(re.findall(r"<([a-zA-Z]+)", text))
            self.assertLessEqual(tags, {"svg", "g", "path", "rect", "circle", "ellipse", "polygon", "polyline", "line", "text"}, p)
            self.assertIsNone(re.search(r"\b(style|class|href|filter|clip-path|onload|url)\b", text), p)
            covers.parse(text)
        self.assertEqual({os.path.basename(p)[:-4] for p in self.files() if os.sep + "auto" + os.sep in p}, set(covers.PATTERNS))

    def test_website_index_is_up_to_date(self):
        """網站的封面索引（放名字那一條的顏色）是從 SVG 產生的：封面改了要重做，不然網站和桌面版不一樣。"""
        with open(os.path.join(covers.FOLDER, "index.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), cover_preview.index_text(), "跑 python tools/cover_preview.py --index")
        index = covers.index()
        for app in config.apps(config.load()):                                              # 網站上 Yeep Hub 自己也有一頁
            got = index[app["id"]]
            self.assertGreaterEqual(paint.contrast(got["strip"], got["ink"]), 3.4, app["id"])
        self.assertEqual([i for i in index if index[i].get("live")], ["daybook", "magpie"])      # 今天幾號、晚上換月亮

    def test_new_app_gets_a_cover_in_its_own_colour(self):
        a = {"id": "newtool", "color": "#0f766e"}
        b = {"id": "newtool", "color": "#9d174d"}
        self.assertIsNone(covers.file_of(a))
        self.assertEqual(covers.pattern_of(a), covers.pattern_of(b))                     # 同一個軟體永遠是同一種圖樣
        self.assertNotEqual(covers.cover_for(a).bg, covers.cover_for(b).bg)
        self.assertGreater(len({covers.pattern_of({"id": f"app{i}"}) for i in range(40)}), 6)     # 很多個軟體時不會都長一樣
        self.assertEqual(covers.pattern_of({"id": "newtool", "cover": "waves"}), "waves")
        for color in ("#000000", "#ffffff", "#808080", "#ffe600", "#ff0000", "#123456", "#7c5cff"):
            for name in covers.PATTERNS:
                c = covers.parse(covers.auto_svg(name, color))
                self.assertGreaterEqual(max(paint.contrast("#ffffff", c.strip), paint.contrast("#171226", c.strip)), 3.4, (name, color))

    def test_broken_or_hostile_file_falls_back(self):
        with tempdir() as d:
            for i, bad in enumerate(("", "<svg", "<svg/>", "不是 SVG", '<!DOCTYPE x [<!ENTITY a "b">]><svg/>', "x" * (covers.MAX_BYTES + 1),
                                     RED % '<path d="M0 0 L5"/>', RED % '<path d="M0 0 L nan nan"/>')):
                p = os.path.join(d, f"{i}.svg")
                write(p, bad)
                got = covers.cover_for({"id": "newtool", "color": "#0f766e", "cover_file": p})
                self.assertTrue(got.layers, bad[:30])
                covers.raster(got, 40, 40)
            self.assertTrue(covers.cover_for({"id": "newtool", "cover_file": os.path.join(d, "沒有這個檔.svg")}).layers)


class RasterTest(unittest.TestCase):
    def test_shapes_land_where_they_should(self):
        img = draw('<rect x="2" y="2" width="4" height="4" fill="#ff0000"/>')
        self.assertEqual(px(img, 30, 30), (255, 0, 0))
        self.assertEqual(px(img, 20, 20), (255, 0, 0))
        self.assertEqual(px(img, 19, 30), (255, 255, 255))
        self.assertEqual(px(img, 60, 30), (255, 255, 255))
        img = draw('<circle cx="5" cy="5" r="3" fill="#000000"/>')
        dark = sum(255 - px(img, x, y)[0] for y in range(100) for x in range(100)) / 255
        self.assertAlmostEqual(dark, 3.14159 * 900, delta=30)                              # 邊緣是照蓋住多少算的，總面積要對（差不到 1%）
        img = draw('<line x1="0" y1="5" x2="10" y2="5" stroke="#000000" stroke-width="1"/>')
        self.assertEqual((px(img, 50, 50), px(img, 50, 40)), ((0, 0, 0), (255, 255, 255)))

    def test_edges_are_smooth_and_opacity_mixes(self):
        img = draw('<rect x="0" y="0" width="5.05" height="10" fill="#000000"/>')           # 邊在第 50.5 格
        self.assertAlmostEqual(px(img, 50, 10)[0], 128, delta=2)
        img = draw('<rect x="0" y="0" width="10" height="10" fill="#000000" opacity="0.5"/>')
        self.assertAlmostEqual(px(img, 50, 50)[0], 128, delta=2)

    def test_label_strip_corners_and_formats(self):
        img = draw('<rect x="0" y="0" width="10" height="10" fill="#ff0000"/>', 80, 60, label=20, radius=10, page="#00ff00")
        self.assertEqual(px(img, 40, 39), (255, 0, 0))
        self.assertEqual(px(img, 40, 40), (17, 17, 17))                                     # 名字那一條，圖不會蓋到
        self.assertEqual(px(img, 0, 0), (0, 255, 0))                                        # 圓角外面是頁面的顏色
        self.assertTrue(img.ppm().startswith(b"P6\n80 60\n255\n"))
        self.assertEqual(len(img.ppm()), len(b"P6\n80 60\n255\n") + 80 * 60 * 3)
        self.assertTrue(img.png().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_dark_look_gets_a_thin_light_edge(self):
        """深色外觀（v0.94.0）：深藍的封面邊緣一圈細線，不融進後面；裡面和圓角外面都不動。"""
        cover = covers.cover_for({"id": "tallomi", "name": "Tallomi", "color": "#0f1a30"})
        page = "#11141b"
        plain, _t = covers.raster(cover, 120, 90, 30, 16, page)
        edged, _t = covers.raster(cover, 120, 90, 30, 16, page, None, 0.13)
        at = lambda img, x, y: tuple(img.rows[y][x * 3:x * 3 + 3])  # noqa: E731
        for x, y in ((60, 89), (0, 50), (119, 50), (60, 0)):
            self.assertGreater(sum(at(edged, x, y)), sum(at(plain, x, y)) + 30, (x, y))
        for x, y in ((60, 88), (1, 50), (60, 45), (0, 0), (119, 89)):
            self.assertEqual(at(edged, x, y), at(plain, x, y), (x, y))
        self.assertGreater(sum(at(edged, 5, 84)), sum(at(plain, 5, 84)))          # 圓角也跟著彎過去

    def test_drawing_in_steps_gives_the_same_picture(self):
        c = covers.cover_for({"id": "magictool"})
        n = 0
        for got in covers.steps(c, 300, 200, label=40, radius=12):
            n += 1
        self.assertGreater(n, 5)                                                            # 真的有分段：中間可以讓滑鼠先動
        self.assertEqual(got[0].ppm(), covers.raster(c, 300, 200, label=40, radius=12)[0].ppm())

    def test_live_text_is_handed_to_the_window(self):
        _img, texts = covers.raster(covers.cover_for({"id": "daybook"}), 300, 200, label=40)
        self.assertEqual([t[0] for t in texts], ["day"])
        live, x, y, size, *_rest = texts[0]
        self.assertTrue(0 < x < 300 and 0 < y < 160 and size > 20)

    def test_same_file_works_tall_wide_and_square(self):
        for box, want in (((0, 0, 200, 100), "wide"), ((0, 0, 100, 200), "tall")):
            meet = covers.place(covers.Layer((0, 0, 100, 100), "xMidYMid", "meet"), box)
            cover = covers.place(covers.Layer((0, 0, 100, 100), "xMidYMid", "slice"), box)
            self.assertEqual((meet[0], cover[0]), (1.0, 2.0), want)


class BadgeTest(unittest.TestCase):
    """清單前面的小圖示（v0.70.0）：小小一張封面。"""

    @staticmethod
    def at(rows, x, y):
        return tuple(rows[y][4 * x:4 * x + 4])

    def test_rounded_see_through_and_edged(self):
        for size in (18, 26, 45, 64):
            rows = covers.badge(covers.parse(RED % ""), size)                              # 整張白的
            self.assertEqual((len(rows), {len(r) for r in rows}), (size, {4 * size}))
            self.assertEqual(self.at(rows, 0, 0)[3], 0)                                    # 角是透明的
            self.assertEqual(self.at(rows, size // 2, size // 2), (255, 255, 255, 255))
            self.assertLess(self.at(rows, size // 2, 0)[0], 215)                           # 白的封面放在白底上：有一圈線
            self.assertEqual(self.at(rows, size // 2, 0)[3], 255)
        black = RED.replace("#ffffff", "#101010") % ""
        self.assertGreater(self.at(covers.badge(covers.parse(black), 30, dark=True), 15, 0)[0], 50)      # 深的放在深底：線是亮的

    def test_calendar_shows_today(self):
        day = covers.cover_for(config.find(config.load(), "daybook"))
        seen = {bytes(b"".join(covers.badge(day, 40, {"day": str(n)}))) for n in range(1, 32)}
        self.assertEqual(len(seen), 31)                                                    # 每一天都不一樣
        self.assertNotIn(b"".join(covers.badge(day, 40, {"day": ""})), seen)
        self.assertTrue(covers.badge(day, 40, {"day": "週日"}))                             # 不會寫的字就不寫，不出錯
        box = [covers._flatten(covers._path(d), covers.IDENT)[0] for d in covers._DIGITS.values()]
        for lines in box:
            for x, y in (p for ln in lines for p in ln):
                self.assertTrue(0 <= x <= 10 and 0 <= y <= 14, (x, y))


class PreviewToolTest(unittest.TestCase):
    def test_makes_a_picture_or_says_why_not(self):
        with tempdir() as d:
            out, said = os.path.join(d, "a.png"), []
            self.assertEqual(cover_preview.main(["magictool", "--out", out], out=said.append), 0)
            self.assertGreater(os.path.getsize(out), 2000)
            self.assertEqual(cover_preview.main(["--auto", "#0f766e", "--out", out], out=said.append), 0)
            self.assertEqual(cover_preview.main(["--auto", "red", "--out", out], out=said.append), 1)
            self.assertEqual(cover_preview.main(["nope", "--out", out], out=said.append), 1)


class NightTest(unittest.TestCase):
    """晚上封面會變（v0.74.0）：喜鵲後面的太陽換成月亮，多幾顆星星。"""

    def at(self, hour, minute=0):
        return time.mktime((2026, 12, 27, hour, minute, 0, 0, 0, -1))

    def test_when(self):
        with mock.patch.object(covers, "NIGHT", None):
            self.assertEqual([covers.is_night(self.at(h)) for h in (0, 5, 6, 12, 17, 18, 23)], [True, True, False, False, False, True, True])
        self.assertEqual([covers.next_change(self.at(*t)) for t in ((5, 0), (6, 0), (17, 59), (18, 0), (23, 59))], [3600, 12 * 3600, 60, 6 * 3600, 60])
        with mock.patch.object(covers, "NIGHT", True):
            self.assertTrue(covers.is_night(self.at(12)))

    def test_magpie_at_night(self):
        app = {"id": "magpie"}
        day = covers.cover_for(app)
        with mock.patch.object(covers, "NIGHT", True):
            night = covers.cover_for(app)
            self.assertIs(covers.cover_for({"id": "tallomi"}), covers.cover_for({"id": "tallomi"}))
        self.assertNotEqual((day.key, day.bg, day.strip), (night.key, night.bg, night.strip))
        count = lambda c: sum(len(layer.shapes) for layer in c.layers)
        self.assertGreater(count(night), count(day) + 5)                                   # 星星只有晚上有
        self.assertGreaterEqual(covers.contrast(night.strip, covers.ink(night.strip)), 4.5)

    def test_same_as_day_when_not_marked(self):
        for aid in ("tallomi", "magictool", "daybook"):
            day = covers.cover_for({"id": aid})
            with mock.patch.object(covers, "NIGHT", True):
                self.assertIs(covers.cover_for({"id": aid}), day)                          # 沒寫晚上的：同一張，不用重畫

    def test_website_index_has_the_night_strip(self):
        with open(os.path.join(covers.FOLDER, "index.json"), encoding="utf-8") as fh:
            index = json.load(fh)
        with mock.patch.object(covers, "NIGHT", True):
            strip = covers.cover_for({"id": "magpie"}).strip
        self.assertEqual(index["magpie"]["night"], {"strip": strip, "ink": covers.ink(strip)})
        self.assertTrue(index["magpie"]["live"])
        self.assertNotIn("night", index["tallomi"])


if __name__ == "__main__":
    unittest.main()
