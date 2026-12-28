"""只看這台電腦的東西：這週小結、多久沒用、動態、體檢、錯誤紀錄、打開速度、匯出報告。

v0.40.0 從 hub.py 的 Hub 拆出來（mixin）。只 import hub_util 和其他模組，不能 import hub，也不能 import 另外兩個 hub_*。"""
from __future__ import annotations

import json
import os
import re
import time
from . import stalls as ST
from . import bundled, config, estimate, fsutil, installer, localapps, owner, plugins, procs, receivecheck, scrub, sources, status
from .hub_util import *  # noqa: F401,F403

__all__ = ["HealthOps"]


class HealthOps:
    """只看這台電腦的東西：這週小結、多久沒用、動態、體檢、錯誤紀錄、打開速度、匯出報告。
    Hub 會繼承這個類別；這裡的方法照舊用 self.store、self.net、self.apps()…（v0.40.0 從 hub.py 搬出來，內容沒改）。"""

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
                out["published"] += was_sent(txt)
                m = re.search(r"v([0-9][0-9A-Za-z.\-]*)", txt)
                why = re.search(r"沒有發佈（(.+?)）", txt)
                out["receive_list"].append({"t": t, "app": aid, "version": m.group(1) if m else "",
                                            "published": was_sent(txt), "reason": why.group(1) if why else ""})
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
            # 一個軟體一項（v0.71.0）：一週收幾十版時，一版一項排起來有十幾行。後來收成了，前面沒收成的就不用再提
            by = {}
            for r in w["receive_list"]:
                by.setdefault(r["app"], []).append(r)
            parts = []
            for aid, rs in by.items():
                done, last = [r for r in rs if r["published"]], rs[-1]
                if done:
                    parts.append(f"{name(aid)} " + (f"{len(done)} 版，到 " if len(done) > 1 else "") + f"v{done[-1]['version']} ✓")
                if not last["published"]:
                    parts.append(f"{name(aid)} v{last['version']} ✗" + (f"（{last['reason']}）" if last["reason"] else ""))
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

    def week_days(self, now=None):
        """今天往回七天：[(星期幾, 打開幾次, 換好幾個新版)]，舊的在前（動態、首頁右邊的長條，v0.71.0）。"""
        now = now or time.time()
        days = [time.localtime(now - 86400 * i) for i in range(6, -1, -1)]
        got = {time.strftime("%Y-%m-%d", d): [0, 0] for d in days}
        for e in self.store.section("events").get("items", []):
            row = got.get(time.strftime("%Y-%m-%d", time.localtime(float(e.get("t") or 0))))
            if row is not None and e.get("kind") == "open":
                row[0] += 1
            elif row is not None and e.get("kind") in ("update", "receive") and not any(w in str(e.get("text")) for w in FAILED_WORDS):
                row[1] += 1
        return [("一二三四五六日"[d.tm_wday], *got[time.strftime("%Y-%m-%d", d)]) for d in days]

    def fresh(self, now=None, days=3, most=4):
        """最近幾天換好的新版，新的在前，一個軟體一項：[(id, 時間)]（首頁沒事的時候列出來，v0.72.0）。"""
        now, out = now or time.time(), []
        for e in self.events(kinds=("receive", "update")):
            aid = e.get("app")
            if not aid or aid in [a for a, _t in out] or now - float(e.get("t") or 0) > days * 86400:
                continue
            if not any(w in str(e.get("text")) for w in FAILED_WORDS):
                out.append((aid, float(e["t"])))
        return out[:most]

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
            if not self.launch_folder(app):
                out.append({"app": aid, "name": app["name"], "level": "bad", "fix": "folder",
                            "text": ("開發資料夾裡只有原始碼，沒有啟動檔：按卡片上的「安裝發佈版」"
                                     if v.get("dev_folder") else "找不到啟動檔，打不開")})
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
        if bundled.outdated():
            out.append({"app": None, "name": self.name, "level": "warn", "fix": "portable",
                        "text": "免安裝版帶著的 Python 和分析套件有新的一組。更新 Yeep Hub 不會換掉它：重新下載免安裝版，"
                                "解壓縮後把裡面的 python 資料夾整個換過來（先關掉 Yeep Hub；裝好的軟體和設定都不用動）"})
        out += self._compat_issues()
        return out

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

    def note_startup(self, secs, background=False):
        """記下這次打開花幾秒（畫好第一個畫面為止；最近 8 次）。開機那次另外記（那時電腦本來就忙）。"""
        self.store.add_timing("_hub", "startup_bg_s" if background else "startup_s", round(float(secs), 2))
        self.store.save()

    # ---- 畫面停頓（v0.61.0）：只存在這台電腦、體檢裡看；不放進 health()，所以 AI 連線、匯出的動態裡都沒有 ----
    STALL_MANY, STALL_LONG_MS = 10, 1000        # 這麼多次、或有一次這麼久，體檢那一行才變成「要注意」的顏色
    STALL_SAVE_S = 60

    def note_stall(self, kind, ms, now=None):
        from . import __version__
        ST.add(self.store.section("stalls"), __version__, str(kind), ms)
        now = now or time.time()
        if now - getattr(self, "_stall_saved", 0) >= self.STALL_SAVE_S:      # 不要每停一次就寫一次檔（寫檔自己也會停）
            self._stall_saved = now
            try:
                self.store.save()
            except OSError:
                pass

    def stall_stats(self):
        from . import __version__
        return ST.stats(self.store.data.get("stalls"), __version__)

    def stall_text(self):
        """貼給 Claude 的那一段（使用者自己按「複製」才有）。"""
        from . import __version__
        st = self.stall_stats()
        return ST.text_for_claude(self.name, __version__, st) if st else ""

    # ---- 讓 AI 連線讀「畫面停頓」（v0.63.0，使用者 2026-12-26 兩次確認）：預設關；只有使用者在畫面上能開，24 小時自己關 ----
    STALL_SHARE_S = 24 * 3600
    stall_read = None               # Claude 上次什麼時候讀的、讀了幾次（只在記憶體）

    def stall_share_until(self, now=None):
        """開著 → 到什麼時候（時間戳）；沒開、過期了、時間不合理（電腦的時鐘往回調）→ None。"""
        now = time.time() if now is None else now
        try:
            until = float(self.ui_get("stalls_ai_until", 0) or 0)
        except (TypeError, ValueError):
            return None
        return until if 0 < until - now <= self.STALL_SHARE_S else None

    def set_stall_share(self, on, now=None):
        """使用者按了開關。AI 的工具不能叫這個（tests/test_stalls.py）。"""
        now = time.time() if now is None else now
        self.ui_set("stalls_ai_until", now + self.STALL_SHARE_S if on else 0)
        if on:
            self.stall_read = None
        return self.stall_share_until(now)

    def stalls_for_ai(self, now=None):
        """AI 來問「畫面停頓」：開著才給；沒開 → None（連有沒有紀錄都不說）。給的就是按「複製」拿到的那一段。"""
        if self.stall_share_until(now) is None:
            return None
        n = (self.stall_read or (0, 0))[1]
        self.stall_read = (time.time() if now is None else now, n + 1)
        return self.stall_text() or "開著，但是這一版還沒有記到畫面停頓（超過 0.1 秒才記，而且 Yeep Hub 要在最前面）。"

    def clear_stalls(self):
        self.store.data.pop("stalls", None)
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
        elif self.owner_unproven:                   # v0.64.0：下載了整個 repo 的人；或擁有者自己的另一台電腦
            out.append({"name": "擁有者", "all": True, "text": "這台電腦有開發資料夾，但沒有發佈金鑰：照一般使用者的畫面顯示（開軟體、更新照常）"})
        if self.show_owner:
            out.append(self._move_row())
        st = self.startup_stats()
        if st:
            last, mid, n = st
            text = f"打開 Yeep Hub 花 {last:.1f} 秒" + (f"（之前 {n - 1} 次的中位數 {mid:.1f} 秒）" if mid is not None else "")
            out.append({"name": "打開速度", "text": text, "all": not self._startup_issue()})
        sl = self.stall_stats()
        if sl:
            top = "、".join(f"{ST.friendly(k)} {n} 次" for k, n, _ms in sorted(sl["rows"], key=lambda r: -r[1])[:3])
            out.append({"name": "畫面停頓", "all": sl["n"] < self.STALL_MANY and sl["worst"] < self.STALL_LONG_MS,
                        "text": f"這一版畫面停了 {sl['n']} 次超過 0.1 秒，最久 {sl['worst'] / 1000:.1f} 秒（{top}）\n"
                                "只記動作名稱和毫秒、只存在這台電腦。覺得卡的時候按「複製」貼給 Claude",
                        "copy": self.stall_text(), "clear": "stalls"})
        return out

    MOVE_CHECK_DAYS = 183

    def _move_row(self, now=None):
        """搬家檔做過沒、多久沒確認還打得開（v0.66.0）。只看記著的兩個日期，不讀搬家檔、不讀私鑰，不跳通知。
        放在 health_ok 不放 health：AI 的體檢工具只看 health()，這一行不給 AI。"""
        def day(key):
            try:
                return time.mktime(time.strptime(str(self.ui_get(key, "") or ""), "%Y-%m-%d"))
            except (ValueError, OverflowError):
                return None
        now = now or time.time()
        seen = [t for t in (day("move_made"), day("move_checked")) if t is not None and t <= now + 86400]
        row = {"name": "搬家檔", "all": False, "button": ("準備換電腦…", "open_move")}
        if not seen:
            return dict(row, text="還沒有搬家檔。電腦突然壞掉時，要有它才救得回擁有者的身分")
        last, late = max(seen), now - max(seen) > self.MOVE_CHECK_DAYS * 86400
        when = time.strftime("%Y-%m-%d", time.localtime(last))
        if late:
            return dict(row, button=("檢查一次…", "open_restore"),
                        text=f"搬家檔上次確認是 {when}，超過半年了。選那個檔、輸入救援密語，看還打不打得開（不會改到任何東西）")
        return dict(row, all=True, button=None, text=f"搬家檔：{when} 確認過 ✓（半年後再提醒你檢查）")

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
                             + (PUSHED if r.get("pushed") else "已發佈" if r.get("done") else f"沒有發佈（{why.get('title') or '原因不明'}）")
                             + (f"，下一步：{why['next']}" if not r.get("done") and why.get("next") else ""))
            lines.append("")
        evs = self.events()[:events]
        if evs:
            lines += ["== 動態（新的在前）"] + [f"- {when(e.get('t'))} {self._name(e.get('app')) if e.get('app') else ''}"
                                             f"{'：' if e.get('app') else ''}{e.get('text', '')}" for e in evs]
        return scrub.text("\n".join(lines).rstrip() + "\n")          # 要貼給 AI 的：路徑、使用者名稱遮掉（v0.59.0）

    # ---- 回報問題、提建議（v0.40.0） ----
    FEEDBACK_MAX = 1500              # 放進網址的字數上限（太長瀏覽器會拒絕）

    def feedback_text(self):
        """回報時附上的環境：Yeep Hub 版本、作業系統、Python、清單裡每個軟體裝的版本、體檢有幾項要注意。
        **不放**資料夾路徑、電腦名稱、帳號、動態、即時數據；自己加的軟體（yeep.json）只算數量、不寫名字。"""
        import platform
        from . import __version__
        lines = ["（請在這上面寫：你做了什麼、看到什麼、本來以為會怎樣）", "", "---",
                 f"{self.name} v{__version__}・{platform.system()} {platform.release()}・Python {platform.python_version()}"]
        mine = 0
        for app in self.apps(include_hub=False):
            if (app.get("published") or {}).get("kind") == "local":
                mine += 1
                continue
            try:
                ver = self.installed_version(app)
            except Exception:  # noqa: BLE001 — 讀不到就當沒裝
                ver = None
            lines.append(f"- {app.get('name')}：{('v' + str(ver)) if ver else '沒裝'}")
        if mine:
            lines.append(f"- 自己加的軟體：{mine} 個")
        try:
            issues = self.health()
        except Exception:  # noqa: BLE001
            issues = []
        lines.append("體檢：" + ("、".join(sorted({str(i.get("name")) for i in issues})) + " 有要注意的地方" if issues else "全部正常"))
        return "\n".join(lines)[:self.FEEDBACK_MAX]

    def feedback_url(self, text=None):
        """GitHub 的「新 issue」頁，內容先填好（使用者在瀏覽器裡看得到全部、自己按送出；Yeep Hub 不會自己送任何東西）。"""
        from urllib.parse import quote
        repo = str((self.cfg.get("hub") or {}).get("repo") or "")
        if not re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", repo):
            return ""
        body = self.feedback_text() if text is None else str(text)[:self.FEEDBACK_MAX]
        return f"https://github.com/{repo}/issues/new?body={quote(body)}"

