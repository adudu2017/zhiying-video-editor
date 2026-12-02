@echo off
chcp 65001 >nul
setlocal
if not exist "%~dp0zhiying-companion-setup.exe" (
  echo 未找到安装程序，请先完整解压 ZIP，再运行 install.bat。
  pause
  exit /b 1
)
echo 正在打开知映安装向导，无需再次下载安装文件。
start "" /wait "%~dp0zhiying-companion-setup.exe" /LANG=chinesesimplified
set "setup_result=%errorlevel%"
if "%setup_result%"=="0" exit /b 0
if "%setup_result%"=="3010" exit /b 0
echo 安装未完成，退出码：%setup_result%。可再次运行本脚本。
pause
exit /b %setup_result%
