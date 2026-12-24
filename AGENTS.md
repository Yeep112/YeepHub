# AGENTS.md

給所有 AI 程式助手（Claude、Codex、Copilot…）的規則和 `CLAUDE.md` 相同，請先讀 [CLAUDE.md](CLAUDE.md)，
再讀 [docs/worklog.md](docs/worklog.md)（先看「進行中」）。

重點：
- 只推 `pending` 分支，雲端測試全過才算完成；不推 main、不按 Merge、不用 `--force`。好幾個對話同時改時先推 `claim/<版本>` 佔版本號。
- 只用標準函式庫、Python 3.9 相容；文字檔一律 UTF-8；介面訊息用繁體中文。
- 不放私人檔案（金鑰、帳本、token）；不向使用者要密碼；簽章私鑰永遠不離開使用者電腦。
- 每個功能都要有離線時的行為；文字框點進去游標放在最後。
- 測試只能寫在暫存資料夾，用完刪掉（`tests/test_zz_cleanup.py` 會檢查）。
- 要花錢的東西先問使用者。
- 測試：`python -m unittest discover -s tests -t .`；網站：`node --test tests/site.test.js`
- **會涉及使用者隱私的改動**：先在對話寫「這樣做會涉及我的隱私」，再三確認（至少兩次）；沒有明確同意就略過不做；修改時用自己編的測試檔測、用完刪掉（詳見 CLAUDE.md 那一節）。
