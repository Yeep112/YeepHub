"""主視窗的首頁「封面牆」（v0.67.0，使用者 2026-12-26 選的方向 A）：要畫哪些封面、每張上面寫什麼、右邊那一塊列什麼、標題列怎麼排。

畫的部分在 gui_wall（Wall、Side）。每個軟體照舊有一張 Card（收更新、更新、AI 連線都還是走它），平常藏著，點「詳細」才放到右邊。
HubWindow 的 mixin；只 import gui_base、gui_dialogs、gui_cards、gui_wall、gui_fridge，不能 import gui。"""
from __future__ import annotations

import time
import tkinter as tk
from . import covers, estimate, localapps, looks, paint, sources
from .gui_base import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403
from .gui_coverpick import CoverDialog
from .gui_notes import notes_for
from .gui_cards import *  # noqa: F401,F403
from .gui_wall import *  # noqa: F401,F403
from .gui_wall import today
from .gui_fridge import *  # noqa: F401,F403

__all__ = ["WallMixin"]


class WallMixin:
    """首頁是封面牆時的方法。self.wall 是 None ＝ 現在是卡片、精簡或列表排法，這裡的都不會被叫到。"""

    wall = side = None
    home = "cards"               # 首頁的樣子："wall"（封面牆、冰箱）或 "cards"（卡片、精簡、列表）
    wall_style = "covers"        # 首頁是 "wall" 時："covers"（封面牆）或 "fridge"（冰箱，v0.69.0）；其他的都一樣
    side_aid = None              # 右邊正在看哪個軟體的完整卡片；None ＝ 總覽
    side_open = False            # 視窗很窄、右邊那一塊放不下時：現在是不是打開著（蓋過封面）
    side_mode = "off"            # beside（在旁邊）／over（蓋過封面）／off
    _side_was = False            # 看某個軟體的詳細之前，那一塊是不是打開著：回去時回到原來的樣子
    _side_y = 0.0                # 那時候捲到哪裡
    _picked_was = ("", "all")    # 上一次排版時的（搜尋的字, 分類）
    _wall_job = None
    _wall_ids = ()               # 封面現在的順序（開著的時候不會自己換位置）
    _wall_key = None

    WALL_PAD = 20

    def _load_home(self):
        """沒選過的人是封面牆；以前自己換成精簡、列表的照舊。"""
        home = self.hub.ui_get("home")
        if home not in ("wall", "cards"):
            home = "cards" if self.compact else "wall"
        self.home = home
        self.wall_style = "fridge" if self.hub.ui_get("wall_style") == "fridge" else "covers"

    # ---- 建畫面 ----
    def _wall_shell(self):
        """封面牆的骨架：標題列、提醒、（篩選＋封面｜右邊那一塊）、最下面一行。回傳標題列和篩選要放在哪。"""
        t, root = self.t, self.root
        root.configure(bg=t["wall"])
        pad = px(self, self.WALL_PAD)
        self.body = tk.Frame(root, bg=t["wall"])
        self.body.grid(row=2, column=0, sticky="nsew", padx=(pad - px(self, 5), 0), pady=(0, px(self, 15)))
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(1, weight=1)
        self.wall = (Fridge if self.wall_style == "fridge" else Wall)(self.body, self)
        self.wall.grid(row=1, column=0, sticky="nsew")
        self.side = Side(self.body, self)
        self.scroll = self.side.scroll
        self.inner = self.scroll.inner
        mine = str(self.wall)
        self.scroll.other = lambda w: self.wall.canvas if self.wall is not None and str(w).startswith(mine) else None
        self.scroll.on_view = self._lazy_shots_soon
        self.side_mode = "off"
        root.columnconfigure(0, weight=1)
        for r in range(4):
            root.rowconfigure(r, weight=1 if r == 2 else 0)
        return root, self.body

    def _guess_wall(self):
        """視窗還沒排版時封面牆會有多大：用視窗要開的大小算，第一次就畫對，不用先畫一次暫時的。"""
        w, h = self.win_size()
        pad = px(self, self.WALL_PAD)
        used = pad - px(self, 5) + px(self, Wall.GUTTER)
        if self.side_mode == "beside":
            used += px(self, Side.WIDTH) + pad
        top = int(float(self.header.cget("height"))) + px(self, 15)
        if self._filters_drawn and self._filters_drawn[0]:             # 軟體很多時上面那一排分類：先照這個寬度排，才知道多高
            self.filters.reflow(w - used - px(self, 5))
            top += int(self.filters.cget("height")) + px(self, 10)
        return w - used, h - top

    def _layout_wall(self, first_screen=False):
        """封面、右邊那一塊、篩選都照現在的資料排一次。一樣的不會重畫。"""
        if self.wall is None:
            return
        apps = self.hub.apps()
        for app in apps:
            if app["id"] not in self.cards:
                card = self.cards[app["id"]] = Card(self.side.host, self, app)
                card.v, card.unfilled = self.hub.view(app), True
        self._was = {}
        for aid in [a for a in self.cards if a not in {x["id"] for x in apps}]:
            self.cards.pop(aid).destroy()
        self._wall_filters()
        now = (self.search.get().strip(), self.filter)
        if now != self._picked_was and now != ("", "all") and self.side_mode == "over":
            self.side_open, self.side_aid = False, None     # 窄的視窗：開始找東西就讓封面出來（不然打了字，看到的還是蓋在上面的那一塊）
        self._picked_was = now
        self.place_side()
        if not self._hdr_w:                                 # 剛建好：先排標題列（高度定了，封面一次就畫對）
            self._draw_header()
        self._cols = 1
        self._show_covers()
        self._sync_side()
        self._show_card()
        if not self._fill_job and any(c.unfilled for c in self.cards.values()):
            self._fill_job = True
            self._later(60, self._fill_tick)                # 先讓封面出來，卡片的內容再慢慢做（v0.53.0 的做法）
        self._queue_header()

    def _show_covers(self):
        apps = {a["id"]: a for a in self.hub.apps()}
        views = {i: self.hub.view(a) for i, a in apps.items()}
        order = self.wall_order()
        shown = [i for i in order if self.matches(apps[i], views[i]) and self._in_group(apps[i])]
        picked = bool(self.search.get().strip()) or self.filter != "all"
        self._shown = set(shown)
        self.wall.guess = self._guess_wall()
        if not shown:
            title, sub, btns = self.empty_state()
            self.wall.show_empty(title, sub, btns)
            return
        self.wall.show(shown, {i: self.wall_look(apps[i], views[i]) for i in shown}, uniform=picked)

    def _in_group(self, app):
        if not self.filter.startswith("g:"):
            return True
        names = {g["id"] for g in self.hub.cfg.get("hub", {}).get("groups", [])}
        return (app.get("group") if app.get("group") in names else GROUP_OTHER) == self.filter[2:]

    # ---- 順序 ----
    def wall_order(self):
        """封面的順序：釘選的在前，再來常用的，還沒裝的在最後；自己拖過就照自己的。
        **開著的時候不會自己換位置**（點過一次就換地方的話，下次會點錯）：打開、換排序、釘選、拖曳時才重新算。"""
        apps = [a for a in self.hub.apps() if a.get("role") != "hub"]
        ids = [a["id"] for a in apps]
        custom = self.hub.custom_order() if self.sort == "custom" else []
        key = (self.sort, tuple(self.pins), tuple(custom))
        if key != self._wall_key:
            self._wall_key = key
            if custom:
                rank = {aid: i for i, aid in enumerate(custom)}
                self._wall_ids = sorted(ids, key=lambda i: rank.get(i, len(rank) + ids.index(i)))
            elif self.sort == "name":
                self._wall_ids = [a["id"] for a in sorted(apps, key=lambda a: a["name"].lower())]
            else:
                pins = {p: i for i, p in enumerate(self.pins)}
                there = {a["id"]: bool(self.hub.view(a)["is_installed"]) for a in apps}
                self._wall_ids = sorted(ids, key=lambda i: (0 if i in pins else 1 if there[i] else 2, pins.get(i, 0),
                                                            -self.hub.open_count(i), ids.index(i)))
        have = [i for i in self._wall_ids if i in ids]
        return have + [i for i in ids if i not in have]

    def wall_drop(self, aid, to):
        """把一張封面拖到另一張上面：放到那個位置，其他的往後（或往前）讓。"""
        order = self.wall_order()
        if aid not in order or to not in order or aid == to:
            return False
        i = order.index(to)
        order.remove(aid)
        order.insert(i, aid)
        self.set_wall_order(order)
        self.show_flash("換好了：以後照你排的順序" + ("，第一張最大" if i == 0 else ""))
        return True

    def set_wall_order(self, order):
        self.hub.set_order(order)
        self.sort = "custom"
        self.layout()

    def wall_step(self, aid, delta):
        """不用滑鼠也能換位置：往前／往後一格；delta＝None 放到第一張（最大的那張）。"""
        order = self.wall_order()
        if aid not in order:
            return
        i = order.index(aid)
        j = 0 if delta is None else max(0, min(len(order) - 1, i + delta))
        if i != j:
            order.insert(j, order.pop(i))
            self.set_wall_order(order)

    # ---- 每張封面寫什麼 ----
    def why_closed(self, card):
        """現在點了打不開的原因；打得開 → ""。和卡片上那顆「開啟」同一套（卡片還沒畫好時也問得到）。"""
        v = card.v or {}
        if card.app.get("role") == "hub":
            return "就是現在這個視窗"
        if card.open_btn is not None and not card.unfilled:
            return "" if not card.open_btn.instate(["disabled"]) else card.open_btn.reason or "現在打不開"
        if not v.get("is_installed"):
            return "這台電腦還沒安裝"
        if not v.get("can_open", True):
            return v.get("open_note") or "找不到啟動檔"
        return "正在忙：等這個動作做完" if card.busy and not card.opening else ""

    def today_words(self):
        """封面上會變的字（Daybook 的今天幾號）：預覽圖也用同一份。"""
        return today()

    def _tone(self, dim=False):
        """封面的顏色跟著外觀調一點：深色的暗一些、韓系的柔一些；還沒裝的淡掉。→ (函式, 名字)。"""
        base, page = self.t.get("cover_tone"), self.t["wall"]

        def tone(c):
            if base:
                c = covers.mix(c, base[0], base[1])
            return covers.mix(c, page, 0.55) if dim else c
        return (tone if base or dim else (lambda c: c)), (self.theme, dim)

    def wall_look(self, app, v):
        aid, card = app["id"], self.cards.get(app["id"])
        dim = not v["is_installed"] and not v["website_only"]
        tone, tone_key = self._tone(dim)
        cover, pic = covers.cover_for(app, self.t["accent"]), self.card_picture(aid)
        badge, pct = self._wall_badge(app, v, card)
        resume, last = self.hub.resume_of(aid), self.hub.last_opened(aid)
        what = "、".join(str(resume[k]) for k in sorted(resume, key=lambda k: k != "sample")[:1])
        busy = bool(card is not None and (card.busy or card.opening))
        closed = self.why_closed(card) if card is not None else ""
        action, icon = "開啟", "play"
        if card is not None and card.opening:
            action, icon = OPENING, None
        elif dim:
            action, icon = "安裝", "receive"
        elif closed and not busy:
            action, icon = "看怎麼開", None
        elif last or what:
            action = "接著用"
        fridge = self.wall_style == "fridge"
        first = bool(self._wall_ids) and aid == self._wall_ids[0] and not fridge
        stage = self.fridge_stage(v, card) if fridge else ""
        if badge is None and first and (last or what):        # 只有最大的那張寫；其他的乾乾淨淨
            badge = (f"上次做到 {what}" if what else f"{_ago(last)}用過", "quiet")
        desc = localapps.one_line(app)
        tip = desc + ("。" if desc and desc[-1] not in "。！？.!?" else "")
        tip += (f"還沒裝：點一下看怎麼裝" if dim else f"點一下接著上次的 {what}" if what and not closed else "")
        if fridge:                                             # 一顆很小、名字可能截短：滑過去寫全名
            tip = app["name"] + ("：" + tip if tip else "")
        live = today()
        return {"name": app["name"], "desc": desc if first else "", "badge": badge, "pct": pct, "action": action, "icon": icon,
                "go": None if busy else "receive" if dim else None if closed else "play", "tip": (tip + "\n" if tip else "") + ("右鍵或「⋯」：詳細、更多" if fridge else "右鍵或「⋯」：詳細、換位置、更多"),
                "cover": cover, "tone": tone, "picture": pic, "live": live, "stage": stage, "page_tone": self._tone()[0],
                "opening": bool(card is not None and card.opening),
                "art": (cover.key, tone_key, getattr(pic, "path", None)),
                "sig": (app["name"], desc if first else "", badge, None if pct is None else int(pct), action, icon, cover.key, tone_key,
                        getattr(pic, "path", None), live["day"])}

    def fridge_stage(self, v, card):
        """冰箱首頁掛在哪一層（fridgeplan.STAGES）：和右邊那一塊、封面左上角說的是同一件事，只是換成溫度。"""
        if not v["is_installed"] and not v["website_only"] or card is not None and card.fail:
            return "hot"
        owner, pend = self.hub.show_owner and v.get("owner"), v.get("pending") or {}
        if owner and has_pending(v):
            state = pend.get("ci_state")
            if v.get("can_receive") and v.get("rules_only"):
                return "cool" if card_status(v) == "update" else "cold"
            if state in ("running", "none") or v.get("receive_busy"):
                return "warm" if not (card is not None and card.busy) else "cool"
            return "cool" if v.get("can_receive") else "hot"
        return "cool" if card_status(v) == "update" or card is not None and card.busy and card.stage else "base"

    def _wall_badge(self, app, v, card):
        """封面左上角那一小塊寫什麼（最多一件，最要緊的先）：→ ((字, 語氣) 或 None, 進度 0～100 或 None)。"""
        if card is not None and card.busy and card.stage:
            return (("下載中" if card.stage == "download" else "安裝中") + f" {int(card.stage_pct or 0)}%", "new"), card.stage_pct or 0
        if card is not None and card.busy and (card.bg_receiving or card.recv_note):
            step = card.recv_step()
            return ("收更新中" + (f" {step[0]}／{step[1]}" if step else ""), "new"), card.recv_pct() if card.bg_receiving else None
        if card is not None and card.opening:
            return (OPENING, "new"), None
        if card is not None and card.fail:
            return ("沒有開起來", "bad"), None
        if self.hub.show_owner and v.get("receive_busy"):
            return ("收更新中", "new"), None
        if not v["is_installed"] and not v["website_only"]:
            return ("還沒裝", "quiet"), None
        if card is not None and card.finished():              # 剛收完：到右邊按「知道了」為止（v0.74.0；以前封面上看不出來）
            return ("收好了", "good"), None
        if self.hub.show_owner and v.get("receive_fail") and has_pending(v) and not v.get("receive_busy"):
            return ("上次沒收成", "bad"), None
        if self.focus_active():
            return None, None
        if self.hub.show_owner and wants_receive(v) and v.get("can_receive") and (v.get("pending") or {}).get("ci_state") not in ("running", "none"):
            return ("新的一版到了", "new"), None
        if card_status(v) == "update":
            return ("有新版", "new"), None
        if v.get("new_app"):
            return ("新加入", "new"), None
        if v.get("running"):
            return ("開著", "quiet"), None
        return None, None

    # ---- 點、選單 ----
    def wall_open(self, aid):
        """點封面＝打開（有上次做到哪就接著開，和以前的「今天」那一列一樣）；還沒裝、打不開的在右邊說明。"""
        card = self.cards.get(aid)
        if card is None:
            return
        if card.opening:
            self.open_app(card)                         # 正在打開：只說一聲，不會開第二個
            return
        if self.why_closed(card):
            self.show_detail(aid)
            return
        resume = self.hub.resume_of(aid)
        if resume:
            self.handoff(None, aid, dict(resume))
        else:
            self.open_app(card)

    def wall_menu_items(self, aid):
        card = self.cards[aid]
        out = []
        if not self.why_closed(card):
            resume = self.hub.resume_of(aid)
            if resume:
                out.append((f"接著上次的（{'、'.join(f'{k} {v}' for k, v in resume.items())}）", lambda: self.wall_open(aid)))
            out.append(("打開（從頭開始）" if resume else "打開", lambda: self.open_app(card)))
        elif card.app.get("role") != "hub" and not (card.v or {}).get("is_installed") and not (card.v or {}).get("website_only"):
            out.append(("安裝", card.on_install_default))
        out.append(("詳細（版本、更新、還原）", lambda: self.show_detail(aid)))
        out.append(None)
        if not self.wall.uniform and self.wall.MOVES:
            order = self.wall_order()
            if order and order[0] != aid:
                out.append(("放到最大的那一格", lambda: self.wall_step(aid, None)))
                out.append(("往前移（也可以直接拖）", lambda: self.wall_step(aid, -1)))
            if order and order[-1] != aid:
                out.append(("往後移", lambda: self.wall_step(aid, 1)))
        out.append(("取消釘選" if aid in self.pins else "釘選（排在前面）", lambda: self.unpin(aid) if aid in self.pins else self.pin(aid)))
        return out + self.cover_items(aid)

    # ---- 換封面（v0.71.0）----
    def cover_items(self, aid):
        """選單裡換封面的那幾項（封面的右鍵選單、詳細的「更多」同一份）。"""
        out = [("換封面…", lambda: self.open_cover(aid))]
        if (self.hub.ui_get("card_pics") or {}).get(aid) or (self.hub.ui_get("cover_picks") or {}).get(aid):
            out.append(("用回原本的封面", lambda: self.reset_cover(aid)))
        return out

    cover_dlg = None

    def open_cover(self, aid):
        if self.cover_dlg is not None:
            self.cover_dlg.close()
        self.cover_dlg = CoverDialog(self, self.cards[aid])
        return self.cover_dlg

    def reset_cover(self, aid):
        self.hub.set_cover(aid)
        if (self.hub.ui_get("card_pics") or {}).get(aid):
            self.set_card_picture(aid, None)
        self.cover_changed(aid)

    def cover_changed(self, aid):
        """換了封面：首頁那一張、右邊的小圖示、打開著的詳細跟著換，其他的不動。"""
        card = self.cards.get(aid)
        if card is not None:
            card.app, card._top_key = self.hub.app(aid), None
            card.queue_fit()
        self.wall_sync()

    def wall_menu(self, aid, e=None):
        m = tk.Menu(self.root, tearoff=0)
        for it in self.wall_menu_items(aid):
            m.add_separator() if it is None else m.add_command(label=it[0], command=it[1])
        try:
            m.tk_popup(e.x_root if e else self.root.winfo_pointerx(), e.y_root if e else self.root.winfo_pointery())
        finally:
            m.grab_release()

    # ---- 右邊那一塊放不放得下 ----
    def side_wanted(self):
        """右邊那一塊現在有沒有要說的：擁有者一直都有（收更新在這裡）；一般使用者有新版、正在裝、或正在看某個軟體時才出現。"""
        if self.side_aid is not None or self.hub.show_owner or self.wall_notes:
            return True
        return any(c.busy and c.stage or c.fail or (card_status(c.v) == "update" and not self.focus_active()) for c in self.cards.values() if c.v)

    def place_side(self):
        """在旁邊、蓋過封面、還是不畫。視窗寬度夠就放旁邊。回傳版面有沒有變。"""
        tall = self._tall()
        if self._was_tall is not None and tall != self._was_tall:           # 變矮、變高：分類那一排要不要畫跟著變
            self._was_tall = tall
            self._wall_filters()
            self._place_side()
            return True
        self._was_tall = tall
        return self._place_side()

    _was_tall = None

    def _tall(self):
        """視窗夠不夠高：很矮的時候分類那一排先不畫，位置留給封面（正在篩選時照樣畫，才取消得掉）。"""
        return self.win_size()[1] >= px(self, 560)

    def _place_side(self):
        w = self.win_size()[0]
        beside = w >= px(self, Side.WIDTH + 2 * self.WALL_PAD + 470)
        want = self.side_wanted()
        mode = "off" if not want else "beside" if beside else "over" if self.side_open else "off"
        if beside and self.side_aid is None:                # 放得下就在旁邊；之後縮窄時先看封面，不要一縮就被蓋住
            self.side_open = False
        if mode == self.side_mode:
            return False
        self.side_mode = mode
        pad = px(self, self.WALL_PAD)                       # 沒有右邊那一塊時封面排到最右邊，和標題列切齊（捲軸的位置剛好是留白）
        self.body.grid_configure(padx=(pad - px(self, 5), 0 if mode == "off" else pad))
        if mode == "off":
            self.side.grid_remove()
            self.wall.grid()
        elif mode == "beside":
            self.wall.grid()
            self.side.grid(row=0, rowspan=2, column=1, sticky="nse", pady=px(self, 5))
        else:
            self.wall.grid_remove()
            self.side.grid(row=0, rowspan=2, column=0, sticky="ns", pady=px(self, 5))
        self.wall_status()
        self._queue_header()
        return True

    def toggle_side(self):
        """窄的視窗：標題列那顆「N 個更新」⇄「← 封面」。"""
        self.side_open = not self.side_open
        if not self.side_open:
            self.side_aid = None
        self._turn()

    def show_detail(self, aid):
        """右邊換成這個軟體的完整卡片（版本、更新說明、還原、全部的按鈕）。回傳那張卡片。"""
        card = self.cards.get(aid)
        if card is None:
            return None
        if self.side_aid is None:
            self._side_was = self.side_open
            self._side_y = self.scroll.canvas.yview()[0]            # 回總覽時回到剛剛看的地方（v0.77.0）
        self.side_aid, self.side_open = aid, True
        self.wall_notes.pop(aid, None)
        with self._swap():                                          # 整塊一次換過去（v0.88.0）：以前舊的先不見、空一下、新的才出來
            if card.unfilled:
                card.refresh(self.hub.view(card.app))
            self.layout()
        return card

    def hide_detail(self):
        """回到打開之前的樣子：窄的視窗從封面打開的就回封面，從「N 個更新」那一塊打開的就回那一塊。"""
        self.side_aid = None
        self.side_open = self._side_was and self.side_mode == "over" and bool(self.side_wanted())
        self._turn()

    def _turn(self):
        with self._swap():
            self.layout()

    def wall_back(self):
        """Esc：正在看某個軟體 → 回總覽；窄的視窗右邊那一塊蓋著封面 → 收起來。回傳有沒有做事。"""
        if self.wall is None or self.side_aid is None and self.side_mode != "over":
            return False
        self.hide_detail() if self.side_aid is not None else self.toggle_side()
        return True

    def _show_card(self):
        """右邊的內容換成總覽或那張卡片。"""
        side, aid = self.side, self.side_aid if self.side_aid in self.cards else None
        for i, card in self.cards.items():
            if i != aid and card.winfo_manager():
                card.grid_remove()
        if aid is None:
            back = bool(side.host.winfo_manager())
            side.host.grid_remove()
            side.home.grid(row=0, column=0, sticky="ew")
            if back:
                self.root.update_idletasks()                         # 先知道總覽多高，才捲得到對的地方
                self.scroll.canvas.yview_moveto(self._side_y)
            return
        if not self.cards[aid].winfo_manager():
            side.home.grid_remove()
            side.host.grid(row=0, column=0, sticky="ew")
            card = self.cards[aid]
            card.grid(row=0, column=0, sticky="new", pady=(0, px(self, 6)))
            card.queue_fit()
            self.scroll.canvas.yview_moveto(0)

    # ---- 右邊列什麼 ----
    wall_notes = None            # 要讓使用者看到的訊息：{id: 文字}（打不開、更新失敗…），看過按掉就沒有

    def card_said(self, card, text, error):
        """卡片上的那一行訊息（Card.say）：卡片藏著的時候沒人看得到 → 出錯的寫在右邊，其他的在上面說一聲。"""
        aid = card.app["id"]
        if self.wall is None or (self.side_aid == aid and self.side_mode != "off"):
            return
        if error and text:
            self.wall_notes[aid] = text
        else:
            self.wall_notes.pop(aid, None)
            if text and not card.busy:
                self.show_flash(f"{card.app['name']}：{text.splitlines()[0]}", secs=8)
        self.card_touched(card)

    def _drop_note(self, aid):
        self.wall_notes.pop(aid, None)
        self.layout()

    def _receive_mins(self, v):
        lo, hi = (tuple(v.get("receive_time") or ()) + (None, None))[:2]
        return f"，約 {estimate.fmt_seconds((lo + hi) / 2)}" if lo is not None and hi is not None else ""

    def side_rows(self):
        """→ (數字, 一句話, [一格一格])。最要緊的在最上面：正在收的、收得了的、雲端還在測的、有新版的、要請 Claude 修的、可以晚點的。"""
        going, ready, testing, update, fix, later, notes = [], [], [], [], [], [], []
        order = [c.app["id"] for c in self.receive_cards()] if self.hub.show_owner else []
        cards = [self.cards[i] for i in order] + [c for i, c in self.cards.items() if i not in order]
        receiving = next((c for c in cards if c.busy and (c.bg_receiving or c.recv_note)), None)
        for c in cards:
            v, aid, app = c.v, c.app["id"], c.app
            if not v:
                continue
            row = {"aid": aid, "app": app, "title": app["name"], "open": lambda a=aid: self.show_detail(a)}
            pend = v.get("pending") or {}
            done = c.finished()
            if aid in self.wall_notes:
                log = self.hub.show_owner and v.get("receive_fail") and self.hub.receive_tail(aid)       # 沒收成：直接看紀錄（v0.75.0）
                notes.append(dict(row, kind="note", text=self.wall_notes[aid],
                                  btns=[("log", "看紀錄", "side", c.on_receive_log) if log else ("detail", "詳細", "side", lambda a=aid: self.show_detail(a)),
                                        ("ok", "知道了", "side_line", lambda a=aid: self._drop_note(a))]))
            elif c.fail:
                why = c.fail_why()["title"]
                notes.append(dict(row, kind="note", text=f"一打開就關掉了：{why}。" if why else "一打開就關掉了。再開一次試試；還是不行就看紀錄。",
                                  btns=[("log", "看紀錄", "side", c.on_show_log), ("ok", "知道了", "side_line", c.on_clear_fail)]))
            if c is receiving:
                going.append(dict(row, kind="going", lines=2, text=self._going_text(c), pct=c.recv_pct() if c.bg_receiving else 3,
                                  btns=[("log", "看進度", "soft", c.on_receive_progress)] if c.bg_receiving else []))
            elif c.busy and c.stage:
                going.append(dict(row, kind="loading", lines=2, text=c.stage_text or "準備中…", pct=c.stage_pct or 0,
                                  btns=[("cancel", "取消", "ghost", c.on_cancel)] if c.cancel is not None and c.stage == "download" else []))
            elif done:
                going.append(dict(row, kind="done", lines=2, text=c.finished_text(done), btns=[
                    ("what", "多了什麼", "soft", lambda a=aid: self.show_what(a)), ("ok", "知道了", "ghost", lambda a=aid: self.clear_finished(a))]))
            elif has_pending(v) and self.hub.show_owner and v.get("owner"):
                self._pending_row(c, v, pend, row, receiving, ready, testing, fix, later)
            elif v.get("unreleased"):                           # 推上去了，GitHub 卻沒做出安裝檔（v0.91.0）
                fix.append(dict(row, kind="fix", lines=4, text=v["unreleased"]["text"], btns=[("ask", "複製原因", "side_line", c.on_copy_ask)]))
            if card_status(v) == "update" and not v["dev_folder"] and not (c.busy and c.stage) and not self.focus_active():
                pub = v.get("published") or {}
                note = sources.brief((pub.get("notes") or [""])[0], 36)
                n = len(sources.notes_between(pub, v["installed"]))
                if n > 1 and note:
                    note = f"{n} 版一起換：{note}"
                update.append(dict(row, kind="update", lines=2, text=note or f"v{v['installed'] or '?'} → v{pub.get('version')}",
                                   btns=[("update", "更新", "solid" if not self.hub.show_owner else "soft", c.on_update),
                                         ("what", "改了什麼", "ghost", lambda a=aid: self.show_what(a))]))
        rows = notes + going + ready
        if len(ready) > 1 and receiving is None:
            times = [self.cards[r["aid"]].v.get("receive_time") or (None, None) for r in ready]
            known = [(t[0] + t[1]) / 2 for t in times if t[0] is not None and t[1] is not None]
            mins = f"，約 {estimate.fmt_seconds(sum(known))}" if len(known) == len(ready) else ""       # 一共要多久（v0.79.0）：先知道才好安排
            rows.append({"kind": "wide", "aid": None, "title": "", "text": "", "btns": [
                ("batch", f"一個一個收（{len(ready)} 個{mins}）", "side", self.open_receive_batch)]})
        rows += testing
        n_update = len(update)
        if update:
            if rows:
                rows.append({"kind": "section", "title": f"有新版　{n_update}"})
            if n_update > self.UPDATES_MAX + 2 and not self.side_all:         # 軟體很多時：先列幾個，其他按了才列
                update = update[:self.UPDATES_MAX] + [{"kind": "wide", "aid": None, "title": "", "text": "", "btns": [
                    ("more", f"還有 {n_update - self.UPDATES_MAX} 個", "side", self.show_all_updates)]}]
            rows += update
        if fix:
            rows.append({"kind": "section", "title": "要請 Claude 修"})
            rows += fix
        if later:
            rows.append({"kind": "section", "title": "只改了規則，可以晚點"})
            rows += later
        if 0 < len(rows) <= 2:                    # 只有一兩件事：下面空著的地方放剛換好的（v0.72.0）
            rows += self._fresh_rows([r["aid"] for r in rows if r.get("aid")])
        n = len(ready) + (1 if receiving is not None else 0)
        if n:
            return n, "個更新等你收" if receiving is None else f"個更新，正在收 {receiving.app['name']}", rows
        if testing and not update:
            return "", "有新版，剛才讀不到 GitHub" if all(r.get("miss") for r in testing) else "新版還在雲端測，好了會告訴你", rows
        if update:
            if rows and rows[0].get("kind") == "section":
                rows = rows[1:]
            return n_update, "個有新版", rows
        if notes:                                 # 有東西沒打開、沒收成：不能說「都收完了」（v0.76.0）
            return len(notes), "件事要你看", rows
        if any(r["kind"] == "loading" for r in going):
            return "", "正在換新版", rows
        if fix:
            return len(fix), "個要請 Claude 修", rows[1:] if rows[0].get("kind") == "section" else rows
        if not rows:
            rows = self._calm_rows()
        return "", ("都收完了" if self.hub.show_owner else "都是最新的"), rows

    UPDATES_MAX = 6
    side_all = False             # 「還有 N 個」按過了：全部列出來

    def show_all_updates(self):
        self.side_all = True
        self.wall_sync()

    def _going_text(self, c):
        step, left = c.recv_step(), c.receive_left() if c.bg_receiving else ""
        where = f"第 {step[0]}／{step[1]} 步" if step else c.recv_note
        return "　".join(x for x in (where, left) if x) or "收更新中…"

    def _pending_row(self, c, v, pend, row, receiving, ready, testing, fix, later):
        aid, state = c.app["id"], pend.get("ci_state")
        fail = v.get("receive_fail") or {}
        text = sources.pending_line(pend, (v.get("published") or {}).get("version")) or f"v{pend.get('version')}"
        miss = v.get("pending_miss")                            # 這次讀不到 GitHub，寫的是上次看到的（v0.90.2）
        if miss and v.get("pending_at"):
            text = f"{seen_at(v['pending_at'])}。{text}"
        if miss and miss.get("newer"):
            testing.append(dict(row, kind="testing", miss=True, lines=2, text="有新的一版，剛才讀不到 GitHub，過幾分鐘再檢查一次", btns=[]))
        elif v.get("receive_busy"):
            testing.append(dict(row, kind="folder", lines=2, text=v["receive_busy"], btns=[]))
        elif v.get("can_receive") and v.get("rules_only"):
            later.append(dict(row, kind="line", btns=[("receive", "收更新", "side", c.on_receive)]))
        elif v.get("can_receive") and state in ("running", "none"):
            at = v.get("pending_at")
            old = at and time.time() - float(at) > c.OLD_CI_S
            words = f"{time.strftime('%H:%M', time.localtime(float(at)))} 看的時候雲端還在測" if old else \
                "雲端還在測" + (ci_short(pend.get("ci_text", ""))[3:] if str(pend.get("ci_text", "")).startswith("還在跑（") or "剩" in ci_short(pend.get("ci_text", "")) else "")
            testing.append(dict(row, kind="testing", lines=2, text=words + "，全部通過才能收", btns=[]))
        elif v.get("can_receive"):
            why = (fail.get("why") or {}).get("title")
            btn = ("receive", ("再收一次" if fail else "收更新") + self._receive_mins(v), "solid", c.on_receive)
            btns = [btn, ("what", "改了什麼", "ghost", lambda a=aid: self.show_what(a))]
            text = f"上次沒收成：{why}" if why else text
            if receiving is not None:                           # 一次只收一個：說在等誰，不是按鈕自己不見
                turn = self._batch.index(aid) + 1 if aid in self._batch else 0                          # 一次選了好幾個：自己會接著收
                text = f"{receiving.app['name']} 收完就能收" if not turn else "接著收這個" if turn == 1 else f"排在第 {turn} 個，會自己接著收"
                btns = btns[1:]
            ready.append(dict(row, kind="ready", lines=3, text=text, btns=btns))
        elif state == "running":
            testing.append(dict(row, kind="testing", lines=2, text="雲端還在測，全部通過才能收", btns=[]))
        else:
            fix.append(dict(row, kind="fix", lines=3, text=(fail.get("why") or {}).get("title") or c.receive_reason(v),
                            btns=[("ask", "複製原因", "side_line", c.on_copy_ask)]))

    def _calm_rows(self):
        """沒事的時候（v0.72.0 重做；以前是一大塊空的）：這七天的長條、剛換好的幾個新版各多了什麼。
        都是這台電腦本來就存著的，只在畫面上，不給 AI。"""
        days, rows = self.hub.week_days(), []
        if any(a or b for _d, a, b in days):
            rows.append({"kind": "week", "aid": None, "days": days})
        return rows + self._fresh_rows()

    def _fresh_rows(self, already=()):
        """「剛換好的」：最近三天收好、更新好的，各寫一句多了什麼；點一下看全部。上面已經有那個軟體的一格就不再列。"""
        rows = []
        for aid, at in self.hub.fresh():
            card = self.cards.get(aid)
            if card is None or not card.v or aid in already:
                continue
            pub = card.v.get("published") or {}
            vers = self.hub.whats_new(aid, card.v.get("installed"))
            said = sources.brief(vers[0][2][0] if vers else (pub.get("notes") or [""])[0], 36)
            if len(vers) > 1:
                said = f"{len(vers)} 版一起：{said}"
            rows.append({"kind": "fresh", "aid": aid, "app": card.app, "title": card.app["name"], "lines": 2, "btns": [],
                         "text": said or f"v{pub.get('version') or card.v.get('installed')}，{_ago(at)}", "open": lambda a=aid: self.show_what(a)})
        return [{"kind": "section", "title": "剛換好的"}] + rows if rows else []

    def show_what(self, aid):
        """「改了什麼」「剛換好的」：打開寫得下的小視窗（v0.78.0；以前塞在右邊窄窄的那一塊）。"""
        return self.open_notes(aid)

    def see_what(self, card):
        """右邊的詳細按了「▾ 改了什麼」：展開的字在下面看不到的話捲過去（v0.77.0；放得下就不動）。"""
        if self.wall is not None and self.side_aid == card.app["id"] and card.what_at is not None:
            self._later(30, lambda: self._see_what(card.app["id"]))

    def _see_what(self, aid):
        card, canvas = self.cards.get(aid), self.scroll.canvas
        spot = card.what_at if card is not None and self.side_aid == aid else None
        if spot is None or not spot.winfo_exists():
            return
        self.root.update_idletasks()
        top, end = spot.winfo_rooty() - self.inner.winfo_rooty(), spot.winfo_rooty() + spot.winfo_height() - self.inner.winfo_rooty()
        room, total = canvas.winfo_height(), max(1, self.inner.winfo_height())
        if end > room:
            canvas.yview_moveto(max(0.0, min(top - px(self, 12), end - room + px(self, 12))) / total)

    def _sync_side(self):
        if self.side_mode == "off":
            return
        if self.side_aid in self.cards:
            n = sum(1 for r in self.side_rows()[2] if r["kind"] == "ready")
            self.side.head("", f"全部{f'（{n} 個等你收）' if n else ''}" if self.hub.show_owner or n else "收起來", back=self.hide_detail)
        else:
            number, words, rows = self.side_rows()
            self.side.head(number, words)
            self.side.fill(rows)

    # ---- 有變化就跟上 ----
    def card_touched(self, _card=None):
        """卡片有變（進度、狀態、訊息）：封面和右邊等一下一起跟上，很多張同時變也只做一次。"""
        if self.wall is None or self._wall_job is not None or self._closed:
            return
        self._wall_job = self.root.after(40, self._wall_tick)

    def _wall_tick(self):
        self._wall_job = None
        if self.wall is None or self._closed or self.defer("wall_sync", self.card_touched):
            return
        self.wall_sync()

    # ---- 天亮、天黑、換一天（v0.74.0）----
    _sky_was = None

    def sky_now(self):
        """封面上會跟著時間變的（太陽換月亮、日曆換數字）：和上次不一樣就換過來。回傳有沒有換。"""
        now = (covers.is_night(), today()["day"])
        was, self._sky_was = self._sky_was, now
        if was is None or was == now or self._closed or self.wall is None:
            return False
        self.wall_sync()
        return True

    def watch_sky(self):
        """算好下一次什麼時候會變，只醒來那一次，不一直看。電腦睡著過的話時間會晚，叫到前面時（on_focus_in）也看一次。"""
        self._safely(self.sky_now)
        self._later(int(covers.next_change() * 1000) + 1500, self.watch_sky)

    def wall_sync(self):
        if self._wall_job is not None:
            try:
                self.root.after_cancel(self._wall_job)
            except tk.TclError:
                pass
            self._wall_job = None
        if self.wall is None or not self.cards:
            return
        with self.hub.same_moment():
            if self.place_side():
                self.wall.guess = self._guess_wall()
            self._show_covers()
            self._sync_side()
            self._show_card()

    # ---- 篩選（軟體多的時候才出現）----
    MANY = 12

    def _wall_filters(self):
        apps = [a for a in self.hub.apps() if a.get("role") != "hub"]
        gl = self.hub.cfg.get("hub", {}).get("groups", [])
        names = {g["id"]: g["name"] for g in gl}
        count = {}
        for a in apps:
            g = a.get("group") if a.get("group") in names else GROUP_OTHER
            count[g] = count.get(g, 0) + 1
        missing = sum(1 for a in apps if not self.hub.view(a)["is_installed"])
        chips = [("all", "全部", len(apps))] + [("g:" + g, names.get(g, g), count[g]) for g in [x["id"] for x in gl] + [GROUP_OTHER] if count.get(g)]
        if missing and missing < len(apps):
            chips.append(("missing", "還沒裝", missing))
        if self.filter not in [c[0] for c in chips]:
            self.filter = "all"
        show = len(apps) > self.MANY and self._tall() or self.filter != "all"
        look = (show, chips, self.filter, self.sort, self.theme, self.ui_scale())
        if look == self._filters_drawn:
            return
        self._filters_drawn = look
        self.filters.clear()
        if not show:
            self.filters.grid_remove()
            return
        for key, name, n in chips:
            self.filters.add(Btn(self.filters, self, f"{name}　{n}", kind="chip_on" if self.filter == key else "chip", command=lambda k=key: self.set_filter(k)))
        self.filters.add(Btn(self.filters, self, dict(self.SORTS).get(self.sort, "排序：常用的在前"), kind="chip", command=self.toggle_sort))
        self.filters.grid(row=0, column=0, sticky="ew", padx=(px(self, 5), px(self, Wall.GUTTER)), pady=(0, px(self, 10)))

    # ---- 鍵盤 ----
    def wall_move(self, key):
        """方向鍵：往那個方向最近的一張。"""
        w = self.wall
        now = w.tiles.get(self.kb_aid)
        if now is None:
            first = w.order[0] if w.order else None
            return self.kb_select(first)
        cx, cy = now.x + now.w / 2, now.y + now.h / 2
        best = None
        for t in w.tiles.values():
            if t is now:
                continue
            dx, dy = t.x + t.w / 2 - cx, t.y + t.h / 2 - cy
            ahead, off, near = {"Right": (t.x - now.x - now.w, abs(dy), dx > 0), "Left": (now.x - t.x - t.w, abs(dy), dx < 0),
                                "Down": (t.y - now.y - now.h, abs(dx), dy > 0), "Up": (now.y - t.y - t.h, abs(dx), dy < 0)}[key]
            if ahead < 0 or not near:
                continue
            if best is None or ahead + off * 0.6 < best[0]:
                best = (ahead + off * 0.6, t.aid)
        return self.kb_select(best[1]) if best else self.kb_aid

    # ---- 標題列 ----
    def _search_h(self):
        """搜尋框多高。剛建好時框還沒算出自己多高（說自己是 1）：用裡面那個輸入框算，標題列、封面第一次就排對，不用重畫一次（v0.73.0）。"""
        info = self.search_entry.grid_info()
        return max(self.search_box.winfo_reqheight(), self.search_entry.winfo_reqheight() + 2 * int(info.get("ipady", 0)) + 2 * int(info.get("pady", 0)))

    def _draw_header_wall(self):
        """一排：名字、搜尋、幾顆按鈕；放不下時搜尋換到第二排。"""
        c, t = self.header, self.t
        w = c.winfo_width()
        if w <= 1:                                          # 視窗還沒排版：用要開的大小
            w = self.win_size()[0]
        w = max(w, 300)
        self._hdr_w = w
        c.delete("all")
        pad, gap = px(self, self.WALL_PAD), px(self, 8)
        self._side_button()
        btns = [b for b in self.hdr_btns]
        for b in (self.check_btn, self.looks_btn, self.more_btn, self.view_btn, self.recv_btn):
            if b is not None and b not in btns:
                b.place_forget()
        self._hdr_labels(False)
        title_w = self.f.h1.measure(self.hub.name)
        left = pad + title_w
        marks = [self.badge] if self.badge is not None and (self.hub.present or w >= px(self, 1080)) else []
        if self.focus_active():
            self.focus_badge.configure(text=self.focus_text() + "　✕")
            marks.append(self.focus_badge)
        left += sum(m.winfo_reqwidth() + px(self, 10) for m in marks)

        def wide():
            return sum(b.winfo_reqwidth() for b in btns) + 6 * max(0, len(btns) - 1)
        need = left + px(self, 16) + wide() + pad
        if w - need < px(self, 250):
            self._hdr_labels(True)
            need = left + px(self, 16) + wide() + pad
        for b in (self.looks_btn, self.ai_btn, self.check_btn):      # 還是放不下（很窄、螢幕放大）：先收這幾顆，「⋯」裡都有
            if need > w and b in btns:
                btns.remove(b)
                need = left + px(self, 16) + wide() + pad
        one = w - need >= px(self, 200)
        sh = self._search_h()
        bh = max([b.winfo_reqheight() for b in btns] or [1])
        row = max(sh if one else 0, bh, self.f.h1.metrics("linespace"))
        y = px(self, 16)
        mid = y + row // 2
        c.create_text(pad, mid, text=self.hub.name, font=self.f.h1, fill=t["text"], anchor="w")
        x = pad + title_w + px(self, 10)
        for m in marks:
            if isinstance(m, Pill):
                m.set_outer(t["wall"])
            elif isinstance(m, Btn):
                m.set_under(t["wall"])
            c.create_window(x, mid, window=m, anchor="w")
            x += m.winfo_reqwidth() + px(self, 10)
        bx = w - pad - wide()
        x1 = bx - px(self, 16)
        for b in btns:
            b.set_under(t["wall"])
            c.create_window(bx, mid, window=b, anchor="w")
            bx += b.winfo_reqwidth() + 6
        sx, sw, sy = (x + px(self, 8), x1 - x - px(self, 8), mid - sh // 2) if one else (pad, w - 2 * pad, y + row + gap)
        # 正在做的事（下載、收更新、剛剛說的一句話）：搜尋框右邊一顆膠囊；沒事的時候不畫
        isl = self.island
        isl.painter, isl.under, isl.hidden, isl.room = self.paint, lambda _x: t["wall"], False, None
        if isl.quiet() or not self._island_news():
            isl.hide()
        else:
            most = max(120, min(int(sw * 0.6), sw - px(self, 160)))         # 搜尋框至少留 150，字再長也不會蓋到它
            room = min(most, isl.natural_w())
            isl.align, isl.room = "right", room
            isl.place(sx + sw, sy + max(0, (sh - isl.base_h) // 2), most)
            sw = sw - room - px(self, 10)
        self.search_box.set_outer(t["wall"], t["wall"])
        c.create_window(sx, sy, window=self.search_box, anchor="nw", width=sw)
        wide_hint = sw > px(self, 460)
        self.search_hint.grid() if wide_hint else self.search_hint.grid_remove()
        room = sw - px(self, 62) - (self.search_hint.winfo_reqwidth() + px(self, 24) if wide_hint else 0)
        said = next((x for x in self.SEARCH_WORDS if self.f.body.measure(x) <= room), self.SEARCH_WORDS[-1])
        if self.search_ph.cget("text") != said:                 # 搜尋框變窄：換短一點的提示，不要切掉半個字
            self.search_ph.configure(text=said)
        h = (y + row if one else sy + sh) + px(self, 14)
        if isl.expanded:
            h = max(h, isl.y + isl.height() + px(self, 10))
        if int(float(c.cget("height"))) != h:
            c.configure(height=h)

    SEARCH_WORDS = ("找軟體，Enter 打開；也可以打「有新版」", "找軟體，Enter 打開", "找軟體")

    def wall_mark(self, text, command, color):
        """標題旁邊的小膠囊（專注中、展示模式），點一下結束。"""
        b = Btn(self.header, self, text, command=command, kind="flat", font=self.f.chip, color=color)
        b.configure(padx=px(self, 11), pady=px(self, 5))
        return b

    def _island_news(self):
        """膠囊有沒有話要說：正在做的事、剛剛的一句話、專注中。平常的總覽右邊那一塊就有，不說第二次。"""
        return bool(self.activities()) or self.focus_active()

    def _side_button(self):
        """右邊那一塊放不下（窄的視窗）→ 標題列一顆「N 個更新」，按了蓋過封面，再按回來。"""
        want = self.side_wanted() and self.side_mode != "beside"
        b = self.side_btn
        if not want:
            if b in self.hdr_btns:
                self.hdr_btns.remove(b)
                b.place_forget()
            return
        number, words, _rows = self.side_rows()
        text = "← 封面" if self.side_mode == "over" else f"{number} {'件事' if words.startswith('件') else '個更新'}" if str(number) else "更新"
        b.configure(text=text)
        if b not in self.hdr_btns:
            self.hdr_btns.insert(0, b)

    # ---- 最下面一行 ----
    def wall_status(self):
        """檢查時間：右邊那一塊在的時候寫在它下面，不在就寫在視窗最下面。"""
        if self.wall is None:
            return
        text = str(self.status.cget("text"))
        self.side.foot_lbl.configure(text=text.split("　·　")[0])
        if self.side_mode == "off":
            self.status.grid(row=3, column=0, sticky="ew")
        else:
            self.status.grid_remove()

    def draw_notice_wall(self, n, st):
        """標題列下面的提醒：圓角的一條，字在左、按鈕在右；窄的視窗按鈕放到下面。"""
        t = self.t
        box = RoundFrame(n, self, r=14, fill=t["warn_bg"], outer=t["wall"], padx=px(self, 16), pady=px(self, 10))
        box.grid(row=0, column=0, sticky="ew")
        box.columnconfigure(0, weight=1)
        lbl = Para(box, text=st["text"], font=self.f.body, fg=t["text"], bg=t["warn_bg"], anchor="w", justify="left", wraplength=px(self, 600))
        lbl.grid(row=0, column=0, sticky="ew")
        fl = None
        if st["buttons"]:
            fl = Flow(box, t["warn_bg"])
            for text, fn, kind in st["buttons"]:
                fl.add(Btn(fl, self, text, command=fn, kind="secondary" if kind == "flat" else kind))
        need = sum(b.winfo_reqwidth() for b in fl.items) + fl.hgap * (len(fl.items) - 1) + 1 if fl is not None else 0
        state = {}

        def fit(width):
            room = width - 2 * px(self, 16) - 8                 # 8：Label 自己的邊，加上量字一段一段四捨五入的誤差
            beside = fl is not None and room - need >= px(self, 420)
            words = max(px(self, 160), room - (need + px(self, 16) if beside else 0))
            lines = paint.break_text(self.f.body.measure, st["text"], words).split("\n")
            clip = len(lines) > 2 and self.root.winfo_height() < px(self, 620)       # 很矮的視窗：只留兩行，封面才有地方
            lbl.configure(text="\n".join(lines[:1] + [looks.clip_text(self.f.body, "".join(lines[1:]), words)]) if clip else st["text"])
            if state.get("beside") != beside and fl is not None:
                state["beside"] = beside
                box.columnconfigure(1, minsize=need + px(self, 12) if beside else 0)
                fl.grid(row=0 if beside else 1, column=1 if beside else 0, sticky="ew", padx=(px(self, 12) if beside else 0, 0),
                        pady=0 if beside else (px(self, 8), 0))
            _wrap(lbl, words)
        box.bind("<Configure>", lambda e: fit(e.width))
        lbl.bind("<Enter>", lambda e: str(lbl.cget("text")) != st["text"] and self.show_tip(lbl, st["text"]))
        lbl.bind("<Leave>", lambda e: self.hide_tip(lbl))
        fit(self.win_size()[0] - 2 * px(self, self.WALL_PAD))
        n.grid(row=1, column=0, sticky="ew", padx=px(self, self.WALL_PAD), pady=(0, px(self, 12)))

    def tell_new_home(self):
        """換了新首頁的第一次：說一聲怎麼用、怎麼換回去。以前自己換成精簡、列表的，首頁不會自己換：問一次要不要看看（v0.76.0）。只說一次。"""
        if self.hub.ui_get("wall_told") or self.notice_state or getattr(self.hub, "demo_root", None):
            return False
        self.hub.ui_set("wall_told", True)
        if not self.hub.store.section("opens"):                # 第一次用 Yeep Hub 的人沒看過舊的
            return False
        if self.wall is not None:
            self._say_wall("首頁換成封面牆了", "知道了")
        elif self.hub.ui_get("home"):                          # 自己從封面牆換回來的：看過了
            return False
        else:
            self.set_notice(f"首頁可以換成一整面封面了：點封面就打開，要收的更新都在旁邊。你選過「{self.back_name()}」，所以沒有自己換。", [
                ("看看封面牆", lambda: (self.set_view_mode("wall"), self._say_wall("這就是封面牆", "留著")), "primary"),
                ("不用", lambda: self.set_notice(None), "flat")])
        return True

    def back_name(self):
        """從封面牆換回去是哪一種排法（封面牆不動以前選的）。"""
        return "列表" if self.hub.ui_get("list", False) else "精簡" if self.hub.ui_get("compact", False) else "卡片"

    def _say_wall(self, first, ok):
        back = {"列表": "list", "精簡": "compact", "卡片": "normal"}[self.back_name()]
        me = next((a for a in self.hub.apps() if a.get("role") == "hub"), None)
        news = me is not None and len(notes_for(self.hub, me, self.hub.view(me))[2]) > 1               # 一次換了好幾版：看得到全部多了什麼（v0.79.0）
        self.set_notice(first + "：點封面就打開，按右鍵看更多，也可以拖著換位置。要收的更新都在右邊。", [
            (ok, lambda: self.set_notice(None), "primary"),
            ("這次多了什麼", lambda: self.open_notes(me["id"]), "flat") if news else
            ("看別的樣子", lambda: (self.set_notice(None), self.on_looks()), "flat"),
            ("換回" + self.back_name(), lambda: (self.set_notice(None), self.set_view_mode(back)), "flat")])
