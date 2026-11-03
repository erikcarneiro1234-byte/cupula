@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
title Bot Peixe Nomade
py bot.py
echo.
echo O bot parou. Leia a mensagem acima.
pause
