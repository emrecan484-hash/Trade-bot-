@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   GUNLUK PROFIL BACKTEST (15dk mum, 20x)
echo   Son 180 gun, 30 coin - 5-15 dakika surebilir
echo ============================================
python -m pip install -q -r requirements.txt
python main.py backtest --profile gunluk --days 180 --top 30 > gunluk_sonuc.txt 2>&1
type gunluk_sonuc.txt
echo.
echo Sonuc "gunluk_sonuc.txt" dosyasina kaydedildi. Icerigini sohbete yapistirin.
pause
