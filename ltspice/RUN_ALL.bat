@echo off
cd /d "%~dp0"
if not exist "%~dp0run_all.ps1" goto nozip
if not exist "%~dp0PLL_top.asc" goto nozip
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_all.ps1" %*
pause
exit /b

:nozip
echo Please extract the whole zip file first, then run RUN_ALL.bat from the new folder.
pause
