"""Yeep Hub 的大腦（畫面以外的全部）：讀清單、查版本、更新、還原、收更新。畫面（gui.py）只呼叫這裡。

規則
  · 只在打開 Yeep Hub 時查一次（refresh(auto=True)），和按「檢查更新」時查（refresh(auto=False)）；背景不跑。
  · 離線模式（和其他 Yeep 軟體共用的開關）打開時，自動檢查不連網；按「檢查更新」照常連一次。
  · 沒有網路：顯示上次存下來的資料和時間；打開軟體不需要網路。
  · 每個軟體各自更新（沒有「全部更新」）。開發資料夾（有 .git）只能用收更新。
"""
from __future__ import annotations

import os
import tempfile
import time

from . import config, estimate, fsutil, installer, owner, procs, sources
from .net import Net, NetError
from .store import Store
from .yeep_core import netstate


class HubError(Exception):
    pass


class Hub:
    def __init__(self, cfg=None, store=None, net=None, inst=None, platform=None, exists=None, proc_runner=None,
                 offline_mode=None):
        self.cfg = cfg or config.load()
        self.store = store or Store()
        self.net = net or Net(user_agent="YeepHub")
        self.inst = inst or installer.Installer(config.data_dir())
        self.data_dir = self.inst.data_dir          # 暫存下載、備份都放這裡（測試時是暫存資料夾）
        self.platform = platform or config.platform_key()
        self.exists = exists or os.path.exists
        self.proc_runner = proc_runner
        self._offline_mode = offline_mode
        self.later = set()                  # 「稍後」：這次打開 Yeep Hub 不再提醒
        self.last_offline = False
        self.owners = {a["id"]: owner.detect(a, self.exists) for a in self.apps()}
        self._ai_owner = None

    # ---- 清單 ----
    @property
    def name(self):
        return config.hub_name(self.cfg)

    def apps(self, include_hub=True):
        return config.apps(self.cfg, include_hub)

    def app(self, app_id):
        return config.find(self.cfg, app_id)

    @property
    def owner_mode(self):
        return any(self.owners.values())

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
            try:
                self.store.put_cache(app["id"], "published", sources.published(app, self.net, self.platform, sizes))
            except NetError as e:
                errors[app["id"]] = str(e)
                if e.offline:
                    self.last_offline = True
                    break                    # 沒網路：其他軟體也不用試了
            if self.owners.get(app["id"]):
                try:
                    self.store.put_cache(app["id"], "pending", sources.pending(
                        app, self.net, self.store.section("worklogs")))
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
             "rollback": self.inst.rollback_info(aid), "staged": self.store.section("staged").get(aid),
             "skipped": self.store.section("skip").get(aid), "website_only": False}
        latest = (pub or {}).get("version")
        dl = (pub or {}).get("download") or {}
        v["website_only"] = dl.get("kind") == "website"
        v["update"] = bool(latest and sources.newer(latest, cur) and v["is_installed"])
        v["paused_until"] = self.paused_until(aid)
        v["hidden"] = (v["skipped"] == latest) or aid in self.later or bool(v["paused_until"])
        size = dl.get("size") or dl.get("size_estimate")
        v["download_size"] = size
        v["download_size_exact"] = bool(dl.get("size"))
        v["unpacked_size"] = (pub or {}).get("unpacked_size")
        v["time"] = estimate.update_range(size, v["unpacked_size"], self.store.timings(aid, "download_bps")
                                          or self.store.all_timings("download_bps"),
                                          self.store.timings(aid, "install_s"))
        if v["pending"]:
            ok, why = owner.can_receive(v["pending"])
            newer_than_pub = sources.newer(v["pending"].get("version"), latest) or not latest
            v["can_receive"], v["receive_note"] = ok, why
            v["pending_newer"] = newer_than_pub
            v["receive_time"] = estimate.receive_range(self.store.timings(aid, "receive_s"),
                                                       v["pending"].get("ci_seconds"))
        return v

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
            nbytes, secs = self.net.download(dl["url"], zpath, progress=progress, expected_sha256=dl.get("sha256"),
                                             expected_size=dl.get("size"), timeout=60, cancel=cancel)
            if nbytes > 200_000:          # 太小的檔案量不準，不記
                self.store.add_timing(app["id"], "download_bps", nbytes / secs)
            installer.verify(app, zpath, folder, expected_version=pub.get("version"))
        except Exception:
            _remove(zpath)
            raise
        return zpath, pub.get("version"), dl.get("sha")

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
    def rollback(self, app_id):
        app = self.app(app_id)
        folder = self.folder(app)
        version = self.inst.rollback(app, folder)
        rec = self.store.section("installed").get(app_id)
        if rec:
            rec["version"] = version
        self.store.save()
        return version

    # ---- 打開 ----
    def open(self, app_id, opener=None, popen=None):
        """在背景打開（不跳黑色視窗）。回傳 {used, proc, log}；proc 給畫面看它是不是一開就失敗。"""
        app = self.app(app_id)
        folder = self.folder(app)
        if not folder:
            raise HubError("還沒有安裝，或還沒選它在哪個資料夾")
        log = self.log_path(app_id)
        used, proc = procs.launch(folder, app["install"].get("launch", []), opener=opener, log_path=log,
                                  popen=popen)
        if not used:
            raise HubError(f"在 {folder} 找不到啟動檔（{'、'.join(app['install'].get('launch', []))}）")
        opens = self.store.section("opens")
        rec = opens.setdefault(app_id, {"n": 0})
        rec["n"] = int(rec.get("n", 0)) + 1
        rec["at"] = time.time()
        self.store.save()
        return {"used": used, "proc": proc, "log": log}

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
    def receive(self, app_id, popen=None):
        """執行收更新 bat，結束後重新看 pending。回傳 (成功了嗎, 秒)。"""
        info = self.owners.get(app_id)
        if not info:
            raise HubError("這台電腦沒有這個軟體的開發資料夾")
        before, _ = self.store.get_cache(app_id, "pending")
        _code, secs = owner.run_receive(info, popen=popen)
        self.refresh(auto=False, only={app_id})
        after, _ = self.store.get_cache(app_id, "pending")
        done = bool(before) and (not after or bool(after.get("same_as_main")))
        if done:
            self.store.add_timing(app_id, "receive_s", secs)
        items = self.store.section("receive_log").setdefault("items", [])
        items.append({"app": app_id, "version": (before or {}).get("version"), "at": time.time(), "done": done,
                      "secs": round(secs, 1), "still_pending": bool(after and not after.get("same_as_main"))})
        del items[:-20]
        self.store.save()
        return done, secs


def _remove(path):
    if not path:
        return
    try:
        os.remove(path)
    except OSError:
        fsutil.rmtree(path) if os.path.isdir(path) else None
