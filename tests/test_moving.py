"""搬家檔（v0.65.0）：加密、只認真的私鑰、不蓋掉、AI 和背景都叫不到。金鑰和設定檔都是編的，放在暫存資料夾。"""
import json
import os
import re
import secrets
import tempfile
import unittest
from unittest import mock

from yeephub import demo, fsutil, moving as M, signing
from yeephub.store import Store  # noqa: F401 — 確定測試用的是暫存資料夾（tests/__init__.py）

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


class Computer:
    """一台假電腦：甲（像 LowTempAnalysis，公鑰寫在 apps.json）、乙（像 Tallomi，私人設定檔＋旁邊的 update_pubkey.txt）。"""

    def __init__(self, root, k1, k2, with_keys=True, program=True):
        self.key1, self.prof = os.path.join(root, "local", "Lta", "key.txt"), os.path.join(root, "prog", "app", "owner_profile.json")
        self.apps = [{"id": "lta", "name": "甲", "owner": {"signing_key": self.key1},
                      "published": {"signature": {"pubkey": signing.public_key(k1).hex()}}},
                     {"id": "tal", "name": "乙", "owner": {"signing_key": self.prof}, "published": {}},
                     {"id": "none", "name": "丙", "owner": {}, "published": {}}]
        self.data1 = f"# 假的\n{k1.hex()}\n".encode()
        self.data2 = json.dumps({"update_signing_key": k2.hex(), "sheet_key": "FAKE-SHEET"}).encode()
        if program:
            _write(os.path.join(root, "prog", "app", "update_pubkey.txt"), signing.public_key(k2).hex().encode())
        if with_keys:
            _write(self.key1, self.data1)
            _write(self.prof, self.data2)


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="yeephub-test-move-")
        self.addCleanup(fsutil.rmtree, self.d)
        self.k1, self.k2 = secrets.token_bytes(32), secrets.token_bytes(32)
        self.old = Computer(os.path.join(self.d, "old"), self.k1, self.k2)
        self.file = os.path.join(self.d, "usb", "x.yeepmove")
        os.makedirs(os.path.dirname(self.file))
        self.phrase = M.new_phrase()


class PhraseTest(unittest.TestCase):
    def test_every_one_is_new_and_easy_to_copy(self):
        got = {M.new_phrase() for _ in range(50)}
        self.assertEqual(len(got), 50)
        for p in got:
            self.assertRegex(p, r"^([0-9A-HJKMNP-TV-Z]{4}-){6}[0-9A-HJKMNP-TV-Z]{4}$")

    def test_forgives_how_it_is_typed_but_not_a_wrong_letter(self):
        p = M.new_phrase()
        code = p.replace("-", "")
        for typed in (p.lower(), code, " ".join(p.split("-")), p.replace("0", "O").replace("1", "l"), p.replace("-", "–"),
                      "".join(chr(ord(c) + 0xFEE0) if c != "-" else c for c in p)):
            self.assertEqual(M.clean_phrase(typed), code)
        wrong = 0
        for i in range(len(code)):
            other = "7" if code[i] != "7" else "8"
            try:
                M.clean_phrase(code[:i] + other + code[i + 1:])
            except M.MoveError as e:
                wrong += 1
                self.assertNotIn(code, str(e))
        self.assertGreaterEqual(wrong, len(code) - 4)                 # 檢查碼 10 位元：偶爾碰巧對，真的解開時還會再擋一次
        for bad in ("", "abc", code + "A", "U" * 28):
            self.assertRaises(M.MoveError, M.clean_phrase, bad)


class FileTest(Base):
    def test_nothing_readable_in_the_file(self):
        res = M.make(self.old.apps, self.file, self.phrase)
        self.assertEqual(res["apps"], ["甲", "乙"])
        with open(self.file, "rb") as f:
            raw = f.read()
        body = M.base64.b64decode(json.loads(raw)["body"])
        for secret in (self.k1, self.k2, self.k1.hex().encode(), self.k2.hex().encode(), b"FAKE-SHEET", self.phrase.encode(),
                       self.phrase.replace("-", "").encode(), self.old.key1.encode(), "甲".encode(), b"update_signing_key"):
            self.assertNotIn(secret, raw)
            self.assertNotIn(secret, body)
        self.assertEqual(len(body) % M.PAD, 0)
        self.assertEqual(os.listdir(os.path.dirname(self.file)), ["x.yeepmove"])

    def test_the_same_things_twice_look_different(self):
        a, b = (json.loads(M.seal({"x": b"1"}, self.phrase)) for _ in range(2))
        self.assertNotEqual(a["salt"], b["salt"])
        self.assertNotEqual(a["body"], b["body"])

    def test_a_wrong_phrase_or_a_changed_file_does_not_open(self):
        data = M.seal({"x": b"hello"}, self.phrase)
        self.assertEqual(M.unseal(data, self.phrase)[0], {"x": b"hello"})
        self.assertRaisesRegex(M.MoveError, "打不開", M.unseal, data, M.new_phrase())
        d = json.loads(data)
        for key in ("salt", "body", "tag"):
            raw = bytearray(M.base64.b64decode(d[key]))
            raw[3] ^= 1
            broken = dict(d, **{key: M.base64.b64encode(bytes(raw)).decode()})
            self.assertRaisesRegex(M.MoveError, "打不開", M.unseal, json.dumps(broken).encode(), self.phrase)
        self.assertRaisesRegex(M.MoveError, "打不開", M.unseal, json.dumps(dict(d, made="2000-01-01")).encode(), self.phrase)
        self.assertRaisesRegex(M.MoveError, "比較新", M.unseal, json.dumps(dict(d, v=2)).encode(), self.phrase)
        for junk in (b"", b"{}", b"[]", b"\xff\xfe\x00", b'{"format": "other"}'):
            self.assertRaisesRegex(M.MoveError, "不是 Yeep Hub 的搬家檔", M.unseal, junk, self.phrase)

    def test_only_real_keys_go_in(self):
        _write(self.old.prof, json.dumps({"update_signing_key": "ab" * 32}).encode())          # 對不上旁邊的公鑰
        self.assertEqual(M.make(self.old.apps, self.file, self.phrase)["apps"], ["甲"])
        _write(self.old.key1, b"not a key")
        self.assertRaisesRegex(M.MoveError, "沒有可以搬", M.make, self.old.apps, self.file + "2", self.phrase)
        self.assertFalse(os.path.exists(self.file + "2"))

    def test_places_that_are_not_good(self):
        repo = os.path.join(self.d, "repo")
        os.makedirs(os.path.join(repo, ".git"))
        os.makedirs(os.path.join(repo, "a"))
        path = os.path.join(repo, "a", "m.yeepmove")
        self.assertTrue(M.place_problem(path)[0])
        self.assertRaisesRegex(M.MoveError, "GitHub", M.make, self.old.apps, path, self.phrase)
        self.assertFalse(os.path.exists(path))
        self.assertIs(M.place_problem(os.path.join(self.d, "SynologyDrive", "m"))[0], False)       # 只提醒
        self.assertIsNone(M.place_problem(self.file))


class RestoreTest(Base):
    def setUp(self):
        super().setUp()
        M.make(self.old.apps, self.file, self.phrase)

    def test_a_new_computer_becomes_the_owners(self):
        from yeephub import owner
        new = Computer(os.path.join(self.d, "new"), self.k1, self.k2, with_keys=False)
        self.assertFalse(owner.this_is_owner(new.apps))
        res = M.restore(new.apps, self.file, self.phrase.lower())
        self.assertEqual([r[1] for r in res["rows"]], [M.PUT, M.PUT])
        self.assertTrue(owner.this_is_owner(new.apps))
        for path, data in ((new.key1, new.data1), (new.prof, new.data2)):
            with open(path, "rb") as f:
                self.assertEqual(f.read(), data)
        again = M.restore(new.apps, self.file, self.phrase)
        self.assertEqual((again["put"], [r[1] for r in again["rows"]]), (0, [M.HAVE, M.HAVE]))       # 也能拿來檢查還打不打得開

    def test_what_is_already_there_is_never_overwritten(self):
        new = Computer(os.path.join(self.d, "new"), self.k1, self.k2, with_keys=False)
        _write(new.key1, b"something else")
        res = M.restore(new.apps, self.file, self.phrase)
        self.assertEqual(res["rows"][0][1], M.KEPT)
        with open(new.key1, "rb") as f:
            self.assertEqual(f.read(), b"something else")

    def test_waits_until_the_program_folder_is_there(self):
        new = Computer(os.path.join(self.d, "new"), self.k1, self.k2, with_keys=False, program=False)
        kinds = [r[1] for r in M.restore(new.apps, self.file, self.phrase)["rows"]]
        self.assertEqual(kinds, [M.PUT, M.WAIT])
        self.assertFalse(os.path.exists(new.prof))

    def test_a_key_that_does_not_match_is_not_put(self):
        other = Computer(os.path.join(self.d, "new"), secrets.token_bytes(32), secrets.token_bytes(32), with_keys=False)
        res = M.restore(other.apps, self.file, self.phrase)
        self.assertEqual([r[1] for r in res["rows"]], [M.WRONG, M.WRONG])
        self.assertFalse(os.path.exists(other.key1) or os.path.exists(other.prof))

    def test_the_file_cannot_say_where_things_go(self):
        evil = M.seal({"../../evil": b"x", "none": b"x"}, self.phrase)
        _write(self.file, evil)
        before = sorted(os.path.join(a, x) for a, _b, c in os.walk(self.d) for x in c)
        res = M.restore(self.old.apps, self.file, self.phrase)
        self.assertEqual({r[1] for r in res["rows"]}, {M.WRONG})
        self.assertEqual(sorted(os.path.join(a, x) for a, _b, c in os.walk(self.d) for x in c), before)


class NobodyElseTest(Base):
    def test_a_computer_without_the_key_cannot_make_one(self):
        other = Computer(os.path.join(self.d, "new"), self.k1, self.k2, with_keys=False)
        self.assertRaisesRegex(M.MoveError, "沒有可以搬", M.make, other.apps, self.file, self.phrase)
        hub, d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d)
        hub.move_apps = self.old.apps
        self.assertRaises(M.MoveError, hub.move_make, self.file, self.phrase)
        self.assertFalse(os.path.exists(self.file))

    def test_the_demo_never_touches_the_real_keys(self):
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        with mock.patch.object(M, "_read", side_effect=AssertionError("讀了真的檔")):
            self.assertRaisesRegex(M.MoveError, "沒有可以搬", hub.move_make, self.file, self.phrase)

    def test_no_ai_tool_no_command_line_no_network_no_log(self):
        folder = os.path.join(ROOT, "yeephub")
        users = []
        for base, _dirs, names in os.walk(folder):
            for n in names:
                if n.endswith((".py", ".pyw")):
                    with open(os.path.join(base, n), encoding="utf-8") as f:
                        text = f.read()
                    if re.search(r"import [^\n]*\bmoving\b|move_make|move_restore|yeepmove", text):
                        users.append(os.path.relpath(os.path.join(base, n), folder).replace(os.sep, "/"))
        self.assertEqual(sorted(users), ["gui_dialogs.py", "hub.py", "moving.py"])
        with open(os.path.join(folder, "moving.py"), encoding="utf-8") as f:
            src = f.read()
        for bad in ("urllib", "socket", "subprocess", "print(", "log(", "environ", "sys.argv"):
            self.assertNotIn(bad, src)

    def test_the_date_is_the_only_thing_remembered(self):
        hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        hub.move_apps = self.old.apps
        hub.move_make(self.file, self.phrase)
        from yeephub import prefs
        self.assertRegex(hub.ui_get("move_made", ""), r"^\d{4}-\d\d-\d\d$")
        self.assertNotIn("move_made", prefs.UI_KEYS)
        for base, _dirs, names in os.walk(d):
            for n in names:
                with open(os.path.join(base, n), "rb") as f:
                    raw = f.read()
                for secret in (self.phrase, self.phrase.replace("-", ""), self.k1.hex(), self.k2.hex(), os.path.basename(self.file)):
                    self.assertNotIn(secret.encode(), raw, n)


class ReminderTest(Base):
    def setUp(self):
        super().setUp()
        self.hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        self.hub.move_apps = self.old.apps

    def row(self, **kw):
        with mock.patch.object(M, "_read", side_effect=AssertionError("體檢不能讀私鑰")):
            return self.hub._move_row(**kw)

    def test_three_ways_to_say_it(self):
        import time
        r = self.row()
        self.assertEqual((r["all"], r["button"][1]), (False, "open_move"))
        self.hub.move_make(self.file, self.phrase)
        r = self.row()
        self.assertEqual((r["all"], r["button"]), (True, None))
        later = time.time() + 200 * 86400
        r = self.row(now=later)
        self.assertEqual((r["all"], r["button"][1]), (False, "open_restore"))
        with mock.patch("yeephub.hub.time.strftime", return_value=time.strftime("%Y-%m-%d", time.localtime(later))):
            self.hub.move_restore(self.file, self.phrase)                      # 檢查過：重新算半年
        self.assertTrue(self.row(now=later)["all"])

    def test_a_check_that_did_not_go_well_does_not_count(self):
        M.make(self.old.apps, self.file, self.phrase)
        self.assertRaises(M.MoveError, self.hub.move_restore, self.file, M.new_phrase())
        _write(self.old.key1, b"changed")
        self.hub.move_restore(self.file, self.phrase)
        self.assertIsNone(self.hub.ui_get("move_checked", None))

    def test_strange_dates_count_as_never(self):
        for bad in ("", "昨天", 5, "2999-01-01", None):
            self.hub.ui_set("move_made", bad)
            self.assertFalse(self.row()["all"], bad)

    def test_only_the_owner_sees_it_and_ai_does_not(self):
        self.assertTrue([r for r in self.hub.health_ok() if r["name"] == "搬家檔"])
        self.assertNotIn("搬家檔", json.dumps(self.hub.health(), ensure_ascii=False))
        self.hub.ui_set("present", True)
        self.assertFalse([r for r in self.hub.health_ok() if r["name"] == "搬家檔"])
        other, d = demo.make(owner_mode=False)
        self.addCleanup(demo.cleanup, d)
        self.assertFalse([r for r in other.health_ok() if r["name"] == "搬家檔"])


class DialogTest(Base):
    def setUp(self):
        super().setUp()
        import tkinter as tk
        from yeephub import gui
        self.gui = gui
        self.hub, d = demo.make(owner_mode=True)
        self.addCleanup(demo.cleanup, d)
        self.hub.move_apps = self.old.apps
        self.root = tk.Tk()
        self.root.geometry("1000x700+0+0")
        self.win = gui.HubWindow(self.root, self.hub)

        def shut():
            if not self.win._closed:
                self.win.close()
            self.root.destroy()
        self.addCleanup(shut)
        gui._pump(self.root, 4)

    def words(self, dlg):
        return "\n".join(str(w.cget("text")) for w in self.gui._descendants(dlg.top) if "text" in w.keys())

    def test_from_the_old_computer_to_the_new_one(self):
        dlg = self.win.open_move()
        for part in (dlg.WHAT, dlg.NOT, dlg.WHERE, dlg.BOTH):
            self.assertIn(part, self.words(dlg))
        dlg.ask_phrase()
        self.gui._pump(self.root, 3)
        phrase = dlg.phrase
        self.assertEqual(dlg.shown.cget("text").replace("\n", ""), phrase)
        dlg.typed.set("ABCD")                                         # 沒抄好不能存
        self.assertIsNone(dlg.save(self.file))
        self.assertFalse(os.path.exists(self.file))
        self.assertIn("不一樣", dlg.note.cget("text"))
        dlg.typed.set(phrase[-9:].lower())
        self.assertEqual(dlg.save(self.file)["apps"], ["甲", "乙"])
        self.gui._pump(self.root, 3)
        self.assertIsNone(dlg.phrase)
        self.assertNotIn(phrase[:9], self.words(dlg))
        dlg.close()
        self.assertIsNone(self.win.move_dlg)

        new = Computer(os.path.join(self.d, "new"), self.k1, self.k2, with_keys=False)
        self.hub.move_apps = new.apps
        r = self.win.open_restore()
        self.assertIsNone(r.go())                                     # 還沒選檔
        r.pick(self.file)
        r.typed.set("亂打")
        self.assertIsNone(r.go())
        self.assertIn("28 個字", r.note.cget("text"))
        r.typed.set(phrase)
        self.assertEqual(r.go()["put"], 2)
        self.gui._pump(self.root, 3)
        self.assertIn("再打開", self.words(r))
        self.assertEqual(r.typed.get(), "")
        self.assertTrue(os.path.exists(new.key1))

    def test_the_health_check_has_the_button(self):
        dlg = self.win.open_health()
        btn = next(w for w in self.gui._descendants(dlg.top) if "text" in w.keys() and w.cget("text") == "準備換電腦…")
        btn.invoke()
        self.assertIsNotNone(self.win.move_dlg)

    def test_who_sees_which_menu(self):
        def care():
            return [x[0] for x in dict((i[1], i[2]) for i in self.win.menu_items() if i and i[0] == "sub")["搬家、備份、整理空間"] if x]
        self.assertTrue(any("準備換電腦" in x for x in care()))
        self.hub.ui_set("present", True)                              # 展示模式：不出現
        self.assertFalse(any("準備換電腦" in x for x in care()))
        self.assertIsNone(self.win.open_move())
        self.assertTrue(any("從搬家檔還原" in x for x in care()))

    def test_nothing_is_cut_off(self):
        for size in ("620x620", "400x420"):
            for step in ("intro", "phrase", "restore"):
                dlg = self.win.open_restore() if step == "restore" else self.win.open_move()
                dlg.top.geometry(size)
                if step == "phrase":
                    dlg.ask_phrase()
                self.gui._pump(self.root, 6)
                wide = dlg.canvas.winfo_width()
                for w in self.gui._descendants(dlg.inner):
                    if w.winfo_ismapped() and w.winfo_class() in ("Label", "Entry"):
                        right = w.winfo_rootx() - dlg.canvas.winfo_rootx() + w.winfo_width()
                        self.assertLessEqual(right, wide + 2, (size, step, str(w.cget("text"))[:20] if "text" in w.keys() else "entry"))
                dlg.close()


if __name__ == "__main__":
    unittest.main()
