"""Yeep Hub 的大腦（畫面以外的全部）：讀清單、查版本、更新、還原、收更新。畫面（gui.py）只呼叫這裡。

規則
  · 只在打開 Yeep Hub 時查一次（refresh(auto=True)），和按「檢查更新」時查（refresh(auto=False)）；背景不跑。
  · 離線模式（和其他 Yeep 軟體共用的開關）打開時，自動檢查不連網；按「檢查更新」照常連一次。
  · 沒有網路：顯示上次存下來的資料和時間；打開軟體不需要網路。
  · 每個軟體各自更新（沒有「全部更新」）。開發資料夾（有 .git）只能用收更新。
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import tempfile
import time

from . import config, covers, estimate, fsutil, installer, localapps, owner, plugins, prefs, procs, receivecheck, sources, status
from .net import Net, NetError
from .store import Store
from .yeep_core import netstate
from .yeep_core import receivemark as RM
from . import receivelog as RL
from .hub_util import HubError, _fmt_at, _remove, _find_python  # noqa: F401
from .hub_receive import ReceiveOps
from .hub_update import UpdateOps
from .hub_health import HealthOps


class Hub(ReceiveOps, UpdateOps, HealthOps):
    def __init__(self, cfg=None, store=None, net=None, inst=None, platform=None, exists=None, proc_runner=None,
                 offline_mode=None, status_dir=None, owner_check=None):
        self.cfg = cfg or config.load()
        self.store = store or Store()
        prefs.clean(self.store.section("ui"))
        self.net = net or Net(user_agent="YeepHub", done=self.store.section("net_done"))   # 跑完的雲端測試結果記住（v0.9.0）
        self.inst = inst or installer.Installer(config.data_dir())
        self.data_dir = self.inst.data_dir          # 暫存下載、備份都放這裡（測試時是暫存資料夾）
        if getattr(self.inst, "keep", None) is None:  # 留幾版備份（v0.16.0，「⋯」→「設定」選 1～3）
            self.inst.keep = lambda: self.ui_get("rollback_keep", installer.KEEP_DEFAULT)
        self.platform = platform or config.platform_key()
        self.exists = exists or os.path.exists
        self.proc_runner = proc_runner
        self._offline_mode = offline_mode
        self.later = set()                  # 「稍後」：這次打開 Yeep Hub 不再提醒
        self.last_offline = False
        self.status = status.Reader(status_dir)          # 卡片上的即時數據（v0.7.0）
        self._local = {}                                  # 自己加的軟體（yeep.json）：{id: app}
        self.local_errors = {}                            # {資料夾: 為什麼讀不了}
        self.plugins = []
        self.reload_local()
        self.reload_plugins()
        # 擁有者的畫面要發佈私鑰驗證得過才有（v0.64.0）：只有開發資料夾 → owner_unproven，照一般使用者。owner_check 只給測試、示範資料用
        self.owners = {a["id"]: owner.detect(a, self.exists) for a in self.apps()}
        self.owner_unproven = False
        if any(self.owners.values()) and not (owner_check or owner.this_is_owner)(self.apps(), self.exists):
            self.owners, self.owner_unproven = dict.fromkeys(self.owners), True
        self._ai_owner = None
        self._mark_mtimes = None                          # 收更新紀錄檔的 mtime（有變才重畫卡片，v0.9.1）
        self.receiving = {}                               # 正在從 Yeep Hub 收的：{軟體: 開視窗的時間}（v0.23.0）
        self.window_left = set()                          # 收完了、收更新視窗還停在「按任意鍵」的軟體
        self.marks = True                                 # 讀寫開發資料夾的收更新紀錄（receivemark）；demo／測試關掉：
        #   示範資料的開發資料夾是真的路徑（D:\YeepHub…），在使用者電腦上收更新時跑測試會讀到「正在收」（2026-12-14 v0.9.1 收更新沒過）

    # ---- 清單 ----
    @property
    def name(self):
        return config.hub_name(self.cfg)

    def apps(self, include_hub=True):
        out = config.apps(self.cfg, include_hub)
        known = {a["id"] for a in out}
        out = out + [a for aid, a in self._local.items() if aid not in known]
        cus = self.store.section("custom")
        picks = self.ui_get("cover_picks") or {}
        return [self._overlay(a, cus.get(a["id"]), picks.get(a["id"])) for a in out] if cus or picks else out

    def app(self, app_id):
        try:
            base = config.find(self.cfg, app_id)
        except KeyError:
            if app_id not in self._local:
                raise
            base = self._local[app_id]
        return self._overlay(base, self.store.section("custom").get(app_id), (self.ui_get("cover_picks") or {}).get(app_id))

    def _base_app(self, app_id):
        """沒有疊上自己取的名字的原始資料（apps.json 或 yeep.json）。"""
        try:
            return config.find(self.cfg, app_id)
        except KeyError:
            if app_id in self._local:
                return self._local[app_id]
            raise

    def known_ids(self):
        return {a["id"] for a in config.apps(self.cfg, True)}

    # ---- 自己加的軟體：yeep.json（v0.7.0，見 localapps.py） ----
    def reload_local(self):
        self._local, self.local_errors = {}, {}
        known = self.known_ids()
        for aid, rec in list(self.store.section("local_apps").items()):
            folder = (rec or {}).get("folder") if isinstance(rec, dict) else None
            if not folder:
                continue
            try:
                man = localapps.read(folder)
            except localapps.ManifestError as e:
                self.local_errors[folder] = str(e)
                man = None
            if man is None:
                if folder not in self.local_errors:
                    self.local_errors[folder] = "找不到 yeep.json（資料夾搬走或刪掉了？）"
                continue
            if man["id"] in known:
                continue
            app = self._local[man["id"]] = localapps.to_app(man, folder)
            if self.local_update_ok(app):            # v0.42.0：使用者同意過這個 repo → 和 launcher 一樣從 GitHub Release 更新
                app["published"] = {"kind": "github_release", "assets": dict(app["update_from"]["assets"])}
                app["local_updates"] = True

    # ---- 新加入清單的軟體（v0.44.0） ----
    NEW_APP_DAYS = 14

    def is_new_app(self, app, now=None):
        """兩週內加進清單（apps.json 的 added）、你還沒從 Yeep Hub 開過 → 卡片標「新加入」。"""
        day = config.parse_day(app.get("added"))
        if day is None or app.get("local"):
            return False
        now = time.time() if now is None else now
        return -86400 <= now - day < self.NEW_APP_DAYS * 86400 and not self.last_opened(app["id"])

    def new_apps_untold(self, now=None):
        """還沒跟你說過的新軟體 → [(id, 名字, 一句話)]；說過就記著（每個只說一次）。"""
        told = self.store.section("new_apps")
        out = [(a["id"], a["name"], a.get("tagline", "")) for a in self.apps(include_hub=False)
               if self.is_new_app(a, now) and a["id"] not in told]
        for aid, _n, _t in out:
            told[aid] = time.time() if now is None else now
        if out:
            self.store.save()
        return out

    # ---- 自己加的軟體從 GitHub Release 更新（v0.42.0；docs/rules.md 第 84 條） ----
    def local_update_ok(self, app):
        """使用者同意過「這個軟體從這個 repo 更新」嗎。記的是 repo：yeep.json 換了 repo 就不算，要再問一次。"""
        src = app.get("update_from") or {}
        rec = self.store.section("local_updates").get(app.get("id")) or {}
        return bool(src.get("repo")) and rec.get("repo") == src["repo"]

    def local_update_offer(self, app):
        """這個自己加的軟體可以更新、但使用者還沒同意 → 那個 repo；其他情況回傳空字串。"""
        src = app.get("update_from") or {}
        return src["repo"] if app.get("local") and src.get("repo") and not self.local_update_ok(app) else ""

    def allow_local_updates(self, app_id, now=None):
        """使用者按了「允許從 GitHub 更新」（畫面問過一次才叫這個；AI 沒有這個工具）。"""
        app = self.app(app_id)
        repo = self.local_update_offer(app)
        if not repo:
            raise HubError("這個軟體的 yeep.json 沒有寫可以從哪裡更新")
        self.store.section("local_updates")[app_id] = {"repo": repo, "at": now or time.time()}
        self.log_event("local_updates", app_id, f"允許從 GitHub 的 {repo} 更新", save=False)
        self.store.save()
        self.reload_local()
        return repo

    def forbid_local_updates(self, app_id):
        if self.store.section("local_updates").pop(app_id, None) is not None:
            self.store.section("cache").pop(app_id, None)          # 查到的「已發佈」也丟掉：卡片不再寫有新版
            self.log_event("local_updates", app_id, "不再從 GitHub 更新", save=False)
            self.store.save()
        self.reload_local()

    def add_folder(self, path, now=None):
        """「加入既有資料夾」：回傳 (種類, 軟體 id)。種類：known（清單裡的軟體裝在這裡）／local（新加一張卡片）。
        認不出來丟 HubError（說明怎麼做）。"""
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            raise HubError("找不到這個資料夾")
        try:
            man = localapps.read(path)
        except localapps.ManifestError as e:
            raise HubError(str(e))
        known = self.known_ids()
        if man and man["id"] in known:
            where = localapps.install_folder(path, man)       # Mac 的 .app：裝在 .app 所在的資料夾
            self.set_folder(man["id"], where)
            self.log_event("folder", man["id"], f"用 yeep.json 找到它在 {where}", now=now)
            return "known", man["id"]
        if man:
            self.store.section("local_apps")[man["id"]] = {"folder": path, "at": now or time.time()}
            self.store.section("local_ignored").pop(os.path.normcase(path), None)
            self.store.save()
            self.reload_local()
            self.owners.setdefault(man["id"], None)
            self.log_event("add", man["id"], f"加進來了（{path}）", now=now)
            return "local", man["id"]
        hits = [a for a in config.apps(self.cfg, False) if installer.looks_installed(a, path)]
        if len(hits) == 1:
            self.set_folder(hits[0]["id"], path)
            self.log_event("folder", hits[0]["id"], f"認出它裝在 {path}", now=now)
            return "known", hits[0]["id"]
        raise HubError("這個資料夾裡沒有 yeep.json，也認不出是哪個軟體。\n"
                       "自己的程式：在資料夾裡放一份 yeep.json（「⋯」→「說明：yeep.json」有範例）。")

    def remove_local(self, app_id, now=None):
        """拿掉自己加的軟體（只拿掉卡片，資料夾裡的東西不動）；之後自動找也不再加回來。"""
        rec = self.store.section("local_apps").pop(app_id, None)
        if rec and rec.get("folder"):
            self.store.section("local_ignored")[os.path.normcase(rec["folder"])] = now or time.time()
        self.store.section("custom").pop(app_id, None)
        self.store.save()
        self.reload_local()
        self.log_event("remove", None, f"拿掉了自己加的 {app_id}", now=now)

    def discover_roots(self):
        """自動找新軟體的地方：已經裝的軟體旁邊（例如 D 槽底下）、D 槽的 Yeep 資料夾。"""
        roots = []
        for a in self.apps(include_hub=True):
            f = self.folder(a)
            if f:
                roots.append(os.path.dirname(os.path.abspath(f)))
        roots.append(config.expand("D:\\Yeep") if config.platform_key() == "windows" else "")
        out, seen = [], set()
        for r in roots:
            k = os.path.normcase(r)
            if r and k not in seen and os.path.isdir(r):
                seen.add(k)
                out.append(r)
        return out

    def discover(self, roots=None, now=None):
        """打開時找一次：這些地方底下一層有 yeep.json、還沒加過、沒被拿掉過的 → 自動加進來。回傳加了哪些 id。"""
        added = []
        ignored = self.store.section("local_ignored")
        have = {os.path.normcase(r.get("folder", "")) for r in self.store.section("local_apps").values()
                if isinstance(r, dict)}
        have |= {os.path.normcase(os.path.abspath(self.folder(a) or "")) for a in self.apps(include_hub=True)}
        for p in localapps.candidates(roots if roots is not None else self.discover_roots()):
            k = os.path.normcase(os.path.abspath(p))
            if k in have or k in ignored:
                continue
            if p.rstrip("/\\").lower().endswith(".app"):
                # Mac 的 .app：裝在 .app 所在的資料夾；那個資料夾已經是這個軟體的就不用再加（不然每次打開都記一筆）
                try:
                    man = localapps.read(p)
                except localapps.ManifestError:
                    continue
                if man and os.path.normcase(os.path.abspath(localapps.install_folder(p, man))) in have:
                    continue
            if self._already_placed(p):
                continue
            try:
                kind, aid = self.add_folder(p, now=now)
            except HubError:
                continue
            added.append(aid)
        return added

    def _already_placed(self, path):
        """自動找的時候：這是清單裡的軟體，而且已經有一個能用的資料夾 → 不換（v0.50.0）。
        同一台電腦有安裝的一份（D:\\Inspectr）和開發資料夾（D:\\inspectr-launcher）時，兩個都有 yeep.json：
        以前每次打開都換成「另一個」，換到只有原始碼的那次就打不開。現在的打不開、找到的打得開，才換過去。"""
        try:
            man = localapps.read(path)
        except localapps.ManifestError:
            return False
        if not man or man["id"] not in self.known_ids():
            return False
        app = next((a for a in self.apps(include_hub=True) if a["id"] == man["id"]), None)
        cur = self.folder(app) if app else None
        if not cur or not os.path.isdir(cur):
            return False
        return self._has_launch(app, cur) or not self._has_launch(app, localapps.install_folder(path, man))

    # ---- 外掛（v0.7.0，見 plugins.py） ----
    def reload_plugins(self):
        off = set(self.store.section("ui").get("plugins_off", []))
        self.plugins_all = plugins.load_all(self.data_dir)
        self.plugins = [p for p in self.plugins_all if p[0] not in off]

    def set_plugin(self, name, on):
        off = set(self.store.section("ui").get("plugins_off", []))
        (off.discard if on else off.add)(name)
        self.ui_set("plugins_off", sorted(off))
        self.reload_plugins()

    def make_example_plugin(self):
        import json as _json
        d = plugins.folder(self.data_dir)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "範例-實驗室連結.json")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                _json.dump(plugins.EXAMPLE, f, ensure_ascii=False, indent=2)
        self.reload_plugins()
        return path

    def actions(self, app):
        """卡片上多的按鈕（yeep.json 的 actions＋外掛的）：[{label, url 或 open, base, plugin?}]。"""
        acts = [dict(a, base=app.get("local_folder")) for a in app.get("actions", [])]
        p_acts, _st = plugins.for_app(self.plugins, app["id"])
        return (acts + [dict(a, base=None) for a in p_acts])[:plugins.MAX_ACTIONS]

    def live_context(self, app):
        """這個軟體即時數據的 context（例如 Magic Tool 現在選的樣品）；沒有回傳 {}。"""
        data = self.status.read(dict(app, status_file=self._status_override(app))) if app else None
        return dict((data or {}).get("context") or {})

    def action_context(self, app):
        """按鈕的 {名字} 用哪些值：軟體的即時數據優先，再補上次你自己填過的（ui.ctx_last）。"""
        ctx = dict(self.store.section("ui").get("ctx_last") or {})
        ctx.update(self.live_context(app))
        return ctx

    CTX_HISTORY = 5

    def context_history(self, key):
        """這個 {名字} 最近填過的值（新的在前，最多 5 個；v0.8.0 下拉選單用）。"""
        hist = (self.store.section("ui").get("ctx_hist") or {}).get(key) or []
        last = (self.store.section("ui").get("ctx_last") or {}).get(key)
        out = [v for v in ([last] if last else []) + list(hist) if isinstance(v, str) and v]
        return list(dict.fromkeys(out))[:self.CTX_HISTORY]

    def remember_context(self, values):
        ui = self.store.section("ui")
        last = dict(ui.get("ctx_last") or {})
        hist = dict(ui.get("ctx_hist") or {})
        for k, v in values.items():
            if not v:
                continue
            last[k] = v
            hist[k] = list(dict.fromkeys([v] + [x for x in hist.get(k) or [] if isinstance(x, str)]))[:self.CTX_HISTORY]
        self.ui_set("ctx_last", dict(list(last.items())[-12:]))
        self.ui_set("ctx_hist", dict(list(hist.items())[-12:]))

    def _status_override(self, app):
        if app.get("status_file"):
            return app["status_file"]
        _acts, override = plugins.for_app(self.plugins, app["id"])
        return override

    # ---- 收更新健康度（v0.25.0）：每個軟體最近幾次收更新，成功幾次、沒過的原因分類 ----
    RECEIVE_GROUPS = (("tests", "本機測試"), ("pc_busy", "電腦太忙"), ("cloud_fail", "雲端測試"), ("cloud_wait", "雲端測試"),
                      ("network", "網路"), ("rate", "網路"), ("busy", "另一邊在收"),
                      ("version", "版本對不上"), ("diverged", "版本對不上"), ("changed", "檔案對不上"),
                      ("missing", "少了東西"), ("cancel", "取消"), ("nothing", "沒有東西可收"))

    # ---- 多久沒用（v0.25.0）：每週回顧列出超過兩週沒打開的軟體 ----
    UNUSED_DAYS = 14

    def _name(self, aid):
        try:
            return self.app(aid)["name"]
        except (KeyError, TypeError):
            return str(aid)

    # ---- 自訂順序（v0.8.0：卡片拖曳換位置） ----
    def custom_order(self):
        return [a for a in self.store.section("ui").get("order", []) if isinstance(a, str)]

    def move_card(self, app_id, before_id=None):
        """把 app_id 放到 before_id 前面（None = 最後）。回傳新的順序。"""
        ids = [a["id"] for a in self.apps()]
        order = [a for a in self.custom_order() if a in ids]
        order += [a for a in ids if a not in order]
        if app_id not in order or app_id == before_id:
            return order
        order.remove(app_id)
        order.insert(order.index(before_id) if before_id in order else len(order), app_id)
        self.store.section("ui")["order"] = order
        self.store.section("ui")["sort"] = "custom"
        self.store.save()
        return order

    def set_order(self, ids):
        """整個順序換掉（封面牆拖曳，v0.67.0）；沒列到的接在後面。"""
        known = [a["id"] for a in self.apps()]
        order = [i for i in ids if i in known]
        ui = self.store.section("ui")
        ui["order"], ui["sort"] = order + [i for i in known if i not in order], "custom"
        self.store.save()
        return ui["order"]

    # ---- 卡片上的即時數據（v0.7.0，見 status.py） ----
    def card_data(self, app):
        if self.present or not self.store.section("ui").get("card_data", True) or app["id"] in self.store.section("ui").get(
                "card_data_hidden", []):
            return None
        override = self._status_override(app)
        if override:
            app = dict(app, status_file=override)
        return status.for_screen(app["id"], self.status.read(app))

    def running_old(self, app, installed):
        """正在跑的那一份比硬碟上的舊 → 正在跑的版本；不然 None（v0.9.1）。軟體在即時數據檔寫 running：{version, pid}，
        pid 還活著才算（關掉以後檔案還在也不會誤報）。卡片上「隱藏即時數據」不影響這個。"""
        try:
            data = self.status.read(dict(app, status_file=self._status_override(app) or app.get("status_file")))
        except Exception:  # noqa: BLE001 — 讀不到就當沒有
            return None
        run = (data or {}).get("running")
        if not run or not installed or run["version"] == installed or not RM.pid_alive(run["pid"]):
            return None
        return run["version"]

    # ---- 軟體之間（v0.17.0，yeep-core yeepmsg）：只傳「帶著哪個樣品／哪個檔打開」「新版發佈了」這種話 ----
    def send_msg(self, to, kind, context=None, text=""):
        """放一封訊息到 to 的收件匣（對方沒開也收得到）；記一筆動態。回傳訊息 id，傳不出去 None。"""
        from .yeep_core import yeepmsg
        mid = yeepmsg.send(to, kind, "yeephub", context or {}, text)
        if mid:
            what = {"open": "帶資料打開", "updated": "新版發佈", "note": "一句話", "prefs": "外觀設定"}.get(kind, kind)
            self.log_event("msg", to, f"傳給 {self._name(to)}：{what}" + (f"（{text}）" if text else ""), save=True)
        return mid

    def handoffs(self, app_id):
        """從 app_id 現在的即時數據（context）可以帶到哪些軟體：[(對方 id, 對方名字, 要帶的 context)]。
        對方要在 apps.json 寫 `accepts`（認得哪幾個 key），而且兩邊有對得上的 key 才算。"""
        src = self.app(app_id)
        data = self.card_data(src) or {}
        ctx = data.get("context") or {}
        out = []
        if not ctx:
            return out
        for b in self.apps():
            if b["id"] == app_id:
                continue
            keys = [k for k in (b.get("accepts") or []) if k in ctx]
            if keys:
                out.append((b["id"], b["name"], {k: ctx[k] for k in keys}))
        return out

    def resume_of(self, app_id):
        """「上次做到哪」（v0.37.0）：這個軟體自己回報的 context 裡、它自己也認得（apps.json `accepts`）的那幾項，
        例如 {"sample": "P038"}；沒有就 {}。只讀即時數據那個小檔（有 mtime 快取）；展示模式、關掉即時數據時一律沒有。"""
        try:
            app = self.app(app_id)
            keys = app.get("accepts") or []
            ctx = ((self.card_data(app) or {}).get("context") or {}) if keys else {}
        except Exception:  # noqa: BLE001 — 讀不到就當沒有
            return {}
        return {k: ctx[k] for k in keys if k in ctx}

    def open_with(self, to, context, frm=None):
        """叫 to 帶著 context 打開（例如 LowTempAnalysis 打開 P038_RT 的 run 12）。只放訊息；打不打開軟體由畫面決定。"""
        text = "、".join(f"{k} {v}" for k, v in (context or {}).items())
        if frm:
            text = f"從 {self._name(frm)}：{text}"
        return self.send_msg(to, "open", context, text)

    def msg_log(self, limit=100, now=None):
        """軟體之間的傳送紀錄（新的在前）：[{from, to, kind, sent, taken, expired, text, from_name, to_name}]。
        expired（v0.18.0）：7 天沒人拿，收件匣已經丟掉了（對方不會再收到）。"""
        from .yeep_core import yeepmsg
        now = time.time() if now is None else now
        out = []
        for r in yeepmsg.log(limit=limit):
            r = dict(r, from_name=self._name(r.get("from")) or r.get("from"),
                     to_name=self._name(r.get("to")) or r.get("to"),
                     expired=not r.get("taken") and now - float(r.get("sent") or 0) > yeepmsg.EXPIRE_S)
            out.append(r)
        return out

    def forget_taken_msgs(self):
        """「清掉已拿走的」（v0.18.0）：傳送紀錄裡對方已經拿走的整筆刪掉，還沒人拿的留著。回傳刪了幾筆。"""
        from .yeep_core import yeepmsg
        n = yeepmsg.forget_taken()
        if n:
            self.log_event("msgs", None, f"清掉 {n} 筆已拿走的軟體間訊息")
        return n

    # ---- 共用外觀（v0.18.0）：其他軟體跟著 Yeep Hub 的深色／淺色、字大小 ----
    FONT_CHOICES = ((0.9, "小"), (1.0, "一般"), (1.15, "大"), (1.3, "特大"))

    def share_look_on(self):
        return bool(self.ui_get("share_look", False))

    def share_font(self):
        try:
            v = float(self.ui_get("share_font", 1.0))
        except (TypeError, ValueError):
            v = 1.0
        return v if any(abs(v - c) < 1e-6 for c, _ in self.FONT_CHOICES) else 1.0

    def push_look(self, dark):
        """開著「其他軟體跟著」時把 Yeep Hub 現在的深淺色、字大小寫到共用設定（yeepmsg prefs.json）；一樣就不寫（mtime 不變，各軟體不用重畫）。
        回傳寫了沒。"""
        if not self.share_look_on():
            return False
        from .yeep_core import yeepmsg
        theme = "dark" if dark else "light"
        cur = yeepmsg.read_prefs()
        if cur.get("theme") == theme and abs(float(cur.get("font_scale") or 0) - self.share_font()) < 1e-6:
            return False
        return bool(yeepmsg.write_prefs("yeephub", theme=theme, font_scale=self.share_font()))

    def set_share_look(self, on, dark=False):
        """開：馬上寫共用設定；關：刪掉共用設定（各軟體回到自己的外觀）。"""
        from .yeep_core import yeepmsg
        self.ui_set("share_look", bool(on))
        if on:
            self.push_look(dark)
        else:
            yeepmsg.clear_prefs()
        self.log_event("look", None, "其他軟體跟著 Yeep Hub 的外觀" if on else "其他軟體用自己的外觀")
        return bool(on)

    def set_share_font(self, scale, dark=False):
        if not any(abs(float(scale) - c) < 1e-6 for c, _ in self.FONT_CHOICES):
            return False
        self.ui_set("share_font", float(scale))
        self.push_look(dark)
        return True

    # ---- 新版一發佈就通知（v0.21.0，使用者 2026-12-16「從 yeephub 上傳的更新要馬上通知使用者，還有我自己都要馬上能更新」）----
    QUICK_EVERY_S = 120          # 開著（包括藏在背景）的時候每 2 分鐘看一下每個軟體的分支／標籤清單（info/refs，不算 API 額度）
    QUICK_WATCH_S = 90 * 60      # 變了但還沒好（Release 還在建、待收的雲端測試還在跑）：最多再跟 90 分鐘（v0.66.0；以前 20 分鐘，Magic Tool 要跑 25 分鐘，之後就一直寫「還在跑」）

    QUICK_CHOICES = (("60", "每 1 分鐘"), ("120", "每 2 分鐘"), ("300", "每 5 分鐘"))   # v0.22.0 可以選
    QUICK_BATTERY_MIN_S = 300    # 筆電用電池時：至少 5 分鐘（而且是平常的 2 倍）

    AUTO_MODES = (("follow", "跟著總開關"), ("on", "一律自動更新"), ("off", "不要自動更新"))

    # ---- 剛發佈：網站還沒跟上（v0.20.0）----
    JUST_PUBLISHED_S = 30 * 60                 # 發佈後 30 分鐘內網站還是舊的：當成「網站更新中」，不說「還沒發佈」
    PUBLISH_RECHECK_S = (120, 300, 600)        # 發佈後 2、5、10 分鐘在背景再查一次那個軟體（跟上了就不再查）

    def running_now(self, app):
        """軟體自己說它現在開著（即時數據的 running.pid 還活著）→ True；沒寫或關了 → False（v0.15.0，卡片的「開著」標籤）。"""
        try:
            data = self.status.read(dict(app, status_file=self._status_override(app) or app.get("status_file")))
            run = (data or {}).get("running")
            return bool(run and RM.pid_alive(run["pid"]))
        except Exception:  # noqa: BLE001
            return False

    def card_data_changed(self, app):
        _acts, override = plugins.for_app(self.plugins, app["id"])
        if override and not app.get("status_file"):
            app = dict(app, status_file=override)
        return self.status.changed(app)

    def hide_card_data(self, app_id, hide=True):
        hidden = set(self.store.section("ui").get("card_data_hidden", []))
        (hidden.add if hide else hidden.discard)(app_id)
        self.ui_set("card_data_hidden", sorted(hidden))

    # ---- 動態：所有軟體發生過的事（v0.7.0） ----
    EVENTS_KEEP = 400

    # ---- 錯誤紀錄（v0.13.0 寫，v0.14.0 放進體檢）----
    ERROR_DAYS = 7
    ERROR_KEEP = 400 * 1024

    # ---- 打開花多久（v0.16.0）----
    SLOW_START_S = 3.0

    # 體檢：找不找得到 Python（v0.8.0）
    python_finder = None          # 測試用：換成假的「找 python」

    # 體檢：捷徑是不是指到現在的資料夾（v0.8.0；只讀 .lnk，不改）
    shortcut_places = None        # 測試用：[(說明, 資料夾)]

    def open_failed(self, app_id):
        """上次從這裡打開時一打開就結束了（AI 連線只有這時候才看得到輸出紀錄，v0.54.0）。"""
        return self.store.section("opens").get(app_id, {}).get("fail") is not None

    def mark_open_failed(self, app_id, code):
        rec = self.store.section("opens").setdefault(app_id, {"n": 0})
        rec["fail"] = code
        self.log_event("openfail", app_id, f"一打開就結束了（代碼 {code}）", save=False)
        self.store.save()

    # ---- 自己取的名字、自己的圖示（v0.6.0；只存在這台電腦，apps.json 不動） ----
    @staticmethod
    def _overlay(app, cus, pick=None):
        if covers.good_pick(pick):                      # 自己選的封面（圖樣＋顏色，v0.71.0）
            app = dict(app, cover_pick=tuple(pick))
        if not cus or not isinstance(cus, dict):
            return app
        a = dict(app)
        if cus.get("name"):
            a["orig_name"] = app["name"]
            a["name"] = cus["name"]
        if cus.get("icon") and os.path.isfile(cus["icon"]):
            a["icon_file"], a["own_icon"] = cus["icon"], True
        return a

    NAME_MAX = 40

    def rename(self, app_id, name):
        """卡片上顯示的名字（空白 = 用回原本的）。回傳實際存的名字。"""
        base = self._base_app(app_id)
        name = " ".join(str(name or "").split())[: self.NAME_MAX]
        cus = self.store.section("custom")
        rec = dict(cus.get(app_id) or {})
        if name and name != base["name"]:
            rec["name"] = name
        else:
            rec.pop("name", None)
        self._put_custom(app_id, rec)
        return name or None

    def set_icon(self, app_id, path):
        """自己的圖示（已經複製到 media/ 的檔案；None = 用回原本的）。"""
        cus = self.store.section("custom")
        rec = dict(cus.get(app_id) or {})
        if path:
            rec["icon"] = path
        else:
            rec.pop("icon", None)
        self._put_custom(app_id, rec)

    def set_cover(self, app_id, pattern=None, color=None):
        """自己選的封面：圖樣（covers.PATTERNS）＋顏色（#rrggbb）；不給就是用回原本的。→ 有沒有存。"""
        picks = dict(self.ui_get("cover_picks") or {})
        if pattern is None:
            picks.pop(app_id, None)
        elif covers.good_pick((pattern, color)):
            picks[app_id] = [pattern, color.lower()]
        else:
            return False
        self.ui_set("cover_picks", picks)
        return True

    def _put_custom(self, app_id, rec):
        cus = self.store.section("custom")
        if rec:
            cus[app_id] = rec
        else:
            cus.pop(app_id, None)
        self.store.save()

    # ---- 啟動參數（v0.6.0） ----
    ARGS_MAX = 300

    def launch_args(self, app_id):
        return str(self.store.section("launch_args").get(app_id) or "")

    def set_launch_args(self, app_id, text):
        """打開時加在啟動檔後面的參數（一行；空白 = 不加）。"""
        text = " ".join(str(text or "").replace("\r", " ").replace("\n", " ").split())
        if len(text) > self.ARGS_MAX:
            raise HubError(f"參數太長了（最多 {self.ARGS_MAX} 個字）")
        sec = self.store.section("launch_args")
        if text:
            sec[app_id] = text
        else:
            sec.pop(app_id, None)
        self.store.save()
        return text

    # ---- 專注模式（v0.6.0）：不跳提示、「有新版」列先收起來 ----
    def focus_until(self, now=None):
        """專注到什麼時候：None = 沒有；-1 = 到我關掉為止；否則是時間。過期自動結束。"""
        until = self.store.section("ui").get("focus_until")
        if until is None:
            return None
        until = float(until)
        if until < 0 or until > (now or time.time()):
            return until
        return None

    def focus_on(self, hours=None, now=None):
        until = -1 if not hours else (now or time.time()) + hours * 3600
        self.ui_set("focus_until", until)
        return until

    def focus_off(self):
        self.store.section("ui").pop("focus_until", None)
        self.store.save()

    def online(self, probe=None):
        """現在連得上 GitHub 嗎（收更新前問一下；4 秒內沒回應就當離線）。"""
        fn = probe or getattr(self.net, "probe", None) or netstate.probe
        try:
            return bool(fn())
        except Exception:  # noqa: BLE001 — 問不到就當沒有網路
            return False

    # ---- 整理空間（v0.6.0；見 housekeep.py） ----
    def housekeep(self, now=None, temp_root=None):
        from . import housekeep
        res = housekeep.sweep(self, now=now, temp_root=temp_root)
        if res["files"]:
            self.log_event("clean", None, f"整理空間：清掉 {res['files']} 個暫存，空出 {estimate.fmt_bytes(res['bytes'])}",
                           now=now)
        return res

    def housekeep_due(self, now=None):
        from . import housekeep
        return housekeep.due(self.store, now)

    @property
    def owner_mode(self):
        return any(self.owners.values())

    @property
    def present(self):
        """展示模式（v0.26.0）：投影或給別人看。畫面上藏起路徑、即時數據、擁有者按鈕；背景的檢查、收更新紀錄照常。"""
        return bool(self.store.section("ui").get("present"))

    @property
    def show_owner(self):
        """畫面上要不要出現擁有者的東西（收更新按鈕、待收的版本、擁有者模式標籤）：擁有者、而且不在展示模式。"""
        return self.owner_mode and not self.present

    move_apps = None            # 只給測試用：換成指到暫存資料夾的清單

    def _move_list(self):
        if self.move_apps is None and getattr(self, "demo_root", None):
            return []                                       # 示範資料：不要去碰這台電腦真的私鑰
        return self.apps() if self.move_apps is None else self.move_apps

    def move_make(self, path, phrase):
        """準備換電腦：做加密的搬家檔（v0.65.0，moving.py）。只有畫面上那顆按鈕會叫；AI 工具不能接這個。"""
        from . import moving
        if not self.owner_mode:
            raise moving.MoveError("這台電腦沒有可以搬的東西")
        res = moving.make(self._move_list(), path, phrase)
        self.ui_set("move_made", time.strftime("%Y-%m-%d"))
        return res

    def move_restore(self, path, phrase):
        from . import moving
        res = moving.restore(self._move_list(), path, phrase)
        if res["rows"] and all(k in (moving.PUT, moving.HAVE) for _n, k, _t in res["rows"]):
            self.ui_set("move_checked", time.strftime("%Y-%m-%d"))          # 每一個都對：體檢半年內不再提醒
        return res

    @property
    def ai_owner(self):
        """AI 連線用的「擁有者的電腦」：有開發資料夾，而且有一個軟體的發佈私鑰是真的（見 owner.key_verified）。
        只有這樣 AI 才能打開軟體、收更新；其他電腦的 AI 只能看。算一次就記住（私鑰換了要重開 Yeep Hub）。"""
        if self._ai_owner is None:
            self._ai_owner = self.owner_mode and any(owner.key_verified(a, self.exists) for a in self.apps())
        return self._ai_owner

    def offline_mode(self):
        if self._offline_mode is not None:
            return self._offline_mode
        try:
            return netstate.offline_mode()
        except Exception:  # noqa: BLE001
            return False

    # ---- 安裝資料夾 ----
    folder_alias = None   # {真的資料夾: 顯示的文字}；只有截圖模式用（顯示簡短的示範路徑）

    def display_folder(self, path):
        """卡片上顯示的資料夾文字。"""
        if path and self.present:            # 展示模式只寫資料夾名稱（路徑裡常有使用者名稱）
            return os.path.basename(os.path.normpath(path)) or path
        if path and self.folder_alias:
            return self.folder_alias.get(os.path.normcase(os.path.abspath(path)), path)
        return path

    def folder(self, app):
        chosen = self.store.section("dirs").get(app["id"])
        if chosen:
            return chosen
        cands = [config.expand(d) for d in app["install"].get("default_dirs", [])]
        own = self.owners.get(app["id"])
        if own:
            cands.insert(0, own["clone"])
        if app.get("role") == "hub":
            cands.insert(0, config.ROOT)
        found = [d for d in cands if installer.looks_installed(app, d)]
        for d in found:                      # v0.41.0：有啟動檔的優先。Inspectr／Notebook Launcher 的開發資料夾只有原始碼，
            if self._has_launch(app, d):     # 發佈版（exe）裝在別的地方時，卡片要用打得開的那一份；收更新照舊用開發資料夾（owners）
                return d
        return found[0] if found else None

    def _has_launch(self, app, folder):
        return bool(folder) and bool(procs.find_launch(folder, app["install"].get("launch", []))[0])

    def launch_folder(self, app):
        """從哪個資料夾打開（v0.41.0）：卡片的資料夾有啟動檔就是它；沒有（例如選的是只有原始碼的開發資料夾）就找
        Yeep Hub 上次裝的位置和平常裝的位置。都沒有 → None（卡片的「開啟」灰掉、寫原因，不會按了才說打不開）。"""
        folder = self.folder(app)
        if self._has_launch(app, folder):
            return folder
        rec = self.store.section("installed").get(app["id"]) or {}
        for d in [rec.get("folder")] + [config.expand(x) for x in app["install"].get("default_dirs", [])]:
            if d and d != folder and self._has_launch(app, d):
                return d
        return None

    def open_note(self, app):
        """打不開的原因（給灰掉的「開啟」用）；打得開回傳空字串。"""
        if self.launch_folder(app):
            return ""
        folder = self.folder(app)
        names = "、".join(app["install"].get("launch", []))
        if folder and installer.is_dev_folder(folder):
            return (f"{self.display_folder(folder)} 是開發資料夾，裡面只有原始碼、沒有啟動檔（{names}）。"
                    "按「安裝發佈版」裝一份就能開；收更新照舊用這個開發資料夾")
        return f"在 {self.display_folder(folder)} 找不到啟動檔（{names}）" if folder else "這台電腦還沒安裝"

    def set_folder(self, app_id, path):
        self.store.section("dirs")[app_id] = os.path.abspath(path)
        self.store.save()

    def default_install_folder(self, app):
        """「安裝發佈版」一鍵裝到哪（v0.42.0）：apps.json 的 default_dirs 裡第一個能用的——不是開發資料夾，
        而且還不存在、是空的、或本來就裝著這個軟體（不會蓋到別的東西）；所在的磁碟要在。沒有 → None（改成讓使用者選）。"""
        own = (self.owners.get(app["id"]) or {}).get("clone")
        for d in [config.expand(x) for x in app["install"].get("default_dirs", [])]:
            if not d or "%" in d or (own and os.path.normcase(os.path.abspath(d)) == os.path.normcase(os.path.abspath(own))):
                continue
            if installer.is_dev_folder(d):
                continue
            if os.path.isdir(d):
                try:
                    empty = not os.listdir(d)
                except OSError:
                    continue
                if not (empty or installer.looks_installed(app, d)):
                    continue
            elif os.path.exists(d):
                continue
            root = d
            while root and not os.path.isdir(root) and os.path.dirname(root) != root:
                root = os.path.dirname(root)
            if os.path.isdir(root):
                return os.path.abspath(d)
        return None

    def default_new_folder(self, app, parent):
        return os.path.join(parent, app["install"].get("folder_name", app["id"]))

    def installed_version(self, app):
        folder = self.folder(app)
        v = installer.installed_version(app, folder)
        if v:
            return v
        rec = self.store.section("installed").get(app["id"])
        if rec and folder and os.path.normcase(rec.get("folder", "")) == os.path.normcase(folder):
            return rec.get("version")
        return None

    # ---- 查版本 ----
    pending_miss = None          # {軟體: {"newer": …}}：最近一次檢查時待收的讀不到、畫面上是上次看到的（v0.90.2）；只在記憶體
    unread = frozenset()         # 最近一次檢查 GitHub 沒給的軟體：「新版一發佈就通知」那一輪（每 2 分鐘）再試，最多 UNREAD_RETRY_S
    UNREAD_RETRY_S = 20 * 60

    def refresh(self, auto=True, only=None):
        """查 GitHub。auto=True（打開時）且離線模式 → 不連網。回傳 {軟體: 錯誤訊息}（成功的不列）。"""
        errors = {}
        if auto and self.offline_mode():
            return {"*": "離線模式：按「檢查更新」才會連網"}
        self.last_offline = False
        sizes = self.store.section("sizes")
        miss = self.pending_miss = dict(self.pending_miss or {})
        unread = self.unread = set(self.unread)
        for app in self.apps():
            if only and app["id"] not in only:
                continue
            if app["published"].get("kind") == "local":
                continue                     # 自己加的軟體：沒有發佈的地方，不檢查
            unread.discard(app["id"])
            try:
                self.store.put_cache(app["id"], "published", sources.published(app, self.net, self.platform, sizes))
            except NetError as e:
                errors[app["id"]] = str(e)
                self._unread(app["id"], e)
                if e.offline:
                    self.last_offline = True
                    break                    # 沒網路：其他軟體也不用試了
            if self.owners.get(app["id"]):
                try:
                    pend = sources.pending(app, self.net, self.store.section("worklogs"), self.store.get_cache(app["id"], "pending")[0])
                    self.store.put_cache(app["id"], "pending", pend)
                    self.note_pending(app["id"], pend)
                    miss.pop(app["id"], None)
                    self.note_release(app)
                except NetError as e:
                    errors[app["id"] + ":pending"] = str(e)
                    if e.offline:
                        self.last_offline = True
                        break
                    miss[app["id"]] = {"newer": bool(getattr(e, "newer", False))}       # 上次看到的留著，畫面寫幾點看的
                    self._unread(app["id"], e)
        if self.last_offline:
            errors["*"] = netstate.OFFLINE_MSG
        if len(sizes) > 50:
            for k in list(sizes)[:-50]:
                sizes.pop(k, None)
        self.store.save()
        return errors

    def _unread(self, aid, e):
        """GitHub 有回應、但沒給（429、剛推上去的 404…）：等一下自己再試。沒網路、本來就沒有發佈過的不算。"""
        if not e.offline and e.status is not None:
            self.unread.add(aid)
            self.store.section("quick_watch").setdefault(aid, time.time() + self.UNREAD_RETRY_S)

    # ---- 每張卡片要顯示的東西 ----
    _views = None

    @contextlib.contextmanager
    def same_moment(self):
        """這一段裡同一個軟體的 view 只算一次（v0.53.0）：整個畫面重畫時，標題列、啟動磚、篩選、卡片各問一次，
        38 個軟體要算 387 次（每次讀磁碟）。只包住「純粹畫畫面」的一小段，出來就丟掉，不會看到舊的。"""
        if self._views is not None:
            yield
            return
        self._views = {}
        try:
            yield
        finally:
            self._views = None

    def view(self, app):
        seen = self._views
        if seen is None:
            return self._view(app)
        if app["id"] not in seen:
            seen[app["id"]] = self._view(app)
        return seen[app["id"]]

    def _view(self, app):
        aid = app["id"]
        folder = self.folder(app)
        pub, pub_at = self.store.get_cache(aid, "published")
        pend, pend_at = self.store.get_cache(aid, "pending")
        cur = self.installed_version(app)
        dev = installer.is_dev_folder(folder)
        v = {"id": aid, "name": app["name"], "folder": folder, "installed": cur,
             "is_installed": installer.looks_installed(app, folder), "dev_folder": dev,
             "published": pub, "checked_at": pub_at, "owner": self.owners.get(aid),
             "pending": pend if self.owners.get(aid) else None, "pending_at": pend_at,
             "pending_miss": (self.pending_miss or {}).get(aid) if self.owners.get(aid) else None,
             "rollback": self.inst.rollback_info(aid), "backups": self.inst.backups(aid), "staged": self.store.section("staged").get(aid),
             "skipped": self.store.section("skip").get(aid), "website_only": False}
        if v["is_installed"]:
            self.note_installed(aid)          # 「多久沒用」：沒開過的從這時候開始算（v0.25.0）
        latest = (pub or {}).get("version")
        dl = (pub or {}).get("download") or {}
        v["website_only"] = dl.get("kind") == "website"
        v["update"] = bool(latest and sources.newer(latest, cur) and v["is_installed"])
        v["open_note"] = self.open_note(app) if v["is_installed"] and app.get("role") != "hub" else ""   # v0.41.0
        v["can_open"] = v["is_installed"] and not v["open_note"]
        v["paused_until"] = self.paused_until(aid)
        v["queued"] = self.queued(aid) if self.owners.get(aid) else None
        v["local"] = bool(app.get("local"))
        v["new_app"] = self.is_new_app(app)            # v0.44.0
        v["local_updates"] = bool(app.get("local_updates"))            # v0.42.0：自己加的軟體，同意過從 GitHub Release 更新
        v["update_offer"] = self.local_update_offer(app)
        v["data"] = self.card_data(app)
        v["running_old"] = self.running_old(app, cur)
        v["running"] = self.running_now(app)
        v["hidden"] = (v["skipped"] == latest) or aid in self.later or bool(v["paused_until"])
        size = dl.get("size") or dl.get("size_estimate")
        v["download_size"] = size
        v["download_size_exact"] = bool(dl.get("size"))
        v["unpacked_size"] = (pub or {}).get("unpacked_size")
        v["time"] = estimate.update_range(size, v["unpacked_size"], self.store.timings(aid, "download_bps")
                                          or self.store.all_timings("download_bps"),
                                          self.store.timings(aid, "install_s"))
        newer_miss = bool((v["pending_miss"] or {}).get("newer"))
        own = self.owners.get(aid) if self.marks else None
        if own:                              # 兩邊收更新互相提醒（v0.9.0，yeep-core receivemark）
            mark = RM.read(own["clone"])
            busy = RM.busy(own["clone"]) if mark else None
            if busy and self._ours(aid, busy):  # Yeep Hub 自己正在收的：卡片已經寫「執行中」，不要再說「別人正在收」（v0.23.0）
                busy = None
            v["receive_busy"] = RM.describe(busy) if busy else ""
            v["receive_last"] = RM.describe(mark) if mark and not busy else ""
        if v["pending"]:
            ok, why = owner.can_receive(v["pending"])
            if ok and newer_miss:                      # v0.90.2：GitHub 上已經換了一版，只是讀不到是哪一版 → 不能照舊的那一版說可以收、或說要請 Claude 修
                ok, why = False, self.NEWER_MISS
            if ok and v.get("receive_busy"):
                ok, why = False, f"{v['receive_busy']}：等它跑完再收，不要同時收"
            newer_than_pub = sources.newer(v["pending"].get("version"), latest) or not latest
            v["can_receive"], v["receive_note"] = ok, why
            v["pending_newer"] = newer_than_pub
            v["receive_time"] = estimate.receive_range(self.store.timings(aid, "receive_s"),
                                                       v["pending"].get("ci_seconds"))
            v["pending_stack"] = self.pending_stack(aid, v["pending"], latest)
            # v0.55.0（使用者 2026-12-24：「不用每個都馬上收」）：只改規則、功能沒變的版本
            v["rules_only"] = not v["pending"].get("same_as_main") and sources.rules_only(
                v["pending"], latest) and not set(v["pending_stack"]) - {r[0] for r in v["pending"]["worklog"]["versions"]}
        # 這台電腦的檔案比網站（main）上的新：收更新套用了、還沒發佈完成，同事拿不到（v0.10.0）
        v["ahead"] = bool(cur and latest and v["is_installed"] and sources.newer(cur, latest))
        # v0.20.0：剛發佈的那一版，網站幾分鐘後才看得到（GitHub 的快取、launcher 的 Release 要 Actions 建）：30 分鐘內不算「還沒發佈」
        jp = self.just_published(aid, cur, latest) if self.store.section("just_published").get(aid) else None
        v["just_published"] = jp if v["ahead"] else None     # 網站跟上了的那一筆，just_published 會順便刪掉
        if v["just_published"]:
            v["ahead"] = False
        v["receive_fail"] = self.receive_fail(aid, v["pending"]) if self.owners.get(aid) and not newer_miss else None
        # v0.31.0（使用者 2026-12-22：「確定可以收再顯示能收，不行就顯示原因或紀錄」）：同一版上次在這台電腦沒收成、
        # 而且原因要 Claude 修（測試沒過、版本號、沒接在 main 後面…）→ 不算「可以收」，等那個對話推新的一版
        v["receive_blocked"] = False
        fail_key = ((v["receive_fail"] or {}).get("why") or {}).get("key")
        if v.get("can_receive") and fail_key in self.FAIL_BLOCKS:
            v["can_receive"], v["receive_blocked"] = False, True
            v["receive_note"] = (f"這一版上次在這台電腦沒收成（{v['receive_fail']['why']['title']}）：再收也會一樣，"
                                 "按「複製給那個對話」請它修好、推新的一版")
        elif v.get("can_receive") and fail_key == "pc_busy" and not v["receive_note"]:      # v0.55.0：不是程式的問題，按鈕照樣能按
            v["receive_note"] = "電腦忙，等一下再收一次"
        v["pending_since"] = self.pending_since(aid, v["pending"]) if v["pending"] else None
        v["unreleased"] = self.unreleased(aid) if self.owners.get(aid) else None
        if self.present:                     # 展示模式（v0.26.0）：卡片上不出現擁有者的東西
            v.update(owner=None, unreleased=None, pending=None, pending_miss=None, queued=None, receive_fail=None, pending_since=None,
                     receive_busy="", receive_last="", can_receive=False, rules_only=False)
        return v

    FAIL_BLOCKS = ("tests", "tests_local", "version", "diverged", "changed", "missing", "cloud_fail")
    NEWER_MISS = "有新的一版，剛才讀不到 GitHub，還不知道是哪一版。過幾分鐘再檢查一次就會出現"

    def installed_size(self, app):
        folder = self.folder(app)
        if not folder or not os.path.isdir(folder):
            return None
        return installer.folder_size(folder)

    PAUSE_DAYS = 7

    def recent(self, n=6, now=None, days=30):
        """最近開過的軟體（新的在前）：[app_id]；太久沒開的不算。"""
        now = now or time.time()
        opens = self.store.section("opens")
        ids = {a["id"] for a in self.apps()}
        rows = [(float(r.get("at", 0)), aid) for aid, r in opens.items()
                if aid in ids and isinstance(r, dict) and now - float(r.get("at", 0)) < days * 86400]
        return [aid for _at, aid in sorted(rows, reverse=True)[:n]]

    def last_opened(self, app_id):
        return (self.store.section("opens").get(app_id) or {}).get("at")

    RETRY_WAIT_S = 10

    # ---- 打開 ----
    def open(self, app_id, opener=None, popen=None):
        """在背景打開（不跳黑色視窗）。回傳 {used, proc, log}；proc 給畫面看它是不是一開就失敗。"""
        app = self.app(app_id)
        if not self.folder(app):
            raise HubError("還沒有安裝，或還沒選它在哪個資料夾")
        folder = self.launch_folder(app)
        if not folder:
            raise HubError(self.open_note(app))
        log = self.log_path(app_id)
        args = procs.split_args(self.launch_args(app_id))
        used, proc = procs.launch(folder, app["install"].get("launch", []), opener=opener, log_path=log,
                                  popen=popen, args=args)
        if not used:
            raise HubError(f"在 {folder} 找不到啟動檔（{'、'.join(app['install'].get('launch', []))}）")
        opens = self.store.section("opens")
        rec = opens.setdefault(app_id, {"n": 0})
        rec["n"] = int(rec.get("n", 0)) + 1
        rec["at"] = time.time()
        rec.pop("fail", None)
        self.log_event("open", app_id, "打開" + (f"（參數 {' '.join(args)}）" if args else ""), save=False)
        self.store.save()
        if log:
            try:            # 紀錄的第一行寫怎麼開的（「看完整紀錄」用得到）
                with open(log + ".info", "w", encoding="utf-8") as f:
                    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}　{used}" + (f" {' '.join(args)}" if args else "")
                            + f"\n資料夾：{folder}\n")
            except OSError:
                pass
        return {"used": used, "proc": proc, "log": log}

    def last_log(self, app_id):
        """上次開啟的紀錄：{path, info, text, at}；沒有回傳 None。text 最多最後 200 KB。"""
        path = self.log_path(app_id, new=False)
        if not os.path.isfile(path):
            return None
        info = ""
        try:
            with open(path + ".info", encoding="utf-8", errors="replace") as f:
                info = f.read().strip()
        except OSError:
            pass
        try:
            size = os.path.getsize(path)
            with open(path, "rb") as f:
                if size > 200_000:
                    f.seek(size - 200_000)
                raw = f.read()
            text = raw.decode("utf-8", errors="replace")
            if size > 200_000:
                text = "…（前面太長，只顯示最後 200 KB）\n" + text
        except OSError:
            text = ""
        return {"path": path, "info": info, "text": text, "at": os.path.getmtime(path)}

    def open_visible(self, app_id):
        """開不起來時：用看得到的視窗再開一次，才看得到錯誤。"""
        app = self.app(app_id)
        folder = self.launch_folder(app) or self.folder(app)
        if not folder:
            raise HubError("還沒有選它在哪個資料夾")
        return procs.launch_visible(folder, app["install"].get("launch", []))

    def log_path(self, app_id, new=True):
        """打開時的輸出紀錄：<資料夾>/logs/<軟體>.log（只留最近一次；被佔用時另開一個）。
        new=False：只回傳上次的紀錄在哪（給「看紀錄」用，不建立、不清理）。"""
        d = os.path.join(self.data_dir, "logs")
        path = os.path.join(d, f"{app_id}.log")
        if not new:
            olds = sorted((n for n in os.listdir(d) if n.startswith(app_id) and n.endswith(".log")),
                          key=lambda n: os.path.getmtime(os.path.join(d, n))) if os.path.isdir(d) else []
            return os.path.join(d, olds[-1]) if olds else path
        os.makedirs(d, exist_ok=True)
        try:
            with open(path, "a", encoding="utf-8"):
                pass
            for name in os.listdir(d):         # 清掉以前被佔用時另開的
                if name.startswith(app_id + "-") and name.endswith(".log"):
                    _remove(os.path.join(d, name))
            return path
        except OSError:
            return os.path.join(d, f"{app_id}-{int(time.time())}.log")

    def open_count(self, app_id):
        return int((self.store.section("opens").get(app_id) or {}).get("n", 0))

    def pins(self):
        return list(self.store.section("ui").get("pins", []))

    # ---- 一鍵打開一組軟體（v0.16.0）：ui.app_sets = [{"name": "量測", "apps": [id…]}] ----
    SET_NAME_MAX = 20

    def app_sets(self):
        """[{name, apps}]，apps 只留現在清單裡還有的軟體。"""
        ids = {a["id"] for a in self.apps()}
        out = []
        for s_ in self.store.section("ui").get("app_sets", []) or []:
            if isinstance(s_, dict) and s_.get("name"):
                out.append({"name": str(s_["name"]), "apps": [a for a in s_.get("apps", []) if a in ids]})
        return out

    def _save_sets(self, sets):
        self.ui_set("app_sets", [{"name": x["name"], "apps": list(x["apps"])} for x in sets if x["apps"]])

    def add_to_set(self, name, app_id):
        name = str(name or "").strip()[:self.SET_NAME_MAX]
        if not name:
            raise HubError("組合要有名字")
        self.app(app_id)                                   # 不存在 → KeyError
        sets = self.app_sets()
        hit = next((x for x in sets if x["name"] == name), None)
        if hit is None:
            hit = {"name": name, "apps": []}
            sets.append(hit)
        if app_id not in hit["apps"]:
            hit["apps"].append(app_id)
        self._save_sets(sets)
        return hit

    def remove_from_set(self, name, app_id=None):
        """app_id=None：整個組合拿掉（只拿掉組合，軟體不動）。"""
        sets = self.app_sets()
        for x in sets:
            if x["name"] == name:
                x["apps"] = [] if app_id is None else [a for a in x["apps"] if a != app_id]
        self._save_sets(sets)

    def sets_of(self, app_id):
        return [x["name"] for x in self.app_sets() if app_id in x["apps"]]

    def toggle_pin(self, app_id):
        ui = self.store.section("ui")
        pins = list(ui.get("pins", []))
        if app_id in pins:
            pins.remove(app_id)
        else:
            pins.append(app_id)
        ui["pins"] = pins
        self.store.save()
        return app_id in pins

    def move_pin(self, app_id, delta):
        """常用列的順序：往前（-1）或往後（+1）移一格。"""
        ui = self.store.section("ui")
        pins = list(ui.get("pins", []))
        if app_id not in pins:
            return pins
        i = pins.index(app_id)
        j = min(len(pins) - 1, max(0, i + delta))
        pins.insert(j, pins.pop(i))
        ui["pins"] = pins
        self.store.save()
        return pins

    def place_pin(self, app_id, before_id=None):
        """常用列用拖的換位置（v0.52.0）：放到 before_id 前面；None＝放到最後。"""
        ui = self.store.section("ui")
        pins = list(ui.get("pins", []))
        if app_id not in pins or app_id == before_id:
            return pins
        pins.remove(app_id)
        pins.insert(pins.index(before_id) if before_id in pins else len(pins), app_id)
        ui["pins"] = pins
        self.store.save()
        return pins

    def big_tiles(self):
        """常用列裡放大的啟動磚（v0.52.0）：直接看得到即時數據。"""
        return [a for a in self.store.section("ui").get("big_tiles", []) or []]

    def toggle_big_tile(self, app_id):
        big = self.big_tiles()
        big.remove(app_id) if app_id in big else big.append(app_id)
        self.ui_set("big_tiles", big)
        return app_id in big

    def ui_get(self, key, default=None):
        return self.store.section("ui").get(key, default)

    def ui_set(self, key, value):
        self.store.section("ui")[key] = value
        self.store.save()

    NEWS_MAX_AGE = 24 * 3600
    MARK_SLACK_S = 5
