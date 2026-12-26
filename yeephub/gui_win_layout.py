"""主視窗裡和排版有關的方法：上面的「今天」「常用」「組合」幾列、卡片怎麼排（欄數、分組、篩選、自訂順序、拖曳）。

v0.37.0 從 gui.py 的 HubWindow 拆出來（mixin）。只 import gui_base、gui_dialogs、gui_cards，不能 import gui。"""
from __future__ import annotations

import json
import tkinter as tk
from . import jumplist, localapps, looks, media, paint, shortcuts, sources
from .gui_base import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403
from .gui_cards import *  # noqa: F401,F403

__all__ = ["LayoutMixin"]


class LayoutMixin:
    """主視窗裡和排版有關的方法：上面的「今天」「常用」「組合」幾列、卡片怎麼排（欄數、分組、篩選、自訂順序、拖曳）。
    HubWindow 會繼承這個類別；這裡的方法照舊用 self.hub、self.cards…（v0.37.0 從 gui.py 搬出來，內容沒改）。"""

    _fill_job = False
    _tile_mark = None            # 拖啟動磚時畫的那條「放在這裡」的線

    def shelf_apps(self):
        """首頁上面的幾列：[(列的 id, 標題, [(軟體, 小字)])]。有新版（和等你收）的在最上面，再來最近開過，再來釘選。
        沒有東西的列不顯示（常用列例外：沒釘選時顯示怎麼釘選）。"""
        apps = {a["id"]: a for a in self.hub.apps()}
        out = []
        ups = []
        for a in self.hub.apps():
            v = self.hub.view(a)
            st = card_status(v)
            if wants_receive(v) and self.hub.show_owner:
                ups.append((a, f"待收 v{v['pending']['version']}"))
            elif st == "update":
                ups.append((a, f"v{v['installed'] or '?'} → v{(v.get('published') or {}).get('version')}"
                            if self.hub.owner_mode else "有新版"))
        if ups and self.hub.ui_get("shelf_updates", True) and not self.focus_active():
            out.append(("updates", ups))
        rec = [(apps[i], _ago(self.hub.last_opened(i))) for i in self.hub.recent(6) if i in apps]
        if rec and self.hub.ui_get("shelf_recent", True):
            out.append(("recent", rec))
        out.append(("pins", [(apps[p], "") for p in self.pins if p in apps]))
        names = dict(self.SHELVES)
        return [(k, names[k], items) for k, items in out]

    def update_highlight(self, app):
        """「今天」裡有新版那格的小字（v0.24.0 起）：「3 條說明」，不放被切掉的第一句；點了跳到卡片看完整說明。
        待收的看 worklog 那一段有幾點，有新版的看更新說明有幾條。"""
        if not self.hub.ui_get("shelf_highlight", True):
            return ""
        v = self.hub.view(app)
        n = 0
        if has_pending(v) and self.hub.show_owner:
            said = sources.pending_said(v.get("pending"))
            n = len(said["points"]) or (1 if said["title"] else 0)
            many = len(sources.pending_versions(v["pending"], (v.get("published") or {}).get("version")))
            if many > 1:
                return f"{many} 版一起"
        elif card_status(v) == "update":
            n = len((v.get("published") or {}).get("notes") or [])
        return f"{n} 條說明" if n else ""

    def dock_rows(self):
        """首頁上面實際畫的列（v0.24.0）：「有新版」和「最近開過」合成一列「今天」，有新版的排前面，
        同一個軟體只出現一次——釘在「★ 常用」的也算（v0.52.0：以前兩列各一塊一樣的），有新版就寫在常用那塊。下面是「★ 常用」。每格 (軟體, 小字, 它原本是哪一列)。沒有東西的「今天」不顯示。"""
        rows, today = [], []
        shelves = self.shelf_apps()
        news = {a["id"]: s for key, _t, items in shelves if key == "updates" for a, s in items}
        pins = [(a, news.get(a["id"], ""), "pins") for key, _t, items in shelves if key == "pins" for a, _s in items]
        seen = {a["id"] for a, _s, _k in pins}
        for key, _title, items in shelves:
            if key == "pins":
                continue
            for a, sub in items:
                if a["id"] in seen:
                    continue
                seen.add(a["id"])
                today.append((a, sub, key))
        if self.all_fit():
            # 不用捲就看得到全部（v0.61.0）：「今天」和下面的卡片是同一批軟體，不畫；自己釘的照舊，沒釘就連提示也不畫
            return [("pins", "★ 常用", pins)] if pins else []
        if today:
            rows.append(("today", "今天", today))
        rows.append(("pins", "★ 常用", pins))
        return rows

    ROW_FIT = {"list": 74, "compact": 154, "cards": 660}      # 一列（連間距）大約多高（100%）：算「一個畫面放不放得下」，寧可估高

    def all_fit(self):
        """不用捲就看得到全部的軟體嗎（不算「今天」那幾列）。看的是全部的軟體，不跟著搜尋、篩選變：打字的時候上面不會跳。"""
        gl = {g["id"] for g in self.hub.cfg.get("hub", {}).get("groups", [])}
        flat = self.compact and not self.list_mode
        closed = set() if flat else set(self.hub.ui_get("groups_closed", []) or [])
        count = {}
        for app in self.hub.apps():
            gid = "" if flat else app.get("group") if app.get("group") in gl else GROUP_OTHER
            count[gid] = count.get(gid, 0) + 1
        kind = "list" if self.list_mode else "compact" if self.compact else "cards"
        cols = max(1, self.columns())
        need = sum((0 if flat else 48) + (0 if gid in closed else -(-n // cols) * self.ROW_FIT[kind]) for gid, n in count.items())
        h = self.win_size()[1]
        try:
            head = int(float(self.header.cget("height")))
        except (AttributeError, tk.TclError, ValueError):
            head = 0
        head = head if head > 1 else px(self, 120)
        return px(self, need) <= h - head - px(self, 48 + 34)          # 篩選那一列、最下面那一行

    def empty_pin_hint(self, master):
        """常用列沒有東西時：一個虛線小格「＋ 按卡片的 ☆ 釘選」，滑鼠停在上面看完整說明。"""
        t = self.t
        text = "按卡片的 ☆ 釘在這裡"
        w = self.f.small.measure(text) + px(self, 28)
        h = px(self, DockTile.ICON + 10) + 2 * px(self, 10)      # 跟啟動磚一樣高
        c = tk.Canvas(master, width=w, height=h, bg=t["bg"], highlightthickness=0, bd=0)
        r = px(self, 12)
        pts = [1 + r, 1, w - 2 - r, 1, w - 2, 1, w - 2, 1 + r, w - 2, h - 2 - r, w - 2, h - 2, w - 2 - r, h - 2, 1 + r, h - 2,
               1, h - 2, 1, h - 2 - r, 1, 1 + r, 1, 1]
        c.create_polygon(pts, smooth=True, fill="", outline=_mix(t["border"], t["muted"], 0.6), dash=(4, 3))
        c.create_text(w // 2, h // 2, text=text, font=self.f.small, fill=t["muted"])
        c.bind("<Enter>", lambda e: self.show_tip(c, self.PIN_HINT))
        c.bind("<Leave>", lambda e: self.hide_tip(c))
        self.pin_hint = c
        return c

    _dock_drawn = None           # 上面幾列現在畫的是什麼（v0.56.0）：(樣子, 每格的小字)

    def _dock_sig(self, shelves):
        """上面幾列畫出來會不會不一樣：(樣子——有哪些磚、順序、顏色、寬度…, 每格的小字)。"""
        rows, subs = [], []
        for key, title, items in shelves:
            row = []
            for app, sub, kind in items:
                aid, v = app["id"], self.hub.view(app)
                card = self.cards.get(aid)
                subs.append(OPENING if card is not None and card.opening else sub)
                row.append((aid, kind, app["name"], app.get("color"), str(icon_of(app)), card_status(v), has_pending(v),
                            self.update_highlight(app) if kind == "updates" else "",
                            None if kind == "updates" else self.hub.resume_of(aid),
                            (v.get("data") or {}).get("items") if kind == "pins" and aid in self.hub.big_tiles() else None))
            rows.append((key, title, row))
        look = json.dumps([rows, self.hub.app_sets(), self.theme, self.ui_scale(),
                           bool(self.hub.show_owner)], ensure_ascii=False, default=str)
        return look, subs, self.view_width(exact=True)

    def _dock_touch(self, sig):
        """只有小字變了（「打開中…」「3 分鐘前」）→ 改字就好。畫不出一樣的 → False（整排重做）。"""
        old, tiles = self._dock_drawn, getattr(self, "_dock_order", [])
        if old is None or old[0] != sig[0] or len(old[1]) != len(sig[1]):
            return False
        if old[2] != sig[2] and not self._dock_refit(sig[2]):
            return False
        tiles = self._dock_order
        for tile, a, b in zip(tiles, old[1], sig[1]):          # 收成「＋N」的那幾個沒有磚：不用改
            if a != b and tile is not None and not tile.set_sub(b):
                return False
        self._dock_drawn = sig
        return True

    _dock_row = None             # 「今天」那一排怎麼排的（v0.62.0，_dock_refit 用）

    def _dock_spare(self, avail, side, title_w):
        """「今天」那一排放得下多寬、「＋N 個」要留多寬。"""
        return (avail - (title_w if side else 0)) - 24, self.f.chip.measure("＋99 個") + px(self, 44)

    def _dock_name_px(self, avail):
        return max(60, min(self.f.h3.measure("字" * 9), avail - 120))

    def _dock_refit(self, width):
        """只有視窗寬度變了（v0.62.0）：畫好的磚留著，多的位置才補幾塊、放不下的才收掉。
        以前最大化、還原一次就全部拆掉重做（8 塊磚、65 個小元件）。樣子要變的（標題換位置、有組合）→ False，整排重做。"""
        row, avail = self._dock_row, width - 2 * PAD
        if width <= 1 or [x for x in self.hub.app_sets() if x["apps"]]:
            return False
        if not self._dock_order and row is None and not self.dock.winfo_manager():
            self._dock_w = width                    # 整塊沒畫（一個畫面放得下）：寬度變了也一樣
            return True
        if row is None or row["side"] != (avail >= 760) or row["name_px"] != self._dock_name_px(avail):
            return False
        fl, items, tiles = row["flow"], row["items"], row["tiles"]
        row_w, more_w = self._dock_spare(avail, row["side"], row["title_w"])
        used, n = 0, 0
        for i in range(len(items)):
            if i == len(tiles):
                tiles.append(self._dock_tile(fl, items[i], row["name_px"]))
            w = tiles[i].est_width() + 10
            used += w
            if n and used > row_w - (0 if i == len(items) - 1 else more_w):
                used += more_w - w
                break
            n += 1
        for tile in tiles[n:]:
            tile.destroy()
        del tiles[n:]
        for w in fl.items:
            if w not in tiles:
                w.destroy()                         # 「＋N 個」、釘選的提示：重新算要不要
        fl.items = []
        self._dock_w = width
        self._dock_order[row["at"]:row["at"] + len(items)] = tiles + [None] * (len(items) - n)
        self._dock_fill(row, used, row_w)
        return True

    def _dock_tile(self, fl, item, name_px):
        app, sub, kind = item
        card = self.cards.get(app["id"])
        if card is not None and card.opening:
            sub = OPENING
        return DockTile(fl, self, app, name_px, sub=sub, shelf=kind,
                        note=self.update_highlight(app) if kind == "updates" else "",
                        resume=None if kind == "updates" else self.hub.resume_of(app["id"]))

    def _dock_fill(self, row, used, row_w):
        """把做好的磚排進那一排，後面接「＋N 個」或釘選的提示。"""
        fl, items, tiles, key = row["flow"], row["items"], row["tiles"], row["key"]
        if key != "pins":
            self.shelf_tiles, self.shelf_more = {}, {}
            for tile in (self.dock_tiles.items if self.dock_tiles else []):         # 常用那一排沒有動
                if isinstance(tile, DockTile):
                    self.shelf_tiles.setdefault(tile.shelf, []).append(tile)
        for tile in tiles:
            fl.add(tile)
            self.shelf_tiles.setdefault(tile.shelf, []).append(tile)
        hidden = [kind for _a, _s, kind in items[len(tiles):]]
        if hidden:
            has_up = "updates" in hidden
            go = (lambda: self.set_filter("receive" if self.hub.show_owner else "update")) \
                if has_up else self.open_palette
            more = Btn(fl, self, f"＋{len(hidden)} 個", kind="chip", command=go)
            more.configure(pady=max(4, (px(self, DockTile.ICON + 30) - self.f.chip.metrics("linespace")) // 2))
            fl.add(more)
            for kind in set(hidden):
                self.shelf_more[kind] = more
            self.shelf_more[key] = more
        if key == "pins":
            self.dock_tiles = fl
        elif row["hint"] and row["side"] and row_w - used > self.f.small.measure("按卡片的 ☆ 釘在這裡") + px(self, 28):
            # 有剩的位置才放：軟體比提示重要
            fl.add(self.empty_pin_hint(fl))

    def draw_dock(self):
        """上面幾列（今天、常用、組合）。一樣的就不重畫，只差小字就只改字（v0.56.0，使用者的影片：按一次「開啟」，
        整排磚先消失、變成色塊、再一個一個回來，2 秒才好）。"""
        d = self.dock
        if self.wall is not None:               # 封面牆（v0.67.0）：沒有上面那幾列，封面和右邊那一塊跟上就好
            self.wall_sync()
            return
        with self.hub.same_moment():
            sig = self._dock_sig(self.dock_rows())
            if self._dock_touch(sig):
                return
            self._dock_drawn = None
            self._draw_dock(d)
            self._dock_drawn = sig

    def _draw_dock(self, d):
        self._tile_mark = None
        self._dock_order = []
        self._dock_row = None
        try:
            for w in d.winfo_children():
                w.destroy()
        except tk.TclError:
            return
        t = self.t
        self._dock_w = self.view_width(exact=True)
        avail = (self._dock_w if self._dock_w > 1 else self.root.winfo_width() - 20) - 2 * PAD
        name_px = self._dock_name_px(avail)
        self.dock_tiles = None
        self.shelf_tiles = {}
        self.shelf_more = {}
        r = 0
        shelves = self.dock_rows()
        # 還沒釘選：提示接在「今天」那一排的最後面，不另外佔一列（v0.50.0）
        hint_here = len(shelves) > 1 and not shelves[-1][2]
        if hint_here:
            shelves = shelves[:-1]
        side = avail >= 760            # 寬的視窗：標題放左邊、同一行接軟體（少佔高度）；窄的放上面
        sets = [x for x in self.hub.app_sets() if x["apps"]]
        if not shelves and not sets:    # 一個畫面放得下全部、也沒有釘選和組合（v0.61.0）：整塊不佔位置
            self.set_btns = {}
            d.grid_remove()
            return
        title_w = max(self.f.h3.measure(f"{title}　99") for title in [x[1] for x in shelves] + ["組合"]) + 16
        d.columnconfigure(0, weight=0 if side else 1, minsize=title_w if side else 0)
        d.columnconfigure(1, weight=1 if side else 0)
        for key, title, items in shelves:
            gap = 0 if r == 0 else (10 if side else 12)
            tk.Label(d, text=f"{title}　{len(items)}" if items else title, font=self.f.h3, fg=t["sub"], bg=t["bg"],
                     anchor="w").grid(row=r, column=0, sticky="nw", pady=(gap + (px(self, 18) if side and items else 0), 0))
            if not side:
                r += 1
            fl = Flow(d, t["bg"], hgap=10, vgap=10)
            fl.grid(row=r, column=1 if side else 0, sticky="ew", pady=(gap if side else 8, 0))
            if items:
                one_row = key != "pins" and self._dock_w > 1      # 還不知道視窗多寬時先全部排（知道寬度後會重排）
                # 「今天」只排一行（v0.7.0 起）：放不下的收成「＋N」，點了看全部（少佔高度，卡片早點出現）
                row_w, more_w = self._dock_spare(avail, side, title_w)
                tiles, used = [], 0
                for i, item in enumerate(items):      # 一個一個做，放不下就停（以前先做全部再丟掉，v0.50.0）
                    tile = self._dock_tile(fl, item, name_px)
                    w = tile.est_width() + 10                     # 不等整個視窗排版（v0.10.0）
                    used += w
                    if one_row and tiles and used > row_w - (0 if i == len(items) - 1 else more_w):
                        used += more_w - w
                        tile.destroy()
                        break
                    tiles.append(tile)
                row = {"flow": fl, "items": items, "tiles": tiles, "key": key, "hint": hint_here, "side": side,
                       "title_w": title_w, "name_px": name_px, "at": len(self._dock_order)}
                self._dock_order += tiles + [None] * (len(items) - len(tiles))
                if one_row:
                    self._dock_row = row
                self._dock_fill(row, used, row_w)
            else:
                # 常用列空的（v0.24.0）：一個虛線小格，完整說明在滑鼠停留時（以前一段兩行的字）
                hint = self.empty_pin_hint(fl)
                fl.add(hint)                    # dock_tiles 還是 None：沒有釘選的軟體
            r += 1
        self.set_btns = {}
        if sets:                              # 一鍵打開一組軟體（v0.16.0）
            gap = 10 if side else 12
            tk.Label(d, text=f"組合　{len(sets)}", font=self.f.h3, fg=t["sub"], bg=t["bg"], anchor="w").grid(
                row=r, column=0, sticky="nw", pady=(gap + (6 if side else 0), 0))
            if not side:
                r += 1
            fl = Flow(d, t["bg"], hgap=8, vgap=8)
            fl.grid(row=r, column=1 if side else 0, sticky="ew", pady=(gap if side else 8, 0))
            for x in sets:
                names = "＋".join(self.hub.app(a)["name"] for a in x["apps"])
                b = Btn(fl, self, looks.clip_text(self.f.chip, f"▶ {x['name']}（{names}）", max(160, avail - 80)),
                        kind="chip", command=lambda n=x["name"]: self.open_app_set(n))
                b.configure(pady=8)
                b.bind("<Button-3>", lambda e, n=x["name"]: self.set_menu(n, e))
                b.bind("<Button-2>", lambda e, n=x["name"]: self.set_menu(n, e))
                fl.add(b)
                self.set_btns[x["name"]] = b
            r += 1
        d.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(PAD, 0))

    def handoff(self, frm, to, ctx):
        """帶著資料打開另一個軟體（v0.17.0）：放一封「open」訊息到對方的收件匣；對方沒開就幫你打開，
        開著的話它回到前面時就會照著打開（Yeep Hub 叫不了別的軟體的視窗到前面）。"""
        mid = self.hub.open_with(to, ctx, frm=frm)
        if not mid:
            self.show_flash("傳不過去：這台電腦的收件匣寫不進去", force=True)
            return None
        card = self.cards.get(to)
        name = card.app["name"] if card else to
        running = bool(card and card.v and card.v.get("running"))
        if card is not None and not running and card.open_btn is not None and not card.open_btn.instate(["disabled"]):
            self.open_app(card)
            self.show_flash(f"打開 {name}，它會照著打開：{'、'.join(f'{k} {v}' for k, v in ctx.items())}", force=True)
        else:
            self.show_flash(f"已經傳給 {name}：切到 {name} 就會打開（{'、'.join(f'{k} {v}' for k, v in ctx.items())}）",
                            force=True)
        return mid

    def handoff_all(self, ids, ctx, later=None):
        """同一份資料（樣品編號）一次交給好幾個軟體（v0.61.0）：一個一個來、間隔和「組合」一樣，不會同時搶。"""
        later = later or self._later
        ids = [i for i in ids if i in self.cards]
        for n, to in enumerate(ids):
            later(n * self.SET_GAP_MS, lambda to=to: self.handoff(None, to, ctx))
        return ids

    def open_app_set(self, name, later=None):
        """依序打開組合裡的軟體（一個一個、間隔 1.5 秒，不會同時搶）；打不開的（沒裝、正在忙）跳過並說是哪個。"""
        later = later or self._later
        hit = next((x for x in self.hub.app_sets() if x["name"] == name), None)
        if not hit:
            return []
        ok, skip = [], []
        for aid in hit["apps"]:
            card = self.cards.get(aid)
            if card is not None and card.open_btn is not None and not card.open_btn.instate(["disabled"]):
                ok.append(card)
            else:
                skip.append(self.hub.app(aid)["name"])
        for i, card in enumerate(ok):
            later(i * self.SET_GAP_MS, lambda c=card: self.open_app(c))        # open_app 自己找現在的那張卡片
        msg = f"打開「{name}」：" + ("、".join(c.app["name"] for c in ok) if ok else "沒有可以打開的")
        if skip:
            msg += f"（{'、'.join(skip)} 現在打不開，跳過）"
        self.show_flash(msg, force=True)
        self.hub.log_event("set", None, msg, save=True)
        return [c.app["id"] for c in ok]

    def set_menu(self, name, e=None):
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label=f"打開「{name}」", command=lambda: self.open_app_set(name))
        m.add_separator()
        m.add_command(label=f"拿掉組合「{name}」（軟體不動）", command=lambda: (self.hub.remove_from_set(name),
                                                                         self.draw_dock()))
        try:
            m.tk_popup(e.x_root if e else self.root.winfo_pointerx(), e.y_root if e else self.root.winfo_pointery())
        finally:
            m.grab_release()

    def ask_add_to_set(self, aid, answer=None):
        """卡片「⋯」→「加入一鍵組合…」：打一個名字（已經有的組合在下拉裡）。"""
        names = [x["name"] for x in self.hub.app_sets()]
        name = ask_text(self, "加入哪個組合？", "同一組的軟體可以從上面的「組合」一鍵依序打開，例如「量測」＝LowTempAnalysis＋Inspectr。"
                                           "打新的名字就是新的組合。", names[0] if names else "", max_len=self.hub.SET_NAME_MAX,
                        answer=answer, choices=names or None)
        if not name or not name.strip():
            return None
        hit = self.hub.add_to_set(name.strip(), aid)
        self.draw_dock()
        self.show_flash(f"已加入「{hit['name']}」：" + "＋".join(self.hub.app(a)["name"] for a in hit["apps"]), force=True)
        return hit

    def jump_to(self, aid):
        """捲到軟體的卡片（看不到就先清掉搜尋和篩選）。封面牆：右邊打開那張卡片。"""
        if self.wall is not None:
            return self.show_detail(aid)
        card = self.cards.get(aid)
        if card is None or not card.winfo_ismapped():
            self.search.set("")
            self.filter = "all"
            gid = (card.app.get("group") if card is not None else None)
            closed = list(self.hub.ui_get("groups_closed", []) or [])
            if closed:                         # 收起來的分組：要跳過去就先展開那一組（v0.15.0）
                names = {g["id"] for g in self.hub.cfg.get("hub", {}).get("groups", [])}
                gid = gid if gid in names else GROUP_OTHER
                if gid in closed:
                    closed.remove(gid)
                    self.hub.ui_set("groups_closed", closed)
            self.layout()
            self.root.update_idletasks()
            card = self.cards.get(aid)
        if card is not None:
            self.scroll_to(card)
        return card

    def pin(self, aid):
        if aid not in self.pins:
            self.hub.toggle_pin(aid)
        self.pins = self.hub.pins()
        card = self.cards.get(aid)
        if card is not None:
            card.pin_btn.configure(text="★")
        self.draw_dock()

    def dock_open(self, aid, resume=None):
        """點了常用列的軟體：可以開就打開，不然捲到它的卡片。resume（v0.37.0）＝上次做到哪：帶著它打開（和卡片「⋯」的「帶到…」同一條路）。"""
        if self.wall is not None:
            self.wall_open(aid)
            return
        card = self.cards.get(aid)
        if card is None or not card.winfo_ismapped():
            self.search.set("")
            self.filter = "all"
            self.layout()
            self.root.update_idletasks()
            card = self.cards.get(aid)
        if card is None:
            return
        if card.opening:
            self.open_app(card)               # 正在打開：只說一聲，不會開第二個（v0.53.0）
            return
        can_open = card.open_btn is not None and not card.open_btn.instate(["disabled"])
        if resume and (can_open or (card.v or {}).get("running")):
            self.handoff(None, aid, dict(resume))
        elif can_open:
            self.open_app(card)
        else:
            self.scroll_to(card)

    def scroll_to(self, card):
        if self.wall is not None:
            self.show_detail(card.app["id"])
            return
        try:
            self.root.update_idletasks()
            total = max(1, self.inner.winfo_height())
            y = card.winfo_rooty() - self.inner.winfo_rooty()
            self.scroll.canvas.yview_moveto(max(0.0, (y - PAD) / total))
            card.configure(highlightbackground=self.t["accent"])
        except tk.TclError:
            pass

    def move_pin(self, aid, delta):
        self.hub.move_pin(aid, delta)
        self.pins = self.hub.pins()
        self.draw_dock()

    # ---- 常用列的磚：拖著換位置、放大（v0.52.0）----
    def _tile_target(self, tile, x, y):
        """拖到 (x, y) 放開會放在哪一塊前面：(那塊磚或 None＝最後, 線要畫在哪一塊的哪一邊)。離開常用列太遠 → 不動。"""
        tiles = [w for w in (self.dock_tiles.items if self.dock_tiles else []) if isinstance(w, DockTile)]
        if not tiles:
            return None
        fl = self.dock_tiles
        far = px(self, 60)
        if not (fl.winfo_rooty() - far <= y <= fl.winfo_rooty() + fl.winfo_height() + far):
            return None
        best = min(tiles, key=lambda w: (abs(w.winfo_rooty() + w.winfo_height() / 2 - y) * 4
                                         + abs(w.winfo_rootx() + w.winfo_width() / 2 - x)))
        after = x > best.winfo_rootx() + best.winfo_width() / 2
        i = tiles.index(best) + (1 if after else 0)
        return (tiles[i] if i < len(tiles) else None), best, after

    def tile_drag(self, tile, x, y):
        hit = self._tile_target(tile, x, y)
        if self._tile_mark is None:
            self._tile_mark = tk.Frame(self.dock_tiles, bg=self.t["accent"], width=px(self, 4))
            self._tile_mark.wrap = False
            tile._shade(paint.mix(tile.color, self.t["bg"], 0.45))
            tile.configure(cursor="fleur")
        if hit is None:
            self._tile_mark.place_forget()
            return None
        _before, best, after = hit
        w = px(self, 4)
        gap = (self.dock_tiles.hgap + w) // 2
        self._tile_mark.place(x=max(0, best.winfo_x() + (best.winfo_width() + gap - w if after else -gap)), y=best.winfo_y(),
                              width=w, height=best.winfo_height())
        self._tile_mark.lift()
        return hit[0]

    def tile_drop(self, tile, x, y):
        hit = self._tile_target(tile, x, y)
        if self._tile_mark is not None:
            self._tile_mark.destroy()
            self._tile_mark = None
        aid = tile.app["id"]
        old = list(self.pins)
        if hit is not None and hit[0] is not tile:
            self.pins = self.hub.place_pin(aid, hit[0].app["id"] if hit[0] is not None else None)
        if self.pins == old:
            tile._shade(tile.color)
            tile.configure(cursor="hand2")
            return False
        self.draw_dock()
        return True

    def toggle_big_tile(self, aid):
        big = self.hub.toggle_big_tile(aid)
        self.draw_dock()
        return big

    def unpin(self, aid):
        if aid in self.pins:
            self.hub.toggle_pin(aid)
        self.pins = self.hub.pins()
        card = self.cards.get(aid)
        if card is not None:
            card.pin_btn.configure(text="☆")
        self.draw_dock()

    def summary(self):
        views = [self.hub.view(a) for a in self.hub.apps()]
        n_up = sum(1 for v in views if card_status(v) == "update")
        n_recv = sum(1 for v in views if wants_receive(v))
        n_inst = sum(1 for v in views if v["is_installed"])
        # v0.52.0：只說「現在要不要做什麼」；一共幾個、裝了幾個在下面的篩選就有
        parts = [f"{n_up} 個有新版" if n_up else "都是最新版" if n_inst else f"{len(views)} 個軟體，挑一個開始"]
        if self.hub.show_owner:
            parts.append(f"{n_recv} 個等你收" if n_recv else "沒有等你收的")
        return "　·　".join(parts)

    def _head_wrap(self):
        """分組標題、空白狀態最多可以多寬（視窗還沒排好時用視窗的寬度估）。"""
        width = self.view_width()
        return max(160, width - 2 * PAD - 12)

    def _relayout_cols(self):
        self._layout_job = None
        if self.wall is not None:
            self.layout()
            return
        if self.columns() != self._cols:
            self.layout()
        else:
            wrap = self._head_wrap()             # 欄數沒變（例如列表排法永遠一欄）：分組標題的寬度還是要跟著視窗
            for sec in self.sections.values():
                try:
                    sec["head"].configure(wraplength=wrap)
                except tk.TclError:
                    pass
        if abs(self.scroll.canvas.winfo_width() - getattr(self, "_dock_w", 0)) > 40:
            self.draw_dock()            # 視窗寬度變很多：上面幾列的名字重新截、標題改放左邊或上面

    ROW_SLACK = 120      # 同一列的卡片：矮的比最高的矮超過這麼多（× 螢幕縮放）就不拉長

    def queue_even_rows(self):
        """排一次 even_rows（好幾張卡片同時改也只做一次；關視窗時跟著取消）。"""
        if getattr(self, "_even_job", False) or getattr(self, "_closed", False) or not hasattr(self, "_later_jobs"):
            return
        self._even_job = True
        hold = getattr(self, "_hold", None)
        if hold is None or not hold.depth:              # 排好了才畫的那一段裡：出來之前就會做（still）
            self._later(30, self.even_rows)

    def even_rows(self):
        """同一列的卡片一樣高，按鈕才對得齊；但矮的那張比最高的矮太多時不拉長（v0.41.0，使用者 2026-12-23 的截圖：
        隔壁卡片字很多，這張中間空了一大片），照自己的高度靠上放。回傳照自己高度放的卡片 id。"""
        self._even_job = False
        rows = {}
        for aid, card in self.cards.items():
            try:
                if card.winfo_manager() != "grid":
                    continue
                info = card.grid_info()
                rows.setdefault((str(card.master), int(info["row"])), []).append((aid, card, info))
            except (tk.TclError, KeyError, ValueError):
                continue
        slack = int(self.ROW_SLACK * self.ui_scale())
        short, again = set(), False
        tall = {aid: card.own_height() for items in rows.values() for aid, card, _i in items}
        again, self._even_seen = tall != getattr(self, "_even_seen", None), tall     # 高度剛剛才變：Tk 可能還沒算完，等一下再看一次（v0.56.0）
        for items in rows.values():
            again = self._line_up([card for _a, card, _i in items]) or again
            top = max(card.own_height() for _a, card, _i in items)
            for aid, card, info in items:
                want = "nsew" if top - card.own_height() <= slack else "new"
                if want == "new":
                    short.add(aid)
                if set(str(info.get("sticky", ""))) != set(want):
                    card.grid_configure(sticky=want)
        if again:                       # 名字、說明那兩段的高度改了：卡片高度跟著變，再看一次
            self.queue_even_rows()
        return short

    def _line_up(self, cards):
        """同一列的「開啟」放在同一條線上（v0.50.0）：標籤多一行、說明多一行的那張有多高，旁邊的就留多高。
        只看名字和說明自己要的高度（不受這裡改的影響），所以改一次就穩定。回傳有沒有改。"""
        changed = False
        if self.list_mode:
            head = tag = 0
        else:
            head = max(c.head.winfo_reqheight() for c in cards) + PAD - 4
            # 精簡排法裝好的那幾格沒有說明（v0.61.0）：藏起來的不算、也不幫它留位置，不然名字和按鈕中間空一大塊，
            # 旁邊點開一格時整列跟著變高
            tag = max([c.tag_lbl.winfo_reqheight() + 8 for c in cards if c.tag_lbl.winfo_manager()] or [0])
        for c in cards:
            want = (head, tag if self.list_mode or c.tag_lbl.winfo_manager() else 0)
            if getattr(c, "_lined", (0, 0)) != want:
                c._lined = want
                c.rowconfigure(1, minsize=want[0])
                c.rowconfigure(2, minsize=want[1])
                changed = True
        return changed

    _known_w = 0

    def view_width(self, exact=False):
        """捲動區多寬。整個畫面剛重建、還沒排版時量到的是 1：用重建前的寬度（v0.53.0；以前先照猜的排一次，知道寬度後
        啟動磚和卡片又重做一次）。exact：連重建前的都沒有就回 1，讓呼叫的人知道是猜的。"""
        width = self.scroll.canvas.winfo_width()
        if width <= 1:
            width = self.side.inside() if self.wall is not None else \
                self._known_w or (width if exact else self.root.winfo_width() - 20)
        return width

    def columns(self):
        if self.wall is not None:                    # 右邊那一塊：一次一張
            return 1
        width = self.view_width()
        avail = width - 2 * PAD
        if self.list_mode:
            return 1
        return columns_for(avail, self.compact, self.ui_scale())

    def ui_scale(self):
        """螢幕縮放：Tk 的 scaling（點 → 像素）÷ 96 DPI 的值。100% = 1.0、150% = 1.5（自我測試用 tk scaling 模擬）。"""
        k = getattr(self, "_scale", None)
        if k is None:                   # 問過就記著（圓角、圖示每個都要用；換螢幕縮放時 check_dpi 會整個 rebuild）
            try:
                k = max(1.0, float(self.root.tk.call("tk", "scaling")) * 72 / 96)
            except (tk.TclError, ValueError):
                return 1.0
            self._scale = k
        return k

    def tag_lines(self, width):
        """卡片的說明要留幾行（v0.50.0）：這個寬度下最長的那個要幾行（最多 2），同一列的按鈕才會對齊；都只要一行就不留空。"""
        key = (width, len(self.cards), self.f.body.metrics("linespace"))
        if getattr(self, "_tag_lines", (None, 1))[0] != key:
            n = max((paint.break_text(self.f.body.measure, localapps.one_line(c.app), max(100, width)).count("\n") + 1
                     for c in self.cards.values()), default=1)
            self._tag_lines = (key, min(2, n))
        return self._tag_lines[1]

    def card_width(self):
        """現在一張卡片該有多寬（照視窗寬度和欄數算）。"""
        width = self.view_width()
        if self.wall is not None:
            return max(120, width)
        if width < 100:
            # 視窗還沒排好（寬度是 1）：不能算成 120，字會換行成一條很高的字（v0.18.0；150% 時捲動區超過 32767，Linux BadAlloc）
            return int((MIN_ROW if self.compact else MIN_CARD) * self.ui_scale())
        cols = self._cols or self.columns()
        return max(120, (width - 2 * PAD - (cols - 1) * GAP) // cols)

    def matches(self, app, v):
        q = self.search.get().strip().lower()
        want = SEARCH_STATUS.get(q)                    # v0.30.0：搜尋框打「待收」「有新版」「沒裝」「已安裝」直接照狀態篩
        if want:
            st = card_status(v)
            ok = {"update": st == "update", "receive": has_pending(v), "missing": not v["is_installed"],
                  "installed": bool(v["is_installed"])}[want]
            if not ok:
                return False
        elif q:
            hay = " ".join([app["name"], app.get("tagline", ""), app.get("plain", ""), app["id"]]).lower()
            if q not in hay:
                return False
        st = card_status(v)
        return {"all": True, "update": st == "update", "receive": has_pending(v),
                "installed": v["is_installed"], "missing": not v["is_installed"]}.get(self.filter, True)       # g:<組>：封面牆自己看

    def ordered(self):
        apps = self.hub.apps()
        order = {a["id"]: i for i, a in enumerate(apps)}
        if self.sort == "name":
            return sorted(apps, key=lambda a: a["name"].lower())
        if self.sort == "custom":
            custom = {aid: i for i, aid in enumerate(self.hub.custom_order())}
            return sorted(apps, key=lambda a: (custom.get(a["id"], len(custom) + order[a["id"]]),))
        return sorted(apps, key=lambda a: (-self.hub.open_count(a["id"]), order[a["id"]]))

    # ---- 卡片拖曳換位置（v0.8.0，學 Homarr）：按住卡片的名字拖到別張卡片上放開 ----
    def drag_start(self, card, e):
        self._drag = {"card": card, "x": e.x_root, "y": e.y_root, "moving": False, "target": None}

    def drag_move(self, e):
        d = getattr(self, "_drag", None)
        if not d:
            return
        if not d["moving"] and abs(e.x_root - d["x"]) + abs(e.y_root - d["y"]) < 10:
            return
        d["moving"] = True
        d["card"].configure(highlightbackground=self.t["owner"], highlightthickness=2)
        target = self.card_at(e.x_root, e.y_root)
        if d["target"] is not None and d["target"] is not target:
            try:
                d["target"].configure(highlightbackground=self.t["border"], highlightthickness=1)
            except tk.TclError:
                pass
        d["target"] = target if target is not d["card"] else None
        if d["target"] is not None:
            d["target"].configure(highlightbackground=self.t["accent"], highlightthickness=3)
        self.status.configure(text=f"放開就把 {d['card'].app['name']} 放到"
                                   + (f" {d['target'].app['name']} 前面" if d["target"] else "原處"))

    def drag_end(self, e):
        d, self._drag = getattr(self, "_drag", None), None
        if not d or not d["moving"]:
            return False
        for c in (d["card"], d["target"]):
            if c is not None:
                try:
                    c.configure(highlightbackground=self.t["border"], highlightthickness=1)
                except tk.TclError:
                    pass
        self.show_status(self.errors)
        target = d["target"] or self.card_at(e.x_root, e.y_root)
        if target is None or target is d["card"]:
            return False
        self.move_card(d["card"].app["id"], target.app["id"])
        return True

    def move_card(self, aid, before_id=None):
        self.hub.move_card(aid, before_id)
        self.sort = "custom"
        self.layout()
        self.show_flash("已改成自訂順序（篩選那一排的「排序」可以換回來）")

    def nudge_card(self, aid, delta):
        """鍵盤也能換位置：在現在看到的順序裡往前／往後一格。"""
        seq = [a["id"] for _g, _l, apps in self.groups()[0] for a in apps]
        if aid not in seq:
            return
        i = seq.index(aid)
        j = max(0, min(len(seq) - 1, i + delta))
        if i == j:
            return
        before = seq[j] if delta < 0 else (seq[j + 1] if j + 1 < len(seq) else None)
        self.move_card(aid, before)

    def card_at(self, x, y):
        w = self.root.winfo_containing(x, y)
        while w is not None and not isinstance(w, Card):
            w = getattr(w, "master", None)
        return w

    def groups(self):
        """[(組的 id, 組名, [軟體])]：照 apps.json 的 groups，沒分組的放「其他」（釘選的在最上面的「常用」列）。"""
        gl = self.hub.cfg.get("hub", {}).get("groups", [])
        names = {g["id"]: g["name"] for g in gl}
        out, views = {}, {}
        for app in self.ordered():
            v = views[app["id"]] = self.hub.view(app)
            if not self.matches(app, v):
                continue
            gid = app.get("group") if app.get("group") in names else GROUP_OTHER
            out.setdefault(gid, []).append(app)
        keys = [g["id"] for g in gl] + [GROUP_OTHER]
        first = self.hub.ui_get("use_for", "")              # 第一次打開時說主要用在哪（v0.52.0）：那一組排前面
        if first in keys:
            keys = [first] + [k for k in keys if k != first]
        label = dict(names, **{GROUP_OTHER: GROUP_OTHER})
        rows = [(k, label[k], out[k]) for k in keys if k in out]
        if self.compact and not self.list_mode and rows:
            # 精簡排法（v0.61.0）：不分組、接著排（順序還是照分組）。每一組一個標題、最後一列又排不滿，8 個軟體就要多捲半個畫面
            rows = [(self.GROUP_FLAT, "", [a for _k, _l, apps in rows for a in apps])]
        return rows, views

    GROUP_FLAT = "（全部）"

    ROW_PX = {"list": 56, "compact": 150, "cards": 330}      # 一列大約多高（100%）：算第一個畫面看得到幾張
    FILL_N, FILL_MS = 3, 8

    def _first_screen(self, cols):
        """不用捲就看得到的卡片大約幾張（多算一列）。"""
        kind = "list" if self.list_mode else "compact" if self.compact else "cards"
        h = max(self.root.winfo_height(), 400)
        return cols * (1 + -(-h // px(self, self.ROW_PX[kind])))

    def _fill_tick(self):
        """接著畫還沒畫的卡片（v0.53.0）：一次幾張，中間讓滑鼠、鍵盤先做；已經被別的動作畫過的跳過。"""
        self._fill_job = False
        todo = [c for c in self.cards.values() if c.unfilled]
        with self.hub.same_moment():
            for card in todo[:self.FILL_N]:
                card.refresh(self.hub.view(card.app))
        if len(todo) > self.FILL_N:
            self._fill_job = True
            self._later(self.FILL_MS, self._fill_tick)
        elif todo:
            self.queue_even_rows()

    def layout(self, first_screen=False):
        with self.hub.same_moment():
            return self._layout(first_screen)

    def _layout(self, first_screen):
        try:
            if not self.inner.winfo_exists():
                return
        except (AttributeError, tk.TclError):
            return
        if self.wall is not None:
            return self._layout_wall(first_screen)
        t = self.t
        cols = self._cols = self.columns()
        self.draw_filters()
        groups, views = self.groups()
        keep = {g[0] for g in groups}
        for gid, sec in self.sections.items():       # 還要用的不先拿掉（v0.56.0）：以前每次都全部藏起來再放回去，整頁閃一下
            if gid not in keep:
                sec["frame"].grid_remove()
        visible = set()
        closed = set(self.hub.ui_get("groups_closed", []) or [])
        was_shown = getattr(self, "_shown", None)
        room = self._first_screen(cols) if first_screen else None
        r = 4                   # 0 是標題列、1 是提醒、2 是常用、3 是篩選
        for gid, label, apps in groups:
            sec = self.sections.get(gid)
            if sec is None:
                frame = tk.Frame(self.inner, bg=tall_bg(self.inner, t["bg"]))
                frame.columnconfigure(0, weight=1)
                # 分組標題：點整列（或 Tab 過來按 Enter）收起／展開，記住上次的狀態（v0.15.0）
                head = Para(frame, font=self.f.h2, fg=t["text"], bg=t["bg"], anchor="w", cursor="hand2",
                                takefocus=1, highlightthickness=1, highlightbackground=t["bg"],
                                highlightcolor=t["accent"])
                head.grid(row=0, column=0, sticky="ew", pady=(6, 8))
                for seq in ("<ButtonRelease-1>", "<Return>", "<space>"):
                    head.bind(seq, lambda e, g=gid: self.toggle_group(g))
                grid = tk.Frame(frame, bg=tall_bg(frame, t["bg"]))
                grid.grid(row=1, column=0, sticky="ew")
                sec = self.sections[gid] = {"frame": frame, "head": head, "grid": grid}
            shut = gid in closed and gid != self.GROUP_FLAT
            if gid == self.GROUP_FLAT:
                sec["head"].grid_remove()
            else:
                sec["head"].configure(text=group_title(label, apps, views, shut, self.hub.show_owner),
                                      wraplength=self._head_wrap(), justify="left")
            sec["frame"].grid(row=r, column=0, sticky="ew", padx=PAD, pady=(4, 6))
            r += 1
            grid = sec["grid"]
            if shut:                 # 收起：卡片照樣建好（收更新、跳到卡片都還找得到），只是整塊不顯示
                grid.grid_remove()
            else:
                grid.grid()
            for i in range(MAX_COLS):
                grid.columnconfigure(i, weight=1 if i < cols else 0, uniform="c" if i < cols else "")
            for i, app in enumerate(apps):
                card = self.cards.get(app["id"])
                if card is None or card.master is not grid:
                    if card is not None:
                        card.destroy()
                    card = self.cards[app["id"]] = Card(grid, self, app)
                    if room is None or (room > 0 and not shut):
                        card.refresh(views[app["id"]])
                    else:                       # 要捲才看得到的：等一下再畫（v0.53.0）
                        card.v, card.unfilled = views[app["id"]], True
                    if room is not None and not shut:
                        room -= 1
                c = i % cols
                spot = (i // cols, c, cols)
                if card.winfo_manager() != "grid" or getattr(card, "_spot", None) != spot:       # 位置沒變就不動它（高矮由 even_rows 決定）
                    card._spot = spot
                    card.grid(row=i // cols, column=c, sticky="nsew",
                              padx=(0 if c == 0 else GAP // 2, 0 if c == cols - 1 else GAP // 2), pady=(0, GAP))
                visible.add(app["id"])
                if not shut and was_shown is not None and app["id"] not in was_shown:
                    card.fade_in()          # 搜尋、篩選、展開分組後新出現的卡片
        for app in self.hub.apps() if self._was else ():     # 重建時：正在收、排著隊的剛好被搜尋或篩選藏起來，卡片照樣要有，不然會停在那裡（v0.86.0）
            old = self._was.get(app["id"])
            if app["id"] not in self.cards and old is not None and (old.busy or old.opening or app["id"] in self._batch):
                card = self.cards[app["id"]] = Card(self.inner, self, app)
                card.v, card.unfilled = self.hub.view(app), True
        self._was = {}
        for aid, card in self.cards.items():
            if aid not in visible:
                card.grid_remove()
        self._shown = {aid for g, _l, apps in groups if g not in closed or g == self.GROUP_FLAT for aid in (a["id"] for a in apps)}
        if not self._fill_job and any(c.unfilled for c in self.cards.values()):
            self._fill_job = True
            self._later(self.FILL_MS, self._fill_tick)
        self.queue_even_rows()
        if groups:
            self.empty.grid_remove()
        else:
            self.draw_empty()
            self.empty.grid(row=r, column=0, sticky="ew")
        self._queue_header()

    def empty_state(self):
        """沒有卡片可以顯示時：(一句話, 說明, [(按鈕字, 動作)])。"""
        q = self.search.get().strip()
        name = dict(self.FILTERS).get(self.filter, "")
        clear = ("清除搜尋", lambda: self.search.set(""))
        show_all = ("看全部", lambda: self.set_filter("all"))
        want = SEARCH_STATUS.get(q.lower()) if self.filter == "all" else None      # 打「有新版」而一個都沒有：不是找不到，是都更新好了（v0.76.0）
        if want:
            q, show_all = "", clear
        want = want or self.filter
        if q and self.filter != "all":
            return (f"「{name}」裡找不到「{q}」", "換個關鍵字，或在全部的軟體裡找。",
                    [clear, ("在全部裡找", lambda: self.set_filter("all"))])
        if q:
            return (f"找不到「{q}」", "可以打軟體的名字或簡介裡的字；指令（收更新、外觀…）在 Ctrl+K。",
                    [clear, ("打開指令面板", self.open_palette)])
        if want == "receive":
            return "沒有等你收的新版", "Claude 推了新的版本到 pending，這裡才會有。", [("檢查更新", lambda: self.start_refresh(
                auto=False)), show_all]
        if want == "update":
            own = self.wall is not None and any(card_status(c.v) == "update" for c in self.cards.values() if c.v and c.app.get("role") == "hub")
            return "軟體都是最新版", f"{self.hub.name} 自己有新版，在右邊那一塊。" if own else "沒有要更新的軟體。", [
                ("檢查更新", lambda: self.start_refresh(auto=False)), show_all]
        if want == "missing":
            return "全部都裝好了", "", [show_all]
        if want == "installed":
            return "還沒裝任何軟體", "", [show_all]
        if self.filter != "all":
            return f"「{name}」裡沒有軟體", "", [show_all]
        return "還沒有軟體", "把有 yeep.json 的資料夾加進來，或看怎麼接上 Yeep Hub。", [
            ("加資料夾…", self.on_add_folder), ("說明", self.open_dev_help)]

    def draw_empty(self):
        title, sub, btns = self.empty_state()
        self.empty_lbl.configure(text=title, wraplength=max(200, self.scroll.canvas.winfo_width() - 4 * PAD))
        self.empty_sub.configure(text=sub, wraplength=max(200, self.scroll.canvas.winfo_width() - 4 * PAD))
        for w in self.empty_btns.winfo_children():
            w.destroy()
        for i, (text, fn) in enumerate(btns):
            Btn(self.empty_btns, self, text, command=fn, kind="primary" if i == 0 else "secondary").grid(
                row=0, column=i, padx=4)
        return title

    _filters_drawn = None

    def draw_filters(self):
        if self.wall is not None:
            return self._wall_filters()
        views = [self.hub.view(a) for a in self.hub.apps()]
        counts = {"all": len(views),
                  "update": sum(1 for v in views if card_status(v) == "update"),
                  "receive": sum(1 for v in views if has_pending(v)),
                  "installed": sum(1 for v in views if v["is_installed"]),
                  "missing": sum(1 for v in views if not v["is_installed"])}
        issues = self.health_issues()
        look = (sorted(counts.items()), self.filter, self.sort, len(issues), self.hub.show_owner, self.theme, self.ui_scale())
        if look == self._filters_drawn and self.filters.items:      # 一樣就不重做（v0.56.0）
            return
        self._filters_drawn = look
        self.filters.clear()
        for key, name in self.FILTERS:
            if key == "receive" and not self.hub.show_owner:
                continue
            if key not in ("all",) and not counts[key] and self.filter != key:
                continue        # 沒有東西的篩選不顯示，免得一排都是 0
            self.filters.add(Btn(self.filters, self, f"{name}　{counts[key]}",
                                 kind="chip_on" if self.filter == key else "chip",
                                 command=lambda k=key: self.set_filter(k)))
        self.filters.add(Btn(self.filters, self, dict(self.SORTS).get(self.sort, "排序：常用的在前"),
                             kind="chip", command=self.toggle_sort))
        # v0.24.0：左邊是篩選和排序（chip），一條細線之後是動作（沒有框的 ghost），一眼分得出來；
        # 體檢沒事時只是一顆淡淡的「♥ 體檢」，有要注意的才變橘色、寫幾個
        sep = tk.Frame(self.filters, bg=self.t["border"], width=1, height=self.f.chip.metrics("linespace") + px(self, 10))
        sep.wrap = False
        self.filters.add(sep)
        self.filters.add(Btn(self.filters, self, "◷ 版本紀錄", kind="ghost", command=self.open_versions))
        # 體檢沒事時只有擁有者看得到（v0.52.0）：一般使用者有要注意的才出現；「⋯」裡一直都有。
        # 「指令 Ctrl+K」拿掉：搜尋框右邊本來就有同一顆
        self.health_btn = Btn(self.filters, self, ("♥ 體檢" if not issues else f"♥ 體檢：{len(issues)} 個要注意"),
                              kind="ghost" if not issues else "chip", command=self.open_health)
        if issues:
            self.health_btn.configure(fg=self.t["warn"])
            self.health_btn.fg_override = self.t["warn"]        # 滑鼠移過去也維持橘色
        if issues or self.hub.show_owner:
            self.filters.add(self.health_btn)

    def set_filter(self, key):
        if self.wall is not None and key in ("update", "receive"):      # 封面牆：這兩種本來就列在右邊
            self.side_aid, self.side_open = None, True
            key = "all"
        self.filter = key
        self.layout()
