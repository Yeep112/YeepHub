"""主視窗裡和鍵盤、指令面板（Ctrl+K）有關的方法，還有指令面板本身（Palette）。

v0.37.0 從 gui.py 的 HubWindow 拆出來（mixin）。只 import gui_base、gui_dialogs、gui_cards，不能 import gui。"""
from __future__ import annotations

import time
import tkinter as tk
from . import hotkey as HK
from . import sources
from .gui_base import *  # noqa: F401,F403
from .gui_dialogs import *  # noqa: F401,F403
from .gui_cards import *  # noqa: F401,F403

__all__ = ["KeysMixin", "Palette"]


class KeysMixin:
    """主視窗裡和鍵盤、指令面板（Ctrl+K）有關的方法，還有指令面板本身（Palette）。
    HubWindow 會繼承這個類別；這裡的方法照舊用 self.hub、self.cards…（v0.37.0 從 gui.py 搬出來，內容沒改）。"""

    def focus_search(self):
        if self.wall is None:
            self.scroll.canvas.yview_moveto(0)
        self.search_entry.focus_set()
        return "break"

    def open_first(self):
        """搜尋框按 Enter：打開第一個看得到、可以開的軟體。"""
        if self.wall is not None:
            aid = next((i for i in self.wall.order if not self.why_closed(self.cards[i])), None) or next(iter(self.wall.order), None)
            if aid is not None:
                self.wall_open(aid)
            return "break"
        for _gid, _label, apps in self.groups()[0]:
            for app in apps:
                card = self.cards.get(app["id"])
                if card is not None and card.open_btn is not None and not card.open_btn.instate(["disabled"]):
                    self.open_app(card)
                    return "break"
        return "break"

    def kb_cards(self):
        """畫面上看得到的卡片，照位置排（上到下、左到右）：[(y, x, card)]。"""
        out = []
        for c in self.cards.values():
            try:
                if c.winfo_ismapped():
                    out.append((c.winfo_rooty(), c.winfo_rootx(), c))
            except tk.TclError:
                pass
        return sorted(out, key=lambda t: (t[0], t[1]))

    def kb_select(self, aid):
        old, self.kb_aid = self.kb_aid, aid
        if self.wall is not None:
            self.wall.canvas.focus_set() if aid else None
            self.wall.pick(aid)
            return aid
        for a in (old, aid):
            c = self.cards.get(a) if a else None
            if c is not None:
                try:
                    c.configure(highlightbackground=c.edge())
                except tk.TclError:
                    pass
        if aid and aid in self.cards:
            self.scroll_to(self.cards[aid])
        return aid

    def kb_move(self, key):
        """方向鍵在卡片間移動（v0.32.0）：左右＝前一張／下一張；上下＝上一列／下一列裡最靠近的那張。"""
        if self.wall is not None:
            return self.wall_move(key)
        rows = self.kb_cards()
        if not rows:
            return None
        ids = [c.app["id"] for _y, _x, c in rows]
        if self.kb_aid not in ids:
            return self.kb_select(ids[0])
        i = ids.index(self.kb_aid)
        if key in ("Left", "Right"):
            j = max(0, min(len(ids) - 1, i + (1 if key == "Right" else -1)))
            return self.kb_select(ids[j])
        y0, x0, _c = rows[i]
        cand = [(y, x, c) for y, x, c in rows if (y > y0 + 4 if key == "Down" else y < y0 - 4)]
        if not cand:
            return self.kb_aid
        y1 = min(y for y, _x, _c in cand) if key == "Down" else max(y for y, _x, _c in cand)
        best = min((t for t in cand if abs(t[0] - y1) <= 4), key=lambda t: abs(t[1] - x0))
        return self.kb_select(best[2].app["id"])

    def kb_act(self, key):
        card = self.cards.get(self.kb_aid) if self.kb_aid else None
        if key == "Escape":
            return self.kb_select(None)
        if card is None:
            return None
        if self.wall is not None and key == "Return":
            self.wall_open(self.kb_aid)
            return key
        btn = {"Return": card.open_btn, "u": card.update_btn, "r": card.receive_btn}.get(key)
        if btn is None:
            return None
        try:
            if btn.instate(["disabled"]):
                return None
            btn.invoke()
        except tk.TclError:
            return None
        return key

    def on_key(self, e):
        """數字鍵 1–9：打開常用列的第幾個（游標在輸入框裡時不算，才能打字）。
        方向鍵選卡片，Enter 開啟、U 更新、R 收更新（一樣會先問你）、Esc 取消選取（v0.32.0）。"""
        if getattr(e, "keysym", "") in self.KB_KEYS:
            try:
                cls = e.widget.winfo_class()
                ours = e.widget.winfo_toplevel() is self.root
            except (tk.TclError, AttributeError):
                return None
            if (not ours or cls in ("Entry", "TEntry", "Text", "Spinbox", "TCombobox") or int(e.state) & 0x0004
                    or self.palette is not None):
                return None
            if e.keysym in ("Left", "Right", "Up", "Down"):
                self.kb_move(e.keysym)
                return "break"
            if e.keysym == "Escape" and self.wall_back():
                return "break"
            if self.kb_aid and (e.keysym != "Return" or cls not in ("Button", "TButton")):
                return "break" if self.kb_act(e.keysym) is not None or e.keysym == "Escape" else None
            return None
        if e.char and e.char in "123456789" and len(e.char) == 1:
            try:
                cls = e.widget.winfo_class()
            except (tk.TclError, AttributeError):
                return None
            if cls in ("Entry", "TEntry", "Text", "Spinbox", "TCombobox"):
                return None
            if e.widget.winfo_toplevel() is not self.root:
                return None
            if int(e.state) & 0x0004:            # Ctrl 按著
                return None
            pins = self.wall.order if self.wall is not None else [p for p in self.pins if self.hub.app(p)]     # 封面牆：第幾張
            i = int(e.char) - 1
            if i < len(pins):
                self.dock_open(pins[i])
                return "break"
        return None

    def open_palette(self):
        if self.palette is not None:
            try:
                self.palette.top.lift()
                self.palette.entry.focus_force()
                return "break"
            except tk.TclError:
                self.palette = None
        self.palette = Palette(self)
        return "break"

    def _card_do(self, aid, fn):
        """指令面板要對某張卡片做事：先讓卡片出現（捲過去），再按它的按鈕。"""
        def go():
            card = self.jump_to(aid)
            if card is not None:
                fn(card)
        return go

    def palette_items(self):
        """指令面板的項目：[{text, hint, keys, run}]。最近開過的、釘選的軟體排前面。"""
        items, acts = [], []
        apps = self.hub.apps()
        first = self.hub.recent(9) + [p for p in self.pins if p not in self.hub.recent(9)]
        order = {aid: i for i, aid in enumerate(first)}
        apps = sorted(apps, key=lambda a: (order.get(a["id"], 99), apps.index(a)))
        for a in apps:
            aid, name = a["id"], a["name"]
            v = self.hub.view(a)
            st = card_status(v)
            keys = f"{aid} {a.get('orig_name', '')} {a.get('tagline', '')} {a.get('plain', '')} open 開"
            if v["is_installed"] and not v["website_only"] or a.get("role") == "hub":
                pin = self.pins.index(aid) + 1 if aid in self.pins and self.pins.index(aid) < 9 else None
                items.append({"text": f"打開 {name}", "keys": keys,
                              "hint": f"按 {pin}" if pin else (_ago(self.hub.last_opened(aid)) or ""),
                              "run": lambda i=aid: self.dock_open(i)})
            else:
                items.append({"text": f"看 {name}", "keys": keys, "hint": "還沒裝" if st == "missing" else "",
                              "run": lambda i=aid: self.jump_to(i)})
            pub = (v.get("published") or {}).get("version")
            if st == "update":
                acts.append({"text": f"更新 {name} 到 v{pub}", "keys": f"{aid} update 更新", "hint": "有新版",
                             "run": self._card_do(aid, lambda c: self.start_update(c))})
                acts.append({"text": f"暫停更新 {name} 1 週", "keys": f"{aid} pause 暫停 略過", "hint": "",
                             "run": self._card_do(aid, lambda c: c.on_pause())})
            if has_pending(v) and self.hub.show_owner and v.get("owner"):
                acts.append({"text": f"收更新 {name} v{v['pending']['version']}", "keys": f"{aid} receive 收",
                             "hint": "擁有者・會先確認", "run": self._card_do(aid, lambda c: c.on_receive())})
        acts += [
            {"text": "檢查更新", "keys": "check refresh F5 查", "hint": "F5", "run": lambda: self.start_refresh(auto=False)},
            {"text": "版本紀錄：已發佈", "keys": "versions notes worklog 版本 紀錄", "hint": "",
             "run": lambda: self.open_versions("released")},
        ]
        if self.hub.show_owner:
            acts.append({"text": "版本紀錄：待收", "keys": "versions pending worklog 版本 待收", "hint": "擁有者",
                         "run": lambda: self.open_versions("pending")})
            if self.receive_cards():
                acts.append({"text": "一個一個收…", "keys": "receive all one by one 一個一個 收更新 依序", "hint": "擁有者・先勾要收的",
                             "run": self.open_receive_batch})
        acts += [{"text": f"外觀：{nm}", "keys": f"theme look {k} 外觀 主題", "hint": "現在用的" if k == self.theme else "",
                  "run": lambda k=k: self.set_theme(k)} for k, nm in THEME_ORDER]
        acts += [{"text": f"首頁：{nm[2:]}", "keys": f"home view {k} 首頁 排法", "hint": "現在用的" if k == self.view_mode() else "",
                  "run": lambda k=k: self.set_view_mode(k)} for k, nm in self.VIEW_MODES]
        acts += [
            {"text": "結束專注" if self.focus_active() else "專注模式（2 小時）",
             "keys": "focus 專注 安靜 勿擾 quiet", "hint": self.focus_text(),
             "run": self.focus_off if self.focus_active() else (lambda: self.focus_on(2))},
            {"text": "整理空間", "keys": "clean 清理 暫存 空間 cleanup", "hint": "", "run": self.do_housekeep},
            {"text": "加入既有資料夾…", "keys": "add folder yeep.json 加入 資料夾 locate", "hint": "", "run": self.on_add_folder},
            {"text": "動態", "keys": "activity history timeline 動態 紀錄 發生", "hint": "", "run": self.open_activity},
            {"text": "這週小結", "keys": "weekly review week 週 回顧 統計 小結 summary", "hint": "", "run": self.open_activity},
            {"text": "結束展示模式" if self.hub.present else "展示模式（藏起路徑、即時數據、擁有者按鈕）",
             "keys": "present demo projector 展示 投影 簡報 隱私 藏", "hint": "", "run": self.toggle_present},
            {"text": "結束 Yeep Hub", "keys": "quit exit close 結束 關閉 離開", "hint": "（按 ✕ 只會縮到工作列）",
             "run": self.quit_app},
            {"text": "體檢", "keys": "health doctor check 體檢 問題 健康", "hint": "", "run": self.open_health},
        ] + ([{"text": "收更新前檢查", "keys": "receive check 收更新 檢查 能不能收", "hint": "擁有者",
               "run": self.open_receive_check}] if self.hub.show_owner else []) + [
            {"text": "迷你列", "keys": "mini dock bar 迷你 邊緣 小工具列", "hint": "", "run": self.open_minibar},
            {"text": "外掛…", "keys": "plugin extension 外掛 擴充", "hint": "", "run": self.open_plugins},
            {"text": "匯出設定…", "keys": "export backup 匯出 備份 設定", "hint": "", "run": self.on_export},
            {"text": "匯入設定…", "keys": "import restore 匯入 還原 設定", "hint": "", "run": self.on_import},
            {"text": "換樣子…", "keys": "look theme view 換樣子 外觀 首頁 排法 預覽", "hint": "有預覽圖", "run": self.on_looks},
            {"text": "設定…", "keys": "settings preferences 設定 開關 選項", "hint": "", "run": self.open_settings},
            {"text": "第一次使用（裝哪幾個、自動更新、開機啟動）", "keys": "welcome first start 第一次 引導 開始 安裝",
             "hint": "", "run": self.open_welcome},
            {"text": "AI 連線…", "keys": "ai mcp claude 連線", "hint": "", "run": self.on_ai},
            {"text": "搜尋卡片", "keys": "search find 找", "hint": "Ctrl+F", "run": self.focus_search},
        ]
        for app in self.hub.apps():                    # 帶資料打開（v0.17.0）
            for to, name, ctx in self.hub.handoffs(app["id"]):
                acts.append({"text": f"用 {name} 打開 {app['name']} 現在的 {'、'.join(f'{k} {v}' for k, v in ctx.items())}",
                             "keys": f"handoff 帶 打開 {name} {app['name']} " + " ".join(ctx.values()), "hint": "帶資料",
                             "run": lambda f_=app["id"], to=to, ctx=ctx: self.handoff(f_, to, ctx)})
        for x in self.hub.app_sets():
            if x["apps"]:
                acts.append({"text": f"打開組合：{x['name']}", "keys": "set group 組合 一起 " + x["name"],
                             "hint": "＋".join(self.hub.app(a)["name"] for a in x["apps"]),
                             "run": lambda n=x["name"]: self.open_app_set(n)})
        for key, nm in self.FILTERS:
            if key == "receive" and not self.hub.show_owner:
                continue
            acts.append({"text": f"只看：{nm}" if key != "all" else "看全部", "keys": f"filter 篩選 {key}", "hint": "",
                         "run": lambda k=key: self.set_filter(k)})
        # 有東西要處理時，動作排在前面
        urgent = [x for x in acts if x["hint"] in ("有新版", "擁有者・會先確認")]
        rest = [x for x in acts if x not in urgent]
        return urgent + items + rest

    def palette_sample_items(self, q):
        """指令面板打樣品編號（例如 901、P038）→ 每個認得 sample 的軟體一列「用 X 打開」（v0.25.0）。
        只放一封帶 sample 的訊息（和卡片的「帶資料打開」一樣），對方沒開就幫你打開。"""
        q = (q or "").strip()
        if len(q) < 3 or " " in q or not self.SAMPLE_RE.match(q):
            return []
        out, ready = [], []
        for b in self.hub.apps():
            if "sample" in (b.get("accepts") or []):
                where = self.SAMPLE_WHERE.get(b["id"], "")
                out.append({"text": f"樣品 {q}：用 {b['name']} 打開" + (f"（{where}）" if where else ""),
                            "keys": "", "hint": "樣品編號",
                            "run": lambda to=b["id"]: self.handoff(None, to, {"sample": q})})
                card = self.cards.get(b["id"])
                if card is not None and (card.v or {}).get("is_installed"):
                    ready.append(b)
        if len(ready) > 1:          # v0.61.0：一次帶到同一顆樣品（以前要一個一個按）。和上面一樣只傳編號，只給這台電腦裝了的。
            # 放在最後一列：直接按 Enter 還是只開第一個，不會一下子開好幾個軟體
            out.append({"text": f"樣品 {q}：全部打開（{'、'.join(b['name'] for b in ready)}）", "keys": "", "hint": "樣品編號",
                           "run": lambda ids=[b["id"] for b in ready]: self.handoff_all(ids, {"sample": q})})
        return out

    def palette_deep_items(self):
        """指令面板找得到的「更新說明」和「動態」（v0.16.0，例如打「背景」找到哪一版加了背景收更新）。只讀這台電腦存的資料。"""
        out = []
        for app in self.hub.apps():
            pub, _ = self.hub.store.get_cache(app["id"], "published")
            pend, _ = self.hub.store.get_cache(app["id"], "pending")
            rows = []
            if pend and self.hub.show_owner:
                pts = (pend.get("worklog") or {}).get("points") or []
                rows.append((pend.get("version"), "待收", pts))
                rows += [(ver, "待收", notes) for ver, _d, notes in sources.pending_versions(pend, (pub or {}).get("version"))[1:]]
            if pub:
                rows.append((pub.get("version"), "", pub.get("notes") or []))
                rows += [(h[0], "", h[2] if len(h) > 2 else []) for h in (pub.get("history") or []) if h]
            for ver, tag, notes in rows:
                for n in notes:
                    n = one_line(n, 80)
                    if not n:
                        continue
                    out.append({"text": f"{app['name']} v{ver}：{n}", "hint": "待收的重點" if tag else "更新說明",
                                "keys": f"{app['name']} {ver} {n} 更新說明 版本",
                                "run": lambda a=app["id"], x=ver: self.open_notes(a, x)})          # 直接看那一版全部的說明（v0.80.0；以前只跳到卡片）
        for e in self.hub.events()[:200]:
            try:
                name = self.hub.app(e["app"])["name"] if e.get("app") else ""
            except KeyError:
                name = e.get("app") or ""
            when = time.strftime("%m/%d %H:%M", time.localtime(float(e.get("t", 0))))
            out.append({"text": f"{when} {name}{'：' if name else ''}{e.get('text', '')}"[:90], "hint": "動態",
                        "keys": f"{name} {e.get('text', '')} {e.get('kind', '')} 動態",
                        "run": lambda a=e.get("app"): self.open_activity(a)})
        return out


class Palette:
    """指令面板（Ctrl+K；Windows 在任何地方按 Ctrl+Alt+Y）：打字找軟體或動作，Enter 執行。
    動作都是畫面上本來就有的按鈕（收更新一樣先跳確認、擁有者才有），面板只是更快找到它。"""

    ROWS = 9

    def __init__(self, win):
        self.win = win
        root, t, f = win.root, win.t, win.f
        self.items = win.palette_items()
        self.shown, self.sel = [], 0
        line = _mix(t["surface"], t["text"], 0.16)              # 細的灰邊；兩個都要給：沒給 highlightcolor 的話，打字時（焦點在裡面）Tk 用全黑的
        self.top = top = tk.Toplevel(root, bg=t["surface"], highlightthickness=1, highlightbackground=line, highlightcolor=line)
        top.title(f"{win.hub.name}：指令")
        top.transient(root)
        top.resizable(False, False)
        top.columnconfigure(0, weight=1)
        top.protocol("WM_DELETE_WINDOW", self.close)
        box = RoundFrame(top, win, r=10, fill=t["surface2"])
        box.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 8))
        box.columnconfigure(1, weight=1)
        mag = win.paint.icon("search", px(win, 18), t["accent"], t["surface2"])
        ml = tk.Label(box, image=mag, bg=t["surface2"], bd=0)
        ml.image = mag
        ml.grid(row=0, column=0, padx=(px(win, 12), px(win, 8)))
        self.text = tk.StringVar(top)
        self.entry = tk.Entry(box, textvariable=self.text, font=f.h3, bd=0, relief="flat", bg=t["surface2"],
                              fg=t["text"], insertbackground=t["text"], highlightthickness=0, width=34)
        self.entry.grid(row=0, column=1, sticky="ew", ipady=8, padx=(0, 10))
        self.list = tk.Frame(top, bg=t["surface"])
        self.list.grid(row=1, column=0, sticky="ew", padx=10)
        self.list.columnconfigure(0, weight=1)
        self.rows = []
        for i in range(self.ROWS):
            fr = RoundFrame(self.list, win, r=9, fill=t["surface"], cursor="hand2")
            fr.columnconfigure(1, weight=1)
            num = tk.Label(fr, bg=t["surface"], bd=0)                  # 軟體的圖示，或動作的小圖示（v0.50.0，以前是 1、2、3）
            num.grid(row=0, column=0, padx=(px(win, 10), px(win, 10)), pady=px(win, 6))
            main = tk.Label(fr, font=f.body, fg=t["text"], bg=t["surface"], anchor="w")
            main.grid(row=0, column=1, sticky="w")
            hint = tk.Label(fr, font=f.small, fg=t["muted"], bg=t["surface"], anchor="e")
            hint.grid(row=0, column=2, sticky="e", padx=(8, 8))
            for w in (fr, num, main, hint):
                w.bind("<ButtonRelease-1>", lambda e, k=i: self.run(k))
                w.bind("<Enter>", lambda e, k=i: self.select(k))
            self.rows.append((fr, num, main, hint))
        self.empty = tk.Label(self.list, text="找不到。可以打軟體名字、樣品編號，或「收更新」「更新」「外觀」「版本」「AI」。",
                              font=f.small, fg=t["muted"], bg=t["surface"], wraplength=420, justify="left")
        foot = "上下鍵選、Enter 執行、Esc 關；打「？」看有哪些動作"
        hk = win.hotkey
        if hk is not None and hk.ok:
            foot += f"・在任何地方按 {HK.KEY_TEXT} 叫出來"
        elif hk is not None and hk.error and HK.GlobalHotkey.supported():
            foot += f"・{hk.error}"
        tk.Label(top, text=foot, font=f.small, fg=t["muted"], bg=t["surface"], anchor="w").grid(
            row=2, column=0, sticky="ew", padx=16, pady=(6, 12))
        self.text.trace_add("write", lambda *a: self.filter())
        self.entry.bind("<Down>", lambda e: self.move(1))
        self.entry.bind("<Up>", lambda e: self.move(-1))
        self.entry.bind("<Return>", lambda e: self.run(self.sel))
        top.bind("<Escape>", lambda e: self.close())
        self.filter()
        top.update_idletasks()
        x = root.winfo_rootx() + max(0, (root.winfo_width() - top.winfo_reqwidth()) // 2)
        y = root.winfo_rooty() + 80
        top.geometry(f"+{x}+{y}")
        top.lift()
        self.entry.focus_force()

    def matches(self, q):
        raw = q.strip()
        q = raw.lower()
        if q in ("?", "？"):                       # v0.30.0：打「？」只列動作（不列每個軟體），當成快速說明
            return [it for it in self.items if not it["text"].startswith(("打開 ", "看 "))]
        if not q:                                 # 沒打字：最近用過的指令排最前面（v0.30.0）
            rec = self.win.hub.ui_get("palette_recent", []) if getattr(self, "win", None) is not None else []
            rec = [r for r in rec if isinstance(r, str)] if isinstance(rec, list) else []
            first = [it for r in rec for it in self.items if it["text"] == r]
            # 先列幾個軟體（v0.50.0）：這裡是用來打開軟體的，以前第一頁全部是「更新…」
            first += [it for it in self.items if it["text"].startswith("打開 ") and it not in first
                      and it["text"] != f"打開 {self.win.hub.name}"][:5]
            return first + [it for it in self.items if it not in first]
        words = q.split()
        out = []
        for it in self.items:
            hay = (it["text"] + " " + it.get("keys", "")).lower()
            if all(w in hay for w in words):
                out.append((0 if it["text"].lower().startswith(words[0]) or
                            (" " + words[0]) in (" " + it["text"].lower()) else 1, it))
        # 樣品編號（v0.25.0）：打得像樣品編號就列出「用 Magic Tool／LowTempAnalysis／Notebook 打開」
        if getattr(self, "win", None) is not None and hasattr(self.win, "palette_sample_items"):
            out += [(1, it) for it in self.win.palette_sample_items(raw)]
        # 打了字才找更新說明和動態（v0.16.0）：排在軟體和動作後面，最多 20 筆
        if len(q) >= 2 and getattr(self, "win", None) is not None:
            if getattr(self, "deep", None) is None:
                self.deep = self.win.palette_deep_items()
            n = 0
            for it in self.deep:
                if all(w in it["keys"].lower() for w in words):
                    out.append((2, it))
                    n += 1
                    if n >= 20:
                        break
        return [it for _r, it in sorted(out, key=lambda x: x[0])]

    def filter(self):
        try:
            self.shown = self.matches(self.text.get())[:self.ROWS]
        except tk.TclError:
            return
        self.sel = 0
        for i, (fr, num, main, hint) in enumerate(self.rows):
            if i < len(self.shown):
                it = self.shown[i]
                self.row_icon(num, it, self.win.t["surface"])
                main.configure(text=it["text"])
                hint.configure(text=it.get("hint", ""))
                fr.grid(row=i, column=0, sticky="ew")
            else:
                fr.grid_remove()
        if self.shown:
            self.empty.grid_remove()
        else:
            self.empty.grid(row=self.ROWS, column=0, sticky="ew", padx=8, pady=10)
        self.select(0)

    def select(self, k):
        t = self.win.t
        self.sel = k
        for i, (fr, num, main, hint) in enumerate(self.rows):
            on = i == k and i < len(self.shown)
            bg = _mix(t["surface"], t["accent"], 0.15) if on else t["surface"]
            for w in (fr, num, main, hint):
                w.configure(bg=bg)
            if i < len(self.shown):
                self.row_icon(num, self.shown[i], bg)
            main.configure(fg=t["text"], font=self.win.f.bold if on else self.win.f.body)
            hint.configure(fg=t["sub"] if on else t["muted"])

    # 動作的小圖示：字裡有這個詞就用這個圖（照順序，先中先用）
    ICON_WORDS = (("收更新", "receive"), ("一個一個收", "receive"), ("更新", "refresh"), ("外觀", "looks"), ("換樣子", "looks"), ("首頁：", "wall"),
                  ("版本", "history"), ("動態", "history"), ("小結", "history"), ("體檢", "health"), ("AI", "spark"),
                  ("資料夾", "folder"), ("組合", "cards"), ("搜尋", "search"), ("結束", "close"), ("設定", "more"), ("只看", "list"))

    def row_icon(self, lbl, it, bg):
        """有軟體名字的用它的圖示（收更新、更新、打開），其他用動作的小圖示。"""
        win, size = self.win, px(self.win, 22)
        img, text = None, it["text"]
        if not it.get("deep"):
            app = max((a for a in win.hub.apps() if a["name"] in text), key=lambda a: len(a["name"]), default=None)
            img = app_image(win, app, size, bg) if app else None
        if img is None:
            name = next((i for w, i in self.ICON_WORDS if w in text), "command")
            img = win.paint.icon(name, size - size // 5, win.t["accent"], bg)
        lbl.configure(image=img, width=size, height=size)
        lbl.image = img

    def move(self, d):
        if self.shown:
            self.select((self.sel + d) % len(self.shown))
        return "break"

    def run(self, k):
        if not (0 <= k < len(self.shown)):
            return "break"
        fn = self.shown[k]["run"]
        text = self.shown[k]["text"]
        if not text.startswith(("打開 ", "看 ")):   # 軟體本來就照最近開過的排；這裡只記動作，最多 5 個
            rec = self.win.hub.ui_get("palette_recent", [])
            rec = [r for r in rec if isinstance(r, str) and r != text] if isinstance(rec, list) else []
            self.win.hub.ui_set("palette_recent", ([text] + rec)[:5])
        self.close()
        self.win.root.after(10, fn)
        return "break"

    def close(self):
        self.win.palette = None
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        self.text = None        # 在畫面執行緒放掉
