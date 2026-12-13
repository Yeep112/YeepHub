# 開發紀錄

新的寫在最上面。每一筆：版本、日期、改了什麼、改哪些檔案、為什麼、還沒做完的、狀態。

## 進行中

（開始做之前在這裡寫一行：哪個對話、做什麼、佔了哪個版本號（`claim/<版本>` 分支）、會改哪些檔案。推 pending 之後搬到下面。）

- （目前沒有）

---

## v0.3.0（2026-12-13）— 工作列自己一格、Inspectr 截圖、截圖工具進 repo｜狀態：已推 pending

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

## v0.2.0（2026-12-13）— 背景開啟、修收更新、新介面｜狀態：已推 pending（還沒收，v0.3.0 疊在後面，一起收）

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
