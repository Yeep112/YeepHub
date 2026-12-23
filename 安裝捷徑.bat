@echo off
REM Make "Yeep Hub" shortcuts on the Desktop and in the Start menu.
REM Then right-click the Desktop shortcut -> Pin to taskbar.
REM Only creates shortcuts. Installs no packages.
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
REM The no-install version brings its own Python in the "python" folder.
set "PY="
if exist "%~dp0python\python.exe" set PY="%~dp0python\python.exe"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY if exist "%USERPROFILE%\anaconda3\python.exe" set PY="%USERPROFILE%\anaconda3\python.exe"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY goto nopython
%PY% "%~dp0tools\shortcut.py"
echo.
pause
exit /b

:nopython
echo  [ERROR] Python not found. Install Python 3.9 or newer (python.org) or Anaconda first.
pause
exit /b 1
