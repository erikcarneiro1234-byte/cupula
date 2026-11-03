@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
title Login do Telegram - leitor de tips
echo Login do Telegram para ler as tips dos grupos (so leitura, so desta vez).
echo O telefone e o codigo voce digita AQUI nesta janela, nunca no chat.
echo.
py leitor_tips.py --login
echo.
pause
