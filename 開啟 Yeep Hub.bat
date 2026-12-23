@echo off
REM Open Yeep Hub (any Python 3.9+ with tkinter; installs nothing).
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
REM The no-install version brings its own Python in the "python" folder.
set "PY="
if exist "%~dp0python\pythonw.exe" set PY="%~dp0python\pythonw.exe"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY if exist "%USERPROFILE%\anaconda3\python.exe" set PY="%USERPROFILE%\anaconda3\python.exe"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY goto nopython
start "" %PY% "%~dp0YeepHub.pyw"
exit /b

:nopython
echo  [ERROR] Python not found. Install Python 3.9 or newer (python.org) or Anaconda first.
pause
exit /b 1
