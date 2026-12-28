"""每個人的電腦上的更新：新版一發佈就通知、自動更新、暫停／略過、下載、安裝、關掉時更新、還原。

v0.40.0 從 hub.py 的 Hub 拆出來（mixin）。只 import hub_util 和其他模組，不能 import hub，也不能 import 另外兩個 hub_*。"""
from __future__ import annotations

import os
import re
import tempfile
import time
from . import config, estimate, fsutil, installer, localapps, owner, plugins, procs, receivecheck, sources, status
from .net import Net, NetError
from .hub_util import *  # noqa: F401,F403

__all__ = ["UpdateOps"]


class UpdateOps:
    """每個人的電腦上的更新：新版一發佈就通知、自動更新、暫停／略過、下載、安裝、關掉時更新、還原。
    Hub 會繼承這個類別；這裡的方法照舊用 self.store、self.net、self.apps()…（v0.40.0 從 hub.py 搬出來，內容沒改）。"""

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

    def auto_update_mode(self, app_id):
        """這個軟體自己的自動更新設定（v0.34.0）：follow（跟著「發佈後自動更新」）／on／off。"""
        per = self.ui_get("auto_update_apps", {})
        mode = per.get(app_id) if isinstance(per, dict) else None
        return mode if mode in ("on", "off") else "follow"

    def auto_update_for(self, app_id):
        try:
            if self.app(app_id).get("local"):       # 自己加的軟體（v0.42.0）不自動更新：一定是使用者自己按「更新」
                return False
        except KeyError:
            return False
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
            if aid in self.unread:
                waiting = True                                # GitHub 剛才沒給：下一輪再試（v0.90.2）
            if waiting:
                watch.setdefault(aid, now + self.QUICK_WATCH_S)
            else:
                watch.pop(aid, None)
        self.store.save()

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
        if app.get("local") and not dl.get("sha256"):
            # 自己加的軟體（v0.42.0）：GitHub 沒給這個檔的 SHA-256 就沒辦法確認下載到的是不是那一份 → 不裝
            raise HubError("這一版在 GitHub 上沒有 SHA-256，沒辦法確認下載的檔案是對的，為了安全不安裝")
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
        was = next((b.get("version") for b in self.inst.backups(app["id"])), None) or (self.store.section("installed").get(app["id"]) or {}).get("version")
        self.note_jump(app["id"], was, version)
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
            if v.get("can_receive") and pend.get("ci_state") == "success" and not v.get("rules_only"):     # 功能沒變的不用叫你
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

    # ---- 這一版多了什麼（v0.77.0）----
    def note_jump(self, app_id, old, new):
        """從哪一版換到哪一版：一次跳好幾版時，「剛換好的」「這一版多了什麼」才知道要列哪幾版。只存在這台電腦，不給 AI。"""
        if old and new and sources.newer(new, old):
            self.store.section("jumps")[app_id] = [str(old), str(new)]

    def _version_before(self, app_id, version):
        """換到這一版之前是哪一版（v0.78.0）：沒有記到的（舊版 Yeep Hub 收的、在資料夾收的）從動態裡找上一次成功的那一筆；找不到 → None。"""
        found = False
        for e in self.events(app_id=app_id, kinds=("receive", "update")):
            text = str(e.get("text"))
            m = re.search(r"v(\d+(?:\.\d+)+)", text)
            if not m or (not was_sent(text) if e.get("kind") == "receive" else any(w in text for w in FAILED_WORDS)):
                continue
            if m.group(1) == str(version):
                found = True
            elif found:
                return m.group(1) if sources.newer(version, m.group(1)) else None
            else:
                return None
        return None

    def whats_new(self, app_id, version):
        """這台電腦的這一版多了什麼，連同這次一起換過來的前面幾版：[(版本, 日期, [說明])]，新的在前；不知道 → []。只讀存下來的更新說明。"""
        pub, _ts = self.store.get_cache(app_id, "published")
        if not pub or not version:
            return []
        jump = self.store.section("jumps").get(app_id)
        old = jump[0] if isinstance(jump, list) and len(jump) == 2 and jump[1] == str(version) else self._version_before(app_id, version)
        rows = [r for r in sources.notes_between(pub, old or "0") if not sources.newer(r[0], version)]
        if not rows or rows[0][0] != str(version):              # 網站還沒跟上：不要把上一版的說明當成這一版的
            return []
        return [r for r in (rows if old else rows[:1]) if r[2]]

    # ---- 還原 ----
    def lost_by_rollback(self, app_id, to, now=None, most=3):
        """還原到 to 那一版會少掉什麼（v0.73.0）：中間每一版最重要的那一條，新的在前；不知道就是空的。只讀存下來的更新說明。"""
        pub, _ts = self.store.get_cache(app_id, "published")
        if not pub or not to:
            return []
        rows = [notes for v, _d, notes in sources.notes_between(pub, to) if notes and sources.newer(v, to) and not (now and sources.newer(v, now))]
        return [brief(notes[0]) for notes in rows[:most]] + ([f"還有 {len(rows) - most} 版的"] if len(rows) > most else [])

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
