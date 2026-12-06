@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   Kripto Futures Bot - Kurulum ve Backtest
echo ============================================
where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo [HATA] Python bulunamadi.
  echo python.org/downloads adresinden Python kurun ve kurulumda
  echo "Add Python to PATH" kutusunu ISARETLEYIN. Sonra bu dosyayi tekrar calistirin.
  pause
  exit /b 1
)
echo [1/3] Paketler kuruluyor...
python -m pip install -r requirements.txt
if errorlevel 1 ( echo [HATA] Paket kurulumu basarisiz. & pause & exit /b 1 )
echo [2/3] Ayar dosyasi hazirlaniyor...
if not exist .env copy .env.example .env >nul
echo [3/3] Backtest basliyor (30 coin, 2 yil - birkac dakika surer)...
python main.py backtest --days 730 --top 30 > backtest_sonuc.txt 2>&1
type backtest_sonuc.txt
echo.
echo Sonuc "backtest_sonuc.txt" dosyasina kaydedildi. Ozeti sohbete yapistirin.
pause
