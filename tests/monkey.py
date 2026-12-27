"""亂按：在示範資料的視窗上隨機點、拖、右鍵、打字、改大小、換首頁和顏色、開關小視窗，看有沒有例外（v0.73.0）。

    python -m tests.monkey [種子] [秒數] [wall|fridge|cards] [owner|user] [多幾個軟體] [螢幕縮放，例如 1.5]

不碰真的東西：示範資料、不連網，會叫出別的程式、對話框、瀏覽器的都換成假的。`tests/test_monkey.py` 在 Linux 上每次跑一小段；
改了畫面以後自己多跑幾個種子。找到的例外印出最後幾個動作，照著做一次就看得到。"""
import os
import random
import subprocess
import sys
import time
import tkinter as tk
import traceback
from tkinter import filedialog, messagebox, simpledialog
from unittest import mock

from yeephub import demo, receivelog, stillpaint
from tests.helpers import FakeWindows, strays

DIALOGS = ("open_settings", "open_activity", "open_plugins", "open_welcome", "on_looks", "on_ai", "open_palette", "open_health", "open_move",
           "open_restore", "open_batch", "open_stall_share")
WORDS = ("", "m", "tallomi", "有新版", "還沒裝", "qqqq", "lab", "a b", "量", "記帳")
KEYS = ("<Right>", "<Left>", "<Up>", "<Down>", "<Return>", "<Escape>", "<Tab>", "<space>", "<Control-k>", "<Key-3>")
NEVER = ("結束", "重新啟動", "重開")           # 選單裡這幾個會讓 Yeep Hub 關掉或重開：不按


class Monkey:
    def __init__(self, seed=1, home="wall", owner=True, extra=0, scale=None):
        from yeephub import gui
        self.gui, self.rnd = gui, random.Random(seed)
        self.scaling = gui.tk_scaling(scale * 96 / 72) if scale else None                    # 整個行程共用：結束時設回去
        self.errors, self.log, self.menus, self.n = {}, [], [], 0
        self.windows = FakeWindows()                       # 「先不要畫」只有 Windows 有作用：這裡用假的，那一段才跑得到（v0.87.0）
        self.hub, self.d = demo.make(owner_mode=owner, home=home, extra=extra)
        self.patches = self._patches()
        for p in self.patches:
            p.start()
        self.root = tk.Tk()
        self.root.report_callback_exception = self.bad
        self.win = gui.HubWindow(self.root, self.hub)
        self.win.log_error = self.bad
        self._slow_work(random.Random(seed + 1))
        self.root.geometry("1200x800+0+0")
        gui._pump(self.root, 4)
        self.win._go_live()

    OWN = ("YEEPHUB_AUTOSTART_DIR", "YEEPHUB_STATUS_DIR", "YEEP_MSG_DIR", "YEEP_CLAUDE_CONFIG")

    def _patches(self):
        coin = lambda *a, **k: self.rnd.random() < 0.5
        mine = {k: os.path.join(self.d, "monkey", k.lower()) for k in self.OWN}           # 亂按會按到「開機自動開」這種：寫在自己的資料夾，不留給後面的測試
        out = [mock.patch.dict(os.environ, mine), mock.patch.object(stillpaint, "_api", self.windows),
               mock.patch.object(self.gui, "open_path", lambda *a, **k: None), mock.patch("webbrowser.open", lambda *a, **k: True),
               mock.patch.object(simpledialog, "askstring", lambda *a, **k: self.rnd.choice([None, "", "測試名字"])),
               mock.patch.object(tk.Menu, "tk_popup", lambda m, *a, **k: self.menus.append(m)),
               mock.patch.object(tk.Misc, "wait_window", lambda w, window=None: (window or w).destroy()),      # 問一句話的小視窗：馬上按取消
               mock.patch.object(tk.Misc, "focus_force", lambda w: None),                    # 虛擬螢幕沒有視窗管理員，搶焦點會讓 Tk 當掉
               mock.patch.object(subprocess, "Popen", side_effect=OSError("測試：不開別的程式"))]
        out += [mock.patch.object(messagebox, n, coin) for n in ("askokcancel", "askyesno", "askyesnocancel", "askretrycancel")]
        out += [mock.patch.object(messagebox, n, lambda *a, **k: None) for n in ("showinfo", "showwarning", "showerror")]
        return out + [mock.patch.object(filedialog, n, lambda *a, **k: "") for n in ("askopenfilename", "asksaveasfilename", "askdirectory")]

    # ---- 要一段時間的事（v0.87.0）----
    working, quick = (), False

    def _slow_work(self, rnd):
        """收更新、下載、打開在背景慢慢跑、有進度、有時候沒成：做到一半換首頁、改大小、關小視窗都要沒事，做完也要寫得上去。"""
        hub, working = self.hub, []
        self.working = working

        def job(fn):
            def run(aid, *a, **kw):
                aid = aid["id"] if isinstance(aid, dict) else aid
                working.append(aid)
                try:
                    return fn(aid, *a, **kw)
                finally:
                    working.remove(aid)
            return run

        def nap(a, b):
            if not self.quick:
                time.sleep(rnd.uniform(a, b))

        def receive(aid, on_line=None, **_kw):
            for i in range(1, 5):
                if on_line:
                    on_line(f"{i}/4 " + rnd.choice(("確認雲端測試", "在這台電腦測試", "................", "發佈")))
                nap(0.05, 0.4)
            done, (pend, _at) = rnd.random() < 0.7, hub.store.get_cache(aid, "pending")
            lines = ["✓ 已發佈"] if done else [rnd.choice(("⚠ 測試沒有全部通過，所以沒有發佈", "連不上 GitHub：timed out", "看不懂的一行"))]
            hub.store.section("receive_log").setdefault("items", []).append({
                "app": aid, "version": (pend or {}).get("version"), "at": time.time(), "secs": 65, "done": done, "still_pending": not done,
                "why": receivelog.diagnose(lines, done), "tail": lines})
            if done:
                hub.store.put_cache(aid, "pending", None)
            return done, 65.0

        def load(aid, progress, cancel):
            for i in range(1, 5):
                if cancel and cancel():
                    raise RuntimeError("已取消")
                if progress:
                    progress("download", i * 1_000_000, 4_000_000)
                nap(0.05, 0.3)
            if rnd.random() < 0.2:
                raise RuntimeError("下載的檔案和發佈的不一樣")

        def update(aid, _folder=None, progress=None, cancel=None):
            load(aid, progress, cancel)
            progress("install", 3, 7)
            return {"version": "9.9.9", "files": 7}

        def stage(aid, progress=None, cancel=None):
            load(aid, progress, cancel)
            return "9.9.9"

        def open_(aid, **_kw):
            nap(0.05, 0.5)
            if rnd.random() < 0.15:
                raise RuntimeError("找不到啟動檔")
            log = hub.log_path(aid)
            with open(log, "w", encoding="utf-8") as f:
                f.write(rnd.choice(("", "開好了\n", "ModuleNotFoundError: No module named 'qcodes'\n", "ValueError: x\n")))

            def wait(timeout=0):
                nap(0.1, 0.8)
                return rnd.choice((0, 0, 1))
            return {"used": "app.pyw", "proc": mock.Mock(wait=wait), "log": log}

        def preflight(_app, _folder=None):
            return {"ok": rnd.random() < 0.9, "problems": ["磁碟空間不夠"], "running": rnd.choice((False, False, False, True, None))}
        hub.receive, hub.update, hub.stage, hub.open = job(receive), job(update), job(stage), job(open_)
        hub.preflight, hub.receive_in_background = preflight, lambda aid, confirmed=True: (True, "")
        self.win._before_receive = lambda ids, probe=None: (rnd.random() < 0.95, rnd.random() < 0.05)

    def start_work(self):
        """直接開始一件要一段時間的事（點畫面的機會太小）。"""
        rnd, win = self.rnd, self.win
        cards = [c for c in win.cards.values() if c.v and not c.busy]
        if not cards:
            return
        card, what = rnd.choice(cards), rnd.choice(("receive", "batch", "update", "open"))
        self.log.append(("開始", card.app["id"], what))
        if what == "receive" and card.v.get("can_receive"):
            win.start_receive(card)
        elif what == "batch":
            win.start_batch([a for a, c in win.cards.items() if (c.v or {}).get("can_receive")][:3])
        elif what == "update" and card.v.get("update"):
            win.start_update(card)
        elif what == "open" and card.v.get("can_open", True):
            win.open_app(card)

    def bad(self, exc, val, tb):
        text = "".join(traceback.format_exception(exc, val, tb))
        where = [x.strip() for x in text.splitlines() if "yeephub" + os.sep in x]
        self.errors.setdefault((text.strip().splitlines()[-1], where[-1] if where else ""), (text, list(self.log[-6:])))

    # ---- 找東西 ----
    def tops(self):
        out, todo = [], [self.root]
        while todo:
            for c in todo.pop().winfo_children():
                todo.append(c)
                if isinstance(c, tk.Toplevel):
                    out.append(c)
        return out

    @staticmethod
    def shown(top):
        out, todo = [], [top]
        while todo:
            for c in todo.pop().winfo_children():
                if not isinstance(c, tk.Toplevel) and c.winfo_ismapped():
                    out.append(c)
                    todo.append(c)
        return [w for w in out if w.winfo_width() > 4]

    # ---- 一個動作 ----
    def click(self, w, x, y, btn=1, drag=None):
        for ev in ("<Enter>", "<Motion>", f"<ButtonPress-{btn}>"):
            w.event_generate(ev, x=x, y=y)
        if drag:
            for k in (2, 1):
                w.event_generate("<B1-Motion>", x=x + drag[0] // k, y=y + drag[1] // k)
            x, y = x + drag[0], y + drag[1]
        w.event_generate(f"<ButtonRelease-{btn}>", x=x, y=y)
        w.event_generate("<Leave>")

    def act(self):
        rnd, win, root = self.rnd, self.win, self.root
        tops = self.tops()
        top = rnd.choice(tops) if tops and rnd.random() < 0.7 else root
        r, note = rnd.random(), self.log.append
        if r < 0.48:
            ws = self.shown(top)
            if ws:
                w = rnd.choice(ws)
                note(("點", type(w).__name__, str(w.cget("text"))[:20] if "text" in w.keys() else "", top.title()))
                self.click(w, rnd.randrange(w.winfo_width()), rnd.randrange(max(1, w.winfo_height())), 3 if rnd.random() < 0.15 else 1)
        elif r < 0.60 and win.wall is not None:
            c, k = win.wall.canvas, rnd.random()
            x, y = rnd.randrange(max(1, c.winfo_width())), rnd.randrange(max(1, c.winfo_height()))
            note(("封面", x, y, "右鍵" if k < 0.3 else "拖" if k > 0.7 else "點"))
            self.click(c, x, y, 3 if k < 0.3 else 1, (rnd.randint(-400, 400), rnd.randint(-300, 300)) if k > 0.7 else None)
        elif r < 0.66:
            size = f"{rnd.randint(560, 1900)}x{rnd.randint(420, 1040)}"
            note(("大小", size))
            root.geometry(size)
            if rnd.random() < 0.4:
                win.resizing = True                       # 當作還按著邊框拖
        elif r < 0.71:
            word = rnd.choice(WORDS)
            note(("搜尋", word))
            win.search.set(word)
        elif r < 0.76:
            key = rnd.choice(KEYS)
            note(("鍵盤", key))
            (root.focus_get() or root).event_generate(key)
        elif r < 0.80:
            mode = rnd.choice(("wall", "fridge", "normal", "compact", "list"))
            note(("首頁", mode))
            win.set_view_mode(mode)
        elif r < 0.83:
            theme = rnd.choice(("light", "dark", "anime", "korean", "auto"))
            note(("顏色", theme))
            win.set_theme(theme)
        elif r < 0.88:
            name = rnd.choice(DIALOGS + ("open_notes",))
            note(("視窗", name))
            win.open_notes(rnd.choice([a["id"] for a in self.hub.apps()])) if name == "open_notes" else getattr(win, name, lambda: None)()
        elif r < 0.91:
            self.change_state()
        elif r < 0.94:
            self.start_work()
        elif r < 0.97 and self.menus:
            self.pick_menu()
        elif top is not root:
            note(("Esc", top.title()))
            top.event_generate("<Escape>")

    def change_state(self):
        """軟體在忙什麼：下載、收更新、打開中、沒開起來、都沒事。"""
        rnd, win = self.rnd, self.win
        cards = [c for a, c in win.cards.items() if a not in self.working]          # 真的在跑的不亂改
        if not cards:                                     # 正在換首頁的樣子、卡片還沒做好
            return
        card, what = rnd.choice(cards), rnd.choice(("download", "install", "receive", "opening", "fail", "idle", "calm"))
        self.log.append(("狀態", card.app["id"], what))
        card.busy, card.opening, card.fail, card.stage, card.bg_receiving, card.recv_note = False, False, None, None, False, ""
        if what in ("download", "install"):
            card.busy, card.stage, card.stage_pct, card.stage_text = True, what, rnd.randint(0, 100), "下載中 4.5 MB / 10 MB"
        elif what == "receive":
            card.busy, card.recv_note = True, "正在收更新"
        elif what == "opening":
            card.busy = card.opening = True
        elif what == "fail":
            card.fail = {"code": 1, "log": "", "tail": "ModuleNotFoundError: No module named 'numpy'"}
        elif what == "calm":
            demo.calm(self.hub)
        win.refresh_cards()
        win.after_change(card)

    def pick_menu(self):
        menu = self.menus[-1]
        try:
            end = menu.index("end")
            i = self.rnd.randint(0, end) if end is not None else None
            if i is None or menu.type(i) not in ("command", "checkbutton", "radiobutton"):
                return
            label = menu.entrycget(i, "label")
        except tk.TclError:                               # 選單已經不在了
            return
        if not any(w in label for w in NEVER):
            self.log.append(("選單", label))
            menu.invoke(i)

    def run(self, actions=0, secs=0.0):
        end = time.time() + (secs or 1e9)
        while not self.win._closed and time.time() < end and (not actions or self.n < actions):
            self.n += 1
            try:
                self.act()
                for _ in range(3):
                    self.root.update()
                    time.sleep(0.001)
            except tk.TclError as e:                      # 這裡自己點的那個元件剛好不見了，不算；程式裡面的例外走 bad()
                if "bad window path" not in str(e) and "destroyed" not in str(e):
                    self.bad(type(e), e, e.__traceback__)
            except Exception as e:  # noqa: BLE001
                self.bad(type(e), e, e.__traceback__)
            if self.n % self.LOOK == 0:
                self.leftovers()
        return self.errors

    LOOK = 6                                               # 每幾個動作看一次有沒有留下東西

    def leftovers(self):
        """拆掉的東西有沒有留下計時、有沒有誰的命令被別人刪掉（tests.helpers.strays）。"""
        if self.win._closed:
            return
        for what, names in zip(("命令被別人刪掉", "沒有人要的計時", "整塊空白"), strays(self.root) + (self.blank(),)):
            if names:
                name = names[0].split("：")[-1].lstrip("0123456789")
                self.errors.setdefault((f"{what}：{name}", ""), (f"{what}：{names[:4]}\n", list(self.log[-self.LOOK - 2:])))

    def blank(self):
        """捲動區的內容整塊跑到看不到的地方（v0.89.0）。"""
        win, out = self.win, []
        for box in [win.scroll] + [getattr(win, n, None) for n in win.DIALOGS]:
            c, inner = getattr(box, "canvas", None), getattr(box, "inner", None)
            if c is not None and inner is not None and c.winfo_viewable() and c.winfo_height() > 4 and inner.winfo_reqheight() > 4 and not inner.winfo_ismapped():
                out.append(f"{type(box).__name__} 捲到 {c.canvasy(0):.0f}，內容高 {inner.winfo_reqheight()}")
        return out

    def finish(self, secs=12):
        """讓還在跑的跑完：都要寫得回畫面，沒有一張卡片一直忙著。回傳還卡著的。"""
        self.quick, end = True, time.time() + secs
        win = self.win
        for aid, card in win.cards.items():                # change_state 假裝在忙的：不會有人來說做完了，排著隊的會一直等它
            if card.busy and aid not in self.working and card.cancel is None and not card.bg_receiving:
                card.busy, card.opening, card.stage = False, False, None
        stuck = lambda: [a for a, c in win.cards.items() if c.busy and (c.bg_receiving or c.cancel is not None)]
        while not win._closed and time.time() < end and (self.working or win._batch or not win.q.empty() or stuck()):
            self.root.update()
            time.sleep(0.01)
        win.resizing, end = False, time.time() + 6
        drawn = lambda: not self.root.winfo_viewable() or win._painted()                       # 亂按時藏起來了（迷你列、縮到背景）：沒有畫面可以等
        while not win._closed and time.time() < end and (self.windows.on or not drawn()):
            self.root.update()
            time.sleep(0.01)
        self.leftovers()
        return [] if win._closed else self.working + win._batch + stuck() + [f"蓋著的畫面沒拿掉 {n}" for n in self.windows.on] + ([] if drawn() else ["一直沒有畫好"])

    def close(self):
        self.quick = True
        end = time.time() + 5
        while self.working and time.time() < end:         # 背景那幾件還在用暫存的資料夾：等它們停
            time.sleep(0.02)
        try:
            if not self.win._closed:
                self.win.close()
            self.root.destroy()
        except tk.TclError:
            pass
        for p in self.patches:
            p.stop()
        if self.scaling:
            self.gui.tk_scaling(self.scaling)
        demo.cleanup(self.d)

    def report(self):
        return "\n".join(f"── {name}\n{text[-1500:]}   最後幾個動作：{log}" for (name, _w), (text, log) in self.errors.items())


def main(argv):
    import faulthandler
    faulthandler.dump_traceback_later(float((argv + ["1", "30"][len(argv):])[1]) + 40, exit=True)          # 卡住了：印出卡在哪裡
    seed, secs, home, who, extra, scale = (argv + ["1", "30", "wall", "owner", "0", "0"][len(argv):])[:6]
    m = Monkey(int(seed), home, who == "owner", int(extra), float(scale) or None)
    try:
        m.run(secs=float(secs))
        left = m.finish()
        if left:
            print(f"種子 {seed}：還卡著 {left}　最後幾個動作：{m.log[-8:]}")
        print(f"種子 {seed}　{home}　{who}　{scale}：{m.n} 個動作，{len(m.errors)} 種例外" + ("（視窗關掉了）" if m.win._closed else ""))
        print(m.report())
    finally:
        m.close()
    return 1 if m.errors or left else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
