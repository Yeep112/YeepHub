@echo off
REM 測試用：最後一行和 inspectr-launcher、notebook-launcher 的收更新.bat 一模一樣（2026-12-13 抄的）。
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\receive_update.ps1" %* & pause & exit /b
