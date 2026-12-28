"""AI 可以用的工具。每個工具：perm（read 只看 / write 操作，只有擁有者的電腦能用）、說明、參數、run(ctx, args)。

操作類的工具只做「按 Yeep Hub 上同一個按鈕」：按鈕現在不能按（灰色）就不做，並說明原因。
收更新（receive_update）跟你按「收更新」一模一樣：先跳確認視窗，確定後開收更新視窗，
發佈前還要你在那個視窗按 Y。AI 沒辦法替你按確定、也沒辦法替你按 Y。

隱私（v0.54.0，使用者 2026-12-24「務必守住我的隱私」）：只給版本和更新狀態。
卡片上的數字和文字（本月結餘、最近一筆、進行中的樣品…）、什麼時候打開過哪個軟體、這週用了幾次、
軟體之間傳的內容、開得起來時的輸出，都不給 AI。路徑只留最後一段、使用者名稱和信箱遮掉（v0.59.0，`_text` 是唯一的出口）。使用者自己在畫面上看到的不變。tests/test_ai_privacy.py 會擋。
"""
import json
import time
from .. import scrub, sources
from ..hub_util import PUSHED


class ToolError(Exception):
    pass


NOT_OWNER = ("這台電腦不是軟體擁有者的電腦：AI 只能看（軟體清單、版本、更新、紀錄），"
             "不能打開軟體、不能收更新，也不能改任何東西。更新只有擁有者本人能收。")


def _text(obj):
    obj = scrub.clean(obj)
    if isinstance(obj, str):
        return [{"type": "text", "text": obj}]
    return [{"type": "text", "text": json.dumps(obj, ensure_ascii=False, indent=1)}]


def _when(ts):
    if not ts:
        return None
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def _find(ctx, args):
    """app_id 可以是 id（magictool）或名字（Magic Tool），大小寫、空白不管。"""
    key = str(args.get("app_id") or "").strip()
    if not key:
        raise ToolError("要給 app_id（用 get_state 看有哪些）")
    norm = key.lower().replace(" ", "")
    for app in ctx.hub.apps():
        if norm in (app["id"].lower(), app["name"].lower().replace(" ", "")):
            return app
    ids = "、".join(a["id"] for a in ctx.hub.apps())
    raise ToolError(f"找不到「{key}」。有的軟體：{ids}")


PRIVATE = "這是使用者的使用紀錄，不給 AI 看（Yeep Hub 只給版本和更新狀態）。需要的話請使用者自己看畫面、貼給你。"
SHOW_EVENTS = ("update", "rollback", "receive", "openfail", "local_updates", "clean")      # 動態裡 AI 看得到的：只有更新和收更新；新的種類預設看不到


def _card_text(card):
    try:
        text = card.msg.cget("text") or ""
        return "" if text.startswith("啟動參數") else text          # 啟動參數可能是使用者的檔名
    except Exception:  # noqa: BLE001
        return ""


HISTORY = 1               # get_app 預設多給前面幾版的更新說明（v0.59.0：以前一次給十版，又長又慢）
HISTORY_MAX = 10
NOTES_MAX = 12


def _notes(notes):
    notes = list(notes or [])
    return notes[:NOTES_MAX] + ([f"…還有 {len(notes) - NOTES_MAX} 條（在軟體的 release.json）"] if len(notes) > NOTES_MAX else [])


def _history(hist, n):
    """[[版本, 日期, [說明]]]：給 n 版，其他的只給版本號。"""
    hist = [h for h in hist or [] if isinstance(h, (list, tuple)) and h]
    out = [[h[0], h[1] if len(h) > 1 else None, _notes(h[2] if len(h) > 2 else [])] for h in hist[:n]]
    return out, [h[0] for h in hist[n:HISTORY_MAX]]


def app_state(win, app, detail=False, history=HISTORY):
    hub = win.hub
    v = hub.view(app)
    card = win.cards.get(app["id"])
    pub = v.get("published") or {}
    out = {"id": app["id"], "name": app["name"], "group": app.get("group"),
           "pinned": app["id"] in hub.pins(), "role": app.get("role") or "app",
           "installed": bool(v.get("is_installed")), "installed_version": v.get("installed"),
           "folder": hub.display_folder(v.get("folder")) if v.get("folder") else None,
           "latest_version": pub.get("version"), "latest_date": pub.get("date") or None,
           "update_available": bool(v.get("update")), "skipped_version": v.get("skipped"),
           "paused_until": _when(v.get("paused_until")) if v.get("paused_until") else None,
           "checked_at": _when(v.get("checked_at")),
           "busy": bool(card is not None and card.busy),
           "activity": (card.activity if card is not None else None) or None,
           "card_message": _card_text(card) if card is not None else "",
           "added_by_user": bool(app.get("local"))}
    if card is not None:
        out["open_button"] = bool(card.open_btn is not None and not card.open_btn.instate(["disabled"]))
    if v.get("owner"):
        pend = v.get("pending")
        out["owner_dev_folder"] = True
        out["pending"] = None if not pend or pend.get("same_as_main") else {
            "version": pend.get("version"), "cloud_tests": pend.get("ci_state"), "cloud_tests_text": pend.get("ci_text"),
            "can_receive": bool(v.get("can_receive")), "note": v.get("receive_note") or (sources.QUIET_TEXT if v.get("rules_only") else ""),
            "worklog": pend.get("worklog")}
        if card is not None:
            out["receive_button"] = bool(card.receive_btn is not None and not card.receive_btn.instate(["disabled"]))
        fail = v.get("receive_fail")
        if fail:
            why = fail.get("why") or {}
            out["last_receive_failed"] = {"at": fail.get("when"), "version": fail.get("version"),
                                          "reason": why.get("title"), "next_step": why.get("next")}
    if v.get("unreleased"):
        out["not_released"] = v["unreleased"]["text"]
    if v.get("ahead"):
        out["not_published_yet"] = (f"這台電腦的檔案是 v{v.get('installed')}，比已發佈的 v{pub.get('version')} 新："
                                    "收更新套用了、還沒發佈，別人拿不到")
    if detail:
        out["release_notes"] = _notes(pub.get("notes"))
        out["history"], older = _history(pub.get("history"), history)
        if older:
            out["older_versions"] = older                       # 要看說明：再叫一次 get_app，加 history
        out["repo"] = f"https://github.com/{app['repo']}"
        out["entries"] = [{"label": e.get("label"), "note": e.get("note")} for e in app.get("entries", [])]
        fail = getattr(card, "fail", None) if card is not None else None
        if fail:
            out["last_open_failed"] = {"exit_code": fail.get("code"), "log_tail": fail.get("tail")}
        out["receive_log"] = [_log_line(hub, r) for r in hub.receive_log() if r.get("app") == app["id"]][-5:]
    return out


def _log_line(hub, r):
    try:
        name = hub.app(r.get("app"))["name"]
    except KeyError:
        name = r.get("app")
    out = {"app": name, "version": r.get("version"), "at": _when(r.get("at")),
           "result": PUSHED if r.get("pushed") else "已發佈" if r.get("done") else "沒有發佈", "seconds": r.get("secs")}
    if not r.get("done"):
        from .. import receivelog as RL
        why = r.get("why") or RL.diagnose(r.get("tail") or [], False)
        out["reason"], out["next_step"] = why.get("title"), why.get("next")
        out["window_lines_saved"] = len(r.get("tail") or [])      # 用 get_receive_tail 看內容
    return out


def state(win):
    hub = win.hub
    from .. import __version__
    return {"hub": hub.name, "version": __version__,
            "owner_computer": bool(hub.ai_owner), 
            "privacy": "卡片上的個人數字、打開紀錄不給 AI；要看請使用者自己貼。",
            "apps": [app_state(win, a) for a in hub.apps()]}


def _safe(fn):
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return ""


def connection(win):
    """AI 連線現在的樣子和相關設定（只看，v0.15.0）：使用者問「有沒有常開」時不用再請他自己去看「⋯」。"""
    hub = win.hub
    from .. import __version__, autostart
    ai = getattr(win, "ai", None)
    seen = getattr(ai, "last_seen", None)
    return {"hub_running": True, "version": __version__, "ai_connection": True,
            "window": "藏在背景" if _safe(win.hidden) else "開在畫面上",
            "claude_last_seen": _when(seen) if seen else None,
            "settings_read_only": {
                "ai_follows_hub（AI 連線跟著 Yeep Hub 一起開）": bool(hub.ui_get("ai_auto", False)),
                "ai_permission": hub.ui_get("ai_perm", "read") if hub.ai_owner else "read",
                "autostart（開機時在背景開）": bool(_safe(autostart.enabled)),
                "autostart_delay（開機後等一下再開）": bool(hub.ui_get("autostart_delay", True)),
                "receive_in_background（收更新在背景跑）": bool(hub.ui_get("receive_bg", True)),
                "close_button（按 ✕ 的時候）": _safe(win.close_mode) or None,
                "auto_check（自動檢查更新）": _safe(lambda: win.check_label(win.check_every())) or None},
            "note": "這些設定 AI 只能看、不能改；要改請使用者在 Yeep Hub 的「⋯」或「設定」裡改。"}


def t_connection(ctx, args):
    return _text(ctx.main(lambda: connection(ctx.win)))


STALLS_OFF = ("使用者沒有開放這份紀錄（預設就是關的，AI 不能自己開）。需要的話請使用者自己決定："
              "Yeep Hub →「體檢」→「讓 Claude 讀畫面停頓…」照著開，24 小時後自動關；或按「複製」貼給你。")


def t_stalls(ctx, args):
    """使用者開了才有（v0.63.0）；要不要給由 hub.stalls_for_ai 決定，這裡不判斷。"""
    return _text(ctx.main(lambda: ctx.hub.stalls_for_ai() or STALLS_OFF))


OFFLINE_OK = ("get_state", "get_app", "get_receive_log", "get_receive_tail", "get_pending_summary", "get_open_log", "get_health",
              "get_activity")       # Yeep Hub 沒開（或 AI 連線沒開）時，直接讀這台電腦存的資料也能回答的


class OfflineWin:
    """Yeep Hub 沒開時給「只看」的工具用的替身：只有 hub，沒有畫面。"""

    def __init__(self, hub):
        self.hub, self.cards, self.ai = hub, {}, None

    def health_issues(self, fresh=False):
        return self.hub.health()


class OfflineCtx:
    def __init__(self, hub):
        self.hub, self.win = hub, OfflineWin(hub)

    def main(self, fn, timeout=60):
        return fn()


def run_offline(name, args, hub):
    """只看的工具直接讀這台電腦上次存的資料（不連網、不寫任何東西）。不能離線回答的 → ToolError。"""
    if name not in OFFLINE_OK or TOOLS[name]["perm"] != "read":
        raise ToolError("這個動作要 Yeep Hub 開著、AI 連線開著才能做")
    return TOOLS[name]["run"](OfflineCtx(hub), args or {})


# ---- 只看 ----
def t_get_state(ctx, args):
    return _text(ctx.main(lambda: state(ctx.win)))


def t_get_app(ctx, args):
    def go():
        try:
            n = max(0, min(HISTORY_MAX, int(args.get("history", HISTORY))))
        except (TypeError, ValueError):
            n = HISTORY
        return app_state(ctx.win, _find(ctx, args), detail=True, history=n)
    return _text(ctx.main(go))


def t_receive_log(ctx, args):
    def go():
        hub = ctx.hub
        rows = hub.receive_log()
        if args.get("app_id"):
            aid = _find(ctx, args)["id"]
            rows = [r for r in rows if r.get("app") == aid]
        if not rows:
            return "還沒有收更新的紀錄（從 Yeep Hub 按過「收更新」之後才有）。"
        return [_log_line(hub, r) for r in rows[-10:]]
    return _text(ctx.main(go))


def t_pending_summary(ctx, args):
    def go():
        rows = ctx.hub.pending_summary()
        if not rows:
            return "這台電腦沒有開發資料夾（不是擁有者的電腦），沒有待收的資料。"
        out = []
        for r in rows:
            if r.get("unreleased"):
                out.append(f"{r['app']}：沒有待收，但是 {r['unreleased']}")
                continue
            if not r["pending"]:
                out.append(f"{r['app']}：剛才讀不到 GitHub，不知道有沒有待收（上次看的時候沒有）" if r.get("miss") else f"{r['app']}：沒有待收")
                continue
            line = f"{r['app']}：待收 v{r['pending']}"
            if len(r["stack"]) > 1:
                line += f"（疊了 {len(r['stack'])} 版，從 v{r['stack'][0]}）"
            seen = f"（{_when(r['at'])} 看的{'，剛才讀不到 GitHub' if r.get('miss') else ''}）" if r.get("at") else ""
            line += f"　雲端 {r['ci']} {r['ci_text']}{seen}　"
            if not r["can_receive"]:
                line += f"不能收：{r['why_not']}"
            elif r["ci"] in ("running", "none"):            # v0.67.0：按鈕能按，不等於現在收得了
                line += "還不能收：等雲端跑完、全部通過才收得了（要看現在的結果先叫 check_updates）"
            else:
                line += "可以收"
            if r["quiet"]:
                line += f"（{sources.QUIET_TEXT}）"
            if r["last_failed"]:
                line += f"　上次沒發佈：{r['last_failed']}"
            out.append(line)
        return out
    return _text(ctx.main(go))


def t_receive_tail(ctx, args):
    def go():
        app = _find(ctx, args)
        lines = ctx.hub.receive_tail(app["id"])
        it = ctx.hub.last_receive(app["id"]) or {}
        if not lines:
            return (f"{app['name']} 沒有存下收更新視窗的內容（v0.10.0 以後從 Yeep Hub 收、而且是 Windows 才有；"
                    "Mac 存不到）。")
        head = (f"{app['name']} v{it.get('version')}　{_when(it.get('at'))}　"
                + ("已發佈" if it.get("done") else "沒有發佈") + "　收更新視窗最後幾行：")
        return head + "\n" + "\n".join(lines)
    return _text(ctx.main(go))


def t_open_log(ctx, args):
    from .. import procs

    def go():
        app = _find(ctx, args)
        if not ctx.hub.open_failed(app["id"]):                       # 開得起來時的輸出可能有檔名、內容：不給
            return f"{app['name']} 上次有正常打開，沒有錯誤要看。" + PRIVATE
        path = ctx.hub.log_path(app["id"], new=False)
        n = max(5, min(200, int(args.get("lines") or 40)))
        text = procs.tail(path, n)
        return text or f"{app['name']} 還沒有開啟紀錄（從 Yeep Hub 打開過一次之後才有），或紀錄是空的。"
    return _text(ctx.main(go))


def t_health(ctx, args):
    def go():
        issues = ctx.win.health_issues(fresh=True)
        if not issues:
            return "體檢：全部正常（只看這台電腦上的檔案）。"
        return [{"app": i["name"], "level": "要修" if i["level"] == "bad" else "要注意", "problem": i["text"]}
                for i in issues]
    return _text(ctx.main(go))


def t_activity(ctx, args):
    def go():
        aid = _find(ctx, args)["id"] if args.get("app_id") else None
        n = max(5, min(100, int(args.get("limit") or 30)))
        rows = []
        for e in ctx.hub.events(aid, kinds=SHOW_EVENTS)[:n]:
            try:
                name = ctx.hub.app(e["app"])["name"] if e.get("app") else None
            except KeyError:
                name = e.get("app")
            rows.append({"at": _when(e.get("t")), "app": name, "what": e.get("text"), "kind": e.get("kind")})
        return rows or "還沒有更新、收更新的動態。（打開了什麼、什麼時候打開：" + PRIVATE + "）"
    return _text(ctx.main(go))


def t_check_updates(ctx, args):
    def go():
        win = ctx.win
        if win.check_btn.instate(["disabled"]):
            return "正在檢查更新中，過一下再用 get_state 看結果。"
        win.start_refresh(auto=False)
        return "已經按下「檢查更新」，過幾秒再用 get_state 看結果。"
    return _text(ctx.main(go))


# ---- 操作（只有擁有者的電腦）----
def t_open_app(ctx, args):
    def go():
        app = _find(ctx, args)
        card = ctx.win.cards.get(app["id"])
        if card is None or card.open_btn is None:
            raise ToolError(f"{app['name']} 沒有「開啟」按鈕")
        if card.open_btn.instate(["disabled"]):
            raise ToolError(f"{app['name']} 的「開啟」現在不能按（還沒安裝，或正在更新）")
        card.on_open()
        return f"已經按下 {app['name']} 的「開啟」：會在背景打開，視窗幾秒內出現。打不開時用 get_app 看原因。"
    return _text(ctx.main(go))


def t_receive_update(ctx, args):
    def go():
        app = _find(ctx, args)
        hub = ctx.hub
        if not hub.owners.get(app["id"]):
            raise ToolError(f"這台電腦沒有 {app['name']} 的開發資料夾，不能收它的更新")
        card = ctx.win.cards.get(app["id"])
        if card is None or card.receive_btn is None:
            raise ToolError(f"{app['name']} 目前沒有 Claude 準備好、還沒收的版本")
        if card.receive_btn.instate(["disabled"]):
            why = (card.v or {}).get("receive_note") or ("正在忙" if card.busy else "")
            raise ToolError(f"{app['name']} 的「收更新」現在不能按" + (f"：{why}" if why else ""))
        ctx.win.start_receive(card, by_ai=True)   # 跟你按一樣：先跳確認視窗；AI 叫的不帶「已確認」，收更新視窗照舊要你自己按
        if card.busy:
            return (f"使用者在確認視窗按了確定，{app['name']} 的收更新視窗已經打開。發佈前要使用者自己在那個視窗按 Y；"
                    "跑完 Yeep Hub 會更新卡片。之後用 get_receive_log 看結果。")
        return f"使用者在確認視窗按了取消：{app['name']} 沒有收更新。"
    return _text(ctx.main(go, timeout=600))


def _schema(props=None, required=()):
    return {"type": "object", "properties": props or {}, "required": list(required), "additionalProperties": False}


APP_ID = {"app_id": {"type": "string", "description": "軟體的 id（例如 magictool）或名字（get_state 列出的）"}}

TOOLS = {
    "get_state": {"perm": "read", "run": t_get_state, "schema": _schema(),
                  "desc": "Yeep Hub 目前的畫面：每個軟體裝了哪一版、最新版、有沒有更新、更新到哪一步；"
                          "擁有者的電腦上還有 Claude 準備好、還沒收的版本和雲端測試結果。不含卡片上的個人數字和使用紀錄。"},
    "get_connection": {"perm": "read", "run": t_connection, "schema": _schema(),
                       "desc": "連線狀態：Yeep Hub 開著沒、版本、AI 連線開著沒、視窗是不是藏在背景，以及相關設定"
                               "（AI 連線有沒有跟著 Yeep Hub 一起開、開機自動啟動、收更新在不在背景跑）。只看，不能改設定。"},
    "get_app": {"perm": "read", "run": t_get_app,
                "schema": _schema(dict(APP_ID, history={"type": "integer", "description": f"多看前面幾版的更新說明（預設 {HISTORY}，最多 {HISTORY_MAX}）"}),
                                  ["app_id"]),
                "desc": "一個軟體的詳細資料：這版和上一版改了什麼、上次打不開的原因、收更新紀錄。更舊的只列版本號，要看說明再加 history。"},
    "get_receive_log": {"perm": "read", "run": t_receive_log,
                        "schema": _schema({"app_id": dict(APP_ID["app_id"], description="只看這個軟體（可以不填）")}),
                        "desc": "最近從 Yeep Hub 收更新的紀錄（哪一版、有沒有發佈、花多久；沒發佈的原因和下一步）。"},
    "get_pending_summary": {"perm": "read", "run": t_pending_summary, "schema": _schema(),
                            "desc": "每個軟體待收哪一版、雲端測試狀態、能不能收、不能收或上次沒發佈的原因（開工前看一次就知道全局）。只讀這台電腦存的資料。"},
    "get_receive_tail": {"perm": "read", "run": t_receive_tail, "schema": _schema(APP_ID, ["app_id"]),
                         "desc": "一個軟體最近一次從 Yeep Hub 收更新時，收更新視窗最後幾行（沒發佈時看真正的原因）。只讀。"},
    "get_open_log": {"perm": "read", "run": t_open_log,
                     "schema": _schema(dict(APP_ID, lines={"type": "integer", "description": "最後幾行（預設 40）"}),
                                       ["app_id"]),
                     "desc": "一個軟體上次沒有開起來時的輸出紀錄最後幾行（看錯誤訊息；有正常打開就不給）。"},
    "get_health": {"perm": "read", "run": t_health, "schema": _schema(),
                   "desc": "體檢：每個軟體現在有沒有要注意的地方（資料夾不見、找不到啟動檔、上次沒開起來、磁碟快滿、yeep.json 寫錯）。"},
    "get_activity": {"perm": "read", "run": t_activity,
                     "schema": _schema({"app_id": dict(APP_ID["app_id"], description="只看這個軟體（可以不填）"),
                                        "limit": {"type": "integer", "description": "幾筆（預設 30）"}}),
                     "desc": "動態：最近更新、還原、收更新、沒開起來、整理空間的紀錄（新的在前；不含使用者打開了什麼）。"},
    "get_stalls": {"perm": "read", "run": t_stalls, "schema": _schema(),
                   "desc": "「畫面停頓」紀錄：Yeep Hub 這一版哪個動作讓畫面停超過 0.1 秒（動作名稱、次數、最久幾毫秒）。"
                           "預設關，使用者自己在 Yeep Hub 打開才有，24 小時後自動關；沒開就只會說沒開。"},
    "check_updates": {"perm": "read", "run": t_check_updates, "schema": _schema(),
                      "desc": "按「檢查更新」，到 GitHub 看各軟體有沒有新版（不會下載、不會安裝）。"},
    "open_app": {"perm": "write", "run": t_open_app, "schema": _schema(APP_ID, ["app_id"]),
                 "desc": "按某個軟體的「開啟」（跟使用者自己按一樣，在背景打開）。只有擁有者的電腦、使用者開放操作時能用。"},
    "receive_update": {"perm": "write", "run": t_receive_update, "confirms": True,
                       "schema": _schema(APP_ID, ["app_id"]),
                       "desc": "按某個軟體的「收更新」（只有擁有者的電腦能用）。跟使用者自己按一模一樣：會先跳確認視窗，"
                               "確定後開收更新視窗，發佈前要使用者自己按 Y。雲端測試沒過時按鈕不能按，這個工具也不會做。"},
}


def specs(perm, owner):
    """給 AI 看的工具清單。不是擁有者、或只開放「只能看」時，只列出看的工具。"""
    out = []
    for name, t in TOOLS.items():
        if t["perm"] == "write" and (not owner or perm == "read"):
            continue
        out.append({"name": name, "description": t["desc"], "inputSchema": t["schema"],
                    "annotations": {"readOnlyHint": t["perm"] == "read"}})
    return out
