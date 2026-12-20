"""每次推完 pending、叫使用者收之前跑：Yeep Hub 上的「收更新」對每個軟體真的能用嗎？（使用者 2026-12-14 要求）

    python tools/check_receive.py              全部
    python tools/check_receive.py magictool    只看幾個

每個有待收版本的軟體檢查（和 Yeep Hub 卡片上的收更新按鈕用同一套判斷：sources.pending、owner.can_receive）：
  1. pending 上的版本號讀得到，而且比 main 上的新（已經發佈過 → 不用收）
  2. 雲端測試：全部通過才算「可以收」；還在跑 → 等；沒過 → 不能收
  3. pending 接在 main 後面（GitHub compare：ahead）；分岔了收更新會停下來
     （LowTempAnalysis 收完 main 會多一個簽章 commit，下一版要接在它後面）
  4. pending 上有收更新的 bat（Yeep Hub 按收更新就是跑這個）
  0. （v0.27.0）repo 的預設分支是 main（不是的話網頁、下載 ZIP 會拿到還沒簽章的 pending）
Tallomi 的 pending 是更新包（update.json），只看 1、2。
結果：每個軟體一行；有任何一個「不能收」→ 結束碼 1。只讀 GitHub，不改任何東西。
這裡只看 GitHub（Claude 在雲端跑）；使用者在 Yeep Hub「⋯」→「收更新前檢查」另外看這台電腦（v0.9.1）。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from yeephub import config  # noqa: E402
from yeephub.net import Net  # noqa: E402
from yeephub.receivecheck import MARK, apps_with_pending, check  # noqa: E402,F401  （判斷在 yeephub/receivecheck.py，Yeep Hub 的「收更新前檢查」用同一套）


def main(argv=None, net=None, out=print):
    argv = sys.argv[1:] if argv is None else argv
    net = net or Net()
    cfg = config.load()
    apps = apps_with_pending(cfg["apps"])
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
