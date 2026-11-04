@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo 未找到 python 命令。
    echo 请先安装 Python，并在安装时勾选 Add Python to PATH。
    pause
    exit /b 1
)

echo 正在启动 NetBox...
python start.py %*

if errorlevel 1 (
    echo.
    echo 启动失败，请查看上方错误信息。
    pause
)