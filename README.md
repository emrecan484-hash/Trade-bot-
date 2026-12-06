# BTC Futures Trade Bot

Binance USDT-M Futures üzerinde **BTC/USDT perpetual** işlem yapan, risk yönetimi öncelikli bir bot.

> ⚠️ **Uyarı:** Kaldıraçlı vadeli işlemler yüksek risk içerir ve bu bot kâr garantisi vermez.
> Sırayla şunları yapın: **backtest → paper → testnet → küçük bakiyeyle canlı.**

## Strateji (4 saatlik mum)
| Koşul | LONG | SHORT |
|---|---|---|
| Ana trend | Fiyat > EMA200 | Fiyat < EMA200 |
| Tetik | EMA21, EMA55'i yukarı keser | EMA21, EMA55'i aşağı keser |
| Filtre | RSI < 70 | RSI > 30 |
| Volatilite | ATR ≥ fiyatın %0.2'si | aynı |

Sinyaller sadece kapanmış mumlarda üretilir, giriş bir sonraki mumda yapılır.

## Kâr / Zarar Dengesi (seçilen ayarlar)
| Kural | Değer | Neden |
|---|---|---|
| İşlem başına risk | Bakiyenin **%1**'i | Üst üste 10 kayıp ≈ %10 düşüş; hesap ayakta kalır |
| Stop | Fiyatın **%10-15**'i (3 × ATR(4s), en az %10) | BTC'de %10-15 düzeltmeler normal; stop gürültünün dışında |
| Aşırı oynaklık | Gerekli stop %15'i aşarsa işlem yok | |
| Hedef | **2R** → fiyatta %20-30 | %34 üzeri kazanma oranı yeterli |
| Başa-baş | 1R kârda stop girişe (+%0.15) çekilir | Kazanan işlem kayba dönmez |
| Kaldıraç | En fazla **3x**, izole marjin | Likidasyon stopun çok uzağında kalır |
| Günlük zarar limiti | **%3** | O gün yeni işlem açılmaz |
| Ardışık kayıp | **3 kayıpta 24 saat mola** | Kötü piyasa rejiminden korunma |
| Eşzamanlı pozisyon | 1 | |

> **%1 fiyat hareketi değil, hesap riskidir.** Stop %12 uzaktaysa pozisyon küçülür:
> 1.000 USDT bakiye, %12 stop → pozisyon ≈ 83 USDT; stop olursa kayıp 10 USDT (%1).
> Geniş stop = küçük pozisyon = aynı risk.

Pozisyon büyüklüğü = `bakiye × %1 / stop mesafesi`. Stop likidasyon mesafesine çok yakınsa işlem açılmaz. Kaldıraç sadece teminatı belirler. Hesaplanan pozisyon değeri bakiye × 3'ü geçerse küçültülür.
Tüm ayarlar `btcbot/config.py` içinde.

## Kurulum
```bash
pip install -r requirements.txt
cp .env.example .env      # anahtarları ve BOT_MODE'u girin
```

## Kullanım
```bash
python main.py backtest --days 365            # Binance'ten veri çekip test
python main.py backtest --days 730 --trades   # işlemleri tek tek listele
python main.py download --days 730 --out data/btc_4h.csv
python main.py backtest --csv data/btc_4h.csv

BOT_MODE=paper   python main.py run   # gerçek fiyat, sanal para (API anahtarı gerekmez)
BOT_MODE=testnet python main.py run   # Binance Futures demo/testnet anahtarı ile
BOT_MODE=live    python main.py run   # GERÇEK PARA – onay ister
```

- testnet/live modunda stop ve hedef borsada **reduce-only** emir olarak durur; bot kapansa bile pozisyon korunur.
- İşlemler günler/haftalar sürebilir; funding ücreti küçük pozisyonda önemsizdir ama backtest'e dahil değildir.
- Durum `state.json` dosyasına yazılır, yeniden başlatmada açık pozisyon unutulmaz.
- API anahtarında **çekim (withdraw) iznini kapalı** tutun, mümkünse IP kısıtlaması koyun.

## Testler
```bash
python -m pytest -q
```

## Yapı
```
btcbot/config.py      ayarlar (risk + strateji)
btcbot/indicators.py  EMA, RSI, ATR
btcbot/strategy.py    sinyal üretimi
btcbot/risk.py        pozisyon büyüklüğü, günlük limit, mola
btcbot/position.py    stop / hedef / başa-baş yönetimi
btcbot/backtest.py    geçmiş veri testi
btcbot/exchange.py    Binance bağlantısı (ccxt)
btcbot/bot.py         canlı döngü
main.py               komut satırı
```
