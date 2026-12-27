"""每次推完 pending、叫使用者收之前跑：Yeep Hub 上的「收更新」對每個軟體真的能用嗎？（使用者 2026-12-14 要求）

    python tools/check_receive.py              全部
    python tools/check_receive.py magictool    只看幾個
    python tools/check_receive.py --state 檔案   再加上使用者電腦的狀態（v0.44.0；`-` = 從 stdin 讀）

每個有待收版本的軟體檢查（和 Yeep Hub 卡片上的收更新按鈕用同一套判斷：sources.pending、owner.can_receive）：
  1. pending 上的版本號讀得到，而且比 main 上的新（已經發佈過 → 不用收）
  2. 雲端測試：全部通過才算「可以收」；還在跑 → 等；沒過 → 不能收
  3. pending 接在 main 後面（GitHub compare：ahead）；分岔了收更新會停下來
     （LowTempAnalysis 收完 main 會多一個簽章 commit，下一版要接在它後面）
  4. pending 上有收更新的 bat（Yeep Hub 按收更新就是跑這個）
  0. （v0.27.0）repo 的預設分支是 main（不是的話網頁、下載 ZIP 會拿到還沒簽章的 pending）
  5. （v0.55.0）標成「只改規則」的，看改到的檔案是不是真的只有規則和版本號；順便提醒哪個公開 repo 的隱私規則不是最新的
Tallomi 的 pending 是更新包（update.json），只看 1、2。
結果：每個軟體一行；有任何一個「不能收」→ 結束碼 1；沒有不能收、但有「查不到」→ 結束碼 3（v0.52.0：GitHub 沒回答，
不等於不能收，也不等於可以收）。只讀 GitHub，不改任何東西。
只看 GitHub 看不出「這一版在使用者電腦上收過、測試沒過」（2026-12-23 Magic Tool v0.96.0：這裡說可以收，卡片說不能收）。
有連到使用者電腦的 Yeep Hub（AI 連線）時：先叫 `get_state` 或 `get_pending_summary`，把輸出存成檔案，用 --state 一起看，再叫使用者收。
沒給 --state 時最後會提醒一行。沒有自己去連使用者的電腦。
這裡只看 GitHub（Claude 在雲端跑）；使用者在 Yeep Hub「⋯」→「收更新前檢查」另外看這台電腦（v0.9.1）。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from yeephub import config  # noqa: E402
from yeephub.net import Net  # noqa: E402
from yeephub.receivecheck import MARK, apps_with_pending, check, parse_pc, quiet_note, with_pc  # noqa: E402,F401  （判斷在 yeephub/receivecheck.py，Yeep Hub 的「收更新前檢查」用同一套）


def main(argv=None, net=None, out=print):
    argv = list(sys.argv[1:] if argv is None else argv)
    pc = None
    if "--state" in argv:
        i = argv.index("--state")
        if i + 1 >= len(argv):
            out("--state 後面要寫檔案（或 - 從 stdin 讀）")
            return 2
        src = argv[i + 1]
        del argv[i:i + 2]
        try:
            if src == "-":
                pc = parse_pc(sys.stdin.read())
            else:
                with open(src, encoding="utf-8-sig") as f:
                    pc = parse_pc(f.read())
        except (OSError, ValueError) as e:
            out(f"讀不到使用者電腦的狀態：{e}")
            return 2
    net = net or Net()
    cfg = config.load()
    apps = apps_with_pending(cfg["apps"])
    if argv:
        apps = [a for a in apps if a["id"] in argv]
    worst, ready = 0, False
    for app in apps:
        state, why = check(app, net)
        if pc is not None:
            state, why = with_pc((state, why), app, pc)
        if state == "ready":
            why += quiet_note(app, net)
        ready = ready or state == "ready"
        out(f"{MARK[state]}　{app['name']}：{why}")
        if state == "bad":
            worst = 1
        elif state == "unknown" and not worst:
            worst = 3
    if not argv and hasattr(net, "probe"):                 # 測試用的假 net 沒有 probe：不查
        from tools import privacy_rule
        privacy_rule.remind(privacy_rule.check_github(cfg["apps"], net, privacy_rule.block(), lambda s: None, privacy_rule.more_blocks()), out)
    if ready and pc is None:
        out("（只看了 GitHub。連得到使用者電腦的 Yeep Hub 時，加 --state 確認這一版沒有在那台電腦收失敗過）")
    return worst


if __name__ == "__main__":
    sys.exit(main())
