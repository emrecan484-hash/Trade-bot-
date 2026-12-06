@echo off
chcp 65001 >nul
cd /d "%~dp0"
set BOT_MODE=paper
echo ============================================
echo   PAPER MOD (sanal para, gercek fiyatlar)
echo   Bu pencere ACIK kaldigi surece bot calisir.
echo   Durdurmak icin: Ctrl + C  veya pencereyi kapatin.
echo   Kayitlar: logs\bot_paper.log
echo ============================================
python main.py run
pause
