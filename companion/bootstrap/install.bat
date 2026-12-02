@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
if errorlevel 1 (
  echo 安装未完成，请查看上方提示；再次运行可复用下载进度。
  pause
  exit /b 1
)
echo 请返回知映网页继续使用。
pause
