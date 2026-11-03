@echo off
chcp 65001 >nul
cd /d "%~dp0"
py atualizar_planilha.py --teste
echo.
pause
