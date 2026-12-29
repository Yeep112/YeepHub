"""收更新（擁有者的電腦）：待收的版本、紀錄、兩邊互相提醒、排隊、沒收成的原因、剛發佈。

v0.40.0 從 hub.py 的 Hub 拆出來（mixin）。只 import hub_util 和其他模組，不能 import hub，也不能 import 另外兩個 hub_*。"""
from __future__ import annotations

import os
import re
import sys
import time
from . import config, estimate, fsutil, installer, localapps, owner, plugins, procs, receivecheck, scrub, sources, status
from .yeep_core import receivemark as RM
from . import receivelog as RL
from .net import NetError, summarize_runs
from .hub_util import *  # noqa: F401,F403

__all__ = ["ReceiveOps"]


class ReceiveOps:
    """收更新（擁有者的電腦）：待收的版本、紀錄、兩邊互相提醒、排隊、沒收成的原因、剛發佈。
    Hub 會繼承這個類別；這裡的方法照舊用 self.store、self.net、self.apps()…（v0.40.0 從 hub.py 搬出來，內容沒改）。"""

    def receive_stats(self, per_app=10):
        """[{app, name, n, ok, fails:[(分類, 次數)], avg_secs, last_at}]，沒過的多的排前面。
        從動態（收更新那幾筆，留最近 400 筆動態）算；花多久用收更新紀錄（最近 20 次）。只讀這台電腦的資料。"""
        title_code = {r[2]: r[0] for r in RL.REASONS + (RL.PC_BUSY,)}
        group = dict(self.RECEIVE_GROUPS)
        rows = {}
        for e in reversed(self.events(kinds=("receive",))):      # 舊的在前
            aid = e.get("app")
            if not aid:
                continue
            txt = str(e.get("text", ""))
            ok = was_sent(txt)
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

    def note_published(self, app_id, version, now=None):
        """收更新發佈了 version：記下來，之後幾分鐘內網站還是舊的就不說「比網站新・還沒發佈」，並且排再查一次。"""
        if not version:
            return
        self.store.section("just_published")[app_id] = {"version": str(version), "t": time.time() if now is None else now,
                                                        "checks": 0}
        self.want_own_copy(app_id, version)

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
        keep = self.RELEASE_WATCH_S if app_id in self.store.section("unreleased") else self.JUST_PUBLISHED_S
        if (latest and not sources.newer(rec.get("version"), latest)) or now - float(rec.get("t") or 0) > keep:
            recs.pop(app_id, None)               # 網站跟上了，或等太久（那就是真的沒發佈成功：照舊說「還沒發佈」）
            return None
        return rec

    def just_published(self, app_id, installed, latest, now=None):
        """這台電腦的版本比網站新，是不是因為剛發佈、網站還沒跟上 → 那一版的版本號；不是 → None。"""
        rec = self._published_rec(app_id, now)
        if not rec or not installed or sources.newer(installed, rec["version"]):
            return None
        return rec["version"]

    def _recheck_plan(self, app_id):
        """發佈後第幾秒再查。安裝檔還沒出現的多查三次（v0.92.0）：「新版一發佈就通知」關掉的人，以前 10 分鐘後要等到下一次自動檢查（4 小時）。"""
        return self.PUBLISH_RECHECK_S + (self.RELEASE_RECHECK_S if app_id in self.store.section("unreleased") else ())

    def publish_recheck_due(self, now=None):
        """下一次要再查網站還有幾秒（沒有在等的 → None）。"""
        now = time.time() if now is None else now
        best = None
        for aid in list(self.store.section("just_published")):
            rec = self._published_rec(aid, now)
            plan = self._recheck_plan(aid)
            if not rec or rec.get("checks", 0) >= len(plan):
                continue
            due = float(rec["t"]) + plan[rec.get("checks", 0)] - now
            best = due if best is None else min(best, due)
        return None if best is None else max(1.0, best)

    def publish_recheck_ids(self, now=None):
        """現在該再查網站的軟體（查了就記一次，最多 len(_recheck_plan) 次）。"""
        now = time.time() if now is None else now
        out = set()
        for aid in list(self.store.section("just_published")):
            rec = self._published_rec(aid, now)
            n = (rec or {}).get("checks", 0)
            plan = self._recheck_plan(aid)
            if rec and n < len(plan) and now >= float(rec["t"]) + plan[n]:
                rec["checks"] = n + 1
                out.add(aid)
        if out:
            self.store.save()
        return out

    # ---- 推上去了，GitHub 卻沒做出安裝檔（v0.91.0） ----
    # 兩個 launcher 收完只是推標籤，安裝檔（Release）由 GitHub 做。2026-12-28 Notebook Launcher v1.3.4 那一步停住六小時被取消，
    # 網站一直是 v1.3.3，這裡卻寫「已發佈」，隔了一天都沒有人知道。
    RELEASE_LATE_S = 30 * 60               # 做安裝檔平常 5～7 分鐘
    RELEASE_STUCK_S = 60 * 60
    RELEASE_RECHECK_S = (1200, 2400, 4200)         # 收完 20、40、70 分鐘再查
    RELEASE_WATCH_S = 80 * 60
    OWN_COPY_S = 24 * 3600

    def note_release(self, app, now=None):
        """檢查完一個軟體之後叫：main 已經是新的一版、Release 還是舊的 → 記下來，問 GitHub 做到哪裡。跟上了就刪掉。"""
        aid, sec = app["id"], self.store.section("unreleased")
        pub, pend = self.store.get_cache(aid, "published")[0] or {}, self.store.get_cache(aid, "pending")[0] or {}
        if app["published"].get("kind") != "github_release" or not pend.get("same_as_main") or not pub.get("version") \
                or not sources.newer(pend.get("version"), pub["version"]):
            sec.pop(aid, None)
            return None
        now = time.time() if now is None else now
        rec = sec.get(aid)
        if not isinstance(rec, dict) or rec.get("version") != pend["version"]:
            rec = sec[aid] = {"version": pend["version"], "t": now}
        rec["seen"] = now
        try:
            rec["state"] = summarize_runs(self.net.check_runs(app["repo"], pend["sha"], fresh=True))[0]
        except NetError:
            pass                               # 這次問不到：照上次的
        return rec

    def unreleased(self, app_id):
        """要告訴使用者的 → {version, latest, text, state}；沒事、還在正常的時間裡 → None。只看存著的，不連網。"""
        rec = self.store.section("unreleased").get(app_id)
        latest = (self.store.get_cache(app_id, "published")[0] or {}).get("version")
        if not isinstance(rec, dict) or not sources.newer(rec.get("version"), latest):
            return None
        waited, state = float(rec.get("seen") or 0) - float(rec.get("t") or 0), rec.get("state")
        if state == "failure":
            why = "GitHub 做安裝檔的時候沒有完成"
        elif state == "running" and waited >= self.RELEASE_STUCK_S:
            why = "GitHub 做安裝檔做了一個多小時，可能停住了"
        elif state != "running" and waited >= self.RELEASE_LATE_S:
            why = "GitHub 沒有做出安裝檔"
        else:
            return None
        return {"version": rec["version"], "latest": latest, "state": state, "why": why,
                "text": f"v{rec['version']} 還沒有真的發佈：{why}，別人拿到的還是 v{latest}"}

    def unreleased_to_tell(self):
        """要跳通知的：[(軟體 id, 名字, 一句話)]。同一版、同一個原因只說一次（記在那一筆裡，跟上了整筆就刪掉）。"""
        out = []
        for aid, rec in list(self.store.section("unreleased").items()):
            late = self.unreleased(aid) if self.owners.get(aid) else None
            if late and rec.get("told") != late["why"]:
                rec["told"] = late["why"]
                out.append((aid, self._name(aid), late["text"]))
        if out:
            self.store.save()
        return out

    # ---- 收完，這台電腦裝的那一份也接著更新（v0.92.0，使用者 2026-12-29 選的）----
    # 兩個 launcher 收更新用的資料夾只有原始碼，平常打開的是另外裝的那一份：以前收完還要再按一次「更新」，
    # Notebook Launcher 收了兩版，打開的一直是舊的。走和「發佈後自動更新」同一條路（檢查、留上一版、開著的等關掉才裝）。
    def want_own_copy(self, app_id, version):
        """收更新發佈了 version：打開的是另外裝的那一份，就記下來要更新它。那個軟體設了「不要自動更新」的不管。"""
        app, own = self.app(app_id), (self.owners.get(app_id) or {}).get("clone")
        folder = self.folder(app) if app else None
        if not version or not own or not folder or app.get("role") == "hub" or self.auto_update_mode(app_id) == "off" \
                or installer.is_dev_folder(folder) or os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(own)):
            return False
        self.store.section("own_copy")[app_id] = {"version": str(version), "t": time.time()}
        return True

    def own_copies(self, now=None):
        """現在可以更新的軟體 id：網站上已經是收的那一版（或更新）了。安裝檔還沒出來的留著等；一天還沒等到就算了，照舊自己按「更新」。"""
        now, sec, out = time.time() if now is None else now, self.store.section("own_copy"), []
        for aid, rec in list(sec.items()):
            latest = (self.store.get_cache(aid, "published")[0] or {}).get("version")
            if not isinstance(rec, dict) or now - float(rec.get("t") or 0) > self.OWN_COPY_S or not self.owners.get(aid) \
                    or self.auto_update_mode(aid) == "off":
                sec.pop(aid, None)
            elif latest and not sources.newer(rec.get("version"), latest):
                out.append(aid)
        return out

    def own_copy_done(self, app_id):
        self.store.section("own_copy").pop(app_id, None)
        self.store.save()

    def tell_updated(self, app_id, version):
        """收更新發佈了新版：跟那個軟體說一聲（它開著的話，下次回到前面時說「關掉再打開就是新版」）。同一版只說一次。"""
        if not version or app_id == "yeephub":
            return None
        told = self.store.section("ui").setdefault("updated_told", {})
        if told.get(app_id) == version:
            return None
        told[app_id] = version
        return self.send_msg(app_id, "updated", {"version": version}, f"新版 v{version} 已發佈")

    def receive_check(self, online=None):
        """收更新前檢查（v0.9.1）：每個有收更新的軟體 → [{id, name, state, text}]，state 是 ready／wait／none／bad／offline／unknown（GitHub 沒回答）。
        GitHub 的部分和 tools/check_receive.py 同一套（receivecheck.check），再加這台電腦的部分（卡片上有沒有收更新、
        另一邊是不是正在收）。沒有網路就只看這台電腦。只讀，不改任何東西；會連網，要在背景執行緒呼叫。"""
        net_ok = self.online() if online is None else online
        rows = []
        for app in receivecheck.apps_with_pending(self.apps(include_hub=True)):
            reason = receivecheck.local_reason(app, self.exists, marks=self.marks)
            if net_ok:
                state, text = receivecheck.combine(receivecheck.check(app, self.net), reason)
                state, text = self._receive_check_failed(app, state, text)
            elif reason:
                state, text = "bad", f"這台電腦：{reason}（沒有網路，GitHub 的部分沒查）"
            else:
                state, text = "offline", "這台電腦的收更新按鈕沒問題；沒有網路，GitHub 的部分沒查"
            if state == "none" and reason and "沒有開發資料夾" in reason:
                text += f"（{reason}）"
            rows.append({"id": app["id"], "name": app["name"], "state": state, "text": text})
        return rows

    def _receive_check_failed(self, app, state, text):
        """GitHub 說可以收，但同一版剛在這台電腦沒收成、再收也一樣（FAIL_BLOCKS）→ 和卡片一樣說不能收（v0.44.0）。"""
        m = re.match(r"v([^：\s]+)：", text)
        if state != "ready" or not m:
            return state, text
        fail = self.receive_fail(app["id"], {"version": m.group(1), "ci_state": "success"})      # ready＝雲端過了
        if not fail or (fail.get("why") or {}).get("key") not in self.FAIL_BLOCKS:
            return state, text
        return "bad", f"{text}\n但是這台電腦：這一版上次沒收成（{RL.describe(fail['why'])}）"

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
            late = self.unreleased(aid) if info else None
            if late:
                out.append({"app": aid, "name": app["name"], "level": "warn", "fix": "card", "text": late["text"]})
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

    def receive_log(self):
        """最近的收更新紀錄（新的在後面）：[{app, version, at, done, secs}]。"""
        return list(self.store.section("receive_log").get("items", []))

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
        why：receivelog.diagnose 的結果（舊紀錄沒有 → 重新從存下來的最後幾行判斷）。
        那次是雲端測試沒過／沒跑完、現在雲端已經過了 → None（v0.59.0）：Claude 修好後用同一個版本號重推，舊的原因不算了。"""
        fail = self._receive_fail(app_id, pending)
        key = ((fail or {}).get("why") or {}).get("key")
        return None if key in RL.PASSING and (pending or {}).get("ci_state") == "success" else fail

    def _receive_fail(self, app_id, pending=None):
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
        if why and why.get("key") == "pc_busy":
            n = self._busy_times(app_id, it.get("version"))
            if n >= 2:                      # 一直都這樣：多半是電腦開太久，不要叫使用者一直重試（v0.55.0）
                why = dict(why, next=f"連續 {n} 次了：電腦重新開機後再收一次；還是這樣就按「看紀錄」→「複製給 Claude」")
        return {"at": it.get("at"), "when": _fmt_at(it.get("at")), "version": it.get("version"), "why": why,
                "tail_lines": len(tail)}

    def _busy_times(self, app_id, version):
        """這一版最近連續幾次都是電腦太忙才沒收成（v0.55.0）。"""
        n = 0
        for it in reversed(self.receive_log()):
            if not isinstance(it, dict) or it.get("app") != app_id:
                continue
            if it.get("done") or str(it.get("version")) != str(version) or (it.get("why") or {}).get("key") != "pc_busy":
                break
            n += 1
        return n

    def ask_text(self, app_id):
        """收不了的時候貼給那個軟體的對話的一段（v0.31.0）：軟體、版本、為什麼收不了、有紀錄就附最後 40 行。收得了 → ""。"""
        app = self.app(app_id)
        v = self.view(app)
        pend = v.get("pending") or {}
        late = v.get("unreleased")
        if late:
            return (f"{app['name']} {late['text']}。\n進度：https://github.com/{app['repo']}/actions\n\n"
                    "請看 Release 那一次停在哪裡、為什麼，修好之後推新的 pending（版本號往上加）；不要替我發佈。")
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
        return scrub.text(text) + "\n\n請修好之後推新的 pending（版本號往上加），並用 Yeep Hub 的 tools/check_receive.py 確認收得了。"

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

    def pending_stack(self, app_id, pending, latest=None):
        """這個軟體從上次發佈到現在，pending 上出現過哪幾版（v0.29.0）：Claude 疊了好幾版時卡片寫「一次收 N 版」。
        只記在這台電腦；沒有待收的就清掉；已經發佈的（latest 以前的）不算（v0.67.0：剛發佈 v0.65.0 還寫「從 v0.59.0 疊了 8 版」）。"""
        sec = self.store.section("pending_stack")        # （"pending_seen" 是 v0.10.0「等了幾天」用的，不要混）
        ver = str((pending or {}).get("version") or "")
        if not ver or (pending or {}).get("same_as_main"):
            sec.pop(app_id, None)
            return []
        old = [str(x) for x in sec.get(app_id) or []]
        lst = [x for x in old if x == ver or sources.newer(x, latest)]
        if ver not in lst:
            lst = (lst + [ver])[-8:]
        if lst != old:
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
            miss = v.get("pending_miss")
            if not pend or pend.get("same_as_main"):
                rows.append({"app": app["name"], "id": app["id"], "pending": None, "miss": bool(miss),
                             "unreleased": (v.get("unreleased") or {}).get("text", "")})
                continue
            fail = v.get("receive_fail")
            rows.append({"app": app["name"], "id": app["id"], "pending": pend.get("version"),
                         "stack": v.get("pending_stack") or [], "ci": pend.get("ci_state"), "ci_text": pend.get("ci_text", ""),
                         "can_receive": bool(v.get("can_receive")), "at": v.get("pending_at"), "miss": bool(miss),
                         "why_not": "" if v.get("can_receive") else (v.get("receive_busy") or v.get("receive_note", "")),
                         "quiet": bool(v.get("rules_only")), "last_failed": RL.describe(fail["why"]) if fail else ""})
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
                self.note_jump(aid, (self.store.get_cache(aid, "published")[0] or {}).get("version"), mark.get("version"))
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
        was = (self.store.get_cache(app_id, "published")[0] or {}).get("version")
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
        pushed = done and app_id in self.store.section("unreleased")       # 推上去了，安裝檔還沒好（v0.91.0）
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
                      "why": why, "tail": tail, **({"pushed": True} if pushed else {})})
        del items[:-20]
        self.log_event("receive", app_id, f"收更新 v{(before or {}).get('version')}："
                       + (PUSHED if pushed else "已發佈" if done else "沒有發佈" + (f"（{why['title']}）" if why else "")), save=False)
        self.store.save()
        if done:                               # 開著的那個軟體下次回到前面時會說「關掉再打開就是新版」（v0.17.0）
            self.tell_updated(app_id, (before or {}).get("version"))
            self.note_published(app_id, (before or {}).get("version"))   # 網站幾分鐘後才跟上（v0.20.0）
            self.note_jump(app_id, was, (before or {}).get("version"))   # 一次收了哪幾版（v0.77.0）
            self.store.save()
        return done, secs
