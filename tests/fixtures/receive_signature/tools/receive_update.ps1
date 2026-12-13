# 測試用：param 區塊和 inspectr-launcher、notebook-launcher 的 tools/receive_update.ps1 一模一樣（2026-12-13 抄的）。
# 只把收到的參數寫進 ran.txt，什麼都不做。v0.1.0 的錯誤：參數多了 "/wait cmd /c ..."，PowerShell 在這裡就停下來。
[CmdletBinding()]
param(
    [switch]$Yes,                       # 不問「收下並發佈？」
    [string]$ChecksFile = '',           # 測試用：用這個 JSON 當作雲端測試結果，不連 GitHub
    [int]$MaxWaitSeconds = 900,         # 雲端測試還在跑：最多等這麼久
    [int]$PollSeconds = 30,
    [switch]$NoReleaseWait,             # 推完不等 GitHub 打包
    [string]$ResultFile = ''            # 結果寫成 JSON（給測試或其他程式讀）
)
"ok MaxWaitSeconds=$MaxWaitSeconds args=$($args.Count)" | Out-File -Encoding ascii (Join-Path $PSScriptRoot '..\ran.txt')
