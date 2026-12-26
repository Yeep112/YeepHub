# 開發紀錄

新的寫在最上面。每一筆：版本、日期、改了什麼、改哪些檔案、為什麼、還沒做完的、狀態。

## 進行中

（開始做之前在這裡寫一行：哪個對話、做什麼、佔了哪個版本號（`claim/<版本>` 分支）、會改哪些檔案。推 pending 之後搬到下面。）

---

## v0.82.0（2026-12-27）— 網站首頁多「最近多了什麼」｜狀態：已推 pending

- 網站首頁封面牆下面：三十天內更新過的，新的在前三個，各寫一句多了什麼，點了看那一頁（`app.js` 的 `renderLately`；資料是本來就讀的版本資料，不多連一次）。不到兩個就不放。
- `app.js` 也有 `brief`，和桌面版同一套；`tests/lead_cases.json` 兩邊都測。

## v0.81.0（2026-12-27）— 通知直接說這一版多了什麼；收好了接著看多了什麼｜狀態：併進 v0.82.0 一起推

- 藏在背景時的通知以前是「Yeep Hub：檢查更新／可以收：Magic Tool v0.117.0」，要打開來看才知道多了什麼 → 只有一個新版時標題寫「Magic Tool v0.117.0 可以收了」、內容寫多了什麼（好幾版的寫「7 版一起收：…」），點了直接打開「改了什麼」，看完那裡就能收。兩三個以上照舊列名字。
- 收好了：通知寫多了什麼；進度視窗、右邊那一格都多一顆「多了什麼」。

## v0.80.0（2026-12-27）— 版本紀錄一眼看得完；找到哪一版就打開那一版｜狀態：併進 v0.81.0 一起推

- 「版本紀錄 → 已發佈」以前把每個軟體整份說明都列出來（真的說明一條一兩百字，八個軟體要捲十幾頁）→ 每條只寫開頭那句，「看全部」打開那一版的「改了什麼」。
- 指令面板打字找到以前某一版的說明（例如「快速預覽」），以前只跳到那個軟體的卡片，看不到是哪一段 → 直接打開那一版。

## v0.79.0（2026-12-27）— 網站的更新說明也先看得到重點；一個一個收先說一共多久｜狀態：併進 v0.80.0 一起推

- 網站：每個軟體的「改了什麼」和以前的版本，開頭那句粗體、細節在下面（`app.js` 的 `lead`、`said`；和桌面版 `sources.lead` 用同一份例子測）。
- 右邊「一個一個收（4 個，約 48 分鐘）」：先知道一共要多久才好安排。
- 換了新首頁第一次打開的那一句，Yeep Hub 自己一次換了好幾版時多一顆「這次多了什麼」。

## v0.78.0（2026-12-27）— 「改了什麼」有自己的小視窗：先看重點，再看細節｜狀態：併進 v0.79.0 一起推

- 拿真的更新說明（公開 repo 的 release.json）放進示範視窗看：一條一兩百字、Magic Tool 一次七版，塞在右邊 300 像素寬的地方是一整片字，要捲好幾頁。
  - 新檔 `gui_notes.py`（`NotesDialog`）：上面是封面，一版一段，每一條開頭那句是粗的、細節在下面；看完直接按「收更新」。右邊的「改了什麼」「剛換好的」都打開它；詳細裡展開的只寫每條的開頭，旁邊「看全部…」。
  - `sources.brief` 重寫、加 `sources.lead`：括號裡的補充拿掉、冒號前面自己說完了就停、不停在「…時」這種半句話（以前「背景在讀檔、擬合的時候畫圖也不會被拖慢」會縮成「背景在讀檔」，意思不一樣）。
- 沒有記到從哪一版來的（v0.76.0 以前收的、在資料夾收的），從動態裡找上一次成功的那一筆：更新到這一版的第一次打開就看得到這次一起換過來的每一版。
- 小視窗排著的重排，視窗關掉以後不會再跑（以前印一行錯誤）。

## v0.77.0（2026-12-27）— 一次收好幾版時，每一版多了什麼都列得出來｜狀態：併進 v0.78.0 一起推

- 好幾個對話整晚各自疊版本，早上一次收六、七版很平常，但右邊、收更新清單、總結都只寫最新那一版的說明，前面幾版做了什麼看不到。
  - 待收：`sources.pending` 多留 `history`（同一個 release.json，不多連網路；最多 14 版、每版兩句）→ `pending_versions`、`pending_line(pend, latest)`：「6 版一起收：…」，「改了什麼」一版一段。
  - 收完、更新完：`Hub.note_jump` 記從哪一版來的（只存在這台電腦、不給 AI）→ `Hub.whats_new`；總結每個軟體列每一版最重要的那條。
  - 沒有 history 的（Magpie、兩個 launcher）照舊只有最新那一版。
- 「剛換好的」點進去，以前打開的卡片裡根本沒有那一句的下文（使用者的電腦上每個都是開發資料夾，卡片本來就不寫發佈版本的說明）→ 右邊的詳細多一塊「這一版多了什麼」，從那裡點進來直接展開、捲到看得到的地方；回總覽時回到原本捲到的位置。
- 示範資料：Magic Tool、Notebook Launcher 疊三版。
- 隱私：都是公開 repo 的更新說明和這台電腦的版本號；AI 工具的回傳沒有變。

## v0.76.0（2026-12-27）— 用精簡、列表的人也會知道有封面牆；大字和下面列的對得起來｜狀態：已推 pending

- 亂按測試加上照相（每十幾個動作拍一張，拼起來看），看到這幾個：
  - 右邊列著「LowTempAnalysis 打不開」，上面的大字卻寫「都收完了」→ 照真的列了什麼寫（`side_rows`）。
  - 搜尋打「有新版」、一個都沒有時寫「找不到『有新版』」→「軟體都是最新版」；待收、還沒裝一樣（`empty_state`）。那幾行字也改用會照中文規則斷行的（以前「；」跑到行首）。
- 從 v0.65.0 直接更新上來的人：首頁選過精簡、列表的不會自己換成封面牆，也完全沒說 → 問一次「看看封面牆」，看了可以一鍵換回原本那一種。
- 小視窗：旁邊那一欄多寬以前只看第一列，下面的按鈕比較寬時中間的字會被切掉 5 px（排版自我測試在 v0.75.0 的總結抓到）→ 看最寬的那一個（`fit_rows`）。
- 換封面：Windows 上十三個顏色排成 12＋1，最後一個自己一排 → 要換行就每排差不多多（`Flow(share=True)`）。

## v0.75.0（2026-12-27）— 一個一個收：右邊一直看得到全部；總結寫這一版多了什麼｜狀態：併進 v0.76.0 一起推

- 用示範資料把「一個一個收」從頭到尾跑一遍（三個軟體、第二個沒過），每一步拍下來看，修掉看不清楚的：
  - 每收一個右邊就跳去那個軟體的詳細（按鈕都灰的），看不到後面還有誰 → 一直是總覽，寫「接著收這個」「排在第 2 個，會自己接著收」。
  - 沒收成的封面上看不出來 → 「上次沒收成」；右邊那一格以前只有「詳細」，字卻叫你按「看紀錄」→ 直接放「看紀錄」。
  - 總結只有發佈了沒、花多久 → 每個軟體一張小封面、這一版多了什麼；沒收的說明為什麼先停。
- `tests/monkey.py` 加螢幕縮放（125%、150%）、小螢幕、Python 3.9 跑了四十幾輪，抓到一個：第一次使用的視窗開著時換排法，「開啟」按到拆掉的卡片。還原、換封面的視窗有一樣的寫法，一起改。
- 雲端：v0.73.0 的 Mac 沒過，是測試以為螢幕至少 1100 寬（雲端 Mac 只有 1024），改成看要開多大。

## v0.74.0（2026-12-27）— 封面晚上會變；收好了看得出來；README 換新｜狀態：已推 pending

- **晚上的封面**：Magpie 18:00 以後太陽換成月亮、多幾顆星星（桌面版、網站、小圖示都是）。做法寫在規則第 106 條，以後別張封面只要在 SVG 加 `data-night`。
- 收更新完成：封面左上角寫「收好了」（到右邊按「知道了」為止）；右邊「剛換好的」不再重複列同一個軟體。
- 第一次使用：沒裝成的原因寫在那張封面下面，按「再試一次」（主視窗的訊息被這個視窗蓋住，以前看不到）。
- 視窗靠左、靠右貼齊半邊時，記住的位置不會每次打開往裡跑幾格（Windows 視窗外面有一圈看不到的邊）。
- README：最上面放圖，以前每一版的說明收起來。網站的 Yeep Hub 截圖重拍（這邊用示範資料拍的）。

## v0.73.0（2026-12-27）— 主視窗記住大小；第一次使用換成封面；打開更快｜狀態：已推 pending

- **主視窗記住大小、位置、有沒有放到最大**：以前每次打開都是 1100×760。規則第 112 條。放大的螢幕（125%、150%）第一次開也跟著放大。測試 `tests/test_window_place.py`。
- **打開快三成**（這邊量：第一次畫出來 580 → 430 毫秒，比 v0.65.0 的卡片首頁 530 還快）：標題列第一次少算 4 格高，害整面封面畫兩次；現在第一次就排對。
  放大再還原 80 → 20 毫秒（名字多大、幾行，量過的留著）。第一次放到最大：太大就先畫粗的、超過 0.1 秒的先有底色和名字。
- **第一次使用**（`gui_welcome.py`，從 gui_dialogs 搬出來重做）：封面選軟體，安裝的進度走在按鈕上，裝好直接「開啟」；Tallomi 也列（寫「不用裝」）。
- **還原**：每一版寫回去會少掉什麼；**外掛**：空的時候說能做什麼。
- **換行**：「影片」「手機」這些詞不拆成兩行；兩行的說明斷在標點、差不多長（桌面版、網站都是）。規則第 113 條。
- **亂按測試**（`tests/monkey.py`、`tests/test_monkey.py`）：隨機點、拖、右鍵、打字、改大小、換首頁和顏色、開關小視窗，看有沒有例外。第一次跑就抓到兩個從 v0.62.0 就在的：
  1. **拖視窗邊框改大小，停下來以後該重排的都沒做**（卡片、精簡、列表的首頁）：記著的工作有的名字不是字串，`dict(…, **jobs)` 整批失敗。之前「放大縮小會卡、卡片要重新讀取」可能有一部分是這個。
  2. 換首頁、換顏色時，舊畫面排著的動畫、補圖還會跑一次，寫一筆錯誤。現在 `HubWindow._later` 排的工作，元件不在了就不做。
  雲端 Linux 每次跑四小段；改了畫面以後自己多跑幾個種子：`python -m tests.monkey 種子 秒數 wall|fridge|cards owner|user 多幾個軟體`。
- 隱私：主視窗的大小和位置只存在這台電腦，不給 AI、不進設定備份。

## v0.72.0（2026-12-27）— 都收完的時候右邊不再空一大塊；網站可以接著看下一個｜狀態：已推 pending

- **首頁右邊**：都收完時（使用者最常看到的樣子）以前只有三行小字、下面一大塊空的。現在：這七天的長條、「剛換好的」最近三天收好的每一個多了什麼，點一下看全部說明。規則寫在 `docs/rules.md` 第 105 條。
- **打開中**：封面名字上面一條線在跑，看得出有按到（軟體的視窗要幾秒才出現）。
- **冰箱**：最底下那一層沒有桿子，用整個寬度；都是最新的時候 1000×700 從三排小的變兩排大的。
- **網站**：軟體頁面下面接三張別的封面；網址貼到聊天室有預覽圖（`docs/share.png`、`tools/share_image.js`）；手機可以加到主畫面（`manifest.webmanifest`、`icon.svg`）。
- 「這七天」的算法從 gui_dialogs 搬到 `Hub.week_days`，長條是 `gui_preview.WeekBars`；沒成功的那幾種字集中在 `hub_util.FAILED_WORDS`。
- `demo.calm(hub)`：示範「都收完了」的樣子，自我測試、截圖、測試共用。
- 完整測試抓到、一起修掉的：AI 連線那個測試排在「加進 Claude Desktop」後面會不過（暫存的設定檔留著）；單選鈕下面往裡縮的說明，換行寬度沒扣掉縮進去的，窄的視窗右邊被切掉幾格（`_Dialog.fit_rows`）。
- 小視窗：內容放得下就沒有捲軸（以前右邊一直有一條空的灰色軌道）。`looks.clip_text` 改成對半找，長的說明不用一個字一個字量。
- **雲端測試**：v0.70.0 的兩個紅燈——Linux 是測試自己的問題（等圖變清楚的時候視窗剛好重排，把測試設的大小改回去了），Windows Python 3.9 是**超過 20 分鐘被停掉**（測試 954 秒＋自我測試 190 秒）。
  所以：雲端 Windows、Mac 的全部測試裡，排版自我測試只跑一部分（同一個工作的下一步本來就會跑全部組合，`test_the_cloud_runs_every_combination_once` 看著那一步還在）；
  125%、150% 只重跑跟縮放有關的 5 個；時間上限 20 → 35 分鐘。沒有少測任何一種組合。
- 隱私：長條和「剛換好的」只在這台電腦的畫面上，AI 工具、回報、網站都沒有。

## v0.71.0（2026-12-27）— 換封面、AI 連線和動態重做｜狀態：已推 pending

接著 v0.70.0（使用者 12/27 01:10「繼續優化改良直到早上」）。規則寫在 `docs/rules.md` 第 108、111 條。
- **換封面**（`gui_coverpick.py`、`tests/test_cover_pick.py`）：以後會有更多軟體，新加的是自動配的圖樣；現在每個都能自己挑圖樣和顏色，上面馬上看到樣子。也收進設定備份。
- **AI 連線**（`gui_ai.py`，從 gui_dialogs 搬出來用 `_Dialog` 重做）：以前六段小字，看不出現在到底有沒有開。功能沒改：一樣只有使用者能開、一樣的權限三種、一樣給那些東西。
- **動態**：先說這週收好幾個新版，一張「這七天」的長條，每一筆前面是那個軟體的小封面，沒成功的紅字。
  `weekly_lines` 的「收更新」一個軟體寫一項（使用者一天收十幾版，以前一版一項排了十幾行）；後來收成了，前面沒收成的不再提。
- **版本紀錄**：有標題，雲端的結果用顏色分。
- 隱私：沒有多給 AI 或網站任何東西；長條只在這台電腦的畫面上，用的是本來就存著的動態。

## v0.70.0（2026-12-27）— 「詳細」重做、小圖示換成同一組封面、冰箱的樣品變大｜狀態：已推 pending

使用者 12/27 01:10「這個做完後 繼續優化改良直到早上」。自己把每個畫面操作一遍、拍下來看，先改最弱的幾個。規則寫在 `docs/rules.md` 第 111 條。
- **右邊的「詳細」**：以前是把卡片塞進右邊那一塊（縮到看不清楚的截圖、小小一顆「開啟」、同一件事標籤寫一次下面又寫一次）。改成封面、大字、「開啟」一整排（`Card.beside`、`fit_lead`、`gui_preview.CoverArt`；收更新進度、封面牆、冰箱共用 `draw_live`）。
- **小圖示**：`covers.badge`＋`gui_base.app_image`。原本的圖示和首頁的封面是兩套圖，而且只能整數倍縮小，看起來一格一格的。
- **冰箱**：1000×700 的視窗樣品只有 46 像素，現在 72（`fridgeplan.plan` 三種寫溫度的方法都算、挑樣品大的；每一層的名字各算幾行；沒東西的那一層矮一點）。「⋯」移到樣品外面一半，很小的樣品點中間也是「開啟」（以前會打開選單）。
- **換行**：`paint.break_text` 數字和單位不拆、事實整項換行、最後一行不只一個字。
- 右邊的「收下」改寫「收更新」：同一件事到處同一個名字（詳細、小視窗、指令面板本來就是「收更新」）。
- `YeepHub.pyw --shot` 多拍冰箱、詳細、每個小視窗：雲端「截圖」工作在真的 Windows 上拍，Claude 看字型、排版對不對用（印在 log 裡，不放到網站）。
- 完整測試抓到、一起修掉的：`test_view_modes` 沒算到多一種首頁；冰箱點中間偶爾打開選單（就是上面那個）；`Flow` 視窗關掉以後還跑一次排版（終端機印 invalid command name）。`wallcheck.sized` 給測試用：等視窗真的排好再按。
- 隱私：沒有多給任何資料。

## v0.69.0（2026-12-27）— 「換樣子」多一個「冰箱」｜狀態：已推 pending

使用者 12/26 22:40 同意的清單最後一項（三個方向裡的 B，「以後放進換樣子」）。規則寫在 `docs/rules.md` 第 110 條。
- 新 `fridgeplan.py`（每一層多高、每顆多大、底圖要畫什麼；純計算）、`gui_fridge.py`（`Fridge` 繼承 `Wall`：只換排法和畫法，點、選單、鍵盤、右邊那一塊都沿用）。
- `ui["wall_style"]`（"covers"／"fridge"，放進設定備份）；`VIEW_MODES` 多一個，所以「⋯」、設定、指令面板、`Ctrl` 切換都自動有。「換樣子」的預覽圖照現在的狀態畫。
- 哪一層：`WallMixin.fridge_stage`，跟右邊那一塊同一份資料。擁有者五層、一般使用者三層。
- 做的時候改掉的：樣品的四個角露出方形的底（改成真的透明的 PNG）、第二排的樣品懸空（多一片薄板子）、旁邊的桿子擋到字（樣品只放在兩根桿子中間）、窄的視窗溫度壓到桿子（寫在板子下面、桿子裡面）。
- 自我測試多三種冰箱（`wallcheck`）；新 `tests/test_fridge.py`。
- 隱私：和封面牆一樣只有名字和狀態。

## v0.68.0（2026-12-27）— 小視窗先講一個重點、網站換成同一組封面｜狀態：已推 pending

使用者 12/26 22:40 同意的清單第 2、4 項（第 1、3 項是 v0.67.0）。規則寫在 `docs/rules.md` 第 108、109 條。
- **小視窗**：`_Dialog` 多 `hero`（大數字＋一句話）、`fold`（點整列打開、重新整理後維持）；體檢、收更新清單、收更新前檢查、一個一個收的結果都改用。其他小視窗的標題放大（h1）。
  - 體檢：要你看的 → 「有空的時候」（沒壞但有按鈕的，例如搬家檔）→ 「看細節」（正常的、收更新紀錄、整理空間、讓 Claude 讀畫面停頓）。`Hub.health_ok`、`health` 的內容沒改，AI 看得到的一樣。
  - 收更新清單：每一列多「這版多了什麼」（`sources.pending_line`，v0.67.0 就有的資料），雲端狀態前面寫「雲端：」。
  - 新 `gui_progress.py` 的 `ReceiveProgress`（繼承 `LogDialog`）：封面、還要多久、在做什麼；紀錄收著。跑完換成「收好了」或「沒有發佈＋原因＋下一步」，沒發佈的多一顆「複製給 Claude」。`win.call_me`＝收完一定跳通知。
  - `ThinBar` 從 gui_wall 搬到 gui_base。`estimate.fmt_range` 單位一樣只寫一次。
- **網站**：首頁封面牆、軟體頁面上面是封面橫幅（`app.js` 的 `renderAll`／`renderCover`／`renderCard`／`spans`，`style.css` 重寫）；「我想…」那排按鈕拿掉，改成搜尋認得（`matches` 看 `hub.wants`）。
  新 `docs/covers/index.json`（`cover_preview.py --index` 產生）、`docs/covers/yeephub.svg`（Yeep Hub 自己的封面）；`sw.js` v19 把封面全部先存。「試兩週」「接上 Yeep Hub」兩頁只換顏色和圓角，內容沒動。
  做的時候抓到的：手機搜尋時第一排被擠成 0 高（`grid-template-rows: auto` 只能用在有介紹那一塊時）；圓角邊露出一條別的顏色；標題「打開」被拆成兩行（`word-break: keep-all`）。
- 測試：新 `tests/test_small_windows.py`；`tests/site.test.js` 多封面、排滿（1～60 個）、離線、搜尋想做的事；`tests/site_shots.js` 改成量手機、平板、電腦、深色、47 個軟體。
- 隱私：沒有多給任何人、任何地方資料；沒有多連網路（網站多讀自己的 `covers/`）。
- **接著要做**：「換樣子」加冰箱（同一份清單，使用者選「以後放進換樣子」）。

## v0.67.0（2026-12-27）— 首頁換成「封面牆」、換樣子有預覽圖、待收的寫「這版多了什麼」｜狀態：已推 pending

使用者 12/26 22:25「我感覺所有介面都可以繼續美化創新 現在太單調了」→ 給了三個方向的設計稿（封面牆、冰箱、書桌，設計稿在 claude.ai，不在 repo）→ 22:40「好 就這樣做 並且未來會有更多軟體喔」。
照當時說好的順序：**先把封面牆做成首頁**，之後冰箱加進「換樣子」；小視窗、網站接著做。
- **封面牆**（`docs/rules.md` 第 105～107 條）：新 `covers.py`（小 SVG → 圖，純 Python 自己算反鋸齒，650×430 一張約 10 毫秒）、`wallplan.py`（排法）、`gui_wall.py`（Wall、Side）、`gui_win_wall.py`（WallMixin）、
  `gui_preview.py`（預覽圖，從 gui_dialogs 拆出來）、`wallcheck.py`（畫在 Canvas 上的字 layoutcheck 看不到，另外量）、`docs/covers/`（7 張封面＋10 種自動圖樣，都是自己畫的）、`tools/cover_preview.py`。
  每個軟體照舊有一張 `Card`，更新、收更新、AI 連線的程式沒有動。
- **以後的軟體**：沒有封面檔就照 id 和顏色配一種圖樣；yeep.json 多一個可以不寫的 `cover`；`tools/add_app.py` 會先做一張。47 個軟體、560×420～4K、100～200% 都量過。
- **換樣子**（以前叫「外觀」）：首頁四種＋顏色五種，都用使用者自己的軟體畫縮小圖。`ui["home"]` 沒選過的人是封面牆；以前自己換成精簡、列表的照舊。第一次換過來上面說一聲，旁邊有「換回卡片」。
- **待收的那一句**：`sources.pending` 多帶 `notes`（那一版 release.json 的更新說明，本來就有下載那個檔，沒有多連網路）；卡片和右邊改用 `pending_said`／`pending_line`，開發紀錄只在「版本紀錄 → 待收」。
- **按鈕全部變平的**（`Btn.plain`，只有首頁是封面牆時）；標題列一排，窄的時候先收「換樣子」「AI 連線」「檢查」（「⋯」裡都有）。
- 順的部分：從小視窗放大時先決定右邊那一塊在不在、封面只排一次；大張的先畫低解析度、再一小步一小步換清楚的（`covers.steps`）；右邊只重做有變的那一格。
  這台測試機 4K 200% 最大化：第一次 1.0 秒 → 0.45 秒，再來 0.2 秒，還原 0.09 秒（以前的卡片首頁 0.25、0.07）。
- 使用者自己的 GIF：封面牆上滑鼠移上去才動（以前卡片那種做法每一格都放大存著，大封面要上百 MB）。
- 順便修的：「疊了幾版」扣掉已經發佈的（`pending_stack` 多 `latest`）；AI 連線的 `get_pending_summary` 在雲端還在跑時不再寫「可以收」，並寫幾點看的。
- 隱私：封面和右邊只有名字、狀態、「多久前用過」「上次做到哪」（以前「今天」那一列就有，只在自己的畫面上）；即時數據只在點開的卡片裡（`tests/test_wall.py` 會擋）。沒有多給 AI、網站、別的軟體任何東西；網站的截圖是假資料。
- 測試：新 `tests/test_covers.py`、`test_wallplan.py`、`test_wall.py`；排版自我測試多封面牆那一輪。示範資料預設還是卡片首頁，舊的測試照舊測卡片；用 `YEEPHUB_DEMO_HOME=wall` 把全部測試跑過一遍找當掉的，沒有。
- **第二次推**（00:35，同一版）：雲端第一次有三台沒過，查到的原因和改法：
  1. 小螢幕（雲端 Mac、Windows 是 1024 寬）放大 125%／150% 時，看完一個軟體的詳細回到的是「N 個更新」那一塊，不是封面；而且那一塊蓋著時打字搜尋，看不到找到什麼。
     兩個都是真的問題（視窗很窄的人也會遇到）→ `_side_was`：從哪裡打開就回哪裡；`_picked_was`：開始找或選分類就讓封面出來。
  2. 提醒那一條的字少算了 Label 自己的邊 4 像素 → `fit` 多留 8。
  3. 測試「放大再還原」在小螢幕放不大 → 改成縮小再還原。
  另外三個讓自我測試不受那台電腦影響：換大小後等它真的變好（`wallcheck._sized`）、不要發現「螢幕其實是 100%」又排回去（`dpi_finder`，以前 Windows 上的 125%／150% 其實沒量到）、滑鼠剛好停在測試視窗上浮出來的說明不算（`hide_tip`）。
- **接著要做**（使用者同意的同一份清單）：小視窗換成一樣的樣子（收更新進度、體檢先講一個重點，細節收起來）、網站換成同一組封面、「換樣子」加冰箱。

## v0.66.0（2026-12-26）— 體檢提醒搬家檔｜狀態：已推 pending（v0.65.0 使用者 22:05 收了）

使用者 21:50「都做」（兩件：這個，和兩個 launcher 的收更新接上「舊版檢查新版」）。
- `Hub._move_row`：沒做過／超過 183 天沒確認／正常，三種字；`health_ok` 的一行（`button` 是新的欄位）。還原時每一個都對 → 記 `move_checked`。兩個日期都不進設定備份、不給 AI。
- **「收更新訊息衝突」（使用者 22:02 的截圖）**：同一個畫面有四種字互相矛盾，都查到原因：
  1. Magic Tool、Daybook 的雲端早就過了，卡片還寫「還在跑」：待收的那一版只跟 20 分鐘（`QUICK_WATCH_S`），那兩個要跑 25 分鐘以上，之後就沒有人再查。改 90 分鐘；超過 15 分鐘沒查的寫「21:42 看的時候還在跑」。
  2. 正在收 Yeep Hub、LowTempAnalysis 的雲端也還在跑，上面卻說「現在可以收 LowTempAnalysis」：`_runner_tick` 只看 runner 停了沒。加 `_not_yet`；開始收別的就先拿掉那條，收完再提醒（`_hide_ready`）。
  3. 「收更新沒有發佈」是上一版 v2.163.0 的，待收的已經是 v2.164.0：寫上版本，換了版本就拿掉（`fail_ver`、`drop_old_fail`）。
  4. 動態島寫「_warnings.warn(self.warn_message, ResourceWarning)」：收更新印的最後一行原樣照抄。`plain_progress` 換成「第 3／4 步，測試中」。
  另外標題前面多一個「：」（`worklog_points`）。
- 不碰私鑰、不讀搬家檔。測試在 `tests/test_moving.py`。
- Inspectr v1.6.4、Notebook Launcher v1.3.3 的 pending 各多一筆（版本號不變，只改開發用的檔）：`tools/gate_check.py`，寫在它們的 worklog。有收更新的軟體現在都接上了（Tallomi 的跟下一版發佈）。

## v0.65.0（2026-12-26）— 準備換電腦、從搬家檔還原（發佈私鑰的加密搬家檔）｜狀態：已推 pending（接在還沒收的 v0.64.0 後面，一起收）

使用者 21:05：「我以後可能升級電腦硬碟或是換新的電腦 到時候我在新的電腦 可能經過手機驗證之類的繼續讓我能用擁有者介面（並且手機可能也會換）」。
- 隱私：說明了哪些資料、到哪裡、誰看得到、不碰隱私的做法，21:09 使用者兩次明確同意（「就這麼做」「同意」）。只做同意的那一件；範圍寫在 `docs/rules.md` 第 104 條。
- 做法：檔案（隨身碟）＋密語（手機的密碼 App＋紙本）。沒有選簡訊驗證（要伺服器、要錢、門號會被盜用）、只用 GitHub 登入（帳號被盜就變成擁有者）、手機當唯一的鑰匙（一起壞就救不回來）。
- 新：`yeephub/moving.py`、`MoveDialog`／`RestoreDialog`、`hide_from_capture`、`Hub.move_make`／`move_restore`、`tests/test_moving.py`（19 個，編的金鑰）。`tools/gate.json` 的 watch 加 `moving.py`（所以收這一版會問一次）。
- `docs/交接.md`：帳本的位置寫錯（寫在程式資料夾，其實預設在 `%APPDATA%\Pennyworth`；照舊的說明搬會漏掉帳本），改正；代發的人會看到擁有者畫面那句過時了，改正。
- 還沒做完：沒有在真的兩台電腦之間試過。使用者近期不換電腦，但建議他現在就做一份。

## v0.64.0（2026-12-26）— 擁有者的畫面要發佈私鑰驗證得過才有；「擁有者和使用者分開」寫進共用規則｜狀態：已推 pending（接在 v0.63.0 後面）

使用者 19:13：「確保 我現在的電腦以及手機使用的軟體都是擁有者模式 分享出去的軟體都是使用者介面 並且 防止任何人或事 AI 通過使用者介面回溯我的擁有者模式 告訴我建議方式 並且寫入所有 repo」。
- 查到的（看程式）：Tallomi 認私人設定檔、LowTempAnalysis 認私鑰，都可以；**Yeep Hub 只看開發資料夾**（公開 repo 下載下來放一樣的位置就是）；
  **Magic Tool 的 `magic/ai/spec.py` `is_owner` 只看 `.git`**（別人 clone 下來，他的 AI 就能操作他自己的 Magic Tool；碰不到使用者的東西）。Magpie、Daybook、兩個 launcher 沒有擁有者畫面。
- 改：`owner.this_is_owner`、`Hub.owner_unproven`／`owner_check`、`health_ok` 一行；`tests/test_owner_only.py`（新）。使用者的電腦已確認金鑰驗證得過，畫面不變。
- 共用規則（隱私那一節）加「擁有者和使用者分開」，放到每個 repo。
- 後來做完的（使用者 19:51「做」、20:33「都做」）：Magic Tool v0.113.0 認和 LowTempAnalysis 同一把金鑰；Tallomi 的寫在私人 repo 的 worklog，跟它的下一版一起發佈，
  也接上了「舊版檢查新版」（yeep-core 1.16.0 `approve_files`；兩個 launcher 的收更新是 PowerShell，還沒接）。
- `tools/check_keys.py`（新，雲端測試跑）：公鑰現在寫在三個地方，漏改一個就會把擁有者當成一般使用者，所以比對。只加檢查，軟體沒有改，版本號不變。

## v0.63.0（2026-12-26）— 「讓 Claude 讀畫面停頓」的開關和說明，預設關｜狀態：已推 pending（接在 v0.62.0 後面）

使用者 00:18 問「給你權限觀看的話可以解決卡頓問題嗎」。說明兩次（哪些資料、到哪裡、誰看得到、不碰隱私的做法是按「複製」），
00:19 使用者明確說「可以先加 我之後再自行決定要不要打開 裡面指導我怎麼開啟這個功能」。只做同意的那一件：看螢幕沒有做。
- `hub_health.py` `stall_share_until`／`set_stall_share`／`stalls_for_ai`；`ai/tools.py` `get_stalls`（沒開只說沒開）；
  `gui_dialogs.py` `StallShareDialog`（說明＋開關＋Claude 讀過幾次）；體檢底下、「⋯」→「進階」、設定（AI 分頁）三個地方進得去。
- 開關存在 `ui.stalls_ai_until`（到什麼時候），不放進設定備份；時鐘不合理就當作關。AI 連線的「最近 AI 做了什麼」也會寫。
- 測試：`tests/test_stalls.py` 的 `ShareTest`、`ShareDialogTest`；`docs/隱私.md`、`docs/rules.md` 第 102 條。
- 還沒做完：沒有。拿到使用者電腦上真的紀錄之後，才知道 v0.62.0 之後還有哪裡會停。

## v0.62.0（2026-12-25）— 只差幾個字的卡片不重做、改大小時排好了才換過去｜狀態：已推 pending（接在 v0.61.0 後面）

使用者 22:55：「你要想的是怎麼處理頁面刷新造成卡片需要重新載入或是頁面放大縮小時造成的卡頓」。
在雲端的真 Windows 上量（示範資料、1920×1080；另一個程式連續截圖，數中間有幾張不一樣的畫面）。Linux 上看不出來：那裡最長一段才 60 ms。
- 原因：(1) 雲端跑到第幾項換一個字，那張就整張重做；切回視窗時數據有變的也是；每 10 分鐘全部一起重做（卡片上有「幾分鐘前」）。
  (2) 改大小停下來時，上面那一排磚全部拆掉重做（65 個小元件），卡片分好幾輪換行、對齊。(3) Windows 上每個小元件是一個視窗，中間的半成品全都畫出來。
- 做法：`Card.hard_view`／`patch`／`pend_line`／`data_line`（改字）、`HubWindow.still`／`_flush_layout`／`_width_tick`（一輪做完）、
  `_dock_refit`（磚留著）、`stillpaint.py`（新：先不畫、蓋著剛剛的畫面，畫好才拿掉）、`Flow` 沒動的不重放、`_switch_view`（以前每張畫兩次）。
- 量到（同一台、前後各一次）：最大化中間的半成品 5～8 張 → 0（最大化、還原各 12 次都是舊的直接換新的）；
  只有雲端狀態變：重做 7 張 → 只重做能不能收真的變了的 3 張，170～330 → 60～110 ms；換精簡 490～720 → 100～200 ms、換回卡片 480～730 → 240～370 ms。
  最大化到排好的時間差不多（220～560 → 140～300 ms），但中間集中成一段約 0.1～0.2 秒（以前分成很多小段、看得到半成品）；這一段滑鼠會等一下。
- 蓋著的那張是自己視窗的樣子，只在記憶體、不到半秒就丟掉，不存檔、不給 AI。剛好放在主視窗上面一層：開著的小視窗、別的軟體不會被蓋到。
- 踩到的：放的層次一開始不對（主視窗是最上層時跑到後面，疊影又出現）；數字變寬時旁邊那格沒讓開（要等它算好寬度，`Flow.queue_reflow`）。
- 測試：`tests/test_smooth.py`（新，14 項；改字之後要和整張重做一模一樣）；`tests/test_resize.py` 一項改成「停下來當場做完」。
- 還沒做完：換外觀（`rebuild`）沒有用這一套，還是分批畫。標題列在窄視窗會變高變矮（v0.61.0 記的）還沒動。
  量測用的暫時分支 `claude/perf-62`（量完就沒用了；Claude 在雲端刪不了的話請使用者刪）。

## v0.61.0（2026-12-25）— 精簡一格一格、一張卡片只展開一件事、數字只說一次、畫面停頓自己記｜狀態：已推 pending（接在 v0.60.0 後面）

使用者 11:30 要我當資深工程師評估（v0.59.0、示範資料、實際操作和量測），11:42「1～7都做」。量到的：預設視窗 1100×760 擁有者，卡片排法要捲 4.2 個畫面、精簡 4.9 個（只排一欄）、
第一張卡片上面 295 px、一張擁有者的卡片 650 px、最多 8 個可以按的地方。
1. 精簡變成一格一格：`Card.is_tile`／`tile_open`／`toggle_tile`／`_tile_click`／`tile_btn`、`Btn.min_w`、`MIN_ROW` 320、`groups()` 精簡時不分組（`GROUP_FLAT`）、`_line_up` 藏起來的說明不留位置。
   量到：1100×760 排三欄、每格 138 px、8 個軟體共 633 px，一個畫面（727 px）看完。
2. `all_fit`／`ROW_FIT`／`dock_rows`：一個畫面放得下就不畫「今天」。`Island.quiet`／`hide`：膠囊沒有新的話就不畫，只在視窗夠寬時（`beside`：不管之後要說什麼都放得進搜尋框右邊；高度照留）。
   窄的視窗照舊畫：中間試過一律不畫，雲端 Linux 抓到有事要說時搜尋框和標題列會變，改回來。「收更新 N」的「幾個要修」搬到提示。
3. `Card.one_block`／`after_owner`／`other_update_text`：有新版又有待收時「有新版」縮成一句話（版本、下載多大、多久；已經下載好在等的照樣說）＋「更新」，
   「稍後再提醒」「先不要這一版」搬到「更多」（`update_folded`；「暫停更新 1 週」本來就在）；`WHAT_OPEN`；資料夾的路徑搬到 `more_items`。
   量到（1100×760、擁有者、真的字型）：卡片 481～622 px（原本最高 650）、一張最多 7 個可以按的（原本 8）、卡片排法 3.6 個畫面（原本 4.2）。
   **和我提的不一樣**：我寫「收得了就留收更新，不然留更新」。做的是擁有者的卡片待收那一塊一律照舊（收不了的原因和「複製給那個對話」要一直看得到，第 77 條；6 個測試擋下來的），縮的一律是「有新版」。
   精簡、列表的那一顆按鈕才是「收得了就收更新，不然更新」（`main_action`）。
4. 「開啟」不給軟體的顏色。上面那一列的磚、圖示、卡片上緣照舊用軟體的顏色。
5. `Tip.show(delay=, above=)`、`Card.TIP_WAIT_MS`。
6. `stalls.py`（新）、`HubWindow.stalls_start`／`stalls_pause`、`hub_health.note_stall`／`stall_stats`／`stall_text`／`clear_stalls`、`health_ok()` 多一行、`HealthDialog` 的「複製」「清掉」。
   只記程式裡的動作名稱、次數、最久毫秒；視窗在前面才跑。**讓 AI 連線讀這份紀錄：因為涉及隱私，沒有做**（「1～7都做」不算同意；回報時問第一次）。
   技術上擋得住的那部分有測試（`tests/test_stalls.py::test_nothing_leaves_unless_the_user_copies_it`），寫進 `docs/隱私.md`；`state.json` 沒有加密這件事也寫在「擋不住的」。
7. `palette_sample_items` 最後一列「全部打開」、`handoff_all`。
- 沒有新的連網、沒有叫別的程式（`updategate` 不會問）；`functools` 是標準函式庫。
- 測試：`tests/test_compact.py`（14）、`tests/test_stalls.py`（15）新；改了 `test_receive_status`、`test_view`、`test_cards_open`、`test_gui`、`test_plain_user`（路徑改到「更多」裡看）、`test_home`。資料都是示範的。
  `tests/test_steady.py` 的 setUp 改成等畫面排好才開始量（以前只等 8 輪，這版碰到一次）。
- **放大的螢幕（125%、150%）收更新時卡片會跳**：追上面那個才發現的。排版自我測試跑完沒有把 Tk 的縮放設回去（整個行程共用），排在它後面的測試其實都在 125% 跑，
  排在前面的（`test_busy_pc`）只在 100% 測過。直接用 125%、150% 跑：v0.60.0 各有一種會跳（列表裡剛收完、列表裡開始收），這版中途因為「▾ 這版改了什麼」比「▾ 3 個重點」長又多了三種。
  修：`WHAT_OPEN` 改短成「▾ 改了什麼」；收的時候待收那一塊用 `pend_h` 撐著不變矮；列表的「收更新」收的時候寬度不變、進度寫成「收 3/4」（先留寬度的做法在 150%、560 寬會把「開啟」擠到被切掉，排版自我測試擋下來的）；`gui.tk_scaling`、`selftest` 測完設回去；
  `tests/test_busy_pc.py` 加 `Scaled125Test`、`Scaled150Test`（同樣的測試各再跑一次）。
  16:30 整套再跑又抓到兩種（單獨跑會過、接在別的測試後面才倒，所以前一輪漏掉）：125% 列表剛收完，標籤「✓ v… 收更新完成」比「待收 v…」寬 200 px，
  標籤那一排被擠到名字下面、整列多 31 px → 列表、精簡的那顆標籤改成一樣寬的綠色「已收 v…」（`finished_text(chip=True)`）；
  150% 精簡剛收完，「收更新」不見、按鈕從兩排變一排、整列矮 50 px → 那一分鐘照原本的高度撐著（`measure_actions`／`act_h`）。
  `test_finished_in_list_and_when_a_newer_one_waits` 改成列表、精簡都測，收的中途也量一次。現在 100%、125%、150% 三種排法都不動（整個檔連跑三次）。
- 第二次推（9d1ad46）雲端又沒過，三件：(1) Windows 100% 一按收更新卡片高 33 px：撐高度用的是「重畫前那一塊多高」（`pend_h`），
  中間「先看看網路…」那一下 Windows 上那一塊比較高，就照高的撐了 → 改用按下去那一刻量的（`Card.hold_h`，`start_receive` 量、收完歸零）。
  (2) Windows 上放大的測試整個壞掉：`check_dpi` 查到螢幕真的是 96 DPI，把視窗重排回 100%、卡片全換新的 → 那幾個測試把 `window_dpi` 換掉。
  (3) 兩個測試自己寫得太死：窄視窗的膠囊在搜尋框右邊還是自己一列每台電腦不一樣（不比位置了）；小螢幕上「視窗變矮」那一步（`ROW_FIT` 換成很高）。
- 第一次推（05eef32）雲端沒過：Windows、Mac 的螢幕開不到 1100 寬（只排兩欄，`roomy()`：那裡不比像素）、Linux 是窄視窗膠囊那件事。修好後第二個 commit 接在後面。
- 本機：完整 732 個（Python 3.9）、輕量 460 個、結構和隱私文件（Python 3.12）、網站 25 個，都過。
- 還沒做完：窄的視窗（大約 690 px 以下）標題列多高跟著膠囊那句話的長短變（短的放搜尋框右邊、長的自己一列）：
  560 寬量到 186 ↔ 144 px，短的話出現時整頁會跳 42 px。這是 v0.50.0 就有的，這版沒有動。
  清單第 8（共用設計表）、9（一天最多推一版）使用者沒選。卡片排法還是要捲 3.6 個畫面（這版只把每張變矮一點；截圖佔最多）。Tallomi 卡片「這個月記了幾筆」還在等使用者確認（涉及隱私，沒有做）。

## v0.60.0（2026-12-25，Daybook 對話）— 收更新時由現在這一版檢查新版｜狀態：已推 pending（接在 v0.59.0 後面）

使用者 00:43～00:50 要「舊版檢查新版」，所有軟體和以後的新軟體都要有；11:30 貼回清單第 4 項。原因：軟體和檢查都是 AI 寫的，同一次更新可以兩個一起改。
- `tools/receive.py` `approve`（雲端測試通過之後、套用之前）→ `yeep_core/updategate.py`（yeep-core 1.15.0）；保護清單 `tools/gate.json`；規則在 `CLAUDE.md`「更新不能自己放寬保護」。
- 背景收的時候跳視窗問，**Yeep Hub 自己的程式不用改**：收更新程式自己開視窗、等回答，再接著收完；回答 N 印「✗ 已取消」，卡片照舊認得。
- `tools/add_app.py`：新軟體沒有 `tools/gate.json` 就列在「還要做」。
- 用過去 12 版重跑過：大多不會問。這一版自己是舊的收更新程式收的，下一版開始才會檢查。
- 測試：`tests/test_receive.py` 兩項。

## v0.59.0（2026-12-25）— 沒收成的原因看後面那句、給 AI 的先遮路徑和使用者名稱、docs/隱私.md｜狀態：已推 pending

使用者 01:48「繼續整理」（回上一版的清單 4 項）。
1. `receivelog.diagnose`：雲端那兩種原因（`PASSING`）是中途就會印的，後面有別的結論用後面的（`_conclusion`）。關鍵字補各軟體真的印的寫法（「雲端測試：沒有通過」「沒有全部通過」「一直沒有雲端測試紀錄」「讀不到雲端測試」）。
   起因：Magic Tool 00:04 最後是「雲端測試：沒有通過：Mac」，卡片寫「還沒跑完」。
   順便修：`receive_fail` 遇到雲端的原因、而雲端現在已經過了 → 不算。不然同一個版本號重推（v0.108.0 就是）改判成 cloud_fail 之後會被 `FAIL_BLOCKS` 一直擋著。
2. `scrub.py`（新）：`tools._text`、`bridge`、`mcp_server` 的錯誤、`for_claude`、`ask_text`、`report_text`。
3. `get_app` 的 `history` 參數、`older_versions`；`release_notes` 最多 12 條。
4. `docs/隱私.md`、`tests/test_exits.py`（連網的檔案、網址要登記；`net.py` 不能上傳）、`tests/test_privacy_doc.py`（每一條都要有測試）。
- 第 2、3 項都是少給，沒有多給任何資料。測試的名字、路徑、信箱都是編的；沒有讀使用者的紀錄（紀錄的寫法照上一輪收更新那幾行，路徑換掉）。
- 還沒做完：其他軟體的 `docs/隱私.md`；轉給 LowTempAnalysis、Magic Tool 的回答沒有遮（寫在文件的「擋不住的」）；Tallomi 卡片「這個月記了幾筆」還在等使用者確認（涉及隱私，沒有做）。

## v0.58.0（2026-12-25）— 收完也不多一行、隱私規則加「規則和詢問不算保障」｜狀態：已推 pending

使用者 00:53 貼回清單 1、2。
1. 收完寫在原本「待收」的位置：`Card.finished`／`finished_text`／`draw_finished`／`measure_pend`，`HubWindow.recv_done`／`show_finished`／`_finished_tick`／`clear_finished`。沒有輪詢，只有收完後排一次。
2. 共用的隱私規則（`CLAUDE.md` 那一節）加上 Daybook 的四行，一字不差，Daybook 不用改；用 `--write` 放到其他 repo。
   `tools/privacy_rule.py`：以前整節換掉，會把別的軟體多寫的刪掉。現在分「舊寫法」和「多寫的」（`_diff`、`merge`、`extras`），多寫的留著、只提醒。`check_github`／`check_private` 回傳多一格「怎麼做」。
- 測試：`tests/test_busy_pc.py`、`tests/test_privacy_rule.py`，資料都是編的。
- 還沒做完：各軟體自己的 `docs/隱私.md`（擋得住的／擋不住的）只有 Daybook 有；Tallomi 卡片「這個月記了幾筆」還在等使用者確認（涉及隱私，沒有做）。

## v0.57.0（2026-12-24）— 收更新開始時卡片不變高、電腦在跑別的測試先提醒、說明改白話｜狀態：已推 pending

使用者 23:24 貼回清單 4 項。
1. 收更新開始時不多一行：`Card.receiving_text`／`show_receiving`／`recv_pct`／`recv_step`，`HubWindow._recv_note`；精簡排法的上緣那條改成疊在卡片上（以前多 4 px）；列表排法收的時候不展開。窄的卡片「重點」的位置讓給「看進度」。
   順便修：右上角的狀態變長時被搜尋框蓋住左半邊（使用者 22:35 的截圖看得到）→ `looks.Island.room`。
2. `procs.tests_running`（Windows `tasklist` 只問 Runner.Worker.exe）、`BusyPcDialog`、`ReceiveMixin.ask_busy_pc`／`wait_for_tests`／`tests_finished`；一次收好幾個也會先看。
3. `docs/apps.json` 四個軟體的 `description` 改白話，專有名詞放到最後一句（搜尋得到）。`yeep.json` 不比 `description`，不用改別的 repo。
4. `tests/helpers.until`，改了 18 個「固定等不到 2 秒就檢查」的地方；留下的固定等都是確認「沒有發生」。
- 測試：`tests/test_busy_pc.py`，資料都是示範的。
  前兩次推的雲端沒過（Windows、Mac）：真的有問題，不是測試不穩——卡片下面的訊息一消失，隔壁那張就突然變矮 100 多 px。
  `even_rows` 改看 `Card.own_height`（不算那行訊息），卡片高度晚一點才變時（按鈕後來才換行）也再看一次；
  還沒畫出來的字離左邊多遠改成一層一層算（`Card._left_of`，以前用猜的，差 1～17 px，長一點的路徑有時多一行）。用真的中文字型量過 900～1900 寬、有沒有舊訊息，共 42 種：全部一格都不動。
- 還沒做完：收完的那一刻，「待收」那一塊消失、換成「收更新完成」，那張卡片還是會變矮；Tallomi 卡片「這個月記了幾筆」還在等使用者確認（涉及隱私，沒有做）。

## v0.56.0（2026-12-24）— 重新整理、按「開啟」時不再整頁重畫｜狀態：已推 pending

使用者 22:13 傳影片（在 Yeep Hub 按 LowTempAnalysis 的「開啟」、再收 Yeep Hub），22:16「並且頁面刷新的時候會卡頓」，22:26「所有卡片都會重劃的樣子 所以才會卡頓」。
- 影片裡：按「開啟」後啟動磚整排消失 → 色塊 → 一個一個回來，卡片多一行「已在背景打開…」把整頁往下推，約 1.7 秒才畫好。原因：一次點擊把磚重做三次、那張卡片重做三次，排版先把每一組藏起來再放回去。
- 量的結果（示範資料 8 個軟體，重做的元件數）：按「開啟」289 → 0，6 秒後 119 → 0；沒有變的重新整理 317 → 0；雲端測試跑完 317 → 42（只有那一張），移動的卡片 4 → 0。
- 改的地方：`Card.refresh_if_changed`／`show_opening`、`HubWindow.card_sig`（多放會影響卡片的東西、不看查詢時間）、`draw_dock` 的 `_dock_sig`／`_dock_touch`、`DockTile.set_sub`、`draw_filters`、`_layout`、`even_rows`（高度剛變時再看一次）、`gui_cards.ci_short`、`estimate.typical`。
- 測試：`tests/test_steady.py`。
- 影片裡的 LowTempAnalysis：從按下去到能用約 14 秒，中間先出現黑白的空視窗、介面一塊一塊長出來，接著跳兩個小視窗。這是 LowTempAnalysis 自己的，沒有在這裡改，請使用者貼到那個對話。
- 22:35 使用者：「tallomi那邊不要顯示個人隱私 可以顯示這個月記了幾筆帳這樣如何」→ `status.for_screen`：金額一律不顯示，Tallomi 只留「上次備份」（`SHOW_ONLY`）。**記了幾筆還沒做：涉及隱私，等使用者確認兩次**。
  Tallomi 寫的那個小檔裡還有結餘，要 Tallomi 自己不寫才算完全拿掉（記在 `tallomi-dev` 的 worklog）。
- 還沒做完：真的 Windows 上順多少要使用者收了才知道；收更新開始時那張卡片還是會多一行（只影響它下面的）。

## v0.55.0（2026-12-24）— 沒有功能改變的可以晚點收、電腦忙不擋、檢查每個 repo 的隱私規則｜狀態：已推 pending（接在 v0.54.0 後面）

使用者 21:24 從清單挑了 3 項。
- **沒有功能改變，可以晚點收**：看各 repo worklog 的標題有沒有「（只改規則）」，還沒發佈的每一版都有才算。`sources.worklog_versions`／`rules_only`、`gui_base.wants_receive`；卡片、清單、數字、通知、狀態點、AI 的說明。
  `tools/check_receive.py` 用 GitHub compare 看是不是真的只有規則和版本號（`receivecheck.quiet_note`；Yeep Hub 本身不多查）。Magpie v0.6.4 是第一個。
- **電腦忙**：2026-12-24 19:17 Magic Tool v0.105.0 只有「介面流暢度」沒過，電腦慢 5.4 倍（同時在跑 Tallomi 的 runner），卡片卻說「再收也會一樣」、不給按。`receivelog.pc_busy`；連續 2 次改說重新開機。
  只有會印「電腦這次比平常慢 N 倍」的軟體看得出來，現在是 Magic Tool；LowTempAnalysis、Tallomi 沒有印這一行。
- **隱私規則**：`tools/privacy_rule.py --github`（雲端測試、`check_receive.py`）、`--private`（`tools/prepush.py`）。只提醒不擋。
- 測試：`tests/test_rules_only.py`、`tests/test_privacy_rule.py`，資料都是編的。這一輪沒有讀使用者電腦上的卡片內容（只看收更新紀錄的版本和結果）。

## v0.54.0（2026-12-24）— AI 連線只給版本和更新狀態｜狀態：已推 pending

使用者 20:37：「把 yeephub 那邊 AI 連線改成不給卡片上的個人數字，只留版本和更新狀態。你自己在畫面上看到的卡片不變」「務必守住我的隱私」。
- 起因：Claude 查「哪些可以收」時，`get_state` 的回答裡夾著 Tallomi 卡片的本月結餘和最近一筆的時間。
- `yeephub/ai/tools.py`：拿掉 `card_data`、`last_opened`、`this_week`、`focus_mode`、`status_line`；動態只給更新類的；開啟紀錄只有沒開起來時才給；卡片上的「啟動參數」不給。Yeep Hub 沒開時（離線讀）也一樣。
- `tests/test_ai_privacy.py`（新）：把記號放進每個可能露出來的地方，每個只看的工具都叫一次；`get_state` 的欄位用清單比對，多一個就擋。
- 沒有動：轉給 LowTempAnalysis、Magic Tool 的只看工具（要請 Claude 看量測資料時會用到）；規則寫明沒有請就不要用。
- 其他檔案：`hub.py`（`open_failed`）、`CLAUDE.md` 第 24 條、`docs/rules.md` 第 93 條。
- 還沒收之前，舊版的 Yeep Hub 還是會給：各對話在使用者收 v0.54.0 之前不要叫 `get_state`／`get_app`，用 `get_pending_summary`、`get_receive_log`。

### 追加（2026-12-24，v0.53.0 的對話）— 會涉及使用者隱私的改動先問，寫進每個軟體的 repo（併進 v0.54.0）

使用者 20:39：「寫進所有軟體的repo 還有未來整合新的軟體時都要幫我加入 如果有任何對話需要更改任何東西 要涉及我的隱私的時候在那個對話提醒「這樣做會涉及我的隱私」再三跟我確認 除非我同意 不然就是忽略不做」「包含yeep hub也要遵守」。
- `CLAUDE.md` 新的一節「會涉及使用者隱私的改動」（**唯一的原稿**）、`AGENTS.md` 一行、`docs/rules.md` 第 94 條。
- `tools/privacy_rule.py`：把同一節放進別的 repo（預設只看，`--write` 才寫）；`tools/add_app.py` 加新軟體時檢查，沒有就列在「還要做」第一項。`tests/test_privacy_rule.py`。
- 使用者 20:48 補一條：「需要修改跟優化等等的時候要創建一個自己的測試檔 然後測試功能 當然用完就可以刪除」→ 寫在同一節最後一條。
- 同一天也放進：Tallomi（`tallomi-dev`）、yeep-core、Magic Tool、LowTempAnalysis、Magpie、Daybook、Inspectr、Notebook Launcher。

## v0.53.0（2026-12-24）— 介紹改成白話、「打開中…」、問一次自動更新、舊測試檔搬完｜狀態：已推 pending

使用者 19:05 貼回上一輪清單 7 項。
1. 收 v0.52.0 在他的電腦上 203.6 秒（v0.50.0 是 2679 秒），測試 175.8 秒、400 項；最久的是排版 74 秒。低於 5 分鐘，不再調。
2. 白話介紹：`plain` 欄位（`docs/apps.json` 八個都寫了，`yeep.json` 可以寫，`localapps.one_line`）。**沒有去改六個軟體的 `yeep.json`**：那樣每個都要多收一次更新，而且 Magic Tool、LowTempAnalysis 正有別的對話在做。
   `tagline` 沒動（搜尋、網站的完整頁、滑鼠停著時還是它）。哪個軟體想自己決定那一句，在自己的 `yeep.json` 加 `plain`，Yeep Hub 會以它為準。
3. 找真的人試：這個要使用者找人。`docs/找人試用.md` 是一頁的步驟和紀錄表。
4. `offer_auto_update`：3 個以上等更新、沒開自動更新、上面沒有別的提醒時問一次。
5. `card.opening`：按鈕和啟動磚寫「打開中…」，叫起來後 6 秒放開；失敗馬上放開。
6. 換外觀（Python 3.9／Tk 8.6，本機）：38 個軟體看得到新樣子 0.52 → 0.34 秒，全部畫完約 0.5 秒；8 個軟體沒有差別（都約 0.24 秒）。
   主要是三件事：啟動磚不再做兩次（重建前的寬度先記著）、同一個軟體的資料一次只算一遍（38 個軟體時原本算 387 次）、看不到的卡片接著畫。
7. 20 個 `test_v0xxx.py` 搬進 14 個依功能命名的檔（腳本搬的，內容沒改）：`test_autostart`、`test_auto_check`、`test_receive_progress`、`test_receive_status`、`test_errors`、`test_view`、`test_settings`、
   `test_ai_peers`、`test_backups`、`test_app_messages`、`test_activity`、`test_palette`、`test_present`、`test_yeep_json`。搬之前 614 項，搬完 614 項，另外新加 9 項。
- 還沒做完：`docs/找人試用.md` 還沒有人試過。

## v0.52.0（2026-12-24）— 給沒有技術背景的人用、收更新只跑輕量測試、上一輪 9 項｜狀態：已推 pending（接在還沒收的 v0.51.0 後面）

使用者 13:30「好 都做吧 完善他」＝上一輪清單 9 項；13:40「接著用完全沒有理工背景的角度來操作軟體，看到什麼問題直接優化，介面流暢度、按鈕排版等，除了吸睛外也要能留住使用者」。

上一輪 9 項：
- **收更新太久**：v0.49.0 在使用者電腦 2352 秒，其中測試 2342 秒、排版自我測試 986 秒（42%），其他每項也比雲端慢約 5 倍。同一個 commit 雲端四台已經全過才會走到這步 → `tests/light.py`：不開視窗的全部跑、開視窗的只跑 `KEEP`。
  本機 250 秒 → 26 秒（400 項跑、195 項不跑），照比例使用者電腦約 3～5 分鐘（**還沒在使用者電腦上量過**）。v0.50.0 那次 2669 秒裡排版只佔 619 秒，所以只減排版不夠，其他開視窗的測試也要交給雲端。（另一個對話同時做了 v0.51.0 只減排版測試；`selftest(light)` 用它的，這裡再把其他開視窗的也交給雲端。）舊的收更新程式不會設環境變數，所以也認 `.git/yeep-receive.json` 正在收 → 收這一版就會生效。
- 收完自己之後：`check_outdated`（最上面提醒）、`restart_now`（放掉「只開一個」→ 開新的 → 結束這個）。
- 啟動磚：`Hub.big_tiles`／`toggle_big_tile`（同一排高、右邊接最多 3 個數據）、`tile_drag`／`tile_drop`（拖曳；移開再放不會打開）。
- 待收的卡片只留版本、雲端結果、按鈕；時間、上次收更新、重點按「▾ N 個重點」。收不了的原因、要按 Y 的、上次沒收成的原因照舊一直寫著。
- 迷你列（重畫）、紀錄視窗、版本紀錄：軟體圖示、圓角、同一套按鈕。
- 打開視窗：每張卡片重算 4 次 → 2 次（`_final_width` 先算準；暫時的寬度只排一次再看）。量了才知道重算只佔 0.08 秒，字型準備好以後整個重畫 0.29 秒；本機量到的 3.5 秒是 Linux 第一次找中文字型，Windows 沒有這件事。
- 「外觀」：`LooksDialog`、`look_tile`、`draw_preview`（畫的，不用圖檔）。`build()` 會先關掉開著的小視窗（以前設定開著時換外觀，之後按設定會出錯）。
- `check_receive`：GitHub 沒回答 → `unknown`「？ 查不到」，結束碼 3；給了 `--state` 就寫那台電腦查到什麼。還是不能當成可以收。

用沒有技術背景的人的角度走一遍（非擁有者、什麼都沒裝 → 引導 → 首頁 → 設定 → 選單），看到就改：
- 安裝要先選資料夾 → 一鍵裝到平常的位置；裝好說「裝好了！按『開啟』就能用」（以前是「已更新到 v…（132 個檔案）」）。
- 第一次打開先看到四個實驗室軟體、滿滿的專有名詞 → 先問主要用在哪。
- 每張卡片 5～6 顆按鈕、路徑、安裝說明 → 裝好的只剩兩顆，其他收進「更多」。
- 「⋯」25 項、卡片「更多」17 項 → 分類。設定的說明改成白話；「收更新」的設定只有擁有者看得到。
- 「更新」旁邊兩個一樣的向下箭頭 → 剩一個。體檢沒事時不佔位子、沒有「沒有能自動修的」那顆灰按鈕。
- 同一個軟體在「今天」「常用」各一塊 → 只出現一次。
- 網站的「下載 Yeep Hub」在最底下（約 4000 px）→ 最上面；卡片只留第一顆按鈕的說明；「待收：pending 有…」改成「下一版準備中」。
- 改的檔案：`gui*.py` 全部、`hub.py`、`prefs.py`、`receivecheck.py`、`tools/receive.py`、`tools/check_receive.py`、`docs/app.js`、`docs/style.css`、`docs/apps.json`（`hub.start`、`hub.wants` 順序）、`docs/sw.js`（CACHE v15）、
  `tests/light.py`、`tests/test_light.py`、`tests/test_plain_user.py`（新）和跟著改的測試。
- 還沒做完：沒有真的找一個沒有技術背景的人試過；各軟體自己的介紹（`yeep.json` 的 tagline）還是專有名詞，要到那個軟體改。
- `docs/shots/yeephub*` 用雲端 Windows 重拍（51528594968），打開看過：中文、圓角、啟動磚都正常。

## v0.51.0（2026-12-24）— 收更新的排版測試變輕｜狀態：已推 pending（接在還沒收的 v0.50.0 後面）

- 使用者電腦收 v0.49.0：574 項共 2343 秒，`test_layout_selftest` 一項就 986 秒（42%）。它把四種外觀 × 三種縮放 × 每種大小 × 40 個假軟體全部排一次，和雲端四台測的一樣。
- 提案寫在上一輪清單（標明要使用者同意），使用者 13:20 回「好 繼續」→ 做。收更新時只測那台螢幕的縮放、淺色、一種大小。本機（Linux）25.1 秒 → 3.3 秒；使用者的電腦上省多少要等他收。
- **少測了什麼**：深色、動漫、韓系外觀，別的縮放和視窗大小，精簡和列表排法，在他的電腦上不再測。這些雲端每版都測，沒全過就不能收。
  要改回來：設 `YEEPHUB_FULL_LAYOUT=1`，或把 `tests/test_gui.py` 的 `light` 拿掉。
- 測試：`test_light_layout_selftest_still_finds_problems`（輕量版真的還會回報被切掉的東西）。
- 改的檔案：`yeephub/gui.py`（`screen_scale`、`selftest(light)`）、`tests/test_gui.py`、`發佈與更新.md`、`docs/rules.md` 第 90 條、`CLAUDE.md`。
- Daybook 卡片、「試兩週」的圖換成 v0.12.0 的「今天」頁（示範的假資料，在 Claude 的環境拍，同 v0.47.0 的做法）；`sw.js` CACHE v14。
  第一次拍到整張空白而測試全過 → `tests/test_config.py` 加上「太小就是空白」的檢查。
- 收 v0.50.0 時卡片的進度顯示 `RuntimeError: main thread is not in main loop`：重現過，是背景執行緒做記憶體回收時清舊的 tkinter 圖片，Python 自己忽略，不影響結果
  → `tests/__init__.py` 的 `quiet_tk_gc` 只略過這一種（`Image.__del__`、`Variable.__del__`），有測試擋它變寬。
- 還沒做完：收 v0.51.0 的那一次就會用輕量版，收完看「最花時間的」那一行，知道省了多少。

## v0.50.0（2026-12-24）— 畫面重新設計：啟動磚、圓角按鈕、開啟放上面｜狀態：已推 pending

使用者 11:24：「用數個專業工程師以及藝術總監的角度親自操作這個軟體，過程中有任何建議都直接修正，讓使用者眼前一亮、容易上手，按鈕風格有點陽春，完善打磨一下」。
做法：示範資料開起來，四種外觀、三種排法、每個小視窗、窄視窗、150%、下載中／開啟失敗都截圖看過再改。看到的問題和改法：

- **打開軟體最重要，「開啟」卻最不顯眼**，還要捲到卡片最下面 → 固定在說明下面、實心、軟體自己的顏色；更新和收更新改淡底色。資料夾路徑移到卡片最下面。
- 第一張卡片在畫面一半以下 → 標題列兩排（搜尋和動態島同一排）、沒釘選的提示接在「今天」後面，125%、1100×760 時卡片上緣從 442 移到 337，截圖也矮一點，「開啟」不用捲就看得到（`tests/test_look.py`）。
- 「今天」的格子點了是跳到卡片、旁邊「最近開過」的點了是打開 → 一律打開，改成整塊軟體顏色的啟動磚。
- 全部直角、藍紫漸層、字型裡的符號當圖示 → `paint.py`（新）：反鋸齒的圓角、21 個自己畫的圖示、按鈕有上緣亮面、底邊、按下去變暗。只用標準函式庫。
- 中文說明換行很醜（Tk 只在空白斷行）→ `Para` + `paint.break_text`。
- 系統原生的勾選框、單選、有箭頭的捲軸 → `Check`、細捲軸。小視窗的說明右邊被切掉（寬度寫死）→ `_Dialog.fit_rows` 照真的寬度。
- 小視窗由系統決定開在哪 → `center_on` 主視窗中間。
- Ctrl+K 第一頁全部是「更新…」→ 先列 5 個軟體，每一列有圖示。
- 開發時踩到：圓角的像素運算一開始讓打開 48 張卡片慢 0.7 秒 → `mix` 記著算過的、整塊在外面的像素跳過；截圖捲進畫面只重做上緣（`fit_top`）。
  第一次推上去時雲端 Windows 測試從 250 秒變 915 秒：還沒排好時卡片照暫時的寬度換行、越縮越窄，一張重算 10 次 → 欄寬沒變就不理暫時的寬度（`Card._on_resize`）。之後 406 秒（3.9 那台 324 → 345 秒，多 14 項測試）。
  本機要用 Python 3.9（Tk 8.6）量，3.12 的 Tk 9 看不出來。
- 改的檔案：`paint.py`（新）、`gui_base.py`、`gui_cards.py`、`gui_dialogs.py`、`gui.py`、`gui_win_layout.py`、`gui_win_keys.py`、`looks.py`、`docs/style.css`、`docs/sw.js`（CACHE v13）、
  `tests/test_look.py`（新，13 項）和八個跟著改的測試檔、`docs/rules.md` 第 89 條、CLAUDE.md 第 17 條。
- **修：Inspectr、Notebook Launcher 一次開得了、一次開不了**（使用者電腦的動態：12/23 18:09 → `D:\Inspectr`、12/24 01:11 → `D:\inspectr-launcher`）。`Hub.discover` 只跳過現在用的那個資料夾，
  另一個也有 yeep.json 就換過去，每次打開都換一次 → `_already_placed`：現在的打得開就不換；打不開而找到的打得開才換（這台下次打開會自己換回來）。`tests/test_cards_open.py`。
- `docs/shots/yeephub*` 用雲端 Windows 重拍（51509732741），打開看過。
- 還沒做完：迷你列、錯誤紀錄視窗的內容還是舊樣子（按鈕已經換）；啟動磚沒有自己選大小；真的 Windows 上的感覺要使用者看。

## v0.49.0（2026-12-24）— 收更新的測試視窗不跳出來、免安裝版太舊會提醒｜狀態：已推 pending（接在還沒收的 v0.48.0 後面）

使用者 01:11「好 繼續更新」＝上一輪清單。

- **看不見的桌面** `tests/hidden_desktop.py`：`CreateDesktopW`＋`SetThreadDesktop`，在第一個視窗之前換過去。雲端 Windows 實測（51393327933）：573 項全過，425 秒，開在畫面上的那台 413 秒——不會比較快。
  只剩 `test_real_console_tail` 會開一個真的黑色視窗約 20 秒（它就是在測真的主控台；子程式照舊開在使用者的桌面）。
- **免安裝版太舊**：打包時寫 `python/yeephub-set.txt`；`bundled.outdated()` 比 `SET`；體檢多一項（`fix: portable`，按鈕開下載網址）。現在的套件和 v0.46.0 一樣，所以還不會有人看到。
- 還沒做完：使用者電腦為什麼慢，等他收完看「最花時間的」；收更新要不要改成只跑輕量測試，也等那個數字再問他。

## v0.48.0（2026-12-24）— 放大縮小視窗不卡｜狀態：已推 pending（接在還沒收的 v0.47.0 後面；原本佔 v0.47.0，另一個對話先推了同一個號碼，改成 v0.48.0）

使用者 00:33：「放大縮小視窗的時候會有卡頓問題，可能是其他卡片要重新讀取的問題嗎」。不是重新讀取（圖片讀過就記著、改大小不連網），是其他卡片跟著**重新排版**。量到的（示範資料 8 張卡片）：

- 拖曳 40 格：元件重排 8479 次 → 552 次（48 張卡片 35467 → 1726）。原因：卡片換行有延後，但捲動區裡面的寬度每一格都改，裡面全部的元件（包括沒看到的）都跟著動。
- 電腦慢時（一格超過 160 毫秒）「拖曳中」的判斷失效，每一格都當成第一下、全部重排。改成 1 秒內又變、或滑鼠按著（Windows）就算拖曳中；按著停住 0.4 秒才重排。
- 最大化、還原：每張卡片重算 2～3 次 → 1 次（先算欄數再改寬度；卡片直接照欄寬算，中間的寬度不理）。
- 改的檔案：`gui_base.py`（`ScrollFrame.on_width`／`fit_width`、`mouse_down`、兩個常數）、`gui.py`（`_note_resize`、`_settle_tick`、`_on_width`、`_wrap_status`、`_lazy_fire`）、`gui_cards.py`（`_on_resize`、`fit`）、`tests/test_resize.py`、`docs/rules.md` 第 46 條。
- 代價：拖大時右邊先空著、拖小時右邊先被蓋住，停下來約 0.2 秒後排好。
- 開發時踩到：卡片「照欄寬猜」要限制同一個欄寬只猜一次，不然視窗還沒排好時兩個寬度來回跳、停不下來（排版自我測試抓到，`test_guesses_the_width_only_once`）。
- 還沒做完：數字是在 Linux 量的；Windows 上實際的感覺要使用者試。

## v0.47.0（2026-12-24）— Daybook 卡片換圖、量收更新為什麼慢｜狀態：已推 pending

使用者 2026-12-24 00:16「繼續更新 我晚點收」。看收更新紀錄：Yeep Hub 在使用者電腦收一次 25～38 分鐘（v0.39.0 1538 秒、v0.40.0 2292 秒、v0.42.0 1864 秒、v0.44.0 1739 秒），雲端 Windows 同一套約 270 秒。原因還不知道。

- `tests/__init__.py` 記每個測試花多久，跑全部時最後印最花時間的 8 項。使用者收完這一版，用 `get_receive_tail` 看那一行，就知道他的電腦慢在哪，再決定怎麼改。
- **試過「分幾組同時跑」，不要再試**（commit 205e8e2，雲端 51384399322）：Linux 兩組 270 → 120 秒，但雲端 Windows 四組要 498 秒，比一個一個跑還慢——
  `test_layout_selftest` 54 → 441 秒。Windows 上好幾個程式同時開視窗、重畫會互相等。另外兩個程式同時 `focus_force`，Linux 的 Tk 會整個當掉（segfault）。
- Daybook 卡片圖換成示範的樣品頁（`?demo#/tag/A012`）。雲端拍的那張（截圖工作 51381968441）沒用：「已更新到」的提示蓋住日誌、中文字型難看；`capture_shots.py` 會先藏掉提示。`sw.js` CACHE v12。
- 還沒做完：看到使用者電腦的數字之後，要不要照 Magic Tool 的做法（收更新只跑輕量的，完整的只在雲端）由使用者決定。

## v0.46.0（2026-12-24）— Windows 免安裝版（帶 Python 和分析套件）、「試兩週」邀請頁、其他軟體的適合誰｜狀態：已推 pending（接在還沒收的 v0.45.0 後面）

使用者 23:39「繼續完善」＝上一輪清單。LowTempAnalysis、Magic Tool 那時都有別的對話在改（LTA v2.129.0 在做範例資料和 README），所以不去改它們，改成 Yeep Hub 帶著 Python。

- **免安裝版** `tools/make_portable.py` → `YeepHub-Windows.zip`（約 105 MB）：python.org 官方的完整 Python 3.12.10（`python-…-amd64.zip`，有 tkinter；嵌入式的沒有）＋ `tools/portable-packages.txt`
  （numpy、scipy、pandas、matplotlib、openpyxl、pillow、gspread、google-auth 和它們要的，版本和 SHA-256 都固定）＋ Yeep Hub。套件的 tests/ 不放。不打包成自己的 .exe（沒簽章的反而容易被擋）。
- **別的軟體怎麼用到**：`yeephub/bundled.py` 的 `use()`（`YeepHub.pyw` 一開始就做）把 `python/` 放進自己的 PATH，打開的軟體會繼承。`lta_env.bat`、`magic_env.bat` 先找 Anaconda、登錄檔，最後看 PATH，
  而且會自己確認套件在不在——所以有 Anaconda 的電腦照舊，什麼都沒有的電腦會用到這一份。不寫登錄檔、不改系統 PATH。兩個軟體不用改。
  **量測電腦不受影響**：不是免安裝版（用自己的 Python 開）時 `use()` 什麼都不做。
- 更新 Yeep Hub 自己時 `python/` 不動（`install.preserve`）。免安裝版裡的 Python 版本不會跟著更新，要重新下載。
- `test.yml` 多一台「Windows 免安裝版」：做一份、驗簽章、當作乾淨的電腦（沒有 Python、conda）、從 GitHub main 抓 LowTempAnalysis 和 Magic Tool，看它們的啟動檔找不找得到這份 Python，再用它跑它們自己的 `selftest --no-gui`。
  發佈後 `release.yml` 做同樣的事再放到 Release。
- **「試兩週」** `docs/try.html`、`try.js`：給同學的一頁。回饋只在頁面裡組成一段字讓人複製，不送、不存。
- 網站深色模式的連結和按鈕字看不清楚（以前就有）：`a` 用 `--accent`、按鈕用深色字。
- 其他軟體的 `fit`；`howToInstall` 提到免安裝版。`sw.js` CACHE v11。
- 還沒做完：Inspectr（plottr）、Notebook Launcher（Jupyter）用不到這份 Python；沒有在真的別人電腦上試過 Windows 的警告。

## v0.45.0（2026-12-23）— 網站首頁「我想…」、適合誰／不適合誰｜狀態：已推 pending（接在還沒收的 v0.43.0、v0.44.0 後面）

使用者 22:57 問怎麼說服其他人用我們的軟體、22:59「放大優點改善缺點」（在 Daybook 的對話裡）。八個軟體一次排出來，新來的人不知道從哪個開始。

- `docs/apps.json`：`hub.wants`（一句想做的事 → 哪個軟體）；軟體可以有 `fit`（yes／no）和 `howto`（自己的裝法，沒有就照舊「先裝 Yeep Hub」）。Daybook 先寫了。桌面版不看這三個欄位。
- `docs/app.js`：`renderWants`（只在首頁、沒有搜尋和篩選時）、`renderFit`（只在軟體自己的頁面）、`howToInstall` 先看 `howto`。`sw.js` CACHE v10。
- Magpie 故意不放進「我想…」：下載社群影片的工具和實驗室工具擺在一起推會減分；下面的清單照舊有。
- Daybook 的 `entries` 多了「先玩示範」「Windows 免安裝版」。**要先收 Daybook v0.8.1（發佈到 main、GitHub 做好 Release）這兩個連結才會通**，所以請使用者先收 Daybook 再收這個。
- 還沒做完：其他軟體的 `fit`、`howto`、示範還沒寫；Magic Tool、LowTempAnalysis 還沒有免安裝版（它們要 numpy、matplotlib 這些套件，比較大）。

## v0.44.0（2026-12-23）— 新加入的標示、加新軟體的工具、收更新檢查也看使用者電腦；修 keep 子資料夾｜狀態：已推 pending

- 使用者 19:17 貼回六條清單，全部做。接在還沒收的 v0.43.0（Daybook，另一個對話）後面，收一次就是 v0.44.0。
- 1 截圖：Daybook v0.1.0 已發佈，Actions → 截圖（only: daybook,yeephub）用雲端 Windows 重拍，兩張都打開看過。Yeep Hub 那張的「今天」寫 8 個，Daybook 收在「+3 個」裡（畫面寬度放不下，不是漏掉）。
- 2 `tools/check_receive.py --state 檔案`：`get_state`（JSON）或 `get_pending_summary`（文字）都吃；同一版在那台電腦收失敗過 → ✗。沒給時最後提醒一行。
  桌面版「收更新前檢查」（`Hub.receive_check`）以前也沒看 `receive_fail`，一起補。
- 3 `tools/add_app.py`：用 Daybook 對過——把它從清單拿掉再用工具加回來，和人工寫的只差說明、手機版入口、平台（yeep.json 沒有這些）。截圖那一步、更新說明不自動做，會列出來。
  `tests/test_config.py`、`tests/test_receive_flow.py` 的數量改成照清單算；`docs/交接.md` 不再寫「幾個軟體」。
- 4 「新加入」：apps.json 新欄位 `added`（只有 daybook 有寫）；桌面版的小標籤＋動態島說一次，網站的 badge。
- 5 `docs/connect.html`（`app.js` 的 `UPDATE_EXAMPLE`）、`sw.js` CACHE v9。
- **做第 5 條時發現的 bug（v0.42.0 的）**：`installer.apply` 只比最上層的名字，`keep: ["config/my.json"]` 沒有作用、更新會蓋掉使用者的設定。
  改 `installer.is_preserved`（子資料夾、大小寫）；`tests/test_local_updates.py::test_keep_inside_a_folder_is_kept`。清單裡的軟體都只寫最上層的名字，沒有受影響。
- 6 `test_v0100`／`v0110`／`v0120` 拆成 `test_receive_reason`、`test_resize`、`test_home_lines`、`test_claude_desktop`、`test_background`、`test_tray_autostart`、`test_receive_background`
  （腳本搬的，前後都是 50 項；`FakeTray` 搬到 `tests/helpers.py`）。還剩 20 個舊檔。
- 沒驗證到的：`add_app.py` 還沒有用在一個真的還沒加的新軟體上。

## v0.43.0（2026-12-23）— 新軟體 Daybook 加進清單｜狀態：已推 pending

- 使用者 2026-12-23 開了新軟體 **Daybook**（每天的待辦、實驗日誌、記事本；公開 repo `Yeep112/Daybook`，「要融入 yeephub」），17:59 問「放進 yeep hub 了嗎」→ 這版把它加進清單。
  Daybook 那邊（v0.1.0，還在它的 pending）已經有 `yeep.json`、即時數據、`announce`、收 `open` 訊息、`receivemark`、`tools/prepush.py`；它的規則和紀錄在它自己的 repo。
- **清單**：`docs/apps.json` 多一個 `daybook`（照第 23 條：group `life`、color `#d8455f`、圖示、截圖、`capture_shots` 一步、`交接.md` 一列）。
  兩個入口（手機版的網站、電腦版 ZIP）；`published: main_release_json`；`install.launch: Daybook.pyw`（Yeep Hub 本來就會用 pythonw 開 .pyw）；
  `install.preserve` 只有 `.git`、`__pycache__`：使用者的日誌和待辦不在程式資料夾（在 `%LOCALAPPDATA%\Daybook\data` 或自己選的資料夾），更新不會碰到；
  `owner`：`D:\Daybook`、`收更新.bat`，沒有 `receive_asks`（它的收更新不問問題，可以在背景收）、沒有簽章。
  和它的 `yeep.json` 比過一樣（`python tools/make_yeep_json.py --check daybook <Daybook 的資料夾>`）。
- **放在清單最後一個**（不是和 Magpie 排在一起）：示範資料（`demo.make`）照清單的順序給每個軟體排版本號和雲端狀態，插在中間會讓後面每個軟體的狀態都換掉，
  一堆不相干的測試要跟著改。卡片照分組排，所以畫面上它還是在「生活與工具」那一組。
- **帶資料打開**：Daybook 的 `accepts` 是 `date, sample, tag, view`。所以 Magic Tool、LowTempAnalysis 回報正在看的樣品時，它們卡片的「⋯」多一項「用 Daybook 打開」；
  指令面板打樣品編號也多一列（`SAMPLE_WHERE["daybook"]`＝「有這個編號的日誌」，`yeephub/gui.py`）。Daybook 自己的即時數據只有數字、不給 context（它的隱私規則），所以不會從 Daybook 帶東西出去。
  `docs/integration.md` 的 accepts 清單補上。
- **圖示** `docs/icons/daybook.png`（128×128，從 Daybook 的 `assets/daybook.png` 縮的，自己用程式畫的圖，沒有著作權問題）。
- **截圖** `docs/shots/daybook*.png／webp`＋`sizes.json`：用 Daybook 自己帶的假資料（`python -m daybook --demo-data`，全部是編的）拍的。
  `tools/capture_shots.py` 新的一步 `daybook()`：clone → 寫假資料到暫存 → `--no-window` 開起來 → 拍 1280×800 和 390×844。
  **這次的圖不是雲端的 Windows 拍的**：Daybook 還沒發佈到 main，雲端 clone 不到程式。我在自己的環境（Linux，字型是 Noto）把 `clone` 換成本機那一份、`browser_shot` 換成本機的 Chrome，
  其餘照正常的路走（`daybook()` → `keep()` 印成 log → `shots_from_log.py --only daybook`），每張都打開看過。
  **之後要做**：Daybook 發佈到 main 之後，Actions → 截圖 → Run workflow（only: `daybook,yeephub`）用 Windows 的字型重拍；Yeep Hub 自己那張截圖也還沒有 Daybook 的卡片。
- **還沒發佈的軟體先進清單可以嗎**：可以。`tools/make_yeep_json.py --github` 對 main 上還沒有 `yeep.json` 的 repo 只提醒、不算錯（我先前以為會擋，跟使用者說錯了，已更正）。
  但**收的順序要對：先收 Daybook、再收 Yeep Hub**。反過來的話，Yeep Hub 的網站和大家的 Yeep Hub 會先出現一張 Daybook 的卡片，「下載」拿到的是只有 README 的空資料夾。
  使用者第一次收 Daybook 還是要在 `D:\Daybook` 雙擊（資料夾要先切到 `pending` 分支才有 `收更新.bat`）；之後就能從卡片收。
- 文件：README（軟體清單、Daybook 的兩個入口和「卡片只有數字」）、`CLAUDE.md` 第一行、`docs/交接.md`（多一列；「沒有私鑰的五個軟體」→ 六個）、網站的 meta description。
- 測試：`tests/test_config.py`（清單順序、`test_daybook_entry`）、`tests/test_receive_flow.py`（收更新按鈕的數字 7 → 8）、`tests/test_v0170.py`（帶樣品編號多一個去處）、
  `tests/test_v0250.py`（指令面板）、`tests/test_shots.py`（`daybook()` 那一步：假資料和即時數據都在暫存、只認 127.0.0.1 的網址、沒開起來或還沒發佈就不拍）。
  `tests/site_shots.js` 原本寫死「7 張卡片」，改成照 `apps.json` 的數量算（本機先跑才發現，不然雲端會沒過）。
- 本機：全部測試 542 項過（改之前 540）、排版自我測試全部通過、網站測試 18 項、網站截圖檢查（手機 390、電腦 1200）通過；網站上 Daybook 那張卡片手機和電腦兩種寬度都看過。
- 改的檔：`docs/apps.json`、`docs/icons/daybook.png`（新）、`docs/shots/daybook*`（新，7 個）、`docs/shots/sizes.json`、`tools/capture_shots.py`、`yeephub/gui.py`（一行）、
  `docs/integration.md`、`docs/交接.md`、`docs/index.html`、README、`CLAUDE.md`、`release.json`、上面那幾個測試檔。

## 2026-12-22 的 35 條建議（使用者：「都做，並且要保持輕量化、不要太重」）— 進度

- 分批做，每版小、各自測過。輕量的原則：只用標準函式庫、不加輪詢、對話框用到才載入、不增加打開時要做的事。
- v0.29.0：7、9、10、12、24、28（下面）。
- v0.30.0：2、4、19、21～23（下面）。
- 接下來 v0.31.0：1、3、17（卡片狀態點、鍵盤、設定預設值）＋速度和網站 8、20、25～27、29～31。
- 之後（大項／要動別的 repo）：5、6、13～16、18、32（gui.py 拆檔）、33、34（yeep-core 測試防護）、11、35（Tallomi 的對話）。

## v0.42.0（2026-12-23）— 自己加的軟體從 GitHub Release 更新（要先同意）；卡片寫兩個資料夾；安裝發佈版一鍵｜狀態：已推 pending

- 使用者 14:53 貼回三條。第 1 條是我在評估裡說「會改到安全規則、先問」的那一項，使用者貼回來＝要做，照我當時說的限制做。
- 1：`localapps.validate`（`release`、`keep`）、`to_app` 的 `update_from`；`Hub.local_update_ok`／`local_update_offer`／`allow_local_updates`／`forbid_local_updates`、`reload_local`；
  `hub_update.download`（local 沒有 SHA-256 不裝）、`auto_update_for`（local 一律不自動）；卡片：說明一行、「允許從 GitHub 更新…」（確認框預設取消）、「⋯ 更多」可以停掉。
  docs/rules.md 第 84 條、CLAUDE.md 原則 21、`docs/integration.md` 一節。沒有加任何 AI 工具。
- 2：`gui_cards.py` 位置那一行（`v["owner"]["clone"]` 和 `v["folder"]` 不一樣時）。展示模式本來就把 owner 拿掉，所以不會露出來。
- 3：`Hub.default_install_folder`、`Card.on_install_default`；「安裝到別的資料夾…」搬到「⋯ 更多」。
- 測試：`tests/test_local_updates.py`（9 個：格式、沒同意不查、更新＋keep＋還原、沒有 SHA-256、被換過的檔、換 repo 要再問、開發資料夾、AI 沒有工具、卡片）、`tests/test_cards_open.py` 加兩個。
- **沒驗證到的**：沒有拿真的 GitHub repo 跑過一次完整的下載安裝（測試用的是假的 GitHub）；Mac 的 .app 裡的 yeep.json 先不支援更新。
- 雲端第一次推（3af55ed）Linux 沒過一個測試：`test_short_card_is_not_stretched_next_to_a_tall_one` 要找「本來差不多高的一列」，擁有者卡片多一行位置之後雲端 Linux 的字型下找不到。
  測試改成自己把同一個分組的兩張卡片放在同一列、門檻設成「現在的差距再多一點」，不靠視窗剛好排幾欄、示範資料剛好長怎樣（改了兩次才過：第二次是雲端 Linux 當下只排了一欄）。程式沒改。
- 接在還沒收的 v0.41.0 後面（收一次就是 v0.42.0）。

## v0.41.0（2026-12-23）— 開發資料夾只有原始碼時從裝好的那一份開；矮的卡片不被拉長｜狀態：已推 pending

- 使用者 14:33 只貼一張截圖（沒有字）：Inspectr、Notebook Launcher 兩張卡片下面紅字「打不開：在 D:\inspectr-launcher 找不到啟動檔（Inspectr.exe、Inspectr.app）」，
  卡片中間空了一大片。我當成這兩件事來修。
- 原因 1：`Hub.folder()` 把擁有者的開發資料夾排第一個，launcher 的開發資料夾有 `inspectr_launcher.py`（版本看得到＝「裝了」）但沒有 exe。
  改：`folder()` 有啟動檔的優先、`launch_folder()`、`open_note()`、`view` 的 `can_open`；`open()`／`open_visible()` 用 `launch_folder`；體檢的字；卡片 `need_copy`。
  查過 launcher 的原始碼：`Inspectr.exe` 是用對的那個環境的 pythonw 去跑 `.py`、在同一個 Python 裡 import plottr，所以**不能**改成用 Yeep Hub 的 Python 直接跑 `.py`。
- 原因 2：同一列一樣高（v0.15.0 起），隔壁卡片字多就空一大片。`even_rows`（docs/rules.md 第 83 條）。
- **不確定的地方**：使用者電腦上有沒有另外裝發佈版的 Inspectr（`%LOCALAPPDATA%\Programs\Inspectr`）我看不到。有 → 收完卡片直接打得開；沒有 → 「開啟」灰掉，要按一次「安裝到…」。
- 測試 `tests/test_cards_open.py`（7 個）。改的檔：`yeephub/hub.py`、`hub_health.py`、`gui_cards.py`、`gui_win_layout.py`、`docs/rules.md`、README、`release.json`。

## v0.40.0（2026-12-23）— 回報問題、交接文件、hub.py 拆四個檔、規則收成 30 條原則｜狀態：已收、已發佈

- 使用者 11:55 要我「當成想收購這個軟體的專業團隊」審視；我的結論是現在不會買（沒有外部使用者、只服務自己的六個軟體、功能長太快、單人風險、兩個檔太大），
  11:57「那就代表有進步空間，繼續更新吧」。這版做我這邊做得了的四項；「找 3～5 個同事真的裝起來用」是使用者的事。
- **回報**：`Hub.feedback_text`／`feedback_url`（`hub_health.py`）、`HubWindow.send_feedback`（`gui_win_menu.py`，「⋯」裡）。只帶版本、作業系統、Python、清單裡的軟體版本、體檢項目的名字；
  不帶路徑、帳號、動態、即時數據，自己加的軟體只算數量。網址只組 `https://github.com/<hub.repo>/issues/new?body=…`（repo 格式不對就不組）；離線模式只複製。沒有加任何會自己連網送資料的東西。
- **交接**：`docs/交接.md`；`tests/test_repo.py::test_handover_doc_lists_every_app_that_can_be_received` 比對 apps.json（開發資料夾、收更新 bat、私鑰位置）。`發佈與更新.md` 加一行連結。
- **hub.py 拆檔**（腳本搬的，方法內容一個字沒改）：`hub_receive.py`（ReceiveOps，32 個方法）、`hub_update.py`（UpdateOps，34 個）、`hub_health.py`（HealthOps，25 個＋回報兩個）、
  `hub_util.py`（HubError、`_fmt_at`、`_remove`、`_find_python`）。類別屬性（常數）都留在 `Hub`。只搬完那一步單獨跑過完整測試（512 過）。`tests/test_hub_split.py`。
- **規則**：`CLAUDE.md` 的「Yeep Hub 自己的規則」整段原封不動搬到 `docs/rules.md`（82 條、編號不變、一樣有效），`CLAUDE.md` 留 30 條原則＋括號標原編號。
  `tests/test_hub_split.py::RulesDocTest`：原則不超過 30 條、CLAUDE.md 少於 200 行、完整版編號不重複不跳號。**以後新規則寫進 `docs/rules.md`。**
- 還沒做：讓「任何有 yeep.json 的 Python 小工具」也能從 Yeep Hub 更新（現在自己加的軟體不檢查更新，第 28 條）。這會改到安全規則（從使用者自己加的 repo 下載程式），先問使用者。
- 改的檔：`yeephub/hub.py`、`hub_receive.py`（新）、`hub_update.py`（新）、`hub_health.py`（新）、`hub_util.py`（新）、`gui_win_menu.py`、`tests/test_feedback.py`（新）、`tests/test_hub_split.py`（新）、
  `tests/test_repo.py`、`docs/交接.md`（新）、`docs/rules.md`（新）、`CLAUDE.md`、`發佈與更新.md`、README、`release.json`。

## v0.39.0（2026-12-22）— 上次做到哪的小字放寬＋滑鼠停留看完整的；三個舊測試檔依功能拆開｜狀態：已收、已發佈

- 使用者 20:00 貼回 6 條清單。這個 repo 做第 5、6 條；第 2、3 條在 yeep-core 1.14.0、LowTempAnalysis v2.109.0、Magic Tool v0.82.0（見那三邊的 worklog）。
- 6：`DockTile`：有資料時小字寬度 `name_px × 1.6`、`resume_tip`（`on_enter`／`on_leave` 走主視窗的 `show_tip`）；`est_width` 本來就看小字的寬度，排版照算。
- 5：`tests/test_v060.py`、`test_v070.py`、`test_v080.py` 照類別拆成十個功能檔（腳本搬的，類別內容一個字沒改；每個新檔帶原檔全部的 import 和小工具函式）。前後都是 511 項。
  `test_repo.OLD_VERSION_TESTS` 拿掉這三個；CLAUDE.md 第 23、32、82 條的檔名跟著改。
- Yeep Hub 沒有複製 identity／sampletags／telegram，所以 `yeep_core/` 留在 1.13.0（1.14.0 只多管這三個）。
- **第 1 條（Tallomi 接上 testguard）沒在這裡做**：Tallomi 在別的對話，而且它的測試在使用者電腦的 runner 上跑（會卡）；給使用者一段話貼過去。
- **第 4 條（yeep-core 雲端補跑）還不能做**：額度還沒重置（1.13.0、1.14.0 都沒開跑）。
- 接在還沒收的 v0.37.0、v0.38.0 後面（收一次就是 v0.39.0）。

## v0.38.0（2026-12-22）— 測試防護改用 yeep-core 1.13.0 的 testguard（功能不變）｜狀態：已推 pending

- 使用者 19:12「更新都收完了」→ 做清單第 1 條。yeep-core 1.13.0 新模組 `testguard`（從這個 repo 的 `tests/__init__.py` 搬過去）。
- `yeephub/yeep_core/` 重新複製到 1.13.0（多 `testguard.py`；其他檔內容和 1.7.0 那次一樣，只有版本號）；`tests/__init__.py` 兩段防護改成呼叫 `testguard`。
- 同一輪：LowTempAnalysis v2.109.0、Magic Tool v0.82.0 接上；三個 repo 的 CLAUDE.md 都加「開工前先叫 `get_pending_summary`」。
- yeep-core 是私人 repo，雲端額度用完沒開跑（本機 3.12、3.9 各 52 過）。
- 這版接在還沒收的 v0.37.0 後面（收一次就是 v0.38.0）。

## v0.37.0（2026-12-22）— 上次做到哪、引導第四步、再拆兩個檔、測試檔依功能命名｜狀態：已推 pending

- 使用者 18:46 貼回 6 條清單。
- 5「上次做到哪」：`Hub.resume_of`、`DockTile(resume=)`、`dock_open(aid, resume=)` → `handoff`。只讀即時數據那個小檔（mtime 快取），不加輪詢。
- 3 引導第四步選外觀（`WelcomeDialog.pick_theme`）、裝好第一個軟體說一次怎麼釘選（`ui.pin_hinted`，放進設定備份）。
- 6 `gui.py` 3,284 → 2,267 行：`gui_win_layout.py`（LayoutMixin，35 個方法）、`gui_win_keys.py`（KeysMixin 12 個方法＋Palette）；程式碼原封不動，AST 檢查過沒有用到 gui.py 的名字。
- 2 測試檔依功能命名：`tests/test_dock.py`、`tests/test_welcome.py`；`test_repo.OLD_VERSION_TESTS` 擋新的 `test_v0xxx.py`（CLAUDE.md 第 82 條）。
- 4「常用列放一鍵組合」：查過本來就有（v0.16.0 的「組合」列），沒有改。
- **還沒做（第 1 條，要動別的 repo）**：測試防護搬進 yeep-core、LowTempAnalysis／Magic Tool 接上、各 repo CLAUDE.md 加 `get_pending_summary`。
  2026-12-22 18:50 看：LowTempAnalysis v2.108.0 已發佈、沒有待收；Magic Tool 的 pending 上有別的對話的 v0.81.0 還沒收 → 等它收完再一起做（共用程式要重新 vendor 到兩邊）。
- 改的檔：`yeephub/gui.py`、`gui_base.py`、`gui_dialogs.py`、`gui_win_layout.py`（新）、`gui_win_keys.py`（新）、`hub.py`、`prefs.py`、`tests/test_dock.py`（新）、`tests/test_welcome.py`（新）、`tests/test_gui_split.py`、`tests/test_repo.py`、`release.json`、README、CLAUDE.md。

## v0.36.0（2026-12-22）— HubWindow 再拆出三個 mixin 檔（功能不變）｜狀態：已收、已發佈

- 清單的第 2 條。照方法名字分三組搬出去（96 個方法、約 1,150 行），程式碼原封不動；`gui.py` 4,500 → 3,284 行。
  `HubWindow(ReceiveMixin, BackgroundMixin, MenuMixin)`；三個 mixin 都不用 gui.py 裡的名字（AST 檢查過）。
- 原有測試一行都沒改、全過；`tests/test_gui_split.py` 多檢查：mixin 只能 import 下層、同一個方法不能在兩個地方都有。
- **給其他對話**：收更新相關的方法在 `gui_win_receive.py`，通知／背景／自動更新在 `gui_win_background.py`，選單／設定在 `gui_win_menu.py`，其餘在 `gui.py`。

## v0.35.0（2026-12-22）— 設定分頁、第一次使用引導、網站複製網址／分享｜狀態：已推 pending

- 使用者 17:01 貼回清單。做了 3（設定分頁）、4（第一次使用）、6（複製網址、分享）。
- 查過、本來就有，不用做：1（launcher 的 SHA-256：GitHub Release 資產自帶 sha256 digest，Yeep Hub 下載後本來就比對；兩個 launcher 的 repo 不用改）、
  7（AI 連線視窗的「最近 AI 做了什麼」、體檢的收更新健康度）。
- 改的檔：`gui_dialogs.py`（SettingsDialog 的 TABS／set_tab／draw_tabs、WelcomeDialog）、`gui.py`（should_welcome、open_welcome、maybe_welcome、指令面板）、`prefs.py`、`docs/app.js`、`docs/sw.js`。
- 測試：`tests/test_v0350.py`（2 個）、site.test.js 多一行。
- 還沒做：2（HubWindow 拆 mixin）；5（yeep-core 測試防護＋各 repo CLAUDE.md，等 Magic Tool 的 pending 收完）。

## v0.34.0（2026-12-22）— 網站每軟體一頁、每軟體自動更新＋這版改了什麼、體檢一次修好、設定找字｜狀態：已推 pending

- 使用者 16:45「好 那做其他的吧」（RSS 討論後決定不做，從清單拿掉）。35 條裡的 13、16（只做找字，沒做分頁）、18、25。
- 改的檔：`hub.py`（auto_update_mode…、note_auto_updated）、`gui.py`（tell_news、auto_update、show_window、tell_auto_updated）、
  `gui_cards.py`（more_items 的子選單、on_auto_mode）、`gui_dialogs.py`（HealthDialog.fix_all、SettingsDialog 的找字）、`prefs.py`、
  `docs/app.js`／`style.css`／`sw.js`（CACHE v7）。
- 測試：`tests/test_v0340.py`（5 個）、`tests/site.test.js` 加一個。
- 還沒做：設定分頁；HubWindow 再拆 mixin；20、29；第一次使用引導（15）；常用列放一鍵組合（6）、「上次做到哪」（5）。
  要動別的 repo：launcher 的 SHA-256（14）、測試防護搬進 yeep-core（34）、各 repo CLAUDE.md 加 `get_pending_summary`、Magpie／launcher 存收更新最後幾行（11）。

## v0.33.0（2026-12-22）— gui.py 拆成四個檔（功能不變）｜狀態：已推 pending

- 35 條的 32。用 AST 分析每個最上層名字用到誰：84 個名字（約 2,500 行）完全不碰 HubWindow／Card，所以可以單向拆：
  `gui_base.py`（1,279 行）← `gui_dialogs.py`（1,487）← `gui_cards.py`（1,134）← `gui.py`（4,470，原本 8,195）。程式碼原封不動搬，只有檔頭的 import 和 `__all__` 是新的。
- 測試一行都沒改、全部通過（含讀 gui.py 原始碼的那幾個）；`patch.object(gui, "open_path"…)` 靠 gui.py 最下面的 `_Facade` 同步到各個檔。新 `tests/test_gui_split.py`（3 個）。
- **給其他對話：之後改畫面，先看東西在哪個檔**（小視窗＝gui_dialogs、卡片＝gui_cards、主視窗＝gui）；新的最上層名字要加進那個檔的 `__all__`。
- 還沒做：HubWindow 再拆成 mixin；測試檔依功能命名。

## v0.32.0（2026-12-22）— 狀態點、方向鍵、設定還原預設、只重畫有變的卡片｜狀態：已發佈

- 35 條的 1、3、17、31。查過不用做的：30（打開時卡片本來就先用 state.json 存的資料畫，檢查在背景）、8（背景收更新卡片已經有「a/b」和大約還要多久）、27。
- `gui.py`：`dot_state`、`Card.set_dot`／`edge`、`kb_*`、`on_key`、`SettingsDialog.DEFAULTS`／`changed_rows`／`reset_defaults`、`card_sig`、`refresh_cards(changed_only=)`。
- 還沒做：20、25（網站每軟體一頁）、29；26（RSS）等使用者決定；32（拆檔）、33、5、6、13、15、16、18 各自一版；11、14、34、35 要動別的 repo。
- 給其他對話（第 4 條）：使用者的 AI 連線開著時，`get_pending_summary` 會回每個軟體待收哪一版、能不能收、收不了的原因；開工前叫一次。各 repo 的 CLAUDE.md 還沒寫這條（等它們的 pending 收完）。
- 測試：`tests/test_v0320.py`（4 個）。

## v0.31.0（2026-12-22）— 確定收得了才顯示可以收；收不了給原因、一鍵複製給那個對話｜狀態：已推 pending

- 使用者 15:07 追加：「你要確定每個都可以收更新再顯示能收更新，不行就顯示原因或是紀錄讓我能到各個對話尋求改善」。
- `hub.py`：`FAIL_BLOCKS`、`view` 的 `receive_blocked`、`ask_text`；`gui.py`：卡片 `ask_btn`、`on_copy_ask`、`ready_count`、標題列文字、`LogDialog`「還是再收一次」。
- 給其他對話：收不了時使用者會貼一段「<軟體> v<版本> 在 Yeep Hub 收不了。原因：…」＋紀錄最後 40 行；修好推新的版本號，卡片就恢復可以收。
- 測試：`tests/test_v0310.py`（4 個）。

## v0.30.0（2026-12-22）— 搜尋打狀態、指令面板最近用過、圖示「先不要通知」、動態篩選、訊息收成一行｜狀態：已推 pending

- 35 條裡的 2、4、19、21、22、23（24 的通知合併在 v0.29.0）。都在 `yeephub/gui.py`，另外 `tray.py`（選單第 5 項）、`prefs.py`（`palette_recent`）。
- 這批還沒做：1（狀態點）、3（方向鍵在卡片間移動）、17（設定的預設值標記）——要動卡片排版和設定視窗，放下一版一起量排版。
- 測試：`tests/test_v0300.py`（6 個）。

## v0.29.0（2026-12-22）— 收更新時間估得準、只有本機沒過會直接說、疊版提示、get_pending_summary｜狀態：已推 pending

- 7：`hub.receive` 用收更新紀錄的 finished 算花多久；`estimate.typical` 拿掉特別久的（使用者電腦上 Tallomi 有 8215、3847 秒兩筆是等按鍵）。
- 10：`receivelog.local_only`、`for_claude`；`LogDialog` 多「複製給 Claude」。
- 12：`Hub.pending_stack`、卡片標題。9：`start_receive` 的 no_cloud 說明。24：`tell_news` 多於 3 個只寫數量。
- 28：`Hub.pending_summary`、`ai/tools.py` 的 `get_pending_summary`。
- 測試：`tests/test_v0290.py`（7 個）。改的檔：yeephub/hub.py、gui.py、estimate.py、receivelog.py、ai/tools.py、release.json、README、CLAUDE.md 第 75 條。

## v0.28.0（2026-12-21）— Tallomi 也在背景收更新｜狀態：已發佈

- 使用者 2026-12-21 10:10 貼回改善建議清單＋「並且我希望收更新時在背景執行」。清單的 1～5 條和大部分細項 v0.24.0～v0.27.0 已經做完（其他對話）；
  還沒做的只剩 gui.py 拆檔、測試檔依功能命名（大，單獨一版）、主題的卡片圓角陰影（v0.26.0 說明過 Tk 做不好）。
- 背景收：Magic Tool、Magpie、Yeep Hub 本來就在背景；LowTempAnalysis、Inspectr、Notebook Launcher 認得 `YEEP_RECEIVE_CONFIRMED` 也在背景；
  只剩 Tallomi 一定開視窗。這版在 `docs/apps.json` 給 Tallomi 加 `confirm_marker: tools/receive_update.py`：Tallomi 的收更新加上那一行之後自動改成背景收。
- 要 Tallomi 的對話做（tallomi-dev `tools/receive_update.py`）：`CONFIRMED = os.environ.get("YEEP_RECEIVE_CONFIRMED") == "1"`，
  只用在「套用 Tallomi X？」和「要測試並發佈 X 嗎？」（`a.yes or CONFIRMED or ask(...)`）；沒有雲端、還原、再跑一次測試那幾題不動（背景時 EOF → 否）。
- 測試：`tests/test_v0120.py`、`tests/test_v0130.py` 不再讀真的 `D:\pennyworth`；`tests/__init__.py` 包住 `owner.honors_confirm`（暫存以外一律 False）；新 `TallomiBackgroundTest`。
- 改的檔：docs/apps.json、tests/__init__.py、tests/test_v0120.py、tests/test_v0130.py、release.json、README、CLAUDE.md 第 74 條。

## v0.27.0（2026-12-20）— 收更新前檢查：預設分支要是 main｜狀態：已推 pending

- 起因：2026-12-20 量測整合的對話發現 YeepHub 在 GitHub 上的預設分支被設成 `pending`（repo 一開始是空的、第一次推的是 pending），
  網頁、下載 ZIP、新的 clone 都會拿到還沒簽章的版本；原本的四項檢查都看不出來。使用者已在 Settings 改回 main，並同意加這項檢查。
- `yeephub/net.py`：`Net.default_branch(repo)`、`parse_default_branch(data)`：從 info/refs 第一行的 `symref=HEAD:refs/heads/<名字>` 讀（不算 API 額度）。
- `yeephub/receivecheck.py`：`default_branch_problem(app, net)`，`check()` 一開始先看；不是 main → `bad`（沒有待收也說）。
  只看 `owner.pending.kind == "branch"` 的軟體（Tallomi 的更新包不看）；讀不到（沒網路、私人 repo、舊的 Net）就跳過，不擋收更新。
  Yeep Hub「⋯」→「收更新前檢查」和 `tools/check_receive.py` 共用，所以兩邊都有。體檢（`Hub.health`）照第 30 條只看本機、不連網，所以沒加在體檢。
- 測試：`tests/test_check_receive.py` 的 `DefaultBranchTest`（解析、不是 main → bad、main／讀不到 → 照舊、Tallomi 不看）。
- 還沒做：量測引擎私人 repo（`Yeep112/LowTempAnalysis-Measure`）的卡片和「🔒 私人」標記，等那個 repo 第一版（有 yeep.json、收更新 bat）推上去再加；
  網站要跳過私人 repo 的卡片（不在公開網站露出私人 repo 的名字）。「預設分支／雜湊演算法」的判斷之後要搬進 yeep-core 讓各軟體共用（要先有 yeep-core 的推送授權）。

## v0.26.0（2026-12-18）— 展示模式、apps.json 以 yeep.json 為準、截圖捲到才讀、規則分節、紀錄狀態整理｜狀態：已推 pending

- 改善建議 Doc 的「隱私：展示模式」「整合：apps.json 以各軟體的 yeep.json 為準」「流暢度：截圖用到才讀」「收納：CLAUDE.md 分節、worklog 整理、清掉沒用的檔」。
- 展示模式（`ui.present`）：「⋯」選單、Ctrl+K「展示模式」，標題列紫色「展示模式 ✕」點一下關掉。開著時藏起擁有者的東西（待發佈、收更新、體檢的擁有者表）、
  資料夾只寫最後一層、不顯示 Notebook 卡片資料。`Hub.present`／`show_owner`；gui.py 畫畫面的 `hub.owner_mode` 改用 `hub.show_owner`，背景工作（收更新、自動檢查）照舊看 `owner_mode`。
- apps.json 和 yeep.json：`localapps.SHARED`、`compare`、`compare_text`；`tools/make_yeep_json.py --check <id> <資料夾>`、`--github`（讀各軟體 main 的 yeep.json，
  404／沒網路跳過，不一樣就 exit 1）；雲端 Linux 多一步跑 `--github`。擁有者的體檢在本機資料夾的 yeep.json 和 apps.json 不一樣時提醒（`Hub.yeep_json_diff`）。
  目前 6 個公開的都一樣，Tallomi 是私人的跳過。
- 截圖捲到才讀：`Card.fit` 對不在畫面裡的卡片先放一樣大的空白圖（`Images.best_size`／`blank`），`ScrollFrame.on_view` 捲動時 80 ms 後 `_lazy_shots` 補上。
- CLAUDE.md：第 1～72 條照主題分 8 節（號碼不變）；第 1 條改成 yeep.json 為準、第 20 條首頁的部分指到第 71 條；加第 73 條。舊寫法搬到新的 `docs/rules-archive.md`。
- 整理：這份紀錄 v0.4.0～v0.23.1 的「已推 pending」改成已發佈（main 已到 v0.23.1）。拿掉從 v0.9.1 起誤放進 repo 的 `--shots/` 資料夾（125 張截圖、8 MB，沒有地方用到）。
- 改的檔：`yeephub/gui.py`、`yeephub/hub.py`、`yeephub/localapps.py`、`tools/make_yeep_json.py`、`.github/workflows/test.yml`、新 `tests/test_v0260.py`、README、CLAUDE.md、新 `docs/rules-archive.md`。
- 沒做（理由）：gui.py 拆檔、對話框用到才 import（gui.py 8000 行，拆要動全部測試，風險大，留給單獨一版）；主題卡片圓角陰影（Tk 畫不出真的陰影，假的會讓捲動變慢）；測試按功能分檔（只寫進規則，舊的不搬）。

## v0.25.0（2026-12-18）— Ctrl+K 樣品編號、收更新健康度、多久沒用、設定同步資料夾｜狀態：已推 pending

- 改善建議 Doc 的「整合：樣品編號跨軟體搜尋」「整合：設定備份到私人地方」「分析：收更新健康度」「分析：每週回顧加多久沒用」。
- Ctrl+K：`palette_sample_items`，打 901、P038 這種就列出 Magic Tool（樣品頁）／LowTempAnalysis／Notebook 打開；用的是 v0.17.0 的帶資料打開（收件匣訊息），對方沒開就幫你打開。
- 體檢：擁有者多「收更新（最近 10 次）」表，`hub.receive_stats`／`receive_stats_line`；沒過一半以上的那列用橘底。
- 這週小結：`hub.unused_apps`／`unused_text`；以前沒記安裝時間，所以從這一版開始算（沒開過的要裝滿 14 天才列）。
- 設定：「設定同步資料夾」一列（選資料夾…／現在存一次／不同步）。`prefs.build`（加 digest、machine）、`sync_save`、`sync_incoming`；
  打開 3 秒後 `sync_check`，每 20 分鐘和結束時存。另一台存的不一樣 → 通知列「要套用到這台嗎？」（套用／不要，用這台的）。
- 改的檔：`yeephub/gui.py`、`yeephub/hub.py`、`yeephub/prefs.py`、新 `tests/test_v0250.py`、README、CLAUDE.md 第 72 條。
- 測試：457 個 unittest 過；排版自我測試全部通過。
- 還沒做（下一版）：展示模式、apps.json 以 yeep.json 為準、截圖用到才讀、CLAUDE.md 分節、worklog 整理。

## v0.24.0（2026-12-18）— 首頁「今天」一列、有新版收成一行、深色標題列、AI 連線也轉 Magic Tool｜狀態：已推 pending

- 使用者 2026-12-18 14:01：「做你給的所有改善建議」（建議在 Claude Doc「Yeep Hub 與 Magic Tool 改善建議（2026-12-18）」）。這一版做排版／美觀／整合的幾項，其他排在下一版。
- 首頁：`dock_rows()` 把「有新版」「最近用過」合成「今天」一列（有新版的在前、同軟體只一次），第二列「★ 常用」；沒釘選時虛線提示「＋ 按卡片的 ☆ 釘選」。
  磚塊下面的說明改成「N 條說明」（以前截斷第一條，看不懂）。
- 卡片的有新版：預設一行（版本、「更新」、「▾」選單、「▾ N 條說明」）；展開才列說明、大小時間、稍後／先不要這一版／暫停 1 週、「▴ 收起」。
- 外觀：深色主題加 glass／field 顏色，上方按鈕、搜尋框、動態島不再是白的；淺色主題動態島用白底。篩選列後面加分隔線，
  「版本紀錄」「指令」改 ghost，「體檢」沒事是 ghost、有要注意的才是彩色 chip（`fg_override`）。版本紀錄的「跳到卡片」連結不再底線到前面的空白。
- AI 連線：`yeephub/ai/mcp_server.py` 的 `PEERS` 加 Magic Tool（`proto: "line"`、`ai_link.json`、Linux `~/.magictool`），`_peer_line` 送 token，清單 op list、呼叫加 content。
  Magic Tool 那邊 v0.75.0 才回 op list（同一天推 pending）。
- 改的檔：`yeephub/gui.py`、`yeephub/ai/mcp_server.py`、`tests/__init__.py`（YEEP_PEER_MT_INFO 指到暫存）、`tests/test_home.py`、`tests/test_gui.py`、新 `tests/test_v0240.py`、README、CLAUDE.md 第 71 條。
- 測試：全部 unittest 過；排版自我測試全部通過（125 張截圖，深色、560×420 都看過，沒有切掉、超出會捲）。
  完整跑時印出的「invalid command name …_bg_tick」在 origin/pending 原本就有（基準跑 8 行），不是這版造成的。
- 還沒做（下一版）：樣品編號 Ctrl+K、apps.json 以 yeep.json 為準、展示模式、設定備份到資料夾、收更新健康度、每週回顧「多久沒用」、截圖用到才載入、gui.py 拆檔。

## v0.23.1（2026-12-17）— 小視窗裡滾滑鼠主視窗不跟著動；修好 v0.23.0 在使用者電腦沒過的測試｜狀態：已發佈（main 已到 v0.23.1）

- 使用者 15:07 影片：在「上次收更新的紀錄」小視窗裡滾，後面的主視窗也一起捲。原因：主視窗 `ScrollFrame` 的滾輪是 `bind_all`，
  任何視窗裡的滾輪都會叫它。改成 `_mine(e)`：只有游標在主視窗裡才捲。
- 同一段影片裡看到 v0.23.0 收更新沒發佈：5 個測試（test_v080 的 3 個、test_v0230 的 2 個）沒過，都是同一個原因——
  測試把 `hub.marks` 打開，但示範資料其他軟體的開發資料夾是真的 `D:\pennyworth`，讀到使用者 14:32 在 Tallomi 真的收更新紀錄（24 小時內就會被說出來）。
  雲端沒有那些資料夾，所以雲端過、使用者電腦沒過。修法：`tests.helpers.isolate_marks`；`tests/__init__.py` 擋住暫存以外的收更新紀錄（雲端也會失敗，以後抓得到）。
- 版本：v0.23.0 沒發佈，pending 疊上這一版（v0.23.1，含 v0.23.0 的全部內容）。
- 測試：`tests/test_v0230.py` 加 `WheelTest`；test_v080、test_v0110、test_v0230 用 `isolate_marks`。

## v0.23.0（2026-12-17）— 收完就更新卡片，不等你關收更新視窗｜狀態：沒發佈（使用者電腦上 5 個測試沒過），併進 v0.23.1

- 使用者 2026-12-17 14:32 截圖：Tallomi 卡片和動態島寫「收更新視窗執行中…」，同時寫「資料夾的收更新正在收 v1.81.49：等它跑完再收」；
  動態卻記著 14:32 已發佈。原因：開視窗收更新（Tallomi 要問你，一定開視窗）時 Yeep Hub 等視窗關掉才算完，視窗停在「按任意鍵」就一直算執行中；
  而且 Tallomi 的收更新把這次記成「資料夾」，Yeep Hub 就以為是另一邊在收。使用者選「收完馬上更新卡片」。
- `owner.wait_receive`（新）、`run_receive(finished=)`；`Hub.receive` 記 `receiving`、`window_left`；`Hub.mark_done_since`、`_ours`；
  `view` 的 `receive_busy`、`receive_news` 跳過 Yeep Hub 自己正在收的那一次；`gui._run_receive` 的完成訊息多一句「看完可以關掉」。
- 測試：`tests/test_v0230.py`（7 個）。
- 還沒做：Tallomi 的收更新從 Yeep Hub 跑時記成「資料夾」（`RM.start` 沒拿到 `YEEP_RECEIVE_BY`？要在 Tallomi 的對話查）；Yeep Hub 這邊已經不會被它誤導。

## v0.22.0（2026-12-16）— 點通知就更新、發佈後自動更新、間隔 1／2／5 分鐘（用電池放慢）、網站 🆕｜狀態：已發佈（main 已到 v0.23.1）

- 使用者 2026-12-16 00:24 貼回上一版的「下一步可以改進的」四條，全部做成這一版。
- 點通知就更新：`gui.notify(update=)`、`on_tray("balloon")` 直接 `start_update`；只有一個軟體有新版時通知寫「點這裡就更新」。Windows 氣球放不了按鈕（不裝套件），所以點通知＝按鈕。
- 發佈後自動更新：`ui.auto_update`（預設關，同事電腦自己打開）；`HubWindow.auto_update`（preflight → update／stage＋你關掉時裝／stage 等下次打開），`tell_news` 先走它、只說結果；打開開關時現在有新版的也一起更新（`tell_news_pending_updates`）。
- 間隔：`hub.QUICK_CHOICES`、`quick_every`、`quick_interval`；新檔 `yeephub/power.py`（用電池時 2 倍、至少 5 分鐘）；「⋯」改成子選單（1／2／5 分鐘、不要、說明一行）；`_fill_menu` 支援按不了的說明行。
- 網站：`docs/app.js` `isFresh`、`normalizeReleases` 多存 `released_at`、`renderCard` 標 🆕；`docs/style.css`；`docs/sw.js` CACHE v6。
- 設定備份：`prefs.UI_KEYS` 加 `quick_every`、`auto_update`。
- 測試：`tests/test_v0220.py`（6 個）、`tests/site.test.js` 加一個。
- 改的檔案：yeephub/gui.py、hub.py、power.py（新）、prefs.py、docs/app.js、style.css、sw.js、tests、release.json、README、CLAUDE.md（第 68 條）。
- 還沒做：自動更新目前只在「新版一發佈就通知」或打開時的檢查觸發；Release 型的軟體（launcher）沒有簽章，自動更新只靠版本號和啟動檔驗證。

## v0.21.0（2026-12-16）— 新版一發佈就通知（每 2 分鐘看一下分支清單）｜狀態：已發佈（main 已到 v0.23.1）

使用者 00:03：「從 yeephub 上傳的更新要馬上通知使用者，還有我自己都要馬上能更新」。以前別人的 Yeep Hub 要等打開時、每 4 小時、或叫出來時超過 6 小時才查。
- `net.py`：`heads_and_tags`（一次 info/refs 拿分支和標籤）、`parse_tags`／`_TAG_RE`（附註標籤的 `^{}` 那一行不算）。拿真的 Yeep112/inspectr-launcher 試過：最新標籤 1.6.0。
- `hub.py`：`QUICK_EVERY_S`（120）、`QUICK_WATCH_S`（20 分鐘）、`quick_on`、`_quick_kind`（main_release_json／github_release／tallomi_manifest）、`_newest_tag`、`quick_check`、`quick_after`；
  state 多 `quick_refs`、`quick_watch`、`quick_tags`。
- `gui.py`：`_quick_job`／`_quick_busy`、`schedule_quick_check`、`_quick_tick`（背景：quick_check → 有變才 refresh(only=) → quick_after；畫面：refresh_cards、tell_news、再排）、
  `toggle_quick`、「⋯」一行、設定視窗一個開關；`tell_news` 視窗開著時也在動態島說（以前只在藏在背景時通知）；`close` 取消 `_quick_job`；`main` 排第一次。
- `prefs.UI_KEYS` 加 `quick_check`。`tests/helpers.FakeNet.heads_and_tags`（refs 裡 "tags/…" 當標籤）、`tests/test_v0210.py`。
- 代價：每 2 分鐘 7 個小請求（每個幾 KB），不碰 API 額度；有變才多查那一個軟體。

## v0.20.0（2026-12-15）— 剛發佈網站還沒跟上不說「還沒發佈」、自動再查；Tallomi 沒跑雲端照實說原因｜狀態：已發佈（main 已到 v0.23.1）

使用者 16:34 轉來兩項（「要在 Yeep Hub 的對話改」）：收更新顯示「已發佈」後過幾分鐘自動再查網站，不要出現「比網站新・還沒發佈」；`check_receive.py` 照實說原因
（Tallomi worklog 1.81.27：更新包 ci 有 `reason`，Yeep Hub 還是一律寫「雲端額度用完」）。
- 原因一：收完馬上 `refresh(only=)`，網站還沒跟上——Tallomi 的 manifest 用分支名字 `main` 讀 raw（GitHub 快取最多 5 分鐘）；launcher 的 Release 要等 Actions 建；
  所以 `installed > latest` → `ahead` →「比網站新・還沒發佈」。
- `sources.published`（網站更新的那種）：先 `refs` 拿 main 的 sha 再讀 manifest（沒網路照舊直接停；refs 讀不到才退回分支名字）。
- `hub.py`：`JUST_PUBLISHED_S`、`PUBLISH_RECHECK_S`、`note_published`、`_published_rec`、`just_published`、`publish_recheck_due`、`publish_recheck_ids`；`receive` 發佈、`receive_news` 發佈時記；
  `view` 多 `just_published`（那段時間 `ahead` = False）。
- `gui.py`：卡片小標籤「剛發佈・網站更新中」（info）；`_pub_job`、`schedule_publish_recheck`（`refresh_cards` 最後叫）、`_publish_recheck_tick`（背景 `refresh(only=)`）。
- 原因二：`sources.NO_CLOUD_WHY`／`no_cloud_text`（Tallomi ci.reason）；passed 時 `runner == self-hosted`／`tier == quick` 寫出來；`owner.can_receive` 的 no_cloud 用 `ci_text`（卡片和 `check_receive.py` 同一句）。
- `tests/test_hub.py` 的 Tallomi manifest 改成用 sha 的那份；新的 `tests/test_v0200.py`。

## v0.19.0（2026-12-15）— 背景收更新時捲動不卡｜狀態：已發佈（main 已到 v0.23.1）

使用者 13:02 傳影片「捲動頁面卡頓」（4K 螢幕、四欄、正在背景收 Yeep Hub，動態島一直跳測試的輸出）。量影片：捲動 0.3～0.8 秒才重畫一次。
- 原因：背景收更新每印一行就丟一個 `recvline` 給畫面，`_poll` 每 0.1 秒把佇列整個清掉，每一行都 `card.say`（卡片重新排版）、`update_btn_progress`、`island_changed`、`update_tray_tip`、
  `receive_left`（讀紀錄算中位數）。測試一秒好幾百行 → 主執行緒一直在畫進度，捲動排不到。
- `gui.py`：`RECV_UI_MS = 400`、`_recv_pending`／`_recv_job`／`_recv_last`、`_flush_recv`（每個軟體只留最後一行、最多 0.4 秒一次、字一樣不動）、
  `_apply_progress`（下載／安裝進度每一輪每個軟體只畫最後一筆）；`_poll` 處理某個軟體的結果前先畫它的進度、丟掉它還沒畫的那一行（收完不會又跳回進度）。
- 測試 `tests/test_v0190.py`：3000 行只改一次卡片、0.4 秒內來的到時間一起更新、一樣的字不動、收完之後的那一行丟掉、500 筆下載進度只畫一次。
- CLAUDE.md 第 65 條：以後背景執行緒一直丟東西給畫面的功能都要這樣併在一起。
- **v0.16.0～v0.18.0 在使用者電腦上收不了的原因**（01:47、11:30、11:44、13:11 四次都是「這台電腦上的測試沒過」，雲端每次都過）：
  `tests/test_v0120.py` 的 `test_which_apps_run_in_background` 用示範資料（開發資料夾是真的路徑 D:\LowTempAnalysis、D:\inspectr-launcher…），
  期望這三個「要開視窗問」。使用者收了 LowTempAnalysis v2.53.0、Inspectr v1.5.6、Notebook Launcher v1.2.3 之後，那些資料夾的收更新已經認得
  `YEEP_RECEIVE_CONFIRMED`（`owner.honors_confirm` 讀到真的檔）→ 可以在背景收 → 測試沒過。違反第 10 條（測試不能碰使用者真的東西）。
  改成這三個的 clone 換成暫存資料夾：沒有標記 → 開視窗；放了標記 → 可以背景收。用「D:\ 開頭的都認得」模擬使用者電腦跑過：改之前重現同一個錯、改之後過。
- 雲端 Mac 第一次沒過：`test_v0120` 的 `test_background_receive_shows_progress` 假收更新印一行、睡 0.3 秒就結束；Mac 慢的時候那一行和結果擠在同一輪 `_poll`，
  新的做法照設計丟掉最後一行 → 測試看不到。改成假收更新等卡片真的顯示那一行才結束（不靠睡多久）。
  使用者電腦是 **Python 3.14**（雲端是 3.9 和 windows-latest 的版本），之後雲端可以考慮多一台 3.14。

## v0.18.0（2026-12-15）— 共用外觀、「軟體間」清掉已拿走的／過期灰掉、Inspectr 和 Notebook 帶資料、Linux 排版自我測試不再 BadAlloc｜狀態：已發佈（main 已到 v0.23.1）

使用者 10:49 貼回上一輪的改進清單 7 項（「Magic Tool 接上收訊息…」到「yeep-core 也放一份 claim 分支自動清理」）。
同一批：yeep-core 1.7.0、LowTempAnalysis v2.55.0、Magic Tool v0.65.0、Magpie v0.6.0、Inspectr v1.6.0、Notebook Launcher v1.3.0。

- vendor yeep-core 1.7.0（`yeepmsg.forget_taken`、`clear_prefs`）。
- 第 3 項共用外觀：`hub.py` `share_look_on`／`share_font`／`push_look`／`set_share_look`／`set_share_font`、`FONT_CHOICES`；`gui.py` `on_looks` 多一個勾選和「其他軟體的字大小」子選單、
  `toggle_share_look`／`set_share_font`、`switch_rows` 的 `share_look`、`build()` 一開始 `push_look`（換外觀、跟著系統換深淺色都會走到）；`prefs.UI_KEYS` 加 `share_look`、`share_font`。
- 第 5 項：`msg_log(now=)` 多 `expired`；`forget_taken_msgs`；`ActivityDialog.show_msgs` 上面一行統計＋「清掉已拿走的（N）」（沒有就 `off`）、過期的整列灰色。
- 第 2 項 Hub 這邊：`docs/apps.json` Inspectr `accepts: ["db"]`、Notebook Launcher `["notebook", "sample"]`；`CTX_NAMES` 多 db、notebook、folder；`docs/integration.md`。
  `tests/test_v0170.py` 的 handoffs 期望跟著改（LowTempAnalysis 現在也能帶到 Inspectr、Notebook）。
- 第 6 項 BadAlloc：用 xtrace 找到是 `CreatePixmap 412×47191`——捲動區裡的 Frame（40 個假軟體、150%、一欄）超過 X 的 32767。
  Tk 在 X11 畫 Frame 底色會開一張一樣大的 pixmap → `tall_bg()`：X11 上捲動區、分組的 Frame 不畫底色（後面是同顏色的 canvas），Windows／Mac 不變。
  另外兩個讓它更高的原因一起修：`card_width()` 視窗還沒排好時回 120（字換行成一條）、`Card.fit` 的左邊距在卡片被撐寬時量成比欄寬還大（換行寬度變 100）。
  現在 `xvfb-run`（預設 640×480）跑整套自我測試也過。
- 測試 `tests/test_v0180.py`。

## v0.17.0（2026-12-15）— 軟體之間：帶資料打開、新版通知、動態「軟體間」、格式比對、一個 AI 連線看全部｜狀態：已發佈（main 已到 v0.23.1）

使用者 2026-12-14 22:55「還有軟體間溝通流暢」（清單 21～30）、12-15 09:15「繼續 且其他對話也在同步修改中」。
同時推了 yeep-core 1.6.0（`yeepmsg`）、LowTempAnalysis v2.54.0（收訊息、樣品編號、readOnlyHint）。

- vendor yeep-core 1.6.0（多 `yeepmsg`）。格式比對改用 `yeepmsg.announce／announced`（第一次推時用即時數據的 `meta`，改到 hubstatus，LowTempAnalysis 的雲端因為共用程式指紋對不上沒過，改掉了）。
- `hub.py`：`send_msg`、`handoffs`、`open_with`、`msg_log`、`tell_updated`（`receive` 發佈後、`receive_news` 資料夾那邊發佈後）、`_compat_issues`（體檢）。
- `config.validate`：`accepts`；`docs/apps.json`：LowTempAnalysis `db, run, folder, sample`、Magic Tool `sample`。
- `gui.py`：`handoff`、卡片「⋯」「用 X 打開（…）」、指令面板、`ActivityDialog.show_msgs`／`_chips`（「軟體間」）、體檢 `fix: check`、`KIND_ICON` msg。
- `ai/mcp_server.py`：`PEERS`、`peer_info_path`、`peer_tools`、`peer_call`、`_tools_list`／`_call` 接上；只轉 readOnlyHint 的。
- `tests/__init__.py`：`YEEP_MSG_DIR`、`YEEP_PEER_LTA_INFO`。測試 `tests/test_v0170.py`（假的 LowTempAnalysis AI 連線，確認修改的工具從來沒送過去）。`docs/integration.md`「軟體之間」。
- **清單 21～30 這次做了的**：22（帶資料打開，LowTempAnalysis 收）、23（yeep-core yeepmsg）、24（收件匣，對方沒開也收得到）、27（新版通知，LowTempAnalysis 收）、
  28（AI 轉 LowTempAnalysis 只能看的）、29（格式比對）、30（動態「軟體間」）；21 本來就有（Magic Tool 寫 sample、LowTempAnalysis 這版也寫）。
- **還沒做**：Magic Tool 收訊息（open sample、updated）、readOnlyHint、`announce`——等 Magic Tool「切頁變快」的對話推完 v0.64.0 再接（docs/shared-code.md 也要和 LowTempAnalysis 一樣）；
  25（Magpie、兩個 launcher 寫即時數據）；26（共用外觀：yeep-core 有 `read_prefs／write_prefs`，但各軟體還沒有對應的深色／字大小設定可以跟，先不做開關，免得按了沒反應）。

## v0.16.0（2026-12-15）— 更新處理和功能：好幾版備份、下載斷線再試、跳過的版本說明、收更新排時間、一鍵組合、動態匯出、網站待收｜狀態：已發佈（main 已到 v0.23.1）

使用者 22:58 貼回的清單「二、更新處理」6～10、「四、功能優化」16～20；00:54「繼續更新吧」。

- **6 更新前看改了什麼**：`sources.notes_between`；卡片的更新區塊跳過好幾版時列出每一版（收起只放前 3 條，點「這版改了什麼」展開）。
- **7 下載再試一次＋續傳**：`Net.download(resume=)`（Range、206、前段算進 SHA-256；斷線時檔案留著、`NetError.partial`）、`Net._open(extra=)`；`Hub._download_retry`、`RETRY_WAIT_S`。
- **8 留好幾版**：`installer.Installer(keep=)`、`backups`／`trim`／`_shift_older`／`_drop_newest`／`rollback(steps=)`、`KEEP_*`；`Hub.set_rollback_keep`／`backup_summary`／`rollback(steps=)`、`view["backups"]`；
  `housekeep` 照設定 trim；`gui.RollbackDialog`、`start_rollback(steps=, ask=)`、`backup_text`、設定視窗「留幾版」；`prefs.UI_KEYS` 加 rollback_keep。
- **9 收更新排時間**：`next_time`、`receive_remind_at`／`set_receive_remind`／`ask_receive_remind`／`schedule_receive_remind`／`receive_remind`、`ReceiveBatchDialog.schedule`；close 取消 `_remind_job`。
- **10 估時間**：`estimate.RECENT`／`expected`／`remaining_text`、`Card.receive_left`、`recv_t0`。
- **16 打開更快**：本來就是先畫上次存的、300 ms 後才在背景連網；這版記下打開花幾秒（`Hub.note_startup`、`startup_stats`、`_startup_issue`；`main` 的 `t_start`），體檢看得到、變慢提醒。
- **17 Ctrl+K**：`HubWindow.palette_deep_items`、`Palette.matches` 打兩個字以上才找。
- **18 一鍵組合**：`Hub.app_sets`／`add_to_set`／`remove_from_set`／`sets_of`；`draw_dock` 的「組合」列、`open_app_set`、`set_menu`、`ask_add_to_set`、卡片「⋯」、指令面板；自我測試的 40 個假軟體也放兩個組合。
- **19 動態匯出**：`Hub.report_text`；`ActivityDialog.copy`／`export`。
- **20 網站待收**：`docs/app.js` `pendingSource`／`pendingVersion`／`summarizeRuns`／`pendingLine`／`loadPending`、`style.css` `.pending`、`sw.js` CACHE v5；`tests/site.test.js`。
- 順手：`_Dialog` 的說明跟著視窗寬度換行（以前固定 560，右邊會被切掉）。測試：`tests/test_v0160.py`。CLAUDE.md 第 60～62 條。
- **還沒做**：軟體間溝通 21～30（v0.17.0＋yeep-core；要一起改 LowTempAnalysis、Magic Tool、Magpie、兩個 launcher，Tallomi 的部分等 Tallomi 的對話）。

## v0.15.0（2026-12-14）— 收更新的固定入口、排法三段、分組收合、互動式按鈕、設定開關、AI 連線分清楚沒開的原因｜狀態：已發佈（main 已到 v0.23.1）

使用者 22:58 貼回的清單（排版 1～5、介面 11～15、按鈕 32、36～40），23:10「Yeep Hub 除了幫各個軟體更新外，也要有地方可以收更新」，
23:11 問「連不上時分不出 Yeep Hub 沒開還是 AI 連線沒開，要怎麼改善」（5 項一起做），23:14「只想讓 Yeep Hub 在背景執行並且常開 AI 連線」。
v0.14.0 使用者 23:25 收了、已發佈；確認過按 ✕ 之後 AI 還連得到（背景執行有生效）。

- **收更新的地方**：`gui.py` `recv_btn`、`pending_count`、`ReceiveBatchDialog`（標題改「收更新」、`only`、`one_btns`、「收更新前檢查」）。
- **排版**：`VIEW_MODES`／`set_view_mode`／`view_mode`／`_load_view_prefs`、`Card.side`／`main_action`、卡片按鈕貼底（row 5 weight）、`toggle_group`／`group_title`／`_head_wrap`、
  `dialog_geometry`／`remember_dialog`／`parse_geometry`／`fit_geometry`、`_hdr_labels`（很窄時標題列按鈕只留符號）。
- **介面**：`chip_colors`、「開著」（`Hub.running_now`）「離線」標籤、`Card.fade_in`、外觀 `auto`（`resolve_theme`／`follow_system_theme`）、`empty_state`／`draw_empty`、`letter_icon`。
- **按鈕**：`Btn.off`／`reason`／`set_progress`／`ring`／`ring_color`、`Tip`、`Card.update_btn_progress`／`receive_reason`、`Switch`、`SettingsDialog`／`switch_rows`／`open_settings`、`motion_ok`／`toggle_motion`。
- **AI 連線**：`ai/mcp_server.py` `hub_status`／`why_not_connected`／`offline_call`／`_offline_hub`；`ai/tools.py` `connection`／`t_connection`（`get_connection`）、`OFFLINE_OK`、`run_offline`；
  `instance.py` 多 `ai_ask`；`gui.py` `ai_asked`。
- `prefs.py`：`UI_KEYS` 多 list、groups_closed、reduce_motion、auto_check_time（dlg_geo、autostart_* 不放）。
- 測試：`tests/test_v0150.py`；自我測試多「列表」排法（40 個假軟體、三種縮放）。CLAUDE.md 第 57～59 條。
- 00:10 追加（使用者：「除了 Tallomi 都加上去吧」）：`claim/` 分支改由 GitHub Actions 自動刪——`.github/workflows/claim-cleanup.yml`、`.github/claim_cleanup.py`、
  `tests/test_claim_cleanup.py`。每次推 pending／發佈到 main 時，從 commit 第一行找出最大的版本號，`claim/<版本>` ≤ 它的刪掉，比較大的留著；只碰 `claim/x.y.z`。
  Claude 在雲端刪不了分支（代理擋，HTTP 403）。Magic Tool、LowTempAnalysis、Magpie、兩個 launcher 放同一份。
- 雲端第一次沒過（Linux：`korean 精簡 560x420 動態島超出標題列`）：`_draw_header` 裡為了量按鈕寬度呼叫了 `update_idletasks`，把還沒處理的改大小先做掉，
  這一輪用的寬度就是舊的。改成 `_hdr_btn_width`（每顆按鈕 `winfo_reqwidth` 加起來），`_draw_header` 裡不能再呼叫 `update_idletasks`。
- **還沒做**（清單剩下的）：更新處理 6～10、功能 16～20 → v0.16.0；軟體間溝通 21～30 → v0.17.0＋yeep-core（Tallomi 的部分等 Tallomi 的對話）。
- **做不到、照實說的**：Tk 沒有半透明，卡片「淡入」是外框顏色漸變；小標籤是方角（Tk 的 Label 畫不出圓角，圓角只做在自動圖示和開關上）。

## v0.14.0（2026-12-14）— 圖示顯示收更新進度、錯誤紀錄進體檢、檢查時間自己填、整批收一個總結、開機延後｜狀態：已發佈（main 已到 v0.23.1）

使用者 22:51 貼回改進清單 2～6（第 1 項 Tallomi 接上等 Tallomi 的對話）。之後 22:58 又貼回 36 項（排版、更新處理、介面、功能、軟體間溝通、按鈕），
分成 v0.15.0（排版 1～5、介面 11～15、按鈕 32、36～40）、v0.16.0（更新處理 6～10、功能 16～20）、v0.17.0＋yeep-core（軟體間溝通 21～30）做。

- `tray.py`：`progress_tip`、`Tray.set_tip`（WM_SET_TIP → NIM_MODIFY/NIF_TIP）。`gui.py`：`update_tray_tip`（recvline、收完時叫）。
- `hub.py`：`write_error`、`recent_errors`、`error_issue`、`errors_seen`、`error_log_path`；`health()` 多一行 `fix: errorlog`。`gui.py`：`open_error_log`、`LogDialog(kind="error")`、`HealthDialog.fix`。
- `gui.py`：`parse_hhmm`、`check_time`／`check_label`／`set_check_time`／`ask_check_time`；`batch_note`／`batch_note_app`，`batch_summary` 藏在背景時跳一個通知；`ReceiveBatchDialog` 每列寫背景收或開視窗。
- `autostart.py`：`DELAY_S`、`delay_args`、`parse_delay`、`run_command／command／enable／refresh_if_enabled(delay=)`；`gui.py`：`_autostart_delay`、`toggle_autostart_delay`、`main` 的 `--delay`。
- 測試：`tests/test_v0140.py`。CLAUDE.md 第 56 條。

## v0.13.0（2026-12-14）— 長久在背景開著（像 Tallomi）、問過就不再問、看進度、點通知、檢查間隔｜狀態：已發佈（main 已到 v0.23.1）

使用者 22:16 貼回改進清單（1～6），22:23「我想讓 yeephub 像 tallomi 一樣可以長久在背景執行」。第 1 項（Magpie、launcher 留最後幾行）、
第 2 項（LowTempAnalysis、launcher 認得 `YEEP_RECEIVE_CONFIRMED`）在那幾個 repo 做（併進它們還沒收的版本）；第 6 項（Tallomi）等 Tallomi 的對話。

- **長久在背景**（參考 Tallomi 的 `app/autostart.py`、`app/tray.py`）：`autostart` 改用 HKCU Run 登錄值（`run_command`、`refresh_if_enabled`、`disabled_by_windows`、
  `note_background_start`；舊的「啟動」資料夾捷徑會刪掉）；`_setup_autostart`（Windows 第一次打開新版自動打開一次）；`tray` 剛登入時重試、點通知；
  `log_error`（`report_callback_exception`）；`maybe_restart_self`／`_spawn_background`／`_disk_version`（收了自己的更新在背景換新版）；不是擁有者也 `bg_watch`。
- **問過就不再問**：`owner.run_receive(confirmed=)`、`honors_confirm`、`CONFIRM_ENV`；`Hub.receive_in_background(confirmed=)`、`Hub.receive(confirmed=)`；
  `start_receive(by_ai=)`、AI 的 `t_receive_update` 用 `by_ai=True`；apps.json LowTempAnalysis／Inspectr／Notebook Launcher 加 `owner.confirm_marker`。
- **看進度**：`Card.on_receive_progress`、`LogDialog(live=True)`；**點通知**：`notify(app=, open_log=)`、`on_tray("balloon")`；**檢查間隔**：`CHECK_CHOICES`、`check_every`、`next_check_secs`、`set_check_every`。
- 測試：`tests/test_v0130.py`（假的 winreg 測登錄值）；舊測試的假 `hub.receive` 都收 `**kw`。CLAUDE.md 第 2、53～55 條。

## v0.12.0（2026-12-14）— 收更新在背景跑、在背景自動檢查更新、你關掉時自動更新｜狀態：已發佈（main 已到 v0.23.1）

使用者 20:53「更新移到背景去」，問了之後選：下載安裝在背景做、收更新視窗不跳出來、自動檢查更新。

- **收更新在背景跑**：`owner.background_command`／`run_receive(background=, on_line=)`／`pump_output`／`decode_line`；`Hub.receive_in_background`、`Hub.receive(background=, on_line=)`；
  卡片顯示每一行進度（佇列 `recvline`）、確認視窗說在背景收或為什麼開視窗。apps.json 的 Tallomi、LowTempAnalysis、Inspectr、Notebook Launcher 加 `owner.receive_asks: true`
  （它們的收更新會 `input()`／`Read-Host`；launcher 的 Read-Host 在背景會把空的當成「Enter＝是」直接發佈，所以一定開視窗）。CLAUDE.md 第 51 條。
- **自動檢查更新**：`schedule_auto_check`（每 4 小時，「⋯」可以關，離線模式不查）、`Hub.news_to_tell`（同一版只說一次）、`tell_news`（藏在背景才跳通知）。CLAUDE.md 第 2 條。
- **你關掉時自動更新**：`ask_running` 第一個選項、`Hub.set_install_on_close`／`install_on_close`／`install_when_closed`、`start_close_watch`／`_close_tick`；
  一般更新在背景裝好時藏著也跳通知。CLAUDE.md 第 52 條。
- 測試：`tests/test_v0120.py`。
- **還沒做**：LowTempAnalysis、Magic Tool 的 `mcpconfig`（加進 Claude Desktop 前檢查）和收更新最後幾行（yeep-core 1.5.0）——下一步；Magpie、launcher 的最後幾行。

## v0.11.0（2026-12-14）— 右下角小圖示、開機自動啟動、背景時收完跳通知、AI 連線記住、資料夾收的那次也有原因｜狀態：已發佈（main 已到 v0.23.1）

使用者 20:45 貼回改進清單（1～6）。

- **右下角小圖示**（第 1 項）：`yeephub/tray.py`（新，ctypes：看不到的視窗收訊息、Shell_NotifyIcon、右鍵選單 TrackPopupMenu、TaskbarCreated 重新加）。
  `close_mode` 多 `tray`（有圖示時是預設，藏起來不佔工作列）；`on_tray`；`main()` 放上去，`close()` 拿掉。
- **開機自動啟動**（第 2 項）：`yeephub/autostart.py`（新；Windows「啟動」資料夾的 .lnk、Mac LaunchAgents、Linux autostart），`--background` 開好就藏起來；
  「⋯」→「開機時在背景開 Yeep Hub」。開機那次已經有一個開著 → `instance` ping，什麼都不做。
- **背景時收完跳通知**（第 5 項）：`bg_watch`／`_bg_tick`（藏起來才排，每 30 秒讀收更新紀錄，叫出來就停；`<Unmap>` 用 Tcl `%W` 過濾）、`notify`（圖示的氣球；沒有圖示改動態島）；
  從 Yeep Hub 收的那次，藏著時也跳。
- **AI 連線記住**（第 6 項）：`ui.ai_auto`（按「開啟」「中斷」時記）、`restore_ai`、「⋯」→「AI 連線跟著 Yeep Hub 一起開」。
- **資料夾雙擊收的那次也有原因**（第 4 項）：yeep-core 1.5.0（`receivemark.Capture`、`finish(tail=)`），重新 vendor；`tools/receive.py` 把印出來的最後幾行存進紀錄；
  `Hub._folder_mark`、`receive_fail`／`receive_tail`／`receive_news` 用它。
- **使用者 21:12 收 v0.10.0 沒過（298 個 2 個沒過，沒發佈），這版一起修**：
  - `test_real_console_tail`：測試的假收更新 bat 是 UTF-8 中文＋`chcp 65001`，cmd 換 code page 後讀錯行（「測測」被當成指令）；雲端碰巧過。
    改成 bat 只放 ASCII、中文交給 Python 印。存畫面的功能本身是好的（那幾行都存到了）。
  - `test_opening_window_is_not_a_drag`：使用者電腦收更新時很忙，開視窗本身就超過 1.5 秒（`_live` 已經是 True）。測試改成自己設 `_live = False`。
  - v0.10.0 沒發佈，內容都在這一版（release.json 的 history 保留 0.10.0 那一段）。
- 第 3 項（LowTempAnalysis、Magic Tool 改用 `mcpconfig`）和第 4 項的那兩個軟體：在它們的 repo 做（見各自的 worklog）。
- 測試：`tests/test_v0110.py`；`tests/test_receive.py` 檢查紀錄有最後幾行；`tests/__init__.py` 的 `YEEPHUB_AUTOSTART_DIR`。
  Windows 真的放圖示的測試（`TrayTest.test_real_tray`）雲端沒有工作列時可能放不上去，只檢查不會當掉。
- **還沒做**：Magpie、兩個 launcher 的收更新也存最後幾行（launcher 是 PowerShell，要另外寫）；Tallomi 接 receivemark（等那邊的對話）。

## v0.10.0（2026-12-14）— 一直在背景開著、拖曳改大小不卡、收更新沒發佈的原因、Claude Desktop 設定不被蓋掉｜狀態：已發佈（main 已到 v0.23.1）

使用者 19:41 貼回改進清單（1～15）＋「放大縮小頁面會卡頓」，20:03 加「yeephub 改成可以一直在背景執行 不用關」。
做了第 1～12 項（Yeep Hub）；第 13（Tallomi 接 receivemark）、14（Magic Tool 介面流暢度門檻）是那兩個軟體的對話的事，
第 15（yeep-core 雲端測試）等每月額度重置。第 9 項的 LowTempAnalysis、Magic Tool 部分還沒做（見下面「還沒做」）。

- **拖曳改大小卡**：量了一下（Linux xvfb，7 個軟體）拖曳每一格 99 ms → 24 ms。原因：每一下都把每張卡片的漸層重畫 32 格、重新換行、換截圖、
  常用列整個重建、標題列重畫；`root.bind("<Configure>")` 讓每個子元件改大小都叫一次 Python（幾千次）。
  修：`_note_resize`／`defer`／`settle`（第一下照常；連續改時貴的工作記著、停下來 160 ms 做一次）、漸層用 `canvas.scale` 拉長、
  視窗的 Configure 用 Tcl `%W` 過濾、常用列的格子寬度用 `DockTile.est_width` 算（以前 `update_idletasks` 等整個視窗排版，最大化一下 0.17 秒）。
  `_pump` 會 `settle_all()`（自我測試量排版前）。CLAUDE.md 第 46 條。
- **一直在背景開著**（使用者 20:03）：視窗 ✕ → `on_close_button`（預設縮到工作列；`close_mode` 可以改 hide／quit），第一次說一聲怎麼真的結束；
  「⋯」和 Ctrl+K 有「結束 Yeep Hub」（`quit_app`）。新的 `yeephub/instance.py`：同一台電腦只開一個（127.0.0.1 隨機埠＋金鑰，只認 show／open），
  再從捷徑打開就叫出開著的那個。叫出來時離上次檢查超過 6 小時就再查一次（不是輪詢）。Yeep Hub 自己的檔案比正在跑的新 → 卡片提醒結束再打開。
  Mac：Dock 圖示叫回來（`::tk::mac::ReopenApplication`）。CLAUDE.md 第 2 條改寫。
- **收更新沒發佈的原因**（第 1、2、8 項）：`yeephub/receivelog.py`（新）、`yeephub/console_tail.ps1`（新，ASCII）、`owner.receive_command(log=)`、
  `Hub.receive` 存 `why`／`tail`、`Hub.receive_fail`／`receive_tail`／`last_receive`；卡片寫原因、下一步、「再收一次」「看紀錄」（`LogDialog(kind="receive")`）；
  AI `get_receive_log` 加 reason／next_step、新工具 `get_receive_tail`（只讀）、`get_state` 加 `last_receive_failed`。CLAUDE.md 第 45 條。
  Windows 真的開主控台存最後幾行的測試：`tests/test_v0100.py::ReceiveCommandTest.test_real_console_tail`（只在雲端 Windows 跑）。
- **這台電腦比已發佈的新**（第 3 項）：每個軟體都看（以前只有 Tallomi），「同事拿不到」；`view["ahead"]`、AI `not_published_yet`。
- **一個一個收的總結**（第 4 項）：`BatchSummaryDialog`、`_batch_results`；**等最久的排前面**（第 11 項）：`Hub.note_pending`／`pending_since`（state.json 的 `pending_seen`）。
- **Claude Desktop 的設定**（第 5、6、7、9 項）：yeep-core 1.4.0 `mcpconfig`（新），重新 vendor；`ai/mcp_server.py` 改用它；
  `AiDialog.on_desktop` 先看 Claude Desktop 開著沒、`_desktop_add` 寫完再讀確認；打開時 `check_desktop_config`；`Bridge.last_seen`。CLAUDE.md 第 47 條。
  測試用 `YEEP_CLAUDE_CONFIG`（`tests/__init__.py`）。
- **有新版一句話、這週小結**（第 10、12 項）：`update_highlight`、`one_line`、`DockTile(note=)`；`Hub.weekly_lines`、動態視窗「這週小結」、「⋯」選單。
- 測試：`tests/test_v0100.py`（26 項）；自我測試加「一個一個收的總結」「收更新的紀錄」和一張沒發佈的卡片。
- **還沒做**：
  - 第 9 項的 LowTempAnalysis、Magic Tool：它們的「加進 Claude Desktop」改用 yeep-core 1.4.0 `mcpconfig`（先看 Claude Desktop 開著沒、寫完再讀確認）。
    要重新 vendor（LowTempAnalysis 要另開 v2.53.0；Magic Tool 的 pending v0.64.0 還沒收，可以併進去）。
  - 系統匣圖示（右下角）：Tk 沒有，要用 ctypes 呼叫 Shell_NotifyIcon，之後再做；現在是縮在工作列。
  - 開機自動啟動 Yeep Hub（要的話加一個選項，寫「啟動」資料夾的捷徑）。

## v0.9.1（2026-12-14）— Tallomi 的卡片也有收更新｜狀態：已發佈（main 已到 v0.23.1）

使用者 16:00 截圖；v0.9.0 在這之前已經收了（main c7e6795），所以另開 v0.9.1。

- **17:23 使用者電腦收 v0.9.1 沒過（271 個測試 3 個沒過，沒發佈）**：
  - `test_gui.test_receive_button_disabled_when_ci_failed`（yeephub 的收更新按鈕灰掉）、`test_v080…test_card_follows_the_other_side_receiving`（排了 `_mark_job`）：
    示範資料的開發資料夾是真的路徑 `D:\YeepHub`；使用者正在收 Yeep Hub → 那裡的 `.git/yeep-receive.json` 寫著「正在收」→ 測試讀到了。
    更糟的是測試的 `hub.receive(popen=假的)` 會在真的 `D:\…\.git` 留 Mac 用的一次性標記。修：`Hub.marks`（demo 設 False）擋住所有 receivemark 的讀寫
    （view、receive、receive_news、receive_marks_changed、receiving_now、receivecheck.local_reason、owner.run_receive 的 `mark=`）；要測的測試用暫存資料夾自己打開。
    新測試 `test_demo_never_touches_real_dev_folders`（demo 走過每一條路都不碰 receivemark）。
  - `test_zz_cleanup`：使用者電腦暫存裡有以前中斷的測試留下的 `yeephub-demo-*`、`yeephub-testdata-*` → 每次都擋。改成只算這一輪留下的（`YEEPHUB_TEST_START`），
    以前留下、超過一小時的順便刪掉。
  - 順便：`tests/test_taskbar.py` 開檔沒關（ResourceWarning）。
- **16:44 使用者貼回清單（4 項）**：
  - 推送前檢查搬進 yeep-core（1.3.0 `prepush`，重新 vendor）；`tools/prepush.py` 改成呼叫它。各軟體的 `tools/prepush.py` 在它們自己的 repo。
  - 體檢「正常」那一行：`Hub.health_ok`（擁有者：收更新按鈕 N 個都有／哪幾個沒有），`HealthDialog` 最上面綠色一行；不放進 `health()`（篩選列數的是要注意的）。
  - 正在跑的版本：即時數據 `running: {version, pid}`（`status.parse`）→ `Hub.running_old`（pid 活著、版本不同）→ 卡片黃色一行「開著的是 v…，關掉再打開」；`docs/integration.md` 說明。Tallomi 那邊之後接（1.81.25 收完）。
  - 收更新前檢查：判斷搬到 `yeephub/receivecheck.py`（`check` GitHub、`local_reason` 這台電腦、`combine`），`tools/check_receive.py` 改用它；
    `Hub.receive_check`、`ReceiveCheckDialog`（背景查、可以直接接「一個一個收」），「⋯」選單和 Ctrl+K 都有（擁有者才有）。中文沒空格：說明用換行分開（Tk 只在空格斷行）。
  - 測試：`tests/test_v080.py`（ReceiveHealthTest、ReceiveChainTest 多 4 項）、自我測試加「收更新前檢查」視窗（每種外觀都拍、量按鈕沒被切掉）。
- **16:22 使用者貼回清單（第 1～3 項；第 4 項是 Tallomi 的，記到 tallomi-dev 的長期待辦，1.81.25 收完再做）**：
  - 收更新按鈕檢查：`Hub._receive_health` 多一項「資料夾在、但不是 git 副本」（只在擁有者電腦；`owner.needs_git` 的才算，Tallomi 不算）。測試 `ReceiveHealthTest`。
  - 推送前檢查：新工具 `tools/prepush.py`（`git fetch` 後檢查 release.json 比 origin/main 新、HEAD 接在 origin/pending 後面），`tests/test_prepush.py`；CLAUDE.md「發佈流程」寫上推之前先跑。
  - Tallomi 卡片版本：`這台電腦 v…`；`sources.newer(installed, 網站版本)` → 狀態標籤「比網站新・還沒發佈」，說明那行提醒 Tallomi 開著要重開。
    （原因：Yeep Hub 讀 `D:\pennyworth\app\config.py`＝硬碟上的檔案 1.81.24；Tallomi 畫面顯示的是開啟時載入的 1.81.23；網站上 1.81.23。三個都對，只是說的不一樣。）測試 `ReceiveChainTest.test_tallomi_card_says_files_newer_than_website`。

- **Tallomi 卡片沒有收更新**（使用者 16:00 截圖）：`owner.detect` 要求開發資料夾有 `.git`，但 Tallomi 的開發資料夾是程式資料夾 `D:\pennyworth`（收更新套用更新包，不是 git 副本）→ 認不出擁有者。
  新增 `owner.needs_git`／`dev_folder_ok`（pending 是 `tallomi_update_json` 的不用 .git），`Hub._receive_health` 一起用；Mac 的一次性標記只放在有 .git 的資料夾。CLAUDE.md 第 6 條。測試 `tests/test_misc.py::OwnerTest`。
  （`tools/check_receive.py` 在雲端跑、不看這台電腦的資料夾，所以之前說「Tallomi 可以收」沒發現這個。）

## v0.9.0（2026-12-14）— 高解析度截圖、換螢幕重排、一個一個收、{sample} 下拉、Mac .app 的 yeep.json｜狀態：已發佈（main c7e6795）

使用者 11:14 貼回 v0.8.0 的「可以改進」清單。開工時以為 v0.8.0 還沒收、併進 v0.8.0 推了 6f17246（commit 寫 v0.8.0）；推完才看到 main 已經是 v0.8.0（f3600d8，使用者收了），所以下一個 commit 改成 v0.9.0（release.json、這一段）。沒 --force。

- 高解析度截圖：`tools/capture_shots.py` 多做 `<id>-w480／800／960／1280.png`（全彩，原圖夠寬才做）；`shots_from_log.py` 收這些、寫 `docs/shots/sizes.json`；
  桌面 `Images.variants`／`best`（挑放得下的最大一張原尺寸顯示，全部太大才退回 `fit`）；網站 `shotSrcset`（`start()` 讀 sizes.json）。CLAUDE.md 第 15 條。
- 換螢幕：`set_dpi_aware` 改 per-monitor（2）；`taskbar.window_dpi`；`HubWindow._on_root_conf` 排 `_dpi_job`（0.4 秒）→ `check_dpi`：改 tk scaling、`Fonts` 每個字重設 size、`rebuild()`。第 38 條。
- 一個一個收：`receive_cards`／`receive_text`／`receive_next`／`_chain_next`；ActivityDialog 本週回顧下面「✦ 一個一個收」、指令面板也有；`weekly_hello` 也說還有幾個沒收。第 39 條。
- `{sample}` 下拉：`Hub.live_context`、`context_history`、`remember_context` 記 `ui.ctx_hist`；`ask_text(choices=)` 用 ttk.Combobox；
  以前「記住的值直接用、之後不再問」改成「軟體沒說就問，下拉預設上次的」。第 40 條。
- Mac .app：`localapps.manifest_path`／`install_folder`、`read` 標 `_bundle`、`to_app` 換成 .app 所在的資料夾；`discover` 已經是它的就不再加。第 41 條。
- 截圖：6f17246 的 `[shots]` 被下一次推送取消，改用 Actions → 截圖 → Run workflow（49207318663）。`shots_from_log.py` 拿全部 7 個軟體：640 那張重拍 + 高解析度版（Magpie、Inspectr 的原圖不到 1280 寬，只到 960），`docs/shots/sizes.json` 自動產生。每張最大的都打開看過（假資料、示範帳本、合成 .db）。docs/shots 合計約 4 MB。
- 雲端 Windows（兩台）`test_v070.EventsHealthTest` 偶發失敗：同一個時間的動態順序反過來（Windows 時鐘約 15 ms 才跳）。`Hub.events` 同時間時後記的排前面，測試加一段固定時間的。
- **借用已登入的 GitHub 帳號**（使用者 12:03 收 v0.9.0：「讀不到雲端測試結果（HTTP Error 403: rate limit exceeded）」；使用者同意借用）：yeep-core 1.2.0 `ghauth` 重新 vendor（`--modules layoutcheck,netstate,tmpfiles,updater_base,vendor,ghauth`）。`Net._open` 在 api.github.com 加 Authorization、401 → forget 再試；`rate_limited` 改用 ghauth 的。`tools/receive.py`：`ci_status(opener=)` 借用、認得 ratelimit；第 2 步 ratelimit → 等到恢復（最多再多 45 分鐘），error 再試 5 次。`tests/__init__.py` 設 `YEEP_NO_GH_TOKEN=1`；`Net.use_token` 測試環境預設關。測試：`tests/test_receive.py::ReceiveRateLimitTest`、`tests/test_sources.py` 一項。CLAUDE.md 第 43 條、`發佈與更新.md`。
  注意：使用者這次收是用他電腦上舊的 v0.8.0 的 receive.py，所以這一版要等次數恢復才收得了；收完以後才會用上新的。
- **GitHub 查詢次數**（使用者 11:39 從 Yeep Hub 收 LowTempAnalysis，等雲端 83 秒後「讀不到 GitHub 上的測試結果」）：沒登入的 GitHub API 一小時 60 次，Yeep Hub 每次檢查每個軟體都問 check-runs、compare，加上收更新每 20 秒問一次，很快就用完。`Net(done=)`：跑完的 check-runs、兩邊都是 sha 的 compare 記在 state.json 的 `net_done`（最多 80 筆），下次不再問；403／429 + `X-RateLimit-Remaining: 0` → NetError「查詢次數用完了，HH:MM 恢復」（`ratelimit=True`）。LowTempAnalysis 那邊的收更新也改成會等（v2.52.0）。`tests/test_sources.py` 兩項。
- **收更新前的檢查**（使用者 11:32：想從 Yeep Hub 一次收、每次都要確認收更新能用）：新工具 `tools/check_receive.py`（和卡片的收更新按鈕同一套判斷，
  另外查 pending 接在 main 後面（compare）、pending 上有收更新 bat），`tests/test_check_receive.py`（假的 Net）。CLAUDE.md 第 42 條、`發佈與更新.md`。
  「一次收」照 multi-chat 規則第 5 條還是一次一個：用「一個一個收」，每個先問、收完自動問下一個。
- **一個一個收改成先勾好再收**（使用者 12:01 清單第 1 項）：`gui.ReceiveBatchDialog`（勾選、預計時間 `estimate.fmt_range`、雲端狀態、收不了的灰掉寫原因、點整列都能勾）
  → `HubWindow.start_batch`（先問一次網路）→ `_batch_next`／`_batch_done`；`hub.receive(auto_close=True)` → `owner.receive_command` 的 `timeout /t 20`，視窗自己關才接得下去；
  沒發佈就整批停。舊的 `receive_next`（每個都問）留著，指令面板和動態的按鈕改開勾選視窗。第 39 條。測試：`tests/test_v080.py::ReceiveChainTest`（5 項）、`tests/test_launch.py`。
- **兩邊收更新互相提醒**（使用者 12:35）：yeep-core 1.3.0 `receivemark` 重新 vendor（多 receivemark）。`tools/receive.py` 包一層：開始 `RM.start`
  （另一邊正在收 → 不開始）、印「上次收更新」、結束 `finish`／沒東西可收 `cancel`。`owner.run_receive` 加 `YEEP_RECEIVE_BY=yeephub`；
  `Hub.view` 的 `receive_busy`／`receive_last`（正在收就不能按）、`Hub.receive` 擋、`Hub.receive_news`（`receive_seen`，24 小時內、資料夾收的才說）；
  `HubWindow.refresh_data` 說一次並在背景重查那幾個。卡片寫「上次收更新：…」。CLAUDE.md 第 44 條。
  測試：`tests/test_receive.py`（紀錄、Busy、cancel、沒發佈）、`tests/test_v080.py::ReceiveBothSidesTest`。各軟體的收更新也接上（LTA、Magic Tool、Magpie、兩個 launcher；Tallomi 等 1.81.24 收完）。
- **雲端檢查漏洞**（12:20 跑 `check_receive.py` 發現）：Yeep Hub 推完，「截圖」workflow 的兩個 job 跑完了，「測試」workflow 還在排隊（concurrency 等上一次），
  它的 job 還沒建出來，check-runs 只看得到兩項 → 「全部通過（2 項）」。收更新照這個判斷會沒測就發佈。修：check-runs 都跑完時再查
  `actions/runs?head_sha=`，有 workflow 沒跑完就是 running（`net.queued_workflows`、`tools/receive.py::ci_status`），沒跑完也不記進 `net_done`。
  Magic Tool（測試＋AI 程式審查兩個 workflow）一樣修；LTA、Magpie、兩個 launcher 只有一個 workflow，沒有 job 時是 none，本來就安全。
- **13:11 清單（第 3、4、6、7 項）**：
  - Mac：yeep-core receivemark 加一次性標記（`mark_hub`／`clear_hub_mark`，`by_now(folder=)`），重新 vendor；`owner.run_receive` 先留標記、跑完清掉。
  - 卡片跟著另一邊的收更新：`Hub.receive_marks_changed`（mtime）、`Hub.receiving_now`；`HubWindow.watch_receiving`／`_mark_tick`（有人在收才每 10 秒看一次，收完就停）、`refresh_cards` 後也看一次；`close()` 取消。
  - 網站截圖一律 WebP（480、800 也是；桌面的 480／800 另留 PNG）：`shots_from_log.exts_for`、`DESKTOP_PNG`；`app.js` `WEBP_WIDTHS` 四種；現有 14 張轉好。
  - Launcher 的收更新也看排隊中的 workflow（那兩個 repo 自己做）。
  - 測試：`tests/test_v080.py::ReceiveChainTest`（卡片跟著另一邊、Mac 標記）、`tests/test_shots.py`、`tests/test_config.py`、`tests/site.test.js`。
- 使用者 12:29：「從各個資料夾收更新的功能也保留」→ 沒拿掉（Yeep Hub 跑的就是同一個 bat），寫進 CLAUDE.md 第 39 條和 `發佈與更新.md`，以後不能讓 bat 依賴 Yeep Hub。
- **網站的大張截圖改 WebP**（12:01 第 2 項）：`shots_from_log.py` 的 `WEBP_WIDTHS`（960、1280）、`ext_for`、`to_webp`（Pillow，q86）、`webp_size`；
  換格式時把舊的 PNG 拿掉；`write_sizes` 認 .webp。`app.js` 的 `shotSrcset` 用一樣的 `WEBP_WIDTHS`；`sw.js` CACHE v4。桌面版 `Images.variants` 只認 PNG（最大 800）。
  現有的 12 張轉好：docs/shots 3.7 MB → 2.2 MB（960／1280 那 12 張 2.2 MB → 0.6 MB），打開看過字還是清楚。測試：`tests/test_shots.py`、`tests/test_config.py`、`tests/site.test.js`。
- **體檢查收更新**（12:01 第 5 項）：`sources.main_relation`（compare：ahead／behind／identical／diverged），`pending()` 多 `main_relation`；
  `owner.can_receive` 看到 diverged 就擋（收更新會停在那一步）；`Hub._receive_health`。第 42 條。測試：`tests/test_sources.py`、`tests/test_v080.py::ReceiveHealthTest`。
- 第一次推上去雲端 Windows（兩台）`test_moved_to_other_monitor` 失敗：測試假設查不到 DPI，真的 Windows 查到 96（反而證明 `window_dpi` 在 Windows 上能用）。測試改成先記下真的值、再換成假的查法。
- 順便：`textfix` 的 after_idle 排在主視窗上（小視窗馬上關掉時不會印「invalid command name …_to_end」）；`tests/test_shots.py` 沒關的檔。
- 測試：`tests/test_v080.py`（ContextHistory、下拉、ReceiveChainTest、換螢幕、截圖挑選、MacBundleTest）、`tests/test_shots.py`、`tests/test_config.py`、`tests/test_taskbar.py`、`tests/site.test.js`。

## v0.8.0（2026-12-14）— 每週回顧、卡片拖曳排序、外掛帶樣品編號、迷你列左右與記住位置、體檢查 Python 和捷徑、網站接上說明頁｜狀態：已發佈（main f3600d8）

使用者 12/14 把 v0.7.0「下一步可以改進的」2～8 項交代下來（第 1 項：六個軟體各放 yeep.json、寫即時數據，在各軟體自己的 repo 做）。
接在 v0.7.0（pending 81a41e9）後面，同一個對話；沒推 claim（同前）。

- **每週回顧**（`Hub.week_start`／`weekly`／`weekly_text`）：從動態算這週（星期一 0 點起）打開次數、最常用、更新、還原、收更新（發佈幾次）、開不起來；
  `ActivityDialog` 最上面「本週回顧」＋上週；`HubWindow.weekly_hello`：新的一週第一次打開，動態島說上週回顧（`ui.week_seen`，一週一次）。
  AI `get_state` 多 `this_week`。指令面板「本週回顧」。
- **卡片拖曳換位置**（第 35 條）：`Hub.move_card`／`custom_order`；`HubWindow.drag_start/drag_move/drag_end`（名字、圖示、標題列）、`card_at`、
  `nudge_card`（卡片「⋯ 更多」往前／往後一格）；排序三種 `SORTS`（常用、名稱、自訂），`ordered()` 多 `custom`。
- **按鈕的 `{名字}`**（第 34 條）：`status.parse` 多 `context`（最多 8 個）；`plugins.placeholders`／`fill`（`SAFE_VALUE`）；
  `Hub.action_context`／`remember_context`；卡片按鈕顯示現在的值（不知道時顯示「樣品編號」）；`run_action(ask=)` 缺值時問、記住。
- **迷你列**（`MiniBar` 重寫）：`ui.minibar` 記 side、y、h；上面 ⋮⋮ 拖曳上下移、下面 ═ 改高度（`drag_start` 先固定目前位置，改高度時上緣不動）；
  右鍵：貼左／右邊、回到預設、回到完整的 Yeep Hub；拖曳中不縮回。
- **體檢**（第 36 條）：`Hub._python_problem`（bat 提到 python／conda、資料夾沒有 .venv、`_find_python` 找不到）、
  `Hub._bad_shortcuts`（桌面、開始功能表、工作列的「<名字>.lnk」指到不存在的地方）；`shortcuts.target_of`／`read_target` 讀 .lnk 的 LinkInfo 本機路徑（Unicode 優先）或工作資料夾。
- **網站**（第 37 條）：新頁 `docs/connect.html`、`app.js` 的 `yeepJsonExample`／`renderConnect`／`startConnect`；首頁下面加連結；`sw.js` CACHE v3、SHELL 加 connect.html。
- 文件：README「v0.8.0 新增」、docs/integration.md（context、`{sample}`）、CLAUDE.md 第 34–37 條。
- 測試：新檔 `tests/test_v080.py`（自己做 .lnk 測讀捷徑）、`tests/site.test.js` 多一項。
- 截圖：commit 88ef74e 加 `[shots]` 重拍，截圖工作 49195514520 成功；`tools/shots_from_log.py --only yeephub` 只拿 `docs/shots/yeephub.png`（640×400，假資料，打開看過：首頁三列、篩選列、卡片都在），其他軟體的圖沒動。
- **高解析度螢幕字糊**（使用者 10:10 回報「文字解析度不夠高」，附 150% 以上縮放的截圖）：原因是程式沒宣告 DPI awareness，
  Windows 把整個視窗當 96 DPI 的圖片放大。`taskbar.set_dpi_aware()`（shcore.SetProcessDpiAwareness(1)，舊 Windows 用 user32.SetProcessDPIAware；
  `YEEPHUB_NO_DPI=1` 可關）在 `gui.main()` 開 Tk 之前呼叫；之後 Tk 自己依 DPI 算 tk scaling，字用真的解析度畫。
  像素寫死的卡片寬度跟著放大：`HubWindow.ui_scale()`（tk scaling × 72 ÷ 96）、`columns_for(avail, compact, scale)`；自我測試的 150%（tk scaling 模擬）用同一個算法。
  只用 system aware（1），不用 per-monitor：Tk 8.6 不會處理視窗拖到另一個縮放不同的螢幕。測試：`tests/test_taskbar.py::DpiTest`、main 裡要在 tk.Tk() 之前。

## v0.7.0（2026-12-14）— yeep.json 和加入既有資料夾、卡片即時數據、外掛、動態、體檢、迷你列、整包搬家、閒置休眠｜狀態：已發佈（main 已到 v0.23.1）

接在 v0.6.0（pending 229ba22）後面，同一個對話（使用者 12/14 要求把比較表裡沒做的全部做完：#3、#5、#15、#17、#20、#21，再加一般整合平台沒有的功能）。
沒推 `claim/v0.7.0`（同 v0.6.0 的原因）。

- **yeep.json**（新檔 `localapps.py`，CLAUDE.md 第 28 條）：`read`／`validate`／`to_app`／`example`／`candidates`。
  `Hub.reload_local`、`add_folder`（id 跟 apps.json 一樣 → `set_folder`；認不出 yeep.json 時看是不是已知軟體裝在那裡）、`remove_local`、`discover`
  （打開 2.5 秒後在背景找一次已知資料夾旁邊一層）。自己加的軟體 `published.kind = local`：`refresh` 跳過、卡片寫「自己加的」、`card_status` 多 `local`。
  `Hub.apps()` 加上自己加的；`app()` 找不到 apps.json 的再找自己加的；`rename` 改用 `_base_app`。
  `tools/make_yeep_json.py` 產生各軟體的 yeep.json；repo 根目錄放一份 Yeep Hub 自己的（`tests` 檢查跟 apps.json 一致）。
- **即時數據**（新檔 `status.py`，第 29 條）：`Reader`（mtime 快取）、`parse`（限制個數和字數、7 天算舊資料）、`write`（給各軟體的範例）。
  `Hub.card_data`（可以全部關、每個軟體隱藏）、`card_data_changed`；卡片 `Card.draw_data`；視窗 `<FocusIn>` → `refresh_data`（有變的才重畫）。
  示範資料寫了 Tallomi、Magic Tool、LowTempAnalysis 三份（`demo.make`），`tests/__init__.py` 設 `YEEPHUB_STATUS_DIR`。
- **外掛**（新檔 `plugins.py`）：`plugins\*.json`，`clean_actions`（https、資料夾、文件）、`resolve_open`（程式檔不行）、`for_app`；
  `Hub.reload_plugins`／`set_plugin`／`make_example_plugin`／`actions`；`PluginsDialog`（停用、放範例、重新讀取、打開資料夾）。卡片按鈕 `run_action`。
- **動態**（`Hub.log_event`／`events`，第 30 條）：open、openfail、update、rollback、receive、clean、add、remove、folder、portable；`ActivityDialog`（依日子分組、依軟體篩選）。
- **體檢**（`Hub.health`、`HubWindow.health_issues` 3 秒快取）：資料夾不見、找不到啟動檔、上次沒開起來（`mark_open_failed`，打開成功就清掉）、
  讀不到版本號、磁碟剩不到 500 MB、排好的更新檔不見、yeep.json 壞掉；篩選列「♥ 體檢」、`HealthDialog`（選資料夾、看紀錄、跳到卡片）。
- **整包搬家**（新檔 `portable.py`，第 31 條）：`make_portable`（複製、不搬 downloads、state.json 裡的路徑改成新的、拿掉 staged）、`leave_portable`；
  `config.data_dir` 先看 `YeepHubData\`；`.gitignore` 加 `/YeepHubData*/`；開發資料夾不能用。
- **迷你列**（`MiniBar`，第 32 條）：主視窗 `withdraw`，overrideredirect＋topmost 的細條，碰到展開（64 px）、離開 0.7 秒縮回（6 px）；常用＋最近開過最多 12 個。
- **閒置休眠**：`<FocusOut>` 5 分鐘（`IDLE_MS`）→ `sleep()` 停標題列和卡片的 GIF；`<FocusIn>` → `wake()`。
- **首頁兩列只排一行**：「有新版」「最近開過」放不下的收成「＋N 個」（`shelf_more`；`d.update_idletasks()` 後量 reqwidth 才準）；常用列照舊可以換行。
- **標題列「⋯」**：迷你列、加入既有資料夾、外掛、即時數據開關、動態、體檢、整包搬家子選單、說明（docs/integration.md）。指令面板也加了這些。
- **AI**：`get_state`／`get_app` 多 `card_data`、`added_by_user`、`focus_mode`；新的只看工具 `get_health`、`get_activity`。
- **小視窗 `_Dialog`**（第 33 條）：自己的捲動（滾輪綁在小視窗上），不用 `ScrollFrame`（bind_all 會搶主視窗的滾輪）。
- 修 v0.6.0 寫法留下的同一種問題：`refresh_data`、`MiniBar.collapse` 直接呼叫時也取消排著的那次；`tests/test_v070.py` 每個視窗測試關掉後檢查沒有留下排著的工作。
- 自我測試：100% 那一輪多開動態、體檢、外掛、迷你列。
- 文件：新檔 `docs/integration.md`（yeep.json、即時數據、外掛的格式）、README「v0.7.0 新增」、CLAUDE.md 第 28–33 條。
- 測試：新檔 `tests/test_v070.py`（25 項）。
- 還沒做：各軟體自己的 repo 放 yeep.json、寫即時數據（要各軟體出新版；Yeep Hub 這邊已經準備好）。

## v0.6.0（2026-12-14）— 專注模式、改名字和圖示、啟動參數、完整開啟紀錄、設定備份、定期整理空間、離線排隊收更新｜狀態：已發佈（main 已到 v0.23.1）

使用者提的（2026-12-14）：「下一步可以改進的」8 項全做＋「市面整合平台優缺點比較」對照表裡還沒做的（#10、#14、#19 補完，#7、#16、#17 這版做；
#3、#5、#15、#20、#21 在 v0.7.0）＋「更新使用完的暫存也要記得定期清理」並寫進 repo。接在 v0.5.0（pending 589c89d）後面。
沒推 `claim/v0.6.0`：這個環境刪不掉 GitHub 的分支（auto mode 擋刪除），只有這一個對話在改 YeepHub。

- **修標題列重畫排程**（v0.5.0 的小 bug）：`build()`、換圖片時直接呼叫 `_draw_header()`，排著的那次（`after(30)`）沒有取消，
  視窗關掉後還會跑（測試印出 `invalid command name "…_draw_header"`）。現在排的是 `_header_tick`，`_draw_header` 開頭先取消排著的；
  `tests/test_v060.py::test_no_header_job_left_after_close` 檢查關掉後沒有留下。
- **整理空間**（新檔 `housekeep.py`，CLAUDE.md 第 23 條）：打開 Yeep Hub 時離上次超過一天才清一次（`main()` 1.5 秒後在背景跑一次），
  「⋯」→「整理空間」、指令面板「整理空間」馬上清；清了什麼寫在上面的提醒，累計空出多少存在 state.json 的 housekeep。
  系統暫存用 yeep-core 的 `tmpfiles.clean("yeephub-", 2 天)`：從 yeep-core 1.0.0 多 vendor 一個 `tmpfiles.py`（`_yeep_core.json` 跟著更新）。
- **改名字、換圖示**（`Hub.rename`、`set_icon`、`_overlay`；`gui.icon_of`）：存在 state.json 的 custom，`apps()`／`app()` 疊上去
  （`orig_name` 留著，指令面板用原本的名字也找得到）；改完 `HubWindow.rebuild()` 整個重畫。圖示照 `media.import_picture` 放 media/（`icon-<id>-時間`）。
- **啟動參數**（`Hub.set_launch_args`、`procs.split_args`、`procs.launch(args=)`）：一行、最多 300 字、`"有空白"` 算一個。
  Windows 的 bat 有參數時用 `cmd /d /s /c "\"bat\" 參數"`（兩對以上引號時 cmd /c 會吃掉頭尾）；exe 有參數時改用 Popen。沒參數完全照舊。
- **完整開啟紀錄**（`Hub.last_log`、`LogDialog`）：打開時另外寫 `<軟體>.log.info`（時間、啟動檔和參數、資料夾）；
  對話框顯示全部輸出（最多最後 200 KB），error／traceback／錯誤／失敗的行標紅，可以找字、複製全部、打開紀錄資料夾、用一般視窗開。
- **專注模式**（`Hub.focus_on/off/focus_until`；`HubWindow.focus_*`，CLAUDE.md 第 25 條）：1、2、4 小時或到我關掉；
  `show_flash` 不跳（`force=True` 例外）、「有新版」列不出現、卡片更新區只留一行＋「現在更新」、動態島寫「專注到 HH:MM」、標題旁「專注中 ✕」。
  到時間用一次 `after` 結束（最多排 24 小時後再看），`close()` 取消。
- **離線排隊收更新**（`Hub.queue_receive/unqueue_receive/receive_queue/online`、`HubWindow.check_queue`，第 26 條）：按收更新 → 確認 →
  背景問 `hub.online()`（`Net.probe`，測試時一律 False）→ 沒網路就問要不要排隊；卡片多「排隊等網路」和「取消排隊」。
  檢查更新成功（連上了）就在上面提醒第一個（「收 X」「取消排隊」「稍後」），收完自動拿掉、再提醒下一個。只提醒，不自動收。
- **卡片上看待收那一版的重點**：擁有者區塊顯示 worklog 這一版的標題和前 3 點（「▾ 還有 N 點」展開）。
- **設定備份**（新檔 `prefs.py`，第 27 條）：「⋯」→ 匯出／匯入設定（`.yeephub.json`，圖片 base64 放在裡面，一張超過 5 MB 不放）。
  不放安裝資料夾、AI 權限、擁有者的東西、快取、私鑰；匯入只收認得的欄位、軟體 id 要在清單裡、圖片照換圖片的規則檢查，檢查完才一次寫進去。
- **標題列「⋯」**（`settings_items`、`on_settings`）：專注模式（子選單）、整理空間、匯出／匯入設定、版本紀錄、打開 Yeep Hub 的資料夾。
  指令面板多了專注模式、整理空間、匯出／匯入設定。
- **問一行字的小視窗**（`ask_text`）：改名字、啟動參數用；有字數、Enter 確定、Esc 取消，游標在最後（textfix 的 bind_class 套到全部視窗）。
- 自我測試：125% 那一輪打開專注模式＋（擁有者）離線排隊的提醒，排版也不能被切；100% 那一輪打開「完整開啟紀錄」。
- 測試：新檔 `tests/test_v060.py`（17 項）；`tests/test_ai.py` 的視窗測試把 `hub.online` 換成有網路（收更新前會先問網路）。
- 文件：README「v0.6.0 新增」、CLAUDE.md 第 23–27 條、架構多 housekeep／prefs。
- 還沒做（v0.7.0）：yeep.json＋加入既有資料夾、卡片即時數據、外掛（只能宣告，不能執行程式）、整包搬家、螢幕邊緣小工具列、閒置休眠、首頁三列再精簡。

## v0.5.0（2026-12-14）— 首頁三列、Ctrl+K 指令面板、數字鍵和 Ctrl+Alt+Y、先不要這一版／暫停 1 週、版本紀錄｜狀態：已發佈（main 已到 v0.23.1）

使用者提的（2026-12-13 深夜，經過主對話轉來）：「下一步可以改進的」8 項全做，再參考「市面整合平台優缺點比較」，
一直出新版到台灣時間凌晨五點。這一版做 8 項裡的第 2、4、6、8 項；第 1、3、5、7 項在 v0.6.0。接在 v0.4.0（pending 476df43）後面。

- **首頁三列**（`HubWindow.shelf_apps`、`draw_dock`、`DockTile(sub=, shelf=)`）：有新版（擁有者把「待收」也放這列）→ 最近開過（`hub.recent`，30 天內，最多 6 個）→ 常用。
  寬視窗時列名放左邊、同一行接軟體（少佔高度），窄的放上面。有新版那列點了是跳到卡片（更新、收更新的按鈕在卡片上），其他列是打開。
  「✿ 外觀」裡可以關掉前兩列（ui.shelf_updates、ui.shelf_recent）。示範資料加兩筆「最近開過」（n=0，不影響排序）。
- **指令面板**（`Palette`、`palette_items`，Ctrl+K／Mac ⌘K，篩選列也有一顆）：軟體（打開／看）、有新版的「更新」「暫停 1 週」、擁有者的「收更新」、
  檢查更新、版本紀錄、四種外觀、精簡排法、AI 連線、搜尋、篩選。打字用空白分開的每個字都要對到（名字、id、說明、關鍵字），有事要做的排最前面。
  動作都是按卡片上同一個按鈕（收更新一樣跳確認）。
- **數字鍵 1–9**（`on_key`）：打開常用列的第幾個；焦點在輸入框、Ctrl 按著時不算。
- **全域快捷鍵 Ctrl+Alt+Y**（新檔 `hotkey.py`）：Windows 的 RegisterHotKey，另一個執行緒等 WM_HOTKEY，丟進畫面佇列 → `summon()` 叫到前面並開指令面板。
  只在 Yeep Hub 開著時，關掉送 WM_QUIT、UnregisterHotKey。被別的程式用了：不搶，指令面板下面說明。示範資料（測試、截圖）不註冊。
- **先不要這一版／暫停更新 1 週**（`hub.pause`、`unpause`、`paused_until`、狀態 `paused`）：卡片的有新版區多一顆「暫停更新 1 週」，「略過這一版」改名「先不要這一版」；
  暫停中卡片寫「vX 暫停到 12/21（一）」和「恢復更新」，「⋯ 更多」也有。過期自動恢復。AI 的 get_app 也看得到 paused_until、last_opened。
- **版本紀錄**（`VersionsDialog`）：「已發佈」每個軟體最新版、日期、release notes、你裝的是哪版；擁有者的「待收」：每個待收版本的 worklog 標題和重點、雲端測試狀態。點名字跳到卡片。
  重點來源：`sources.worklog_points` 從 pending 那個 commit 的 `docs/worklog.md` 找標題含版本號的一段（版本號前後不能接數字，1.2 不會對到 1.2.0），
  條列（含縮排的下一行）合成一點、最多 8 點、每點 140 字；沒有條列就用第一段。同一個 sha 只抓一次（state.json 的 worklogs，最多 30 筆）。Tallomi 用 update.json 的 notes。
- **截圖**：`--shot` 另外拍指令面板、版本紀錄（擁有者示範資料、日系外觀），給回報看；自我測試每種外觀開一次指令面板和版本紀錄。
- 測試：新檔 `tests/test_home.py`（worklog 解析、pending 抓 worklog 一次、暫停、最近開過、熱鍵、三列、指令面板、數字鍵、暫停按鈕、版本紀錄）。

## v0.4.0（2026-12-14）— 常用列、四種外觀、動態島、自己的圖片、工作列最近用過、AI 連線、修收更新誤判｜狀態：已發佈（main 已到 v0.23.1）

使用者提的（2026-12-13，都經過主對話轉來）：
v0.3.0 報告的 5 項（重拍 Yeep Hub 截圖、拍照模式用簡短路徑、舊捷徑提醒、工作列右鍵最近用過、`[shots]` 只看第一行）；
「介面像 Tallomi 一樣可以放圖片影片、卡片再美觀（日式動漫風、韓風）、最上面一列釘選常用的軟體、想想怎麼更吸引人」；
「卡片可以用漸層色、動態島」；LowTempAnalysis 收更新後卡片說「pending 還在」；
「讓 AI 看得到、操作這個軟體，跟其他一樣」，接著更正：「所有的更新都只有擁有者，也就是我才可以更新，使用者的 AI 只能閱讀」。
接在 v0.3.0（main = pending = 0dce1bd）後面，沒有別的對話在改 YeepHub。

- **常用列**（`gui.DockTile`、`HubWindow.draw_dock`、`hub.move_pin`）：釘選的軟體放在標題下面一列，點一下打開（裝了才開，沒裝跳到卡片），
  右鍵：打開／跳到卡片／往前移／往後移／取消釘選。名字依視窗寬度截短，狀態點（有更新、沒裝、等你收）。分組裡不再有「釘選」區。
- **外觀**（`THEMES`、`THEME_ORDER`、「✿ 外觀」選單）：清爽、深色、日系動漫（粉紫漸層＋星星）、韓系（奶茶色＋圓點），存在 ui.theme。
  卡片頂端一條軟體顏色→主題色的漸層（忙的時候變進度條）。裝飾都是程式畫的（`looks.draw_deco`），不用任何圖片素材。
- **動態島**（`looks.Island`）：標題列的黑色膠囊，平常是狀態一行；下載、收更新、打開時顯示每一件事和進度，滑過去展開、寬度有動畫。
- **自己的圖片**（`media.py`、`looks.Picture`、`looks.Anim`）：標題列、每張卡片都能換成自己的 PNG／GIF（GIF 會動，最多 90 張、20 MB），
  JPG／WebP／BMP 要有 Pillow（沒有就說明）。影片（mp4 等）Tk 放不了：說明可以用免費的 ScreenToGif 轉成 GIF。
  圖片複製到 `%LOCALAPPDATA%\YeepHub\media`，repo 不放任何有著作權的圖片。測試用 `demo.demo_gif()` 自己產生 GIF。
- **工作列最近用過**（`jumplist.py`、`jumplist.ps1`）：打開軟體後在背景更新 Windows 的跳躍清單；點了用 `YeepHub.pyw --open <id>` 在背景打開，不開 Hub 視窗；
  打不開才開視窗並在卡片寫原因。示範資料不碰真的清單。
- **舊捷徑提醒**（`shortcuts.py` 直接讀 .lnk，只讀不改）：打開時檢查桌面、開始功能表、工作列釘選的捷徑有沒有帶 AppUserModelID，沒有就在上面提醒，「重建捷徑」／「不再提醒」。
- **截圖**：拍照模式卡片顯示 apps.json 的預設資料夾（`demo.short_paths`），不露出暫存路徑；`shots.yml` 加 `gate` 工作，只看 commit 第一行有沒有 `[shots]`；
  capture_shots 另外印四種外觀的預覽（`preview-yeephub-<外觀>.png`，給回報用，不放進 repo）。
- **修收更新誤判**（`sources.already_released`、`net.compare`）：LowTempAnalysis 發佈時在 pending 上面多一個「vX 簽章」commit 才放上 main，pending 不刪；
  舊版只比 sha，以為還沒收（12/13 使用者收 v2.51.0 後看到「pending 還在」，其實已發佈：main 048816d 在 pending 679cee4 上面）。
  現在 sha 不同時問 GitHub compare（同一組只問一次），pending 落後或等於 main 就算發佈過了；問不到就照舊只比 sha。
- **收更新視窗留著**（`owner.receive_command`）：Windows 改成 `cmd /d /s /c "call "<bat>" & echo. & echo 收更新結束… & pause >nul"`，
  bat 本身還是不帶參數；跑完印一行、按任意鍵才關，沒發佈時看得到原因。卡片訊息也改成說「原因在收更新視窗最後幾行」。收更新紀錄存在 state.json 的 receive_log（最近 20 筆）。
- **AI 連線**（`yeephub/ai/`，照 LowTempAnalysis 的 lta/ai）：
  - `bridge.py`：只聽 127.0.0.1、每次開啟新的隨機金鑰（`ai_bridge.json`，Yeep Hub 資料夾），預設關閉；標題列「AI 連線」開／關，關掉 Yeep Hub 就斷。
  - `mcp_server.py`：`python -m yeephub mcp`（stdio MCP），「加進 Claude Desktop」（先備份 .bak，保留其他設定）、「複製 Claude Code 指令」。
  - `tools.py`：只看的有 get_state、get_app、get_receive_log、get_open_log、check_updates；操作的有 open_app、receive_update。
  - **只有擁有者的電腦能操作**（使用者 12/13）：`hub.ai_owner` = 有開發資料夾，而且有一個軟體的發佈私鑰是真的（`owner.key_verified`：私鑰算出的公鑰要等於 apps.json 的公鑰，
    跟 LowTempAnalysis 的 `is_owner` 一樣；私鑰只在這台電腦讀、不存不傳）。不是擁有者：工具清單沒有操作類、呼叫也會被擋、權限固定「只能看」。
    擁有者：只能看／每次先問／不用問。操作都是按同一個按鈕：按鈕灰色就不做；收更新一樣跳確認視窗，發佈前要使用者在收更新視窗按 Y（AI 不能代替）。
  - 測試 `tests/test_ai.py`：RFC 8032 公鑰、假金鑰不算、非擁有者不能收更新也不能打開（經過真的本機連線和 MCP）、權限三種、金鑰錯誤 403、
    `python -m yeephub mcp`、Claude Desktop 設定保留其他伺服器；真的開視窗從另一個執行緒呼叫工具（非擁有者被擋、擁有者按確定／取消、灰色按鈕不做）。
- 規則寫進 CLAUDE.md 第 6、16～19 條；README、發佈與更新.md 補說明。
- 還沒做：AI 看畫面截圖（Tk 沒有內建截圖，要 Pillow 或 Windows API）、影片（Tk 放不了）。

## v0.3.0（2026-12-13）— 工作列自己一格、Inspectr 截圖、截圖工具進 repo｜狀態：已發佈（使用者 12/13 收了）

使用者說（2026-12-13）：把 v0.2.0 報告裡「還可以改進的地方」直接做成下一版。接在 v0.2.0 後面（v0.2.0 已推 pending、使用者還沒收，pending 只疊不蓋）。
沒推 `claim/v0.3.0`：這個環境刪不掉 GitHub 的分支（`claim/v0.2.0`、`shots/1` 還留著，請使用者在 Branches 頁刪），只有這一個對話在改 YeepHub。

- **工作列**（使用者看到 Yeep Hub 和其他 pythonw 程式併在同一格）：
  - `yeephub/__init__.py` 加 `APP_ID = "Yeep112.YeepHub"`；新的 `yeephub/taskbar.py` 的 `set_app_id()` 呼叫 `SetCurrentProcessExplicitAppUserModelID`，
    `gui.main()` 在 `tk.Tk()` 之前呼叫（只影響 Yeep Hub 自己這個程式；它打開的軟體是別的程式，不受影響）。失敗只回傳 False。
  - 捷徑也要帶同一個 ID，釘選的捷徑和開著的視窗才是同一格：`tools/set_app_id.ps1`（只放 ASCII；用 C# 的 IPropertyStore 寫 System.AppUserModel.ID，
    `-Read` 可以讀回來），`tools/shortcut.py` 建完捷徑後呼叫，失敗只印警告（捷徑照樣能用）。
  - 測試 `tests/test_taskbar.py`：ID 兩處一致、只在 Windows 設、失敗不出錯、main 在開視窗前設；Windows 上真的建一個捷徑讀回 ID，並在新的 Python 裡讀回程式的 ID。
- **截圖工具進 repo**：
  - `tools/capture_shots.py`（v0.2.0 時放在暫時分支的那支，改成直接輸出網站格式 640×400 256 色，第一張就是網站用的；原圖放 `raw/`；`--only`）。
  - `tools/shot_inspectr.py`：Inspectr 改成在同一個 Python 裡用 Qt 開視窗、選日期、選一筆量測、展開資料結構，再用 `widget.grab()` 存圖；
    不用點螢幕，雲端和沒有螢幕的電腦都能拍。合成資料庫（NbSe2 junction／demo-sample-A，5 筆量測）建在暫存資料夾，狀態列改成只寫 demo.db，不露出路徑。
  - `tools/shots_from_log.py`：從 job log 取回圖，只收 `<id>.png` 名字和 640×400 的 PNG、長度要對。
  - `.github/workflows/shots.yml`：Run workflow 或 commit 訊息有 `[shots]` 才跑，其他時候是「略過」（收更新當作沒問題）；拍的步驟 continue-on-error，不會擋收更新。
  - 測試 `tests/test_shots.py`；`test_repo` 允許這兩支雲端才跑的工具 import playwright／numpy／qcodes／plottr。
- **Inspectr 截圖**：`docs/shots/inspectr.png` 換成有量測清單的畫面（第一個 commit 帶 `[shots]`，雲端 Windows 拍了全部 7 張，都看過；只換 Inspectr，其他和 v0.2.0 的一樣就沒換）。
- 規則寫進 CLAUDE.md 第 14、15 條；README、發佈與更新.md 加工作列和重拍截圖的說明。

## v0.2.0（2026-12-13）— 背景開啟、修收更新、新介面｜狀態：已發佈（和 v0.3.0 一起收）

使用者提的（2026-12-13）：開軟體會一起跳出黑色執行視窗；介面太單調，要美觀、實用、有新意；卡片放各軟體截圖；下載到一半可以取消；
Inspectr、Notebook Launcher 按「收更新」失敗（無法處理 MaxWaitSeconds 參數）；以後軟體會越來越多，要注意排版。

- **背景開啟**（`yeephub/procs.py`）：`launch_command()` Windows 的 bat 用 `cmd /d /c` + `CREATE_NO_WINDOW`（舊版用 `start`），`.pyw` 用 pythonw；
  stdin 接 DEVNULL、輸出寫到 `%LOCALAPPDATA%\YeepHub\logs\<id>.log`（`hub.log_path`，只留最近一次；檔案被佔用時另開一個）。`launch()` 回傳 (啟動檔, process)。
  `wait_early_exit(proc, 20)`：20 秒內非 0 結束 → 卡片顯示「開啟失敗」、紀錄最後幾行、「看紀錄」「用一般視窗開」（`launch_visible`，`cmd /d /k` 新視窗）。
  `hub.open()` 回傳 dict（used、proc、log）並記錄打開次數（排序用）。
- **收更新的錯**（`yeephub/owner.py`）：v0.1.0 用 `cmd /c start 收更新 /wait cmd /c <bat>`，「收更新」沒加引號，start 把它當程式名，
  `/wait cmd /c <路徑>` 全部變成 bat 的參數，Inspectr／Notebook Launcher 的 bat 用 `%*` 傳給 receive_update.ps1，`[int]$MaxWaitSeconds` 收到 "cmd" 就停。
  改成 `receive_command()`：Windows `cmd /d /c <bat>` + `CREATE_NEW_CONSOLE`，不帶參數。
  測試 `tests/test_launch.py`：apps.json 每個軟體的指令；Windows 上用 `tests/fixtures/receive_signature/`（和兩個啟動器一樣的 bat 最後一行與 param 區塊，2026-12-13 從它們的 repo 抄）真的跑一次；Linux 真的跑確認 0 個參數。
- **新介面**（`yeephub/gui.py` 全部重寫，還是只用 tkinter）：
  - 淺色／深色主題（第一次照 Windows 設定），漸層標題（靈感：Webgradients），配色照 Coolors 的方式挑一組藍紫主色＋狀態色。
  - 自己畫的按鈕（`Btn`，有滑過效果、鍵盤可用）、自動換行的 `Flow`、整頁捲動（標題和篩選也在捲動區裡，150% 縮放的小視窗也能捲）。
  - 卡片：截圖（沒有就用軟體顏色的色塊）、圖示、☆ 釘選、狀態標籤、更新說明、擁有者面板、「⋯ 更多」選單（換資料夾、打開資料夾、還原、看紀錄、用一般視窗開、GitHub）。
  - 分組（apps.json `hub.groups`；釘選的最前面，沒分組的放「其他」）、搜尋（Ctrl+F／Enter 打開第一個／Esc 清除）、篩選、排序（常用／名稱）、精簡模式。
  - 欄數：`columns_for()` 卡片最小 330 寬、最多 4 欄。
- **取消下載**：卡片進度條旁「取消下載」→ threading.Event → `net.download(cancel=)` 丟「已取消」、刪暫存檔，不動到軟體。
- **截圖**：`docs/shots/<id>.png`（640 寬，用假資料、暫存資料夾拍，Tallomi 是空的資料夾、先關掉新手設定，沒有個人資料）；`docs/icons/<id>.png`（128）。
  拍法：暫時的 `shots/1` 分支在雲端 Windows 跑 `tools/capture_shots.py`（clone 各公開 repo、用 demo 資料打開、Playwright 拍網頁），拍完刪掉分支，工具沒放進 repo。
  圖從 job log 的 base64 取回（這個環境下載 artifact 會被擋）。
- **很多軟體**：`demo.make(extra=N)` 產生假軟體（長名字、沒截圖、沒圖示、沒分組）；自我測試加 40 個假軟體 × 100%／150% × 卡片／精簡 × 560×420～1920×1040；
  網站測試也加 40 個假軟體。規則寫進 CLAUDE.md 第 9 條。
- **網站**：漸層標題、搜尋、分類按鈕、分組、卡片頂端軟體顏色、截圖 16:10、圖示（`assetUrl` 只收 `icons/`、`shots/` 簡單路徑）；`sw.js` 快取名 v2。
- 設計參考：使用者給的 Medium 文章（Collect UI、S5-Style、lapa、Reeoo、Coolors、Webgradients、Unsplash、Dribbble、Pinterest、Muzli）只拿想法；
  UX Pilot 要註冊帳號、免費額度不清楚，沒有用。
- 測試修改：`test_hub`、`test_misc` 跟著新的回傳值；`test_repo` 允許 Windows 才有的 winreg／msvcrt／_winapi；`test_gui` 用新的按鈕。
- 還沒做（v0.3.0 都做了）：捷徑的 AppUserModelID；Inspectr 截圖是空的清單；截圖工具沒放進 repo。

## v0.1.0（2026-12-13）— 第一版｜狀態：已發佈

規劃來自 claude.ai 的「軟體統整平台規劃」對話（那個對話用量用完、沒存到程式碼），這一版照當時說好的規格從頭寫。

- **清單**：`docs/apps.json`（唯一的清單，名字 `hub.name` 只寫這裡）。7 筆：Yeep Hub 自己、Tallomi、Magic Tool、LowTempAnalysis、Magpie、Inspectr、Notebook Launcher。
  各軟體的發佈方式（2026-12-13 讀各 repo 確認）：
  - Magic Tool、LowTempAnalysis、Magpie、Yeep Hub：main + `release.json`（Yeep Hub 下載 `codeload.github.com/<repo>/zip/<sha>`，固定在讀到的那個 commit）。
  - LowTempAnalysis：每一版有 Ed25519 簽章（`release_manifest.json` + `.sig`，公鑰 `lta/release_key.pub`）。
  - Inspectr、Notebook Launcher：GitHub Releases（tag v1.5.4 / v1.2.1，assets `*-windows.zip`、`*-macos.zip`）。
  - Tallomi：`Yeep112/tallomi` main 的 `manifest.json`，安裝和更新在 Tallomi 自己的網站；Yeep Hub 只顯示版本、連到網站、打開。
- **桌面版**：`YeepHub.pyw` → `yeephub/gui.py`（tkinter），大腦是 `yeephub/hub.py`。
  - 查版本：`sources.py`（git info/refs、raw.githubusercontent 不算 API 額度；只有 Releases、雲端測試結果、資料夾大小用 API，大小依 sha 快取）。
  - 更新：`installer.py`（驗證版本號／啟動檔／簽章 → 逐檔覆蓋、preserve 不動 → rollback/ 保留上一版 → 失敗恢復）。
  - 「下次開啟時更新」：先下載驗證存起來（staged），下次從 Yeep Hub 按「開啟」時先裝再開。
  - 軟體是不是開著：`procs.py`（Windows 用 PowerShell 的 Win32_Process 看指令列有沒有在那個資料夾裡）；「關掉並更新」用 `taskkill /PID`（不加 /F，等同按 ×）。
  - 估時間：`estimate.py`，用這台電腦過去的下載速度和安裝時間；還沒紀錄時用 0.5～5 MB/s；收更新用過去紀錄或雲端測試花的時間。
  - 擁有者模式：`owner.py`（開發資料夾＋收更新 bat＋簽章金鑰檔在不在）。收更新的結果用「pending 不見了」判斷（bat 最後有 pause，exit code 不可靠）。
  - 文字框游標放最後：`textfix.py`。排版自我測試：`gui.selftest()`（3 種大小 × 100%／125%／150%，用 yeep-core 的 layoutcheck）。
  - 捷徑：`安裝捷徑.bat` → `tools/shortcut.py`（桌面＋開始功能表；釘選到工作列由使用者在捷徑上按右鍵）。
- **網站**：`docs/index.html`、`app.js`、`style.css`、`sw.js`（離線打得開）。版本資料存 localStorage 30 分鐘；Magpie 兩個入口＋免責聲明、啟動器標「非官方」和要先裝的東西、Tallomi 連到它的網站。
- **收更新**：`收更新.bat` → `tools/receive.py`（照 Magpie 的改：版本讀 release.json；main 還不存在也能收；刪不掉 pending 時提示改 Default branch）。
- **yeep-core**：vendor 了 updater_base、netstate、layoutcheck、vendor（1.0.0）。
- **更新的程式放在 YeepHub、沒放 yeep-core**：yeep-core 一改就要重新 vendor 到每個軟體、而且 yeep-core 是私人 repo（雲端額度有限）；
  `installer.py`、`signing.py` 之後適合搬進 yeep-core（LowTempAnalysis 的 lta/signing.py 也能一起換成共用的）。
- **multi-chat 規則**寫進 CLAUDE.md。這一版**沒有推 `claim/v0.1.0`**：repo 原本是空的，第一個推上去的分支會變成 GitHub 的預設分支，
  所以第一版直接推 pending；之後的版本照規則先推 claim/。
- 第二個 commit：雲端 Windows 測試留下 5 個暫存資料夾（收更新測試用的 git repo，裡面的檔案是唯讀，`shutil.rmtree(ignore_errors=True)` 刪不掉）。新增 `yeephub/fsutil.py` 的 `rmtree`（先拿掉唯讀再刪，刪不掉重試），測試、示範資料、安裝程式的還原備份都改用它，並加測試。
- 測試：tests/（config、sources、installer＋簽章、hub 流程、procs／store／estimate／owner／net、視窗、收更新（用暫存的 git repo）、repo 規則、暫存清理）；網站 `tests/site.test.js`、雲端截圖 `tests/site_shots.js`。
- 還沒做：
  - 網站卡片的截圖（`apps.json` 的 `screenshot` 欄位已經支援，放 `docs/screens/<id>.png` 再填進去）。
  - 捷徑沒有設定 AppUserModelID：Yeep Hub 視窗和其他用 pythonw 的程式在工作列會併在一起。
  - 下載中途「取消」按鈕（hub 已經支援 cancel，畫面還沒放按鈕）。→ v0.2.0 做好
  - 網站卡片的截圖 → v0.2.0 做好（放在 `docs/shots/`）
