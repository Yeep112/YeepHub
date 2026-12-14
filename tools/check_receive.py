"""每次推完 pending、叫使用者收之前跑：Yeep Hub 上的「收更新」對每個軟體真的能用嗎？（使用者 2026-12-14 要求）

    python tools/check_receive.py              全部
    python tools/check_receive.py magictool    只看幾個

每個有待收版本的軟體檢查（和 Yeep Hub 卡片上的收更新按鈕用同一套判斷：sources.pending、owner.can_receive）：
  1. pending 上的版本號讀得到，而且比 main 上的新（已經發佈過 → 不用收）
  2. 雲端測試：全部通過才算「可以收」；還在跑 → 等；沒過 → 不能收
  3. pending 接在 main 後面（GitHub compare：ahead）；分岔了收更新會停下來
     （LowTempAnalysis 收完 main 會多一個簽章 commit，下一版要接在它後面）
  4. pending 上有收更新的 bat（Yeep Hub 按收更新就是跑這個）
Tallomi 的 pending 是更新包（update.json），只看 1、2。
結果：每個軟體一行；有任何一個「不能收」→ 結束碼 1。只讀 GitHub，不改任何東西。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from yeephub import config, owner, sources  # noqa: E402
from yeephub.net import Net, NetError  # noqa: E402


def check(app, net):
    """→ (狀態, 說明)。狀態：ready（可以收）/ wait（雲端還在跑，等一下）/ none（沒有待收）/ bad（不能收）。"""
    try:
        pend = sources.pending(app, net)
    except NetError as e:
        return "bad", f"讀不到 GitHub：{e}"
    if not pend:
        return "none", "沒有待收的版本"
    ver = pend.get("version") or "?"
    if pend.get("same_as_main"):
        return "none", f"v{ver} 已經發佈過了"
    ok, why = owner.can_receive(pend)
    if not ok:
        return "bad", f"v{ver}：{why}"
    spec = (app.get("owner") or {}).get("pending") or {}
    if spec.get("kind") == "branch":
        repo = app["repo"]
        try:
            rel = net.compare(repo, "main", pend["sha"])
        except NetError as e:
            return "bad", f"v{ver}：問不到 pending 和 main 的關係（{e}）"
        if rel not in ("ahead", "identical"):
            return "bad", f"v{ver}：pending 沒有接在 main 後面（{rel}），收更新會停下來；要先接到最新的 main"
        bat = (app.get("owner") or {}).get("receive")
        if bat:
            try:
                net.raw(repo, pend["sha"], bat)
            except NetError:
                return "bad", f"v{ver}：pending 上找不到 {bat}"
    state = pend.get("ci_state")
    text = pend.get("ci_text") or ""
    if state == "success":
        return "ready", f"v{ver}：雲端測試 {text}"
    if state == "no_cloud":
        return "ready", f"v{ver}：{text}"
    return "wait", f"v{ver}：{text or why}"


MARK = {"ready": "✓ 可以收", "wait": "… 等雲端", "none": "－ 不用收", "bad": "✗ 不能收"}


def main(argv=None, net=None, out=print):
    argv = sys.argv[1:] if argv is None else argv
    net = net or Net()
    cfg = config.load()
    apps = [a for a in cfg["apps"] if (a.get("owner") or {}).get("pending")]
    if argv:
        apps = [a for a in apps if a["id"] in argv]
    worst = 0
    for app in apps:
        state, why = check(app, net)
        out(f"{MARK[state]}　{app['name']}：{why}")
        if state == "bad":
            worst = 1
    return worst


if __name__ == "__main__":
    sys.exit(main())
