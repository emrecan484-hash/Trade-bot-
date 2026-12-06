#!/bin/bash
# Mac / Linux: Terminal'de  bash kur_ve_test_et.sh
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python)
if [ -z "$PY" ]; then echo "Python bulunamadı. python.org/downloads adresinden kurun."; exit 1; fi
echo "[1/3] Paketler kuruluyor..."
"$PY" -m pip install -r requirements.txt || { echo "Paket kurulumu başarısız"; exit 1; }
echo "[2/3] Ayar dosyası hazırlanıyor..."
[ -f .env ] || cp .env.example .env
echo "[3/3] Backtest başlıyor (birkaç dakika sürer)..."
"$PY" main.py backtest --days 730 --top 30 2>&1 | tee backtest_sonuc.txt
echo; echo "Sonuç backtest_sonuc.txt dosyasına kaydedildi. Özeti sohbete yapıştırın."
