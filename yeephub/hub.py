"""Yeep Hub 的大腦（畫面以外的全部）：讀清單、查版本、更新、還原、收更新。畫面（gui.py）只呼叫這裡。

規則
  · 只在打開 Yeep Hub 時查一次（refresh(auto=True)），和按「檢查更新」時查（refresh(auto=False)）；背景不跑。
  · 離線模式（和其他 Yeep 軟體共用的開關）打開時，自動檢查不連網；按「檢查更新」照常連一次。
  · 沒有網路：顯示上次存下來的資料和時間；打開軟體不需要網路。
  · 每個軟體各自更新（沒有「全部更新」）。開發資料夾（有 .git）只能用收更新。
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time

from . import config, estimate, fsutil, installer, localapps, owner, plugins, procs, receivecheck, sources, status
from .net import Net, NetError
from .store import Store
from .yeep_core import netstate
from .yeep_core import receivemark as RM
from . import receivelog as RL


class HubError(Exception):
    pass


class Hub:
    def __init__(self, cfg=None, store=None, net=None, inst=None, platform=None, exists=None, proc_runner=None,
                 offline_mode=None, status_dir=None):
        self.cfg = cfg or config.load()
        self.store = store or Store()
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
        self.owners = {a["id"]: owner.detect(a, self.exists) for a in self.apps()}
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
        return [self._overlay(a, cus.get(a["id"])) for a in out] if cus else out

    def app(self, app_id):
        try:
            base = config.find(self.cfg, app_id)
        except KeyError:
            if app_id not in self._local:
                raise
            base = self._local[app_id]
        return self._overlay(base, self.store.section("custom").get(app_id))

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
            self._local[man["id"]] = localapps.to_app(man, folder)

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
            try:
                kind, aid = self.add_folder(p, now=now)
            except HubError:
                continue
            added.append(aid)
        return added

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

    # ---- 每週回顧（v0.8.0）：從動態算這週開了哪些、更新幾次、哪個最常用 ----
    @staticmethod
    def week_start(now=None):
        t = time.localtime(now or time.time())
        midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
        return midnight - t.tm_wday * 86400

    def weekly(self, now=None, weeks_ago=0):
        """{start, end, opens:{id:n}, top:(id, n), updates, rollbacks, receives, published, cleaned_bytes, fails, days}"""
        now = now or time.time()
        start = self.week_start(now) - weeks_ago * 7 * 86400
        end = start + 7 * 86400 if weeks_ago else now
        out = {"start": start, "end": end, "opens": {}, "updates": 0, "rollbacks": 0, "receives": 0, "published": 0,
               "cleaned": 0, "fails": 0, "days": set(), "receive_list": [], "update_list": []}
        for e in self.store.section("events").get("items", []):
            t = float(e.get("t", 0) or 0)
            if not (start <= t < end):
                continue
            k, aid = e.get("kind"), e.get("app")
            out["days"].add(time.strftime("%Y-%m-%d", time.localtime(t)))
            if k == "open" and aid:
                out["opens"][aid] = out["opens"].get(aid, 0) + 1
            elif k == "update":
                out["updates"] += 1
                out["update_list"].append({"t": t, "app": aid, "text": str(e.get("text", ""))})
            elif k == "rollback":
                out["rollbacks"] += 1
            elif k == "receive":
                out["receives"] += 1
                txt = str(e.get("text", ""))
                out["published"] += "已發佈" in txt
                m = re.search(r"v([0-9][0-9A-Za-z.\-]*)", txt)
                why = re.search(r"沒有發佈（(.+?)）", txt)
                out["receive_list"].append({"t": t, "app": aid, "version": m.group(1) if m else "",
                                            "published": "已發佈" in txt, "reason": why.group(1) if why else ""})
            elif k == "clean":
                out["cleaned"] += 1
            elif k == "openfail":
                out["fails"] += 1
        out["days"] = len(out["days"])
        out["top"] = max(out["opens"].items(), key=lambda kv: kv[1]) if out["opens"] else None
        return out

    def weekly_lines(self, now=None, weeks_ago=0):
        """這週小結（v0.10.0）：收了哪些版本、打開了哪些軟體、更新了哪些。[(標題, 內容)]，沒有的不列。"""
        w = self.weekly(now, weeks_ago)
        name = lambda aid: self._name(aid)
        out = []
        if w["receive_list"]:
            parts = []
            for r in w["receive_list"]:
                mark = "✓" if r["published"] else "✗"
                extra = f"（{r['reason']}）" if r["reason"] and not r["published"] else ""
                parts.append(f"{name(r['app'])} v{r['version']} {mark}{extra}")
            out.append(("收更新", "、 ".join(parts)))
        if w["opens"]:
            top = sorted(w["opens"].items(), key=lambda kv: -kv[1])
            out.append(("打開", "、 ".join(f"{name(a)} {n} 次" for a, n in top)))
        if w["update_list"]:
            seen = []
            for u in w["update_list"]:
                if u["app"] not in seen:
                    seen.append(u["app"])
            out.append(("更新", "、 ".join(name(a) for a in seen)))
        if w["rollbacks"]:
            out.append(("還原", f"{w['rollbacks']} 次"))
        if w["fails"]:
            out.append(("沒開起來", f"{w['fails']} 次（看「動態」）"))
        if not weeks_ago:
            un = self.unused_text(now)
            if un:
                out.append(("多久沒用", un + "：用不到可以從常用拿掉，或收進比較下面的分組"))
        return out

    # ---- 收更新健康度（v0.25.0）：每個軟體最近幾次收更新，成功幾次、沒過的原因分類 ----
    RECEIVE_GROUPS = (("tests", "本機測試"), ("cloud_fail", "雲端測試"), ("cloud_wait", "雲端測試"),
                      ("network", "網路"), ("rate", "網路"), ("busy", "另一邊在收"),
                      ("version", "版本對不上"), ("diverged", "版本對不上"), ("changed", "檔案對不上"),
                      ("missing", "少了東西"), ("cancel", "取消"), ("nothing", "沒有東西可收"))

    def receive_stats(self, per_app=10):
        """[{app, name, n, ok, fails:[(分類, 次數)], avg_secs, last_at}]，沒過的多的排前面。
        從動態（收更新那幾筆，留最近 400 筆動態）算；花多久用收更新紀錄（最近 20 次）。只讀這台電腦的資料。"""
        title_code = {r[2]: r[0] for r in RL.REASONS}
        group = dict(self.RECEIVE_GROUPS)
        rows = {}
        for e in reversed(self.events(kinds=("receive",))):      # 舊的在前
            aid = e.get("app")
            if not aid:
                continue
            txt = str(e.get("text", ""))
            ok = "已發佈" in txt
            m = re.search(r"沒有發佈（(.+?)）", txt)
            cat = "" if ok else group.get(title_code.get(m.group(1) if m else "", ""), "其他")
            rows.setdefault(aid, []).append((float(e.get("t", 0) or 0), ok, cat))
        secs = {}
        for it in self.receive_log():
            if isinstance(it, dict) and it.get("done") and it.get("secs"):
                secs.setdefault(it.get("app"), []).append(float(it["secs"]))
        out = []
        for aid, rs in rows.items():
            rs = rs[-per_app:]
            fails = {}
            for _t, ok, cat in rs:
                if not ok:
                    fails[cat] = fails.get(cat, 0) + 1
            sx = secs.get(aid) or []
            out.append({"app": aid, "name": self._name(aid), "n": len(rs), "ok": sum(1 for r in rs if r[1]),
                        "fails": sorted(fails.items(), key=lambda kv: -kv[1]),
                        "avg_secs": round(sum(sx) / len(sx), 1) if sx else None, "last_at": rs[-1][0]})
        out.sort(key=lambda r: (-(r["n"] - r["ok"]), r["name"]))
        return out

    @staticmethod
    def receive_stats_line(r):
        """一行給人看的：「Magic Tool：10 次裡 7 次發佈；沒過：本機測試 2、雲端測試 1；平均 2 分 10 秒」。"""
        text = f"{r['name']}：{r['n']} 次裡 {r['ok']} 次發佈"
        if r["fails"]:
            text += "；沒過：" + "、".join(f"{c} {n}" for c, n in r["fails"])
        if r["avg_secs"]:
            m, s = divmod(int(round(r["avg_secs"])), 60)
            text += "；收完平均 " + (f"{m} 分 {s} 秒" if m else f"{s} 秒")
        return text

    # ---- 多久沒用（v0.25.0）：每週回顧列出超過兩週沒打開的軟體 ----
    UNUSED_DAYS = 14

    def unused_apps(self, now=None, days=None):
        """[(id, 幾天沒開（沒開過 → None）, 在常用裡嗎)]：這台電腦裝了、超過 days 天沒從 Yeep Hub 打開的。
        沒開過的只算裝了超過 days 天的（剛裝的不算）。"""
        now = now or time.time()
        days = self.UNUSED_DAYS if days is None else days
        pins = set(self.pins())
        out = []
        for app in self.apps(include_hub=False):
            v = self.view(app)
            if not v.get("is_installed") or v.get("website_only"):
                continue
            last = self.last_opened(app["id"])
            if last:
                d = int((now - float(last)) // 86400)
                if d >= days:
                    out.append((app["id"], d, app["id"] in pins))
            else:
                since = self.installed_since(app["id"])
                if since and now - since >= days * 86400:
                    out.append((app["id"], None, app["id"] in pins))
        out.sort(key=lambda x: -(x[1] if x[1] is not None else 10 ** 6))
        return out

    def installed_since(self, app_id):
        """這台電腦第一次看到這個軟體裝好的時間（v0.25.0；沒記過 → None）。"""
        try:
            return float(self.store.section("installed_seen").get(app_id))
        except (TypeError, ValueError):
            return None

    def note_installed(self, app_id, now=None):
        seen = self.store.section("installed_seen")
        if app_id not in seen:
            seen[app_id] = now or time.time()

    def unused_text(self, now=None):
        rows = self.unused_apps(now)
        if not rows:
            return ""
        return "、 ".join(self._name(a) + ("（沒開過）" if d is None else f" {d} 天") + ("・在常用裡" if pin else "")
                         for a, d, pin in rows)

    def _name(self, aid):
        try:
            return self.app(aid)["name"]
        except (KeyError, TypeError):
            return str(aid)

    def weekly_text(self, now=None, weeks_ago=0):
        """一句話的回顧（動態島、動態視窗用）。"""
        w = self.weekly(now, weeks_ago)
        if not (w["opens"] or w["updates"] or w["receives"] or w["rollbacks"]):
            return ""
        parts = [f"打開 {sum(w['opens'].values())} 次（{len(w['opens'])} 個軟體）"]
        if w["top"]:
            try:
                parts.append(f"最常用 {self.app(w['top'][0])['name']}（{w['top'][1]} 次）")
            except KeyError:
                pass
        if w["updates"]:
            parts.append(f"更新 {w['updates']} 次")
        if w["receives"]:
            parts.append(f"收更新 {w['receives']} 次（發佈 {w['published']}）")
        if w["fails"]:
            parts.append(f"開不起來 {w['fails']} 次")
        return "　·　".join(parts)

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

    # ---- 卡片上的即時數據（v0.7.0，見 status.py） ----
    def card_data(self, app):
        if self.present or not self.store.section("ui").get("card_data", True) or app["id"] in self.store.section("ui").get(
                "card_data_hidden", []):
            return None
        override = self._status_override(app)
        if override:
            app = dict(app, status_file=override)
        return self.status.read(app)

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
    QUICK_WATCH_S = 20 * 60      # 變了但還沒好（Release 還在建、待收的雲端測試還在跑）：最多再跟 20 分鐘

    QUICK_CHOICES = (("60", "每 1 分鐘"), ("120", "每 2 分鐘"), ("300", "每 5 分鐘"))   # v0.22.0 可以選
    QUICK_BATTERY_MIN_S = 300    # 筆電用電池時：至少 5 分鐘（而且是平常的 2 倍）

    def quick_on(self):
        return bool(self.ui_get("quick_check", True))

    def quick_every(self):
        """「新版一發佈就通知」的間隔（秒，字串）：60／120／300，看不懂就 120。"""
        v = str(self.ui_get("quick_every", str(self.QUICK_EVERY_S)))
        return v if v in dict(self.QUICK_CHOICES) else str(self.QUICK_EVERY_S)

    def quick_interval(self, battery=None):
        """這一輪要等幾秒：選的間隔；用電池時放慢（2 倍、至少 5 分鐘）。"""
        secs = int(self.quick_every())
        if battery:
            secs = max(self.QUICK_BATTERY_MIN_S, secs * 2)
        return secs

    def auto_update_on(self):
        """「發佈後自動更新」（v0.22.0，預設關）：有新版就自己裝（開著的等你關掉時裝），不用按。"""
        return bool(self.ui_get("auto_update", False))

    AUTO_MODES = (("follow", "跟著總開關"), ("on", "一律自動更新"), ("off", "不要自動更新"))

    def auto_update_mode(self, app_id):
        """這個軟體自己的自動更新設定（v0.34.0）：follow（跟著「發佈後自動更新」）／on／off。"""
        per = self.ui_get("auto_update_apps", {})
        mode = per.get(app_id) if isinstance(per, dict) else None
        return mode if mode in ("on", "off") else "follow"

    def auto_update_for(self, app_id):
        mode = self.auto_update_mode(app_id)
        return self.auto_update_on() if mode == "follow" else mode == "on"

    def set_auto_update_mode(self, app_id, mode):
        per = self.ui_get("auto_update_apps", {})
        per = dict(per) if isinstance(per, dict) else {}
        if mode in ("on", "off"):
            per[app_id] = mode
        else:
            per.pop(app_id, None)
        self.ui_set("auto_update_apps", per)
        return self.auto_update_mode(app_id)

    def note_auto_updated(self, app_id, version, notes=None):
        """自動更新裝好了：記下來，下次你看到 Yeep Hub 時說一次「這版改了什麼」（v0.34.0）。"""
        self.store.section("auto_updated")[app_id] = {
            "version": str(version), "at": time.time(), "notes": [str(n)[:200] for n in (notes or [])][:5]}
        self.store.save()

    def auto_updated_unseen(self, clear=True):
        """還沒跟你說過的自動更新：[(軟體 id, 名字, 版本, 說明)]；clear：說過就清掉。"""
        sec = self.store.section("auto_updated")
        out = []
        for aid, it in list(sec.items()):
            if isinstance(it, dict):
                try:
                    name = self.app(aid)["name"]
                except KeyError:
                    name = aid
                out.append((aid, name, it.get("version", ""), list(it.get("notes") or [])))
        if out and clear:
            sec.clear()
            self.store.save()
        return out

    def _quick_kind(self, app):
        kind = (app.get("published") or {}).get("kind")
        return kind if app.get("repo") and kind in ("main_release_json", "github_release", "tallomi_manifest") else None

    @staticmethod
    def _newest_tag(tags):
        vers = [t.lstrip("vV") for t in tags if re.match(r"^[vV]?\d+(\.\d+)*$", t)]
        best = None
        for v in vers:
            if best is None or sources.newer(v, best):
                best = v
        return best

    def quick_check(self, now=None):
        """一輪快速檢查：每個 repo 讀一次分支／標籤清單，和上次比 → 要重新查的軟體 id（set）。
        第一次只記下來（打開時本來就完整查過）；沒網路就整輪停。不連 API、不下載。"""
        now = time.time() if now is None else now
        seen = self.store.section("quick_refs")
        watch = self.store.section("quick_watch")
        tagv = self.store.section("quick_tags")
        owner_ids = {a for a, o in (getattr(self, "owners", None) or {}).items() if o}
        changed = set()
        cache = {}
        for app in self.apps():
            kind = self._quick_kind(app)
            if not kind:
                continue
            repo = app["repo"]
            if repo not in cache:
                try:
                    cache[repo] = self.net.heads_and_tags(repo)
                except NetError as e:
                    if getattr(e, "offline", False):
                        return set()
                    cache[repo] = None
            got = cache[repo]
            if got is None:
                continue
            heads, tags = got
            sig = [heads.get("main", "")]
            if kind == "github_release":
                newest = self._newest_tag(tags)
                sig.append(newest or "")
                if newest:
                    tagv[app["id"]] = newest
            if app["id"] in owner_ids:                       # 擁有者：待收的版本（同一個 repo 的 pending）也要馬上知道
                sig.append(heads.get("pending", ""))
            sig = "|".join(sig)
            aid = app["id"]
            if seen.get(aid) != sig:
                if aid in seen:
                    changed.add(aid)
                seen[aid] = sig
        for aid, until in list(watch.items()):
            if now > float(until or 0):
                watch.pop(aid, None)
            else:
                changed.add(aid)
        self.store.save()
        return changed

    def quick_after(self, aids, now=None):
        """查完之後：還沒好的（標籤有了但 Release 還沒建好、待收的雲端測試還在跑）繼續跟（最多 QUICK_WATCH_S）；好了就不跟。"""
        now = time.time() if now is None else now
        watch = self.store.section("quick_watch")
        tagv = self.store.section("quick_tags")
        for aid in aids:
            app = self.app(aid)
            if app is None:
                watch.pop(aid, None)
                continue
            v = self.view(app)
            latest = (v.get("published") or {}).get("version")
            waiting = False
            if self._quick_kind(app) == "github_release" and tagv.get(aid) and (not latest or sources.newer(tagv[aid], latest)):
                waiting = True                                # 標籤推了、GitHub 還在建 Release
            if (v.get("pending") or {}).get("ci_state") == "running":
                waiting = True                                # 待收的雲端測試還在跑
            if waiting:
                watch.setdefault(aid, now + self.QUICK_WATCH_S)
            else:
                watch.pop(aid, None)
        self.store.save()

    # ---- 剛發佈：網站還沒跟上（v0.20.0）----
    JUST_PUBLISHED_S = 30 * 60                 # 發佈後 30 分鐘內網站還是舊的：當成「網站更新中」，不說「還沒發佈」
    PUBLISH_RECHECK_S = (120, 300, 600)        # 發佈後 2、5、10 分鐘在背景再查一次那個軟體（跟上了就不再查）

    def note_published(self, app_id, version, now=None):
        """收更新發佈了 version：記下來，之後幾分鐘內網站還是舊的就不說「比網站新・還沒發佈」，並且排再查一次。"""
        if not version:
            return
        self.store.section("just_published")[app_id] = {"version": str(version), "t": time.time() if now is None else now,
                                                        "checks": 0}

    def _published_rec(self, app_id, now=None):
        """還在等網站跟上的那一筆（跟上了、超過 30 分鐘 → 刪掉回傳 None）。"""
        recs = self.store.section("just_published")
        rec = recs.get(app_id)
        if not isinstance(rec, dict):
            recs.pop(app_id, None)
            return None
        now = time.time() if now is None else now
        pub, _ = self.store.get_cache(app_id, "published")
        latest = (pub or {}).get("version")
        if (latest and not sources.newer(rec.get("version"), latest)) or now - float(rec.get("t") or 0) > self.JUST_PUBLISHED_S:
            recs.pop(app_id, None)               # 網站跟上了，或等太久（那就是真的沒發佈成功：照舊說「還沒發佈」）
            return None
        return rec

    def just_published(self, app_id, installed, latest, now=None):
        """這台電腦的版本比網站新，是不是因為剛發佈、網站還沒跟上 → 那一版的版本號；不是 → None。"""
        rec = self._published_rec(app_id, now)
        if not rec or not installed or sources.newer(installed, rec["version"]):
            return None
        return rec["version"]

    def publish_recheck_due(self, now=None):
        """下一次要再查網站還有幾秒（沒有在等的 → None）。"""
        now = time.time() if now is None else now
        best = None
        for aid in list(self.store.section("just_published")):
            rec = self._published_rec(aid, now)
            if not rec or rec.get("checks", 0) >= len(self.PUBLISH_RECHECK_S):
                continue
            due = float(rec["t"]) + self.PUBLISH_RECHECK_S[rec.get("checks", 0)] - now
            best = due if best is None else min(best, due)
        return None if best is None else max(1.0, best)

    def publish_recheck_ids(self, now=None):
        """現在該再查網站的軟體（查了就記一次，最多 len(PUBLISH_RECHECK_S) 次）。"""
        now = time.time() if now is None else now
        out = set()
        for aid in list(self.store.section("just_published")):
            rec = self._published_rec(aid, now)
            n = (rec or {}).get("checks", 0)
            if rec and n < len(self.PUBLISH_RECHECK_S) and now >= float(rec["t"]) + self.PUBLISH_RECHECK_S[n]:
                rec["checks"] = n + 1
                out.add(aid)
        if out:
            self.store.save()
        return out

    def tell_updated(self, app_id, version):
        """收更新發佈了新版：跟那個軟體說一聲（它開著的話，下次回到前面時說「關掉再打開就是新版」）。同一版只說一次。"""
        if not version or app_id == "yeephub":
            return None
        told = self.store.section("ui").setdefault("updated_told", {})
        if told.get(app_id) == version:
            return None
        told[app_id] = version
        return self.send_msg(app_id, "updated", {"version": version}, f"新版 v{version} 已發佈")

    def _compat_issues(self):
        """體檢（v0.17.0）：各軟體認得的訊息格式和 Yeep Hub 的對不上 → 說要先更新哪一個。
        讀 yeepmsg.announced()（各軟體打開時寫的 _apps/<id>.json；hubstatus 不動，兩個 repo 的共用程式指紋要一樣）。"""
        from .yeep_core import yeepmsg
        out = []
        said = yeepmsg.announced()
        for app in self.apps():
            msg = (said.get(app["id"]) or {}).get("msg")
            if not isinstance(msg, int) or msg == yeepmsg.FORMAT:
                continue
            older = app["name"] if msg < yeepmsg.FORMAT else self.name
            out.append({"app": app["id"] if msg < yeepmsg.FORMAT else None, "name": app["name"], "level": "warn",
                        "fix": "card" if msg < yeepmsg.FORMAT else "check",
                        "text": f"{app['name']} 和 {self.name} 互傳訊息的格式對不上（{app['name']} 是第 {msg} 版、"
                                f"{self.name} 是第 {yeepmsg.FORMAT} 版）：先更新 {older}，帶資料打開、新版通知才會正常"})
        return out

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

    def log_event(self, kind, app_id, text, now=None, save=True):
        items = self.store.section("events").setdefault("items", [])
        items.append({"t": now or time.time(), "kind": kind, "app": app_id, "text": str(text)[:200]})
        del items[:-self.EVENTS_KEEP]
        if save:
            self.store.save()

    def events(self, app_id=None, kinds=None):
        """新的在前：[{t, kind, app, text}]。"""
        out = [e for e in self.store.section("events").get("items", []) if isinstance(e, dict)]
        if app_id:
            out = [e for e in out if e.get("app") == app_id]
        if kinds:
            out = [e for e in out if e.get("kind") in kinds]
        # 同一個時間（Windows 的時鐘大約 15 ms 才跳一次）：後記的排前面（v0.9.0；以前同時間的順序會反過來）
        order = sorted(enumerate(out), key=lambda ie: (-float(ie[1].get("t", 0)), -ie[0]))
        return [e for _i, e in order]

    # ---- 體檢（v0.7.0）：每個軟體現在有沒有要注意的地方 ----
    def health(self):
        """[{app, name, level: bad/warn, text, fix}]；fix：folder（選資料夾）、log（看紀錄）、card（跳到卡片）、yeepjson。"""
        out = []
        for app in self.apps(include_hub=False):
            aid = app["id"]
            v = self.view(app)
            chosen = self.store.section("dirs").get(aid)
            if chosen and not os.path.isdir(chosen):
                out.append({"app": aid, "name": app["name"], "level": "bad", "fix": "folder",
                            "text": f"記住的資料夾不見了：{chosen}（搬走了？）"})
                continue
            if not v["is_installed"]:
                continue
            folder = v["folder"]
            if not procs.find_launch(folder, app["install"].get("launch", []))[0]:
                out.append({"app": aid, "name": app["name"], "level": "bad", "fix": "folder",
                            "text": "找不到啟動檔，打不開"})
            rec = self.store.section("opens").get(aid) or {}
            if rec.get("fail"):
                out.append({"app": aid, "name": app["name"], "level": "warn", "fix": "log",
                            "text": f"上次打開沒有成功（代碼 {rec['fail']}）"})
            if app["install"].get("version_probe") and not v["installed"] and not v["website_only"] \
                    and not app.get("local"):
                out.append({"app": aid, "name": app["name"], "level": "warn", "fix": "card",
                            "text": "讀不到版本號：可能裝得不完整"})
            py = self._python_problem(app, folder)
            if py:
                out.append({"app": aid, "name": app["name"], "level": "warn", "fix": "log", "text": py})
            for where, target in self._bad_shortcuts(app, folder):
                out.append({"app": aid, "name": app["name"], "level": "warn", "fix": "card",
                            "text": f"{where}的捷徑指到 {target}，不是現在的資料夾（從捷徑打開會開到舊的；從 Yeep Hub 開沒問題）"})
            free = installer.disk_free(folder)
            if free is not None and free < 500 * 1024 * 1024:
                out.append({"app": aid, "name": app["name"], "level": "warn", "fix": "card",
                            "text": f"它所在的磁碟只剩 {estimate.fmt_bytes(free)}"})
            diff = self.yeep_json_diff(app, folder) if self.owner_mode else ""
            if diff:
                out.append({"app": aid, "name": app["name"], "level": "warn", "fix": "card",
                            "text": "Yeep Hub 的 apps.json 和它資料夾裡的 yeep.json 不一樣（以 yeep.json 為準，"
                                    "請 Claude 照著改 apps.json）：" + diff})
            if v.get("staged") and not os.path.isfile(v["staged"].get("zip", "")):
                out.append({"app": aid, "name": app["name"], "level": "warn", "fix": "card",
                            "text": "排好的「下次開啟時更新」檔案不見了（按「整理空間」會清掉）"})
        for folder, why in self.local_errors.items():
            out.append({"app": None, "name": os.path.basename(folder) or folder, "level": "bad", "fix": "yeepjson",
                        "text": f"{folder}：{why}"})
        out += self._receive_health()
        err = self.error_issue()
        if err:
            out.append(err)
        slow = self._startup_issue()
        if slow:
            out.append(slow)
        out += self._compat_issues()
        return out

    # ---- 錯誤紀錄（v0.13.0 寫，v0.14.0 放進體檢）----
    ERROR_DAYS = 7
    ERROR_KEEP = 400 * 1024

    def error_log_path(self):
        return os.path.join(self.data_dir, "logs", "error.log")

    def write_error(self, text, now=None):
        """記一個錯（每一筆開頭是「YYYY-MM-DD HH:MM:SS 」）；超過 400 KB 只留最後 200 KB。寫不進去就算了。"""
        p = self.error_log_path()
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ", time.localtime(now or time.time()))
                        + str(text).rstrip("\n") + "\n\n")
            if os.path.getsize(p) > self.ERROR_KEEP:
                with open(p, encoding="utf-8", errors="replace") as f:
                    tail = f.read()[-self.ERROR_KEEP // 2:]
                cut = re.search(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d ", tail, re.M)   # 從完整的一筆開始
                with open(p, "w", encoding="utf-8") as f:
                    f.write(tail[cut.start():] if cut else tail)
        except OSError:
            pass

    def recent_errors(self, now=None, days=None):
        """還沒看過的、最近幾天的錯：[{t, head}]（舊到新）。按過「看錯誤紀錄」的不再算（ui.errors_seen）。只讀這台電腦的一個檔。"""
        now = now or time.time()
        since = max(now - (days or self.ERROR_DAYS) * 86400, float(self.ui_get("errors_seen", 0) or 0))
        try:
            with open(self.error_log_path(), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            return []
        out = []
        for m in re.finditer(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (.*?)(?=^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d |\Z)",
                             text, re.M | re.S):
            try:
                t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                continue
            if t <= since:
                continue
            lines = [ln.strip() for ln in m.group(2).strip().splitlines() if ln.strip()]
            head = lines[-1] if lines else ""          # traceback 的最後一行就是錯在哪（ValueError: …）
            out.append({"t": t, "head": head[:120]})
        return out

    def error_issue(self, now=None):
        errs = self.recent_errors(now)
        if not errs:
            return None
        last = errs[-1]
        return {"app": None, "name": self.name, "level": "warn", "fix": "errorlog",
                "text": f"最近 {self.ERROR_DAYS} 天出了 {len(errs)} 個錯，Yeep Hub 照常開著；最後一個在 "
                        f"{time.strftime('%m-%d %H:%M', time.localtime(last['t']))}：{last['head'] or '（沒有說明）'}"}

    def errors_seen(self, now=None):
        """按了「看錯誤紀錄」：這之前的錯體檢不再說。"""
        self.ui_set("errors_seen", now or time.time())

    def receive_check(self, online=None):
        """收更新前檢查（v0.9.1）：每個有收更新的軟體 → [{id, name, state, text}]，state 是 ready／wait／none／bad／offline。
        GitHub 的部分和 tools/check_receive.py 同一套（receivecheck.check），再加這台電腦的部分（卡片上有沒有收更新、
        另一邊是不是正在收）。沒有網路就只看這台電腦。只讀，不改任何東西；會連網，要在背景執行緒呼叫。"""
        net_ok = self.online() if online is None else online
        rows = []
        for app in receivecheck.apps_with_pending(self.apps(include_hub=True)):
            reason = receivecheck.local_reason(app, self.exists, marks=self.marks)
            if net_ok:
                state, text = receivecheck.combine(receivecheck.check(app, self.net), reason)
            elif reason:
                state, text = "bad", f"這台電腦：{reason}（沒有網路，GitHub 的部分沒查）"
            else:
                state, text = "offline", "這台電腦的收更新按鈕沒問題；沒有網路，GitHub 的部分沒查"
            if state == "none" and reason and "沒有開發資料夾" in reason:
                text += f"（{reason}）"
            rows.append({"id": app["id"], "name": app["name"], "state": state, "text": text})
        return rows

    # ---- 打開花多久（v0.16.0）----
    SLOW_START_S = 3.0

    def note_startup(self, secs, background=False):
        """記下這次打開花幾秒（畫好第一個畫面為止；最近 8 次）。開機那次另外記（那時電腦本來就忙）。"""
        self.store.add_timing("_hub", "startup_bg_s" if background else "startup_s", round(float(secs), 2))
        self.store.save()

    def startup_stats(self):
        """(這次, 之前幾次的中位數, 次數)；沒有紀錄 → None。"""
        hist = self.store.timings("_hub", "startup_s")
        if not hist:
            return None
        before = sorted(hist[:-1])
        mid = before[len(before) // 2] if before else None
        return hist[-1], mid, len(hist)

    def _startup_issue(self):
        st = self.startup_stats()
        if not st or st[1] is None:
            return None
        last, mid, _n = st
        if last >= self.SLOW_START_S and last >= mid * 2:
            return {"app": None, "name": self.name, "level": "warn", "fix": "housekeep",
                    "text": f"上次打開花了 {last:.1f} 秒，比平常（{mid:.1f} 秒）慢很多；可能是電腦正忙、或暫存太多"
                            "（可以按「整理空間」；一直這樣請把動態「複製全部」貼給 Claude）"}
        return None

    def yeep_json_diff(self, app, folder):
        """擁有者（v0.26.0）：軟體資料夾裡有 yeep.json、id 一樣，和 apps.json 不一樣的欄位 → 一行字；一樣或沒有 → ""。"""
        if app.get("local") or not folder:
            return ""
        path = os.path.join(folder, localapps.MANIFEST)
        try:
            if not os.path.isfile(path) or os.path.getsize(path) > localapps.MAX_BYTES:
                return ""
            with open(path, encoding="utf-8-sig") as f:
                man = json.load(f)
        except (OSError, ValueError):
            return ""
        if not isinstance(man, dict) or man.get("id") != app["id"]:
            return ""
        return localapps.compare_text(localapps.compare(app, man))

    def health_ok(self):
        """體檢裡「正常」的那幾行（v0.9.1，使用者：體檢只列問題，加一行「收更新按鈕：6 個軟體都有 ✓」一眼就知道）。
        只在擁有者的電腦說收更新按鈕；不算進 health()（篩選列、AI 數的是要注意的地方）。"""
        out = []
        if self.owner_mode:
            apps = [a for a in self.apps(include_hub=True) if (a.get("owner") or {}).get("clone")]
            have = [a["name"] for a in apps if self.owners.get(a["id"])]
            missing = [a["name"] for a in apps if not self.owners.get(a["id"])]
            if not missing:
                text = f"收更新按鈕：{len(have)} 個軟體都有 ✓（{'、'.join(have)}）"
            else:
                text = (f"收更新按鈕：{len(have)} 個有；{'、'.join(missing)} 沒有\n"
                        f"（這台電腦沒有它的開發資料夾，或看下面的原因）")
            out.append({"name": "收更新", "text": text, "all": not missing})
        st = self.startup_stats()
        if st:
            last, mid, n = st
            text = f"打開 Yeep Hub 花 {last:.1f} 秒" + (f"（之前 {n - 1} 次的中位數 {mid:.1f} 秒）" if mid is not None else "")
            out.append({"name": "打開速度", "text": text, "all": not self._startup_issue()})
        return out

    def _receive_health(self):
        """擁有者：每個待收的版本現在收得了嗎（v0.9.0；和卡片的收更新按鈕、tools/check_receive.py 同一套判斷）。
        只用上次檢查更新存下來的資料，不連網。開發資料夾在但收更新 bat 或金鑰不見了也說（不然卡片上就沒有收更新按鈕）。"""
        out = []
        for app in self.apps(include_hub=True):
            aid, own = app["id"], app.get("owner") or {}
            clone = config.expand(own.get("clone", "")) if own else ""
            if not owner.dev_folder_ok(app, clone, self.exists):
                # 收更新按鈕檢查（v0.9.1）：資料夾在、但不是 git 副本 → 卡片上沒有收更新（只在擁有者的電腦上說：
                # 同事把軟體裝在同一個位置是正常的）
                if clone and self.owner_mode and owner.needs_git(app) and self.exists(clone):
                    out.append({"app": aid, "name": app["name"], "level": "warn", "fix": "card",
                                "text": f"{clone} 在，但不是用 GitHub Desktop Clone 的（沒有 .git），所以卡片上沒有收更新："
                                        f"用 GitHub Desktop 把 {app.get('repo', '這個 repo')} Clone 到這裡"})
                continue
            info = self.owners.get(aid)
            if not info:
                bat = os.path.join(clone, own.get("receive", "收更新.bat"))
                why = (f"找不到收更新：{bat}" if not self.exists(bat)
                       else f"找不到發佈金鑰：{config.expand(own.get('signing_key', ''))}")
                out.append({"app": aid, "name": app["name"], "level": "warn", "fix": "card",
                            "text": f"有開發資料夾，但{why}，所以卡片上沒有收更新"})
                continue
            pend, _ = self.store.get_cache(aid, "pending")
            if not pend or pend.get("same_as_main"):
                continue
            ok, why = owner.can_receive(pend)
            if not ok:
                out.append({"app": aid, "name": app["name"], "level": "bad", "fix": "card",
                            "text": f"待收的 v{pend.get('version')} 現在收不了：{why}"})
        return out

    # 體檢：找不找得到 Python（v0.8.0）
    python_finder = None          # 測試用：換成假的「找 python」

    def _python_problem(self, app, folder, platform=None):
        """啟動檔是 bat 而且會用到 python／conda，但這台電腦找不到 → 一句說明；沒問題回傳 None。（只看 Windows）"""
        if not (platform or config.platform_key()) == "windows":
            return None
        rel, path = procs.find_launch(folder, app["install"].get("launch", []))
        if not rel or not path.lower().endswith((".bat", ".cmd")):
            return None
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read(20000).lower()
        except OSError:
            return None
        if "python" not in text and "conda" not in text:
            return None
        if os.path.isdir(os.path.join(folder, ".venv")) or os.path.isdir(os.path.join(folder, "venv")):
            return None
        finder = self.python_finder or _find_python
        if finder():
            return None
        return f"{rel} 要用 Python，這台電腦找不到 Python 或 Anaconda（打開會失敗）"

    # 體檢：捷徑是不是指到現在的資料夾（v0.8.0；只讀 .lnk，不改）
    shortcut_places = None        # 測試用：[(說明, 資料夾)]

    def _bad_shortcuts(self, app, folder):
        from . import shortcuts
        places = self.shortcut_places
        if places is None:
            if config.platform_key() != "windows":
                return []
            names = {"desktop": "桌面", "start": "開始功能表", "pinned": "工作列"}
            places = [(names.get(k, k), d) for k, d in shortcuts.places()]
        want = os.path.normcase(os.path.abspath(folder))
        names = {app["name"], app.get("orig_name") or app["name"]}
        out = []
        for where, d in places:
            for n in names:
                p = os.path.join(d, n + ".lnk")
                if not os.path.isfile(p):
                    continue
                target = shortcuts.read_target(p)
                if not target:
                    continue
                t = os.path.normcase(os.path.abspath(target))
                if not (t == want or t.startswith(want + os.sep)) and not os.path.exists(target):
                    out.append((where, target))
        return out

    def mark_open_failed(self, app_id, code):
        rec = self.store.section("opens").setdefault(app_id, {"n": 0})
        rec["fail"] = code
        self.log_event("openfail", app_id, f"一打開就結束了（代碼 {code}）", save=False)
        self.store.save()

    # ---- 自己取的名字、自己的圖示（v0.6.0；只存在這台電腦，apps.json 不動） ----
    @staticmethod
    def _overlay(app, cus):
        if not cus or not isinstance(cus, dict):
            return app
        a = dict(app)
        if cus.get("name"):
            a["orig_name"] = app["name"]
            a["name"] = cus["name"]
        if cus.get("icon") and os.path.isfile(cus["icon"]):
            a["icon_file"] = cus["icon"]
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

    # ---- 離線時按收更新：先排隊（v0.6.0） ----
    def receive_queue(self):
        """排隊等連上網路再收的：[{app, version, at}]（舊的在前）。軟體已經不在清單裡的不列。"""
        ids = {a["id"] for a in self.apps()}
        return [q for q in self.store.section("receive_queue").get("items", []) if q.get("app") in ids]

    def queue_receive(self, app_id, version=None, now=None):
        items = self.store.section("receive_queue").setdefault("items", [])
        items[:] = [q for q in items if q.get("app") != app_id]
        items.append({"app": app_id, "version": version, "at": now or time.time()})
        self.store.save()

    def unqueue_receive(self, app_id):
        items = self.store.section("receive_queue").setdefault("items", [])
        items[:] = [q for q in items if q.get("app") != app_id]
        self.store.save()

    def queued(self, app_id):
        return next((q for q in self.receive_queue() if q["app"] == app_id), None)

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

    @property
    def ai_owner(self):
        """AI 連線用的「擁有者的電腦」：有開發資料夾，而且有一個軟體的發佈私鑰是真的（見 owner.key_verified）。
        只有這樣 AI 才能打開軟體、收更新；其他電腦的 AI 只能看。算一次就記住（私鑰換了要重開 Yeep Hub）。"""
        if self._ai_owner is None:
            self._ai_owner = self.owner_mode and any(owner.key_verified(a, self.exists) for a in self.apps())
        return self._ai_owner

    def receive_log(self):
        """最近的收更新紀錄（新的在後面）：[{app, version, at, done, secs}]。"""
        return list(self.store.section("receive_log").get("items", []))

    def report_text(self, now=None, events=100):
        """匯出動態（v0.16.0）：這週小結、體檢、各軟體版本、最近的收更新紀錄（沒發佈的原因）、動態，一個純文字檔，
        方便貼給 Claude 看。只有這台電腦存的資料；不放金鑰、token、帳目（本來就沒有存這些）。"""
        from . import __version__
        now = now or time.time()
        when = lambda ts: time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts))) if ts else "?"
        lines = [f"{self.name} v{__version__}　匯出時間 {when(now)}", ""]
        wk = self.weekly_lines(now)
        if wk:
            lines += ["== 這週小結"] + [f"- {a}：{b}" for a, b in wk] + [""]
        lines.append("== 各軟體")
        for app in self.apps():
            v = self.view(app)
            pub = v.get("published") or {}
            row = f"- {app['name']}：這台電腦 {('v' + v['installed']) if v.get('installed') else '沒裝'}"
            if pub.get("version"):
                row += f"，已發佈 v{pub['version']}"
            pend = v.get("pending") or {}
            if v.get("owner") and pend.get("version") and not pend.get("same_as_main"):
                row += f"，待收 v{pend['version']}（雲端測試：{pend.get('ci_text') or pend.get('ci_state')}）"
            lines.append(row)
        lines.append("")
        issues = self.health()
        lines += ["== 體檢"] + ([f"- [{'要修' if i['level'] == 'bad' else '要注意'}] {i['name']}：{i['text']}"
                                 for i in issues] or ["- 全部正常"]) + [""]
        rows = self.receive_log()[-20:]
        if rows:
            lines.append("== 最近收更新")
            for r in reversed(rows):
                why = r.get("why") or {}
                lines.append(f"- {when(r.get('at'))} {self._name(r.get('app'))} v{r.get('version')}："
                             + ("已發佈" if r.get("done") else f"沒有發佈（{why.get('title') or '原因不明'}）")
                             + (f"，下一步：{why['next']}" if not r.get("done") and why.get("next") else ""))
            lines.append("")
        evs = self.events()[:events]
        if evs:
            lines += ["== 動態（新的在前）"] + [f"- {when(e.get('t'))} {self._name(e.get('app')) if e.get('app') else ''}"
                                             f"{'：' if e.get('app') else ''}{e.get('text', '')}" for e in evs]
        return "\n".join(lines).rstrip() + "\n"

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
        for d in cands:
            if installer.looks_installed(app, d):
                return d
        return None

    def set_folder(self, app_id, path):
        self.store.section("dirs")[app_id] = os.path.abspath(path)
        self.store.save()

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
    def refresh(self, auto=True, only=None):
        """查 GitHub。auto=True（打開時）且離線模式 → 不連網。回傳 {軟體: 錯誤訊息}（成功的不列）。"""
        errors = {}
        if auto and self.offline_mode():
            return {"*": "離線模式：按「檢查更新」才會連網"}
        self.last_offline = False
        sizes = self.store.section("sizes")
        for app in self.apps():
            if only and app["id"] not in only:
                continue
            if app["published"].get("kind") == "local":
                continue                     # 自己加的軟體：沒有發佈的地方，不檢查
            try:
                self.store.put_cache(app["id"], "published", sources.published(app, self.net, self.platform, sizes))
            except NetError as e:
                errors[app["id"]] = str(e)
                if e.offline:
                    self.last_offline = True
                    break                    # 沒網路：其他軟體也不用試了
            if self.owners.get(app["id"]):
                try:
                    pend = sources.pending(app, self.net, self.store.section("worklogs"))
                    self.store.put_cache(app["id"], "pending", pend)
                    self.note_pending(app["id"], pend)
                except NetError as e:
                    errors[app["id"] + ":pending"] = str(e)
                    if e.offline:
                        self.last_offline = True
                        break
        if self.last_offline:
            errors["*"] = netstate.OFFLINE_MSG
        if len(sizes) > 50:
            for k in list(sizes)[:-50]:
                sizes.pop(k, None)
        self.store.save()
        return errors

    # ---- 每張卡片要顯示的東西 ----
    def view(self, app):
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
             "rollback": self.inst.rollback_info(aid), "backups": self.inst.backups(aid), "staged": self.store.section("staged").get(aid),
             "skipped": self.store.section("skip").get(aid), "website_only": False}
        if v["is_installed"]:
            self.note_installed(aid)          # 「多久沒用」：沒開過的從這時候開始算（v0.25.0）
        latest = (pub or {}).get("version")
        dl = (pub or {}).get("download") or {}
        v["website_only"] = dl.get("kind") == "website"
        v["update"] = bool(latest and sources.newer(latest, cur) and v["is_installed"])
        v["paused_until"] = self.paused_until(aid)
        v["queued"] = self.queued(aid) if self.owners.get(aid) else None
        v["local"] = bool(app.get("local"))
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
            if ok and v.get("receive_busy"):
                ok, why = False, f"{v['receive_busy']}：等它跑完再收，不要同時收"
            newer_than_pub = sources.newer(v["pending"].get("version"), latest) or not latest
            v["can_receive"], v["receive_note"] = ok, why
            v["pending_newer"] = newer_than_pub
            v["receive_time"] = estimate.receive_range(self.store.timings(aid, "receive_s"),
                                                       v["pending"].get("ci_seconds"))
            v["pending_stack"] = self.pending_stack(aid, v["pending"])
        # 這台電腦的檔案比網站（main）上的新：收更新套用了、還沒發佈完成，同事拿不到（v0.10.0）
        v["ahead"] = bool(cur and latest and v["is_installed"] and sources.newer(cur, latest))
        # v0.20.0：剛發佈的那一版，網站幾分鐘後才看得到（GitHub 的快取、launcher 的 Release 要 Actions 建）：30 分鐘內不算「還沒發佈」
        jp = self.just_published(aid, cur, latest) if self.store.section("just_published").get(aid) else None
        v["just_published"] = jp if v["ahead"] else None     # 網站跟上了的那一筆，just_published 會順便刪掉
        if v["just_published"]:
            v["ahead"] = False
        v["receive_fail"] = self.receive_fail(aid, v["pending"]) if self.owners.get(aid) else None
        # v0.31.0（使用者 2026-12-22：「確定可以收再顯示能收，不行就顯示原因或紀錄」）：同一版上次在這台電腦沒收成、
        # 而且原因要 Claude 修（測試沒過、版本號、沒接在 main 後面…）→ 不算「可以收」，等那個對話推新的一版
        v["receive_blocked"] = False
        fail_key = ((v["receive_fail"] or {}).get("why") or {}).get("key")
        if v.get("can_receive") and fail_key in self.FAIL_BLOCKS:
            v["can_receive"], v["receive_blocked"] = False, True
            v["receive_note"] = (f"這一版上次在這台電腦沒收成（{v['receive_fail']['why']['title']}）：再收也會一樣，"
                                 "按「複製給那個對話」請它修好、推新的一版")
        v["pending_since"] = self.pending_since(aid, v["pending"]) if v["pending"] else None
        if self.present:                     # 展示模式（v0.26.0）：卡片上不出現擁有者的東西
            v.update(owner=None, pending=None, queued=None, receive_fail=None, pending_since=None,
                     receive_busy="", receive_last="", can_receive=False)
        return v

    def note_pending(self, app_id, pend, now=None):
        """記下這一版待收的是什麼時候第一次看到（v0.10.0：待收很多個時，等最久的排前面）。"""
        seen = self.store.section("pending_seen")
        ver = str((pend or {}).get("version") or "")
        if not ver:
            seen.pop(app_id, None)
            return
        cur = seen.get(app_id)
        if not isinstance(cur, dict) or cur.get("version") != ver:
            seen[app_id] = {"version": ver, "since": now or time.time()}

    def pending_since(self, app_id, pend=None):
        """這一版從什麼時候開始等你收（time.time()）；不知道 → None。"""
        cur = self.store.section("pending_seen").get(app_id)
        if not isinstance(cur, dict):
            return None
        if pend is not None and str(pend.get("version")) != cur.get("version"):
            return None
        try:
            return float(cur.get("since"))
        except (TypeError, ValueError):
            return None

    def last_receive(self, app_id):
        """這個軟體最近一次從 Yeep Hub 收更新的紀錄（沒有 → None）。"""
        for it in reversed(self.receive_log()):
            if isinstance(it, dict) and it.get("app") == app_id:
                return it
        return None

    def receive_fail(self, app_id, pending=None):
        """上次收更新沒發佈、而且待收的還是同一版 → {at, when, version, why, tail_lines}；不然 None。
        why：receivelog.diagnose 的結果（舊紀錄沒有 → 重新從存下來的最後幾行判斷）。"""
        it = self.last_receive(app_id)
        mark = self._folder_mark(app_id)
        if mark and float(mark.get("finished") or 0) > float((it or {}).get("at") or 0):
            # 最近一次是在資料夾雙擊收的（v0.11.0，yeep-core 1.5.0 的 tail）：用那一次的結果
            if mark.get("result") == "published":
                return None
            if pending is not None and str(pending.get("version")) != str(mark.get("version")):
                return None
            tail = mark.get("tail") or []
            return {"at": mark.get("finished"), "when": _fmt_at(mark.get("finished")), "version": mark.get("version"),
                    "why": RL.diagnose(tail, False), "tail_lines": len(tail), "by": "folder"}
        if not it or it.get("done"):
            return None
        if pending is not None and str(pending.get("version")) != str(it.get("version")):
            return None             # Claude 已經推了新的一版：舊的原因不算了
        if pending is None and not it.get("still_pending"):
            return None
        tail = it.get("tail") or []
        why = it.get("why") or RL.diagnose(tail, False)
        return {"at": it.get("at"), "when": _fmt_at(it.get("at")), "version": it.get("version"), "why": why,
                "tail_lines": len(tail)}

    FAIL_BLOCKS = ("tests", "tests_local", "version", "diverged", "changed", "missing", "cloud_fail")

    def ask_text(self, app_id):
        """收不了的時候貼給那個軟體的對話的一段（v0.31.0）：軟體、版本、為什麼收不了、有紀錄就附最後 40 行。收得了 → ""。"""
        app = self.app(app_id)
        v = self.view(app)
        pend = v.get("pending") or {}
        if not pend or v.get("can_receive"):
            return ""
        why = v.get("receive_busy") or v.get("receive_note") or {
            "running": "雲端測試還在跑", "failure": "雲端測試沒有通過：" + str(pend.get("ci_text") or ""),
            "none": "雲端測試還沒有紀錄"}.get(pend.get("ci_state"), "Yeep Hub 判斷現在收不了")
        text = f"{app['name']} v{pend.get('version')} 在 Yeep Hub 收不了。\n原因：{why}"
        fail = v.get("receive_fail")
        if fail:
            tail = self.receive_tail(app_id)
            text += "\n\n" + RL.for_claude(app["name"], fail.get("version") or pend.get("version"), fail.get("why"), tail)
        return text + "\n\n請修好之後推新的 pending（版本號往上加），並用 Yeep Hub 的 tools/check_receive.py 確認收得了。"

    def _folder_mark(self, app_id):
        """開發資料夾的收更新紀錄裡「資料夾雙擊收完」的那一筆（沒有 → None）。"""
        info = self.owners.get(app_id) if self.marks else None
        if not info:
            return None
        mark = RM.read(info["clone"])
        if not mark or mark.get("state") != "done" or mark.get("by") == "yeephub" or not mark.get("finished"):
            return None
        try:
            float(mark["finished"])
        except (TypeError, ValueError):
            return None
        return mark

    def receive_tail(self, app_id):
        """最近一次收更新視窗的最後幾行（list）。資料夾那邊比較新就用它的；再看紀錄裡存的，沒有再讀 logs/ 的檔。"""
        it = self.last_receive(app_id)
        mark = self._folder_mark(app_id)
        if mark and mark.get("tail") and float(mark["finished"]) > float((it or {}).get("at") or 0):
            return list(mark["tail"])
        if it and it.get("tail"):
            return list(it["tail"])
        return RL.read_tail(app_id)

    def installed_size(self, app):
        folder = self.folder(app)
        if not folder or not os.path.isdir(folder):
            return None
        return installer.folder_size(folder)

    # ---- 略過 / 稍後 ----
    def skip(self, app_id, version):
        self.store.section("skip")[app_id] = version
        self.store.save()

    def unskip(self, app_id):
        self.store.section("skip").pop(app_id, None)
        self.later.discard(app_id)
        self.store.save()

    def snooze(self, app_id):
        self.later.add(app_id)

    PAUSE_DAYS = 7

    def pause(self, app_id, days=None, now=None):
        """暫停更新：這段時間不提醒（卡片上看得到暫停到哪天，隨時可以恢復）。回傳暫停到的時間。"""
        until = (now or time.time()) + (days or self.PAUSE_DAYS) * 86400
        self.store.section("pause")[app_id] = until
        self.store.save()
        return until

    def unpause(self, app_id):
        self.store.section("pause").pop(app_id, None)
        self.store.save()

    def paused_until(self, app_id, now=None):
        until = self.store.section("pause").get(app_id)
        if until and float(until) > (now or time.time()):
            return float(until)
        return None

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

    # ---- 更新前的檢查 ----
    def preflight(self, app, folder=None):
        """{ok, problems[], running(True/False/None), need, free}"""
        folder = folder or self.folder(app)
        v = self.view(app)
        problems = []
        if v["website_only"]:
            problems.append("這個軟體在它自己的網站更新")
        if folder and installer.is_dev_folder(folder):
            problems.append("這是開發資料夾（有 .git），請用收更新.bat 或 GitHub Desktop")
        need = (v["download_size"] or 0) + (v["unpacked_size"] or 0) * 2
        free = installer.disk_free(folder or self.data_dir)
        free_data = installer.disk_free(self.data_dir)
        if free is not None and need and free < need:
            problems.append(f"磁碟空間不夠：需要約 {estimate.fmt_bytes(need)}，只剩 {estimate.fmt_bytes(free)}")
        elif free_data is not None and need and free_data < need:
            problems.append(f"C 槽（Yeep Hub 放暫存和備份的地方）空間不夠：需要約 {estimate.fmt_bytes(need)}")
        running = None
        if folder and os.path.isdir(folder) and app.get("role") != "hub":
            running = procs.is_running(folder, self.proc_runner)
        return {"ok": not problems, "problems": problems, "running": running, "need": need, "free": free}

    # ---- 下載＋驗證 ----
    def download(self, app, folder, progress=None, cancel=None):
        """下載最新發佈的版本到暫存檔並驗證。回傳 (zip 路徑, 版本, sha)。"""
        pub, _ = self.store.get_cache(app["id"], "published")
        if not pub:
            raise HubError("還沒有讀到最新版本的資料，先按「檢查更新」（要有網路）")
        dl = pub.get("download") or {}
        if dl.get("kind") != "zip" or not dl.get("url"):
            raise HubError(dl.get("why") or "這個軟體不能從這裡更新")
        tmpdir = os.path.join(self.data_dir, "downloads")
        os.makedirs(tmpdir, exist_ok=True)
        fd, zpath = tempfile.mkstemp(prefix=app["id"] + "-", suffix=".zip", dir=tmpdir)
        os.close(fd)
        try:
            nbytes, secs = self._download_retry(dl, zpath, progress, cancel)
            if nbytes > 200_000:          # 太小的檔案量不準，不記
                self.store.add_timing(app["id"], "download_bps", nbytes / secs)
            installer.verify(app, zpath, folder, expected_version=pub.get("version"))
        except Exception:
            _remove(zpath)
            raise
        return zpath, pub.get("version"), dl.get("sha")

    RETRY_WAIT_S = 10

    def _download_retry(self, dl, zpath, progress=None, cancel=None, sleep=None):
        """下載；中途斷線就等 10 秒再試一次（v0.16.0），能接著下載就接著下載、不行就從頭。
        取消、指紋或大小對不上、GitHub 回錯誤（404…）都不重試。回傳 (位元組, 秒)。"""
        sleep = sleep or time.sleep
        kw = dict(progress=progress, expected_sha256=dl.get("sha256"), expected_size=dl.get("size"), timeout=60,
                  cancel=cancel)
        try:
            return self.net.download(dl["url"], zpath, **kw)
        except NetError as e:
            if str(e) == "已取消" or getattr(e, "status", None) or not str(e).startswith("下載中斷"):
                raise
            first = e
        waited = 0.0
        while waited < self.RETRY_WAIT_S:                 # 等的時候也能取消
            if cancel and cancel():
                _remove(zpath)
                raise NetError("已取消")
            sleep(0.5)
            waited += 0.5
        self.retries = getattr(self, "retries", 0) + 1
        try:
            return self.net.download(dl["url"], zpath, resume=bool(getattr(first, "partial", False)), **kw)
        except NetError as e:
            if str(e).startswith("下載中斷"):
                _remove(zpath)
                raise NetError(f"下載中斷，等 10 秒再試一次還是斷（{e}）：網路穩定一點再按一次更新",
                               offline=getattr(e, "offline", False))
            raise

    # ---- 更新 ----
    def update(self, app_id, folder=None, progress=None, cancel=None):
        """下載、驗證、安裝。回傳 {version, files, rollback_bytes}。"""
        app = self.app(app_id)
        folder = folder or self.folder(app)
        if not folder:
            raise HubError("還沒有選安裝的資料夾")
        if installer.is_dev_folder(folder):
            raise HubError("這是開發資料夾（有 .git），不用 Yeep Hub 更新；請用收更新.bat 或 GitHub Desktop")
        zpath, version, sha = self.download(app, folder, progress=lambda d, t: progress and progress("download", d, t),
                                            cancel=cancel)
        try:
            res = self.inst.apply(app, zpath, folder, version, sha,
                                  progress=lambda d, t: progress and progress("install", d, t))
        finally:
            _remove(zpath)
        self._after_install(app, folder, version, sha, res)
        return dict(res, version=version)

    def _after_install(self, app, folder, version, sha, res):
        self.store.add_timing(app["id"], "install_s", res["seconds"])
        self.store.section("installed")[app["id"]] = {"version": version, "sha": sha, "at": time.time(),
                                                      "folder": os.path.abspath(folder)}
        self.store.section("dirs").setdefault(app["id"], os.path.abspath(folder))
        self.store.section("staged").pop(app["id"], None)
        self.store.section("skip").pop(app["id"], None)
        self.log_event("update", app["id"], f"更新到 v{version}（{res.get('files', '?')} 個檔案）", save=False)
        self.store.save()

    def stage(self, app_id, progress=None, cancel=None):
        """「下次開啟時更新」：現在先下載＋驗證，存起來；下次從 Yeep Hub 打開它時先裝再開。"""
        app = self.app(app_id)
        folder = self.folder(app)
        old = self.store.section("staged").get(app_id)
        if old:
            _remove(old.get("zip"))
        zpath, version, sha = self.download(app, folder, progress=lambda d, t: progress and progress("download", d, t),
                                            cancel=cancel)
        self.store.section("staged")[app_id] = {"zip": zpath, "version": version, "sha": sha, "at": time.time()}
        self.store.save()
        return version

    # ---- 關掉時自動更新（v0.12.0）：軟體開著時先下載好，Yeep Hub 看到它關了就在背景裝 ----
    def set_install_on_close(self, app_id, version):
        self.store.section("install_on_close")[app_id] = {"version": str(version or ""), "at": time.time()}
        self.store.save()

    def clear_install_on_close(self, app_id):
        if self.store.section("install_on_close").pop(app_id, None) is not None:
            self.store.save()

    def install_on_close(self):
        """[軟體 id]：等它關掉就裝（下載好的還在才算）。"""
        staged = self.store.section("staged")
        return [aid for aid in list(self.store.section("install_on_close")) if staged.get(aid)]

    def install_when_closed(self, app_id, progress=None):
        """看一下軟體關了沒：關了就裝下載好的那一版 → 版本；還開著 → None；看不出來 → None。"""
        app = self.app(app_id)
        running = procs.is_running(self.folder(app), self.proc_runner)
        if running is not False:
            return None
        ver = self.apply_staged(app_id, progress=progress)
        self.clear_install_on_close(app_id)
        if ver:
            self.log_event("update", app_id, f"關掉後自動更新到 v{ver}")
        return ver

    # ---- 在背景自動檢查更新：只說一次（v0.12.0）----
    def news_to_tell(self):
        """這次檢查後新出現的：[(種類 update/receive, 軟體 id, 版本)]，每一個只說一次（記在 notified）。"""
        seen = self.store.section("notified")
        out = []
        for app in self.apps():
            v = self.view(app)
            pub = v.get("published") or {}
            if v.get("update") and not v.get("hidden") and not v.get("dev_folder"):
                out.append(("update", app["id"], str(pub.get("version"))))
            pend = v.get("pending") or {}
            if v.get("can_receive") and pend.get("ci_state") == "success":
                out.append(("receive", app["id"], str(pend.get("version"))))
        new = []
        for kind, aid, ver in out:
            key = f"{kind}:{aid}"
            if seen.get(key) != ver:
                seen[key] = ver
                new.append((kind, aid, ver))
        if new:
            self.store.save()
        return new

    def apply_staged(self, app_id, progress=None):
        """有排好的更新就裝（打開軟體前呼叫）。回傳裝好的版本或 None。"""
        st = self.store.section("staged").get(app_id)
        if not st:
            return None
        app = self.app(app_id)
        folder = self.folder(app)
        if not st.get("zip") or not os.path.isfile(st["zip"]):
            self.store.section("staged").pop(app_id, None)
            self.store.save()
            return None
        try:
            installer.verify(app, st["zip"], folder, expected_version=st.get("version"))
            res = self.inst.apply(app, st["zip"], folder, st.get("version"), st.get("sha"), progress=progress)
        finally:
            _remove(st["zip"])
            self.store.section("staged").pop(app_id, None)
            self.store.save()
        self._after_install(app, folder, st.get("version"), st.get("sha"), res)
        return st.get("version")

    # ---- 還原 ----
    def rollback(self, app_id, steps=1):
        """還原 steps 版（1 = 上一版；v0.16.0 起最多留 3 版）。"""
        app = self.app(app_id)
        folder = self.folder(app)
        version = self.inst.rollback(app, folder, steps=steps)
        rec = self.store.section("installed").get(app_id)
        if rec:
            rec["version"] = version
        what = "上一版" if steps <= 1 else f"{steps} 版前"
        self.log_event("rollback", app_id, f"還原到{what}{(' v' + version) if version else ''}", save=False)
        self.store.save()
        return version

    def set_rollback_keep(self, n):
        """留幾版備份（1～3）。改小了馬上丟掉多的。回傳空出多少位元組。"""
        n = max(installer.KEEP_MIN, min(installer.KEEP_MAX, int(n)))
        self.ui_set("rollback_keep", n)
        return sum(self.inst.trim(a["id"], n) for a in self.apps(include_hub=True))

    def backup_summary(self):
        """每個軟體留著的備份：[(名字, 幾版, 位元組, [版本…])]，佔最多的在前（整理空間、設定視窗看）。"""
        out = []
        for app in self.apps(include_hub=True):
            b = self.inst.backups(app["id"])
            if b:
                out.append((app["name"], len(b), sum(x["bytes"] for x in b), [x.get("version") for x in b]))
        return sorted(out, key=lambda r: -r[2])

    # ---- 打開 ----
    def open(self, app_id, opener=None, popen=None):
        """在背景打開（不跳黑色視窗）。回傳 {used, proc, log}；proc 給畫面看它是不是一開就失敗。"""
        app = self.app(app_id)
        folder = self.folder(app)
        if not folder:
            raise HubError("還沒有安裝，或還沒選它在哪個資料夾")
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
        folder = self.folder(app)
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

    def ui_get(self, key, default=None):
        return self.store.section("ui").get(key, default)

    def ui_set(self, key, value):
        self.store.section("ui")[key] = value
        self.store.save()

    # ---- 收更新（擁有者） ----
    def receive_marks_changed(self):
        """哪幾個軟體的收更新紀錄（.git/yeep-receive.json）自上次問之後變了 → [id]。第一次問只記下來、不算變。只看檔案的 mtime。"""
        now = {}
        for aid, info in self.owners.items() if self.marks else []:
            if info:
                try:
                    now[aid] = os.path.getmtime(RM.path(info["clone"]))
                except OSError:
                    now[aid] = None
        before, self._mark_mtimes = self._mark_mtimes, now
        if before is None:
            return []
        return [aid for aid, m in now.items() if before.get(aid) != m]

    def receiving_now(self):
        """另一邊（資料夾雙擊的收更新、別的視窗）正在收的軟體 → [id]。"""
        if not self.marks:
            return []
        return [aid for aid, info in self.owners.items() if info and RM.busy(info["clone"])]

    NEWS_MAX_AGE = 24 * 3600
    MARK_SLACK_S = 5

    def mark_done_since(self, app_id, since):
        """這次從 Yeep Hub 開的收更新，收更新程式寫了「收完」沒有（v0.23.0）：紀錄是這次開了之後才開始的、而且是 done。
        收更新程式比較晚才寫開始時間（先下載、檢查），所以只要 started 不早於開視窗前 5 秒就算這一次的。"""
        info = self.owners.get(app_id)
        if not info or not self.marks:
            return False
        mark = RM.read(info["clone"]) or {}
        try:
            started = float(mark.get("started") or 0)
        except (TypeError, ValueError):
            return False
        return mark.get("state") == "done" and started >= since - self.MARK_SLACK_S

    def _started_after(self, mark, since):
        try:
            return float(mark.get("started") or 0) >= since - self.MARK_SLACK_S
        except (TypeError, ValueError):
            return False

    def pending_stack(self, app_id, pending):
        """這個軟體從上次發佈到現在，pending 上出現過哪幾版（v0.29.0）：Claude 疊了好幾版時卡片寫「一次收 N 版」。
        只記在這台電腦；沒有待收的就清掉。"""
        sec = self.store.section("pending_stack")        # （"pending_seen" 是 v0.10.0「等了幾天」用的，不要混）
        ver = str((pending or {}).get("version") or "")
        if not ver or (pending or {}).get("same_as_main"):
            sec.pop(app_id, None)
            return []
        lst = [str(x) for x in sec.get(app_id) or []]
        if ver not in lst:
            lst = (lst + [ver])[-8:]
            sec[app_id] = lst
        return lst

    def pending_summary(self):
        """每個有開發資料夾的軟體：待收哪一版、雲端狀態、能不能收、不能收的原因（v0.29.0；AI 的 get_pending_summary、只讀存著的資料）。"""
        rows = []
        for app in self.apps():
            v = self.view(app)
            if not v.get("owner"):
                continue
            pend = v.get("pending") or {}
            if not pend or pend.get("same_as_main"):
                rows.append({"app": app["name"], "id": app["id"], "pending": None})
                continue
            fail = self.receive_fail(app["id"], pend)
            rows.append({"app": app["name"], "id": app["id"], "pending": pend.get("version"),
                         "stack": v.get("pending_stack") or [], "ci": pend.get("ci_state"), "ci_text": pend.get("ci_text", ""),
                         "can_receive": bool(v.get("can_receive")),
                         "why_not": "" if v.get("can_receive") else (v.get("receive_busy") or v.get("receive_note", "")),
                         "last_failed": RL.describe(fail["why"]) if fail else ""})
        return rows

    def _ours(self, app_id, mark):
        """這筆收更新紀錄是不是 Yeep Hub 現在正在跑的那一次（有的收更新程式記成「資料夾」，v0.23.0）。"""
        since = self.receiving.get(app_id)
        if since is None or not mark:
            return False
        try:
            return float(mark.get("started") or 0) >= since - self.MARK_SLACK_S
        except (TypeError, ValueError):
            return False

    def receive_news(self, now=None):
        """資料夾那邊（直接雙擊收更新 bat）剛收完的 → [(軟體 id, 一句話)]，每一次只說一次（記在 state.json 的 receive_seen）。
        Yeep Hub 打開、視窗回到前面時問；說了就記進動態，卡片重新檢查那個軟體。"""
        now = time.time() if now is None else now
        seen = self.store.section("receive_seen")
        out, changed = [], False
        for aid, info in self.owners.items() if self.marks else []:
            if not info:
                continue
            mark = RM.read(info["clone"])
            fin = (mark or {}).get("finished")
            if not mark or mark.get("state") != "done" or not fin:
                continue
            try:
                fin = float(fin)
            except (TypeError, ValueError):
                continue
            if fin <= float(seen.get(aid) or 0):
                continue
            if self._ours(aid, mark):          # Yeep Hub 正在收的這一次：收完由 receive() 記，不要說成「資料夾那邊收了」
                continue
            seen[aid] = fin
            changed = True
            if mark.get("by") == "yeephub" or now - fin > self.NEWS_MAX_AGE:
                continue                       # Yeep Hub 自己收的、或太久以前的：不用再說
            app = self.app(aid) or {"name": aid}
            text = f"{app['name']}：{RM.describe(mark, now=now)}"
            if mark.get("result") != "published" and mark.get("tail"):        # 沒發佈：順便說原因（v0.11.0）
                why = RL.diagnose(mark["tail"], False)
                if why and why["key"] not in ("unknown", "no_tail"):
                    text += f"：{why['title']}"
            self.log_event("receive", aid, text, save=False)
            out.append((aid, text))
            if mark.get("result") == "published":
                self.tell_updated(aid, mark.get("version"))
                self.note_published(aid, mark.get("version"), now=fin)
        if changed:
            self.store.save()
        return out

    def receive_in_background(self, app_id, platform=None, confirmed=True):
        """這個軟體的收更新可以在背景跑嗎（v0.12.0）→ (可以嗎, 為什麼不行)。
        只有 Windows；收更新會問你問題的（apps.json owner.receive_asks，例如 Tallomi 問要不要套用、launcher 問要不要發佈）
        一定開視窗，不然沒辦法回答；你在「⋯」關掉「收更新在背景跑」也開視窗。"""
        if not (platform or sys.platform).startswith("win"):
            return False, "只有 Windows 能在背景收"
        if not self.ui_get("receive_bg", True):
            return False, "你設定收更新開視窗"
        try:
            own = self.app(app_id).get("owner") or {}
        except KeyError:
            own = {}
        if own.get("receive_asks"):
            # v0.13.0：收更新程式認得「Yeep Hub 已經問過了」（YEEP_RECEIVE_CONFIRMED）就不會再問 → 可以在背景收；AI 叫的照舊開視窗問你
            info = self.owners.get(app_id) or {}
            if not (confirmed and owner.honors_confirm(info.get("clone"), own.get("confirm_marker"))):
                if own.get("confirm_marker") and not confirmed:
                    return False, "這次是 AI 叫的收更新，要你在視窗裡自己確認，所以開視窗"
                return False, "這個軟體的收更新會問你問題（要你按 Y／Enter），所以開視窗"
        pend, _ = self.store.get_cache(app_id, "pending")
        if (pend or {}).get("ci_state") == "no_cloud":
            return False, "這一版沒跑雲端測試，收更新要你按 Y，所以開視窗"
        return True, ""

    def receive(self, app_id, popen=None, auto_close=False, background=False, on_line=None, confirmed=False):
        """執行收更新 bat，結束後重新看 pending。回傳 (成功了嗎, 秒)。auto_close：一次收好幾個時視窗跑完自己關。"""
        info = self.owners.get(app_id)
        if not info:
            raise HubError("這台電腦沒有這個軟體的開發資料夾")
        busy = RM.busy(info["clone"]) if self.marks else None
        if busy:
            raise HubError(str(RM.Busy(busy)))
        before, _ = self.store.get_cache(app_id, "pending")
        # 收更新視窗最後幾行（v0.10.0）：先刪掉上一次的，跑完再讀（沒發佈時看得到原因）
        RL.clear(app_id)
        log = RL.tail_path(app_id)
        try:
            os.makedirs(os.path.dirname(log), exist_ok=True)
        except OSError:
            log = None
        launched = time.time()
        self.receiving[app_id] = launched
        self.window_left.discard(app_id)
        finished = (lambda: self.mark_done_since(app_id, launched)) if self.marks and not background else None
        try:
            code, secs = owner.run_receive(info, popen=popen, auto_close=auto_close, mark=self.marks, log=log,
                                           background=background, on_line=on_line, confirmed=confirmed,
                                           finished=finished)
        finally:
            self.receiving.pop(app_id, None)
        if code is None:                       # 收完了、視窗還停在「按任意鍵」（v0.23.0）
            self.window_left.add(app_id)
        mark = RM.read(info["clone"]) if self.marks else None
        if mark and mark.get("finished"):    # 這次是 Yeep Hub 自己收的：之後不再當成「資料夾那邊剛收了」提醒
            self.store.section("receive_seen")[app_id] = mark["finished"]
        self.refresh(auto=False, only={app_id})
        after, _ = self.store.get_cache(app_id, "pending")
        done = bool(before) and (not after or bool(after.get("same_as_main")))
        # 花多久：收更新程式自己記的「收完」時間（v0.29.0），不算視窗停在「按任意鍵」等你的那一段
        if mark and mark.get("finished") and self._started_after(mark, launched):
            secs = max(1.0, min(secs, float(mark["finished"]) - launched))
        if done:
            self.store.add_timing(app_id, "receive_s", secs)
        tail = RL.read_tail(app_id)
        why = RL.local_only(RL.diagnose(tail, done), (before or {}).get("ci_state"))
        items = self.store.section("receive_log").setdefault("items", [])
        items.append({"app": app_id, "version": (before or {}).get("version"), "at": time.time(), "done": done,
                      "secs": round(secs, 1), "still_pending": bool(after and not after.get("same_as_main")),
                      "why": why, "tail": tail})
        del items[:-20]
        self.log_event("receive", app_id, f"收更新 v{(before or {}).get('version')}："
                       + ("已發佈" if done else "沒有發佈" + (f"（{why['title']}）" if why else "")), save=False)
        self.store.save()
        if done:                               # 開著的那個軟體下次回到前面時會說「關掉再打開就是新版」（v0.17.0）
            self.tell_updated(app_id, (before or {}).get("version"))
            self.note_published(app_id, (before or {}).get("version"))   # 網站幾分鐘後才跟上（v0.20.0）
            self.store.save()
        return done, secs


def _fmt_at(ts):
    try:
        return time.strftime("%m/%d %H:%M", time.localtime(float(ts)))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def _remove(path):
    if not path:
        return
    try:
        os.remove(path)
    except OSError:
        fsutil.rmtree(path) if os.path.isdir(path) else None


def _find_python():
    """這台電腦有沒有 Python 或 Anaconda（PATH、py 啟動器、常見的 Anaconda／Miniconda 位置）。"""
    import shutil
    if shutil.which("python") or shutil.which("py") or shutil.which("conda"):
        return True
    home = os.path.expanduser("~")
    roots = [home, os.environ.get("ProgramData", ""), os.environ.get("LOCALAPPDATA", "")]
    for r in roots:
        for n in ("anaconda3", "miniconda3", "Anaconda3", "Miniconda3", os.path.join("Programs", "Python")):
            if r and os.path.isdir(os.path.join(r, n)):
                return True
    return False
