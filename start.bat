@echo off
chcp 65001 >nul 2>&1
title Attention Manager - Start

rem ---- 切换到脚本所在目录 ----
cd /d "%~dp0"

rem ---- 杀掉占用 5000 端口的旧进程 ----
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5000 ^| findstr LISTENING') do (
    echo [info] killing old process PID=%%a
    taskkill /F /PID %%a >nul 2>&1
)

rem ---- 启动 Flask（不占住窗口，输出到日志） ----
echo [info] starting Attention Manager...
start "" python app.py > run.log 2>&1

rem ---- 等待服务就绪 ----
echo [info] waiting for server...
timeout /t 3 /nobreak >nul

rem ---- 打开浏览器 ----
start "" http://127.0.0.1:5000

echo [ok] server running on http://127.0.0.1:5000
echo     log file: run.log
echo.
echo     close this window to stop the server
echo ------------------------------------------------------
pause
