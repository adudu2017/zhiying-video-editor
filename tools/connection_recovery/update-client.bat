@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply.ps1" -Mode Client %*
if errorlevel 1 (echo 更新未完成，请查看上方原因。) else (echo 更新完成，请刷新知映网页。)
pause
