"""第一次打開 Yeep Hub（v0.35.0；v0.52.0 改成給沒有技術背景的人看；v0.73.0 換成封面，從 gui_dialogs 搬出來）。

先挑「主要用在哪」，下面就只剩那一類的封面；按「安裝」就裝到平常的位置，進度走在按鈕上，裝好直接「開啟」。
再來兩個開關，顏色收起來。每一顆都是畫面上本來就有的動作（安裝、開啟＝卡片上的，開關＝設定裡那幾個，顏色＝「換樣子」），
這裡只是擺在一起。只 import gui_base、gui_preview、gui_dialogs 這幾層。"""
from __future__ import annotations

import tkinter as tk

from . import localapps, looks
from .gui_base import *  # noqa: F401,F403
from .gui_preview import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403
from .gui_dialogs import _Dialog

__all__ = ["WelcomeDialog"]


class _Pick(tk.Frame):
    """一個軟體：封面、名字、一句話，下面是「安裝」（裝的時候變成進度）或「✓ 裝好了　開啟」。"""

    W, H = 212, 118

    def __init__(self, master, dlg, card):
        win, t, f = dlg.win, dlg.t, dlg.f
        super().__init__(master, bg=t["surface"])
        self.dlg, self.aid, self.state, self.drawn = dlg, card.app["id"], None, False
        w = px(win, self.W)
        self.art = CoverArt(self, win, t["surface"])
        self.art.configure(width=w, height=px(win, self.H))
        self.art.grid(row=0, column=0)
        name = tk.Label(self, text=looks.clip_text(f.h3, card.app["name"], w), font=f.h3, fg=t["text"], bg=t["surface"], anchor="w", bd=0, padx=0)
        name.wrap = False
        name.grid(row=1, column=0, sticky="w", pady=(px(win, 8), 0))
        self.desc = tk.Label(self, height=2, font=f.small, bg=t["surface"], anchor="nw", justify="left", bd=0, padx=0)
        self.desc.wrap = False
        self.desc.grid(row=2, column=0, sticky="w")
        self.tried = False                                # 在這裡按過「安裝」：沒裝成要在這裡說，主視窗的訊息被蓋住了
        self.foot = tk.Frame(self, bg=t["surface"])
        self.foot.grid(row=3, column=0, sticky="w", pady=(px(win, 6), px(win, 4)))
        self.sync()

    @property
    def card(self):
        """每次都問現在的那張：這個視窗開著時換了排法，卡片整張是新的（v0.75.0；以前按「開啟」會按到拆掉的那張）。"""
        return self.dlg.win.cards.get(self.aid)

    def draw(self):
        if self.card is None:
            return
        win = self.dlg.win
        self.drawn = True
        self.art.show(self.card.app, px(win, self.W), px(win, self.H), radius=px(win, 14))

    def sync(self):
        """照卡片現在的樣子換下面那一行；一樣的不動。回傳還在不在忙。"""
        card, aid, dlg, win, t, f = self.card, self.aid, self.dlg, self.dlg.win, self.dlg.t, self.dlg.f
        if card is None:
            return False
        busy = bool(card.busy and not card.opening)
        v = card.v or {}
        state = "busy" if busy else "web" if v.get("website_only") else "done" if v.get("is_installed") else \
            "fail" if self.tried and card.said[1] else "new"
        if state != self.state:
            self.state = state
            words = card.said[0] if state == "fail" else localapps.one_line(card.app)
            self.desc.configure(text="\n".join(looks.clip_lines(f.small, words, px(win, self.W), 2, even=True)), fg=t["bad" if state == "fail" else "muted"])
            for w in self.foot.winfo_children():
                w.destroy()
            dlg.install_btns.pop(aid, None)
            if state in ("done", "web"):
                ok = tk.Label(self.foot, text="不用裝" if state == "web" else "✓ 裝好了", font=f.bold, fg=t["good"], bg=t["surface"], bd=0, padx=0)
                ok.wrap = False
                ok.grid(row=0, column=0, padx=(0, px(win, 6)))
                if not win.why_closed(card):
                    Btn(self.foot, win, "開啟", kind="ghost", command=lambda: self.card.on_open()).grid(row=0, column=1)
            else:
                b = dlg.install_btns[aid] = Btn(self.foot, win, "安裝", kind="soft", command=lambda: dlg.install(self.card))
                b.min_w = f.bold.measure("安裝中 100%") + 2 * b._pad[0]          # 變成進度時寬度不變，旁邊的不會跳
                b.configure(text="")
                b.configure(text="安裝中" if busy else "再試一次" if state == "fail" else "安裝")
                b.grid(row=0, column=0)
                if busy:
                    b.off("正在安裝，可以先挑別的")
        if busy:
            pct = int(card.stage_pct or 0)
            dlg.install_btns[aid].set_progress(pct, f"{'下載中' if card.stage == 'download' else '安裝中'} {pct}%")
        return busy


class WelcomeDialog(_Dialog):
    USES = (("life", "生活", "記帳、待辦、存照片和影片"), ("lab", "實驗室", "量測、分析、樣品紀錄"), ("", "都會用到", "全部列出來"))
    TICK_MS = 250                 # 安裝時多久看一次進度；沒有在裝就不看
    AT_ONCE = 6                   # 先畫幾張封面，其他的等一下再補

    def __init__(self, win, folds=None):
        super().__init__(win, "第一次使用", "744x700", attr="welcome_dlg")
        self.folds.update(folds or {})
        self.hero("", "挑你要的軟體，其他交給 Yeep Hub")
        self.sub.configure(text="從這裡打開，有新版也從這裡更新。選好就能開始，之後都能改。")
        self.start_btn = self.foot.add(Btn(self.foot, win, "開始使用", command=self.done, kind="primary"))
        self.show_all, self._job, self._draw_job = False, None, None
        self.show()

    def apps(self):
        """列哪些：[(card, 不用再裝了嗎)]。Yeep Hub 自己、自己加的、開發資料夾不列；只有網站的（Tallomi）也列，寫「不用裝」（v0.73.0）。"""
        out = []
        for card in self.win.cards.values():
            v = card.v or {}
            if card.app.get("role") == "hub" or v.get("local") or v.get("dev_folder"):
                continue
            out.append((card, bool(v.get("is_installed") or v.get("website_only"))))
        return out

    def _head(self, r, words, first=False):
        lb = Para(self.inner, text=words, font=self.f.h3, fg=self.t["text"], bg=self.t["surface"], anchor="w")
        lb.grid(row=r, column=0, sticky="w", padx=8, pady=(px(self.win, 4 if first else 18), px(self.win, 6)))
        return lb

    # ---- 內容 ----
    def show(self):
        win, t = self.win, self.t
        self.clear()
        self.switches = {}
        self._head(0, "你主要會用在哪？", first=True)
        self.uses = Flow(self.inner, t["surface"], hgap=px(win, 10), vgap=px(win, 10))
        self.uses.grid(row=1, column=0, sticky="ew", padx=8)
        self.pick_head = self._head(2, "")
        self.picks = Flow(self.inner, t["surface"], hgap=px(win, 16), vgap=px(win, 16))
        self.picks.grid(row=3, column=0, sticky="ew", padx=8)
        self.rest = tk.Frame(self.inner, bg=t["surface"])
        self.rest.grid(row=4, column=0, sticky="w", padx=8)
        self.fill()
        r = 5
        rows = {k: (title, desc, on, fn) for k, title, desc, on, fn in win.switch_rows()}
        for key, title in (("auto_update", "有新版時自動更新"), ("autostart", "開機後在背景待命，有新版才通知得到你")):
            if key not in rows:
                continue
            if not self.switches:
                self._head(r, "這兩件要不要讓它自己來？")
            self.switches[key] = self._switch(r + 1, title, *rows[key][1:])
            r += 1
        body = self.fold(r + 1, "換一個喜歡的顏色", "look")                     # v0.37.0：和「換樣子」同一個動作
        fl = Flow(body, t["surface"], hgap=px(win, 10), vgap=px(win, 10))
        fl.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 8))
        self.theme_btns = {}
        for key, name in [("auto", "跟著 Windows")] + list(THEME_ORDER):
            self.theme_btns[key] = fl.add(look_tile(fl, win, key, name, self.pick_theme))

    def _switch(self, r, title, desc, on, fn):
        win, t, f = self.win, self.t, self.f
        fr = self.row_frame(r, t["surface2"])
        name = Para(fr, text=title, font=f.bold, fg=t["text"], bg=t["surface2"], anchor="w")
        name.grid(row=0, column=1, sticky="w")
        tx = Para(fr, text=desc, font=f.small, fg=t["muted"], bg=t["surface2"], anchor="w", justify="left", wraplength=400)
        tx.grid(row=1, column=1, sticky="w")
        sw = Switch(fr, win, on, command=fn, bg=t["surface2"])
        sw.grid(row=0, column=2, rowspan=2, sticky="e", padx=(px(win, 12), 0))
        for w in (fr, name, tx):
            w.bind("<ButtonRelease-1>", lambda e: sw.toggle())
        return sw

    def fill(self):
        """「主要用在哪」和下面的封面：選了別的只重排這兩塊。"""
        win, t, use = self.win, self.t, self.win.hub.ui_get("use_for")       # None＝還沒選
        self.uses.clear()
        self.picks.clear()
        for w in self.rest.winfo_children():
            w.destroy()
        self.install_btns, self.use_btns, self.tiles = {}, {}, []
        for key, name, desc in self.USES:
            self.use_btns[key] = self._use_tile(self.uses, key, name, desc, use == key)
        rest = 0
        for card, _installed in self.apps():
            if use and card.app.get("group") != use and not self.show_all:
                rest += 1
                continue
            self.tiles.append(_Pick(self.picks, self, card))
        self._say_head()
        if rest:
            Btn(self.rest, win, f"▾ 看其他 {rest} 個", kind="ghost", command=self.more).grid(row=0, column=0, pady=(px(win, 10), 0))
        for tile in self.tiles[:self.AT_ONCE]:
            tile.draw()
        self.top.update_idletasks()                        # 先讓每一塊算好自己多大（還沒放上去，看不到），再一次排好
        for flow, items in ((self.uses, self.use_btns.values()), (self.picks, self.tiles)):
            for x in items:
                flow.add(x)
            flow.reflow()
        self._draw_soon()
        self._watch()

    def _say_head(self):
        self.pick_head.configure(text="按「安裝」就好，不用選資料夾" if self.install_btns else "都裝好了，點「開啟」就能用")

    def _draw_soon(self):
        if self._draw_job is None and any(not x.drawn for x in self.tiles):
            self._draw_job = self.top.after(15, self._draw_next)

    def _draw_next(self):
        self._draw_job = None
        left = [x for x in self.tiles if not x.drawn]
        if left:
            left[0].draw()
            self._draw_soon()

    def _use_tile(self, master, key, name, desc, on):
        win, t, f = self.win, self.t, self.f
        bg = t["info_bg"] if on else t["surface2"]
        fr = RoundFrame(master, win, r=14, fill=bg, border=t["accent"] if on else t["border"], padx=px(win, 14), pady=px(win, 12), cursor="hand2", takefocus=1)
        cards = [c for c, _i in self.apps() if not key or c.app.get("group") == key]
        if not key:                                                           # 都會用到：每一類各一張
            seen, some = set(), []
            for c in cards:
                if c.app.get("group") not in seen:
                    seen.add(c.app.get("group"))
                    some.append(c)
            cards = some + [c for c in cards if c not in some]
        for i, c in enumerate(cards[:3]):
            img = app_image(win, c.app, px(win, 34), bg)
            if img is not None:
                lb = tk.Label(fr, image=img, bg=bg, bd=0, cursor="hand2")
                lb.image, lb.wrap = img, False
                lb.grid(row=0, column=i, padx=(0, px(win, 6)), sticky="w")
        for i, (text, font, fg) in enumerate((("✓ " + name if on else name, f.h3, t["accent"] if on else t["text"]), (desc, f.small, t["muted"]))):
            lb = tk.Label(fr, text=text, font=font, fg=fg, bg=bg, anchor="w", bd=0, padx=0, cursor="hand2")
            lb.wrap = False
            lb.grid(row=i + 1, column=0, columnspan=4, sticky="w", pady=(px(win, 0 if i else 8), 0))
        fr.columnconfigure(3, weight=1)
        press_all(fr, lambda: self.pick_use(key))
        fr.lift_corners()
        return fr

    # ---- 按了 ----
    def pick_use(self, key):
        """主要用在哪：那一類的軟體排前面，另一類先收起來（點標題就展開）。隨時可以再改。"""
        win, hub = self.win, self.win.hub
        hub.ui_set("use_for", key)
        ids = [g["id"] for g in hub.cfg.get("hub", {}).get("groups", [])]
        hub.ui_set("groups_closed", [g for g in ids if key and g in ("lab", "life") and g != key])
        self.show_all = False
        win.layout()
        self.fill()

    def more(self):
        self.show_all = True
        self.fill()

    def install(self, card):
        for tile in self.tiles:
            if tile.aid == card.app["id"]:
                tile.tried, tile.state = True, None
        card.said = ("", False)
        card.on_install_default()
        self.refresh_installed()

    def refresh_installed(self):
        """開始裝、裝好了：只換那一張封面下面那一行（v0.73.0 以前整個視窗重畫）。"""
        try:
            if not self.top.winfo_exists():
                return
            have = {c.app["id"] for c, _i in self.apps()}
            if have != {x.aid for x in self.tiles} and (self.show_all or not self.win.hub.ui_get("use_for")):
                self.fill()                                    # 清單變了（加了、拿掉軟體）
                return
            for tile in self.tiles:
                tile.sync()
            self._say_head()
            self._watch()
        except tk.TclError:
            pass

    def _watch(self):
        """有在裝的才看進度，裝完就停。"""
        if self._job is None and any(x.state == "busy" for x in self.tiles):
            self._job = self.top.after(self.TICK_MS, self._tick)

    def _tick(self):
        self._job = None
        self.refresh_installed()

    def pick_theme(self, key):
        """換顏色會整個重畫主視窗（卡片是新的），這個視窗也在原地重做一次（redo）：大小、位置、捲到哪都一樣。"""
        folds = dict(self.folds)
        return self.redo(lambda: self.win.set_theme(key), lambda: self.win.open_welcome(folds))

    def done(self):
        self.close()

    def close(self):
        self.win.hub.ui_set("welcomed", True)                # 關掉也算看過：不會每次打開都跳
        for job in (self._job, self._draw_job):
            if job is not None:
                try:
                    self.top.after_cancel(job)
                except tk.TclError:
                    pass
        self._job = self._draw_job = None
        super().close()
