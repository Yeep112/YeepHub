# Yeep Hub

一個地方打開、更新 Yeep 的所有軟體：Tallomi、Magic Tool、LowTempAnalysis、Magpie、Inspectr（非官方）、Notebook Launcher（非官方）。

- **網站**：https://yeep112.github.io/YeepHub/ （每個軟體的說明、版本紀錄、下載；手機也能看）
- **桌面版**：Windows（Mac 也能跑）。打開軟體、各自更新、一鍵還原。

## 安裝桌面版

1. 要有 **Python 3.9 以上**（python.org 或 Anaconda 都可以）。Yeep Hub 只用 Python 內建的東西，**不用裝任何套件**，也不會動到你其他的 Python 環境（例如 qcodes）。
2. 在網站按「下載」，解壓縮到例如 `D:\YeepHub`。
3. 雙擊 **`安裝捷徑.bat`**：桌面和開始功能表會多一個「Yeep Hub」。
4. 要釘選到工作列：在桌面的「Yeep Hub」上按右鍵 → 釘選到工作列（Windows 11 先按「顯示其他選項」）。

不想建捷徑也可以直接雙擊 `開啟 Yeep Hub.bat`（Mac：`YeepHub.command`）。

## 怎麼用

- 每個軟體一張卡片：**開啟**（沒有網路也能開）、目前的版本、裝在哪個資料夾（找不到時按「已經裝了：選資料夾…」）。
- **有新版時**：卡片寫從哪一版到哪一版、更新說明、下載多大、裝好多大、大約要多久，按：
  - **更新**：先檢查磁碟空間和軟體是不是開著（開著的話可以選「關掉並更新」或「下次開啟時更新」），下載、驗證後才裝。
  - **稍後**：這次打開 Yeep Hub 不再提醒。
  - **略過這一版**：這一版不再提醒，有更新的版本時才會再出現（可以「取消略過」）。
- **還原上一版**：每次更新都保留上一版，一鍵就回去；卡片上寫保留上一版多佔多少空間。
- 什麼時候檢查更新：**只在打開 Yeep Hub 時查一次**，和按右上角「⟳ 檢查更新」。背景不跑任何東西。沒有網路時顯示上次存下來的資料和時間。
- Tallomi 在它自己的網站更新，卡片上有「前往 Tallomi 網站」。
- Magpie 有兩個入口：iPhone 捷徑、電腦版。**使用 Magpie 下載的內容，著作權問題由使用者自行負責，與開發者無關。**
- Inspectr、Notebook Launcher 是非官方的啟動器：要先裝好 plottr（inspectr）或 Jupyter。
- 有簽章的軟體（LowTempAnalysis）會先驗證是不是發佈者簽的，沒過就不裝。
- 開發資料夾（用 GitHub Desktop clone 的、有 `.git`）不用 Yeep Hub 更新，請用那個資料夾的收更新.bat。

### 擁有者模式

只在有開發資料夾的電腦上出現（例如 `D:\MagicTool` 是 GitHub Desktop 的資料夾、旁邊有 `收更新.bat`；Tallomi、LowTempAnalysis 還要有簽章金鑰檔）。
每張卡片另外顯示「Claude 準備好的版本＋雲端測試狀態」，按「收更新」就跟雙擊那個資料夾的收更新 bat 一樣。雲端測試沒過時按鈕不能按。
Yeep Hub 只看這些檔案在不在，不讀金鑰內容、不要密碼。

## 怎麼更新 Yeep Hub 自己

Yeep Hub 自己也是一張卡片：有新版時按「更新」，重新打開 Yeep Hub 就是新版。擁有者（開發者）見 [發佈與更新.md](發佈與更新.md)。

## 資料放在哪

`%LOCALAPPDATA%\YeepHub`：記住的資料夾、上次讀到的版本資料、過去的下載速度（拿來估時間）、上一版的備份。刪掉這個資料夾就回到剛安裝的樣子。

## 授權

MIT License。
