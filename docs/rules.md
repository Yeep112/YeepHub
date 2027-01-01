# Yeep Hub 的規則：完整版（119 條，照主題分節）

`CLAUDE.md` 只留 30 條原則（v0.40.0 起）；**這裡是每一條的完整寫法，和 `CLAUDE.md` 一樣有效**：
改到哪一塊，先讀這裡的那一節。程式和文件裡寫的「第 N 條」「CLAUDE.md 第 N 條」都是這裡的編號。

- **編號不變**：新規則接著用下一個號碼（看最大的那個），放進對的那一節；同時想一下它是不是該進 `CLAUDE.md` 的原則（原則只留「違反了會出事」的，不超過 30 條）。
- 已經不適用的舊寫法搬到 `docs/rules-archive.md`（只給查歷史用）。

### 清單、yeep.json、外掛、即時數據

1. **apps.json 是 Yeep Hub 讀的清單**（`docs/apps.json`）：每個軟體一筆（repo、裝在哪、怎麼打開、怎麼發佈、怎麼收更新）。桌面版和網站都讀它。
   加軟體只加一筆，`yeephub/config.py` 的 `validate()` 會檢查格式。
   **兩邊都有的欄位以各軟體 repo 裡的 `yeep.json` 為準**（v0.26.0：名稱、tagline、顏色、分組、repo、accepts、啟動檔、版本號在哪）：
   先改那個軟體的 yeep.json，再照它改 apps.json；`python tools/make_yeep_json.py --github` 比對 GitHub 上每個軟體 main 的 yeep.json（雲端 Linux 會跑，
   不一樣就不過），`--check <id> <資料夾>` 比對一個資料夾；擁有者的體檢也會說（`Hub.yeep_json_diff`）。
24. **改名字、圖示、啟動參數只存在這台電腦**（`state.json` 的 `custom`、`launch_args`；`Hub.apps()`／`app()` 疊上去，apps.json 不動），
    畫面一律用 `icon_of(app)` 拿圖示。bat 加參數要用 `cmd /d /s /c "..."` 整串包起來（`procs.launch`），沒參數的照舊（第 11 條）。
    AI 不能改名字、圖示、啟動參數（沒有這種工具）。
28. **yeep.json、外掛、即時數據只能「宣告」**（v0.7.0，`localapps.py`、`plugins.py`、`status.py`，格式見 `docs/integration.md`）：
    按鈕只打開 https 網址、資料夾、文件（`plugins.DOC_EXT`；程式檔一律不行，`plugins.resolve_open`）；不能執行指令、不能刪檔。
    yeep.json 的路徑一律相對、不能 `..`；id 跟 apps.json 一樣就只是「選資料夾」。自己加的軟體（`published.kind = local`）不檢查更新、不從 Yeep Hub 更新。
    自動找新軟體只看已知資料夾旁邊一層（`Hub.discover`），使用者拿掉的不再加回來（`local_ignored`）。
29. **即時數據**：只在打開、視窗回到前面（`<FocusIn>`，有變的卡片才重畫）時讀檔，不輪詢；有 mtime 快取。測試的位置用 `YEEPHUB_STATUS_DIR`（`tests/__init__.py` 指到暫存）。
    v0.9.1 起可以有 `running: {version, pid}`（`Hub.running_old`）：pid 還活著（`receivemark.pid_alive`）又和硬碟上的版本不一樣，卡片寫「開著的是 v…，關掉再打開」。
34. **按鈕的 `{名字}`**（v0.8.0，`plugins.placeholders`／`fill`）：值從那個軟體即時數據的 `context` 來，沒有就問使用者、記在 `ui.ctx_last`；
    值只能是字母、數字、底線、點、減號、空白（`SAFE_VALUE`，不能有 `/`、`\`、`..`），網址裡的值要編碼。不要放寬這個限制。
40. **按鈕的 `{名字}` 下拉**：軟體自己說的（即時數據的 context）直接用；沒有就問，下拉是最近填過的 5 個（`ui.ctx_hist`，`Hub.context_history`）。
41. **Mac 的 .app**：yeep.json 可以放在 `X.app/Contents/Resources/yeep.json`（路徑相對於 .app），`localapps.install_folder` 把「裝在哪」換成 .app 所在的資料夾。
63. **軟體之間**（v0.17.0，yeep-core 1.6.0 `yeepmsg`，格式見 `docs/integration.md`「軟體之間」）：只傳種類（open／updated／note／prefs）＋一句話＋context（名字、編號；值不能有 / \\ ..）。
    `Hub.send_msg`／`open_with`／`handoffs`（A 的即時數據 context ∩ B 的 apps.json `accepts`）／`tell_updated`（收更新發佈後、資料夾那邊收完 `receive_news`，同一版只說一次）／`msg_log`；
    畫面 `HubWindow.handoff`（對方沒開就幫你打開，開著就等它回到前面自己拿）、卡片「⋯」、指令面板、`ActivityDialog.show_msgs`。
    體檢 `_compat_issues`（`yeepmsg.announced()` 的 msg 和 `yeepmsg.FORMAT` 對不上；**不要改 hubstatus**，LowTempAnalysis 和 Magic Tool 的 CI 互相比對它的指紋）。**收的人只能照自己認得的 key、比對自己已經知道的東西**，不能拿訊息開任意路徑或執行東西。
    AI：`mcp_server.PEERS`／`peer_tools`／`peer_call`：只轉對方標了 `annotations.readOnlyHint = true` 的工具，呼叫時再問一次對方的清單；**不要轉會修改的工具**。
    測試一律 `YEEP_MSG_DIR`、`YEEP_PEER_LTA_INFO` 指到暫存（`tests/__init__.py`）。

### 檢查更新、更新、還原（每個人的電腦）

2. **檢查更新：打開時一次＋按「檢查更新」＋開著的時候自動檢查**（v0.12.0 使用者選「自動檢查更新」；v0.13.0 起間隔可選 1／4／12 小時、每天早上 8:30、不檢查＝`check_every`／`next_check_secs`，`schedule_auto_check`，離線模式不查；新的版本藏在背景時跳通知、同一版只說一次＝`Hub.news_to_tell`）；**v0.21.0 起另外有「新版一發佈就通知」**（使用者 2026-12-16「從 yeephub 上傳的更新要馬上通知使用者，還有我自己都要馬上能更新」；見第 67 條，每 2 分鐘只讀分支／標籤清單）；其他不排程、不輪詢。**可以一直在背景開著**（v0.10.0，使用者 2026-12-14「yeephub 改成可以一直在背景執行 不用關」）：按 ✕ 預設縮到工作列（`close_mode`：minimize／hide／quit），「⋯」→「結束 Yeep Hub」才結束（`quit_app`）；同一台電腦只開一個（`instance.py`：只聽 127.0.0.1、帶金鑰、只認 show／open）。在背景開著時也不自己連網：**你叫它出來**（視窗回到前面）時離上次檢查超過 6 小時才再查一次（`REFRESH_AFTER_S`），整理空間一樣「離上次超過一天」。v0.11.0：Windows 右下角小圖示（`tray.py`，ctypes、不裝套件；`close_mode` 多 tray，有圖示時是預設）；開機自動啟動（`autostart.py`；v0.13.0 起 Windows 用 HKCU 的 Run 登錄值（和 Tallomi 一樣，工作管理員看得到），第一次打開新版時自動打開一次、之後照使用者在「⋯」的選擇，每次打開 `refresh_if_enabled`；`--background` 開好就藏起來）；**藏在背景時**每 30 秒讀一次收更新紀錄（`bg_watch`／`_bg_tick`，只讀這台電腦的小檔、不連網；叫出來就停），另一邊收完跳通知（使用者要求的例外，和第 44 條一樣只看本機）。離線模式（和其他 Yeep 軟體共用的開關，yeep-core 的 netstate）打開時，打開時不連網。
3. **每個軟體各自更新**，沒有「全部更新」。更新前：檢查磁碟空間、軟體是不是開著（問「關掉並更新／下次開啟時更新」）。
   更新：下載 → 驗證（版本號對、有啟動檔、有簽章的要過簽章）→ 逐檔覆蓋（使用者的設定、資料在 `install.preserve` 裡不動）→ 保留上一版可一鍵還原。任何一步失敗就恢復原狀。
4. **開發資料夾（有 `.git`）不用 Yeep Hub 更新**，只用收更新或 GitHub Desktop。
5. **簽章**：LowTempAnalysis 的公鑰以電腦上已經裝的那一份為準，第一次才用 apps.json 寫的；下載的 zip 自己帶的公鑰不算。
   Yeep Hub 只驗證、不簽章；**私鑰不離開使用者電腦**，不要索取、不要上傳（唯一的例外：第 104 條的搬家檔）。
21. **暫停更新**：「先不要這一版」（skip，只略過這一版）和「暫停更新 1 週」（pause，存到期時間，過期自動恢復）分開存；都只影響提醒，不影響收更新。
23. **定期清理更新用完的暫存**（使用者 2026-12-14）：`yeephub/housekeep.py`。打開 Yeep Hub 時離上次超過一天才清一次（背景執行緒、一次就結束，不常駐、不排程），
    「⋯」→「整理空間」馬上清。只清 Yeep Hub 自己的東西：`downloads/` 沒被用到的暫存、過期的 staged、30 天以上的紀錄、沒在用的 `media/`、
    清單裡沒有的軟體的備份、更新當掉留下的 `*.yeephub-new`、系統暫存裡 `yeephub-*` 超過 2 天的。**每個軟體的上一版備份一定留著**；
    正在下載的（1 小時內動過）不碰；開發資料夾不碰。新增會產生暫存的功能時，要把它加進 `housekeep.sweep`，並在 `tests/test_housekeep.py` 加測試。
    測試呼叫 `housekeep` 一定傳 `temp_root`（不能碰這台電腦真的暫存資料夾）。
26. **離線排隊收更新**：收更新前先問有沒有網路（`hub.online()`，測試一律當沒有網路，要測收更新的就把 `hub.online` 換掉）；
    沒有網路就問要不要排隊。排隊的**只提醒、不自動執行**（發佈前一定要使用者自己確認），一次提醒一個。
52. **你關掉時自動更新**（v0.12.0，使用者選「下載、安裝在背景做」）：軟體開著時 `ask_running` 多一個「你關掉時自動更新」→ `Hub.stage` 下載驗證好 → `set_install_on_close`；
    `start_close_watch` 每 30 秒在背景執行緒看一次關了沒（`procs.is_running`，只有有在等的時候才排），關了就 `install_when_closed`（`apply_staged`）、跳通知；看不出來（None）就繼續等。
    Yeep Hub 重開會接著等（`main` 裡 `start_close_watch`）。不會替你關掉軟體。
60. **備份留好幾版**（v0.16.0，`installer.Installer`）：最新的一份在 `rollback/<id>/`（和以前一樣），更早的在 `rollback/<id>/older/1、2…`；
    每份只存那次蓋掉的檔＋新加的檔名，所以還原兩版是「一份一份往回」（`rollback(steps=)`、`_drop_newest`）。留幾版＝`ui.rollback_keep`（1～3，預設 2；`keep_count`、`trim`、`Hub.set_rollback_keep`），
    換了資料夾舊的接不上就丟。更新失敗時只丟這次的、舊的照舊。整理空間照設定 `trim`；**每個軟體至少留最新一份**。畫面 `RollbackDialog`（只有一份照舊問一次就還原）。
61. **下載斷線自動再試一次**（v0.16.0，`Hub._download_retry`、`Net.download(resume=)`）：只有「下載中斷」才等 `RETRY_WAIT_S`（10 秒，等的時候能取消）再試一次，
    伺服器肯就用 Range 接著下載（206，前面那段也算進 SHA-256），不肯就從頭；取消、指紋或大小不對、GitHub 回錯誤碼都不重試。只試一次。
66. **剛發佈、網站還沒跟上**（v0.20.0，其他對話轉來：收更新顯示「已發佈」後卡片卻說「比網站新・還沒發佈」）：`Hub.note_published`（`receive` 發佈、`receive_news` 資料夾那邊發佈）記在 state 的 `just_published`；
    `view` 的 `just_published`：30 分鐘內（`JUST_PUBLISHED_S`）網站還是舊的就不算 `ahead`，卡片寫「剛發佈・網站更新中」；網站跟上了、或超過 30 分鐘（那就是真的沒發佈成功）就刪掉那一筆。
    `HubWindow.schedule_publish_recheck`（`refresh_cards` 最後叫）：`PUBLISH_RECHECK_S`（2、5、10 分鐘）一次一個 `_later`，到時間 `publish_recheck_ids` → 只 `refresh(only=)` 那幾個；
    跟上了就不再排。**讀「已發佈」的版本一律用 main 的 commit sha**（refs 不快取；用分支名字讀 raw 會拿到 GitHub 快取最多 5 分鐘的舊檔，Tallomi 的 manifest 以前就是這樣）。
    Tallomi 更新包 `ci.reason` → `sources.no_cloud_text`／`NO_CLOUD_WHY`（`actions_quota`、`self_runner_not_running`，認不得的照原樣寫），`owner.can_receive` 用 `ci_text`；
    `ci.runner == "self-hosted"` 的寫「在你電腦的 runner 上測試通過」。Tallomi 加新的原因時在 `NO_CLOUD_WHY` 加一行。
67. **新版一發佈就通知**（v0.21.0）：`HubWindow.schedule_quick_check`／`_quick_tick`（`main` 開好就排；開著、藏在背景都跑；離線模式、示範資料、`ui.quick_check` 關掉時不跑；同時只一輪 `_quick_busy`）：
    背景執行緒 `Hub.quick_check` 每個 repo 讀一次 `Net.heads_and_tags`（info/refs，**不算 API 額度、不下載**），簽名＝main sha（＋Release 型的最新標籤、擁有者的 pending sha），
    和 `quick_refs` 比 → 有變的才 `refresh(only=)`，`quick_after`：標籤有了 Release 還沒建好、待收的雲端測試還在跑 → `quick_watch` 繼續跟最多 `QUICK_WATCH_S`（20 分鐘）。
    第一次只記下來（打開時本來就完整查過）；沒網路一次就停。查完 `tell_news`：藏在背景跳通知，**視窗開著時動態島說一句**（v0.21.0 起）；同一版只說一次（`notified`）。
    `QUICK_EVERY_S` = 120。「⋯」和設定視窗（`switch_rows` 的 `quick_check`）都能關；`ui.quick_check` 放進設定備份。不要把這個改成每輪都打 API（60 次／小時的限制、別人的電腦沒有登入）。
116. **讀不到 GitHub 時不能變成「沒有待收」**（v0.90.2，使用者 2026-12-27 選的）：
    - 讀不到＝不知道，不是「沒有」。`sources.pending(..., before)`：還是同一個 commit 就用上次的內容（不會變），雲端結果照樣是現在的；換了一版才丟 `NetError`（`newer`），`Hub.refresh` 留著上次的、記在 `pending_miss`。
      畫面和 AI 都寫「19:13 看的，剛才讀不到 GitHub」（`gui_cards.seen_at`）；`newer` 時不說可以收、也不說「上次沒收成，請 Claude 修」（那是舊的那一版的事）。
    - 自動再試：`Net.raw`、`Net.refs` 第一條路 GitHub 不給（429、剛推上去的 404、5xx）馬上換 `api.github.com` 讀同一個東西（`_again`；沒有多連網站，登入照第 43 條只給 API）；
      兩條都不行的記在 `Hub.unread`，「新版一發佈就通知」那一輪再試，最多 20 分鐘。沒網路（`offline`）照舊馬上停。
    - 用 commit 讀的檔案內容不會變：開著的時候只讀一次（`Net._files`，只在記憶體）。等雲端測試的那 90 分鐘每 2 分鐘查一次，以前每次都重讀，沒登入的次數限制（GitHub 2025 年 5 月起 raw 也算）就是這樣用完的。
117. **推上去了，不等於別人拿得到**（v0.91.0）：發佈方式是 `github_release` 的（兩個 launcher），收更新只推標籤，安裝檔由 GitHub 做。
    - `ReceiveOps.note_release`（每次檢查完叫）：main 已經是新的一版、Release 還是舊的 → 記在 `state.json` 的 `unreleased`，用 `Net.check_runs(fresh=True)` 問做到哪裡
      （同一個 commit 發佈時又跑一次，記住的結果裡沒有）；只有這種時候才多問這一次。沒完成馬上說、停住超過一小時或半小時都沒有動靜才說（`unreleased()`），平常 5～7 分鐘不吵。
    - 說的地方：右邊「要請 Claude 修」、卡片、體檢、`get_pending_summary`、`get_app`。動態寫 `hub_util.PUSHED`，不寫「已發佈」；看動態算成功的一律用 `was_sent()`。
    - **跳通知**（v0.92.0）：`HubWindow.after_publish_news` → `unreleased_to_tell`，同一版、同一個原因只說一次（`told`）；專注、展示時不跳也不算說過。
      「新版一發佈就通知」開著時每 2 分鐘本來就會再看（第 67 條）；關掉的人靠 `RELEASE_RECHECK_S`（20、40、70 分鐘）多查三次，只有安裝檔還沒出現時才查。
    - **收完接著更新裝著的那一份**（v0.92.0）：收更新的資料夾和打開的不是同一個（兩個 launcher）→ `want_own_copy` 記在 `own_copy`，網站上有了那一版就走 `auto_update`（v0.22.0 那條同一條路）。
      只試一次，不成就照舊自己按「更新」；那個軟體設「不要自動更新」、暫停、先不要這一版的都不動。不是總開關打開的意思：別人發佈的、別的軟體照舊要自己按。
    - 每個 repo 的雲端工作都要有 `timeout-minutes`：沒寫就是六小時，notebook-launcher v1.3.4 就是這樣停了一個晚上沒有人知道。
68. **點通知就更新、發佈後自動更新、間隔、網站 🆕**（v0.22.0）：`notify(update=True)` 記在 `_last_note["update"]`，點氣球（`on_tray("balloon")`）＝那張卡片的 `start_update`（開著的照舊 `ask_running`）；
    只有「一個軟體有新版」才加（好幾個只跳到「有新版」列，不一次全部更新）。Windows 的氣球通知放不了按鈕（只用標準函式庫），所以點通知本身就是按鈕。
    `ui.auto_update`（預設關；`Hub.auto_update_on`、`HubWindow.auto_update`／`toggle_auto_update`，「⋯」和設定視窗都有）：`tell_news` 裡 update 的那幾個走 `auto_update`，和按「更新」同一條路
    （`preflight` → 沒開著 `hub.update`；開著 `stage`＋`set_install_on_close`＋`start_close_watch`；看不出來 `stage`，下次從 Yeep Hub 打開時裝）；**不會替你關掉軟體**、開發資料夾和正在忙的不動、失敗就跳「點這裡再試一次」。
    間隔 `ui.quick_every`（`QUICK_CHOICES` 60／120／300 秒，看不懂的用 120）、`quick_interval(battery)`：用電池 2 倍、至少 `QUICK_BATTERY_MIN_S`（300）；`power.on_battery()`（ctypes `GetSystemPowerStatus`，Windows 以外 None＝當作插著電）每次排下一輪時看一次。
    「⋯」裡只有說明、按不了的一行寫成 `(文字, None)`（`_fill_menu` 灰掉）。網站：`isFresh(info, now)`（Release 用 `released_at` 的時間算 24 小時；只有日期的算今天、昨天），封面和軟體的頁面寫「剛更新」（v0.68.0 以前是 `🆕`）；`sw.js` CACHE 往上加。
83. **從哪裡打開**（v0.41.0，使用者 2026-12-23 截圖：Inspectr、Notebook Launcher「打不開：找不到啟動檔」）：launcher 的開發資料夾只有原始碼，exe 是發佈時才打包的。
    `Hub.folder()`：幾個「裝了」的位置裡有啟動檔的優先；`Hub.launch_folder()`：卡片的資料夾沒有啟動檔時找 Yeep Hub 上次裝的位置和 `default_dirs`；
    `Hub.open_note()`／`view` 的 `can_open`、`open_note`：打不開就先灰掉「開啟」、寫原因，並給「安裝到…」（`Card` 的 `need_copy`）。**不要用 Yeep Hub 自己的 Python 去跑原始碼**（那個環境不一定有 plottr／Jupyter）。
    收更新一律用 `owners[...]["clone"]`，和卡片的資料夾無關。
    同一列的卡片（`LayoutMixin.even_rows`／`queue_even_rows`，`ROW_SLACK` = 120 × 縮放）：矮太多的 `sticky="new"`、其他 `nsew`；`Card.fit` 和 `layout` 最後各排一次（一次 `_later`，不輪詢）。
84. **自己加的軟體從 GitHub Release 更新**（v0.42.0，使用者 2026-12-23 要做；第 28 條「自己加的軟體不從 Yeep Hub 更新」的例外）：四個條件缺一個就不更新、不檢查——
    ① yeep.json 有 `repo`＋`version`＋`release`（`localapps.ASSET_RE`：只能是簡單的 .zip 檔名）；② 使用者在卡片上同意過**那個 repo**（`Hub.allow_local_updates`，
    state 的 `local_updates`；yeep.json 換了 repo → `local_update_ok` 不成立、要再問；`forbid_local_updates` 可以收回）；③ GitHub 有給那個檔的 SHA-256（`hub_update.download`：`app.local` 沒有 sha256 就丟錯）；
    ④ 和清單裡的軟體同一條安裝路（`installer.verify`、`keep` → `install.preserve`、留上一版）。同意之後才把 `published` 換成 `github_release`（`reload_local`）。
    **不自動更新**（`auto_update_for` 對 `local` 一律 False）、開發資料夾不更新、**AI 沒有也不能加「同意」的工具**、同意的對話框預設按鈕是取消。
    不要放寬成「任意網址」「任意分支的 zip」或「沒有 SHA-256 也裝」。
    同一版其他：擁有者的卡片打開的那一份和收更新的資料夾不一樣時兩個都寫（「打開用：…／收更新用：…」）；`Hub.default_install_folder`＋`Card.on_install_default`（「安裝發佈版」一鍵裝到 `default_dirs` 裡第一個
    不是開發資料夾、而且是空的／還不存在／本來就裝著它的位置；沒有才讓使用者選）。
85. **v0.44.0**：加新軟體用 `tools/add_app.py`（讀 yeep.json → apps.json 加在最後、圖示、交接.md、名單；預設只印，`--write` 才寫；收更新程式像會問問題就先寫 `receive_asks`）。測試裡的軟體數量照清單算，不要再寫死。
    `tools/check_receive.py --state`（`receivecheck.parse_pc`／`with_pc`）：同一版在使用者電腦收失敗過 → ✗；`Hub.receive_check` 也看 `receive_fail`＋`FAIL_BLOCKS`，和卡片同一個說法。
    「新加入」：apps.json 的 `added`（日期）兩週內、還沒開過（`Hub.is_new_app`、`new_apps_untold`、`HubWindow.tell_new_apps`；網站 `isNewApp`）。`demo.make` 會拿掉 `added`，截圖和測試不跟著日期變。
    `installer.is_preserved`：`preserve`／`keep` 可以是子資料夾裡的檔（以前只比最上層的名字，寫了 `config/my.json` 還是會被蓋掉）。

### 收更新（擁有者的電腦）

6. **擁有者模式**（收更新按鈕）只看檔案在不在（開發資料夾、收更新 bat、簽章金鑰檔），不要密碼。
   開發資料夾要是 git 副本（有 `.git`）；**Tallomi 例外**（`owner.needs_git`：pending 是更新包 `tallomi_update_json`，開發資料夾就是程式資料夾 `D:\pennyworth`，沒有 .git）。「收更新」就是在新視窗執行那個資料夾的收更新 bat。
   雲端測試沒過時按鈕不能按。pending 已經包含在 main 裡（LowTempAnalysis 發佈時 main 多一個簽章 commit）就算發佈過了（`sources.already_released`）。
   唯一會讀金鑰內容的地方是 AI 連線的擁有者判斷（第 18 條）：只在這台電腦算公鑰比對，不存、不傳、不印。
12. **收更新不帶任何參數**：就是在新視窗跑那個收更新 bat（`call "<bat>"`，後面不加任何字，跟雙擊一樣；見第 19 條）。別的軟體的收更新會把 `%*` 傳給 PowerShell，多一個字就會失敗。
    `tests/test_launch.py` 檢查 apps.json 的每個軟體，並用 Inspectr／Notebook Launcher 一樣的 param 區塊在 Windows 真的跑；它們的 param 改了要同步更新 `tests/fixtures/receive_signature/`。
19. **收更新視窗留著**（v0.12.0 起 Windows 預設在背景跑、不開視窗，見第 51 條；下面是開視窗的時候）：Windows 用 `cmd /d /s /c "call "<bat>" & echo. & echo 收更新結束… & pause >nul"`，bat 本身還是不帶參數（第 12 條）；
    跑完要按任意鍵才關，沒發佈時看得到原因。
39. **一個一個收**（v0.9.0，`ReceiveBatchDialog`、`start_batch`、`_batch_next`、`_batch_done`）：開始前列出待收的軟體（v0.10.0 起等最久的排前面＝`Hub.pending_since`，一樣久的照卡片順序；各要多久、雲端測試狀態），
    使用者**自己勾**要收哪幾個（收不了的灰掉、寫原因）；按「開始」就是這一批的確認，之後不再一個一個問。還是**一次只跑一個**收更新視窗，
    跑完 20 秒自己關（`auto_close`，按任意鍵馬上關；單獨按卡片的收更新照舊要按鍵才關，第 19 條），接著收下一個；**有一個沒發佈就整批停下來**，動態島說哪一個。
    收更新 bat 自己要問的（例如 Tallomi 沒跑雲端時按 Y）照舊在那個視窗問。開始前先問一次有沒有網路。不是擁有者沒有這個功能。不要做成同時收好幾個。
    **直接在各軟體的資料夾雙擊收更新 bat 也一直要能用**（使用者 2026-12-14）：Yeep Hub 只是幫你跑同一個 bat，bat 不能變成要 Yeep Hub 才跑得了
    （不加 Yeep Hub 才給的參數、環境變數或檔案；`auto_close` 只在 Yeep Hub 的那一行 cmd 加，bat 本身不動）。
42. **體檢也查收更新**（`Hub._receive_health`）：有開發資料夾卻沒有收更新 bat／簽章金鑰、資料夾在但不是 git 副本（v0.9.1，只在擁有者的電腦說；Tallomi 不用 git）、或待收的版本收不了（例如 pending 沒接在最新 main 後面，`sources.main_relation` = diverged）都列出來。
    **叫使用者收之前一定先跑 `python tools/check_receive.py`**（使用者 2026-12-14：「記得每次都幫我確認收更新是可以運作的」）：
    和 Yeep Hub 卡片的收更新按鈕同一套判斷（版本比 main 新、雲端測試過了、pending 接在 main 後面、pending 上有收更新 bat）。
    全部「✓ 可以收」才請使用者收；「… 等雲端」就等跑完再跑一次；「✗」要先修。
    判斷寫在 `yeephub/receivecheck.py`：`tools/check_receive.py`（Claude 在雲端，只看 GitHub）和 Yeep Hub「⋯」→「收更新前檢查」（`Hub.receive_check`、`ReceiveCheckDialog`，
    擁有者才有；GitHub ＋ 這台電腦：卡片上有沒有收更新、缺什麼、另一邊是不是正在收；沒網路只看這台電腦）共用。體檢多一行「收更新按鈕：N 個軟體都有 ✓」（`Hub.health_ok`，不算進要注意的地方）。使用者從 Yeep Hub 收（卡片的「收更新」或 v0.9.0 的「一個一個收」）。
43. **查 GitHub API 借用這台電腦已登入的帳號**（使用者 2026-12-14 同意；yeep-core `ghauth`）：`Net` 和 `tools/receive.py` 只在 https://api.github.com/ 加
    Authorization（token 來自 GITHUB_TOKEN／GH_TOKEN 或 `git credential fill`，不跳登入視窗）；**只放記憶體，不寫檔、不印、不放進紀錄、不給別的網址**。
    401 就丟掉、不借用再試一次；查詢次數用完（`ghauth.rate_limited`）→ 收更新等到恢復再查，Yeep Hub 卡片寫幾點恢復。測試一律 `YEEP_NO_GH_TOKEN=1`。
    Claude 在雲端環境跑 `tools/check_receive.py` 也要設 `YEEP_NO_GH_TOKEN=1`（不要拿雲端環境的登入去查）。
44. **兩邊收更新互相提醒**（使用者 2026-12-14：「以後都有可能從 Yeep Hub 來更新或是各自收更新，當有一邊收更新時互相提醒」；yeep-core `receivemark`）：
    每個軟體的收更新程式開始時 `RM.start`、結束時 `RM.finish`（沒東西可收 `RM.cancel`），寫在開發資料夾的 `.git/yeep-receive.json`。
    另一邊正在收（pid 還在、三小時內）→ 收更新不開始、Yeep Hub 的收更新按鈕灰掉寫原因（`Hub.view` 的 `receive_busy`、`Hub.receive` 丟 HubError）。
    Yeep Hub 跑收更新時加環境變數 `YEEP_RECEIVE_BY=yeephub`（`owner.run_receive`）；資料夾雙擊的記成 folder。
    資料夾那邊收完：Yeep Hub 打開／視窗回到前面時 `Hub.receive_news` 說一次（動態島、動態），並在背景重新查那個軟體；卡片寫「上次收更新：…」。
    另一邊正在收時 `HubWindow.watch_receiving` 每 10 秒讀一次紀錄檔的 mtime（`Hub.receive_marks_changed`，只讀這台電腦的小檔、不連網），
    收完那次重畫、說一聲就停；沒人在收什麼都不排（第 2、29 條的例外只有這個）。`_mark_job` 在 `close()` 取消。
    Mac 的 Yeep Hub 用 Terminal 開 .command 傳不了環境變數：`owner.run_receive` 先 `RM.mark_hub`（一次性標記，三分鐘內、收更新開始時刪），跑完 `clear_hub_mark`。
    資料夾那邊開始收時也會印「上次收更新：幾點從 Yeep Hub 收了 vX（已發佈）」。新的軟體加收更新時一定要接上（各 repo 的 CLAUDE.md 都有寫）。
45. **收更新沒發佈的原因**（v0.10.0，`yeephub/receivelog.py`、`yeephub/console_tail.ps1`）：Windows 上收更新那一行 cmd 在 `call "<bat>"` 後面、停下來之前多跑一次
    `console_tail.ps1`（同一個視窗的 PowerShell 讀畫面最後幾十行，存到 `logs/receive-<id>.txt`）。**bat 本身還是不帶參數**（第 12 條），雙擊資料夾的 bat 也不受影響；
    ps1 只能放 ASCII（PowerShell 5 讀沒有 BOM 的檔用系統編碼）、出錯一律吞掉。`receivelog.diagnose` 用關鍵字分類（`REASONS`），給白話原因、下一步；
    各軟體的收更新改了訊息寫法時，在 `REASONS` 加關鍵字、在 `tests/test_receive_reason.py` 的 `DiagnoseTest.CASES` 加一行。卡片：原因、下一步、「再收一次」「看紀錄」；
    AI：`get_receive_log` 有 reason／next_step，`get_receive_tail` 只讀。Claude 推了新的一版，舊的原因就不顯示（`Hub.receive_fail` 比版本）。
50. **資料夾雙擊收的那次也有原因**（yeep-core 1.5.0 receivemark `finish(tail=)`）：`Hub._folder_mark`、`receive_fail`（比 Yeep Hub 自己收的那次新就用它）、`receive_tail`、`receive_news` 的文字。
    各軟體的收更新程式結束時把印出來的最後幾行傳給 `RM.finish(..., tail=)`（Yeep Hub 自己的 `tools/receive.py` 已接；LowTempAnalysis、Magic Tool 跟著做，Magpie、launcher 之後）。
51. **收更新在背景跑**（v0.12.0，使用者選「收更新視窗不跳出來」）：`owner.background_command`（`cmd /d /s /c "call "<bat>""`＋`CREATE_NO_WINDOW`，bat 一樣不帶參數）、
    `run_receive(background=True)`：stdin 接 NUL、輸出由 `pump_output` 一行一行存進 `logs/receive-<id>.txt`（UTF-8；不是 UTF-8 的行用這台電腦的編碼讀）、每一行給卡片當進度；
    加 `PYTHONIOENCODING=utf-8`。**收更新會問你問題的一定開視窗**：apps.json `owner.receive_asks: true`（Tallomi 問要不要套用、LowTempAnalysis 和 launcher 問「收下並發佈？」——
    背景跑的話 stdin 是空的，launcher 會當成「Enter＝是」直接發佈，跳過你的確認），pending 是 no_cloud（要按 Y）也開視窗；只有 Windows；「⋯」可以關（`ui.receive_bg`）。
    新的軟體加進 apps.json 時，收更新程式會 `input()`／`Read-Host`／`set /p` 的一定要寫 `receive_asks: true`。
54. **Yeep Hub 問過就不再問**（v0.13.0）：你在 Yeep Hub 按「收更新」的確定／「一個一個收」的開始 → `run_receive(confirmed=True)` 加 `YEEP_RECEIVE_CONFIRMED=1`；
    **AI 叫的（`start_receive(by_ai=True)`）不加**，收更新視窗照舊要你自己確認。apps.json `owner.confirm_marker`：開發資料夾裡那個檔有 `YEEP_RECEIVE_CONFIRMED`（`owner.honors_confirm`）
    才在背景收——舊版的收更新還不認得時照舊開視窗。目前認得的：LowTempAnalysis v2.53.0、Inspectr v1.5.6、Notebook Launcher v1.2.3。Tallomi 還沒有。
55. **看進度、點通知、檢查間隔**（v0.13.0）：`Card.on_receive_progress` → `LogDialog(live=True)`（每秒讀 `logs/receive-<id>.txt`，收完就停、close 取消）；
    `notify(app=, open_log=)` 記在 `_last_note`，`tray` 收到 NIN_BALLOONUSERCLICK → `on_tray("balloon")` 跳到卡片／開紀錄。
58. **收更新的地方**（v0.15.0，使用者：「除了幫各個軟體更新外，也要有地方可以收更新」）：標題列 `recv_btn`（擁有者才有，寫待收幾個＝`pending_count`）→ `ReceiveBatchDialog`
    （每列「只收這個」＝卡片的 `on_receive`，一樣先問；「看紀錄」；下面「收更新前檢查」）。不是擁有者沒有這顆。
69. **收完就不等視窗**（v0.23.0，使用者 2026-12-17：「收更新跑很久但沒有實質性更新」＝早就收完，卡片還寫「收更新視窗執行中」好幾個小時）：開視窗收更新時
    `owner.wait_receive` 每 `FINISH_POLL_S`（2 秒）問 `Hub.mark_done_since`（receivemark 是 done、而且 started 不早於開視窗前 `MARK_SLACK_S` 秒＝這一次的），
    是就最多再等 `TAIL_WAIT_S` 讓視窗存最後幾行，然後回傳 None（`Hub.window_left` 記著，卡片寫「收更新視窗還開著，看完可以關掉」）；**不會替你關視窗**。
    背景收（第 51 條）照舊等程式結束。`Hub.receiving`（{軟體: 開視窗時間}）期間，那個時間之後開始的紀錄都算 Yeep Hub 這一次（`_ours`）：
    不寫「資料夾的收更新正在收」、`receive_news` 不說「從資料夾收了」（有的收更新程式沒讀到 `YEEP_RECEIVE_BY`，記成 folder）。收更新程式沒寫紀錄的，照舊等視窗關掉。
74. **Tallomi 也在背景收**（v0.28.0，使用者 2026-12-21「收更新時在背景執行」）：apps.json Tallomi `owner.confirm_marker = tools/receive_update.py`；
    Tallomi 的收更新只有「套用？」「要測試並發佈？」這兩題在 `YEEP_RECEIVE_CONFIRMED=1` 時當成已經答「是」（Tallomi 那邊改），
    「沒有雲端測試，要繼續嗎」「要還原嗎」「要再跑一次完整測試嗎」照舊要問：背景時 stdin 是空的會當成「否」，所以 no_cloud 一定開視窗（第 51 條）。
    測試：`tests/__init__.py` 讓 `owner.honors_confirm` 對暫存以外的資料夾一律回 False（和雲端一樣；不讀使用者真的 `D:\pennyworth`）。
75. **v0.29.0 收更新小項**（使用者 2026-12-22「都做，並且要保持輕量化」：新功能只用標準函式庫、不加輪詢、不增加打開時要做的事）：
    花多久＝收更新程式記的 `finished` − 開視窗的時間（`Hub._started_after`），`estimate.typical` 拿掉比中位數久 `OUTLIER`（4）倍的；
    `receivelog.local_only`（雲端 success＋本機 tests → `tests_local`「你不用做別的」）、`for_claude`＋`LogDialog.copy_for_claude`；
    `Hub.pending_stack`（state 的 `pending_stack`；`pending_seen` 是「等了幾天」用的，不要混）；`Hub.pending_summary`＋AI `get_pending_summary`（read、`OFFLINE_OK`）；
    `tell_news` 超過 3 個只寫數量；`start_receive` 對 no_cloud 多一段說明。

77. **確定可以收才顯示能收**（v0.31.0，使用者 2026-12-22：「你要確定每個都可以收更新再顯示能收更新，不行就顯示原因或是紀錄讓我能到各個對話尋求改善」）：
    `Hub.view`：同一版上次在這台電腦沒收成、原因在 `FAIL_BLOCKS`（tests、tests_local、version、diverged、changed、missing、cloud_fail；cloud_fail、cloud_wait 在雲端過了以後就不算，v0.59.0）→
    `can_receive = False`、`receive_blocked = True`、`receive_note` 寫原因；連不上、取消這種再收就好的不擋。Claude 推了新的一版就恢復（`receive_fail` 比版本）。
    `Hub.ask_text(aid)`＋卡片「複製給那個對話」（`Card.ask_btn`／`on_copy_ask`；雲端還在跑的不顯示）；`HubWindow.ready_count()` → 標題列數字只算收得了的。
    `LogDialog`「還是再收一次」只在 `receive_blocked` 時出現。**新增「收不了」的情況時：`receive_note` 一定要有白話原因，`ask_text` 才貼得出去。**
    Claude 這邊：叫使用者收之前 `tools/check_receive.py` 只看得到 GitHub；使用者電腦上的狀況用 AI 連線的 `get_pending_summary` 看。

### 畫面、排版、外觀

9. 畫面改了要跑排版自我測試（`python YeepHub.pyw --selftest`；雲端會在 Windows、Mac、Linux 跑並上傳截圖），不能有東西被切掉，放不下的要能捲動。
   收更新時使用者的電腦只測一部分（第 90 條）。
   **軟體會越來越多，排版要撐得住**（使用者 2026-12-13）：
   - 卡片寬度固定在一個範圍，依視窗寬度自動排 1 到 4 欄（`HubWindow.columns_for`），不要寫死欄數或依軟體數量排版。
   - 依 `hub.groups` 分組，沒有分組的放「其他」；有搜尋、篩選、精簡模式。新軟體不分組也要正常顯示。
   - 名字很長、沒有截圖、沒有圖示的卡片都要能正常顯示（標題換行、用顏色色塊代替截圖）。
   - 自我測試一定要包含 **40 個假軟體**（`demo.make(extra=40)`），在 100%、150% 縮放、560×420 到 1920×1040 都不能被切掉；網站測試也有 40 個假軟體。
   - 加新軟體時：給它 `group`、`color`、`icon`、`screenshot`（用假資料拍，不能有個人資料，例如 Tallomi 的照片和帳目）。
13. **tkinter 小心**：繼承 Tk 元件的類別不能用 `self._w` 這種名字（那是 Tk 自己的元件路徑，蓋掉會出錯）；`after`／`after_idle` 排的工作在 `destroy()` 時要取消。
    **計時一律掛在主視窗上（`root.after`）**，不要掛在會被拆掉的元件上（v0.87.0，v0.86.0 的 Windows 雲端測試倒在這裡）：tkinter 用記憶體位址幫函式取名字，元件拆掉後那個名字馬上可能被新的按鈕用到，
    留著的計時、晚一步的取消就動到別人的；那個按鈕之後拆不掉，換外觀剩半個畫面、結束時視窗關不掉。`_build` 最後的 `drop_timers`、拆元件用 `remove(w)` 是保險。
    綁在整個視窗的（`bind_all`、`root.bind`）只綁一次、不要每次重建都再綁：tkinter 不會丟掉舊的，它拿著的那一整塊畫面會一直留著（`_wheel_to`）。`tests/test_leftovers.py` 三種都會抓。
15. **截圖**：`docs/shots/<id>.png` 一律 640×400、256 色、用假資料拍（不能有個人資料、真實帳本或量測資料）。
    高解析度版（v0.9.0）：網站一律用 WebP（`<id>-w480／800／960／1280.webp`，小 3～4 倍）；桌面版另外有 `<id>-w480／-w800.png`（Tk 讀不了 WebP，桌面最大用到 800），
    全彩、16:10，原圖夠寬才做；`shots_from_log.py` 自己轉 WebP（要 Pillow，`WEBP_WIDTHS`、`DESKTOP_PNG`；`WEBP_WIDTHS` 和 `app.js` 的要一樣）；`docs/shots/sizes.json` 列每個軟體有哪幾種
    （`shots_from_log.py` 自動更新，`tests/test_config.py` 檢查）。桌面版 `Images.best` 挑放得下的最大一張原尺寸顯示（tk 的 subsample 只會跳著取點，字會糊），
    網站用 `srcset`。重拍：commit 訊息加 `[shots]` 推到 pending，
    或 Actions → 截圖 → Run workflow（可以只拍幾個）；拍完 `python tools/shots_from_log.py <log>` 放進 docs/shots，**每張都打開看過**才 commit。
    截圖工作拍不到也不會失敗（不擋收更新）。加新軟體時在 `tools/capture_shots.py` 加一步（測試會檢查每個軟體都有）。
16. **外觀**：四種（`THEMES`／`THEME_ORDER`：清爽、深色、日系動漫、韓系）。加新外觀要把 `THEMES` 的每個顏色都填好，自我測試每種外觀都會跑。
    裝飾一律用程式畫（`looks.draw_deco`），**repo 不放任何有著作權的圖片、字型**；要放圖只用自己做的或授權清楚免費的。
    使用者自己的圖片（標題列、卡片）只存在 `%LOCALAPPDATA%\YeepHub\media`，不進 repo。Tk 只能放 PNG／GIF（JPG 等要 Pillow，沒有就說明），**影片放不了**。
17. **常用列和動態島**：釘選的軟體在標題下一列（`draw_dock`），名字依寬度截短；動態島（`looks.Island`）顯示進行中的工作。軟體再多、視窗再窄都不能被切掉（自我測試會量）。
20. **指令面板、快捷鍵**（v0.5.0；首頁的列 v0.24.0 起見第 71 條）：Ctrl+K 指令面板（`Palette`、`palette_items`）
    裡的動作**只能是畫面上本來就有的按鈕**（收更新一樣跳確認、擁有者才有），不要加面板才有的危險動作。數字鍵 1–9 只在焦點不在輸入框時有用。
    全域快捷鍵 Ctrl+Alt+Y（`hotkey.py`）只有 Windows、只在 Yeep Hub 開著時（關掉就 UnregisterHotKey），被別的程式用了就不搶。
22. **版本紀錄**：待收的重點從 pending 那個 commit 的 `docs/worklog.md` 抓（`sources.worklog_points`，同一個 sha 只抓一次、存在 state.json 的 worklogs）。
    所以每一版的 worklog 標題一定要有版本號（`## v0.5.0（日期）— 重點｜狀態：…`），條列寫重點。
25. **專注模式**（`hub.focus_until`）：只影響提醒（動態島不跳 `show_flash`、「有新版」列收起來、卡片更新只留一行），不擋任何按鈕；
    到時間用一次 `after` 結束（不輪詢），`close()` 要取消。
30. **動態**（`Hub.log_event`／`events`，最多 400 筆）：打開、更新、還原、收更新、整理空間、加／拿掉軟體都記；加新的動作時一起記。
    **體檢**（`Hub.health`）只看這台電腦的檔案、不連網，每一項要給修的方法（`fix`）。
32. **迷你列、閒置休眠**：迷你列（`MiniBar`）收起主視窗、縮成螢幕邊一條線；閒置休眠只停 Yeep Hub 自己的動畫，**不關任何軟體**。
    直接呼叫的函式（`_draw_header`、`refresh_data`、`MiniBar.collapse`）要先取消排著的那一次（第 13 條；`tests/test_localapps.py` 關視窗後會檢查有沒有留下）。
33. 小視窗用 `_Dialog`（自己的捲動，滾輪綁在那個視窗上）：**不要在小視窗裡用 `ScrollFrame`**，它的滾輪是 `bind_all`，會搶走主視窗的滾輪。
    捲動區的範圍一律用 `scroll_with(canvas, 裡面那一塊)`（v0.89.0）：只綁 `<Configure>` 的話，捲到下面時內容忽然變短，Tk 會把整塊藏起來、不說大小變了，畫面就一直是空白（`tests/test_scroll.py`；亂按測試也會看）。
    小視窗裡的動作會重建主視窗的（換顏色、換首頁），用 `self.redo(fn, again)`：視窗留在原地、裡面重做，不要自己關掉再開（中間會有 0.3 秒看不到它）。
35. **自訂順序**（`Hub.move_card`、`ui.order`、`sort = custom`）：拖曳只綁在卡片的名字、圖示、標題列（不影響按鈕）；拖不到 10 px 不算。
    要有不用滑鼠的方法（卡片「⋯ 更多」→ 往前／往後移一格）。
38. **高解析度螢幕**（使用者 2026-12-14）：`gui.main()` 開 Tk 之前呼叫 `taskbar.set_dpi_aware()`（per-monitor；不然 Windows 會把視窗放大，字糊）。
    新的寬度、高度不要只寫死像素：會影響能放多少字的（卡片、小視窗的最小寬度）乘上 `HubWindow.ui_scale()`；自我測試的 150% 一定要過。
    換螢幕：視窗移動停下來 0.4 秒後 `check_dpi()` 查一次（`taskbar.window_dpi`），不一樣才改 tk scaling、字重算、`rebuild()`；不輪詢。
46. **拖曳改大小不卡**（v0.10.0，`HubWindow._note_resize`／`defer`／`settle`）：第一下照常重排；`RESIZE_SETTLE_MS` 內連續改 → 貴的工作（卡片 `queue_fit`、欄數 `_queue_layout`、
    標題列）記著、停下來做一次；拖曳中漸層用 `canvas.scale` 拉長。剛打開的 `LIVE_AFTER_MS` 內不算拖曳。視窗的 `<Configure>` 用 Tcl 的 `%W` 過濾只叫視窗本身
    （不要再用 `root.bind("<Configure>")`：每個子元件改大小都會叫一次 Python）。自我測試、測試量排版前 `_pump` 會 `settle_all()`。新的「跟著寬度重算」的工作要走 `defer`。
    一次性的 `after` 用 `self._later`（close 時一起取消，第 13 條）。
    **v0.48.0**（使用者 2026-12-24「放大縮小視窗的時候會有卡頓」）：拖曳中捲動區裡面的寬度也不改（`ScrollFrame.on_width` → `HubWindow._on_width`），不然每一格幾百個元件都要重排；
    還在拖曳的判斷用 `RESIZE_AGAIN_MS`（1 秒）和「滑鼠按著」（`mouse_down`，Windows），不能用停下來的時間（160 毫秒）判斷：電腦忙時一格就超過，等於沒有延後。
    寬度變了一律先算欄數再改寬度，卡片照欄寬（`card_width`）算一次就好（`Card._fit_used`）。改到這裡要跑 `tests/test_resize.py`。
48. **「有新版」列的一句話**（`update_highlight`、`one_line`）和**這週小結**（`Hub.weekly_lines`，動態視窗最上面、「⋯」和 Ctrl+K 都有）：只讀這台電腦存的資料。
56. **v0.14.0**：右下角圖示的提示字＝`tray.progress_tip`／`Tray.set_tip`／`update_tray_tip`（背景收更新每一行進度時改，收完改回名字；只留「3/4」這種步驟）。
    錯誤紀錄：`Hub.write_error`／`recent_errors`／`error_issue`（體檢 `fix: errorlog`，只讀 `logs/error.log`；`errors_seen` 之後的才算），畫面的 `log_error` 一律走 `write_error`。
    每天檢查的時間：`parse_hhmm`、`ui.auto_check_time`（看不懂的不存）。整批收：`batch_note`，藏在背景時 `batch_summary` 只跳一個通知、每個軟體不另外跳。
    開機延後：`autostart.DELAY_S`、`run_command(delay=)`、`parse_delay`（`--delay N`，最多 600 秒；只在 `--background` 時等，等完才看有沒有已經開著的）；
    `ui.autostart_delay`（預設開），改了用 `refresh_if_enabled(delay=)` 只改指令、不動工作管理員那邊的開／關。
57. **v0.15.0 排版和按鈕**：排法三段（`VIEW_MODES`：normal／compact／list；`ui.compact`＋`ui.list`，`list_mode` 時 `compact` 也是 True、欄數固定 1）。
    列表排法的按鈕放在 `Card.side`（名字右邊；太窄時 `fit` 把它移到名字下面），只放 `Card.main_action` 那一顆＋「開啟」＋「⋯」。**每張卡片只有一顆實心按鈕**（測試會數）。
    卡片 `rowconfigure(5, weight=1)`：多的空間在說明和按鈕中間。分組收合 `ui.groups_closed`／`toggle_group`／`group_title`：**收起來的分組卡片照樣要建**（收更新、`jump_to` 找得到；`jump_to` 會自己展開）。
    `Btn`：`off(原因)`（灰掉一定順便給原因，`Tip` 浮出來）、`set_progress(pct, 字)`（`Card.update_btn_progress`）、`ring`（焦點框 2 px、留白少 1 px，大小不能變）。
    小視窗記位置 `ui.dlg_geo`（`dialog_geometry`／`remember_dialog`／`fit_geometry`；示範資料不記；不放進設定備份）。外觀 `auto`＝跟著系統（`theme_pref`、`follow_system_theme`，只在視窗回到前面時看，不輪詢）。
    動畫一律先問 `motion_ok()`（減少動畫、休眠、專注時不跑）。Tk 沒有半透明：卡片「淡入」是外框顏色漸變（`Card.fade_in`），不要假裝做得到真的淡入。
    設定視窗 `SettingsDialog`／`switch_rows`／`Switch`：和「⋯」是同一批設定，加新的開關兩邊都要有。
62. **其他 v0.16.0**：`sources.notes_between`（跳過好幾版時每一版的說明）；`estimate.expected`／`remaining_text`（收更新用最近 5 次的中位數，`Card.receive_left`）；
    收更新排時間（`ui.receive_remind_at`、`schedule_receive_remind` 一次 `after`、錯過 12 小時內打開還提醒；**到時間只提醒、打開收更新視窗，不會自己收**）；
    打開速度（`Hub.note_startup`／`startup_stats`／`_startup_issue`，開機那次另外記；體檢 `fix: housekeep`）；Ctrl+K `palette_deep_items`（只讀存著的更新說明和動態，打兩個字以上才找）；
    一鍵組合（`ui.app_sets`、`Hub.add_to_set`／`remove_from_set`／`sets_of`、`HubWindow.open_app_set` 間隔 `SET_GAP_MS` 一個一個開，不同時開）；
    動態匯出（`Hub.report_text`：只有這台電腦存的版本、體檢、收更新紀錄、動態）；網站 `pendingSource`／`pendingVersion`／`summarizeRuns`／`pendingLine`（只讀公開資料，**Tallomi 不顯示**）。
64. **v0.18.0**：共用外觀（yeep-core 1.7.0）＝`Hub.share_look_on`／`push_look`（`build()` 每次叫，一樣就不寫，免得各軟體重畫）／`set_share_look`（關＝`clear_prefs`）／`share_font`／`FONT_CHOICES`；
    「外觀」選單和設定視窗（`switch_rows` 的 `share_look`）都有；`ui.share_look`、`ui.share_font` 放進設定備份。各軟體自己的外觀設定不改，只在有 `prefs.json` 時照它。
    「軟體間」：`msg_log` 的 `expired`（7 天沒人拿＝灰色「過期了」）、`forget_taken_msgs`（「清掉已拿走的」，`ActivityDialog.clear_btn`）。
    apps.json：Inspectr `accepts: ["db"]`、Notebook Launcher `["notebook", "sample"]`（它們不用 yeep-core，照 `docs/integration.md` 的格式自己讀寫，只比對自己最近開過的）。
    **捲動區會長得很高的 Frame 用 `tall_bg()`**：X11 上不畫底色（Tk 畫 Frame 底色時開一張一樣大的 pixmap，超過 32767 → BadAlloc，整個程式被關掉；
    150%、40 個假軟體、一欄時就會超過）；Windows、Mac 照畫。`card_width()` 在視窗還沒排好（寬度 < 100）時回最窄的卡片寬，不要算成 120（字會換行成一條很高的字）；
    `Card.fit` 量到不合理的左邊距（大於卡片寬的 1/3）就用預設的。這樣排版自我測試在雲端沙盒（預設 640×480 的 Xvfb）也跑得完。
65. **背景工作的進度不能一筆一筆畫**（v0.19.0，使用者 2026-12-15 影片「捲動頁面卡頓」：收更新跑測試一秒印好幾百行，每行都改卡片的字、重畫動態島、改右下角提示，
    `_poll` 又一次把佇列清光 → 視窗來不及捲動）：`_poll` 裡 `recvline` 只記在 `_recv_pending`（每個軟體最後一行），`_flush_recv` 最多 `RECV_UI_MS`（0.4 秒）更新一次、
    字一樣就不動；`progress`（下載／安裝）每一輪每個軟體只畫最後一筆（`_apply_progress`），某個軟體的結果（done）之前先把它的進度畫完、丟掉還沒畫的那一行。
    以後新增「背景執行緒一直丟東西給畫面」的功能，一樣要併在一起畫（`tests/test_receive_progress.py` 有 3000 行的測試）。
70. **主視窗的滾輪只管主視窗**（v0.23.1，使用者 2026-12-17 影片：在「上次收更新的紀錄」裡滾，後面主視窗也一起捲）：`ScrollFrame` 的 `bind_all` 一律先過 `_mine(e)`
    （事件的元件 `winfo_toplevel()` 是主視窗才捲；元件名字是字串的先 `nametowidget`；找不到就不捲）。小視窗、選單、浮出說明自己處理滾輪。
    **測試碰收更新紀錄**：`tests/__init__.py` 把 receivemark 的 `path`／`_hub_mark_path` 包起來，暫存資料夾以外的一律 AssertionError（雲端也抓得到）；
    v0.38.0 起防護本身是 yeep-core 1.13.0 的 `testguard`（`guard_receivemark`、`guard(owner, "honors_confirm", mode="quiet")`），各軟體共用；要加新的防護先改 yeep-core。
    打開 `hub.marks` 前一定 `tests.helpers.isolate_marks(hub, 暫存, keep=那個軟體)`（v0.23.0 在使用者電腦讀到 Tallomi 真的紀錄，5 個測試沒過）。
71. **首頁「今天」一列、有新版收成一行、AI 連線轉 Magic Tool**（v0.24.0，使用者 2026-12-18 要「做你給的所有改善建議」）：
    `dock_rows()` 把有新版（updates）和最近用過（recent）合成「今天」一列，同一個軟體只出現一次，有新版的在前；第二列「★ 常用」，沒釘選時畫虛線提示 `empty_pin_hint`（`dock_tiles` 維持 None）。
    卡片的有新版預設一行：「更新」＋「▾」（`update_menu_items()`：稍後／先不要這一版／暫停更新 1 週）＋「▾ N 條說明」；展開才列全部說明和按鈕。測試改查 `update_menu_items()`，不查卡片上的按鈕字。
    深色主題有 glass／field 顏色；淺色主題的動態島用 glass。`PEERS` 加 Magic Tool：`proto: "line"`（一行 JSON，`ai_link.json`，op list／content），要 Magic Tool v0.75.0。
72. **樣品編號、收更新健康度、多久沒用、設定同步資料夾**（v0.25.0）：`HubWindow.palette_sample_items(q)`（像樣品編號：3 字以上、有數字、沒空白）
    → 每個 `accepts` 有 `sample` 的軟體一列，按下去 `handoff(None, 對方, {"sample": q})`；`Palette.matches` 用沒轉小寫的原字。
    `hub.receive_stats()` 從動態的 receive 那幾筆算（每個軟體最近 10 次），原因用 `RECEIVE_GROUPS` 分類；`HealthDialog.show_receive_stats` 只給擁有者。
    `hub.unused_apps()`：`installed_seen`（view() 時記下第一次看到裝好）＋`opens`，超過 14 天沒開的進 `weekly_lines` 的「多久沒用」。
    `prefs.sync_*`：同步資料夾放 `YeepHub 設定.yeephub.json`，`digest` 只算設定本身；別台存的還沒問過你（`sync_seen` 不同）就不蓋掉（'waiting'）。
    `sync_dir`／`sync_seen` 是這台電腦自己的，不進 UI_KEYS、不匯出。
73. **展示模式、截圖捲到才讀**（v0.26.0）：展示模式（`ui.present`、`Hub.present`／`show_owner`、`HubWindow.toggle_present`，「⋯」和 Ctrl+K 都有）
    只改畫面：卡片只寫資料夾名稱（`display_folder`）、不讀即時數據（`card_data`）、`view` 拿掉擁有者的欄位，標題列的收更新、篩選、指令都看 `show_owner`；
    背景的收更新紀錄、檢查照常看 `owner_mode`。**新的擁有者按鈕、會露出路徑或金額的畫面一律看 `show_owner`／`display_folder`**。
    截圖：`Card.fit` 先問 `HubWindow.shot_in_view`，畫面外（差半個畫面以上）的先放一樣大的空白圖（`Images.blank`／`best_size`），
    `ScrollFrame.on_view`（捲動、內容變了）排一次 `_lazy_shots` 再讀；量不出來就直接讀。

76. **v0.30.0 畫面小項**（都不加輪詢）：搜尋框的狀態詞 `SEARCH_STATUS`（`HubWindow.matches`；整句剛好是那個詞才算，其他照舊找名字）；
    `Palette.matches`：沒打字時 `ui.palette_recent`（最多 5 個動作，`run` 時記；放進設定備份）排前面，「？」只列動作；
    右下角選單 5＝`quiet`（`on_tray`：專注模式 1 小時／再按取消），專注時 `tell_news` 不跳通知；
    `ActivityDialog.set_only`／`pick`（receive／failed，`FAILED_WORDS`）；`Card.say` 排一次 `MSG_SETTLE_MS`（10 分鐘）的 `settle_msg`
    （收成一行淡字；正在跑的不動；新訊息、`destroy` 取消）。

78. **v0.32.0**：狀態點 `dot_state(v)`（fix／receive／update／ok／None）＋`Card.set_dot`（小 Canvas 用 `place` 疊在圖示右下角，不佔排版）；
    方向鍵 `HubWindow.kb_cards`／`kb_move`／`kb_act`／`kb_select`（`on_key`：游標在輸入框、指令面板開著、按著 Ctrl 時不算；選到的卡片外框＝`Card.edge()`；
    Enter／U／R 只是按卡片上那一顆，灰掉的不動）；`SettingsDialog.DEFAULTS`／`changed_rows`／`reset_defaults`（跟電腦有關的開關不列）；
    `refresh_cards(changed_only=True)`＋`card_sig`：**只用在只查了幾個軟體的地方**（`_quick_tick`、`_publish_recheck_tick`、`refresh(only=ids)`）。
    平常的 `refresh_cards()` 照舊全部重畫——卡片還會直接讀設定、即時數據、外掛按鈕，那些不在 view 裡，不要把預設改成只畫有變的。

79. **v0.34.0**：每軟體自動更新 `ui.auto_update_apps`（{id: on／off}，沒列＝跟著總開關；`Hub.auto_update_mode`／`auto_update_for`／`set_auto_update_mode`，
    卡片「⋯ 更多」的子選單＝`("sub", 標題, [(文字, 動作)])`，`Card.on_more` 會畫）；**問「要不要自動更新」一律用 `auto_update_for(aid)`**，不要直接看總開關。
    自動更新後 `Hub.note_auto_updated`（state `auto_updated`）→ `HubWindow.tell_auto_updated`（`show_window` 之後、或視窗開著時裝好就說；每版一次）。
    體檢 `HealthDialog.AUTO_FIX`／`fix_all`：只放「不用使用者決定、做了沒壞處」的（housekeep、errorlog），其他照舊一項一項。
    設定 `SettingsDialog.query`／`apply_query`（看每一列裡所有的字，新加的區塊不用另外處理）。
    網站每軟體一頁：`appFromHash`（`#app/<id>`，id 只收英數、底線、減號）、`renderPage`、`howToInstall`（v0.68.0 起這一頁才有版本紀錄，首頁只有封面）；
    `hashchange` 只綁一次、叫 `root._yeepDraw`。沒有新的 html 檔，所以 sw.js 的 SHELL 不用加，只把 CACHE 往上加。

80. **v0.35.0**：設定分頁 `SettingsDialog.TABS`（照每一列的字裡有沒有那幾個詞歸類；新設定的標題、說明寫到那些詞就會自己進對的分頁，都沒有的只在「全部」；有打字時不管分頁）。
    第一次使用 `WelcomeDialog`（`HubWindow.should_welcome`：不是擁有者、不是示範資料、`ui.welcomed` 沒設、一個軟體都沒裝；`maybe_welcome` 在打開和 `show_window` 後各排一次）：
    裡面的按鈕只叫卡片的 `on_install_new` 和 `switch_rows` 的開關，**不要在引導裡放別的地方沒有的動作**；關掉就算看過。
    網站：`data-copy-url`／`data-share-url`（`navigator.share` 有才顯示），事件綁在 `#apps` 上一次。
    查過不用做的：launcher 的 Release 資產 GitHub 本來就給 `digest`（sha256），`sources` 讀、`Net.download` 比對——v0.22.0 的 worklog 寫「沒有驗證」是錯的；
    AI 連線視窗本來就有「最近 AI 做了什麼」；收更新成功率在體檢的收更新健康度（v0.25.0）。

81. **v0.37.0**：上次做到哪＝`Hub.resume_of(aid)`（那個軟體即時數據的 context ∩ 它自己的 `accepts`；走 `card_data`，所以展示模式、關掉即時數據時是空的）；
    `DockTile(resume=)` 把值寫在小字、`dock_open(aid, resume=)` 走 `handoff(None, aid, ctx)`（和卡片「帶到…」同一條路，第 63 條的限制照舊）；
    數字鍵、右鍵「打開（不帶資料）」不帶。「有新版」那格不帶（點了是跳到卡片）。v0.39.0：有資料的格子小字寬度 `name_px × 1.6`，完整的在 `DockTile.resume_tip`（滑鼠停留，`on_enter`／`on_leave`）。
    引導第四步 `WelcomeDialog.pick_theme`：換外觀會 `build()` 重畫（卡片是新的），所以引導關掉再開；`ui.pin_hinted`：新裝成功而且沒有釘選時說一次。

89. **畫面重新設計**（v0.50.0，使用者 2026-12-24「用數個專業工程師以及藝術總監的角度親自操作…讓使用者眼前一亮、容易上手，按鈕有點陽春」）。和前面的規則不一樣的以這條為準：
    - **「開啟」永遠是卡片上唯一的實心按鈕**，用軟體自己的顏色，固定在說明正下方（`Card` 的列：上緣圖 0、名字 1、說明 2、按鈕 3、訊息 4、內容 5、需要 6、空白 7）；
      更新、收更新是淡底色（`kind="soft"`）。還沒裝時主要的才是「安裝」。說明留幾行由 `HubWindow.tag_lines` 決定，同一列的按鈕要在同一條線上（`tests/test_look.py`）。
    - **啟動磚**（`DockTile`）：整塊軟體的顏色，**點一下就打開**，有新版的也一樣；跳到卡片在右鍵。沒釘選的提示接在「今天」那一排後面，不另外佔一列。
    - 畫圖都走 `paint.Painter`（圓角、圖示、按鈕底圖，全部標準函式庫，結果有快取，`win.paint`）：新的框用 `RoundFrame`、小標籤用 `Pill`、勾選用 `Check`、
      按鈕用 `Btn`，**不要再用 `tk.Checkbutton`、`tk.Radiobutton`，也不要用字型裡的符號當圖示**（每台電腦畫出來不一樣）；要新的圖示加在 `paint.ICONS`／`GLYPHS`。
      `Btn` 開頭的符號只是代號，`cget("text")` 還是原本的字；`cget("image")` 故意回空的，排版檢查才會量它。
    - 會換行的字用 `Para`，不要用 `tk.Label`：Tk 只在空白斷行，「Claude 準備好…」會變成 Claude 自己一行。小視窗中間那一欄的寬度由 `_Dialog.fit_rows` 算，不用寫死。
    - 顏色上面放字一律先過 `paint.on_color`／`readable`（對比 4.5 以上，測試會檢查每個軟體的顏色 × 每種外觀）。
    - `paint.mix`、`_corner_data` 一次打開會跑好幾萬次：改的時候量一下打開視窗的時間（v0.50.0 比 v0.49.0 多約 0.1 秒，8 個軟體）。
    - 標題列不放裝飾（清爽、深色），按鈕後面的顏色由標題列告訴每一顆（`Btn.set_under`）；漸層上面加形狀的話，圓角外面的顏色會對不上。
    - 小視窗第一次開在主視窗中間（`center_on`），之後照記住的位置。
91. **給沒有技術背景的人用**（v0.52.0，使用者 2026-12-24「用完全沒有理工背景的角度來操作軟體…除了吸睛外也要能留住使用者」；`tests/test_plain_user.py`）：
    - 一般使用者（不是 `owner_mode`）的首頁和設定不出現只有寫程式的人才懂的字（分支、pending、yeep.json、開發資料夾、收更新）；版本號、資料夾路徑、AI 連線的按鈕是擁有者才預設看到。需要時在「⋯」→「進階」。
    - 裝好的卡片只有「開啟」「更多」；沒裝的只有「安裝」（一鍵裝到平常的位置，`on_install_default`），不放灰的「開啟」。新的網址按鈕（`entries`）裝好後自動收進「更多」。
    - 「⋯」（`menu_items`）第一層最多 15 項、卡片「更多」最多 10 項（測試會數）；新的設定放進四個子選單之一。`settings_items` 是同一批項目攤平的，給測試和搜尋用。
    - 第一次打開先問主要用在哪（`ui.use_for`＝`life`／`lab`／空的）：那一組排前面、另一組先收起來。
    - 釘在「常用」的不再出現在「今天」。大磚（`ui.big_tiles`）的數據走 `view()["data"]`，所以展示模式、關掉即時數據時自動沒有；新的顯示數據的地方也要走這條。
    - 提醒那一條（`set_notice`）一次只有一個：`check_outdated`（重新打開）不蓋掉別的。收更新還在跑時不叫人重開（檔案可能會換回去）。
    - 網站最大的那一塊是 `hub.start`（這是什麼、下載），三步在封面下面；手機上不給 Windows 的下載。`hub.wants`（想做的事）v0.68.0 起不排成一排按鈕，改成搜尋認得（第 109 條）；Magpie 不寫在裡面（v0.45.0 決定的）。
92. **白話的一句、打開中、問一次自動更新、先畫看得到的**（v0.53.0）：
    - 卡片上的那一句走 `localapps.one_line(app)`：有 `plain` 就用它，沒有才用 `tagline`。`plain` 不放專有名詞（`test_yeep_json.py` 會擋）；各軟體的 `yeep.json` 想自己寫就加 `plain`，寫了以它為準（同第 1 條的共用欄位）。
    - 「打開中…」是 `card.opening`，叫起來之後固定 `OPENING_MS` 就放開，不輪詢、不去找對方的視窗。這段時間從哪裡再打開都只說一聲（`open_app` 開頭擋）。
    - `offer_auto_update` 一輩子只問一次（`ui.auto_offered`），答「好」＝按設定裡同一個開關；開發資料夾不算（擁有者用收更新）。AI 不能代為回答。
    - 整個畫面重建（`build`）包在 `hub.same_moment()` 裡：同一個軟體的 `view` 只算一次。只能包「純粹畫畫面」的一小段，裡面不要改資料再讀。
    - 換外觀用 `build(first_screen=True)`：沒畫到的卡片 `card.unfilled` 是真的，`_fill_tick` 接著畫；新的程式要用卡片裡的元件時，先看它畫了沒（`refresh` 一次就好）。
105. **首頁是「封面牆」**（v0.67.0，使用者 2026-12-26 22:25「所有介面都可以繼續美化創新 現在太單調了」→ 看過三個方向 → 22:40「好 就這樣做 並且未來會有更多軟體喔」）：
    - `ui["home"]`：「wall」（沒選過的人；v0.69.0 起再看 `ui["wall_style"]` 是封面牆還是冰箱，第 110 條）或「cards」（以前自己換成精簡、列表的人，和按過「換回卡片」的）。封面牆不動卡片的排法設定，換回來還是原本那種。第一次換過來上面說一聲（`tell_new_home`），只說一次；
      用精簡、列表的首頁不會自己換，問一次要不要看看，看了不喜歡一鍵換回原本那一種（v0.76.0；沒說的話，更新了十版看起來跟沒更新一樣）。
    - **每個軟體照舊有一張 `Card`**，平常藏著、內容在背景補（`_fill_tick`），點「詳細」才放到右邊。更新、收更新、AI 連線、說「上次沒收成」全部走它，不要在封面牆另外寫一套。
      卡片上那一行訊息（`Card.say`）藏著的時候沒人看得到：出錯的寫在右邊（`wall_notes`），其他的在標題列說一聲（`card_said`）。
    - 點封面＝打開；右鍵、「⋯」＝選單（裡面都是卡片上本來就有的動作）；拖＝換位置。**開著的時候封面不會自己換位置**（`wall_order` 記著），不然下次會點錯。
    - 右邊那一塊（`side_rows`）照要緊的排：沒開起來的 → 正在收、下載 → 收得了的 → 雲端還在測 → 有新版 → 要請 Claude 修 → 只改規則的。
      沒有按鈕的那一格一定寫為什麼（「Magic Tool 收完就能收」「雲端還在測（2/3），全部通過才能收」）。一樣的格子留著，只重做有變的（`Side.fill`）。有新版的超過 8 個只列 6 個，其他按了才列。
      窄的視窗（放不下）：標題列一顆「N 個更新」，按了蓋過封面。一般使用者沒有事時整塊收起來。
    - **沒事的時候右邊也要有東西**（v0.72.0；使用者平常最常看到的就是這個樣子）：這七天的長條（`Hub.week_days`、`gui_preview.WeekBars`，動態也用同一個）、「剛換好的」最近三天的新版各多了什麼（`Hub.fresh`）。
      只有一兩件事時，下面空著的地方也列剛換好的。都是這台電腦本來就存著的，只在畫面上，**不給 AI、不進回報**。示範資料用 `demo.calm(hub)`，`wallcheck` 也量這個樣子。
    - **一個一個收的時候右邊一直是總覽**（v0.75.0）：正在收的（第幾步、還要多久）、「接著收這個」「排在第 2 個」、收好的、沒收成的（旁邊直接有「看紀錄」）都在同一塊，不要跳去某個軟體的詳細。
      封面左上角：收好了（綠）、上次沒收成（紅）。收完的總結每個軟體寫這一版多了什麼。
    - 右邊最上面的大字要和下面列的對得起來（v0.76.0）：有「打不開」的是「1 件事要你看」、只剩雲端沒過的是「1 個要請 Claude 修」、在下載的是「正在換新版」，都沒有才寫「都收完了」。
    - **一次好幾版的，每一版多了什麼都看得到**（v0.77.0；好幾個對話會各自疊，一次收六、七版很平常，以前只看得到最新那一版的）：待收的前面幾版從 `release.json` 的 `history` 讀（本來就抓的那個檔，不多連一次網路；每版只留兩句），
      右邊、收更新清單、總結、版本紀錄、指令面板都用 `sources.pending_versions`／`pending_line(pend, 現在發佈的版本)`。換好之後「剛換好的」用 `Hub.whats_new`（`note_jump` 記著從哪一版來的，只存在這台電腦、不給 AI），點進去打開「改了什麼」小視窗。
      網站還沒跟上時不拿上一版的說明來充數。
    - **「改了什麼」是自己的小視窗**（v0.78.0，`gui_notes.NotesDialog`）：說明一條一兩百字、一次六、七版，塞在右邊窄窄的那一塊要捲好幾頁。上面是封面，一版一段：左邊版本和日期，右邊每一條開頭那句用粗的（`sources.lead`）、細節在下面；
      下面那顆就是卡片上的「收更新／更新」。放不下全文的地方（右邊那幾列、詳細裡展開的、總結）只寫 `sources.brief`：不能停在半句話、不能斷在括號裡，改了規則跑 `tests/test_notes.py`。
      只有一個新版的通知（v0.81.0）：標題「Magic Tool v0.117.0 可以收了」、內容寫多了什麼，點了打開「改了什麼」（`notify(..., notes=True)`）；收好了的地方（通知、進度視窗、右邊那一格）都接得到「多了什麼」。
      八版以上先列新的六版，前面的收成一行（v0.85.0）。一次疊很多版時，最後那一版的更新說明第一條寫最明顯的改變：右邊「剛換好的」、舊版 Yeep Hub 的卡片都只看得到那一條。
      已經發佈的有「複製給同事」（v0.84.0，`share_text`）：只有公開的說明和網址，不能放路徑、卡片上的數字、還沒發佈的版本。
      自動更新裝好的（v0.83.0）：回來時上面一條寫換了哪幾個、旁邊看得到多了什麼（`_auto_notice`），不要再說「卡片上有」——封面牆上沒有卡片。
      只看某一版的：`open_notes(aid, 版本)`（版本紀錄的「看全部」、指令面板找到的某一條，v0.80.0）；版本紀錄每條只寫開頭那句，一眼看得完全部的軟體。
      網站上每個軟體的「改了什麼」也是先粗體、再細節（v0.79.0，`docs/app.js` 的 `lead`，和桌面版同一套規則；`tests/lead_cases.json` 兩邊都測，改一邊要改另一邊）。
    - 小視窗、按鈕要用某張卡片時，按下去那一刻再用 id 找（`win.cards.get(aid)`）：換排法以後卡片整張是新的，記著舊的會按到拆掉的那張。
    - 打開中：封面上一條線在跑（`Wall._sweep`），軟體的視窗出來就停；只有這時候動，「減少動畫」不動。
    - **封面和右邊不寫卡片上的個人數字和最近一筆**（即時數據只在點開的卡片裡）；待收的那一句用寫給使用者看的更新說明（`sources.pending_line`），開發紀錄只在「版本紀錄 → 待收」。
    - 封面牆的按鈕全部是平的（`Btn.plain`：沒有外框、漸層、厚度），小視窗裡的也一樣；新的按鈕樣式兩種首頁都要看過。
106. **封面圖**（v0.67.0，`covers.py`、`docs/covers/`）：
    - 一個軟體一個小 SVG（幾 KB），網站和桌面版同一份。**只能用 `covers.py` 最上面列的那幾種圖形和純色**（漸層、濾鏡、圖片、CSS 桌面版不認得，`tests/test_covers.py` 會擋）；都是自己畫的，不放有著作權的圖、別人的標誌或角色。
      名字不用畫；`data-strip` 是放名字那一條的顏色（白字或深字要看得清楚），`data-bleed="1"` 圖延伸到名字後面。一張要直的、橫的、方的都好看：`python tools/cover_preview.py <id>` 一次看五種大小。
    - 沒有封面檔的（以後新加的、使用者自己加的）照 id 挑一種圖樣、用它的顏色（`PATTERNS` 十種），同一個軟體永遠是同一種；yeep.json 可以寫 `cover`。`tools/add_app.py` 會先做一張放進 `docs/covers/`。
    - 圖照剛好的大小現場畫，不留一大堆尺寸、不寫到硬碟。大張的（2K、4K 螢幕）先畫低解析度的馬上出現，再用 `covers.steps` 一小步一小步換清楚的（一次最多 `Wall.SLICE` 14 毫秒），中間滑鼠還能動。
      正在用的圖由 `Tile.img` 留著；留著備用的最多 `MAX_KEEP`。使用者的 GIF 只貼現在這一格（`Picture.paste`），滑鼠在上面才動；每一格都放大存起來的話一張大封面就要上百 MB。
    - **會跟著時間變的封面**（v0.74.0）：SVG 裡 `fill="白天" data-night="晚上"`（白天寫 `none`＝晚上才出現），最外面 `data-strip-night`；晚上＝18:00～06:00（`covers.is_night`，網站 `isNight` 一樣）。
      桌面版算好下一次什麼時候會變才醒來一次（`watch_sky`），叫到前面時也看一次；沒標的封面白天晚上是同一張，不重畫。晚上的顏色要和白天同一個色系（使用者認顏色），改了跑 `cover_preview.py --index`。
      測試、截圖、網站的圖一律固定白天（`covers.NIGHT = False`）。
107. **封面怎麼排**（v0.67.0，`wallplan.py`）：第一排一張大的加旁邊幾張，下面一排一排，兩邊切齊、沒有洞；放得下就剛好填滿，放不下就往下捲，每張不縮到看不清楚；很矮的視窗第一排不超過看得到的高度。
    1～60 個軟體 × 8 種大小 × 4 種縮放都要成立（`tests/test_wallplan.py`）。搜尋、篩選時改成一樣大的格子（打字時不會忽大忽小）。超過 12 個軟體才多一排分類。
    視窗變寬、變窄時先決定右邊那一塊在不在（`place_side`），封面只排一次。畫在 Canvas 上的字 layoutcheck 看不到，由 `wallcheck.py` 量（名字被截短、超出封面、按鈕蓋到標題都會抓到）。
    測試的示範資料預設是卡片首頁（`demo.make(home="cards")`），測封面牆寫 `home="wall"`；`YEEPHUB_DEMO_HOME=wall` 可以把全部測試用封面牆跑一遍，只看有沒有當掉（量卡片位置的本來就會不過）。
    窄的視窗：從封面打開的詳細看完回封面、從「N 個更新」打開的回那一塊；開始找東西就讓封面出來（v0.67.0 第二次推）。
110. **首頁「冰箱」**（v0.69.0，使用者 2026-12-26 選的「以後放進換樣子」；`fridgeplan.py` 純計算、`gui_fridge.py` 畫）：剖開的稀釋冷凍機，每個軟體一顆樣品，**掛在哪一層＝現在的狀態**，越新的越冷。
    - `ui["wall_style"]`＝`fridge`，`ui["home"]` 照舊是 `wall`：標題列、右邊那一塊、點、右鍵、鍵盤、搜尋全部和封面牆同一套（`Fridge` 繼承 `Wall`），只有排法和畫法不同。以後要加別的樣子也這樣做，不要另外寫一套首頁。
    - 哪一層由 `WallMixin.fridge_stage` 決定，和右邊那一塊、封面左上角說的是同一件事（不能一邊說可以收、一邊掛在室溫）。擁有者五層；一般使用者三層（300 K 還沒裝、4 K 有新版、10 mK 最新的），沒有雲端、收更新那些字。
    - 位置照狀態排，不能拖、選單沒有「往前移」；換了一層就慢慢降過去（`_slide`，1.1 秒；「減少動畫」直接到）。平常不動。
    - 底圖是 Canvas 的方塊加幾個圓角（`fridgeplan.shapes`），不是一張大圖：改大小不用重算像素、4K 也不佔記憶體。樣品裡面是同一組封面（`covers.py`）。
    - 1～60 個 × 視窗大小 × 縮放都要成立（`tests/test_fridge.py`）：不疊、不超出、不壓到桿子；放不下就往下捲，樣品不小於 60。`wallcheck` 也量三種冰箱。
    - 溫度寫在左邊（大字、小一點的字）還是每一層上面，三種都算一次，用樣品最大的那一種（v0.70.0）；名字一行就放得下的那幾層矮一點。
111. **首頁是封面牆、冰箱時，到處都是同一張封面**（v0.70.0）：
    - 「詳細」（`Card.beside`）：上面是那張封面（`gui_preview.CoverArt`，會變的字也畫），名字大字，「開啟」（還沒裝時是「安裝」）拉到和「更多」合起來一整排（`fit_lead`）。
      下面那一塊寫著的事，標籤就不再寫一次（待收、有新版）。
    - 清單、小視窗、指令面板、迷你列前面的小圖示一律用 `app_image`／`app_badge`：小小一張封面（`covers.badge`，照剛好的大小畫，放大的螢幕不會一格一格的），Daybook 的寫今天幾號（自己畫的數字，不用字型）。
      使用者自己換過圖示的（`own_icon`）、自己換過封面圖片的，用他自己的；首頁是卡片、精簡、列表時照舊用軟體原本的圖示。**新的清單不要直接用 `icon_of`**。
    - **換封面**（v0.71.0，`gui_coverpick.py`；封面右鍵、詳細的「更多」同一份 `cover_items`）：十種圖樣（`covers.PATTERNS`）× 顏色，或自己的圖片。存在 `ui["cover_picks"]`＝`{id: [圖樣, 顏色]}`，
      用之前一律過 `covers.good_pick`（設定檔可能是別台電腦來的）；`Hub._overlay` 放進 `app["cover_pick"]`，`covers.cover_for` 第一個看它，所以封面牆、冰箱、小圖示、進度視窗自動都換。
      換了只重畫那一張（`cover_changed`），不要整個畫面重建。圖樣加新的：放進 `docs/covers/auto/`、`PATTERNS`、`PATTERN_NAMES`，顏色只用那六個代號。
    - 換行（`paint.break_text`）：一項一項的事實（「　·　」隔開的）整項換行、不留落單的點；數字和單位（「1～7 秒」「8.6 MB」）不拆開；最後一行不會只剩一個字。
108. **小視窗先講一個重點，細節收起來**（v0.68.0，使用者 2026-12-26 選的）：
    - `_Dialog.hero(數字, 一句話)`：最上面一個大數字＋一句話（「1 件事要你看，其他都好」「4 個要收，約 20～44 分鐘」），沒有數字就一句大字。視窗叫什麼在標題列，裡面不重複寫。下面的說明最多兩行。
    - `_Dialog.fold(列, 字, 名字)`：正常的、紀錄、進階的工具收在裡面，點整列（或 Tab 過來按 Enter）打開；重新整理後打開的還是打開。裡面的東西照樣先做好，只是不畫。
      要使用者處理的、會動到東西的按鈕不能收起來。
    - 收更新進度是 `gui_progress.py` 的 `ReceiveProgress`（封面、「4 分鐘後好」、在做什麼、第幾步），一大串紀錄在「看細節」。還要多久只用這台電腦的紀錄或雲端的時間估（`countdown`），沒有就寫「正在收」，不亂猜。
      「縮到背景，好了再叫我」記在 `win.call_me`：收完一定跳通知，就算 Yeep Hub 開著。
    - 體檢裡「沒壞，但有空做一下比較好」的（例如還沒有搬家檔）放「有空的時候」，不算進「幾件事要你看」，才不會和首頁說的不一樣。
    - AI 連線（`gui_ai.py`，v0.71.0）：先說「Claude 看得到／看不到 Yeep Hub」和一個開關；怎麼連（連過就收著）、看得到什麼、最近做了什麼在下面。`SEES` 要和 `docs/隱私.md` 說的一樣。
      動態：這週收好幾個、七天的長條（只數次數，只在畫面上）、每一筆前面是那個軟體的小封面。這週小結一個軟體寫一項（`weekly_lines`），不要一版一項。
    - **第一次使用**（`gui_welcome.py`，v0.73.0）：「主要用在哪」三塊各放幾張小封面，下面每個軟體一張封面、一句話、「安裝」（裝的時候那顆自己變進度，寬度不變），裝好了變「開啟」；
      只有網站的（Tallomi）也列，寫「不用裝」；兩個開關；顏色收起來。每一顆都是卡片、設定裡本來就有的動作。
    - 還原到哪一版：每一列寫「回去就沒有什麼」（`Hub.lost_by_rollback`，只讀存下來的更新說明），下面的列只寫比上一列再少掉的。沒有外掛時說外掛能做什麼、第一步按哪裡。
    - **看紀錄**（`LogDialog`，v0.86.0）：上面是封面、怎麼了（「v1.2.3 沒有收成」「Inspectr 沒有開起來」）、為什麼、可以怎麼做，最該按的那一顆放第一個；程式印出來的字在下面，沒印就不留空的框。
      呼叫的人給 `info["say"]`：`{head, tone, why, next, act}`。打不開的原因由 `openwhy.explain` 看最後那個錯誤翻成白話，認不出來就老實說，不要亂猜；新的原因加一行進 `openwhy.REASONS`（和 `tests/test_openwhy.py`）。
    - 內容放得下就沒有捲軸；捲軸的位置一直留著，出現、不見時字不會重新換行（v0.72.0）。
    - 新的小視窗照這個做；字有沒有被切掉用 `layoutcheck.audit(dlg.top)` 量（`tests/test_small_windows.py` 的 `fits`），開著、收著、寬的、窄的都要量。

112. **主視窗記住大小、位置、有沒有放到最大**（v0.73.0，`HubWindow.remember_window`、`gui_base.fit_window`）：只存在這台電腦（`ui["win_geo"]`，不放進設定備份）。停下來 1.5 秒才寫、藏起來和關掉前也寫；
    縮在工作列、藏在背景時不寫。在第二個螢幕上就留在那裡，那個螢幕不見了就拉回來。放到最大的：第一次看得到時才放到最大（開機藏在背景時不能自己跳出來）。示範資料、自我測試一律 1100×760。
    - **打開時只排一次**：畫面還沒出來時要知道大小一律問 `win_size()`，不要自己讀 `winfo_width()`（那時是 1）；標題列、分類那一排的高度第一次就要對（`_search_h`、`Flow.reflow(guess)`），
      猜錯會整面封面重畫一次（`test_covers_are_arranged_once_when_opening`）。
    - **一次排版不能卡很久**：要新畫的加起來太大就先畫粗的（`Wall.AT_ONCE`），畫了 `Wall.DRAW_S` 秒還沒畫完的先有底色和名字，接著一張一張補；名字量過的留著（`_label_of`），換回剛剛的大小不用重算。
    - **改了畫面跑一輪亂按**（`python -m tests.monkey`，`tests/test_monkey.py` 每次在 Linux 跑四小段）：例外會印出最後幾個動作。新的小視窗、新的首頁樣子要加進 `tests/monkey.py` 的清單；
      會叫出別的程式、對話框的新函式，那裡也要換成假的。
    - 元件自己的方法要晚一點再做，用 `win._later`：元件不在了它不會做；小視窗的 `attr` 要列進 `HubWindow.DIALOGS`（測試會檢查）。
113. **中文換行**（`paint.break_text`，v0.50.0；v0.73.0 加兩件）：常用的詞（`paint._KEEP`）不拆成兩行，新的常用詞往那裡加；一句短的說明剛好要兩行時用 `paint.balance`（斷在標點、兩行差不多長），
    截成幾行一律用 `looks.clip_lines`，不要自己切。網站的一句話用 `phrase()`（CSS `keep-all`＋詞後面的 `<wbr>`）。
114. **做到一半換外觀、換首頁，那件事要接著做完**（v0.86.0）：換外觀、換首頁、改名字會整個重建，卡片整張是新的，背景那件事拿著的還是舊的那張。
    - 背景跑完的結果（`_poll`）、排著的動作、小視窗的按鈕，一律先用 `win.live_card(card)` 換成現在畫面上的那一張；動作的入口（`open_app`、`start_update`、`start_rollback`、`start_receive`）自己會換。
    - 新的卡片用 `Card.take_over` 接著寫：正在做的事新增一種狀態，就加進 `Card.CARRY`。收到一半被搜尋、篩選藏起來的，重建時也要有卡片（`_layout` 裡 `_was` 那一段）。
    - 測試在 `tests/test_midway.py`：三種換法，收更新、下載、打開都要接得上。
115. **一定要打得開**（v0.86.0）：打不開就連收下一版把它修好都沒辦法，而且 pythonw 沒有黑色視窗，使用者看到的是「點了什麼都沒有」。
    - 記住的東西一律當作可能是舊版寫的、寫壞的：`store.section()` 一定給 dict；畫面設定型別不對的打開時就拿掉（`prefs.clean`、`UI_SHAPES`，新的清單、對照表要加進去）。
    - `gui._open_window`：開不起來就一步一步拿掉再開（畫面設定 → 查到的版本和紀錄），拿掉的留著（`ui_aside`，換一版再試一次；`state.broken.json`），上面說一聲（`tell_start_trouble`）。
      使用者自己選的東西（`KEEP_SECTIONS`）不能拿掉；新加的一節如果是使用者選的，要列進去。
    - 全部拿掉還是開不起來：`YeepHub.pyw` 的 `start` 寫 `logs/error.log`、跳視窗說怎麼辦。`YeepHub.pyw` 最上面不能 import `yeephub`（語法錯也要說得出來）。
    - `state.json` 每天留一份好的（`state.bak.json`），壞了就用它；一律用 `store.save()`，不要自己寫那個檔。
    - **畫面等背景，一定要有期限**（鎖用 `acquire(timeout=…)`、執行緒用 `join(秒數)`、關掉 AI 連線也是），鎖裡面只放最少的事：背景拿著鎖時 Python 可能剛好在收垃圾，要等畫面那邊刪一張圖；
      畫面又在等那個鎖，兩邊就永遠等下去，整個視窗當掉。測試裡開好幾個執行緒的，先 `gc.collect()` 再 `gc.disable()`。

### Windows、工作列、背景執行、設定

11. **打開軟體不跳黑色視窗**：Windows 用 `cmd /d /c <bat>` 加 `CREATE_NO_WINDOW`，輸出寫到 `logs/`；20 秒內結束就在卡片上顯示「開啟失敗」和紀錄最後幾行，
    另外給「用一般視窗開」。**不要用 `start`**：`start` 會把第一個加引號的字串當成視窗標題，沒加引號時後面的字全部變成 bat 的參數。
14. **工作列身分**：Yeep Hub 用自己的 AppUserModelID（`yeephub.APP_ID` = `Yeep112.YeepHub`）。`gui.main()` 開 Tk 視窗**之前**呼叫 `taskbar.set_app_id()`，
    捷徑（`tools/shortcut.py` → `tools/set_app_id.ps1`）也寫同一個 ID，釘選的捷徑和開著的視窗才是同一格。不要改這個 ID（改了大家的釘選會變兩格）。
    `set_app_id.ps1` 只放 ASCII（Windows PowerShell 5 讀沒有 BOM 的檔案用系統編碼）。
27. **設定備份**（`prefs.py`）：匯出不放安裝資料夾、AI 權限、擁有者的東西、快取、私鑰（搬私鑰用第 104 條的搬家檔）；匯入只收認得的欄位、圖片照 `media.import_picture` 的規則檢查。
    加新的畫面設定時，要不要放進備份要想清楚（加進 `UI_KEYS` 或特別說明不放）。
31. **整包搬家**（`portable.py`、`config.data_dir`）：程式資料夾有 `YeepHubData\` 就用它；開發資料夾（有 .git）不能用，`.gitignore` 也擋 `/YeepHubData*/`。
36. **體檢的 Python、捷徑檢查**只讀檔（bat 前 20 KB、.lnk），只在 Windows；捷徑只看「指到不存在的地方」才報（`Hub._bad_shortcuts`），不改捷徑。
49. **右下角圖示、開機自動啟動、通知、AI 跟著開**（v0.11.0）：`tray.Tray` 只把動作丟回畫面佇列（`("tray", 動作)`，`on_tray`），選單的動作都是畫面上本來就有的按鈕；
    `autostart` 測試一律用 `YEEPHUB_AUTOSTART_DIR`；`notify` 沒有圖示時改在動態島說。AI 連線的開／關記在 `ui.ai_auto`（使用者按「開啟」「中斷」時記），
    `restore_ai` 打開時照上次的。開機那次（`--background`）看到已經有一個開著 → `instance` 的 ping，什麼都不做。
53. **長久在背景開著**（v0.13.0，使用者：「像 Tallomi 一樣可以長久在背景執行」）：`root.report_callback_exception = log_error`（一個按鈕出錯寫 `logs/error.log`、動態島說一聲，不整個掉）；
    **會自己再排下一次的**（`_poll`、自動檢查、背景看收完了沒、關掉時自動更新、設定同步…）裡面的事用 `win._safely(…)` 包著（v0.86.0）：一次出錯只記下來，下一次一定照排。
    以前 `_poll` 中間出了沒想到的錯就不再排，之後進度、結果、點右下角的圖示、AI 連線全部沒有反應（`tests/test_errors.py`）；
    `tray` 剛登入時工作列還沒出來 → `retry_interval_ms` 重試（2 秒×30、10 秒×30）＋TaskbarCreated；`maybe_restart_self`：藏在背景、沒在忙、這個程式資料夾的 release.json 比正在跑的新
    → 先 `on_quit`（放掉 instance）、`_spawn_background` 開新的、再 `quit_app`（看程式資料夾自己的 release.json，所以不會一直重開）；`autostart.note_background_start` 記開機那次的時間。
    整個視窗停住 30 秒以上、或突然不見：`hang.py`（v0.87.0）把每個執行緒停在哪一行寫進 `logs/hang.log`，畫面回來或下次打開時併進 `error.log`（體檢看得到）。
    只有程式的檔名、行號、函式名；電腦睡著、對話框開著等你按不算。使用者說「當掉」「沒反應」時先請他按體檢的「看錯誤紀錄」→「複製給 Claude」。

96. **畫面不要沒事重畫、不要整頁跳**（v0.56.0，使用者 2026-12-24 的影片、「頁面刷新的時候會卡頓」「所有卡片都會重畫的樣子」）：Windows 上一個一個元件重畫看得到，電腦忙時要 2 秒。
    - 重新整理一律 `Card.refresh_if_changed`（比 `HubWindow.card_sig`）；直接 `refresh` 只用在那張卡片真的變了（展開、收起）。**卡片畫的時候讀了 `view` 以外的東西，一定要加進 `card_sig`**，
      `tests/test_steady.py` 的 `test_skipping_never_leaves_old_text` 加一種變化。`card_sig` 不看「幾點查的」，所以卡片上不要寫查詢時間（最下面那一行有）。
    - `draw_dock`、`draw_filters` 先比再畫；磚只差小字用 `DockTile.set_sub`（大小不變）。磚上多畫一種東西就加進 `_dock_sig`。`_layout` 不要先全部 `grid_remove` 再放回去；位置沒變的卡片不重新 `grid`。
    - 幾秒鐘的狀態（打開中…）只換字，不要在卡片上多一行：多一行會把下面全部推下去。會一直變長變短的字（雲端還在跑哪幾台）用 `ci_short`，全部的放在展開。
    - 測試量「重做幾個元件、幾張卡片移動」，不量毫秒。
    - **卡片上不放金額**（同一天）：畫面要顯示的即時數據一律走 `status.for_screen`；記帳軟體只放行 `SHOW_ONLY` 裡的，要多放一種先問過使用者兩次。
100. **精簡是一格一格、一張卡片只展開一件事、畫面停頓自己記**（v0.61.0，使用者 2026-12-25「1～7都做」）：
    - 精簡排法（`Card.is_tile()`）：每一格是圖示、名字、版本、狀態、「開啟」＋現在該做的那一件＋「⋯」「▾」；不分組（`GROUP_FLAT`，順序照分組）、`MIN_ROW` 320。
      點「▾」或格子空白的地方才展開（`tile_open`；換排法就收回去）。格子裡的按鈕一樣高、字會變長的先留寬度（`tile_btn`、`Btn.min_w`），不然收更新開始時整格會差幾個像素。
      同一列一樣高，但藏起來的說明不留位置（`_line_up`）。
    - 「今天」那一列：全部軟體一個畫面放得下（`all_fit`：只看視窗大小和排法，**不看搜尋和篩選**，不然打字時上面會跳）就不畫；自己釘的「常用」、組合照舊。`ROW_FIT` 是每種排法一列大概多高，卡片大改時要重量。
    - 標題列的數字只說一次（篩選標籤）：膠囊沒有新的話（`Island.quiet()`）就不畫、搜尋框用整排，**只在視窗夠寬時**（`_draw_header` 的 `beside`：看視窗寬度，不看那句話多長，高度照留）；
      窄的視窗膠囊自己佔一列，藏起來的話一有事整頁會跳，所以照舊畫。有話要說（下載、收更新、剛做完的事）照舊出現。「收更新 N」不寫幾個要修（在提示裡）。
    - 擁有者的卡片有新版又有待收：**待收那一塊照舊**（收不了的原因、「複製給那個對話」一定看得到，第 77 條），「有新版」縮成一句話（版本、下載多大、大概多久；已經下載好在等的照樣說：`other_update_text`），下面的「更新」照樣能按；
      「稍後再提醒」「先不要這一版」「暫停更新 1 週」在「更多」（`update_folded`、`one_block`、`after_owner`）。
      兩種展開都叫 `Card.WHAT_OPEN`（「▾ 改了什麼」；不要比「▾ 3 個重點」長，見下一點）。資料夾的路徑在「更多」，不在卡片上（展示模式照舊看 `display_folder`）。
    - 「開啟」一律外觀的主色（不給 `color`）；軟體的顏色只在圖示、卡片上緣、上面那一列的磚。
    - 提示：經過說明文字要停 `Card.TIP_WAIT_MS` 才出現、放在字的上面（`Tip.show(delay=, above=)`）；灰按鈕的原因照舊馬上出現。
    - 樣品的「全部打開」一定是最後一列（按 Enter 還是只開第一個），只傳編號，一個一個開（`handoff_all`、`SET_GAP_MS`）。
    - 畫面停頓（`stalls.py`）：只記程式裡的動作名稱、次數、最久幾毫秒，這一版的；不記時間、不記是哪個軟體。視窗在前面才跑（`stalls_start`／`stalls_pause`／`sleep`／`hide_to_background`）。
      只放在 `health_ok()`（畫面上的體檢，使用者自己按「複製」）；**不能放進 `health()`、AI 工具的回答、`report_text`**（`tests/test_stalls.py`）。AI 連線要讀，看第 102 條。
      新的動作要白話的名字就加進 `stalls.FRIENDLY`。
    - **放大的螢幕也要測**：Tk 的螢幕縮放整個行程共用，改了要設回去（`gui.tk_scaling`；`selftest` 自己會設回去）。「卡片不動」的測試在 125%、150% 各再跑一次（跟縮放沒關係的只跑 100%，v0.72.0）
      （`tests/test_busy_pc.py` 的 `Scaled125Test`、`Scaled150Test`）：字放大以後一排按鈕比較容易換行，收更新前後那一排要佔一樣多排
      （待收那一塊收的時候照按下去那一刻的高度撐著，`Card.hold_h`；精簡的「收更新」先留寬度 `min_w`，列表的不變寬、進度寫成「收 3/4」；`WHAT_OPEN` 不要再加長；
      列表、精簡剛收完的標籤是和「待收 v…」一樣寬的「已收 v…」，精簡那一格的按鈕那一排用 `act_h` 撐著）。
      這類測試要整個檔一起跑：單獨跑一個會過、接在別的後面才倒的，這版就碰到。
101. **只差幾個字的不重做、排好了才換過去**（v0.62.0，使用者 2026-12-25「頁面刷新造成卡片需要重新載入或是頁面放大縮小時造成的卡頓」）：
    - 卡片要不要整張重做看 `Card.hard_view`（放「畫出來的樣子會變」的）；雲端跑到第幾項、即時數據的值、幾分鐘前這種只差字的由 `Card.patch` 改字。
      新的字會跟著時間、進度變的，放進 `patch`，**不要用「每幾分鐘重畫一次」**。改字之後要和整張重做一模一樣（`tests/test_smooth.py` 的 `same_as_full`）。
      `refresh_data`（切回視窗）也走 `refresh_if_changed`，不要直接 `refresh`。
    - 改大小、換排法、整批重畫包在 `with self.still():`：出來之前把排著的換行、對齊、標題列一起做完（`_flush_layout`），
      Windows 上先蓋著剛剛的畫面、底下畫好才拿掉（`stillpaint.Hold`）。只改字的不要包（包了要整頁重畫一次）。
      裡面只放純粹排版的程式，不能跳視窗、不能等網路。
    - 上面那幾列只有寬度變：磚留著，差的才補、才收（`_dock_refit`）；`Flow` 沒動的不重放。
    - 流暢度要在**真的 Windows** 上量（Linux 上看不出來）：連續截圖數中間有幾張半成品，跑 `tools/film.py`（v0.88.0；怎麼在雲端跑寫在它最上面）。
    - **換外觀、換首頁整個一次換過去**（v0.88.0，`HubWindow._swap`）：整個視窗先蓋著原本的樣子，重建、排版都做完，看得到的都畫好了（`_painted`）才拿掉；最多等一秒、中間又重排也不超過兩秒，視窗被拖走就馬上拿掉。
      那一張還蓋著的時候 `still()` 接著用同一張：底下還沒畫好，再拍一張拍到的是舊的。新的首頁樣子要讓 `_painted` 知道什麼時候算畫好；
      被擠到沒有位置、永遠不會出現的不能一直等（`Settled`：一直少同樣幾個就算好了，v0.89.0）；視窗還沒出現的時候不要用（打開會多排兩三次，v0.90.0）。
102. **讓 AI 讀「畫面停頓」：使用者自己開，24 小時自動關**（v0.63.0，使用者 2026-12-26 確認兩次：「可以先加 我之後再自行決定要不要打開 裡面指導我怎麼開啟這個功能」）：
    - 預設關。給不給只由 `hub.stalls_for_ai` 決定，工具（`get_stalls`）不判斷；給的和按「複製」一模一樣（`stall_text`），**多一個欄位都要重新問使用者兩次**。
    - AI 的工具不能碰開關（`set_stall_share`）；沒開時連有沒有紀錄都不說；Yeep Hub 沒開時不能離線讀；不放進設定備份。
    - 要開一定先經過說明那一頁（`StallShareDialog`：怎麼用、給什麼、不給什麼、誰看得到、收不回來的）；設定裡的開關要開也是打開那一頁，關就馬上關。
    - 這個同意只算這一份紀錄，不能拿來當別的資料的先例。
103. **擁有者的畫面要發佈私鑰驗證得過才有**（v0.64.0，使用者 2026-12-26）：`Hub.__init__` 一開始就看 `owner.this_is_owner`，沒過就把 `owners` 全部清掉
    （`owner_unproven`，體檢寫一行），所以收更新、待收、一個一個收、AI 操作全部跟著沒有，不用每個地方各擋一次。`owner_check` 只給測試和示範資料；**不能做成設定、參數、環境變數**。
    以前只看 `D:\\MagicTool` 這種資料夾有沒有 `.git` 和 bat：公開 repo 誰都能下載，放到一樣的位置就看得到擁有者畫面（收不成，因為沒有 GitHub 登入和私鑰）。
    通用的規則在 `CLAUDE.md` 隱私那一節「擁有者和使用者分開」，用 `tools/privacy_rule.py` 放到每個 repo。
    - 換發佈金鑰時三個地方要一起換：LowTempAnalysis `lta/release_key.pub`、這裡的 `docs/apps.json`、Magic Tool `magic/ai/ownerkey.py`。雲端測試跑 `tools/check_keys.py --github`，不一樣就不通過。
104. **搬家檔**（v0.65.0，`moving.py`；使用者 2026-12-26 21:09 兩次同意「準備換電腦」「從搬家檔還原」）：換電腦、電腦壞掉時把擁有者的身分救回來。
    - 同意的只有：Tallomi 的私人設定檔（發佈私鑰、試算表 ID、初始金額、持股）、LowTempAnalysis 的發佈私鑰，加密後存到使用者選的位置。**多放一種資料、多一個去處，要重新問兩次。**帳本不讀、不放。
    - 只有使用者在畫面上按。**不能做成 AI 工具、命令列、排程、自動備份**，不連網、不寫紀錄；state 只記哪一天做過、哪一天確認過還打得開（體檢半年提醒一次，v0.66.0；那一行在 `health_ok`，不給 AI）。密語不存、不印，視窗關掉就沒了；顯示密語的視窗在 Windows 上不進截圖和錄影。
    - 做的時候 `moving.make` 自己再看一次是不是擁有者。還原是每台電腦都有的一項（新電腦還不是擁有者），但沒有檔案和密語就沒有東西：認的還是真的私鑰，不是按過這個按鈕。
    - 要放哪裡只看自己的 `apps.json`，不看檔案裡寫的；已經有的不蓋掉；公鑰對不上的不放。加了要簽章私鑰的軟體，`gui_dialogs.MoveDialog.WHAT` 的說明要跟著改（而且要先問）。
    - 加密只用標準函式庫的 PBKDF2、HMAC-SHA256，先驗證才解開。格式要改就加 `VERSION`，舊的要一直打得開。測試只用編的金鑰。

### AI 連線

18. **AI 連線**（`yeephub/ai/`，跟 LowTempAnalysis 一樣的做法）：預設關閉、只聽 127.0.0.1、每次新的隨機金鑰。
    **更新只有擁有者本人能收；其他人的電腦上 AI 只能看**（使用者 2026-12-13）。擁有者的電腦 = 有開發資料夾，而且有一個軟體的發佈私鑰是真的
    （`owner.key_verified`）。不是擁有者：工具清單沒有操作類，呼叫也擋（`tests/test_ai.py` 檢查）。
    操作類工具只能「按 Yeep Hub 上同一個按鈕」：按鈕灰色就不做，收更新一樣跳確認視窗、發佈前要使用者自己按 Y。**不要加 AI 能刪檔、執行任意指令、改設定或跳過確認的工具。**
    加新工具時：只看的標 read，會改東西的標 write（自動變成只有擁有者能用），並加測試。
47. **Claude Desktop 的設定**（v0.10.0，yeep-core 1.4.0 `mcpconfig`）：加之前先看 Claude Desktop 開著沒（開著會把整份設定存回去、蓋掉剛加的；2026-12-14 就是這樣），
    開著就請使用者先完全結束；只動 `mcpServers` 裡 `yeep-hub` 那一項、留 .bak、寫完再讀確認；Store 版的位置也寫。加過一次（或打開時看到設定裡有）就記
    `ui.ai_desktop_added`，之後打開 Yeep Hub 發現被蓋掉 → 上面提醒（`check_desktop_config`，只讀一個小檔）。測試一律用 `YEEP_CLAUDE_CONFIG` 指到暫存。
    AI 連線視窗寫 Claude 最後一次連進來（`Bridge.last_seen`）。
93. **AI 只看得到版本和更新狀態**（v0.54.0，使用者 2026-12-24：「不給卡片上的個人數字，只留版本和更新狀態」「務必守住我的隱私」）：
    `get_state`／`get_app` 不給卡片的數字和「最近一筆」、上次打開的時間、這週用了幾次、專注的軟體；`get_activity` 只有 `SHOW_EVENTS` 的種類（新的種類預設看不到）；
    `get_open_log` 只有上次沒開起來才給。畫面上的卡片不變。加新欄位、新工具：先想是不是個人的東西，再加進 `tests/test_ai_privacy.py` 的清單；那個測試不能放寬。
    Claude 也不要用別的方法去看（讀 `%LOCALAPPDATA%\Yeep\status`、帳本、Daybook 的資料）；轉給 LowTempAnalysis、Magic Tool 的工具只在使用者請它看量測資料時才用。
99. **給 AI 的文字先遮、資料出口要登記**（v0.59.0，使用者 2026-12-25「繼續整理」）：
    - `scrub.py`：路徑只留最後一段，使用者名稱、電腦名稱、信箱換掉。AI 工具的回答一律走 `tools._text`（唯一的出口），錯誤訊息在 `bridge.handle`、`mcp_server.handle` 遮；
      「複製給 Claude」（`receivelog.for_claude`、`ask_text`）、匯出動態（`report_text`）也遮。存在這台電腦的紀錄、使用者自己看的畫面不變。轉給別的軟體的工具不遮（那邊要用路徑）。
    - `get_app` 預設只給這版＋上一版的說明（`HISTORY`、`NOTES_MAX`），更舊的列版本號，加 `history` 才給。
    - `docs/隱私.md`：「擋得住的」每一列要有自動測試（`tests/test_privacy_doc.py`）；會連網的檔案、網址要登記在 `tests/test_exits.py`，多一個就擋。
59. **AI 連線連不上時**（v0.15.0）：`mcp_server.hub_status` 用 `instance.json` 分「off／no_ai」；`offline_call`：`tools.OFFLINE_OK` 裡只看的工具用 `_offline_hub()`（`store.save` 換成空的、`marks=False`，**不存檔、不連網**）
    讀上次存的資料回答，前面一定註明不是即時的；會改東西的、要連網的不做。`instance` 的 `ai_ask` 只叫 `HubWindow.ai_asked`（上面一行提醒＋通知，十分鐘最多一次）：
    **AI 不能自己把 AI 連線打開**，一定是使用者按。`get_connection` 只看（含 `ai_auto`、開機啟動等設定），不要加能改設定的工具（第 18 條）。

### 網站

8. **網站**：沒有帳號、不收集任何資料；所有從 GitHub 讀到的文字都先跳脫（`esc`），連結只接受 https；圖只接受 https 或網站自己的 `icons/`、`shots/` 簡單路徑（`assetUrl`），封面只接受 `covers/<id>.svg`（`coverOf`：id 只收小寫英數和減號、顏色只收 #rrggbb）。
37. **網站的「接上 Yeep Hub」頁**（`docs/connect.html`、`app.js` 的 `yeepJsonExample`／`renderConnect`）：範例要跟 Python 的 `localapps.example` 一樣
    （`tests/site.test.js` 拿 repo 的 yeep.json 比對）；新增頁面要加進 `sw.js` 的 SHELL 並把 CACHE 版本往上加。
109. **網站首頁也是封面牆**（v0.68.0）：和桌面版同一組圖（`docs/covers/`），放名字那一條的顏色、字的顏色在 `docs/covers/index.json`。
    - 封面檔改過、或加了新的：跑 `python tools/cover_preview.py --index`（`tools/add_app.py --write` 會自己跑；`tests/test_covers.py` 會擋忘記的）。索引裡沒有的軟體用自己的圖示放在顏色中間，不會空一塊。
    - 首頁只有：介紹那一塊（`renderStart`：一句大字、一顆下載）、每個軟體一張封面（名字、一句白話、「剛更新／新加入」）、三步（`renderHow`，手機沒有）。版本、下載、說明、紀錄全部在軟體自己的頁面。
    - 排法是 `spans(幾張, 幾欄, 大的旁邊幾欄)` 算每張佔幾欄，**1～60 個軟體都剛好排滿沒有洞**；CSS 只照 `--c4`／`--c3`／`--c2` 放。搜尋、選分類時改成一樣大。超過 12 個才有分類那一排（和桌面版一樣）。
    - 軟體自己的頁面最下面接三張別的封面（`renderMore`，同一類的先；手機兩張）。
    - 網址貼到聊天室的預覽圖是 `docs/share.png`（`NODE_PATH=$(npm root -g) node tools/share_image.js` 做的，做完縮成 128 色、不要超過 120 KB）；封面改了、多了軟體再做一次。`manifest.webmanifest` 讓手機可以加到主畫面。
    - 搜尋認得想做的事（`hub.wants`）：打「記帳」「蝕刻」找得到，不用先知道名字。
    - 會變的字（Daybook 的今天幾號）：`liveCovers` 讀那個小檔換數字；沒網路就留著檔案裡的。`sw.js` 照索引把封面全部先存，離線也看得到整面牆。
    - 圓角各自切（圖切上面兩個角、名字切下面兩個角）：整塊鋪底色再切，角落會露出一條別的顏色。
    - `tests/site_shots.js`（雲端）：手機、平板、電腦、深色、47 個軟體都量有沒有洞、有沒有超出、圖會不會被擠扁。
118. **質感用固定的幾招，不要再發明新的**（v0.94.0，使用者 2026-12-31 給的設計名詞清單，挑出這裡真的缺的）：
    - **先佔位置**（skeleton）：網站上要等 GitHub 的東西，先用 `.bone` 佔一樣大的位置，讀完只換字；不用等就知道的（main 的 zip 網址）直接給。讀不到就寫原因，不能一直閃。
      圖一定先有大小（`.shot` 的 `aspect-ratio`）。`tests/site_shots.js` 讓 GitHub 慢半秒，量 layout shift，超過 0.02 就不過（以前手機最高 0.29）。
    - **細線**（hairline）：深色才需要——封面邊緣一圈白色 11～13%（網站 `--edge`、桌面版 `Wall.DARK_EDGE`＋`covers.Raster.ring`）。淺色不加。
      Tk 的 `highlightthickness` 一定要同時給 `highlightbackground` 和 `highlightcolor`，不然焦點在裡面時是全黑的框（指令面板以前就是）。
    - **切掉的那一邊**：桌面版會捲的地方用 `gui_base.ScrollEdge`（還有東西的那一邊一條 1 像素的線；`ScrollFrame`、`_Dialog` 已經有）。Tk 的元件疊不出半透明的淡出，不要硬做。
    - **漸層＋顆粒**只用在網站首頁介紹那一塊和說明頁的標題，顏色從封面來、字的後面要夠暗；封面、按鈕、卡片照舊是平的。桌面版不加（每次改大小都要重畫）。
    - **抬高**只在網站、只在有滑鼠時：封面移上去抬 3px、影子變大變柔。
    - 網站最上面那一排一直留著（sticky＋模糊）：手機只佔一排，不能變成兩排。
    - 不做的：依序進場（stagger，會拖慢看到內容）、字壓在照片上的暗色漸層（名字本來就有自己的一條底色）。
119. **給別人用之前的 20 件事**（v0.95.0，使用者 2026-12-31；規則全文在 `CLAUDE.md`，每個 repo 都有同一節）：
    - 20 項的名稱只寫在 `tools/launch_check.py` 的 `ITEMS`；Yeep Hub 自己的清單是 `docs/上線檢查.md`（`tests/test_launch_check.py` 會看有沒有填好、查得到的對不對）。
    - 加新軟體：`tools/add_app.py` 會先列「20 件事還沒好的」；沒有「還沒」才放進 Yeep Hub。
    - 顏色：四種外觀的 `text`、`sub`、`muted`、`accent` 在自己的底色上都要 4.5:1 以上；加新外觀、改顏色照這個量。
    - 工具只看得到追蹤碼、cookie、從別的網站載入的東西、圖片沒有 alt、字型沒有授權檔；其他要真的去看，不能因為工具沒說就寫「有」。

### 測試、隱私

82. **測試檔依功能命名**（v0.37.0）：新的測試寫進依功能命名的檔（`tests/test_dock.py`、`tests/test_welcome.py`…，沒有合適的就開一個），
    **不再開新的 `test_v0xxx.py`**（`tests/test_repo.py` 會擋；v0.53.0 舊的 20 個全部搬完了）。
    v0.39.0 拆了最舊的三個（照類別搬、內容沒改）：`test_housekeep`、`test_customize`（改名字／啟動參數／專注／設定備份）、`test_localapps`（yeep.json／外掛／迷你列）、
    `test_status`、`test_health`、`test_portable`、`test_shortcut_targets`、`test_cards_order`（自訂順序／{名字}／每週回顧）、`test_receive_flow`（體檢、互相提醒、一個一個收；紀錄檔本身在 `test_receive`）、`test_mac_bundle`。

94. **會涉及使用者隱私的改動先問**（v0.54.0，使用者 2026-12-24）：完整的寫在 `CLAUDE.md`「會涉及使用者隱私的改動」那一節，每個 Yeep 軟體的 repo 都有同一份。
    某個軟體自己多寫的行會留著、只提醒（第 98 條）。要改內容只改 Yeep Hub 的 `CLAUDE.md`，再對每個 repo 跑 `python tools/privacy_rule.py <資料夾> --write`；加新軟體時 `tools/add_app.py` 會檢查，沒有就列在「還要做」第一項。
    「測試：通過的不重跑，被打斷只補跑剩下的」（v0.90.1，使用者 2026-12-27）是另一節每個軟體都一樣的，同一個工具一起放、一起檢查（`privacy_rule.MORE`）；以後再有共用的一節也加在那裡。
    「測試跑起來以後，新加的功能併進下一版」（使用者 2027-01-01）也是這樣的一節。
    Yeep Hub 自己最容易碰到的：卡片的即時數據（例如金額）、AI 連線回的內容、截圖和展示模式、錯誤回報、共用資料夾、網站。
7. 不放個人資料（公開 repo）：`owner_profile.json`、`credentials.json`、`token.json`、`.db`、備份永遠不進 repo（測試會檢查）。
10. 測試不能連網（`YEEPHUB_TEST_NO_NETWORK`），不能碰使用者真的軟體或正在跑的程式。
    示範資料（`demo.make`）的開發資料夾是真的路徑（`D:\YeepHub`…），所以 demo 的 `hub.marks = False`：不讀寫那裡的收更新紀錄
    （v0.9.1：使用者收更新時跑測試，讀到真的「正在收」就沒過）；要測收更新紀錄的測試一定換成暫存資料夾再打開 `marks`。
86. **免安裝版**（v0.46.0）：`tools/make_portable.py`、`yeephub/bundled.py`。下載的 Python 和套件一定要固定版本、比對指紋；`bundled.use` 只改自己這個程式的 PATH，不寫登錄檔、不改系統設定；
    不是免安裝版時什麼都不做（量測電腦的 qcodes 環境不能被影響）。換套件版本後要看雲端「Windows 免安裝版」那一台真的過。邀請頁（`docs/try.html`）不能送出或存任何內容。
87. **測試的視窗在 Windows 開在看不見的桌面**（v0.49.0，`tests/hidden_desktop.py`）：使用者收更新時常在用電腦。視窗一定要由主執行緒開；要截圖（`YEEPHUB_SHOTS`）或 `YEEPHUB_TEST_HIDDEN=0` 才開在畫面上。
    雲端「Windows Python 3.9」用看不見的桌面，「Windows」開在畫面上，兩種都要過。不要在同一台上改成好幾組同時跑（v0.47.0 試過，Windows 上反而慢一倍）；v0.91.0 起 Windows、Mac 各分成兩台、一台跑一半（`tests/part.py`，`tests/test_part.py` 會看有沒有漏掉的檔）。
88. **換免安裝版的 Python 或套件**（v0.49.0）：`bundled.SET` 改成 `make_portable.set_id()`（測試會擋），舊的免安裝版才會提醒使用者重新下載。`bundled.FIRST` 是 v0.46.0 的那一組，不要改。
95. **只改規則的版本、電腦太忙、隱私規則的檢查**（v0.55.0，使用者 2026-12-24）：
    - 2026-12-27 起只改規則**不單獨出一版**（`CLAUDE.md`「只改規則，不單獨出一版」）：放在那個 repo 的 `claude/rules` 分支，跟著下一個有功能的版本收。下面這條留給隱私、更新的保護這幾種照舊馬上出的。
    - 只改規則、功能沒變的版本：那個 repo 的 worklog 標題寫「（只改規則）」（`## v1.2.3（日期）— 重點（只改規則）｜狀態：…`）。還沒發佈的**每一版**都寫了才算（`sources.rules_only`）；
      之後在同一版加了程式，要把標題的字拿掉。`tools/check_receive.py` 會看改到的檔案，不只規則和版本號就說出來。
      畫面：`v["rules_only"]`；會催人的地方（今天那一列、數字、通知、預設打勾）用 `wants_receive`，能不能收、篩選照舊用 `has_pending`。
    - `receivelog.pc_busy`：沒過的**全部**是量速度的項目，而且軟體自己印了「電腦這次比平常慢 N 倍」（N ≥ 1.5）才算電腦忙；其他照舊當成測試沒過。`pc_busy` 不能放進 `FAIL_BLOCKS`。
      別的軟體要用得到，收更新沒過時照這個寫法印：`✗ 1 / 6 項沒有通過：介面流暢度` 和 `電腦這次比平常慢 5.4 倍`。
    - 隱私規則：雲端測試跑 `tools/privacy_rule.py --github`（公開的），`tools/prepush.py` 最後跑 `--private`（tallomi-dev、yeep-core），`check_receive.py` 也會說。只提醒、不擋發佈；看到就去補。
98. **收完也不變高、別的軟體多寫的隱私規則不蓋掉**（v0.58.0，使用者 2026-12-25）：
    - 收完寫在原本「待收」那一塊（`HubWindow.recv_done`、`Card.draw_finished`），撐成一樣高（`pend_h`，重畫前先量）；列表排法寫成標籤。
      約一分鐘後收掉（`_finished_tick`），滑鼠正在視窗裡動就先等，最多 5 分鐘；已經有更新的一版在等就直接顯示那一版。沒收成的照舊寫原因。
    - `tools/privacy_rule.py`：和共用規則很像的行＝舊寫法（換掉，會先印出來）；不像的＝那個軟體自己多寫的，`--write` 也留著，提醒「共用的規則沒有這幾行」。
      看到這種提醒先看是不是使用者說的，每個軟體都該有的就加進 Yeep Hub 的 `CLAUDE.md` 再放到每個 repo。
97. **收更新開始時不變高、電腦在跑別的測試先提醒**（v0.57.0，使用者 2026-12-24）：
    - 收更新中的字寫在「待收」那一行（`Card.receiving_text`，放不下就少寫一點、不換行）、按鈕、上緣那條（`recv_pct`，照這台電腦平常要多久）；**不要用 `card.say` 寫進度**，會多一行把下面的卡片往下推。
      `Card.show_receiving` 只換字。同一列對齊高度時不算下面那行訊息（`Card.own_height`）；換行寬度「畫出來前」和「畫出來後」算的要一樣（`Card._left_of`）。精簡、列表排法的上緣那條疊在卡片上，不佔高度。「第幾步」每一行都看（`recv_step`），併在一起畫時才不會漏掉。
    - `procs.tests_running` 只問「有沒有叫 Runner.Worker 的程式」，不列別的程式、不讀指令列、不連網；看不出來就不擋。Tallomi 自己會請 runner 暫停，不用問（`PAUSES_RUNNER`）。
      按了「等它跑完再提醒我」才每分鐘看一次，跑完、關掉、3 小時就停；**只提醒，不自己收**（第 26 條）。測試一律設 `YEEPHUB_NO_RUNNER_CHECK`。
    - 右上角的字變長時要請標題列重排（`Island.room`），不然會被搜尋框蓋住。
    - 測試要確認「發生了」用 `tests.helpers.until`，不要固定等幾分之一秒；固定等只用在確認「沒有發生」。
90. **收更新在使用者電腦上只跑輕量測試**（v0.51.0 先把排版測試變輕，v0.52.0 整套；`tests/light.py`）：`tools/receive.py` 設 `YEEPHUB_TEST_LIGHT=1`；雲端（`CI`）永遠全部跑，
    **這一關不能拿掉也不能跟著變輕**（少測的都靠它），所以 `tools/receive.py` 第 2 步「雲端全部通過才往下」不能放寬。
    - 不開視窗的測試一個都不能少（`test_light.py` 檢查）；開視窗的要在使用者電腦上跑就加進 `KEEP`。跟 Windows 桌面、路徑、git 有關的新測試盡量寫成不開視窗的，才會在使用者電腦上跑到。
    - 排版測試是 `gui.selftest(light=True)`：只測這台螢幕的縮放（`screen_scale`）、淺色、900×700，加一次 40 個假軟體。新的排版檢查加在 `selftest` 裡就好，兩種都會跑到；只在某種外觀才看得到的問題要看雲端的結果。
    - 雲端 Windows、Mac：全部測試裡的排版測試也只跑一部分，因為同一個工作的下一步 `YeepHub.pyw --selftest` 就是全部組合；那一步不能拿掉（測試會看著，v0.72.0）。
    - 要全部跑：`YEEPHUB_TEST_LIGHT=0`；只要排版全部的組合：`YEEPHUB_FULL_LAYOUT=1` 或 `python YeepHub.pyw --selftest`。
