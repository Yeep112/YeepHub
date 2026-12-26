# 讓軟體接上 Yeep Hub：yeep.json、即時數據、外掛

Yeep Hub v0.7.0 起，任何軟體都能接上來，**不用改 Yeep Hub 的程式**：

| 想做什麼 | 放什麼 | 放在哪 |
|---|---|---|
| 讓 Yeep Hub 認得這個軟體（加一張卡片／知道它裝在哪） | `yeep.json` | 軟體資料夾的最上層 |
| 卡片上顯示即時數據（樣品數、最近分析的檔…） | `<id>.json` | `%LOCALAPPDATA%\Yeep\status\` |
| 幫卡片加按鈕（網址、資料夾、文件） | 外掛 `*.json` | Yeep Hub 資料夾的 `plugins\` |

這三種都只能「宣告」，**不能讓 Yeep Hub 執行任意程式**（按鈕只能打開 https 網址、資料夾、文件；.exe、.bat、.py 這類程式檔一律不行）。

## yeep.json

```json
{
  "yeep": 1,
  "id": "sample-tool",
  "name": "樣品工具",
  "tagline": "一句話說明",
  "plain": "白話的一句話：沒學過這行的人也看得懂（可以不寫；有寫的話，卡片上顯示這句）",
  "icon": "icon.png",
  "cover": "cover.svg",
  "color": "#7c5cff",
  "group": "lab",
  "launch": ["run.bat", "run.command"],
  "version": {"file": "release.json", "json": "version"},
  "repo": "Yeep112/SampleTool",
  "status": "yeep_status.json",
  "actions": [
    {"label": "使用說明", "open": "docs/說明.pdf"},
    {"label": "網站", "url": "https://example.com"}
  ]
}
```

- 一定要有：`yeep`、`id`（小寫英文、數字、`-`，2～40 個字）、`name`、`launch`（資料夾裡的檔，第一個存在的用來打開）。
- `version` 也可以用 `{"file": "x.py", "regex": "VERSION = \"(.+)\""}`。
- 路徑都是**相對於這個資料夾**，不能用 `..` 跑出去。
- `id` 跟 Yeep Hub 清單裡的軟體一樣（例如 `magictool`）→ 當作「那個軟體裝在這裡」，不另外加卡片。
  產生一份：`python tools/make_yeep_json.py magictool`。
- `cover`（v0.67.0，可以不寫）：首頁「封面牆」上的那張圖。可以是資料夾裡的一個小 SVG，也可以寫一種自動圖樣的名字
  （`waves`、`rings`、`bars`、`quilt`、`peaks`、`dots`、`rays`、`cubes`、`ribbons`、`orbit`）；不寫就照 `color` 自動挑一種，一樣有封面。
  自己畫的話照抄 `docs/covers/` 裡任何一張的寫法：第一個 `<rect width="100%" height="100%">` 是底色，裡面每個 `<svg viewBox>` 是一層；
  只認得 path、rect、circle、ellipse、polygon、polyline、line、g 和純色（漸層、濾鏡、圖片、CSS 不認得），名字不用畫（下面那一條會寫）。
  `python tools/cover_preview.py cover.svg` 可以看畫出來的樣子。
- 其他的 → 「自己加的」軟體：能打開、看版本、即時數據、按鈕；**不從 Yeep Hub 更新**（沒有發佈的地方）。

**Mac 的 .app**（v0.9.0）：放在 `X.app/Contents/Resources/yeep.json`，路徑相對於 .app 本身
（例如 `"version": {"file": "Contents/Resources/x.py", "regex": "..."}`）；Yeep Hub 用 .app 本身打開，`launch` 寫 .app 裡的執行檔就好。

怎麼加進 Yeep Hub：

1. 「⋯」→「加入既有資料夾…」選那個資料夾；或
2. 放在已經裝好的軟體旁邊（例如 `D:\` 底下、`D:\Yeep` 底下），打開 Yeep Hub 時會自動找到（只看一層）。

拿掉：卡片「⋯ 更多」→「拿掉這張卡片」（資料夾裡的東西不動，之後自動找也不會再加回來）。

### 讓自己加的軟體也能從 Yeep Hub 更新（v0.42.0，可省略）

不在 Yeep Hub 清單裡的軟體，預設只能打開、看版本。yeep.json 多寫三樣，使用者就可以選擇讓 Yeep Hub 幫它更新：

```json
{
  "repo": "Owner/Repo",
  "version": {"file": "release.json", "json": "version"},
  "release": {"windows": "Tool-windows.zip", "mac": "Tool-macos.zip"},
  "keep": ["settings.json", "data"]
}
```

- `release`：每個系統在 GitHub Release 裡的 zip 檔名（只能是簡單的檔名，`windows`／`mac`／`linux`）。Yeep Hub 只看這個 repo **最新的正式 Release**（草稿、pre-release 不算），tag 就是版本號（`v1.2.0`）。
- zip 裡要有 `launch` 寫的啟動檔和 `version.file`，版本號要和 tag 一樣；最外面包一層資料夾或不包都可以。
- `keep`：更新時不動的檔案、資料夾（使用者的設定和資料；v0.44.0 起可以寫子資料夾裡的，例如 `config/my.json`）。沒寫進來的，zip 裡有同名的檔就會被蓋掉。
- **使用者要先同意**：卡片上會出現「允許從 GitHub 更新…」，按了、看過說明、按確定才開始檢查。同意的是那個 repo；之後 yeep.json 換了 repo 會再問一次。隨時可以在「⋯ 更多」停掉。
- 下載後比對 GitHub 給那個檔的 SHA-256（GitHub 自動算的）；沒有或不一樣就不裝。裝之前留上一版，可以一鍵還原。
- 不會自動更新，一定是使用者按「更新」。有 `.git` 的資料夾（開發資料夾）不更新。

## 即時數據

每個軟體自己寫一個小 JSON（覆蓋就好，Yeep Hub 打開時、視窗回到前面時讀；不輪詢、離線也看得到）：

`%LOCALAPPDATA%\Yeep\status\<id>.json`（Mac：`~/Library/Application Support/Yeep/status/`）

```json
{
  "updated": "2026-12-14T09:30:00",
  "items": [
    {"label": "樣品", "value": "18 片"},
    {"label": "上次備份", "value": "3 天前", "tone": "warn"}
  ],
  "line": "最近一次分析：P038_RT.db（1D）"
}
```

- 還可以加 `"context": {"sample": "P038"}`（v0.8.0）：外掛和 yeep.json 按鈕裡的 `{sample}` 會換成這個值（例如 Magic Tool 現在選的樣品）。
key 用小寫英文、數字、底線，最多 8 個。

- 最多 6 個 `items`；`label` 12 字、`value` 24 字、`line` 80 字，超過截掉。`tone` 可以是 `good`、`warn`、`bad`、`info`。
- 7 天沒更新的會標「舊資料」。
- 寫的時候先寫暫存檔再換名（不會被讀到寫一半的）。Python 範例：

```python
import json, os, time
d = os.path.join(os.environ["LOCALAPPDATA"], "Yeep", "status")
os.makedirs(d, exist_ok=True)
tmp = os.path.join(d, "magictool.json.tmp")
with open(tmp, "w", encoding="utf-8") as f:
    json.dump({"updated": time.strftime("%Y-%m-%dT%H:%M:%S"),
               "items": [{"label": "樣品", "value": "18 片"}]}, f, ensure_ascii=False)
os.replace(tmp, tmp[:-4])
```

使用者可以在卡片「⋯ 更多」隱藏某個軟體的數據（例如分享螢幕時），或在「⋯」關掉全部。

### 正在跑的版本（v0.9.1，可省略）

收更新換了硬碟上的檔案，但軟體開著的還是舊的那一份時，可以在同一個檔加：

```json
"running": {"version": "1.81.23", "pid": 1234}
```

`pid` 是那個軟體自己的程式編號。Yeep Hub 只在這個 pid 還活著、而且版本和硬碟上的不一樣時，在卡片上寫「開著的是 v1.81.23，關掉再打開才會用新的」；
關掉以後檔案還留著也不會誤報。

## 外掛

放在 Yeep Hub 資料夾的 `plugins\`（「⋯」→「外掛…」→「打開外掛資料夾」；「放一個範例」會放一份給你改）。

```json
{
  "yeep_plugin": 1,
  "name": "實驗室連結",
  "about": "一句話說明這個外掛做什麼",
  "for": ["magictool", "lowtempanalysis"],
  "actions": [
    {"label": "儀器預約", "url": "https://…"},
    {"label": "量測資料夾", "open": "D:\\Data"},
    {"label": "SOP", "open": "D:\\Lab\\SOP.pdf"}
  ],
  "status": {"magictool": "D:\\Lab\\magictool_status.json"}
}
```

- `for` 可以是 `"*"`（每個軟體）。
- 外掛的 `open` 要寫**完整路徑**；`status` 指定某個軟體的即時數據從哪個檔讀（格式同上）。
- 每張卡片最多 8 個按鈕。外掛可以在同一個視窗停用。
- **「我的資料夾」**（v0.8.0）：`label`、`open`、`url` 裡可以寫 `{sample}`（或 `{run}`、`{project}`…），
  會換成那個軟體即時數據的 `context`；沒有的話第一次按時問你，之後記住。值只能有字母、數字、底線、點、減號、空白
  （不能有 `/`、`\`、`..`，路徑跑不出去），網址裡的值會先編碼。軟體沒說的時候，問你的小視窗有下拉，可以選最近用過的 5 個。

```json
{"label": "量測資料夾（{sample}）", "open": "D:\\Data\\{sample}"}
```

網站上也有這份說明和每個軟體的 yeep.json 範例：`connect.html`。

## 收更新（擁有者，有開發資料夾的軟體）

收更新可以在軟體資料夾雙擊收更新 bat，也可以從 Yeep Hub 按（Yeep Hub 在新視窗跑同一個 bat，不帶參數，只多一個環境變數 `YEEP_RECEIVE_BY=yeephub`）。
兩邊互相提醒靠開發資料夾的 `.git/yeep-receive.json`（git 不追蹤）。用 Python 的軟體用 yeep-core 的 `receivemark`：

```python
from yeep_core import receivemark as RM
try:
    prev = RM.start(root, version)          # 另一邊正在收 → RM.Busy，印出來就好
except RM.Busy as e:
    print(e); return 1
# … 收更新 … 最後一定要：RM.finish(root, "published" 或 "not_published", version)；沒有東西可收：RM.cancel(root, prev)
```

不用 yeep-core 的（PowerShell 等）照同一個格式寫：
`{"state": "running"|"done", "by": "yeephub"|"folder", "pid": 1234, "version": "1.2.3", "started": 秒, "finished": 秒, "result": "published"|"not_published"}`。
「正在收」只有 pid 還活著、三小時內才算數；寫不了這個檔不能讓收更新失敗。

## 軟體之間（v0.17.0，yeep-core 1.6.0 `yeepmsg`）

軟體之間只互傳「一句話＋幾個名字／編號」，不傳檔案內容、不傳指令或路徑。對方沒開也收得到（放在這台電腦的收件匣，7 天過期）。

- 收件匣：`%LOCALAPPDATA%\Yeep\inbox\<收件的 id>\`（Mac：`~/Library/Application Support/Yeep/inbox`）。用 `yeepmsg.send` 寄、`yeepmsg.take` 拿，不要自己寫檔。
- 種類：`open`（帶資料打開，context 例如 `{"db": "P038_RT", "run": "12"}`、`{"sample": "P038"}`）、`updated`（收更新發佈了新版，`{"version": "2.54.0"}`）、`note`（一句話）、`prefs`。
- **收的人只照自己認得的 key 做、只比對自己已經知道的東西**（例如 LowTempAnalysis 只在下拉清單的資料庫裡找），找不到就說，不能拿訊息去開任意路徑。
- 什麼時候拿：打開時、視窗回到前面時（不要輪詢）。
- `apps.json` 的 `accepts`：這個軟體認得哪幾個 key。Yeep Hub 拿 A 的即時數據 context，和 B 的 `accepts` 對得上，A 的卡片「⋯」就有「用 B 打開（…）」。
  目前：LowTempAnalysis `db, run, folder, sample`；Magic Tool `sample`；Inspectr `db`（只在自己最近開過的 .db 裡找）；
  Notebook Launcher `notebook, sample`（只在自己最近開過的 .ipynb 裡找：名字一樣、或名字裡有那個樣品編號）；
  Daybook `date, sample, tag, view`（v0.43.0：`date` 到那一天、`sample`／`tag` 篩出日誌裡有那個 #標籤 的、`view` 只認 todos／journal／book；
  格式不對的一律不理。它的即時數據只有數字、不給 context，所以不會從 Daybook 帶東西到別的軟體）。
  Magpie、兩個 launcher 不用 yeep-core：照這一節的檔案格式自己讀寫（收件匣的 json、`_apps/<id>.json`），一樣只能比對自己知道的東西。
- 打開時呼叫一次 `yeepmsg.announce("<id>", 版本)`（寫收件匣旁的 `_apps/<id>.json`：認得第幾版的格式）：Yeep Hub 體檢比對 `FORMAT`，對不上就說先更新哪一個。
- AI：Yeep Hub 的 MCP 會把其他軟體 `annotations.readOnlyHint = true` 的工具加上前綴轉過去（LowTempAnalysis 是 `lta__`），**只轉只能看的**；要修改請用那個軟體自己的連線。
- 傳送紀錄：`yeepmsg.log()`，Yeep Hub「動態」→「軟體間」（v0.18.0：「清掉已拿走的」＝`yeepmsg.forget_taken()`；7 天沒人拿的灰掉、寫「過期了」）。
- **共用外觀**（v0.18.0）：Yeep Hub「外觀」→「其他軟體跟著 Yeep Hub 的深色／淺色」打開時寫 `prefs.json`（`yeepmsg.write_prefs`：`theme` light／dark、`font_scale` 0.9～1.3），
  關掉時刪掉（`clear_prefs`）。各軟體打開時、視窗回到前面時 `read_prefs()`（看 mtime，沒變就不重畫）：有就照它（深淺色、字大小），沒有就用自己的設定。
  各軟體自己的外觀設定不會被改掉；不跟了就回到原本的。

## 給 AI

AI 連線（`get_state`、`get_app`）看得到卡片上的即時數據和「自己加的」軟體；另外有 `get_health`（體檢）和 `get_activity`（動態），都只能看。
AI 不能加軟體、不能改外掛、不能改名字或啟動參數。
