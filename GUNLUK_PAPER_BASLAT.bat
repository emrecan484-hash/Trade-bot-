@echo off
chcp 65001 >nul
cd /d "%~dp0"
set BOT_MODE=paper
set BOT_PROFILE=gunluk
echo ============================================
echo   GUNLUK PROFIL - PAPER MOD (sanal para)
echo   15 dakikada bir tarama, 20x kaldirac
echo   Bu pencere ACIK kaldigi surece bot calisir.
echo   Kayitlar: logs\bot_paper_gunluk.log
echo ============================================
python main.py run
pause
