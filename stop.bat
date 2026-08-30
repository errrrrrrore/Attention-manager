@echo off
title Attention Manager - Stop

cd /d "%~dp0"

for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5000 ^| findstr LISTENING') do (
    echo [info] killing PID=%%a
    taskkill /F /PID %%a
)

echo [ok] done
timeout /t 2 /nobreak >nul
