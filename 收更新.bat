@echo off
REM ============================================================
REM  Owner only: receive the update Claude prepared for Yeep Hub.
REM  1. downloads the "pending" branch from GitHub
REM  2. checks the cloud tests (Windows Py3.9 + Py3.12 + Linux) passed
REM  3. applies it and runs all tests on this computer
REM  4. publishes to main -> website and everyone's Yeep Hub see it
REM  If any step fails, nothing is published and the folder is restored.
REM ============================================================
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
if not exist "%~dp0tools\receive.py" goto notool

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY goto nopython

%PY% "%~dp0tools\receive.py"
echo.
pause
exit /b

:nopython
echo  [ERROR] Python not found. Install Python (python.org) or Anaconda first.
pause
exit /b 1

:notool
echo  [ERROR] Put this file inside the YeepHub folder (next to YeepHub.pyw).
pause
exit /b 1
